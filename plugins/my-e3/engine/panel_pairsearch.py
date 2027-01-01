"""Find live input contexts for difficult edges, then replay both full histories.

Each bit row first changes one common external condition in *both* runs.
The columns change just one other external input on the right. The first
column of each row is its reference. Bit projections never award evidence.
"""
from collections import Counter,defaultdict

from .common import digest
from .panel_association import exclusions
from .panel_control import body,parse
from .panel_histories import _first_fault,_runs
from .panel_reach import _axes,_change,_evaluate
from .panel_sequence import simulate


def lattice(drivers):
    width=len(drivers)+1
    row=(1<<width)-1
    full=(1<<(width*len(drivers)))-1
    origin=full//row
    available=full^origin
    flips={}
    for i,k in enumerate(drivers):
        flips[k]=(row<<(i*width))^(origin<<(i+1))
        available&=~(1<<(i*width+i+1))
    return full,available,flips,lambda x: (x & origin)*row


def prediction(m,focus,drivers,limits):
    """Project the first transition, including pickups and resets.

    A TON may remain active on continued demand. Its expiration time and
    any simultaneous timer completion are intentionally left to replay.
    """
    full,allowed,flip,spread=lattice(drivers)
    order=[]
    for n in m['order']:
        q=m['logic'][n]
        style=q.get('behavior','comb')
        prev=parse(q['expr']) if style in ('hold','edge') else None
        order.append((n,style,body(n,q),q.get('supply'),parse(q['reset']) if 'reset'in q else None,prev))
    keys={n for u,v,rest in focus.values()for n in (u,v,*rest)}
    def project(prior,now,first):
        raw={n:full if x else 0 for n,x in prior.items()}
        state={n:(full if x else 0)^flip.get(n,0)for n,x in now.items()}
        mask=allowed
        for _,n,z in limits:
            bad=state[n]&state[z]
            mask&=~(bad|spread(bad))
        if not mask:return {}
        for n,style,tree,supply,reset,edge in order:
            request=_evaluate(tree,state,full)
            if style in ('comb','threshold'):
                state[n]=request
                continue
            enabled=state.get(supply,full)
            if reset:enabled&=~_evaluate(reset,state,full)
            latched=raw[n]
            if style in ('hold','edge'):
                was_high=full if first else _evaluate(edge,raw,full) | (full^raw.get(supply,full))
                val=latched | (request & ~was_high)
            elif style=='latch':val=latched|request
            elif style=='tof':val=latched|request
            else:val=request & (latched | (full if now[n] else 0))
            state[n]=enabled&val
        changed={n:(state[n]^spread(state[n]))&mask for n in keys}
        pool={}
        for i,(src,dst,rest) in focus.items():
            choices=changed[src]&changed[dst]
            if not choices:continue
            for other in rest:
                choices&=~changed[other]
                if not choices:break
            if choices:pool[i]=choices
        return pool
    return project


def plan(m,data,focus,drivers,limits):
    names=sorted(set(m['inputs'])|set(m['logic']))
    live={r['id']:r for r in data['scenarios']}
    width=len(drivers)+1
    project=prediction(m,focus,drivers,limits)
    seen=set()
    pool=defaultdict(set)
    per_edge=defaultdict(set)
    checks=0
    for key,_,_ in sorted(_runs(m,data,names),key=lambda run:(len(live[run[0]]['trace']),run[0])):
        trace=live[key]['trace']
        previous=dict.fromkeys(names,False)
        steps=m['scenarios'][key]['steps']
        existing={s['t']for s in steps}
        for event in trace:
            t=event['t']
            now={**previous,**event['delta']}
            if any(now[c] and now[u] for _,c,u in limits):break
            if not t or (t not in existing and len(steps)>=1500):
                previous=now
                continue
            mark=bytes(previous[n]for n in names)+bytes(now[n]for n in names)
            if mark in seen:
                previous=now
                continue
            seen.add(mark)
            options=project(previous,now,False)
            checks+=len(drivers)*(len(drivers)-1)
            for i,available in options.items():
                if len(per_edge[i])>=8:continue
                for _ in range(12):
                    if not available or len(per_edge[i])>=8:break
                    bit=available&-available
                    a,b=divmod(bit.bit_length()-1,width)
                    pre,target=drivers[a],drivers[b-1]
                    available-=bit
                    # Distinct causes, not more copies of the identical trial.
                    sig=(pre,target,bool(now[pre]),bool(now[target]),bool(previous[focus[i][1]]))
                    if sig in per_edge[i]:continue
                    per_edge[i].add(sig)
                    pool[key,t,pre,not bool(now[pre]),target,not bool(now[target])].add(i)
            previous=now
    return dict(pool),dict(frames=len(seen),positions=checks,targets=len(focus),planned=len(pool),
                           addressable=len(per_edge),drivers=len(drivers))


def probe(m,data,ctrl,budget):
    from .panel_witness import _compare
    links=data['joins']
    focus,inputs=_axes(m,links)
    if not focus or not budget:return
    # Limit memory for unusually wide projects by planning only in the cone
    # of the unobserved recipients. Leave an explicit limit if axes are capped.
    sources={k:{k}for k in inputs}
    graph=defaultdict(set)
    for a,b in m['arcs']:graph[b].add(a)
    for k in m['order']:
        sources[k]=set().union(*(sources.get(n,set()) for n in graph[k]))
    ranked=Counter(x for _,n,_ in focus.values()for x in sources.get(n,()))
    drivers=sorted(ranked,key=lambda n:(-ranked[n],n))[:192]
    if len(drivers)<2:return
    limits=list(exclusions(m))
    pool,summary=plan(m,data,focus,drivers,limits)
    records=[]
    won=set()
    trials=Counter()
    def active(k):return {i for i in pool[k]-won if trials[i]<2}
    def rank(k):
        ids=active(k)
        return (-len(ids),-sum(links[i]['critical'] for i in ids),k[1],k)
    while pool and len(records)<budget:
        key=min(pool,key=rank)
        needed=sorted(active(key))
        if not needed:break
        pool.pop(key)
        case,t,guard,held,name,level=key
        common=_change(m['scenarios'][case],guard,t,held)
        variant=_change(common,name,t,level)
        a,b=[simulate(m,ctrl,schedule)for schedule in (common,variant)]
        trials.update(needed)
        equivalent=all(r['equivalents'] and not r['uncertain']for r in (a,b))
        first=min((z for z in (_first_fault(a,limits),_first_fault(b,limits))if z is not None),default=None)
        hits={}
        if equivalent and (first is None or t<first):
            paired=_compare(a,b,[(i,links[i])for i in needed],name,t)
            hits={i:row for i,row in paired.items()if first is None or row['observed_at']<first}
        for i,row in hits.items():
            row.pop('shifted_ms',None)
            row.update(guard=guard,guard_value=int(held),value=int(level),experiment=len(records),
                       first_conflict_ms=first,scope='Один общий внешний сигнал задаёт условия пары. '
                       'Различается один другой вход. До отклика совпадают истории остальных входов узла. '
                       'Установлена чувствительность модели. Приёмочное испытание этим не заменяется.')
            links[i].update(status='conditioned',prior_status=links[i]['status'],demonstrated=True,conditioned=row)
            won.add(i)
        records.append(dict(case=case,at_ms=t,guard=guard,guard_value=int(held),input=name,value=int(level),
            expected=needed,verified=sorted(hits),equivalent=equivalent,first_conflict_ms=first,
            nominal_checks=[a['passed'],b['passed']],stimuli=[digest(q['steps']) for q in (common,variant)],
            trajectories=[digest(r['trace']) for r in (a,b)],
            errors=[r['errors'][:1]for r in (a,b)if not r['equivalents']],approval=False))
    summary.update(budget=budget,attempts=len(records),confirmed=len(won),omitted_drivers=len(ranked)-len(drivers),
                   mismatches=sum(not r['equivalent']for r in records),unproven=len(focus)-len(won),
                   runs=2*len(records),approval=False)
    data['paired_stimuli']=records
    data['interface_summary']['conditioned']=summary
