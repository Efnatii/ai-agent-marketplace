"""Independent first-permitted-request monitor over recorded inputs and outputs.

No state of this monitor is supplied to the compiler, the physical net or the
simulator. A ticket ends at feedback, a declared cancellation or STOP. A
short pulse ending does not make the drive available. A rejected request must
have a new leading edge. An initial high is not such an edge.
"""
from collections import Counter
from . import formula as F
from .common import ensure,fields,integer,sequence,string

EVIDENCE=('claim','draw','denied','competitor','stop','feedback','retry','cancel','held','started')
CHANNEL_KEYS=('request','eligible','command','done')
CONDITIONS=('eligible','done','cancel')


def dependencies(q):
    names=F.names(F.parse(q['stop']))
    for lane in q['channels']:
        names=names|{lane['request'],lane['command']}
        if 'claim' in lane:names=names|{lane['claim']}
        for column in CONDITIONS:
            if column in lane:names=names|F.names(F.parse(lane[column]))
    return names


def validate(q,model):
    string(q['stop'],1000)
    cases=sequence(q['cases'],2000)
    for k in cases:string(k,200)
    ensure(len(set(cases))==len(cases),'Повтор опыта')
    if 'observe' in q:
        for x in sequence(q['observe'],len(EVIDENCE)):ensure(x in EVIDENCE,'Неизвестный вид наблюдения')
    lanes=sequence(q['channels'],24)
    ensure(len(lanes)>1,'Нужны как минимум две конкурирующие команды')
    if 'latency_ms'in q:integer(q['latency_ms'],0,10**7)
    if 'decision'in q:string(q['decision'],180)
    for lane in lanes:
        fields(lane,CHANNEL_KEYS,('cancel','claim'))
        for value in lane.values():string(value,1000)
        ensure(lane['command'] not in F.names(F.parse(lane['done'])),
               'Сама команда не может подтверждать исполнение')
        if model is not None:
            ensure(lane['request'] in model['inputs'],'Команда должна начинаться на первичном входе')
            ensure(lane['command'] in model['logic'],'Нужна наблюдаемая функция на выходе')
            if 'claim'in lane:ensure(lane['claim'] in model['logic'],'Нет признака занятости')
    for key in ('request','command'):
        ensure(len(set(r[key]for r in lanes))==len(lanes),'Повтор '+key)
    names=dependencies(q)
    if model is not None:
        ensure(not names-model['inputs'].keys()-model['logic'].keys(),'Неизвестный сигнал в условии очередности')
        ensure(set(cases)<=model['scenarios'].keys(),'Неизвестный опыт')
    # A simultaneous first press has no deterministic "first".
    ensure(q.get('tie','reject')in ('reject','listed'),'Укажите reject либо явный порядок listed')


def monitor(q,case,*,device_clock=False):
    lanes=q['channels']
    tags=[r['command']for r in lanes]
    terms=[{k:F.parse(r[k])for k in CONDITIONS if k in r} for r in lanes]
    stop=F.parse(q['stop'])
    watch=dependencies(q)
    state=dict.fromkeys(watch,False)
    owner=None
    started=None
    obligations=[]
    rejected=set()
    events=[]
    faults=[]
    evidence=Counter()
    blocked=[]
    shadow=[]
    def record(event,j=None,**extra):
        evidence[event]+=1
        events.append(dict(t=t,event=event,command=tags[j] if j is not None else None,**extra))
    def error(kind,j,at=None):
        faults.append(dict(t=t if at is None else at,event=kind,command=tags[j],owner=tags[owner] if owner is not None else None))
    for evt in case['trace']:
        t=evt['t']
        before=state.copy()
        changes=evt['delta']
        for k in watch & changes.keys():state[k]=bool(changes[k])
        up=lambda x:state[x] and not before[x]
        status=[{k:bool(F.ref(expr,state))for k,expr in r.items()} for r in terms]
        halted=bool(F.ref(stop,state))
        requests=[j for j,r in enumerate(lanes) if up(r['request']) and t>0]
        # No sample between the deadline and a late cancellation. Expire
        # the previous obligation before evaluating this event.
        if (started and not started['issued'] and not started['expired'] and
                'latency_ms'in q and t-started['t']>q['latency_ms']):
            started['expired']=True
            error('missing',owner,started['t']+q['latency_ms'])
        if halted:
            if owner is not None or requests or any(before[k] for k in tags):
                record('stop',owner)
            owner=None
        elif owner is not None:
            if status[owner].get('cancel'):
                record('cancel',owner)
                owner=None
            elif status[owner]['done']:
                record('feedback',owner)
                owner=None
        if started is not None and owner is None:
            if not started['issued'] and not halted and not status[started['index']].get('cancel'):
                error('feedback_without_command',started['index'])
            if not started['issued'] and not started['expired']:started['cancelled']=True
            started=None
        if owner is not None and started['issued'] and not state[tags[owner]]:
            if not started.get('held'):
                started['held']=t
                record('held',owner)
        permitted=[j for j in requests if status[j]['eligible'] and not status[j]['done'] and not status[j].get('cancel')]
        allowed=None
        if not halted and owner is None and permitted:
            if len(permitted)>1 and q.get('tie','reject')=='reject':record('draw',contenders=[tags[j] for j in permitted])
            else:allowed=permitted[0]
        for j in requests:
            r=lanes[j]
            if j==allowed:continue
            why=('stop' if halted else 'ineligible' if j not in permitted else
                 'occupied' if owner is not None else 'simultaneous')
            if owner is not None and j!=owner:record('competitor',j,holder=tags[owner])
            rejected.add(j)
            blocked.append(dict(command=tags[j],t=t,reason=why))
            record('denied',j,reason=why)
            if r.get('claim') and up(r['claim']):
                shadow.append(dict(t=t,signal=r['claim'],command=tags[j]))
        if allowed is not None:
            owner=allowed
            if allowed in rejected:
                record('retry',owner)
                rejected.discard(allowed)
            record('claim',owner)
            started=dict(command=tags[owner],index=owner,t=t,issued=False,expired=False,cancelled=False)
            obligations.append(started)
        for j,command in enumerate(tags):
            if halted and state[command]:
                error('active_at_stop',j)
            elif up(command):
                if owner!=j or started is None:error('stale' if j in rejected else 'unrequested',j)
                elif started['issued']:error('duplicate',j)
                else:
                    started.update(issued=True,latency_ms=t-started['t'])
                    record('started',j)
                    if 'latency_ms'in q and started['latency_ms']>q['latency_ms']:error('late',j)
        if sum(state[k] for k in tags)>1:
            for j,k in enumerate(tags):
                if state[k] and (owner is None or j!=owner):error('simultaneous_outputs',j)
        if (started and not started['issued'] and not started['expired'] and
                'latency_ms'in q and t-started['t']>=q['latency_ms']):
            started['expired']=True
            error('missing',owner)
    pending=[]
    if started and not started['issued'] and not started['expired']:
        if 'latency_ms'in q and case['duration']>=started['t']+q['latency_ms']:
            t=started['t']+q['latency_ms']
            error('missing',owner)
        else:pending.append(tags[owner])
    observed=bool(evidence['claim'] or evidence['denied'] or evidence['stop'])
    same=case.get('clock_replay',{}).get('matched') if device_clock else case.get('equivalents',True)
    passed=False if faults or (device_clock and same is False) else None if pending or not observed or case.get('uncertain') or not same else True
    return dict(case=case['id'],passed=passed,events=events,counts=dict(evidence),faults=faults,blocked=blocked,
                requests=obligations,awaiting_feedback=tags[owner]if owner is not None else None,
                unissued=pending,shadow_claims=shadow,physical_approval=False)


def evaluate(q,data):
    by_id={s['id']:s for s in data.get('scenarios',[])}
    rows=[monitor(q,by_id[k])for k in q['cases'] if k in by_id]
    counts=Counter()
    for r in rows:counts.update(r['counts'])
    missing=set(q.get('observe',()))-counts.keys()
    absent=set(q['cases'])-by_id.keys()
    passed=False if any(r['passed'] is False for r in rows) else (
        None if not rows or missing or absent or any(r['passed'] is None for r in rows) else True)
    failed=sorted({v['command']for r in rows for v in r['faults']})
    return passed,dict(counts=dict(counts),absent=sorted(absent),missing=sorted(missing),rows=rows,
            commands=[v['command']for v in q['channels']],signals=sorted(dependencies(q)),failed_outputs=failed,
            rule='first_permitted',tie=q.get('tie','reject'),physical_approval=False,
            scope='Порядок и запрет повтора по фронтам. Завершение движения и электрическое исполнение проверяются отдельно.')
