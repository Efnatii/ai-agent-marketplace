"""Control equipment that compares two live sources.

The request chooses a function and the sources. The compiler finds their
protected measuring paths and resolves both instrumentation and contacts.
No assumed synchronism reading can qualify an actual energisation.
"""
from collections import defaultdict
from .common import ensure,fields,digest
from .panel_technology import devices


def validate(q,n):
    p=q['synchronism']
    ensure(isinstance(p,dict),'Укажите роль прибора контроля '+n)
    fields(p,('function','entries'))
    ensure(q.get('kind')=='monitor' and q.get('domain')=='DRY' and
           q.get('state') in ('pending','hypothesis','model') and
           not set(q)&{'contact_resource','contact_capacity','contact_policy','observe','feedback_supply',
                       'contact_form','group','selector','instrument','device_function','sensing'},
           'Сохраните действующее назначение сигнала '+n)
    ensure(type(p['function'])is str and any(p['function'] in x['roles'] for x in devices()['synchronism']),
           'Неизвестная роль синхронизации '+n)
    names=p['entries']
    ensure(isinstance(names,list) and len(names)==2 and all(isinstance(z,str)and z for z in names)
           and len(set(names))==2,'Нужны два разных ввода '+n)


def declare(item,n,cfg):
    fields(cfg,('synchronism','refs'))
    match=[b['inputs'][n]for b in item['modules'] if n in b.get('inputs',{})]
    ensure(match,'Нет входа '+n)
    for q in match:
        ensure(type(cfg['refs'])is list and q['refs'] and set(cfg['refs'])==set(q['refs']),'Изменены основания '+n)
        validate(dict(q,synchronism=cfg['synchronism']),n)
    for q in match:q['synchronism']=cfg['synchronism']


def sources(m,key,*,draft=False):
    q=m['inputs'][key]
    validate(q,key)
    spec=q['synchronism']
    branches=[]
    for src in spec['entries']:
        d=m['duties'].get(src)
        if not d and draft:return None
        ensure(d and d['class']=='entry' and d['domain']=='AC415','Нужен ввод трёхфазной системы '+src)
        items=[x for x in m['duties'].values() if x['class']=='premeasure' and x.get('mode')=='sync'
               and x.get('service')==src and x['domain']==d['domain'] and x['phase']=='3L']
        if not items and draft:return None
        ensure(len(items)==1 and set(items[0]['refs']) & set(d['refs']),'Нет однозначной измерительной цепи '+src)
        branches.append(items[0])
    ensure(branches[0]['zone']!=branches[1]['zone'],'Обе стороны прибора подключены к одному вводу')
    return branches


def wiring(m,b,name,uses,switch,supplies):
    from .panel_rules import VOLTAGES
    q=m['inputs'][name]
    task=q['synchronism']['function']
    sides=sources(m,name)
    ensure(len(uses)==1 and uses[0]['kind']=='no' and len(uses[0]['points'])==1,
           'Для разрешения нужен один замыкающий контакт '+name)
    leg,=switch[uses[0]['pack']]
    circuit=supplies.get(leg['supply'],{})
    ensure(circuit.get('found') and len(circuit['pair'])==2,'Не установлен источник цепи '+name)
    ports={p['id']:p for p in b['ports']}
    supply=circuit['domain']
    v=VOLTAGES[supply]
    rated=VOLTAGES[sides[0]['domain']]
    profiles=[p for p in devices()['synchronism'] if task in p['roles'] and
              p['vmin']<=rated<=p['vmax'] and p['rest']=='open' and
              0<v<=p['rating'].get(supply[:2].lower()+'_v',0) and
              (p['power']!='dc' or supply=='DC24' and p['power_v']==v)]
    ensure(profiles,'Нет совместимого прибора и оперативного питания '+name)
    p=min(profiles,key=lambda x:(x.get('power_w',0),x['article']))
    groups=[]
    for role,service in zip(('bus','incoming'),sides):
        nodes=ports[service['id']]['conductors']
        points=[]
        for phase,pin in zip(p['measure'],p[role],strict=True):
            upstream='GRID.'+m['duties'][service['service']]['zone']+'.'+phase
            fuses=[a for a in b['arcs']if a['service']==service['id'] and a['kind']=='fuse' and
                   a['left']==upstream and a['right']in nodes and a.get('gate') and a['when'] is True]
            ensure(len(fuses)==1,'Проверьте фазу и защиту '+name+' '+phase)
            a=fuses[0]
            points.append(dict(pin=pin,phase=phase,net=a['right'],fuse=a['id'],origin=upstream))
        groups.append(dict(role=role,service=service['id'],entry=service['service'],points=points,
                load_va=p.get('power_va')if role==p['power']else
                rated/p[role+'_impedance_ohm_per_v']))
    power=dict(kind=p['power'])
    if p['power']=='dc':
        power.update(signal=leg['supply'],watts=p['power_w'],nominal_v=v,
                     points=[dict(pin=pin,net=net)for pin,net in zip(p['power_pins'],circuit['pair'],strict=True)])
    output=[dict(pin=pin,net=leg[end])for end,pin in zip(('left','right'),p['pins'],strict=True)]
    pins=[x['pin']for g in groups+[power] for x in g.get('points',())]+[x['pin']for x in output]
    ensure(len(pins)==len(set(pins)) and not set(p.get('health',()))&set(pins),'Повтор вывода '+name)
    return dict(signal=name,task=task,host='PH.'+name,groups=groups,article=p['article'],kind=p['type'],
          settings=p['options'],part=digest(p),output=output,auxiliary=power,scope='Проверить исполнение, '
          'настройки, точность, питание, минимальный ток, условия измерения и время отклика.',
          rail=leg['supply'],consumer=leg['output'],contact=leg['id'],source=p['source'],pages=p['pages'],
          source_sha256=p['sha256'],rating=p['rating'],phase_deg=p['angle_deg'],
          errors_deg=p['angle_tolerance_deg'],spare=([p['nc']]if p.get('nc')else [])+p.get('health',[]),
          confirmed=False,refs=sorted(set(q['refs']).union(*(s['refs']for s in sides))))


def single_cut(compiled,part):
    """An open permission contact shall prevent conduction on every local path.

    Include a positive witness to rule out vacuous proofs on a disconnected device.
    """
    import z3
    from .panel_equivalence import path
    from .panel_control import query
    affected=[slot for slot,terms in compiled.contact_ids.items()if part['contact'] in terms]
    cases=[]
    for slot in sorted(affected):
        cond=compiled.conditions[slot]
        env={k:z3.Bool(k) for k in cond[3]}
        if part['signal'] not in env:continue
        active=path(cond,compiled.legs[slot],env.__getitem__)
        status,ex=query(z3.And(z3.Not(env[part['signal']]),active),env)
        possible,on=query(z3.And(env[part['signal']],active),env)
        cases.append(dict(target=slot[0],branch=slot[1],interrupted=status=='unsat',
                        reachable=possible=='sat',counterexample=ex,witness=on,
                        evidence=digest([cond,compiled.legs[slot],part['contact']])))
    return dict(signal=part['signal'],valid=bool(cases and all(x['interrupted'] and x['reachable'] for x in cases)),
                cases=cases)


def outputs(m,pack):
    """Report nominal sensing loads, explicitly shared cuts and physical contacts."""
    links=defaultdict(list)
    watts=defaultdict(float)
    inputs=defaultdict(float)
    probes=pack.get('phase_monitors',[])
    actual={x['id']:x for x in pack['wire_contacts']}
    owners={x['id']:x for x in pack['bodies']}
    unique=set()
    for q in probes:
        o=actual[q['contact']]
        ensure(o['owner'] not in unique and o['drive']==q['signal'] and o['kind']=='no'
               and [o['left'],o['right']]==[i['net']for i in q['output']]
               and o['pins']==[i['pin']for i in q['output']]
               and owners[o['owner']]['article']==q['article'],'Ошибка назначения синхронизатора')
        unique.add(o['owner'])
        for g in q['groups']:
            inputs[g['service']]+=g['load_va']
            for x in g['points']:links[x['fuse']].append(q['signal'])
        supply=q['auxiliary']
        if supply['kind']=='dc':
            watts[supply['signal']]+=supply['watts']
            links['AUX.'+supply['signal']].append(q['signal'])
        links['COMMAND.'+q['rail']].append(q['signal'])
    from .panel_wired import Compiled
    network=Compiled(m,pack)
    cuts=[single_cut(network,p)for p in probes]
    return dict(units=len(unique),cuts=cuts,assigned=sum(len(u['output'])for u in probes),
                common=[dict(source=s,signals=sorted(set(items)))for s,items in sorted(links.items())
                        if len(set(items))>=2],aux_w=dict(watts),measuring_va=dict(inputs),
                registered_angles=False,approved=False)


def drift(elapsed_ms,slip_hz,acceleration=0):
    """Absolute angular excursion before wrapping. Values at both endpoints
    of a band include either sign of initial slip and of df/dt.
    """
    from math import isfinite
    ensure(all(type(v) in (int,float) and isfinite(v) and v>=0 for v in (elapsed_ms,slip_hz,acceleration)),
           'Нужны неотрицательные пределы времени, скольжения и ускорения')
    seconds=elapsed_ms/1000.
    return 360*(slip_hz*seconds+acceleration*seconds*seconds/2)


def sweep(ms,parts):
    # Sensitivity only. No nominal figures are inferred for the actual sources.
    result=[]
    for slip in (0.1,0.2,0.5):
        angle=drift(ms,slip)
        for limit in (5,10,15,20):
            if not all(p['phase_deg'][0]<=limit<=p['phase_deg'][1]for p in parts):continue
            # One common physical angle is measured by all three units.
            # A guaranteed simultaneous interval must satisfy the worst one.
            possible=min(limit-p['errors_deg']for p in parts)-angle
            result.append(dict(ms=ms,slip_hz=slip,half_angle_deg=limit,travel_deg=round(angle,6),
                               start_margin_deg=round(possible,6),center_survives=possible>=0))
    return result


def trace(m,data):
    """Every real closure entering a parallel state. No synthetic feedback.
    A returned contact level is an observation of a permissive, not an angle.
    """
    from .panel_sequence import samples
    from .panel_release_outage import level
    from .panel_control import parse
    from . import formula as F
    grouped=defaultdict(list)
    for part in data.get('phase_monitors',()):
        grouped[tuple(sorted(q['entry']for q in part['groups']))].append(part)
    results=[]
    initial=samples(m)
    for entries,parts in grouped.items():
        names={p['signal']for p in parts}
        rails={p['rail']for p in parts}
        pending=set(names)
        path=defaultdict(set)
        for x,q in m['logic'].items():
            for key in ('expr','admit','reset','required'):
                if key not in q:continue
                for z in F.names(parse(q[key])):path[z].add(x)
        dependent=set()
        while pending:
            x=pending.pop()
            dependent.add(x)
            pending.update(path[x]-dependent)
        requests={q['duty']:q['commands']['close'] for q in data['drive_models'] if q['duty']in entries}
        timed=[]
        for run in data['scenarios']:
            physical=run.get('plant_events',[])
            for action in physical:
                if (action['event']!='motion' or action['duty']not in requests
                    or not action['close'] or action['welded']):continue
                t=action['t']
                if not any(p['event']=='parallel' and p['active'] and p['t']==t for p in physical):continue
                begin=t-action['duration']
                control=requests[action['duty']]
                watches=names|rails
                start=level(run,watches,begin,initial)
                missing=[(x,begin)for x,v in start.items() if not v]
                for p in run['trace']:
                    if begin<p['t']<=t:
                        missing.extend((s,p['t']) for s in watches & p['delta'].keys()if not p['delta'][s])
                failures=sorted(missing,key=lambda item:(item[1],item[0]))
                timed.append(dict(case=run['id'],target=action['duty'],start=begin,stop=t,
                     command=control,dependency=control in dependent,losses=failures,
                     maintained=bool(not failures and control in dependent),
                     event_checked=run.get('event_observation',{}).get('passed'),
                     observed_ms=action['duration'],phase_proved=False))
        lengths=sorted({x['observed_ms']for x in timed})
        results.append(dict(entries=list(entries),devices=sorted(names),events=timed,
             samples=[q for d in lengths for q in sweep(d,parts)],physical_acceptance=False,
             scope='От команды до замыкания. Значения Δf и углы заданы для оценки чувствительности. '
             'Нужны реальные фазоры, частоты, df/dt, погрешности и задержки всех ступеней.'))
    return results
