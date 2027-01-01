"""Independent event ordering for the two-entry reference plant.

The plant uses A/B, Qa/Qb, Qc, K and PAR for measured physical states.
Command names instead come from the selected output and actuator assignments.
The timing envelope of a run is not an allowed maximum from a specification.
"""
from collections import Counter,defaultdict
from ...common import ensure,integer,string

NORMAL=('transfer',)
FAULT=('fast_stuck','cb_stuck','both_stuck','lost_watch')
SYNC=('sync','sync_path')


def validate(q,model):
    string(q['service'],180)
    if model is not None:ensure(model['duties'].get(q['service'],{}).get('class')=='tie',
                                 'Нужно назначение связи секций')
    if q['kind']=='tie_settings':
        for k in ('rated_a','phase_a','neutral_a'):integer(q[k],1,100000)
    if 'maximum_ms'in q:integer(q['maximum_ms'],1,10**7)


def events(row,zone,plant,profile):
    tie=plant['tie']
    drive=plant['breakers'][tie+'_CB']
    fast=plant['moves'][tie+'_FAST']
    key=plant['entry'][zone]
    back=plant['breakers'][key+'_CB']['close']
    contact='Q'+zone.lower()
    edges=defaultdict(list)
    status={}
    overlap=[]
    onset=None
    for event in row['trace']:
        t=event['t']
        for k,v in event['delta'].items():
            if bool(status.get(k,False))!=bool(v):edges[k,int(v)].append(t)
            status[k]=bool(v)
        if status.get('PAR') and onset is None:onset=t
        elif not status.get('PAR') and onset is not None:
            overlap.append(dict(begin=onset,end=t,ms=t-onset));onset=None
    if onset is not None:overlap.append(dict(begin=onset,end=None,ms=None))
    def after(signal,level=1,t=0):
        if t is None:return None
        return next((x for x in edges[signal,level] if x>=t),None)
    def before(*values):
        return all(v is not None for v in values)and all(a<=b for a,b in zip(values,values[1:]))
    opened=after(contact,0)
    loss=after(zone,0)
    command=after(drive['close'])
    pulse_end=after(drive['close'],0,command)
    duration=pulse_end-command if pulse_end is not None else None
    closed=after('Qc')
    pickup=after(fast)
    made=after('K')
    restored=after(zone,1,loss)
    request=after(back)
    recovery=after(contact,1,opened)
    start=after('PAR')
    end=after('PAR',0,start)
    release=after(fast,0,pickup)
    drop=after(drive['open'])
    q_off=after('Qc',0,closed)
    k_off=after('K',0,made)
    checks={
        'transfer':before(loss,opened,command,closed,pickup,made,restored),
        'pulse':duration is not None and duration>profile.ACCEPT_MS,
        'stable':all(status.get(k,False)==bool(v)for k,v in row['terminal'].items())}
    signal=None
    trigger=None
    action=[]
    short=None
    kind=row['kind']
    if kind in SYNC:
        checks['inhibited']=not overlap and request is None and status.get('Qc',False) and status.get('K',False)
    else:
        checks['return']=before(restored,request,recovery,start)
        checks['release']=before(start,release,end) and before(start,drop,end)
        checks['separation']=len(overlap)==1 and end is not None and not status.get('PAR')
        if start is not None and end is not None:
            short=end-start
            action=[k for k in ('K','Qc','Qa','Qb') if end in edges[k,0]]
        if kind in NORMAL:
            checks['remove_both']=before(start,k_off) and before(start,q_off) and set(action).issubset({'K','Qc'}) and bool(action)
        elif kind in ('fast_stuck','cb_stuck'):
            required='Qc' if kind=='fast_stuck' else 'K'
            checks['backup']=action==[required] and status.get('Qb',False)and status.get('Qa',False)
        elif kind in ('both_stuck','lost_watch'):
            signal='WATCH_FAIL' if kind=='both_stuck' else 'SPLIT_900'
            trigger=after(signal)
            cuts=[after(k,0,start) for k in ('Qa','Qb')]
            checks['reserve']=all(before(start,trigger,t) for t in cuts) and bool(action) and set(action).issubset({'Qa','Qb'})
            checks['stuck']=status.get('K',False) and status.get('Qc',False) and not status.get('Qa')and not status.get('Qb')
    return dict(case=row['case'],id=row['id'],kind=kind,profile=row['profile'],zone=zone,service=tie,
           signals=[drive['close'],fast,back,drive['open']]+([signal]if signal else []),
           stamps=dict(loss=loss,opened=opened,request=command,closed=closed,fast=pickup,made=made,
                       supply=restored,return_request=request,return_contact=recovery,begin=start,
                       fast_off=release,breaker_off=drop,reserve=trigger,end=end,q_off=q_off,k_off=k_off),
           parallel_ms=short,pulse_ms=duration,threshold_ms=profile.ACCEPT_MS,
           release_by=action,trigger=signal,checks=checks,intervals=overlap,
           original=row['passed'],ordered=bool(all(checks.values())),physical_approval=False)


def analyse(model,data):
    if not data.get('bench')or not data.get('plant'):return []
    from ...panel_electric import values
    cases={v.id:v for v in values(model,'rig')}
    profiles={v.id:v for v in values(model,'apparatus')}
    out=[]
    for r in data['bench']:
        if r['kind'] not in NORMAL+FAULT+SYNC:continue
        zone=getattr(cases[r['case']],'LOST',None)
        if zone not in ('A','B'):continue
        out.append(events(r,zone,data['plant'],profiles[r['profile']]))
    return out


def measure(q,model,data):
    service=q['service']
    if q['kind']=='tie_settings':
        line=model['duties'][service]
        resource=model['resources'].get(line.get('breaker_resource'),{})
        expected=[q[k]for k in ('rated_a','phase_a','neutral_a')]
        project=[line.get(k)for k in ('amps','trip','neutral')]
        card=[resource.get('limits',{}).get(k)for k in ('rated_amps','trip_a','neutral_a')]
        match=None if None in project+card else expected==project==card
        if any(v is not None and v!=target for triple in (project,card)for v,target in zip(triple,expected)):match=False
        return match,dict(service=service,tag=line.get('tag'),expected=expected,declared=project,card=card,
                        resource=line.get('breaker_resource'),verified=bool(resource.get('verified')),
                        physical_approval=False,units=['In A','Ir A','IrN A'])
    checks=q['kind']
    scope={'transfer_order':NORMAL,'transfer_sync':SYNC,'transfer_backup':FAULT,
           'parallel_time':NORMAL+FAULT}[checks]
    cases=[x for x in data.get('transfer_paths',())if x['kind']in scope and x['service']==service]
    profiles=sorted({x['profile'] for x in data.get('transfer_paths',())})
    known=Counter((x['zone'],x['profile'],x['kind'])for x in cases)
    gaps=[[a,p,k] for a in ('A','B')for p in profiles for k in scope if not known[a,p,k]]
    failed=[x['id']for x in cases if not x['original']or not x['ordered']]
    times=[x['parallel_ms']for x in cases if x['parallel_ms']is not None]
    passed=False if failed else None if not cases or gaps else True
    limit=q.get('maximum_ms')
    if checks=='parallel_time':
        if limit is None or len(times)!=len(cases):
            if passed is True:passed=None
        elif any(t>limit for t in times):passed=False
    return passed,dict(service=service,used=len(cases),failed=failed,profiles=profiles,gaps=gaps,
        classes=dict(Counter(x['kind']for x in cases)),maximum_ms=limit,physical_approval=False,
        minimum_observed_ms=min(times,default=None),maximum_observed_ms=max(times,default=None),
        observed_by_kind={k:dict(lo=min(v),hi=max(v)) for k in scope
            if (v:=[x['parallel_ms']for x in cases if x['kind']==k and x['parallel_ms']is not None])},
        directions=sorted({x['zone']for x in cases}),
        scope='Наблюдаемые режимы модели. Предел времени и исполнение аппарата требуют собственного основания.')
