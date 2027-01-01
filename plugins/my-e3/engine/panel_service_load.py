"""Couple a rated current envelope to the existing, powered control system.

One existing positive request vector is applied at the end of the declared
normal run. No other events are imported. This is a separate diagnostic,
never a pass for a scenario from outside the approved selection.
"""
from .common import ensure,fields,integer,digest


def validate(config):
    from .panel_rules import sig
    fields(config,('run','source','at','observe_ms','enable','margin','permits'))
    for name in ('run','source','enable','margin'):sig(config[name])
    integer(config['at'],0,10**7)
    integer(config['observe_ms'],1,60000)
    outputs=config['permits']
    ensure(type(outputs) is list and 1<=len(outputs)<=64,'Требуются разрешения нагрузки')
    for n in outputs:sig(n)
    ensure(len(outputs)==len(set(outputs)),'Выход уже используется')


def prepare(raw,m,config):
    from .panel_loop import generated
    validate(config)
    run=m['scenarios'].get(config['run'])
    original=raw['scenarios'].get(config['source'])
    ensure(run and run.get('field') and original and 'field' not in original,
           'Нужны штатная последовательность и отдельный источник команд')
    confirm=config['margin']
    enable=config['enable']
    at=config['at']
    selection=[q['set'] for q in original['steps'] if q['t']==at]
    ensure(len(selection)==1 and confirm in selection[0] and enable in selection[0],
           'Нужна исходная команда с признаком резерва и допуском нагрузки')
    point=selection[0]
    ensure(m['inputs'].get(confirm,{}).get('kind')=='derived' and
           m['inputs'].get(enable,{}).get('kind')=='selector','Проверьте тип допуска и расчётного признака')
    ensure(all(v is True and m['inputs'][n]['kind'] in ('telemetry','external','derived','selector')
               and m['inputs'][n]['domain']=='DRY' for n,v in point.items())
           and not generated(m).intersection(point),'Допустимы только заданные активные условия штатной команды')
    ensure({n for n in point if m['inputs'][n]['kind']=='derived'}=={confirm}
           and {n for n in point if m['inputs'][n]['kind']=='selector'}=={enable},
           'Не добавляйте другие команды или расчётные условия')
    refs=set(original['refs'])
    declared={}
    for signal in config['permits']:
        rule=m['logic'].get(signal,{})
        outlet=m['external'].get(rule.get('target'),{})
        ensure(rule.get('role')=='permit' and outlet.get('direction')=='out' and
               outlet.get('expression')==signal and refs.intersection(rule['refs']),
               'Нужно внешнее разрешение с общим основанием · '+signal)
        declared[signal]=outlet['id']
    enabled={k:v for row in run['steps'] for k,v in row['set'].items()}
    ensure(not enabled.get(enable,m['inputs'][enable].get('default',False)),
           'Выбранное разрешение уже активно')
    return dict(**config,refs=sorted(refs),outlets=declared,inputs=point,
                stamp=digest([original['id'],original['refs'],at,point]),run_hash=digest(run))


def envelope(d):
    """Group the already calculated operating points by the physical charge rate."""
    from collections import defaultdict
    from math import isfinite
    grid=d['electric_meta']
    refs=grid['refs']
    groups=defaultdict(list)
    ensure(refs and len(refs)==len(grid['limits'])==len(grid['neutral']),'Неполные уставки линий')
    for i,line in enumerate(d['electrical']):
        if not line.get('allowed'):continue
        ensure(len(line['phases'])==len(refs),'Проверьте привязку тока к линии')
        margin=[]
        for j,values in enumerate(line['phases']):
            ensure(len(values)==4 and all(isfinite(v) and v>=0 for v in values),'Нужны фазные токи и N')
            for k,amp in enumerate(values):
                bound=grid['limits' if k!=3 else 'neutral'][j]
                ensure(isfinite(bound) and bound>0,'Нет предела тока')
                margin.append((round(bound-amp,5),j,k,amp,bound))
        gap,j,k,amp,bound=min(margin)
        amps=line['unit']
        ensure(isfinite(amps) and amps>=0,'Не задан ток нагрузки')
        groups[amps].append(dict(row=i,branch=refs[j],pole=('L1','L2','L3','N')[k],amps=amp,limit=bound,
                      margin=gap,available=bool(line['passed'] and gap>.00005),profile=line['profile'],
                      climate=line['mode'],family=line['family']))
    return [dict(unit=amps,count=len(points),active=amps>0,available=sum(q['available'] for q in points),
                 worst=min(points,key=lambda x:x['margin']),rows=[q['row']for q in points])
            for amps,points in sorted(groups.items())]


def line_deltas(d):
    """Compare identical loads and climate. The highest current can be elsewhere."""
    def identity(r):
        return tuple(r.get(n) for n in ('area','family','mode','profile','spare','ratio'))
    table=[r for r in d['electrical'] if r.get('allowed')]
    baseline=[r for r in table if not r['unit']]
    zero={identity(r):r for r in baseline}
    ensure(len(baseline)==len(zero) and all(identity(r) in zero for r in table),
           'Нужна одна точка без заряда для каждого набора нагрузок')
    by_rate={}
    for r in table:
        scope=by_rate.setdefault(r['unit'],{})
        key=identity(r)
        ensure(key not in scope,'Неоднозначный режим нагрузки')
        scope[key]=r
    result=[]
    for i,slot in enumerate(d['electric_meta']['refs']):
        amp=max(r['peak'][i] for r in zero.values())
        for rate,runs in sorted(by_rate.items()):
            change,pole,k=max((abs(v-zero[ident]['phases'][i][c]),c,ix)
                    for ix,(ident,q) in enumerate(runs.items()) for c,v in enumerate(q['phases'][i]))
            sample=list(runs.values())[k]
            result.append(dict(branch=slot,unit=rate,idle=amp,peak=max(r['peak'][i] for r in runs.values()),
                count=len(runs),complete=len(runs)==len(zero),swing=round(change,4),
                affected=change>.0001,pole=('L1','L2','L3','N')[pole],profile=sample['profile'],
                climate=sample['mode'],delta=round(sample['phases'][i][pole]-
                          zero[identity(sample)]['phases'][i][pole],4)))
    return result


def observe(trace,signals,begin,end):
    state=dict.fromkeys(signals,False)
    changes={s:[] for s in signals}
    early=set()
    for e in trace:
        for k,v in e['delta'].items():
            if k not in state or state[k]==bool(v):continue
            state[k]=bool(v)
            if e['t']<begin:
                if v:early.add(k)
            else:changes[k].append(dict(ms=e['t']-begin,level=int(v)))
    return [dict(signal=k,prior=k in early,edges=changes[k],end=state[k],
                 single=bool(k not in early and len(changes[k])==1 and state[k] and
                              0<=changes[k][0]['ms']<=end-begin)) for k in signals]


def couple(m,d):
    from .panel_service_messages import sample
    from .panel_service_conditions import observe as verify
    cfg=m.get('service_load')
    if not cfg:return
    ensure(m['operating_scope']['profile']=='nominal' and not m['operating_scope']['injected_faults'],
           'Команда доступна только в штатном режиме')
    power=d.get('rated_power',{})
    ensure(power.get('sources_operating') and not power.get('errors') and power.get('independent_assembly'),
           'Нужен рассчитанный и проверенный баланс токов')
    original=m['scenarios'][cfg['run']]
    ensure(cfg['run_hash']==digest(original),'Выбранный штатный опыт изменился')
    begin=max(original.get('duration',0),1+max(row.get('until',row['t'])
              for k in ('steps','expect','field') for row in original.get(k,())))
    end=begin+cfg['observe_ms']
    rated=envelope(d)
    outputs=cfg['permits']
    # Only the transfer profile currently defines the current per two chargers.
    ensure(len(outputs)==2 and all(m['logic'][k].get('strategy')=='normal_charge' for k in outputs),
           'В текущей модели тока нужны два разрешения обычного заряда')
    candidates=[q for q in rated if q['active'] and q['available']==q['count']]
    zero=next((q for q in rated if not q['active']),None)
    ensure(zero and rated and power['points']==sum(q['count'] for q in rated),
           'Нужна точка без заряда и все разрешённые сочетания')
    info=dict(config=cfg,groups=rated,branches=line_deltas(d),approval=False,injected=False,started_at=begin,
              source_events=1,levels={},assumptions=sorted(set(cfg['inputs'])-{cfg['margin'],cfg['enable']}))
    full={q['unit'] for q in info['branches'] if q['complete']}
    candidates=[q for q in candidates if q['unit'] in full]
    if not candidates:
        info.update(summary=dict(count=0,eligible=0,matched=None,physical_approval=False))
        return info
    # All positive operating points have exactly the same Boolean input vector.
    # No arbitrary value of the current margin enters the replay.
    pulse=dict(cfg['inputs'])
    pulse[cfg['margin']]=all(q['worst']['margin']>.00005 for q in candidates)
    message=m.get('service_messages')
    if message and message['run']==cfg['run']:
        ensure(message['observe_ms']==cfg['observe_ms'] and message['signal'] not in pulse,
               'Проверьте время и независимость признака связи')
        pulse[message['signal']]=True
        info['quality_input']=message['signal']
        info['assumptions']=sorted([*info['assumptions'],message['signal']])
    if m.get('service_readings'):
        from .panel_service_readings import attach as instrument_inputs
        instrument_inputs(m,d,original,pulse,cfg['observe_ms'])
        info['assumptions']=sorted(set(pulse)-{cfg['margin'],cfg['enable']})
    moment,ideal,timed=sample(m,d,original,pulse,cfg['observe_ms'])
    ensure(moment==begin,'Изменилось начало наблюдения')
    info.update(positions=ideal['plant_events'],delayed_positions=timed['plant_events'])
    signal_set=set(outputs)
    for label,case_data in [('ideal',ideal),('timed',timed)]:
        info['levels'][label]=observe(case_data['trace'],outputs,begin,end)
    from . import formula as F
    props={k:r for k,r in m['properties'].items() if set(F.names(F.parse(r['must'])))&signal_set}
    window=verify(dict(properties=props),dict(scenarios=[ideal],frame_signals=d['frame_signals']))
    info['checks']=[dict(id=q['id'],refs=q['refs'],given=q['given'],must=q['must'],
                    at=e['t']-begin,met=e['met']) for q in window['rows'] for e in q['events'] if e['t']>=begin]
    info.update(logical_hash=digest(ideal),delayed_hash=digest(timed),trace=ideal['trace'],delayed_trace=timed['trace'],
                windings=timed['windings'],armatures=timed['armatures'],duration=end,
                pending=sorted(timed['pole_events']['pending']),inputs_seen=pulse)
    pairs=info['levels']['ideal']+info['levels']['timed']
    evidence={n for n in outputs if any(q['must']==n and q['met'] for q in info['checks'])}
    info['summary']=dict(count=sum(row['count'] for row in rated),
          eligible=sum(q['count'] for q in candidates),rates=[q['unit']for q in candidates],
          idle=zero['count'],outputs=len(outputs),probed=len(evidence),tests=len(info['checks']),
          matched=bool(signal_set==evidence and all(r['single']for r in pairs) and ideal['equivalents'] and
                       all(q['met'] for q in info['checks']) and not info['pending']),physical_approval=False,approval=False)
    return info
