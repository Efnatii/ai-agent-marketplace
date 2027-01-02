"""Control power for the selected sequence; no forced states or independent maxima.

Excitation is captured directly in the moving contact model. For a proposed
contactor the plate power at the rated DC voltage gives a current estimate.
The pickup ordinate is not a bound on an unspecified transient duration.
"""
from collections import defaultdict
from .common import ensure
from .panel_rules import VOLTAGES


def substitutions(plans,parts,supply):
    result={}
    for unit in plans:
        if not unit.get('matched') or not unit.get('selected'):continue
        card=unit['card']
        for host in unit['members']:
            rail=host['source']
            voltage=VOLTAGES.get(supply.get(rail,{}).get('domain'))
            if not voltage or not host.get('dc') or not str(supply[rail]['domain']).startswith('DC'):continue
            if not voltage or not voltage==card['coil']==host['coil_v']:continue
            targets=[k for k,y in parts.items() if y['signal']==host['command'] and y['kind']=='load'
                     and y['supply']==rail and y.get('ma') is None and y.get('allowance_ma') is None]
            if len(targets)!=1:continue
            target=targets[0]
            ensure(target not in result,'Одной нагрузке предложены две замены')
            result[target]=dict(kind='coil',device=host['id'],model=card['model'],article=card['article'],voltage=voltage,
                     holding_ma=1000*card['hold_w']/voltage,pickup_ma=1000*card['begin_w']/voltage,
                     basis=card['urls'],approved=False)
    return result


def lamps(data,parts,stock=None):
    """Use an electrical range, never choose an indication colour for the owner."""
    from .panel_technology import devices
    if stock is None:stock=devices().get('pilot_lights',[])
    actual={q['signal']:q for q in data.get('circuits',()) if q.get('role') in ('indicator','alarm') and
            q.get('closed_supply') and q.get('proof')}
    hz=data.get('rated_power',{}).get('frequency_hz')
    result={}
    for uid,part in parts.items():
        q=actual.get(part['signal'])
        if not q or part.get('ma') is not None or part['kind']!='load' or 'allowance_ma'in part:continue
        if q['role']=='alarm' and part.get('annunciation')!='light':continue
        line=data['supply_map'].get(part['supply'],{})
        if (part['supply']!=q['supply'] or not line.get('found') or
                [q['source'],q['back']]!=line.get('pair')):continue
        dom=line['domain']
        u=VOLTAGES.get(dom)
        if not u:continue
        options=[z for z in stock if dom[:2] in z['mains'] and z['rated_v'][0]<=u<=z['rated_v'][1]
                 and (not dom.startswith('AC') or hz in z.get('ac_hz',()))]
        if not options:continue
        result[uid]=dict(kind='lamp',voltage=u,frequency=hz if dom.startswith('AC') else None,
            choices=[dict(article=z['article'],model=z['type'],ma=z['ma'],color=z['color'],
                          basis=z['manual'],sha256=z['sha256']) for z in options],
            low_ma=min(z['ma'][0] for z in options),holding_ma=max(z['ma'][1] for z in options),
            pickup_ma=None,approved=False)
    return result


def reading(active,starts,parts,options,t):
    # Preserve unknowns separately. Never add a nameplate allowance twice
    # or count a previously energized contactor as a new pickup.
    coils=other=reserved=held=edge=lamps_lo=lamps_hi=0.
    pending=[];new=[];picked=[];unrated=[];unknown_start=[]
    correction=0.
    replacements=[]
    for uid in sorted(active):
        q=parts[uid]
        value=q.get('ma')
        initial=starts[uid]==t
        if initial:new.append(uid)
        if uid in options:
            alt=options[uid]
            held+=alt['holding_ma']
            if alt.get('kind')=='lamp':
                lamps_lo+=alt['low_ma']
                lamps_hi+=alt['holding_ma']
            if initial and alt.get('pickup_ma') is not None:
                edge+=alt['pickup_ma']
                picked.append(uid)
            else:
                edge+=alt['holding_ma']
                if initial:unknown_start.append(uid)
            continue
        if value is None:
            if 'allowance_ma' in q:
                reserved+=q['allowance_ma']
            else:pending.append(uid)
        elif q['kind']=='coil':coils+=value
        else:other+=value
        # A pickup replaces the operating current of the same load. Do
        # not add an independent maximum for another branch or invent a
        # duration when a catalogue gives only pull-in power.
        raw=q.get('pickup_ma')
        if raw is None:raw=q.get('start_reference_ma')
        width=q.get('pickup_ms')
        if initial and raw is None:unknown_start.append(uid)
        if raw is not None and (initial or width is not None and 0<=t-starts[uid]<width):
            baseline=value if value is not None else q.get('allowance_ma',0)
            delta=raw-baseline
            correction+=delta
            replacements.append(dict(id=uid,signal=q.get('signal'),from_ma=baseline,
               to_ma=raw,added_ma=delta,begin=starts[uid],duration=width,article=(q.get('plate') or {}).get('article')))
            picked.append(uid)
        if raw is None or not width:unrated.append(uid)
    rounded=lambda z:round(z,6)
    active_opts=sorted(active & options.keys())
    return dict(t=t,count=len(active),coils_ma=rounded(coils),other_ma=rounded(other),
        allowance_ma=rounded(reserved),candidate_ma=rounded(held),candidate_edge_ma=rounded(edge),
        lamps_ma=[rounded(lamps_lo),rounded(lamps_hi)],
        known_ma=rounded(coils+other),with_reserve_ma=rounded(coils+other+reserved),
        subtotal_ma=rounded(coils+other+reserved+held),on_pickup_ma=rounded(coils+other+reserved+edge+correction),
        replacements=replacements,replaced_ma=rounded(correction),
        incomplete_pickup=len(unrated)+len(active_opts),without_operating=pending,
        candidates=active_opts,picked=picked,switched=new,unknown_start=unknown_start)


def profile(source,parts,options,stock,rails,cutoffs=None):
    from .panel_service_cutoff import state
    cutoffs=cutoffs or {}
    frames=defaultdict(dict)
    wind=defaultdict(dict)
    for event in source['trace']:frames[event['t']].update(event['delta'])
    for event in source['windings']:wind[event['t']].update(event['delta'])
    times=sorted({*frames,*wind,source['end']})
    ensure(times[0]==0 and times[-1]==source['end'],'Обрыв последовательности нагрузок')
    levels={};coils=set()
    members=defaultdict(set)
    for k,q in parts.items():members[q['supply']].add(k)
    history={r:[] for r in members}
    previous=defaultdict(set)
    cut_before=defaultdict(set)
    present=set()
    starts={}
    for t in times:
        levels.update(frames[t])
        for k,v in wind[t].items():
            ensure(k in stock,'Катушка отсутствует в ведомости')
            if v:coils.add(k)
            else:coils.discard(k)
        for r,ids in members.items():
            live=bool(levels.get(r))
            active=set()
            interrupted=set()
            for k in ids:
                if k in stock:
                    if k in coils:
                        ensure(live,'Ток катушки без напряжения на шине '+k)
                        active.add(k)
                elif live and bool(levels.get(parts[k]['signal']))!=parts[k]['invert']:
                    if k in cutoffs and state(cutoffs[k],levels)=='open':interrupted.add(k)
                    else:active.add(k)
            # Preserve the first event of another device even during pickup.
            # The table reports the sum at events, not a continuous waveform.
            if (previous[r]==active and live==(r in present) and history[r]
                   and interrupted==cut_before[r]):continue
            if live:present.add(r)
            else:present.discard(r)
            for uid in active-previous[r]:starts[uid]=t
            row=reading(active,starts,parts,options,t)
            row.update(live=live,released=sorted(previous[r]-active),interrupted=sorted(interrupted))
            cut_before[r]=interrupted
            history[r].append(row)
            previous[r]=active
    output=[]
    for name,records in sorted(history.items()):
        feed=rails.get(name,{})
        events=[row for row in records if row['live']]
        peak=max(events,key=lambda x:x['subtotal_ma'],default=None)
        edge=max((x for x in events if x['picked']),key=lambda x:x['on_pickup_ma'],default=None)
        applied=sorted({k for row in events for k in row['candidates']})
        active=sorted({k for z in events for k in z['switched']})
        missing=sorted({k for z in events for k in z['without_operating']})
        interrupted=sorted({k for z in events for k in z['interrupted']})
        output.append(dict(supply=name,interrupted=interrupted,domain=feed.get('domain'),source=feed.get('source'),pair=feed.get('pair'),
          records=records,observed=active,configured=len(members[name]),candidate_loads=applied,
          total_active=len(active),connected=bool(feed.get('found')),estimate=peak,pickup=edge,missing=missing,
          currents_complete=bool(peak and active and not missing and not applied and not interrupted and
                   not any(parts[k].get('ma') is None for k in active)),verified=False))
    return dict(**{k:v for k,v in source.items() if k not in ('windings','trace')},feeds=output)


def study(d):
    motion=d['service_motion']
    parts={x['id']:x for x in d.get('power_components',[])}
    if not parts:return
    ensure(len(parts)==len(d['power_components']),'Повтор потребителя в ведомости тока')
    stock={q['id'] for q in d['coils']} - set(motion['summary']['omitted'])
    ensure(stock<=set(parts),'Катушки отсутствуют в расчёте нагрузки')
    rails=d['supply_map']
    scenarios=[dict(key=x['id'],title=x['title'],field=x['field'],trace=x['trace'],
                windings=x['winding_trace'],end=x['end']) for x in motion['cases']]
    scenarios.extend(dict(key=q['source']['run'],button=q['source']['button'],command=q['source']['command'],
                          title=q['title'],field=True,trace=q['signal_trace'],windings=q['winding_trace'],
                          end=q['end']) for q in motion.get('paths',()))
    if item:=d.get('service_load'):
        if 'delayed_trace' in item:
            scenarios.append(dict(key=item['config']['run'],title='Обычный заряд · расчётное разрешение',
                      field=True,trace=item['delayed_trace'],windings=item['windings'],end=item['duration'],
                      load_case=True))
    proposals=[*d.get('service_groups',{}).get('plans',()),*d.get('service_actuators',{}).get('drives',())]
    options=substitutions(proposals,parts,rails)
    bulbs=lamps(d,parts)
    ensure(not set(bulbs).intersection(options),'Один потребитель назначен контрольной лампой и катушкой')
    options.update(bulbs)
    from .panel_annunciation import sound
    buzzers=sound(d,parts)
    ensure(not set(buzzers)&set(options),'Повтор звуковой нагрузки')
    options.update(buzzers)
    from .panel_service_cutoff import bind
    cutoffs=bind(parts,d.get('service_actuators',{}).get('shunts',()))
    profiles=[profile(x,parts,options,stock,rails,cutoffs) for x in scenarios]
    cut=sorted({k for s in profiles if s['field'] for y in s['feeds'] for k in y['interrupted']})
    seen={k for s in profiles if s['field'] for y in s['feeds'] for k in y['observed']}
    unresolved=sorted(k for k in seen if parts[k].get('ma') is None and
                      not ('allowance_ma'in parts[k] or k in options))
    brief=dict(coils=len(stock),items=len(parts),profiles=len(profiles),sources=len(set(p['supply'] for p in parts.values())),
               eligible=len(options),used=len(seen.intersection(options)),lamps=len(bulbs),lit=len(seen.intersection(bulbs)),
               energized=len(stock&seen),audible=len(buzzers),sounding=len(seen.intersection(buzzers)),
               active=len(seen),interrupted=cut,unknown=len(unresolved),allowances=sum('allowance_ma'in parts[k] for k in seen),
               applied=False,verified=False)
    roster={k:dict(signal=q['signal'],supply=q['supply'],kind=q['kind'],ma=q.get('ma'),reserve=q.get('allowance_ma'),
             initial=q.get('pickup_ma') if q.get('pickup_ma') is not None else q.get('start_reference_ma'),
             initial_ms=q.get('pickup_ms'),plate=q.get('plate'))
            for k,q in parts.items()}
    return dict(summary=brief,sequences=profiles,options=options,missing=unresolved,roster=roster,cutoffs=cutoffs)
