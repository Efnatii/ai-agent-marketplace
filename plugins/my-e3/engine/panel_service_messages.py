"""Read-only messages on an established nominal supply.

The packet value, the expected value from equipment position and reception
are different witnesses. There are no register writes or device connections.
"""
from . import formula as F
from .common import ensure, fields, digest, integer
from .panel_channels import evaluate, quality


def validate(cfg):
    from .panel_rules import sig
    fields(cfg,('run','source','at','signal','observe_ms'))
    for k in ('run','source','signal'):sig(cfg[k])
    integer(cfg['at'],0,10**7)
    integer(cfg['observe_ms'],1,60000)


def prepare(m,nominal,cfg):
    from .panel_loop import generated
    validate(cfg)
    signal=cfg['signal']
    case=nominal['scenarios'].get(cfg['run'])
    full=m['scenarios'].get(cfg['source'])
    ensure(case and case.get('field') and full and 'field' not in full,'Укажите штатный режим и отдельный источник качества данных')
    raw=nominal['inputs'].get(signal,{})
    ensure(raw.get('kind')=='telemetry' and raw.get('domain')=='DRY' and signal not in generated(nominal),
           'Ожидается отдельный получаемый признак телеметрии')
    stimulus=[e['set']for e in full['steps'] if e['t']==cfg['at']]
    ensure(stimulus==[{signal:True}] and next(iter(stimulus[0].values())) is True,
           'Требуется исходное событие с одним положительным признаком')
    refs=sorted(set(raw['refs']).intersection(full['refs']))
    ensure(refs,'У сигнала и события разные основания')
    ensure(not raw.get('default') and not any(signal in q['set']for q in case['steps']),
           'Штатный опыт уже задаёт этот сигнал')
    return dict(**cfg,run_hash=digest(case),event_hash=digest([cfg['source'],cfg['at'],stimulus,refs]),
                refs=refs,assumed=True)


def sample(m,d,run,command,interval):
    from .panel_rules import validate_sequence
    from .panel_sequence import simulate
    from .panel_wired import Compiled
    from .panel_pole_replay import trial,timings
    now=max(run.get('duration',0),1+max(q.get('until',q['t'])
            for k in ('steps','expect','field') for q in run.get(k,())))
    case=dict(run,steps=run['steps']+[dict(t=now,set=command)],duration=now+interval)
    validate_sequence(case)
    local=dict(m,scenarios={case['id']:case})
    control={k:d[k] for k in ('contacts','actions','receivers')}
    control.update(_compiled=Compiled(local,d),_network=d['network'])
    ideal=simulate(local,control,case)
    timed=trial(local,d,case['id'],timings(d,downstream=True))
    return now,ideal,timed


def sensor(m,terms):
    """Select one positive field contact. Never infer its role from its label."""
    def visit(term,seen):
        op=term[0]
        if op=='&':
            for sub in term[1:]:yield from visit(sub,seen)
        if op!='no':return
        pin=term[1]
        q=m['inputs'].get(pin,{})
        if q.get('sensing') and q.get('observe') in ('closed','open','tripped','full_gap'):
            yield pin
        nested=m['logic'].get(pin,{})
        if nested.get('behavior','comb')=='comb' and nested.get('expr') and pin not in seen:
            yield from visit(F.normalize(F.parse(nested['expr'])),seen|{pin})
    keys=set(visit(terms,set()))
    return next(iter(keys)) if len(keys)==1 else None


def readout(frame,fields,cfg,mapping,m):
    log=[]
    for name,p in sorted(mapping.items()):
        pin=sensor(m,p['program'])
        direct=fields.get(pin) if pin else None
        q=m['inputs'].get(pin,{})
        device=m['duties'].get(q.get('sensing'),{})
        powered=frame.get(p['supply']) is True
        value=evaluate(p['program'],frame) if powered else None
        calc=frame.get(name) if powered else None
        for endpoint in p['ports']:
            address=endpoint.get('register')
            state,received=quality(powered=powered,registered=address is not None,
                online=None,value=None)
            log.append(dict(signal=name,port=endpoint['id'],protocol=endpoint['bus'],
                sensor=pin,device=device.get('tag'),observe=q.get('observe'),measured=direct,
                expected=value,computed=calc,matched=bool(direct==value==calc) if direct is not None and powered else None,
                owner=endpoint.get('owner'),register=address,received=received,transport=state,
                status_assumed=bool(frame.get(cfg['signal'])),refs=p['refs'],approved=False))
    return log


def analyse(m,d):
    cfg=m['service_messages']
    ensure(m['operating_scope']['profile']=='nominal' and not m['operating_scope']['injected_faults'],
           'Доступно в штатном режиме')
    case=m['scenarios'][cfg['run']]
    ensure(digest(case)==cfg['run_hash'],'Выбранный штатный опыт изменён')
    ports={k:v for k,v in d.get('protocol_outputs',{}).items() if set(v['refs']).intersection(cfg['refs'])}
    ensure(ports,'Отсутствует выход данных с общим основанием')
    name=cfg['signal']
    load=d.get('service_load',{})
    if load.get('config',{}).get('run')==cfg['run'] and load.get('inputs_seen',{}).get(name) is True:
        moment=load['started_at']
        source=dict(trace=load['trace'],plant_events=load['positions'])
        delayed=dict(trace=load['delayed_trace'],plant_events=load['delayed_positions'])
        ensure(moment+cfg['observe_ms']==load['duration'],'У связанного наблюдения разные границы')
        coupled=True
    else:
        moment,source,delayed=sample(m,d,case,{name:True},cfg['observe_ms'])
        coupled=False
    linked={name}
    for s in m.get('order',[]):
        rule=m['logic'][s]
        if rule.get('expr') and F.names(F.parse(rule['expr']))&linked:linked.add(s)
    ids=d['frame_signals']
    levels={}
    rows={}
    for label,result in [('logic',source),('contacts',delayed)]:
        frame=dict.fromkeys(ids,False)
        events=[]
        initial=None
        for e in result['trace']:
            if e['t']>=moment and initial is None:initial={k:frame.get(k) for k in sorted(linked)}
            frame.update({k:bool(v) for k,v in e['delta'].items()})
            if e['t']>=moment:
                events.extend(dict(signal=k,ms=e['t']-moment,value=bool(v)) for k,v in e['delta'].items() if k in linked)
        ensure(frame.get(name) is True,'Выбранное событие не достигло модели')
        field={k:bool(v)for row in result.get('plant_events',())for k,v in row.get('levels',{}).items()}
        rows[label]=readout(frame,field,cfg,ports,m)
        levels[label]=dict(before=initial,after={k:frame.get(k) for k in sorted(linked)},events=events)
    joint=[]
    for a,b in zip(rows['logic'],rows['contacts'],strict=True):
        ensure(a['port']==b['port'] and a['signal']==b['signal'],'Изменился адрес данных')
        joint.append(dict(b,logical=a['computed'],logical_match=a['matched'],logical_sensor=a['measured'],
                     same=a['computed']==b['computed']))
    totals=dict(outputs=len(joint),matched=sum(q['logical_match'] is True and q['matched'] is True and
        q['same']for q in joint),unmapped=sum(q['register'] is None for q in joint),delivered=0,approval=False)
    return dict(summary=totals,config=cfg,started_at=moment,joint_load=coupled,rows=joint,levels=levels)
