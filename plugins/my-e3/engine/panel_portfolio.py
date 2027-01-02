"""Whole-panel selection. The solver receives demands and admissible devices, never user wiring.

Only complete integral selections can become compiler candidates. Four
covering inequalities describe common, normally open and normally closed
groups. The final assembly is reallocated and checked on its actual terminals.
"""
from collections import Counter, defaultdict
from math import gcd
from functools import reduce

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix

from .common import digest,ensure,fields,integer,number,string
from .panel_choices import capacity,cover
from .panel_mount import units,intervals
from .panel_rules import VOLTAGES


def validate(limits):
    ensure(type(limits) is dict and limits,'Задайте общие условия подбора')
    fields(limits,(),('max_coils','max_va','max_pitch_mm','mount','per_supply','limit_growth'))
    if 'max_coils' in limits:integer(limits['max_coils'],1,100000)
    if 'max_va' in limits:number(limits['max_va'],.00001,10**8)
    if 'max_pitch_mm' in limits:ensure(units(limits['max_pitch_mm'])>0,'Нужна положительная длина')
    if 'mount' in limits:string(limits['mount'],96)
    for k in ('per_supply','limit_growth'):
        ensure(type(limits.get(k,False)) is bool,'Нужен логический признак '+k)


def winding_totals(coils):
    """Reuse the integer lattice of the device selector for derived limits.

    Display rounding is not an admissibility constraint. Unknown coils are
    carried by the separate completeness check and cannot be certified.
    """
    currents=Counter()
    power=0
    for q in coils:
        if q.get('ma') is None:continue
        value=round(q['ma']*100000)
        power+=value*VOLTAGES[q['domain']]
        currents[q['supply']]+=value
    return power/10**8,{k:v/10**5 for k,v in sorted(currents.items())}


def specification(it,opts,base):
    """The owner can select an existing measurement, never amend it here."""
    if not opts.get('joint'):return None
    caps=dict(opts['joint'])
    ref=caps.pop('mount',None)
    studies=[r for r in it.get('contracts',[]) if r['kind']=='mount_span' and r['id']==ref and not r.get('retired')]
    ensure(not ref or len(studies)==1,'Укажите действующий опыт с монтажными размерами')
    base_va,base_ma=winding_totals(base['coils'])
    if caps.pop('limit_growth',False):
        for k,v in (('max_coils',len(base['coils'])),('max_va',base_va)):
            caps[k]=min(caps.get(k,v),v)
    rails=it['settings'].get('rail_ma',{}).copy()
    if caps.pop('per_supply',False):
        for q in base['coil_power']:
            name=q['source']
            if not q.get('unknown') and name in base_ma:rails[name]=min(rails.get(name,base_ma[name]),base_ma[name])
    return dict(caps=caps,rails=rails,plan=studies[0] if studies else {},goal=opts['goal'])


def pitch(bases,card):
    base=bases.get(card.get('article'))
    if base and card.get('socket') and base['socket']!=card['socket']:return None
    ticks=[units(v) for v in (card.get('mm'),(base or {}).get('pitch_mm')) if v is not None]
    return max(ticks) if ticks else None


def rail_limit(spec,pack):
    """Restrict control rows to the actual free fragments of the chosen study.
    Breaker side blocks remain in total width and in the breaker footprint.
    The aggregate bound never certifies the subsequent discrete packing.
    """
    from .panel_indication import width
    q=spec['plan']
    ensure(q.get('rails_mm') and q.get('rails_source'),'Нужен измеренный набор реек')
    segments=intervals(q)
    spare=sum(hi-lo for _,lo,hi in segments)
    reserved=sum(units(k['pitch_mm'])*k['count'] for k in q.get('hardware',()))
    side=units(width(pack))
    available=spare-reserved
    ensure(available>0,'Не осталось свободных участков управления')
    caps=spec['caps'].copy()
    limit=(available+side)/1000
    caps['max_pitch_mm']=min(caps.get('max_pitch_mm',limit),limit)
    return dict(spec,caps=caps,rail_budget=dict(segments=len(segments),free_mm=spare/1000,
                reserved_mm=reserved/1000,control_mm=available/1000,breaker_mm=side/1000,
                gap=units(q.get('gap_mm',0)),extras=sum(k['count'] for k in q.get('hardware',()))))


def topology(spec,stock,pack,*,blacklist=()):
    """Translate a design to integer rows. Minimise only named device envelopes.

    Nothing is inferred for an unknown pitch or load. A missing series or an
    unmeasured fixed component is reported rather than silently costed at zero.
    """
    contract=spec['plan']
    bases={q['article']:q for q in contract.get('bases',())}
    rails=pack['supply_map']
    by_id={x['id']:x for x in pack['bodies']}
    groups=pack['switches']
    missing=[]
    from .panel_indication import width
    fixed=Counter(width=units(width(pack)))
    supply=Counter()
    blocked=set(blacklist)
    for coil in pack['coils']:
        body=by_id[coil['id']]
        if body.get('allocation_key'):continue
        w=pitch(bases,body)
        if w is None or coil['ma'] is None:
            missing.append(coil['id'])
            continue
        v=VOLTAGES[coil['domain']]
        ma=round(coil['ma']*100000)
        fixed.update(count=1,width=w,power=v*ma)
        supply[coil['supply']]+=ma
    columns=[]
    jobs=[]
    denied=[]
    input_contacts={}
    profiles={}
    if spec.get('timer_assignment'):
        from .panel_slot_assignment import loads,bounds
        profiles=loads(pack)
        ensure(profiles and spec.get('timer_input_load'),'Нет нагрузок входных контактов')
    if spec.get('timer_input_load'):
        from .panel_timer_isolation import limits as input_limit
        input_contacts={q['signal']:q for q in pack['timer_wiring']['rows']}
    def eligibility(group):
        any_approved=bool(group['options'] and group['options'][0].get('verified'))
        for row in group['considered']:
            code=row['code']
            if row['denied'] or (group['key'],code) in blocked:continue
            c=stock[code]
            if any_approved and not c.get('verified'):continue
            if input_contacts and not profiles and any(input_limit(input_contacts[n],c)=='below'
                   for n in group['consumers'] if n in input_contacts):
                denied.append([group['key'],code])
                continue
            w=pitch(bases,c)
            if w is None or c['ma'] is None:
                denied.append([group['key'],code])
                continue
            yield code,w,c
    for g in groups:
        a=len(columns)
        rail=g['supply']
        v=VOLTAGES[rails[rail]['domain']]
        want=cover(*(g['required'].get(k,0) for k in ('no','nc','co')))
        ensure(want[-1]==g['number'],'Потерян запрос контактной группы')
        for code,w,c in eligibility(g):
            available=capacity(c)
            if not available[-1]:continue
            ma=round(100000*c['ma'])
            columns.append(dict(bank=g['key'],code=code,rail=rail,capacity=available,
                                count=1,width=w,power=ma*v,amp=ma,groups=len(c['groups']),ub=g['number']))
        if a==len(columns):missing.append(g['key'])
        elif profiles:
            extra=bounds(g,profiles,columns[a:],stock)
            if extra:
                want=(*want[:-1],*(need for _,need in extra),want[-1])
                for j,c in enumerate(columns[a:]):
                    row=c['capacity']
                    c['capacity']=(*row[:-1],*(coeff[j] for coeff,_ in extra),row[-1])
        jobs.append((a,len(columns),want))
    return dict(columns=columns,jobs=jobs,missing=missing,denied=denied,fixed=fixed,supply=supply)


def lower_bounds(data):
    """Independent relaxations, never a build or a feasibility certificate.

    Different banks may not share one coil. For each demand row, use the
    cheapest resource per covered slot and round upwards on the integer grid.
    The rows overlap, so take their maximum within a bank. Ignore current
    coupling, losses and co-location; these can only raise the lower bound.
    """
    totals=data['fixed'].copy()
    for a,b,want in data['jobs']:
        best=Counter()
        for i,units_needed in enumerate(want):
            if not units_needed:continue
            local=[(c,c['capacity'][i])for c in data['columns'][a:b] if c['capacity'][i]]
            if not local:return dict(impossible=True)
            for key in ('count','power','width'):
                need=min((units_needed*c[key]+cap-1)//cap for c,cap in local)
                best[key]=max(best[key],need)
        totals.update(best)
    return dict(count=totals['count'],power_va=totals['power']/1e8,pitch_mm=totals['width']/1000,
                impossible=False)


def optimize(spec,stock,pack,*,blacklist=()):
    data=topology(spec,stock,pack,blacklist=blacklist)
    cols=data['columns']
    fixed=data['fixed']
    n=len(cols)
    limits=spec['caps']
    contract=spec['plan']
    result=dict(banks=len(data['jobs']),choices=n,missing=data['missing'],denied=data['denied'],
                limits=limits,supply_limits=spec['rails'],mount=contract.get('id'),
                method='HiGHS',model_only=True,optimal=False,steps=[],
                scope='Выбор корпусов и сравнение сумм для всех возбуждённых катушек. Отдельно проверяются пуск, совместимость, отказы и размещение.')
    if data['missing'] or not n:return {},dict(result,status='missing')
    if spec.get('timer_assignment'):
        result['pole_limits']=dict(banks=sum(len(w)>4 for _,_,w in data['jobs']),
            conditions=sum(len(w)-4 for _,_,w in data['jobs']),method='Hall',physical_approval=False)
    floor=result['lower_bounds']=lower_bounds(data)
    if floor['impossible']:return {},dict(result,status='infeasible',failure='capacity')
    excess={k:round(floor[v]-limits[k],8) for k,v in (
        ('max_coils','count'),('max_pitch_mm','pitch_mm'),('max_va','power_va'))
        if k in limits and floor[v]>limits[k]+1.e-9}
    if excess:return {},dict(result,status='infeasible',failure='lower_bound',excess=excess)
    pre=[];post=[];rr=[];cc=[];val=[]
    def row(terms,lower,upper):
        idx=len(pre)
        pre.append(lower);post.append(upper)
        for k,coef in terms:
            if coef:
                rr.append(idx);cc.append(k);val.append(coef)
    all_k=range(n)
    for a,b,want in data['jobs']:
        seen={}
        for d,demand in enumerate(want):
            if demand:
                coeff=tuple(cols[k]['capacity'][d] for k in range(a,b))
                seen[coeff]=max(demand,seen.get(coeff,0))
        for coeff,demand in seen.items():row(zip(range(a,b),coeff),demand,np.inf)
    from .panel_contact_window import relations
    # Link an upstream device choice to downstream load. Binary selectors
    # apply only where a lower bound cannot already be proven from ratings.
    gates={}
    caps=[x['ub'] for x in cols]
    def active(mask):
        ident=tuple(mask)
        if ident not in gates:
            switch=gates[ident]=len(caps)
            caps.append(1)
            upper_count=sum(caps[i] for i in mask)
            row([(i,1) for i in mask]+[(switch,-upper_count)],-np.inf,0)
            row([(i,1) for i in mask]+[(switch,-1)],0,np.inf)
        return gates[ident]
    reserve=None
    if spec.get('open_priority'):
        from .panel_open_order import pair_margins,order_reserve
        pairs=pair_margins(pack,spec['open_priority'],cols,stock)
        exclusions=sorted(pair for pair,value in pairs.items() if value is None or value<=0)
        for i,j in exclusions:
            row([(active((i,)),1),(active((j,)),1)],-np.inf,1)
        result['timing_exclusions']=len(exclusions)
        if spec.get('open_reserve'):
            reserve=order_reserve(pairs,active,caps,row)
            if not reserve:return {},dict(result,status='infeasible',failure='timing')
    rules=0
    for terms,demand,mask in relations(pack,cols,stock):
        if not mask:
            factor=reduce(gcd,(k for _,k in terms),demand)
            row([(i,k//factor)for i,k in terms],demand//factor,np.inf)
            rules+=1
            continue
        switch=active(mask)
        factor=reduce(gcd,(k for _,k in terms),demand)
        row([(i,k//factor)for i,k in terms]+[(switch,-demand//factor)],0,np.inf)
        rules+=1
    result.update(contact_bounds=rules,switches=len(gates))
    n=len(caps)
    bounds=Bounds(np.zeros(n),caps)
    tests=[]
    def upper(key,terms,room):
        vec=[(k,v) for k,v in terms if v]
        common=reduce(gcd,(v for _,v in vec),0) or 1
        tests.append(dict(key=key,room=room))
        row(((k,v//common) for k,v in vec),-np.inf,room//common)
    if 'max_coils'in limits:
        upper('count',((k,1) for k in all_k),limits['max_coils']-fixed['count'])
    if 'max_va'in limits:
        upper('power',((k,cols[k]['power'])for k in all_k),round(limits['max_va']*1e8)-fixed['power'])
    if 'max_pitch_mm'in limits:
        upper('width',((k,cols[k]['width'])for k in all_k),units(limits['max_pitch_mm'])-fixed['width'])
    policy=spec.get('rail_budget')
    if policy:
        result['rail_budget']=dict(policy)
        gap=policy['gap']
        if gap:
            total=units(policy['control_mm'])+units(policy['breaker_mm'])
            slack=(policy['segments']-policy['extras']-fixed['count'])*gap
            upper('pitch_with_gaps',((k,cols[k]['width']+gap)for k in all_k),total-fixed['width']+slack)
    for name,cap in sorted(spec['rails'].items()):
        upper('rail.'+name,((k,q['amp']) for k,q in enumerate(cols) if q['rail']==name),
              round(cap*100000)-data['supply'][name])
    result['constraints']=len(pre)
    if any(u['room']<0 for u in tests):return {},dict(result,status='fixed_over',negative=[u['key'] for u in tests if u['room']<0])
    mat=csr_matrix((val,(rr,cc)),shape=(len(pre),n))
    constraints=[LinearConstraint(mat,pre,post)]
    steps=result['steps']
    chosen=None
    goals=[spec['goal']]+(['reserve'] if reserve else [])+['count','width','power']
    for goal in dict.fromkeys(goals):
        if goal=='reserve':
            costs=[0]*n
            costs[reserve[0]]=-1
        else:
            costs=[q[goal] for q in cols]+[0]*(n-len(cols))
        common=reduce(gcd,costs) or 1
        target=np.asarray([x//common for x in costs],dtype=float)
        candidate=None
        for presolve in (True,False):
            r=milp(target,integrality=np.ones(n),constraints=constraints,bounds=bounds,
                   options={'mip_rel_gap':0.,'presolve':presolve,'node_limit':1200})
            if not r.success or r.x is None:
                if r.status==2 and presolve:continue
                if r.status==2 and chosen is None:return {},dict(result,status='infeasible')
                break
            x=np.rint(r.x).astype(int)
            if (np.all(x>=0) and np.all(x<=bounds.ub)
                    and all(np.all(c.A@x>=c.lb) and np.all(c.A@x<=c.ub) for c in constraints)):
                candidate=x
                break
        if candidate is None:
            return {},dict(result,status='undetermined',failure=goal)
        chosen=candidate
        optimum=int(target@chosen)
        constraints.append(LinearConstraint(target,optimum,optimum))
        if goal=='reserve':
            ensure(0 < -optimum <= len(reserve[1]),'Не определён временной запас групп')
            result['reserve_ms']=reserve[1][-optimum-1]
            steps.append(dict(goal=goal,value=result['reserve_ms'],unit='ms',basis='catalogue_nominal'))
        else:
            steps.append(dict(goal=goal,value=(optimum*common+fixed[goal])/{'power':1e8,'width':1000}.get(goal,1)))
    picked=defaultdict(list)
    totals=fixed.copy()
    draws=data['supply'].copy()
    for q,x in zip(cols,chosen):
        if not x:continue
        picked[q['bank']].extend([q['code']]*int(x))
        for k in ('count','power','width'):totals[k]+=q[k]*int(x)
        draws[q['rail']]+=q['amp']*int(x)
    ensure(len(picked)==len(data['jobs']),'Неполное распределение корпуса')
    physical=totals['width']/1000
    unknown=sorted(q['key'] for q in pack['switches'] if q['key'] not in picked)
    mm=sum(b-a for _,a,b in intervals(contract))/1000 if contract.get('rails_mm')else None
    result.update(status='optimal',optimal=True,by_rail={k:v/1e5 for k,v in sorted(draws.items())},
        pitch_mm=physical,power_va=totals['power']/1e8,count=totals['count'],fingerprint=digest(picked),
        available_mm=mm,short_by_mm=max(0,round(physical-mm,3)) if mm is not None else None,
        changed=sum(list(q['assortment'])!=picked[q['key']] for q in pack['switches']),incomplete=unknown)
    return dict(picked),result


def verify(pack,decision,contract):
    ensure(decision.get('optimal'),'Нет согласованного результата выбора')
    # Dynamic stages can add an independent buffer. Compare the reconstructed
    # hardware, not just the integer model, before retaining any alternative.
    chosen={q['key']:q['assortment'] for q in pack['switches']}
    ensure(digest(chosen)==decision['fingerprint'],'При восстановлении выбран другой комплект')
    seen={q['id'] for q in pack['coils']}
    ensure(len(seen)==decision['count'],'Выбор и монтаж дают разное число катушек')
    ensure(not pack.get('contact_window',{}).get('rejected'),'Итоговая контактная нагрузка ниже минимума')
    power,assigned=winding_totals(pack['coils'])
    ensure(power==decision['power_va'] and assigned==decision['by_rail'],'Изменилась нагрузка выбранных катушек')
    ensure(abs(power-sum(q['VA'] for q in pack['coil_power']))<.0005,'Изменилась суммарная нагрузка катушек')
    bases={s['article']:s for s in contract.get('bases',())}
    actual={x['id']:x for x in pack['bodies']}
    spans=[pitch(bases,actual[k]) for k in seen]
    if pack.get('side_indication'):
        additions=[q for q in actual.values() if q.get('extension')=='left']
        ensure(len(additions)==len(pack['side_indication']),'Изменилось число боковых блоков')
        spans.extend(units(q['mm']) for q in additions)
        decision['side_mm']=sum(units(q['mm']) for q in additions)/1000
    ensure(None not in spans and sum(spans)==round(1000*decision['pitch_mm']),
           'Потерян размер корпуса или основания')
    currents={v['source']:v['ma'] for v in pack['coil_power']}
    ensure(set(currents)==set(decision['by_rail']) and all(abs(current-decision['by_rail'][k])<.00051 for k,current in currents.items()),
           'Состав токов по источникам изменился')
    ensure(all(not q['unknown'] and q['bodies']==q['known'] for q in pack['coil_power']),'Недостаточно данных о катушках')
    ensure(all(currents.get(k,0)<=cap+1e-5 for k,cap in decision['supply_limits'].items()),
           'Суммарный ток собранного варианта больше заданного')
    decision.update(actual_count=len(seen),actual_pitch_mm=sum(spans)/1000,actual_power_va=power,
                    fit=None,validated=True)
    control=round(decision['actual_pitch_mm']-decision.get('side_mm',0),5)
    decision['control_mm']=control
    if decision.get('available_mm') is not None:
        extras=sum(units(x['pitch_mm'])*x['count'] for x in contract.get('hardware',()))/1000
        decision['control_short_by_mm']=max(0,round(control+extras-decision['available_mm'],5))
    if decision.get('rail_budget'):
        from .panel_mount import read
        verdict,study=read(contract,pack)
        detail=study.get('packing') or {}
        ensure(abs(study['minimum_mm']-control)<1.e-5,'Изменился состав устройств управления')
        decision['rail_budget'].update(discrete_fit=detail.get('fit'),contract_result=verdict,
            gap_mm=study.get('gap_mm'),reason=detail.get('reason'),construction_approval=False)
        ensure(detail.get('fit') is True and not study.get('unknown'),'Не подтверждена разбивка по свободным рядам')
