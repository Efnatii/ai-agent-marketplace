"""Improve placement using continuity of the measured duct network.

Only equal envelopes on the same mounting technology are interchangeable.
No permutation edits a circuit. Recount terminal groups, fill and isolation
on the selected geometric arrangement, including the control arrangement.
"""
from collections import defaultdict
from .common import ensure
from .panel_route import pins,exit_side,route


def objective(data):
    return {k:data[k]for k in ('routed','clear','mixed','overfilled','located','internal')}


def optimise(spec,result,data,initial,*,budget=80000,door_cost=0):
    units=result['placements']
    positions={v['id']:i for i,v in enumerate(units)}
    k0=objective(initial)
    if not units:return initial,dict(before=k0,after=k0,probes=0,steps=0,used=False)
    by_row={k['id']:k['ducts'] for k in result['rows']}
    domain={a['id']:a['cluster'] for a in initial['fill']}
    pair=[tuple(by_row[u['row']])for u in units]
    island=[tuple(domain[d]for d in p) for p in pair]
    moving={f['id'] for f in spec['faces'] if f['role']=='door'}
    panels=[u['face'] for u in units]
    cases=defaultdict(list)
    for i,unit in enumerate(units):
        cases[unit['width'],unit['height'],unit['depth'],unit['article'],unit.get('socket') or ''].append(i)
    nets,open_ends=pins(data)
    incidence=defaultdict(set);edges=[];local=[]
    for name,p in sorted(nets.items()):
        endpoints=[(positions[u],exit_side(s))for u,_,s in p.values() if u in positions]
        if len(endpoints)<2 or len(endpoints)>24:continue
        for u,_ in endpoints:incidence[u].add(len(edges))
        edges.append(endpoints)
        local.append(len(endpoints)==len(p) and name not in open_ends)
    plan=list(range(len(units)))
    def score(i):
        parts=set();ducts=set();faces=set()
        for u,k in edges[i]:
            seat=plan[u]
            parts.add(island[seat][k]);ducts.add(pair[seat][k])
            if door_cost:faces.add(panels[seat])
        # Lexicographic preference for whole routes, then fewer component
        # boundaries, then service from a common duct.
        burden=len(faces & moving) if len(faces)>1 else 0
        return 500*(local[i] and len(parts)==1)-5*len(parts)-len(ducts)-door_cost*burden
    weights=[score(i)for i in range(len(edges))]
    steps=0;probes=0
    selected=None
    from .panel_passage import doors
    def rank(r):
        charge=sum(doors(spec,r).values()) if door_cost else 0
        return (500*(r['clear']+r['routed'])-door_cost*charge,
                r['clear'],-r['overfilled'],-r['mixed'])
    current=initial
    candidates=[]
    for sweep in range(5):
        old=steps
        for key in sorted(cases):
            group=cases[key]
            if len(group)<2:continue
            for n,u in enumerate(group):
                if probes>=budget:break
                best=0;winner=None
                for v in group[n+1:]:
                    if probes>=budget:break
                    if pair[plan[u]]==pair[plan[v]]:continue
                    affected=incidence[u]|incidence[v]
                    if not affected:continue
                    probes+=1
                    plan[u],plan[v]=plan[v],plan[u]
                    delta=sum(score(i)-weights[i]for i in affected)
                    plan[u],plan[v]=plan[v],plan[u]
                    if delta>best:best=delta;winner=v
                if winner is not None:
                    v=winner
                    plan[u],plan[v]=plan[v],plan[u]
                    for i in incidence[u]|incidence[v]:weights[i]=score(i)
                    steps+=1
        if steps==old:break
        ensure(sorted(plan)==list(range(len(units))),'Нарушена взаимно однозначная расстановка')
        placed=[]
        for i,j in enumerate(plan):
            original=units[i]
            seat=units[j]
            ensure(all(original[k]==seat[k]for k in ('width','height','depth','article')),
                   'При смене места изменился типоразмер')
            placed.append(dict(original,box=seat['box'],row=seat['row'],face=seat['face']))
        now=route(spec,dict(result,placements=placed),data)
        candidates.append(dict(step=sweep+1,probes=probes,doors=doors(spec,now),**objective(now)))
        if rank(now)>rank(current) and now['routed']>=initial['routed'] and now['overfilled']<=initial['overfilled']:
            current=now
            selected=placed
        if probes>=budget:break
    moved=0
    if selected:
        moved=sum(a['box']!=b['box']for a,b in zip(units,selected))
        result['placements']=selected
    return current,dict(before=k0,after=objective(current),probes=probes,steps=steps,moved=moved,
                        used=bool(selected),search=candidates,limit=budget,door_cost=door_cost,exhaustive=False)
