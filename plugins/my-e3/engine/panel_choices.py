"""Constrained contact packing. Objective order is shared by single- and mixed-type plans.

The integer variables denote counts of real compatible devices. A transfer
pole can serve one NO, one NC or one changeover. It cannot serve two independent
loads. Four covering inequalities express exactly those possible matchings.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache

import networkx as nx
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from .common import digest,ensure,fields,integer,number,string,symbol


def check_settings(s):
    for g in s['separate']:
        ensure(type(g) is list and 2<=len(g)<=256,'Назовите разные функции для разделения')
        for n in g:symbol(n)
        ensure(len(set(g))==len(g),'Повтор в группе разделения')
    ensure(isinstance(s['roles'],dict),'Укажите ограничения по ролям')
    for role,allowed in s['roles'].items():
        string(role,60)
        ensure(type(allowed)is list and allowed,'Нет разрешённых семейств для '+role)
        for group in allowed:string(group,100)
    for section in ('costs','rail_ma'):
        ensure(type(s[section])is dict,'Нужен словарь '+section)
        for k,v in s[section].items():
            string(k,100)
            number(v,0,10**9)
    if s['costs']:
        string(s['currency'],16)
        string(s['price_basis'],500)
    for k in s['focus']:symbol(k)
    ensure(len(set(s['focus']))==len(s['focus']),'Повтор функции в области поиска')
    ensure(type(s['separate'])is list and type(s['focus'])is list,'Нужны списки групп и функций')


def partitions(uses, groups):
    """Split only functions which the author explicitly requires to be independent."""
    graph=nx.Graph()
    names=sorted({v['load']for v in uses})
    graph.add_nodes_from(names)
    for group in groups:
        active=sorted(set(group).intersection(names))
        graph.add_edges_from((a,b)for i,a in enumerate(active)for b in active[i+1:])
    # The independent NC leg cannot share its armature with the first.
    # Preserve the separation constraints of its destination as well.
    aliases={}
    for leg in uses:
        if leg.get('independent_of'):
            alias=aliases[leg['pack']]='@clear.'+leg['pack']
            peers=list(graph.neighbors(leg['load']))
            graph.add_edge(alias,leg['load'])
            graph.add_edges_from((alias,p) for p in peers)
    colors=nx.coloring.greedy_color(graph,strategy='saturation_largest_first') if graph.edges else dict.fromkeys(names,0)
    zones=defaultdict(list)
    for leg in uses:
        zones[colors[aliases.get(leg.get('pack'),leg['load'])]].append(leg)
    return list(zones.values())


def capacity(card):
    modes=Counter('co' if a and b else 'no' if b else 'nc' for _,a,b in card['groups'])
    return cover(modes['no'],modes['nc'],modes['co'])


def cover(no,nc,co):
    return co,co+no,co+nc,co+nc+no


def minimum(have,want):
    if any(w and not h for h,w in zip(have,want)):
        return None
    return max(1,max(((w+h-1)//h for h,w in zip(have,want) if h),default=1))


def reasons(card,v,roles,s,lag):
    errors=[]
    if (v not in (220,240) if card.get('ac') else card['voltage']!=(240 if v==220 else v)):
        errors.append('voltage')
    delta=s.get('margin',0)/100
    if not (card.get('minimum',0)<=v*(1-delta) and card.get('maximum',10**7)>=v*(1+delta)):
        errors.append('range')
    if s.get('catalog') and card['code'] not in s['catalog']:
        errors.append('catalog')
    for role in roles:
        allowed=s.get('roles',{}).get(role,[])
        if allowed and card['code'] not in allowed and card.get('family') not in allowed:
            errors.append('role.'+role)
    if lag is not None and card.get('make') is not None and card['make']>lag:
        errors.append('make_ms')
    if 'MAX_MAKE_MS'in s.get('limits',{}) and (card.get('make') is None or card['make']>s['limits']['MAX_MAKE_MS']):
        if 'make_ms'not in errors:errors.append('make_ms')
    if not card.get('groups'):
        errors.append('groups')
    return errors


def measure(names,stock,policy):
    cards=[stock[name]for name in names]
    widths=[c.get('mm') for c in cards]
    prices=[policy.get('costs',{}).get(c['code'],c.get('price')) for c in cards]
    times=[c.get('make') for c in cards]
    return dict(count=len(names),contact_slots=sum(len(c['groups']) for c in cards),ma=round(sum(c['ma']for c in cards),6),
                mm=None if None in widths else round(sum(widths),4),
                cost=None if None in prices else round(sum(prices),4),
                make=None if None in times else max(times),
                verified=all(c.get('verified',False) for c in cards))


def rank(values,order):
    metrics=dict(verified=0 if values['verified'] else 1,count=values['count'],power=values['ma'],
                 cost=values['cost'],width=values['mm'],delay=values['make'],groups=values.get('contact_slots'))
    # Isolation is enforced as a compatibility constraint before packing. It
    # cannot be lost in a trade with a lower price or fewer occupied slots.
    return [[int(metrics[k]is None),metrics[k]] for k in order if k in metrics]


def mixed(codes,stock,want,policy,order):
    """HiGHS integer optimization in lexicographic passes, without big-M scoring."""
    cards=[stock[c]for c in codes]
    size=len(cards)
    if size<2:return (),[]
    n=want[-1]
    limits=np.full(size,float(n))
    cap=np.array([capacity(c) for c in cards],dtype=float).T
    constraints=[LinearConstraint(cap,np.array(want),np.inf)]
    phases=[]
    def solve(cost,bounds):
        if not np.any(bounds):return None
        # A rounded incumbent must retain every fixed earlier objective. Some
        # HiGHS builds lose a row in presolve with fixed columns and scaled mA.
        for presolve in (True,False):
            r=milp(cost,integrality=np.ones(size),bounds=Bounds(np.zeros(size),bounds),constraints=constraints,
                   options={'mip_rel_gap':0.,'presolve':presolve})
            if r.status==2:
                if presolve:continue
                return None
            if r.success and np.isfinite(r.x).all():
                a=np.rint(r.x).astype(int)
                if (np.all(a>=0) and np.all(a<=bounds)
                    and all(np.all(row.A@a>=row.lb) and np.all(row.A@a<=row.ub) for row in constraints)):
                    return a
        raise ValueError('Подбор не прошёл повторную проверку границ и предыдущих целей')
    one=np.ones(size)
    result=solve(one,limits)
    if result is None:return (),[]
    for k in order:
        if k=='isolation':continue
        if k=='verified':
            mask=np.asarray([bool(c.get('verified'))for c in cards])
            candidate=solve(one,limits*mask)
            if candidate is not None:
                result=candidate
                limits*=mask
            phases.append([k,candidate is not None])
            continue
        if k=='count':values=[1]*size
        elif k=='groups':values=[len(c['groups'])for c in cards]
        elif k=='power':values=[round(c['ma']*1000)for c in cards]
        elif k=='delay':values=[c.get('make')for c in cards]
        elif k=='cost':values=[policy.get('costs',{}).get(a,stock[a].get('price'))for a in codes]
        elif k=='width':values=[c.get('mm')for c in cards]
        else:continue
        known=np.array([v is not None for v in values])
        if not all(known):
            candidate=solve(one,limits*known)
            if candidate is None:
                phases.append([k,None])
                continue
            result=candidate
            limits*=known
        if k=='delay':
            # Earliest possible slowest actuator in the parallel group.
            for t in sorted(set(x for x in values if x is not None)):
                bound=limits*np.asarray([v is not None and v<=t for v in values])
                candidate=solve(one,bound)
                if candidate is not None:
                    result=candidate
                    limits=bound
                    phases.append([k,t])
                    break
            continue
        units=10000 if k in ('cost','width') else 1
        cost=np.asarray([round((x or 0)*units) for x in values],dtype=float)
        result=solve(cost,limits)
        ensure(result is not None,'Несовместимые проходы оптимизации')
        goal=int(round(float(cost@result)))
        # High common multipliers on fixed earlier objectives can trigger
        # spurious infeasibility in presolve. Keep the exact integer lattice.
        from math import gcd
        common=gcd(*(int(z) for z in cost)) or 1
        constraints.append(LinearConstraint(cost/common,goal//common,goal//common))
        phases.append([k,goal/units/(1000 if k=='power' else 1)])
    return tuple(c for c,r in zip(codes,result)for _ in range(int(r))),phases


def planner(stock,policy,limit=None):
    order=list(dict.fromkeys([*policy['objectives'],'count','power','width']))
    # The planning context fixes cards, prices, rail limits, fallback timing
    # and the seed. Different assignments with the very same admissible set
    # and demand share the integer programme. Re-evaluate denial by role.
    @lru_cache(maxsize=4096)
    def solve_mix(codes,want,sequence):
        return mixed(codes,stock,want,policy,list(sequence))
    @lru_cache(None)
    def plans(volts,no,nc,co,roles=(),urgent=False):
        want=cover(no,nc,co)
        hard=policy.get('limits',{}).get('MAX_MAKE_MS')
        if hard is None and urgent and 'timing'in policy['passes']:
            hard=limit
        considered=[]
        options=[]
        eligible=[]
        def option(names,steps):
            vals=measure(names,stock,policy)
            scores=rank(vals,order)
            opts=dict(code='+'.join(names) if len(set(names))>1 else names[0],
                      assortment=list(names),rank=scores,steps=steps,**vals)
            options.append(opts)
        for code,c in sorted(stock.items()):
            denied=reasons(c,volts,roles,policy,hard)
            count=minimum(capacity(c),want)
            considered.append(dict(code=code,article=c.get('article'),denied=denied,
                                   single=count,eligible=not denied and count is not None))
            if denied:continue
            eligible.append(code)
            if count:option((code,)*count,[])
        if 'eco'in policy['passes'] and 'select' in policy['passes'] and len(eligible)>1:
            objectives=[order]
            if policy.get('rail_ma') and order[0]!='power':
                objectives.append(['power','count'])
            for sequence in objectives:
                names,steps=solve_mix(tuple(eligible),want,tuple(sequence))
                if names and len(set(names))>1 and not any(o['assortment']==list(names)for o in options):
                    option(names,steps)
        options.sort(key=lambda o:(o['rank'],digest([policy['seed'],o['assortment']])))
        if options:
            best=options[0]['rank']
            scored=[k for k in order if k!='isolation']
            for i,o in enumerate(options):
                o['chosen']=not i
                o['distinguishes']=next((k for k,a,b in zip(scored,best,o['rank'])if a!=b),'seed'if i else None)
        return options,considered
    return plans


def coordinate(options,policy):
    """Choose one complete plan per group under *shared* current constraints."""
    settled={}
    report=[]
    for rail,cap in sorted(policy.get('rail_ma',{}).items()):
        jobs=[q for q in options if q['supply']==rail]
        missing=[q['key'] for q in jobs if not q['options']]
        row=dict(rail=rail,limit_ma=cap,groups=len(jobs),unavailable=missing,
                 scope='Сумма всех возбуждённых катушек. Прочие нагрузки считаются в балансе отдельно.')
        report.append(row)
        if not jobs or missing:
            row.update(passed=None,reason='missing')
            continue
        floor=sum(min(p['ma']for p in j['options'])for j in jobs)
        initial=sum(j['options'][0]['ma'] for j in jobs)
        row.update(minimum_ma=round(floor,6),unconstrained_ma=round(initial,6),changes=[])
        if initial<=cap+1e-8:
            row.update(passed=True,reason='local_optimum',installed_ma=round(initial,6))
            continue
        # First reject an infeasible bound. Never retry by changing a seed.
        if floor>cap+1e-8:
            row.update(passed=False,reason='infeasible',deficit_ma=round(floor-cap,6))
            continue
        flat=[(i,j,o)for i,job in enumerate(jobs)for j,o in enumerate(job['options'])]
        eq=np.zeros((len(jobs),len(flat)))
        for k,(i,j,o) in enumerate(flat):
            eq[i,k]=1
        currents=np.array([o['ma']for _,_,o in flat])
        constraints=[LinearConstraint(eq,1,1),LinearConstraint(currents,0,cap)]
        recorded=[]
        for k in dict.fromkeys([*policy['objectives'],'count','power','width','changes']):
            if k=='isolation':continue
            if k=='changes':
                costs=[int(j!=0)for _,j,_ in flat]
            elif k=='verified':
                costs=[int(not q['verified']) for _,_,q in flat]
            else:
                attribute={'power':'ma','width':'mm','delay':'make','groups':'contact_slots'}.get(k,k)
                costs=[o[attribute]for _,_,o in flat]
            if any(x is None for x in costs):
                recorded.append(dict(objective=k,applied=False,reason='missing'))
                continue
            c=np.asarray(costs,dtype=float)
            result=milp(c,integrality=np.ones(len(flat)),bounds=Bounds(0,1),constraints=constraints,
                        options={'mip_rel_gap':0.})
            ensure(result.success,'Совместное назначение не завершилось для '+rail)
            select=np.rint(result.x).astype(int)
            optimum=float(c@select)
            constraints.append(LinearConstraint(c,optimum-1e-7,optimum+1e-7))
            recorded.append(dict(objective=k,applied=True,value=round(optimum,7)))
        ensure(np.all(eq@select==1) and float(currents@select)<=cap+1e-7,'Недопустимая комбинация комплектов')
        for k,(i,j,o) in enumerate(flat):
            if select[k] and j:
                job=jobs[i]
                settled[job['key']]=j
                row['changes'].append(dict(key=job['key'],before=job['options'][0]['assortment'],after=o['assortment']))
        row.update(passed=True,reason='combined',installed_ma=round(float(currents@select),6),steps=recorded)
    return settled,report


def separation(model,choices):
    wanted=[set(x) for x in model['settings']['separate']]
    used=defaultdict(set)
    for pin in choices.get('wire_contacts',[]):
        keys=set(pin.get('shared_by',[]))|{pin['output']}
        used[pin['owner']].update(keys)
    results=[]
    for group in wanted:
        conflicts=[dict(part=t,loads=sorted(s&group)) for t,s in sorted(used.items()) if len(s&group)>1]
        touched=set.union(set(),*used.values())
        missing=sorted(group-touched)
        results.append(dict(functions=sorted(group),conflicts=conflicts,absent=missing,
                            passed=False if conflicts else None if missing else True,
                            scope='Разделение исполнительных групп и корпусов. Общие входы и питание требуют отдельного анализа.'))
    return results
