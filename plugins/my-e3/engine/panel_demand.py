"""Event-based loads of the actual selected hardware.

Compute the sum before taking maxima. Rectangular pickup over [t,t+duration)
is used only for declared peaks. No unknown peak is certified as zero.
"""
from collections import defaultdict
from .panel_rules import VOLTAGES


def components(m,data):
    bodies={q['id']:q for q in data.get('bodies',[])}
    for coil in data.get('coils',[]):
        body=bodies[coil['id']]
        card=m['resources'].get(body.get('candidate'),{})
        a=card.get('limits',{})
        ma=coil['ma']
        peak=a.get('peak_a')
        yield dict(id=coil['id'],kind='coil',signal=coil['driver'],supply=coil['supply'],
                   invert=coil['invert'],ma=ma,pickup_ma=1000*peak if peak is not None else None,
                   pickup_ms=a.get('peak_ms'),basis=body.get('candidate'),verified=coil.get('verified',False))
    circuits={x['signal']:x for x in data.get('circuits',())}
    from .panel_physical import source_for
    for key,q in m['logic'].items():
        rail=q.get('supply')
        if not rail and q.get('role')=='indicator':
            # The compiled positive-presence pilot has no separate control supply.
            # Require the same rail in the formal predicate and physical circuit.
            feed=data.get('supply_map',{})
            actual=circuits.get(key,{})
            inferred=source_for(q,feed)
            if inferred and actual.get('supply')==inferred and feed[inferred].get('found'):
                rail=inferred
        if not rail:continue
        if key in m.get('signal_devices',{}) or 'load_ma'in q or q.get('target') or q['role']=='indicator':
            yield dict(id='LOAD.'+key,signal=key,kind='load',supply=rail,
                       invert=False,ma=q.get('load_ma'),pickup_ma=q.get('pickup_ma'),
                       pickup_ms=q.get('pickup_ms'),basis=q['refs'],verified=False,
                       **({'annunciation':m['signal_devices'][key]} if key in m.get('signal_devices',{}) else {}),
                       direct_supply=not bool(q.get('supply')))
    for part in list(data.get('phase_monitors',()))+[
            x for x in data.get('shared_monitors',()) if x.get('auxiliary')]:
        p=part['auxiliary']
        if p['kind']=='dc':
            yield dict(id='MEASURE.'+part['signal'],signal=p['signal'],supply=p['signal'],
                       kind='meter',invert=False,ma=1000*p['watts']/p['nominal_v'],
                       pickup_ma=None,pickup_ms=None,basis=part['article'],verified=False)
    if data.get('protocol_outputs'):
        from .panel_communication_load import components as interfaces
        yield from interfaces(m,data)
    for q in data.get('cell_plan',[]):
        if not q['ms'] or not q['volts']:continue
        dev=(q.get('device') or {}).get('device')
        card=m['resources'].get(dev,{})
        lim=card.get('limits',{})
        value=lim.get('watts' if q['volts']==24 else 'VA')
        yield dict(id=q['id'],kind='timer',signal=q['supply'],supply=q['supply'],
                   invert=False,ma=value*1000/q['volts'] if value is not None else None,
                   pickup_ma=lim.get('peak_a')*1000 if 'peak_a' in lim else None,
                   pickup_ms=lim.get('peak_ms'),basis=dev,verified=card.get('verified',False))


def profile(rail,items,case,*,nominal=False):
    active={}
    used=set()
    flags={}
    events=[]
    finish=case['duration']
    for i,frame in enumerate(case['trace']):
        t=frame['t']
        flags.update(frame['delta'])
        if not flags.get(rail):
            active.clear()
            continue
        for item in items:
            k=item['id']
            if bool(flags.get(item['signal']))!=item['invert']:
                used.add(k)
                if k not in active:active[k]=(item,t)
            else:active.pop(k,None)
        if not active:continue
        end=case['trace'][i+1]['t'] if i+1<len(case['trace']) else finish
        # Inside an interval only the ends of known pickup pulses can change current.
        changes={t}|{s+p['pickup_ms'] for p,s in active.values() if p['pickup_ms'] and t<s+p['pickup_ms']<end}
        times=sorted(changes)+[end]
        for when,until in zip(times,times[1:]):
            running=0.;est=0.;unknown=0;unsized=0;surge=[]
            allowance=0.;supplemented=0;edge=0.;simultaneous=[];prior={};overlap=0.
            for comp,start in active.values():
                a=comp['ma'];delta=comp['pickup_ms'];pulse=comp['pickup_ma']
                if a is None:
                    unknown+=1
                    if 'allowance_ma'in comp:
                        allowance+=comp['allowance_ma']
                        supplemented+=1
                        if 'start_reference_ma'in comp:
                            delta_i=comp['start_reference_ma']-comp['allowance_ma']
                            if when==start:
                                edge+=delta_i
                                simultaneous.append(comp['id'])
                            elif not nominal and start>case['trace'][0]['t']:
                                prior[comp['id']]=when-start
                                overlap+=delta_i
                else:running+=a
                if pulse is None or delta is None:
                    unsized+=1
                    if a is not None:est+=a
                elif when-start<delta:
                    est+=pulse
                    surge.append(comp['id'])
                elif a is not None:est+=a
            events.append(dict(t=when,end=until,case=case['id'],steady_ma=round(running,6),
                               design_ma=round(running+allowance,6),additional=supplemented,
                               unresolved=unknown-supplemented,edge_ma=round(running+allowance+edge,6),
                               coincident=sorted(simultaneous),initial=when==case['trace'][0]['t'],
                               overlap_if_longer_ms=prior if simultaneous else {},
                               stress_ma=round(est+allowance+edge+(overlap if simultaneous else 0),6),
                               envelope_ma=round(est,6),active=len(active),missing=unknown,
                               missing_pickup=unsized,pickup=sorted(surge)))
    return events,used


def evaluate(m,data):
    by=defaultdict(list)
    from .panel_consumers import assign
    flat,ports,questions=assign(m,data,list(components(m,data)))
    for c in flat:by[c['supply']].append(c)
    cases=[]
    summary=[]
    for rail,items in sorted(by.items()):
        info=data['supply_map'].get(rail)
        if not info:continue
        supply=info['source']
        volts=VOLTAGES[info['domain']]
        plan=next((p for p in data['network'].get('banks',[])if supply in (p['bus'],p['id'])),None)
        limit=plan['selected'] if plan else {}
        maximum_a=limit.get('continuous_ma')
        maximum_peak=limit.get('peak_ma')
        used=set()
        local=[]
        for case in data.get('scenarios',()):
            rows,active=profile(rail,items,case,nominal=bool(m.get('operating_scope')))
            if not rows:continue
            used.update(active)
            peak=max(rows,key=lambda r:r['envelope_ma'])
            cont=max(rows,key=lambda r:r['steady_ma'])
            # Enforce a minimum recovery at continuous rating before restarting
            # the duration credit. Never renew a peak window at each command edge.
            interval=None
            excess=0
            violated=[]
            if limit:
                for q in rows:
                    if q['steady_ma']>maximum_a:violated.append(dict(reason='steady_ma',**q))
                    if q['envelope_ma']>maximum_peak:violated.append(dict(reason='peak_ma',**q))
                    if q['envelope_ma']>maximum_a:
                        if not interval or interval[1]<q['t']:
                            interval=[q['t'],q['end']]
                        else:interval[1]=q['end']
                        excess=max(excess,interval[1]-interval[0])
                        if excess>limit['peak_ms']:violated.append(dict(reason='peak_ms',**q))
                    else:interval=None
            row=dict(supply=rail,case=case['id'],peak=peak,steady=cont,over_ms=excess,
                     design=max(rows,key=lambda r:r['design_ma']),
                     edge=max((r for r in rows if r['coincident'] and not r['initial']),key=lambda r:r['edge_ma'],default=None),
                     overlap=max((r for r in rows if r['overlap_if_longer_ms']),key=lambda r:r['stress_ma'],default=None),
                     missing=any(p['missing']for p in rows),
                     missing_pickup=any(p['missing_pickup']for p in rows),first=violated[0]if violated else None)
            local.append(row)
            cases.append(row)
        peak=max((x['peak'] for x in local),key=lambda r:r['envelope_ma'],default=None)
        cont=max((x['steady'] for x in local),key=lambda r:r['steady_ma'],default=None)
        design=max((r['design']for r in local),key=lambda x:x['design_ma'],default=None)
        edge=max((r['edge']for r in local if r['edge']),key=lambda x:x['edge_ma'],default=None)
        overlap=max((r['overlap']for r in local if r['overlap']),key=lambda x:x['stress_ma'],default=None)
        rated=[c['id'] for c in items if 'allowance_ma'in c]
        gaps=sorted(q['id']for q in items if q['ma']is None)
        surge_gaps=sorted(q['id']for q in items if q['pickup_ma']is None or q['pickup_ms']is None)
        missed=sorted(set(x['id']for x in items)-used)
        fail=next((r['first']for r in local if r['first']),None)
        conflicts=[q for q in questions if q.get('supply')==rail]
        full=bool(peak and limit and not gaps and not surge_gaps and not missed and not conflicts)
        summary.append(dict(supply=rail,source=supply,volts=volts,items=len(items),seen=len(used),unseen=missed,
            design=design,edge=edge,overlap=overlap,rated=sorted(rated),outstanding=sorted(set(gaps)-set(rated)),
            reference_only=sorted(c['id']for c in items if c.get('value_kind')=='other_voltage'),
            terminals=[p['command'] for p in ports if p['feed']==rail],conflicts=conflicts,
            design_scope='Рабочая оценка по паспортам. Для привода зарезервирован рабочий предел при наличии питания. Влияние предыдущего пуска зависит от его длительности. Пуск не подтверждён.',
            peak=peak,steady=cont,no_ma=gaps,no_peak=surge_gaps,unverified=sum(not x['verified']for x in items),
            maximum_ma=maximum_a,maximum_pickup_ma=maximum_peak,first=fail,
            passed=False if fail else True if full else None,
            scope='Одновременные состояния сценариев. Пуск учитывается только по заданным характеристикам.'))
    return dict(power_components=flat,power_cases=cases,load_envelope=summary,
                actuator_ports=ports,power_assignment_issues=questions)


def attach(m,results,totals):
    results.update(evaluate(m,results))
    totals['demand']=dict(rails=len(results['load_envelope']),
        ports=len(results['actuator_ports']),assignments=len(results['power_assignment_issues']),
        consumers=len(results['power_components']),
        design_ratings=sum(len(x['rated']) for x in results['load_envelope']),
        missing_operating=sum(len(x['outstanding']) for x in results['load_envelope']),
        critical=[x['supply']for x in results['load_envelope']if x['passed']is False],
        unknown=[x['supply']for x in results['load_envelope']if x['passed']is None])
    totals['passed']=bool(totals['passed'] and not totals['demand']['critical'])
