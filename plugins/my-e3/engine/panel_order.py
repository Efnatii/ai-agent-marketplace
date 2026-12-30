"""Controlled pairwise skew of actually simultaneous discrete input edges."""
from .common import ensure
from . import formula as F


def prepare(q,model):
    t=q['at_ms']
    early=t-q['shift_ms']
    ensure(0<early<t,'Оставьте предысторию и укажите положительный сдвиг')
    pair=q['input'],q['second']
    ensure(pair[0]!=pair[1],'Команды должны различаться')
    case=model['scenarios'][q['case']]
    steps={s['t']:s['set'] for s in case['steps']}
    ensure(t in steps,'В указанное время нет события')
    for signal in pair:
        source=model['inputs'].get(signal)
        ensure(source and source['kind']!='analog','Укажите два дискретных входа')
        ensure(type(steps[t].get(signal))is bool,'Нужны два одновременных дискретных фронта')
        before=source.get('default',False)
        for when,states in steps.items():
            if when<t and signal in states:
                ensure(when<early,'Сдвиг пересечёт предыдущую запись входа '+signal)
                before=states[signal]
        ensure(type(before)is bool and before!=steps[t][signal],'Вход не изменился '+signal)
    stop=case.get('duration',max(*steps,*(r.get('until',r['t'])for r in case['expect'])))
    ensure(t<=q.get('until_ms',t)<=stop,'Наблюдение выходит за рамки исходного опыта')
    return case,steps,pair,early


def contrast(model,base,run,watched,earlier,at):
    """Compare only upstream state and directly observed bits at the same instant."""
    def frame(trial,point):
        signals={k:False for k in (*model['inputs'],*model['logic'])}
        for row in trial['trace']:
            if row['t']>point:break
            signals.update(row['delta'])
        return signals
    left=frame(base,at)
    right=frame(run,at)
    before=frame(run,earlier)
    cone=set(watched)
    trail=[]
    for name in reversed(model['order']):
        if name not in cone:continue
        cfg=model['logic'][name]
        for key in ('expr','reset'):
            if key in cfg:cone.update(F.names(F.parse(cfg[key])))
        if left[name]==right[name] and before[name]==right[name]:continue
        trail.append(dict(signal=name,role=cfg.get('behavior','comb'),base=int(left[name]),
                          early=int(before[name]),now=int(right[name]),
                          set=bool(F.ref(F.parse(cfg['expr']),right)),
                          reset=bool(F.ref(F.parse(cfg['reset']),right)) if 'reset'in cfg else None))
    return dict(at_ms=at,before_ms=earlier,signals=list(reversed(trail[:24])),total=len(trail),
                same_inputs=all(left[k]==right[k]for k in model['inputs']))


def pulse_quality(q,model,trials,early):
    """A joint inhibition test cannot replace a continuous-duration check."""
    from .panel_timefit import measure
    signal=q['output']
    observations=[]
    for first,run in trials:
        spec=dict(q,cases=[run['id']])
        _,record=measure(spec,model,dict(scenarios=[run]))
        segments=[x for x in record['segments'] if x['end']is None or x['end']>=early]
        seen=bool(segments)
        # A blocked request is correct for this prohibition. No credit is
        # awarded for the separate positive command-duration requirement.
        bad=next((x for x in segments if x['passed']is False),None)
        if q.get('unless'):
            cancel=F.parse(q['unless'])
            state=dict.fromkeys((*model['logic'],*model['inputs']),False)
            for row in run['trace']:
                state.update(row['delta'])
                if row['t']>=early and state[signal] and F.ref(cancel,state):
                    bad=dict(t=row['t'],reason='live_during_cancel')
                    break
        result=False if bad or not run.get('equivalents')else None if run.get('uncertain') or any(
              x['passed'] is None for x in segments) else True
        observations.append(dict(first=first,seen=seen,passed=result,segments=segments,violation=bad))
    flags=[s['passed']for s in observations]
    status=False if False in flags else None if None in flags else True
    return status,dict(case=q['case'],output=signal,shift_ms=q['shift_ms'],at_ms=q['at_ms'],
                       min_exclusive_ms=q['min_exclusive_ms'],max_ms=q.get('max_ms'),unless=q.get('unless'),
                       orders=observations,first_failed=next((r['violation']for r in observations if r['violation']),None),
                       scope='Проверка отсутствия недопустимого импульса от первого фронта до конца сценария. Блокировка без пуска не подтверждает длительность штатного пуска.')


def observe(q,model,data,cache=None):
    from .panel_sequence import simulate
    from .panel_contracts import reading
    from .panel_wired import Compiled
    case,steps,pair,early=prepare(q,model)
    base=next((c for c in data.get('scenarios',[])if c['id']==case['id']),None)
    if not base:return None,dict(missing=case['id'])
    t=q['at_ms']
    end=q.get('until_ms',t)
    physical='supply_map'in data
    key=case['id'],t,early,pair
    trials=cache.get(key) if cache is not None else None
    if trials is None:
        ctrl={k:data[k]for k in ('receivers','contacts','actions')}
        if physical:ctrl['_compiled']=Compiled(model,data)
        trials=[(None,base)]
        for ahead in pair:
            events={when:dict(s)for when,s in steps.items()}
            events.setdefault(early,{})[ahead]=events[t].pop(ahead)
            replay=dict(case,steps=[dict(t=when,set=v)for when,v in sorted(events.items())])
            trials.append((ahead,simulate(model,ctrl,replay)))
        if cache is not None:
            if len(cache)>=16:cache.pop(next(iter(cache)))
            cache[key]=trials
    if q['kind']=='pulse_order':return pulse_quality(q,model,trials,early)
    expr=q['must']
    watched=F.names(F.parse(expr))
    results=[]
    for ahead,run in trials:
        ok,obs=reading(run,expr,t,end)
        changes=[dict(t=r['t'],signal=s,value=r['delta'][s])for r in run['trace']
                 if early<=r['t']<=end for s in sorted(watched & r['delta'].keys())]
        aligned=run.get('equivalents')
        passed=False if ok is False or aligned is False else (ok if aligned else None)
        results.append(dict(first=ahead,passed=passed,reading=obs,aligned=aligned,
                            changes=changes[:24],total=len(changes)))
        if ahead and passed is False:
            results[-1]['contrast']=contrast(model,base,run,watched,early,obs.get('t',t))
    states=[r['passed']for r in results]
    status=False if False in states else (None if None in states else True)
    return status,dict(case=case['id'],signals=list(pair),shift_ms=q['shift_ms'],
                       model='wired'if physical else 'logic',
                       at_ms=t,until_ms=end,must=expr,orders=results,
                       sensitive=any(x is True for x in states)and any(x is False for x in states),
                       scope=('Проверка цепей назначения с картой питания. ' if physical else 'Проверка логики без аппаратного исполнения. ')+
                             'Наблюдение с момента обоих фронтов. Проверены одновременная подача и два опережения с заданным сдвигом.')
