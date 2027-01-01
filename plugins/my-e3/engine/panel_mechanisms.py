"""Configuration-driven multiway power mechanisms with a common response model.

The admissible sources, load duty and command meanings are formal inputs.
Orders of phases, common poles, isolating gaps and gates are compiled here.
"""
from __future__ import annotations
from collections import defaultdict
from itertools import product, combinations

from .common import digest,ensure,fields,integer,number,sequence,string,symbol


def source_states(n):
    """Enumerate small boards. Large boards get all singles, outages and pairs."""
    if n <= 6:
        yield from product((False,True),repeat=n)
        return
    for cnt in (0,1,2,n-1,n):
        for indexes in combinations(range(n),cnt):
            subset=set(indexes)
            yield tuple(i in subset for i in range(n))


def validate_duty(d):
    from .panel_rules import section
    operation = d.get('operation')
    ensure(operation in ('switch','reverse','transfer'),'Укажите коммутацию, реверс или выбор источника')
    ensure((d['domain'],d['phase'],d.get('poles')) in
           (('DC24','DC',2),('AC240','L',2),('AC415','3L',3),('AC415','3L',4)),
           'Не согласованы напряжение, число проводников и полюсов')
    ensure(section(d['zone']),'Неизвестная секция '+d['zone'])
    if operation=='transfer':
        sources = sequence(d.get('sources'),32)
        ensure(all(section(s) for s in sources) and len(set(sources))==len(sources)>1
               and sources[0]==d['zone'],'Задайте разные взаимозаменяемые источники, начиная с основного')
    else:
        ensure('sources' not in d,'Перечень источников применим к переключению ввода')
    if operation=='reverse':
        ensure(d['phase']=='3L' and d['poles']==3,'Реверс поддержан для трёхфазной нагрузки')
    number(d.get('amps'),0.001,1e6)
    string(d.get('category_load'),40)
    if 'allowed_models' in d:
        for code in sequence(d['allowed_models']):symbol(code)
        ensure(len(set(d['allowed_models']))==len(d['allowed_models']),'Повтор модели')
    for key in ('max_make_ms','min_gap_ms'):
        if key in d:integer(d[key],1,10**7)
    ensure(not set(d)&{'rcd','drive_resource','breaker_resource','residual_resource','release_resource'},
           'Условие нагрузки не определяет размещение защитного аппарата')


def validate_card(q):
    from .panel_rules import VOLTAGES
    req = fields(q['require'],('operation','domain','control','category_load','mechanical','symbol'))
    ensure(req['operation'] in ('switch','reverse','transfer'),'Неизвестная операция аппарата')
    ensure(req['domain'] in ('AC415','AC240','DC24') and req['control'] in VOLTAGES and
           req['control'] not in ('AC415','DRY'),'Согласуйте цепи питания и управления')
    ensure(type(req['mechanical']) is bool,'Укажите наличие механической блокировки')
    string(req['category_load'],40)
    string(req['symbol'],128)
    string(q.get('article'),160)
    cfg = fields(q.get('limits'),('poles','positions','rated_amps','coil_ma','make_ms','open_ms',
                                'gap_ms','width','loss_w'),('stock','units','cost','life_cycles'))
    for key,bounds in {'poles':(1,4),'positions':(1,32),'make_ms':(1,10**7),'open_ms':(1,10**7),
                       'gap_ms':(0,10**7),'stock':(0,1_000_000),'units':(1,1024),
                       'life_cycles':(1,10**10)}.items():
        if key in cfg:integer(cfg[key],*bounds)
    for k in ('rated_amps','coil_ma','width','loss_w'):number(cfg[k],0.00001,1e7)
    if 'cost' in cfg:number(cfg['cost'],0,10**10)
    if req['operation']!='switch':
        ensure(cfg['positions']>1,'Нужно несколько механических положений')
    else:
        ensure(cfg['positions']==1,'Задан однопозиционный исполнитель')


def alternatives(m, d, cards, settings):
    from .panel_power import domain
    sources = d.get('sources',[d['zone']])
    inlets = {item['zone']:item for item in m['duties'].values() if item['class']=='entry'}
    for z in sources:
        upstream=inlets.get(z)
        ensure(upstream and upstream['domain']==d['domain'] and upstream['phase']==d['phase'],
               'Источник отсутствует или несовместим с нагрузкой '+d['id']+' · '+z)
    roles = (['forward','reverse'] if d['operation']=='reverse' else
             ['from_'+z for z in sources] if d['operation']=='transfer' else ['run'])
    channels = []
    signals = [(key,val) for key,val in sorted(m['logic'].items()) if val.get('target')==d['id']]
    ensure(len(signals)==len(roles),'Число команд нагрузки '+d['id'])
    controls = set()
    for i,role in enumerate(roles):
        found = [(key,v) for key,v in signals if v.get('strategy')==role]
        ensure(len(found)==1,'Укажите единственную команду '+d['id']+' · '+role)
        name,cmd=found[0]
        ensure(cmd.get('supply') and cmd['domain']!='DRY','Для команды нужно физическое питание '+name)
        ensure(set(cmd['refs'])&set(d['refs']),'Нет общего основания команды и нагрузки '+name)
        controls.add(cmd['domain'])
        channels.append(dict(role=role,command=name,supply=cmd['supply'],zone=sources[i%len(sources)],
                             gate=d['id']+'_WAY_'+str(i+1)))
    ensure(len(controls)==1,'Несовместимые домены привода '+d['id'])
    controls=next(iter(controls))
    available=[]
    forbidden=[]
    for q in cards:
        c=q['require'];lim=q['limits'];k=q['id']
        bad=[p for p in ('operation','domain','category_load') if d[p]!=c[p]]
        if c['control']!=controls:bad.append('coil')
        if lim['poles']!=d['poles']:bad.append('poles')
        if lim['positions']!=len(channels):bad.append('positions')
        if lim['rated_amps']<d['amps']*(1+settings['margin']/100):bad.append('current')
        if len(roles)>1 and not c['mechanical']:bad.append('interlock')
        if lim['gap_ms']<d.get('min_gap_ms',0):bad.append('gap')
        if lim['make_ms']>min(d.get('max_make_ms',10**7),settings['limits'].get('MAX_MAKE_MS',10**7)):
            bad.append('deadline')
        if 'allowed_models' in d and k not in d['allowed_models']:bad.append('class')
        if not lim.get('stock',1):bad.append('stock')
        if bad:
            forbidden.append(dict(card=k,reason=bad))
        else:
            available.append(dict(card=k,article=q['article'],source=q['source'],refs=q['refs'],
                  values=lim,symbol=c['symbol'],mechanical=c['mechanical'],verified=False))
    ensure(available,'Нет исполнения '+d['id']+' · '+str(forbidden[:3])[:450])
    return dict(duty=d['id'],operation=d['operation'],load=d['category_load'],
                pins=list(domain(d)[:d['poles']]),control=controls,channels=channels,
                variants=available,rejected=forbidden)


def coordinate(jobs,settings):
    """Joint integer allocation. A stock entry is shared by the entire product."""
    import numpy as np
    from scipy.optimize import LinearConstraint,Bounds,milp
    options=[(i,x) for i,j in enumerate(jobs) for x in j['variants']]
    ensure(0<len(options)<=20000,'Сократите перечень конфигураций механизмов')
    size=len(options)
    constraints=[]
    material=defaultdict(list)
    for i,(job,opt) in enumerate(options):material[opt['card']].append(i)
    for i in range(len(jobs)):
        constraints.append(LinearConstraint([int(k==i) for k,_ in options],1,1))
    for k,idx in material.items():
        limit=options[idx[0]][1]['values'].get('stock')
        if limit is not None:
            row=np.zeros(size)
            row[idx]=1
            constraints.append(LinearConstraint(row,0,limit))
    vals={'power':'loss_w','count':'units','delay':'make_ms','width':'width','cost':'cost'}
    ranking=list(dict.fromkeys([s for s in settings['objectives'] if s in vals]+['width','power','count','seed']))
    steps=[]
    for kind in ranking:
        if kind=='seed':
            weights=[int(digest([settings['seed'],jobs[i]['duty'],v['card']])[:6],16) for i,v in options]
        else:
            weights=[v['values'].get(vals[kind],1 if kind=='count' else None) for i,v in options]
            if None in weights:
                steps.append(dict(goal=kind,skipped='missing_values'))
                continue
        vector=np.asarray(weights,dtype=float)
        selected=milp(vector,integrality=np.ones(size),bounds=Bounds(0,1),constraints=constraints,
                      options={'mip_rel_gap':0.})
        ensure(selected.success,'Нет совместного назначения с учётом количества доступных исполнений')
        picks=np.rint(selected.x).astype(int)
        ensure(np.all((picks==0)|(picks==1)) and all(np.all(c.A@picks >= c.lb-1e-7) and
               np.all(c.A@picks <= c.ub+1e-7) for c in constraints),'Невыполнимое решение распределения')
        v=float(vector@picks)
        steps.append(dict(goal=kind,value=round(v,8)))
        constraints.append(LinearConstraint(vector,v-1e-7,v+1e-7))
    return [(job,card,steps) for i,(job,card) in enumerate(options) if picks[i]]


def bind(m,settings):
    cards=[c for _,c in sorted(m['resources'].items()) if c['category']=='mechanism']
    jobs=[alternatives(m,d,cards,settings) for _,d in sorted(m['duties'].items()) if d['class']=='controlled']
    out={}
    for i,part,steps in coordinate(jobs,settings):
        demand=jobs[i]
        out[demand['duty']]=dict(**demand,**part,assignment=steps)
    ensure(len(out)==len(jobs),'Утрачен исполнитель')
    return out


def emit(d, spec, path, action, endpoint, pe):
    from .panel_power import poles,bar
    dest=poles('LOAD.'+d['id'],spec['pins'])
    for i,way in enumerate(spec['channels']):
        role=way['role']
        pins=list(spec['pins'])
        if role=='reverse':pins[0],pins[1]=pins[1],pins[0]
        source=poles(bar(way['zone']),pins)
        key='WAY_'+str(i+1)
        path(d,key,'contactor',role,source,dest,control=way['gate'],pos=False,
             params=dict(poles=len(pins),assembly=spec['card'],article=spec['article'],
                         graphic=spec['symbol'],configuration=spec['operation']))
        action(d,'functional',way['command'],d['id']+'.'+key,role)
        if i:
            action(d,'mechanical',d['id']+'.WAY_1',d['id']+'.'+key,'Взаимная блокировка',
                   dead_ms=spec['values']['gap_ms'])
    endpoint(d,'LOAD.'+d['id'],dest,'controlled')
    if d.get('earth',True):pe(d,'PE '+d['title'])


def trace_paths(net, duty, plan, port, get_path):
    """Independent continuity check of open positions, route, phase order and source isolation."""
    from .panel_power import live_network,linked
    dormant=live_network(net)
    roots=[v for p in net['ports'] if p['kind']=='entry' for v in p['conductors']]
    traces=[]
    for way in plan['channels']:
        active=live_network(net,{way['gate']:True})
        for i,goal in enumerate(port['conductors']):
            phase=plan['pins'][i]
            if way['role']=='reverse':phase={'L1':'L2','L2':'L1'}.get(phase,phase)
            expected='GRID.'+way['zone']+'.'+phase
            reached=[x for x in roots if linked(active,x,goal)]
            route=get_path(active,expected,goal)
            open_ok=all(not linked(dormant,x,goal) for x in roots)
            isolated=not linked(active,goal,'PE') and all(not linked(active,other,goal)
                              for other in port['conductors'] if other!=goal)
            traces.append(dict(id=port['id'],origin=expected,goal=goal,role='controlled',
                position=way['role'],sequence=route,open_ok=open_ok,isolated=isolated,
                passed=bool(route and reached==[expected] and isolated and open_ok)))
    return traces
