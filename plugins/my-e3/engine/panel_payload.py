"""Compare a projected bus circuit with the recorded discrete input stream.

Trials separate a bit being false from it being absent, and loss of the
output unit from a master continuing to write old valid data. They do
not imply a maximum field delay or claim an installed fieldbus master.
"""
from collections import defaultdict
import networkx as nx
from .panel_wired import Compiled,path_level


def exercise(m,d,programs,circuits,*,nominal=False):
    from .panel_ingress import evaluate
    from .panel_freshness import adversaries
    cp=Compiled(m,d)
    rewritten={p['id']:p for p in circuits if p['accepted']}
    deps=nx.DiGraph()
    deps.add_nodes_from(rewritten)
    for name,row in cp.rows.items():
        if (name,'SET') not in cp.legs or row['behavior']!='comb':continue
        for u in cp.depends[name]:
            if u in rewritten:deps.add_edge(u,name)
    if not nx.is_directed_acyclic_graph(deps):
        return dict(status='feedback',verified=False)
    order=list(nx.lexicographical_topological_sort(deps))
    sinks=[s for s in order if m['logic'][s]['role']=='permit']
    alarms=[s for s in order if m['logic'][s]['role']=='alarm']
    formulas={p['id']:p['terms'] for p in programs}
    keys={s for terms in formulas.values() for s,w in terms}
    def vector(row,valid):
        return {k:evaluate(terms,row,valid) for k,terms in formulas.items()}
    def conduct(row,frame):
        r=row.copy()
        r.update(frame)
        for k in order:
            cond=cp.conditions[k,'SET']
            leg=routes[k]
            r[k]=int(path_level(cond,leg,r))
        return {k:r[k] for k in order}
    routes={s:[e['edge'] for e in rewritten[s]['electrical']] if s in rewritten else cp.legs[s,'SET'] for s in order}
    comparisons=0
    misses=[]
    samples=0
    first={}
    cases=[]
    minimum={}
    frozen=[]
    seen={}
    diff=defaultdict(int)
    for sc in d.get('scenarios',[]):
        # The recorded delta stream starts at all-zero. Its omission
        # encoding is independent of frame validity on a real bus.
        row=defaultdict(int,dict.fromkeys(keys,0))
        last=None
        prior=None
        changed=[]
        rising=None
        for step in sc['trace']:
            row.update(step['delta'])
            frame=vector(row,keys)
            samples+=1
            now=step['t']
            result=conduct(row,frame)
            wrong={s:[int(row[s]),v] for s,v in result.items() if v!=row[s]}
            comparisons+=len(order)
            if wrong:
                if len(misses)<12:misses.append(dict(case=sc['id'],ms=now,diff=wrong))
                for s in wrong:diff[s]+=1
            for s in sinks:
                if result[s] and s not in first:first[s]=[sc['id'],now]
            if frame!=last or result!=prior:
                changed.append(dict(ms=now,word=''.join(str(int(v)) for v in frame.values()),
                                    levels=result))
            if all(result[s] for s in sinks) and sinks and rising is None:
                rising=(row.copy(),frame,result)
            if not nominal and prior and any(prior[s] and not result[s] for s in sinks):
                delayed=conduct(row,last)
                blocked=[s for s in sinks if prior[s] and not result[s]]
                held=[s for s in blocked if delayed[s]]
                source=[k for k,v in frame.items() if v!=last[k]]
                if source or blocked:
                    challenge=adversaries(last,lambda word:conduct(row,word),blocked)
                    frozen.append(dict(case=sc['id'],ms=now,channels=source,disabled=blocked,still_on=held,
                                       lease=challenge,
                                       issue='repeated_old_frame' if held else 'independent_wiring'))
            if last is not None:
                for k in frame:
                    if last[k]!=frame[k]:
                        if k in seen:
                            delta=now-seen[k]
                            if 0<delta<minimum.get(k,{}).get('ms',float('inf')):
                                minimum[k]=dict(ms=delta,case=sc['id'],t=now,previous=int(last[k]))
                        seen[k]=now
            prior=result
            last=frame
        if nominal or sinks and any(all(x['levels'][s] for s in sinks) for x in changed):
            cases.append(dict(id=sc['id'],trace=changed))
        if rising is not None and 'probe' not in first:
            first['probe']=dict(case=sc['id'],ms=next(v['ms'] for v in changed if all(v['levels'][s] for s in sinks)))
            base=rising
        seen.clear()
    if nominal:
        totals={k:sorted({int(q['word'][i]) for c in cases for q in c['trace']})
                for i,k in enumerate(formulas)}
        return dict(status='mismatch' if diff else 'model' if samples else 'not_run',verified=False,
            samples=samples,comparisons=comparisons,order=order,sinks=sinks,alarms=alarms,
            channels=list(formulas),different=sum(diff.values()),by_sink=dict(diff),errors=misses,
            transitions=cases,observed=totals,shortest=minimum,scope='nominal',injected=False)
    faults=[]
    if 'probe' in first:
        state,ok,expected=base
        def fault(kind,who,word):
            value=conduct(state,word)
            faults.append(dict(kind=kind,source=who,baseline=expected,result=value,
                        inhibited=[s for s in sinks if expected[s] and not value[s]],
                        alarms=[s for s in alarms if not expected[s] and value[s]]))
        for s in sorted(keys):
            fault('missing',s,vector(state,keys-{s}))
        for k in formulas:
            fault('off',k,{**ok,k:False})
        fault('blackout',None,dict.fromkeys(ok,False))
    return dict(status='mismatch' if diff else 'model' if samples else 'not_run',verified=False,
            samples=samples,comparisons=comparisons,order=order,sinks=sinks,alarms=alarms,
            channels=list(formulas),different=sum(diff.values()),by_sink=dict(diff),errors=misses,
            transitions=cases,examples=first,faults=faults,shortest=minimum,stale=frozen,
            replay_unsafe=sum(bool(z['still_on']) for z in frozen),
            after_expiry=sum(bool(z['lease']['at_expiry']) for z in frozen),
            reissued_counter=sum(bool(z['lease']['number_only']) for z in frozen),
            untrusted_time=sum(bool(z['lease']['false_origin']) for z in frozen),scope='settled_discrete')
