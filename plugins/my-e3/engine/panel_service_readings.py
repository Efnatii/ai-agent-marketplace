"""Follow a healthy instrument reading to the logic and to the compiled contacts.

The only editable inputs are references to already recorded samples.  They are
not plant overrides.  An observed absence of an alarm is not instrument approval.
"""
from .common import ensure, fields, digest, integer


def validate(cfg):
    from .panel_rules import sig
    fields(cfg,('run','observe_ms','samples'))
    sig(cfg['run'])
    integer(cfg['observe_ms'],1,60000)
    rows=cfg['samples']
    ensure(type(rows) is list and 0<len(rows)<=64,'Выберите каналы измерения')
    used=set()
    for row in rows:
        fields(row,('signal','source','at'))
        for k in ('signal','source'):sig(row[k])
        integer(row['at'],0,10**7)
        ensure(row['signal'] not in used,'Измерение уже задано')
        used.add(row['signal'])


def prepare(raw,m,cfg):
    from .panel_loop import generated
    from .panel_events import prepare as measurements
    validate(cfg)
    run=m['scenarios'].get(cfg['run'])
    ensure(run and run.get('field'),'Нужна запись с расчётом питания')
    fixed=generated(m)|{k for r in run['steps'] for k in r['set']}
    inputs={}
    rows=[]
    seen=set()
    for ref in cfg['samples']:
        key=ref['signal']
        channel=m['inputs'].get(key,{})
        inst=channel.get('instrument') or {}
        health=inst.get('health')
        supply=inst.get('monitored')
        ok=m['inputs'].get(health,{})
        ensure(channel.get('kind')=='analog' and inst.get('quantity')=='insulation' and
               m['inputs'].get(supply,{}).get('kind')=='supply' and
               ok.get('kind')=='feedback' and ok.get('domain')=='DRY' and
               not (fixed & {key,health}) and not ok.get('default') and health not in seen,
               'Нужны измерение и отдельный вход исправности без заданных значений · '+key)
        seen.add(health)
        sample=raw['scenarios'].get(ref['source'])
        ensure(sample and not sample.get('field'),'Нужен исходный отсчёт прибора')
        events=[p['set'] for p in sample['steps'] if p['t']==ref['at']]
        ensure(len(events)==1 and events[0].get(health) is True and type(events[0].get(key)) is dict,
               'В исходном событии нужны показание и подтверждение исправности · '+key)
        value=events[0][key]
        refs=sorted(set(channel['refs'])&set(ok['refs'])&set(sample['refs']))
        ensure(refs and value.get('valid',True) is True,'Нет общего основания или недостоверно измерение · '+key)
        _,read=measurements(m,[dict(t=ref['at'],set={key:value})])
        q=read[0]
        ensure(q['valid'] and not q['uncertain'] and not q['possible_invalid'] and not q['output']
               and q['interval'] and q['direction']=='below' and min(q['interval'])>q['threshold'],
               'Нужен однозначный отсчёт исправной изоляции выше порога · '+key)
        inputs.update({key:value,health:True})
        rows.append(dict(**ref,refs=refs,supply=supply,health=health,reading=q,
                         stamp=digest([ref,refs,value,health,True]),assumed=True))
    return dict(run=cfg['run'],run_hash=digest(run),observe_ms=cfg['observe_ms'],
                rows=rows,inputs=inputs,approval=False)


def attach(m,d,run,command,interval):
    cfg=m.get('service_readings')
    if not cfg or cfg['run']!=run['id']:return
    ensure(cfg['run_hash']==digest(run) and cfg['observe_ms']==interval and
           not set(cfg['inputs']).intersection(command),'Уточните время и раздельные входы наблюдения')
    case=next(s for s in d['scenarios'] if s['id']==cfg['run'])
    end={k:v for event in case['trace'] for k,v in event['delta'].items()}
    ensure(all(end.get(r['supply']) for r in cfg['rows']),
           'На конце выбранного опыта питание прибора не найдено')
    # Never forward an unrelated bit, a supply, an output or the rest of the source experiment.
    command.update(cfg['inputs'])


def summarise(m,trace,start,end,names):
    from .panel_service_delta import _columns
    from bisect import bisect_left
    needed={k for k,q in m['logic'].items() if q.get('role')=='alarm'}
    needed.update(m['logic'][k]['supply'] for k in sorted(needed) if m['logic'][k].get('supply'))
    needed.update(q[key] for q in m['service_readings']['rows'] for key in ('signal','supply','health'))
    ensure(needed<=set(names),'Не все входы и выходы присутствуют в записи')
    series=_columns(trace,needed,end)
    before={k:bool(bisect_left(edges,start)%2) for k,edges in series.items()}
    seen={k:edges[-1]-start for k,edges in series.items() if edges and edges[-1]>=start}
    def level(key):return bool(len(series[key])%2)
    def output(key):
        supply=m['logic'][key].get('supply')
        # Absolute bounds of the active interval across the sample. A later
        # activation must never be paired with a preceding deactivation.
        edges=series[key]
        split=bisect_left(edges,start)
        return dict(before=before[key],after=level(key),last_ms=seen.get(key),
                    from_ms=edges[split-1] if before[key] else None,
                    until_ms=edges[split] if before[key] and split<len(edges) else None,
                    powered=level(supply) if supply else None)
    channels={}
    for row in m['service_readings']['rows']:
        supply=row['supply']
        key=row['signal']
        powered=bool(before.get(supply)) and level(supply) and supply not in seen
        channels[key]=dict(powered=powered,ok=level(row['health']),low=level(key),
                           consistent=powered and level(row['health']) and not level(key))
    alarms={k:output(k) for k,q in m['logic'].items() if q.get('role')=='alarm'}
    return channels,alarms


def collect(m,d):
    from .panel_service_messages import sample
    cfg=m['service_readings']
    ensure(m.get('operating_scope',{}).get('profile')=='nominal','Доступно в штатной области')
    run=m['scenarios'][cfg['run']]
    load=d.get('service_load',{})
    paired=bool(load.get('trace') and load['config']['run']==cfg['run'])
    if paired:
        ensure(all(load['inputs_seen'].get(k)==v for k,v in cfg['inputs'].items()),'Состав измерений изменился')
        trace,delayed=load['trace'],load['delayed_trace']
        begin,end=load['started_at'],load['duration']
        pending=load['pending']
    else:
        event={}
        attach(m,d,run,event,cfg['observe_ms'])
        begin,ideal,timed=sample(m,d,run,event,cfg['observe_ms'])
        end=begin+cfg['observe_ms']
        trace,delayed=ideal['trace'],timed['trace']
        pending=sorted(timed['pole_events']['pending'])
    ensure(end-begin==cfg['observe_ms'],'Изменился интервал показаний')
    baseline,ref=summarise(m,trace,begin,end,d['frame_signals'])
    actual,physical=summarise(m,delayed,begin,end,d['frame_signals'])
    rows=[dict(**q,logic=baseline[q['signal']],contacts=actual[q['signal']])for q in cfg['rows']]
    outputs=[dict(signal=k,title=m['logic'][k]['title'],logic=ref[k],contacts=physical[k],
                  refs=m['logic'][k]['refs'],supply=m['logic'][k].get('supply'),
                  different=ref[k]['after']!=physical[k]['after'])
             for k in sorted(ref)]
    return dict(rows=rows,outputs=outputs,paired=paired,run=cfg['run'],pending=pending,
                stamp=digest([cfg,trace,delayed]),started_at=begin,duration=end,
                summary=dict(count=len(rows),alarms=len(outputs),pending=len(pending),
                  paired=paired,consistent=sum(r['logic']['consistent'] and r['contacts']['consistent'] for r in rows),
                  before=sum(q['contacts']['before'] for q in outputs),
                  after=sum(q['contacts']['after'] for q in outputs),
                  differences=sum(q['different'] for q in outputs),
                  approval=False,physical_approval=False,measured=False))
