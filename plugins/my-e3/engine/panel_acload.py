"""Declared radial board cases. The optimizer assigns only unlocked phase roles.

Current is a phasor at the fundamental and a separate additive upper envelope
for specified harmonic RMS. The compiled network is traced again after assignment.
"""
from __future__ import annotations

from math import prod,sqrt
from random import Random
from types import SimpleNamespace

import numpy as np

from .common import ensure,fields,number
from .panel_electric import Bundle
from .panel_power import AC,live_network

LINES=AC[:3]
LOADS={'feeder','spare','meter','residual','bus_meter','indicator','watch','operator','thermal','alarm'}
LIMIT=100000


def case_mode(q):
    fields(q['values'],('grid','v_ln','v_ll'),('scale','source_a','source_b','neutral_a','neutral_b','margin'))
    v=q['values']
    ensure(v['grid'] in ('split','only_A','only_B'),'Укажите split, only_A или only_B')
    number(v['v_ln'],1,1000);number(v['v_ll'],1,1000)
    ensure(abs(v['v_ll']-v['v_ln']*sqrt(3))<=v['v_ll']*.015,'Проверьте линейное и фазное напряжения')
    number(v.get('scale',1.),.01,2)
    number(v.get('margin',0),0,99)
    for side in ('a','b'):
        for tag in ('source_','neutral_'):
            if tag+side in v:number(v[tag+side],.001,1000000)
    for k,mult in q.get('limits',{}).items():number(mult,0,1)


def candidates(d):
    if d['phase']!='AUTO':return [d['phase']]
    return sorted(d.get('allowed_phases',LINES))


def definition(d):
    free=d['phase']=='AUTO'
    if 'allowed_phases'in d:
        keys=d['allowed_phases']
        ensure(type(keys)is list and 0<len(keys)<=3 and all(x in LINES for x in keys)
               and len(set(keys))==len(keys) and free,'Допустимые фазы задают только для AUTO')
    if free:
        ensure(d['zone'] in ('A','B') and d['class']in LOADS and d['domain']=='AC240' and d.get('poles')in (1,2),
               'AUTO допускается для однофазной нагрузки секции')
    if 'thd_i'in d:number(d['thd_i'],0,10)


def shape(m):
    entries={x['zone']:x for x in m['duties'].values()if x['class']=='entry'}
    tie=next((x for x in m['duties'].values()if x['class']=='tie'),None)
    cases=[q for k,q in sorted(m['modes'].items()) if q['category']=='ac_case']
    return entries,tie,cases


def validate(m):
    entries,tie,cases=shape(m)
    free=[n for n,d in m['duties'].items() if d['phase']=='AUTO']
    ensure(not free or cases,'AUTO требует хотя бы один режим ac_case')
    if not cases:return
    ensure('AC_LINE'not in m['measures'],'Не смешивайте профиль AC_LINE и режимы ac_case в одинаковой нагрузке')
    ensure(entries and set(entries)<=set('AB'),'Нужен ввод секции A или B')
    ensure(len(cases)<=512,'Максимум 512 явно заданных режимов ac_case')
    ids=set()
    for n,d in m['duties'].items():
        if d['class']=='dc_bank':ids.add(n);continue
        if d['zone']not in entries or d['class'] not in LOADS:continue
        ids.add(n)
        ensure(d['phase']in ('L1','L2','L3','3L','AUTO') if entries[d['zone']]['phase']=='3L'else d['phase']=='L',
               'Несовместимый ввод и фаза '+n)
        ensure(d.get('demand_kind','power') in ('power','current','impedance'),'Неподдерживаемый закон нагрузки '+n)
        ensure(not ('kw'in d and 'va'in d),'Задайте kW или VA для '+n)
        if d.get('thd_i'):
            ensure('factor'in d and 'cos'not in d,'При THD задайте полный коэффициент мощности '+n)
    for q in cases:
        case_mode(q)
        v=q['values']
        if v['grid']!='split':
            ensure(tie and len(entries)==2,'Передача нагрузки требует двух вводов и секционной связи')
        ensure(set(q.get('limits',{}))<=ids,'Укажите коэффициенты режима только для его нагрузок')
        for k in ('a','b'):
            ensure(k.upper()in entries or not ({'source_'+k,'neutral_'+k}&v.keys()),'Нет источника '+k.upper())


def load_data(m,banks):
    entries,tie,cases=shape(m)
    loads=[];missing=[]
    feeds={p['id']:p['selected']['feeds']for p in banks if p.get('selected')}
    def skip(n,s):
        missing.append(dict(service=n,reason=s))
    for k,d in sorted(m['duties'].items()):
        kind=d['class'];z=d['zone']
        if kind in ('pe','entry','tie'):continue
        if kind=='dc_bank':
            if k not in feeds or any(i not in entries for i in feeds[k]):
                skip(k,'Не определены все первичные входы источников');continue
            alternatives=[(k+'.'+p,p,[(d['continuity'].get('phase','L1')if entries[p]['phase']=='3L'else 'L')])
                          for p in feeds[k]]
        elif z in entries and kind in LOADS:
            alternatives=[(k,z,candidates(d))]
        else:
            skip(k,'Требуется отдельная модель нагрузки');continue
        pf=d.get('factor',d.get('cos'))
        if not pf or ('kw'not in d and 'va'not in d):
            skip(k,'Нужны мощность и коэффициент мощности');continue
        thd=d.get('thd_i',0.)
        ensure(pf*sqrt(1+thd**2)<=1.00000001,'Несовместимые коэффициент мощности и THD у '+k)
        w=d['kw']*1000 if 'kw'in d else d['va']*pf
        for label,owner,phases in alternatives:
            loads.append(dict(service=k,key=label,phase=phases[0],choices=phases,section=owner,
                              automatic=d['phase']=='AUTO',w=w,pf=pf,thd=thd,refs=d['refs'],role=kind,
                              law=d.get('demand_kind','power'),tag=d.get('tag',k)))
    for d in list(entries.values())+([tie]if tie else []):
        if not d.get('trip',d.get('amps')):skip(d['id'],'Нет допустимого тока аппарата')
    for k in [q['service']for q in missing]:
        ensure(m['duties'][k]['phase']!='AUTO','Для выбора фазы нужны полные данные ветви '+k)
    for x in loads:
        if x['role']!='dc_bank' and not m['duties'][x['service']].get('trip',m['duties'][x['service']].get('amps')):
            skip(x['key'],'Нет допустимого тока нагрузки')
    return loads,missing


def factor(q,x):
    return q.get('limits',{}).get(x['service'],0. if x['role']=='spare'else 1.)


def vector(q,x,phase):
    v=q['values'];scale=v.get('scale',1.)
    source=SimpleNamespace(V=v['v_ln'],VL=v['v_ll'])
    current=Bundle(source,scale)
    watt=x['w']*factor(q,x)*scale**{'power':0,'current':1,'impedance':2}[x['law']]
    current.add('L1' if phase=='L'else phase,watt,x['pf'],x['thd'])
    return current.s


def carriers(entries,tie):
    return [*sorted(entries)]+(['tie']if tie else [])


def rail_of(grid,side):
    if grid=='split':return [side]
    return [grid[-1]]+(['tie'] if side!=grid[-1]else [])


def rating(d,v,zone):
    side=zone.lower()
    limit=d.get('trip',d.get('amps',0))
    neutral=d.get('neutral',limit)
    margin=1-v.get('margin',0)/100
    main=min(limit,v.get('source_'+side,limit))
    n=min(neutral,v.get('neutral_'+side,v.get('source_'+side,neutral)))
    return np.array([main,main,main,n],float)*margin


def loading(values,limits):
    return np.divide(values,limits,out=np.full_like(values,np.nan,dtype=float),where=limits>0)

def indices(sizes,count,seed):
    """Index 0 is reproducible. For bounded sweeps retain the seed and exact ordinal of every trial."""
    total=prod(sizes)
    if total<=count:return list(range(total))
    # A cyclic rotation provides a balanced starting point before sampled trials.
    known={0}
    for j in range(3):
        a=0
        for i,b in enumerate(sizes):a=a*b+(j+i)%b
        if len(known)<count:known.add(a)
    rnd=Random(seed)
    if total<count*2:
        known.update(rnd.sample([i for i in range(total)if i not in known],count-len(known)))
    else:
        while len(known)<count:known.add(rnd.randrange(total))
    return sorted(known)


def decode(i,counts):
    p=[]
    for b in reversed(counts):
        i,j=divmod(i,b);p.append(j)
    return p[::-1]


def choose(m,banks):
    """One phase policy across all supply modes. Scores include each live neutral."""
    entries,tie,cases=shape(m)
    if not cases:return {}
    loads,missing=load_data(m,banks)
    free=[x for x in loads if x['automatic']]
    rail=carriers(entries,tie)
    config=m['settings']
    seed=config['seed']
    counts=[len(x['choices']) for x in free]
    total=prod(counts)
    n=len(cases);legs=len(rail)
    devices=dict(entries)
    if tie:devices['tie']=tie
    lim=np.stack([[rating(devices[k],q['values'],k)for k in rail]for q in cases])
    base=np.zeros((n,legs,4,3))
    variants=[];fixed={}
    for x in loads:
        series=[]
        for phase in x['choices']:
            mat=np.zeros_like(base)
            for j,q in enumerate(cases):
                v=vector(q,x,phase)
                for side in rail_of(q['values']['grid'],x['section']):
                    mat[j,rail.index(side)]=v
            series.append(mat)
        if x['automatic']:variants.append(np.stack(series))
        else:
            base+=series[0];fixed[x['key']]=x['phase']
    targets=indices(counts,min(config.get('balance_budget',4096),LIMIT),seed)
    step=max(1,min(1024,150000//(n*legs)))
    effort=[]
    for start in range(0,len(targets),step):
        subset=targets[start:start+step]
        indexes=np.array([decode(i,counts)for i in subset],dtype=int)
        v=np.broadcast_to(base,(len(indexes),*base.shape)).copy()
        for k,mat in enumerate(variants):v+=mat[indexes[:,k]]
        currents=np.linalg.norm(v,axis=-1)
        use=loading(currents,lim)
        ratio=np.nan_to_num(use,nan=0.)
        breach=(ratio>1+1e-10).sum(axis=(1,2,3))
        peak=ratio.reshape(len(subset),-1).argmax(axis=1)
        neutral=currents[:,:,:,3].max(axis=(1,2))
        for i,ordinal in enumerate(subset):
            j,r,p=map(int,np.unravel_index(peak[i],lim.shape))
            effort.append(dict(index=str(ordinal),peak=round(float(ratio[i,j,r,p]),10),
                        failed=int(breach[i]),neutral=round(float(neutral[i]),6),case=cases[j]['id'],
                        service=devices[rail[r]]['id'],pole=AC[p],amps=round(float(currents[i,j,r,p]),7),
                        limit=round(float(lim[j,r,p]),7)))
    effort.sort(key=lambda v:(v['failed'],v['peak'],v['neutral'],int(v['index'])))
    winner=effort[0]
    codes=decode(int(winner['index']),counts)
    selected={x['service']:x['choices'][i]for x,i in zip(free,codes)}
    labels=[dict(service=x['service'],allowed=x['choices'],chosen=selected[x['service']],refs=x['refs'])for x in free]
    return dict(ac_plan=dict(selected=selected,free=labels,fixed=fixed,total=str(total),tried=len(effort),
                             enumerated=len(effort)==total,seed=seed,best=winner,
                             below=sum(t['failed']==0 for t in effort),missing=missing,
                             cases=[q['id']for q in cases],refs=sorted({k for q in cases for k in q['refs']}),
                             scope='Проверка вводов, секционного аппарата и нейтрали. '
                                   'Ранжирование по числу превышений, загрузке худшего полюса и току N. '
                                   'Токи и собственная защита каждой нагрузки проверяются после синтеза.'),
                ac_trials=effort,ac_loads=loads)


def resolved(m,plan):
    if not plan or not plan.get('selected'):return m
    fixed=plan['selected']
    for n,ph in fixed.items():
        d=m['duties'][n]
        ensure(d['phase']=='AUTO' and ph in candidates(d),'Попытка менять зафиксированную фазу '+n)
    return dict(m,duties={k:dict(v,phase=fixed[k]) if k in fixed else v for k,v in m['duties'].items()})


def switches(m,q):
    grid=q['values']['grid']
    state={}
    for d in m['duties'].values():
        k=d['id']
        if d['class']=='entry':state[k+'_CB']=grid=='split' or grid[-1]==d['zone']
        if d['class']=='tie':
            state[k+'_CB']=state[k+'_FAST']=grid!='split'
        if d['class']=='spare':state[k+'_CB']=q.get('limits',{}).get(k,0)>0
    return state


def trace(b,graph,entry,branch,tie,target,phase):
    """Resolve each supplied pole on the emitted edges. An alias is not a path."""
    import networkx as nx
    from .panel_branch import _path
    supply=entry['zone']
    service=branch['service']
    side=branch['section']
    expected=([phase,'N'] if phase!='3L' else list(AC))
    if branch['role']=='dc_bank':
        # Reverse trace to the AC side of the converter only.
        dev=service+'.PS_'+side
        path=next((r['input'] for r in b['actions'] if r.get('start')==dev and r['kind']=='conversion'),[])
    else:path=target.get('conductors',[])
    result=[]
    for i,pin in enumerate(expected):
        source='GRID.'+supply+'.'+pin
        dest=path[i] if i<len(path)else ''
        way=_path(graph,source,dest)if dest else []
        devs={bnd['device']for bnd in b['arcs']if bnd['id']in way}
        expected_gap=bool(tie and supply!=side)
        through=bool(tie and {tie['id']+'.CB',tie['id']+'.FAST'}<=devs)
        origins=sorted(s for s in nx.ancestors(graph,dest) if s.startswith('GRID.') and
                       s.rsplit('.',1)[-1]in ('L',*AC)) if dest in graph else []
        operated=(service+'.IN_'+side) if branch['role']=='dc_bank'else (service+'.CB')
        direct=pin=='N'and (branch['role']=='dc_bank'or (target.get('conductors') or [None])[-1]==bar_node(side,pin))
        ok=bool(way and origins==[source]and entry['id']+'.CB'in devs and through==expected_gap and
                (direct or operated in devs))
        result.append(dict(pole=pin,source=source,end=dest,edges=way,origins=origins,passed=ok))
    return result


def bar_node(zone,pin):return 'BUS.'+zone+'.'+pin

def verify(m,b,plan):
    """Replay the chosen duty phases by following the real poles, including N."""
    if not plan:return {}
    info=plan['ac_plan']
    entries,tie,cases=shape(m)
    rails=carriers(entries,tie);devices=dict(entries)
    if tie:devices['tie']=tie
    ports={p['service']:p for p in b['ports']if p['kind']in ('load','spare')}
    rows=[];paths=[];defects=[];gap=[];peak=0.;violations=0
    def add(q,leg,service,phases,vec,limits,refs,unknown=False):
        nonlocal peak,violations
        current=np.linalg.norm(vec,axis=-1)
        for index in phases:
            percent=None if limits[index]<=0 else float(current[index]/limits[index])
            ok=None if percent is None else percent<=1+1e-10
            if leg!='load' and percent is not None:
                peak=max(peak,percent)
                if not ok:violations+=1
            if ok is True and unknown:ok=None
            value=dict(case=q['id'],grid=q['values']['grid'],service=service,role=leg,
                pole=AC[index],amps=round(float(current[index]),7),limit=round(float(limits[index]),7) or None,
                delta=None if percent is None else round(float(limits[index]-current[index]),7),
                use=None if percent is None else round(percent,8),refs=sorted(set(q['refs'])|set(refs)),passed=ok)
            rows.append(value)
            if ok is False:defects.append(value)
            if ok is None:gap.append(value)
    for q in cases:
        grid=q['values']['grid']
        g=live_network(b,switches(m,q))
        aggregate={k:np.zeros((4,3))for k in rails}
        partial=bool(info['missing'])
        for x in plan['ac_loads']:
            duty=m['duties'][x['service']]
            phase=duty['phase'] if x['automatic']else x['phase']
            current=vector(q,x,phase)
            zone=x['section'];z=rail_of(grid,zone)
            if x['role']=='spare'and not factor(q,x):continue
            route=trace(b,g,entries[z[0]],x,tie,ports.get(x['key'],{}),phase)
            ok=bool(route and all(v['passed']for v in route))
            paths.append(dict(case=q['id'],branch=x['key'],service=x['service'],phase=phase,
                title=duty['title'],grid=grid,from_section=z[0],section=zone,tie=len(z)==2,
                multiplier=factor(q,x),poles=route,refs=x['refs'],passed=ok))
            if not ok:partial=True
            for leg in z:aggregate[leg]+=current
            if x['role']!='dc_bank':
                indices0=[0,1,2,3]if phase=='3L'else [0 if phase=='L'else LINES.index(phase),3]
                add(q,'load',x['service'],indices0,current,rating(duty,q['values'],'load'),x['refs'],not ok)
        for side,vec in aggregate.items():
            dev=devices[side]
            indices0=[0,1,2,3]if dev['phase']=='3L'else [0,3]
            add(q,'transfer'if side=='tie'else 'source',dev['id'],indices0,vec,rating(dev,q['values'],side),dev['refs'],partial)
    coherent=bool(abs(info['best']['peak']-peak)<1e-7 and info['best']['failed']==violations)
    fault=next((p for p in paths if not p['passed']),None)
    missing=info['missing']
    passed=False if defects or fault or not coherent else None if gap or missing or not paths else True
    review=dict(passed=passed,consistent=coherent,paths=len(paths),invalid_paths=sum(not x['passed']for x in paths),
                cases=len(cases),poles=len(rows),unknown=len(gap),failed=len(defects),missing=missing,
                first=fault or (defects+gap or [None])[0],maximum=round(peak,7),
                limited=not info['enumerated'],tried=info['tried'],total=info['total'],
                scope='Только заданные установившиеся режимы. Нагрузка с указанным полным коэффициентом мощности. '
                      'Гармоники учтены по верхней сумме модулей. Трансформаторы, потери кабеля, КЗ и динамика не рассчитаны этим методом.')
    return dict(ac_review=review,ac_poles=rows,ac_paths=paths)


def current(test,data):
    here={x['case']for x in data.get('ac_poles',())}
    want=set(test['profiles'])
    used=[r for r in data.get('ac_poles',())if r['case']in want and r['service']==test['service']]
    missing=sorted(want-{x['case']for x in used})
    worst=min((p for p in used if p['delta']is not None),key=lambda r:r['delta'],default=None)
    target=test.get('min_reserve_a',0)
    wrong=any(v['passed']is False or (v['delta']is not None and v['delta']+1e-7<target)for v in used)
    pending=bool(missing or not want<=here or any(v['passed']is None for v in used) or not data.get('ac_review',{}).get('consistent'))
    return (False if wrong else None if pending or not used else True),dict(
        service=test['service'],required_a=target,missing=missing,worst=worst,poles=len(used),
        scope='Запас тока каждой фазы и нейтрали в перечисленных режимах.')
