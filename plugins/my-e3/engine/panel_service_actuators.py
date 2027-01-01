"""Local end devices in selected service sequences. No invented trips, inferred remote loads or forced states."""
from .panel_group_contacts import choices,rating
from .panel_rules import VOLTAGES
from .panel_inputgroups import shared_release
from .panel_service_cutoff import contacts,segments
from .common import ensure


def intervals(trace,signal,feed,until):
    """The command is observable only while the source is up. Zero time is a valid first edge."""
    a=b=False
    start=None
    result=[]
    for row in trace:
        a=bool(row['delta'].get(signal,a))
        b=bool(row['delta'].get(feed,b))
        t=row['t']
        if start is None and a and b:start=t
        if start is not None and not (a and b):
            result.append(dict(start=start,end=t,ms=t-start,initial=start==0,pending=False))
            start=None
    if start is not None:
        result.append(dict(start=start,end=until,ms=until-start,initial=start==0,pending=True))
    return result


def traces(motion):
    """A continuation already includes its prefix. Count each real command sequence once."""
    joined={q['source']['run'] for q in motion.get('paths',())}
    for q in motion['cases']:
        if q['field'] and q['id'] not in joined:
            yield q['id'],q['title'],q['trace'],q['end']
    for q in motion.get('paths',()):
        yield q['source']['run'],q['title'],q['signal_trace'],q['end']


def catalog_pair(duty,part,spec,limits,cmd,control,net):
    device=part['id']
    poles=sorted((r for r in net['arcs'] if r.get('device')==device),key=lambda x:x.get('pole',0))
    if (not poles or len(poles)!=duty.get('poles') or not duty.get('amps') or
           any(r['kind']!='contactor' or not r.get('when') for r in poles) or
           len({r.get('gate') for r in poles})!=1 or part.get('auxiliaries') or
           not {'dc','coil_v','open_ms','make_ms'}<=limits.keys() or
           control.get('domain')!='DC24' or limits['coil_v']!=24 or not limits['dc']):return
    member=dict(id=device,command=cmd['signal'],source=cmd['supply'],pair=[cmd['request'],cmd['back']],
        response=spec['id'],article=spec.get('article') or part.get('candidate'),
        amps=duty['amps'],poles=[dict(arc=q['id'],left=q['left'],right=q['right']) for q in poles],
        dc=True,coil_v=24,make_ms=limits['make_ms'],open_ms=limits['open_ms'])
    candidates=[]
    for card in choices():
        item=rating(card,[member],[])
        # The AC-1 comparison is a thermal screen only. Neither an IT circuit
        # nor a downstream converter automatically qualifies as an AC-1 load.
        item.update(begin_w=card['begin_w'],hold_w=card['hold_w'],amps=card['rated_ac1_a'],
                    table_volts=card.get('rating_v',[]),make_ms=card['make_ms'],open_ms=card['open_ms'],
                    arc_ms=card.get('arc_ms'),additional=len(card.get('components',[])))
        candidates.append(item)
    accepted=[x for x in candidates if x['matched']]
    result=dict(members=[member],matched=bool(accepted),options=candidates,selected=None,
                duty=duty['id'],domain=duty['domain'],qualified=False,approval=False)
    if not accepted:return result
    best=min(accepted,key=lambda x:(x['hold_w'],x['begin_w'],x['additional'],x['article']))
    card=next(c for c in choices() if c['article']==best['article'])
    for a,b in zip(member['poles'],card['nominal_poles']):a['pins']=b
    result.update(selected=best['article'],card=card)
    return result


def shunt_record(m,item,duty,cmd,feed,samples,hz):
    """Attach data only for the very same ordered accessory and associated breaker."""
    ext=m['resources'].get(item.get('release_resource'),{})
    spec=ext.get('require',{})
    if (not ext.get('article') or ext.get('article')!=item.get('release') or
        spec.get('duty')!=duty['id'] or spec.get('model')!=item.get('candidate') or
        spec.get('kind')!='RELEASE_AC' or spec.get('ac') is not True):return
    profile=shared_release(ext['article'])
    v=VOLTAGES.get(feed['domain'])
    limits=ext.get('limits',{})
    if not (profile and profile.get('ac_pulse') and feed['domain'].startswith('AC') and
            v and limits.get('low_v',v+1)<=v<=limits.get('high_v',v-1)):return
    q=profile['ac_pulse']
    if hz not in q['frequency_hz'] or not q['range_v'][0]<=v<=q['range_v'][1]:return
    cutoff=contacts(m,item,duty,profile.get('cutoff'))
    rows=[]
    for source,title,events,end in samples:
        for pulse in intervals(events,cmd['signal'],cmd['supply'],end):
            rows.append(dict(source=source,title=title,**pulse,
                 coil=segments(events,cutoff,pulse) if cutoff else None,
                 duration_ok=True if pulse['ms']>=q['min_ms'] else None if pulse['pending'] or pulse['initial'] else False))
    return dict(duty=duty['id'],signal=cmd['signal'],device=item['id'],article=ext['article'],
                model=item['candidate'],supply=cmd['supply'],v=v,profile=q,cutoff=cutoff,
                output=[cmd['request'],cmd['back']],events=rows,
                hold_ma=None,physical_current=None,approval=False)


def study(m,d):
    network=d.get('network',{})
    samples=list(traces(d['service_motion']))
    commands={q['signal']:q for q in d['circuits']}
    taken={y['id'] for p in d.get('service_groups',{}).get('plans',()) for y in p['members']}
    drives=[]
    shunts=[]
    for action in d.get('actions',[]):
        signal=action.get('sender')
        dest=action.get('receiver')
        role=action.get('role')
        if role not in ('allow','shunt') or dest not in m['duties']:continue
        duty=m['duties'][dest]
        cmd=commands.get(signal,{})
        feed=d.get('supply_map',{}).get(cmd.get('supply'),{})
        if (not cmd.get('closed_supply') or not cmd.get('back') or not feed.get('found') or
                feed.get('pair')!=[cmd['source'],cmd['back']] or
                m['logic'].get(signal,{}).get('target')!=dest):continue
        devices=[x for x in network.get('devices',()) if x.get('service')==dest]
        if role=='shunt':
            for unit in devices:
                if unit.get('kind')!='breaker':continue
                record=shunt_record(m,unit,duty,cmd,feed,samples,d.get('rated_power',{}).get('frequency_hz'))
                if record:
                    actual={x['id']:x for x in d.get('wire_contacts',[]) if x['output']==signal}
                    record['unmapped']=[k for k in cmd.get('points',[]) if not actual.get(k,{}).get('pins')]
                    shunts.append(record)
            continue
        if duty.get('domain') not in ('AC220IT','AC240'):continue
        machines=[x for x in devices if x.get('kind')=='contactor']
        specs=[q for q in m.get('resources',{}).values() if q.get('category')=='switch_response'
               and q['require'].get('duty')==dest and q['require'].get('kind')==role]
        if len(machines)!=1 or len(specs)!=1 or machines[0]['id'] in taken:continue
        item=catalog_pair(duty,machines[0],specs[0],specs[0]['limits'],cmd,feed,network)
        if item is None:continue
        item['events']=[dict(source=source,title=title,**p) for source,title,log,end in samples
                        for p in intervals(log,signal,cmd['supply'],end)]
        drives.append(item)
        taken.add(machines[0]['id'])
    ensure(len({s['device'] for s in shunts})==len(shunts),'Две команды назначены одной катушке расцепителя')
    if drives or shunts:
        return dict(drives=drives,shunts=shunts,summary=dict(drives=len(drives),shunts=len(shunts),
                    proposed=sum(q['matched'] for q in drives),pulses=sum(len(q['events']) for q in shunts),
                    short=sum(p['duration_ok'] is False for q in shunts for p in q['events']),approval=False))
