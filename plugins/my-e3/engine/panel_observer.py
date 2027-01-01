"""Versioned acceptance of ordered plant events.

The original point and all stimuli stay in the source module. A reviewed
observation can move that exact assertion to a plant event. It cannot remove
its predicate. Command, motion, and the change in electrical connectivity
are distinct observations, including when they share a timestamp.
"""
from collections import defaultdict
from copy import deepcopy

from . import formula as F
from .common import digest,ensure,fields,integer,now,string

MATCH_FIELDS={
    'request': {'duty':str,'close':bool},
    'motion': {'duty':str,'close':bool,'welded':bool},
    'command': {'duty':str,'role':str,'to':bool},
    'switch': {'duty':str,'role':str,'position':bool},
    'parallel': {'active':bool},
}


def validate(model,rule,case):
    fields(rule,('case','from_ms','until_ms','previous','chain'))
    ensure(case['id']==rule['case'] and case.get('field'),'Нужен сценарий с обратной связью от объекта')
    old=rule['previous']
    fields(old,('t','expr'))
    integer(old['t'],0,10**7)
    ensure(case['expect'].count(old)==1,'Предыдущий критерий отсутствует или неоднозначен')
    begin=integer(rule['from_ms'],0,old['t'])
    stop=max([case.get('duration',0),*[s['t'] for s in case['steps']],
              *[s.get('until',s['t']) for s in case['expect']]])
    integer(rule['until_ms'],max(begin+1,old['t']),stop)
    ensure(type(rule['chain']) is list and 2<=len(rule['chain'])<=32,'Нужна последовательность разных событий')
    keys=set()
    env=model['inputs'].keys() | model['logic'].keys()
    preserve=False
    for step in rule['chain']:
        fields(step,('title','when','expr'),('hold','later','maintain'))
        string(step['title'],140)
        for key in ('hold','later'):
            ensure(type(step.get(key,False))is bool,'Нужен логический признак '+key)
        actual=step['when']
        ensure(isinstance(actual,dict) and isinstance(actual.get('event'),str) and
               actual['event']in MATCH_FIELDS,'Неизвестный вид события объекта')
        required=MATCH_FIELDS[actual['event']]
        fields(actual,('event',*required))
        for key,kind in required.items():
            ensure(type(actual[key]) is kind,'Неверный тип события '+key)
        if 'duty'in actual:
            ensure(actual['duty']in model['duties'],'В наблюдении указана неизвестная служба')
        key=digest(actual)
        ensure(key not in keys,'Повтор ссылки на одно событие')
        keys.add(key)
        used=F.names(F.parse(step['expr']))
        ensure(used and set(used)<=env,'Проверьте сигналы наблюдения')
        if 'maintain' in step:
            needed=F.names(F.parse(step['maintain']))
            ensure(needed and set(needed)<=env and not step.get('hold'),'Недопустимое условие непрерывности')
        preserve=preserve or step['expr']==old['expr']
    ensure(preserve,'Прежнее логическое условие обязательно проверить в момент события')


def bind(model,intent):
    """Attach criteria only after source schema validation, never from a stimulus."""
    bound=set()
    for entry in intent.get('observer_log',[]):
        for rule in entry['rules']:
            name=rule['case']
            case=model['scenarios'].get(name)
            ensure(case and name not in bound,'Привязка наблюдения к сценарию не найдена или повторена')
            validate(model,rule,case)
            before=rule['previous']
            point={**before,'review':entry['fingerprint']}
            remaining=[r for r in case['expect']if r!=before]
            model['scenarios'][name]=dict(case,expect=remaining,_observation=rule,_historical=point)
            bound.add(name)


def observe(rule,records,history,signals,initial):
    """Require one occurrence of every event in the window. No matching by nearest time."""
    start=rule['from_ms']
    stop=rule['until_ms']
    sequence=rule['chain']
    window=[(j,q) for j,q in enumerate(records) if start<=q['t']<=stop]
    rows=[]
    for step in sequence:
        selector=step['when']
        matches=[(j,q) for j,q in window if all(type(q.get(k))is type(v) and q.get(k)==v for k,v in selector.items())]
        index,found=matches[0] if matches else (None,None)
        rows.append(dict(title=step['title'],when=selector,expr=step['expr'],occurrences=len(matches),
                         ordinal=index,observed_ms=found['t']if found else None))
    snapshots=defaultdict(list)
    for frame in history:snapshots[frame['t']].append(frame['delta'])
    for row in rows:
        if row['ordinal']is not None:snapshots[row['observed_ms']]
    state={s:bool(initial.get(s,False)) for s in signals}
    values={}
    for t,changes in sorted(snapshots.items()):
        for delta in changes:
            state.update({k:bool(v) for k,v in delta.items() if k in signals})
        if start<=t<=stop:values[t]=state.copy()
    checks=[]
    for i,(step,row) in enumerate(zip(sequence,rows)):
        t=row['observed_ms']
        prior=rows[i-1] if i else None
        reasons=[]
        if not row['occurrences']:reasons.append('missing_event')
        elif row['occurrences']!=1:reasons.append('multiple_events')
        if prior and t is not None:
            a=prior['observed_ms']
            if a is None or t<a or row['ordinal']<=prior['ordinal'] or (step.get('later') and t==a):
                reasons.append('order')
            if a is not None:row['elapsed_ms']=t-a
        sample=values.get(t)
        expr=F.parse(step['expr'])
        names=sorted(F.names(expr))
        bad_at=None
        if sample is not None:
            if not F.ref(expr,sample):reasons.append('condition')
            if step.get('hold') or step.get('maintain'):
                held=F.parse(step.get('maintain',step['expr']))
                end=rows[i+1]['observed_ms'] if i+1<len(rows) else stop+1
                if end is None:reasons.append('missing_end')
                else:
                    bad_at=next((u for u,v in values.items() if t<=u<end and not F.ref(held,v)),None)
                    if bad_at is not None:reasons.append('interrupted')
        row.update(passed=not reasons,reasons=reasons,interrupted_ms=bad_at,
                   state={n:sample[n] for n in names} if sample is not None else {})
        witness=bad_at if bad_at is not None else t
        if 'maintain' in step:
            held=F.parse(step['maintain'])
            seen_at=bad_at if bad_at is not None else t
            stable=bad_at is None and t is not None and 'missing_end' not in reasons and 'order' not in reasons
            checks.append(dict(t=stop if seen_at is None else seen_at,expr=step['maintain'],
                               passed=stable,event_index=i,event_title=step['title'],observed_ms=t,
                               reason=[] if stable else reasons,
                               state={k:values[seen_at][k]for k in sorted(F.names(held))} if seen_at is not None else {}))
        checks.append(dict(t=stop if witness is None else witness,expr=step['expr'],passed=row['passed'],
                           state={k:values[witness][k]for k in names}if witness is not None else {},
                           event_index=i,event_title=step['title'],reason=reasons,observed_ms=t))
    return dict(passed=all(r['passed'] for r in rows),events=rows,
                from_ms=start,until_ms=stop,comparison_only=rule['previous'],check_id=digest(rule)),checks


def apply(case,records,history,initial):
    rule=case['_observation']
    names=set().union(*(F.names(F.parse(step[k])) for step in rule['chain'] for k in ('expr','maintain') if k in step))
    report,checks=observe(rule,records,history,names,initial)
    old=case['_historical']
    state=defaultdict(bool,initial)
    for frame in history:
        if frame['t']>old['t']:break
        state.update({k:bool(v) for k,v in frame['delta'].items()})
    expr=F.parse(old['expr'])
    report['previous']=dict(**old,passed=bool(F.ref(expr,state)),use='comparison',
                            state={n:state[n] for n in sorted(F.names(expr))})
    report['case']=case['id']
    return report,checks,names


def accept(name,parent,impact,proof,owner,evidence,note,rules,*,authority=None):
    """Record an explicit, narrowly scoped owner instruction. No general test editing."""
    from .panel_authority import OWNER
    from .panel_project import base,write
    from .panel_rules import join
    ensure(authority is OWNER,'Замена критерия требует решения владельца')
    for s in (owner,evidence,note):string(s,1000)
    old,tag,_=base(name,parent,note,impact)
    ensure(old['kind']=='assembly' and not old.get('study'),'Нужно собранное изделие')
    ensure(proof==tag['fingerprint'],'Перечитайте отпечаток опытной редакции')
    ensure(type(rules)is list and 0<len(rules)<=64,'Нужен список проверяемых замен')
    item=deepcopy(old)
    entry=dict(from_revision=parent,fingerprint=proof,parent_digest=digest(old),rules=rules,owner=owner,
               evidence=evidence,note=note,time=now(),approval=False)
    item.setdefault('observer_log',[]).append(entry)
    join(item)
    return write(name,parent,item,note,authority=OWNER,observation=entry,approval=False)
