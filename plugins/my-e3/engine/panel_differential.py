"""Reproducible control experiments. Only primary stimuli can change.

Contract points are checked on both interpreters. Trace hashes, changed inputs,
cofactors, original expectations and held-out receiver effects remain distinct.
A probe has no setter for the compiled graph and cannot certify a contact.
"""
from collections import defaultdict
from copy import deepcopy
from .common import digest,ensure,fields,integer,sequence,string
from .panel_sequence import simulate


def dependencies(q):
    return ({p['input']for p in q['changes']}|{p['signal'] for p in q['observations']}|
            ({q['pair']['source'],q['pair']['sink']} if 'pair'in q else set()))


def validate(q,model):
    string(q['case'],180)
    used=set()
    times=[]
    for p in sequence(q['changes'],120):
        fields(p,('t','input','level'))
        integer(p['t'],1,10**7)
        times.append(p['t'])
        string(p['input'],180)
        ensure(type(p['level'])is bool,'В контрастном опыте задают дискретный уровень')
        ensure((p['input'],p['t'])not in used,'Две правки одного события')
        if model is not None:
            v=model['inputs'].get(p['input'])
            ensure(v and v['kind']!='analog','Можно изменять только объявленный дискретный вход')
        used.add((p['input'],p['t']))
    targets=set()
    for p in sequence(q['observations'],256):
        fields(p,('t','signal','base','trial'))
        integer(p['t'],0,10**7)
        string(p['signal'],180)
        ensure(all(type(p[k])is bool for k in ('base','trial')),'Нужны ожидаемые уровни обеих траекторий')
        ensure((p['signal'],p['t'])not in targets,'Повторная оценка одной точки')
        if model is not None:ensure(p['signal']in model['logic'],'Нужна фактическая функция модели')
        targets.add((p['signal'],p['t']))
    ensure(max(t for _,t in targets)>=max(times),'Оцените реакцию после последнего изменения')
    if 'same_inputs_at'in q:
        integer(q['same_inputs_at'],min(times),10**7)
        ensure(q['same_inputs_at']in {t for _,t in targets},'Нет наблюдения при сравнении входов')
    if 'pair'in q:
        step=q['pair']
        fields(step,('source','sink','from_ms','to_ms'))
        for k in ('source','sink'):string(step[k],180)
        integer(step['from_ms'],min(times),10**7)
        integer(step['to_ms'],step['from_ms']+1,10**7)
        ensure(all((step[k],step[t]) in targets for k in ('source','sink')for t in ('from_ms','to_ms')),
               'Укажите ожидаемые состояния обоих концов связи в двух точках')
        if model is not None:
            ensure([step['source'],step['sink']] in model['arcs'],'Нет направленной зависимости')
            ensure(model['logic'][step['sink']].get('behavior','comb')in ('comb','threshold'),
                   'Приёмнику с памятью нужна вся история')
    if model is None:return
    base=model['scenarios'].get(q['case'])
    ensure(base,'Неизвестный исходный сценарий')
    limit=max(base.get('duration',0),*(p['t']for p in base['steps']),*(p.get('until',p['t'])for p in base['expect']))
    ensure(max(t for _,t in targets)<=limit,'Проверка за пределами исходного опыта')
    if base.get('field'):
        # The closed-loop solver owns plant feedback. Stimulate the operator,
        # never a returned position, its supply or an autonomous transition.
        ensure(all(model['inputs'][p['input']]['kind']=='button'for p in q['changes']),
               'На замкнутом стенде меняют только командные кнопки')


def changed(case,changes):
    trial=deepcopy(case)
    edits={p['t']:p['set']for p in trial['steps']}
    ensure(len(edits)==len(trial['steps']),'У сценария неоднозначный момент внешнего воздействия')
    for p in changes:
        edits.setdefault(p['t'],{})[p['input']]=p['level']
    trial['steps']=[dict(t=t,set=row)for t,row in sorted(edits.items())]
    return trial


def analyse(q,model,left,right):
    from .panel_differential_events import inspect
    by_time=[]
    for case in (left,right):
        steps={}
        for p in case['trace']:steps.setdefault(p['t'],{}).update(p['delta'])
        by_time.append(steps)
    pre=defaultdict(set)
    for u,v in model['arcs']:pre[v].add(u)
    checkpoints=defaultdict(list)
    for point in q['observations']:checkpoints[point['t']].append(point)
    drivers={p['input'] for p in q['changes']}
    times=sorted(set(by_time[0])|by_time[1].keys()|checkpoints.keys())
    stimuli=set(model['inputs'])
    watching=drivers|{v['signal']for v in q['observations']}
    a,b={},{}
    first={}
    samples=[]
    events=[]
    link=q.get('pair')
    views=[]
    disturbed=set()
    extra=set()
    equal=None
    for t in times:
        a.update(by_time[0].get(t,{}))
        b.update(by_time[1].get(t,{}))
        named=by_time[0].get(t,{}).keys()|by_time[1].get(t,{}).keys()
        def pair(k):return [int(a.get(k,False)),int(b.get(k,False))]
        for k in named:
            if a.get(k,0)!=b.get(k,0):first.setdefault(k,t)
        if 'field' not in model['scenarios'][q['case']]:
            extra.update((named&stimuli&first.keys())-drivers)
        changes={k:pair(k)for k in sorted(named&watching)}
        if changes:events.append(dict(t=t,levels=changes))
        if t==q.get('same_inputs_at'):
            equal=sorted(k for k in stimuli if a.get(k,0)!=b.get(k,0))
        if link and link['from_ms']<=t<=link['to_ms']:
            signals=pre[link['sink']]|{link['sink']}
            if t>link['from_ms']:
                disturbed.update((signals&by_time[1].get(t,{}).keys())-{link['source'],link['sink']})
            if t in (link['from_ms'],link['to_ms']):
                views.append({k:int(b.get(k,False))for k in sorted(signals)})
        for point in checkpoints.get(t,()):
            k=point['signal']
            observed=pair(k)
            expected=[int(point['base']),int(point['trial'])]
            samples.append(dict(t=t,signal=k,observed=observed,expected=expected,
                passed=observed==expected,diverged_at_ms=first.get(k),
                companions_now=sorted(x for x in pre[k]if pair(x)[0]!=pair(x)[1]),
                companions_before=sorted(pre[k]&first.keys())))
    influenced=sorted(drivers&first.keys())
    comparable=bool(left['passed'] and left.get('equivalents') and right.get('equivalents')
                    and not left.get('uncertain') and not right.get('uncertain') and not extra
                    and set(influenced)==drivers)
    same=equal==[] if equal is not None else None
    outcome=bool(all(s['passed']for s in samples)and same is not False) if comparable else None
    pair_check=None
    if link:
        ok=not disturbed and len(views)==2 and all(views[0][link[k]]!=views[1][link[k]]for k in ('source','sink'))
        pair_check=dict(**link,states=views,disturbed=sorted(disturbed),trial_paired=bool(ok and comparable))
        if comparable and not ok:outcome=False
    changed_expectations=[dict(t=r['t'],expr=r['expr'])for r in right.get('checks',())if not r['passed']]
    return outcome,dict(case=q['case'],changes=q['changes'],points=samples,events=events,pair=pair_check,
        signals=sorted(watching),divergences=inspect(q,model,by_time),comparable=comparable,inputs_changed=influenced,
        other_inputs=sorted(extra),same_inputs_at=q.get('same_inputs_at'),same_inputs=same,
        unequal_at_checkpoint=equal,initial_passed=left['passed'],
        trial_original_failed=changed_expectations,unexpected=sorted({p['signal']for p in samples if not p['passed']}),
        traces=[digest(r['trace'])for r in (left,right)],physical_approval=False,
        scope='Реакция на заданные внешние события. Проверены два исполнения модели. Сохранены расхождения с ожиданиями исходного опыта.')


def observe(q,model,data,cache=None):
    base=model['scenarios'][q['case']]
    left=next((x for x in data.get('scenarios',())if x['id']==q['case']),None)
    if left is None:return None,dict(case=q['case'],reason='missing')
    cache={}if cache is None else cache
    key=('contrast',q['case'],digest(q['changes']))
    if key not in cache:
        ctrl={k:data[k]for k in ('actions','contacts','receivers')}
        if 'wire_contacts'in data:
            from .panel_wired import Compiled
            if 'contrast_wiring' not in cache:cache['contrast_wiring']=Compiled(model,data)
            ctrl['_compiled']=cache['contrast_wiring']
        trial=changed(base,q['changes'])
        cache[key]=simulate(model,ctrl,trial)
    return analyse(q,model,left,cache[key])
