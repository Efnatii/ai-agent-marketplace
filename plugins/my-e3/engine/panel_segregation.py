"""Separate dissimilar circuits without rewiring any terminal or breaking a route.

One exchange changes only the two seats and the paths of incident nets. The
complete routes are rebuilt from scratch at the end as an independent guard.
This is not an insulation coordination or EMC certificate.
"""
from collections import Counter,defaultdict
from itertools import combinations
from functools import lru_cache
import math

from .panel_route import adjacency,exit_side,group,pins,route,walk
from .panel_wireway import section
from .common import ensure


def clear_set(paths):
    return {name for name,q in paths['links'].items() if q['complete'] and not q['limits']}


def separate(spec,result,data,initial,*,budget=24000,cross=False):
    from .panel_locality import objective
    report=dict(before=objective(initial),used=False,changes=0,probes=0,limit=budget,
                lost=[],gained=[],verified=False,exhaustive=False)
    units=result['placements']
    if not units or (not initial['mixed'] and not cross) or budget<1:
        return initial,report
    faces={f['id']:f for f in spec['faces']}
    cfg=spec['assumptions']
    ducts=[o for o in spec['obstacles']if o['kind']=='duct']+result['added']
    new_ids={d['id']for d in result['added']}
    graph=adjacency(faces,ducts)
    cluster={d['id']:d['cluster']for d in initial['fill']}
    rows={r['id']:r for r in result['rows']}
    seats=[tuple(rows[u['row']]['ducts'])for u in units]
    groups=defaultdict(list)
    for i,(u,pair) in enumerate(zip(units,seats)):
        # The local pass keeps each exit on the same duct island. A later
        # pass may cross an island only if no previously joined net splits.
        kind=tuple(u.get(k)for k in ('article','socket','width','height','depth'))
        groups[(kind,() if cross else tuple(cluster[k]for k in pair))].append(i)
    positions={u['id']:i for i,u in enumerate(units)}
    owners=defaultdict(list);counts=defaultdict(Counter);domains=defaultdict(set)
    for n,row in pins(data)[0].items():
        for who,domain,label in row.values():
            if who not in positions:continue
            i=positions[who];use=exit_side(label)
            owners[i].append((n,use))
            counts[n][seats[i][use]]+=1
            domains[group(domain)].add(n)
    AC,DC=domains['AC'],domains['DC']
    ready={n for n,q in initial['links'].items() if q['complete'] and 'domain' not in q['limits']}
    eligible={n for n,q in initial['links'].items() if not set(q['gaps'])-{'disconnected'}}
    moving={k for k,f in faces.items() if f['role']=='door'}
    surface={v['id']:v['face']for v in initial['fill']}
    def cuts(ends):
        faces={surface[k]for k in ends}
        return (len({cluster[k]for k in ends}),faces & moving if len(faces)>1 else set())
    passage={n:cuts(q['ends'])for n,q in initial['links'].items()}
    link={n:set(q['ends']).union(*q['segments']) for n,q in initial['links'].items()}
    use=defaultdict(set)
    for n,run in link.items():
        for k in run:use[k].add(n)
    area=math.pi*(cfg['wire_od']/2)**2
    cap={d['id']:section(faces[d['face']],d,cfg,d['id']in new_ids)[0]for d in ducts}
    def quality(key,load):
        ac=len(load & AC);dc=len(load & DC)
        return (len(load)*area>cap[key],bool(ac and dc),ac*dc,len(load))
    scores={k:quality(k,use[k]) for k in graph}
    risk={k for k,j in scores.items() if j[0] or j[1]}
    shortest={}
    @lru_cache(maxsize=8192)
    def tree(ends):
        return walk(graph,cluster,ends,shortest)[0]
    plan=list(range(len(units)))
    def propose(u,v):
        a,b=seats[plan[u]],seats[plan[v]]
        if a==b:return
        edits=defaultdict(Counter)
        for who,s,t in ((u,a,b),(v,b,a)):
            for n,level in owners[who]:
                if s[level]!=t[level]:
                    edits[n][s[level]]-=1
                    edits[n][t[level]]+=1
        future={};add=defaultdict(set);sub=defaultdict(set)
        locations={};completed=set();crossings=Counter();joined=0
        for n,diff in edits.items():
            if not any((counts[n][k]>0)!=(counts[n][k]+v>0) for k,v in diff.items()):continue
            ends=frozenset(k for k in (set(counts[n])|diff.keys()) if counts[n][k]+diff[k]>0)
            if cross:
                prior,old_doors=passage[n]
                pieces,new_doors=locations[n]=cuts(ends)
                if prior==1 and pieces>1:return
                if pieces==1 and prior>1 and n in eligible:completed.add(n)
                joined+=prior-pieces
                crossings.update(new_doors)
                crossings.subtract(old_doors)
            run=tree(ends)
            prev=link[n]
            for k in run-prev:add[k].add(n)
            for k in prev-run:sub[k].add(n)
            future[n]=run
        if not future or any(count>0 for count in crossings.values()):return
        loads={};metrics={};risk2=set(risk)
        sensitive=set(future);mix=penalty=length=0
        for k in sub.keys()|add.keys():
            load=loads[k]=(use[k]-sub[k])|add[k]
            old=scores[k]
            value=metrics[k]=quality(k,load)
            if value[0] and (not old[0] or value[3]>old[3]):return
            mix+=value[1]-old[1];penalty+=value[2]-old[2];length+=value[3]-old[3]
            if (value[0] or value[1])!=(k in risk):
                sensitive.update(load)
                if k in risk:risk2.discard(k)
                else:risk2.add(k)
        if mix>0:return
        gain=0
        for n in sensitive & ready:
            after=not (future.get(n,link[n]) & risk2)
            before=not (link[n] & risk)
            if before and not after:return
            if after and not before:gain+=1
        target=(gain,len(completed),-sum(crossings.values()),-mix,joined,-penalty,-length)
        if target>(0,)*len(target):
            return edits,future,loads,metrics,risk2,locations,completed

    tried=made=0
    for iteration in range(5):
        initial_steps=made
        for members in groups.values():
            for u,v in combinations(members,2):
                if tried>=budget:break
                if seats[plan[u]]==seats[plan[v]]:continue
                tried+=1
                candidate=propose(u,v)
                if candidate is None:continue
                edits,future,loads,metrics,risk,locations,completed=candidate
                passage.update(locations)
                ready.update(completed-domains['unknown'])
                for n,diff in edits.items():
                    counts[n].update(diff)
                    for key in diff:
                        if not counts[n][key]:del counts[n][key]
                link.update(future);use.update(loads);scores.update(metrics)
                plan[u],plan[v]=plan[v],plan[u]
                made+=1
            if tried>=budget:break
        if made==initial_steps or tried>=budget:break
    report.update(changes=made,probes=tried)
    if not made:return initial,report
    ensure(sorted(plan)==list(range(len(units))),'Повтор места аппарата при разнесении')
    placed=[dict(u,box=units[j]['box'],row=units[j]['row'],face=units[j]['face'])
            for u,j in zip(units,plan)]
    after=route(spec,dict(result,placements=placed),data)
    delta=clear_set(after)-clear_set(initial)
    lost=clear_set(initial)-clear_set(after)
    unchanged=all(set(after['links'][n]['gaps'])<=set(q['gaps'])for n,q in initial['links'].items())
    verified=unchanged and all(set(q['ends']).union(*q['segments'])==link[n]
                               for n,q in after['links'].items())
    report.update(verified=verified,lost=sorted(lost),gained=sorted(delta),after=objective(after))
    from .panel_passage import doors
    start,end=doors(spec,initial),doors(spec,after)
    reduced=cross and sum(start.values())>sum(end.values())
    if (verified and not lost and after['mixed']<=initial['mixed'] and
        after['overfilled']<=initial['overfilled'] and all(n<=start.get(k,0)for k,n in end.items()) and
        (delta or reduced or after['routed']>initial['routed'] or after['mixed']<initial['mixed'])):
        result['placements']=placed
        report['used']=True
        return after,report
    return initial,report
