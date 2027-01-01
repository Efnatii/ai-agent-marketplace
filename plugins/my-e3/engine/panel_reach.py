"""Plan single boundary changes in parallel. Only real replays supply evidence.

Each bit of a Python integer represents a different intervention, with the
cold start and all other inputs fixed to a recorded experiment. Combinational
propagation is a cheap ranking heuristic. It cannot certify a time cell.
"""
from collections import defaultdict, Counter
from copy import deepcopy

from .common import digest
from .panel_association import exclusions
from .panel_control import body, parse
from .panel_sequence import simulate


def _evaluate(expr, bits, mask):
    if isinstance(expr,str):
        return bits[expr]
    op=expr[0]
    value=_evaluate(expr[1],bits,mask)
    if op=='!':
        return mask^value
    for term in expr[2:]:
        item=_evaluate(term,bits,mask)
        value=(value & item) if op=='&' else (value | item)
    return value


def _axes(model,links):
    selected={}
    for i,link in enumerate(links):
        if (link['status'] not in ('candidate','history') or link['demonstrated']
                or link.get('induction_barrier')
                or not link['local_influence'] or link.get('coherent',{}).get('result')=='unsat'):
            continue
        selected[i]=(link['source'],link['sink'],tuple(link['context']))
    drivers=sorted(n for n,q in model['inputs'].items()
                   if q.get('kind') not in ('analog','derived'))
    return selected,drivers


def _opportunities(model,selected,drivers,limits):
    """Build a simultaneous single-input sensitivity calculation."""
    rules=model['logic']
    all_bits=(1<<len(drivers))-1
    driver_mask={name:1<<i for i,name in enumerate(drivers)}
    terms={n:body(n,rules[n]) for n in model['order']}
    instant=[n for n in model['order'] if rules[n].get('behavior','comb') in ('comb','threshold')]
    targets={v for _,v,_ in selected.values()}
    timed={v:[terms[v]]+[parse(rules[v][k])for k in ('expr','reset')if k in rules[v]]
           for v in targets if v not in instant}
    def sensitivity(state):
        original={n:all_bits if val else 0 for n,val in state.items()}
        flipped=original.copy()
        for k,bit in driver_mask.items():
            flipped[k]^=bit
        for n in instant:
            flipped[n]=_evaluate(terms[n],flipped,all_bits)
        mask=all_bits
        for _,k,h in limits:
            if state[k] and state[h]:
                return {}
            mask&=~(flipped[k]&flipped[h])
        changed={n:(flipped[n]^val)&mask for n,val in original.items()}
        if not mask:
            return {}
        response={n:changed[n] for n in targets}
        for v,trees in timed.items():
            for tree in trees:
                response[v]|=(_evaluate(tree,original,mask=all_bits)^_evaluate(tree,flipped,mask=all_bits)) & mask
        result=defaultdict(set)
        for i,(src,dst,rest) in selected.items():
            possible=changed[src]&response[dst]
            if not possible:
                continue
            for other in rest:
                possible&=~changed[other]
            while possible:
                low=possible&-possible
                result[drivers[low.bit_length()-1]].add(i)
                possible-=low
        return result
    return sensitivity


def plan(model,data,selected,drivers,limits):
    from .panel_histories import _runs
    names=set(model['inputs'])|set(model['logic'])
    base={case['id']:case for case in data['scenarios']}
    frames={}
    calculate=_opportunities(model,selected,drivers,limits)
    representatives={}
    unique=set()
    inspected=0
    schedule_count=0
    incompatible=0
    for key,_,_ in _runs(model,data,names):
        case=model['scenarios'][key]
        obs=base[key]
        steps={r['t']:r['set'] for r in case['steps']}
        state=dict.fromkeys(names,False)
        for index,event in enumerate(obs['trace']):
            state.update(event['delta'])
            t=event['t']
            if any(state[c] and state[u] for _,c,u in limits):
                # A later diagnostic short or injected contradiction does
                # not invalidate a completed earlier observation.
                incompatible+=1
                break
            if not event['delta'] and t:
                continue
            flags=bytes(state[s] for s in state)
            if flags not in frames:
                frames[flags]=calculate(state)
            matches=frames[flags]
            inspected+=len(drivers)
            if not matches:
                continue
            following=obs['trace'][index+1]['t'] if index+1<len(obs['trace']) else obs['duration']+1
            for k,ids in matches.items():
                target=not bool(state[k])
                # Even a cold-start pair must be confirmed by simulation.
                # A second opportunity is the actual edge after steady state.
                for at in (t,t+1):
                    if at>10**7 or at>=following or at>obs['duration']:
                        continue
                    if at!=t and k in steps.get(at,{}):
                        continue
                    if at not in steps and len(steps)>=1500:
                        continue
                    # Keep differences in prior memory, not duplicate end snapshots.
                    unique.add((flags,k,target,at==t))
                    schedule_count+=1
                    # Greedy selection rejects repeated targets under the same
                    # polarity and initial/edge condition. Keep exactly its
                    # preferred member of each such class, not a row per time.
                    token=(k,target,at==0,tuple(sorted(ids)))
                    candidate=(len(obs['trace']),(key,k,at,target))
                    if token not in representatives or candidate<representatives[token]:
                        representatives[token]=candidate
    pool={candidate[1]:set(token[3]) for token,candidate in representatives.items()}
    return pool,dict(candidates=inspected,frames=len(frames),distinct_toggles=len(unique),
                     schedules=schedule_count,diagnostic_tails=incompatible)


def _change(case,name,t,value):
    alt=deepcopy(case)
    steps={step['t']:step['set']for step in alt['steps']}
    steps.setdefault(t,{})[name]=value
    alt['steps']=[dict(t=at,set=s) for at,s in sorted(steps.items())]
    return alt


def reach(model,data,ctrl,cap):
    from .panel_histories import _first_fault
    from .panel_witness import _compare
    links=data['joins']
    selected,drivers=_axes(model,links)
    if not cap or not selected or not drivers:
        return
    limits=list(exclusions(model))
    pool,stats=plan(model,data,selected,drivers,limits)
    base={q['id']:q for q in data['scenarios']}
    history=Counter()
    succeeded=set()
    tests=[]
    attempted=set()
    # Mandatory conditions and the immutable source scenarios stay untouched.
    # No internal value, contact or equipment state can be forced by this tool.
    def active(key):
        return {i for i in pool[key]-succeeded if history[i]<2
                and (i,key[1],key[3],key[2]==0) not in attempted}
    def rank(key):
        ids=active(key)
        return (-len(ids),-sum(links[i]['critical'] for i in ids),
                key[2]==0,len(base[key[0]]['trace']),key)
    plan_size=len(pool)
    while pool and len(tests)<cap:
        key=min(pool,key=rank)
        targets=active(key)
        if not targets:
            break
        label,k,t,level=key
        pool.pop(key)
        for i in targets:
            history[i]+=1
            attempted.add((i,k,level,t==0))
        template=model['scenarios'][label]
        left=base[label]
        alt=_change(template,k,t,level)
        trial=simulate(model,ctrl,alt)
        comparable=trial['equivalents'] and not trial['uncertain']
        limits_at=[when for when in (_first_fault(left,limits),_first_fault(trial,limits))if when is not None]
        stop=min(limits_at) if limits_at else None
        coherent=stop is None or t<stop
        pairs=_compare(left,trial,[(i,links[i])for i in sorted(targets)],k,t) if comparable and coherent else {}
        if stop is not None:
            pairs={i:p for i,p in pairs.items() if p['observed_at']<stop}
        entry=dict(case=label,input=k,value=int(level),at_ms=t,targets=sorted(targets),
                   projected=len(targets),verified=sorted(pairs),coherent=coherent,first_conflict_ms=stop,
                   equivalent=trial['equivalents'],uncertain=bool(trial['uncertain']),
                   baseline_passed=left['passed'],retained=trial['passed'],
                   original_failure=next((x for x in trial['checks'] if not x['passed']),None),
                   mismatches=trial['errors'][:2] if not trial['equivalents'] else [],
                   stimulus=digest(alt['steps']),trajectory=digest(trial['trace']))
        for i,hit in pairs.items():
            hit.pop('shifted_ms',None)
            hit.update(value=int(level),experiment=len(tests),first_conflict_ms=stop,scope=(
                'В копии опыта изменён один внешний вход. Обе реализации совпали. '
                'До первого различия выхода совпадает история других входов узла. '
                'Подтверждена чувствительность в модели. Допустимость воздействия в изделии требует отдельного основания.'))
            links[i].update(status='stimulated',prior_status=links[i]['status'],
                            demonstrated=True,stimulus=hit)
            succeeded.add(i)
        tests.append(entry)
    stats.update(budget=cap,targets=len(selected),planned=plan_size,attempts=len(tests),
                 confirmed=len(succeeded),not_proven=len(selected)-len(succeeded),
                 repeated_without_gain=sum(history[i]>=2 for i in selected if i not in succeeded),
                 mismatches=sum(not t['equivalent'] for t in tests),
                 inconsistent=sum(not t['coherent'] for t in tests),
                 scope='Область проверки — чувствительность модели. Приёмка по заданным сценариям учитывается отдельно.')
    data['stimulus_tests']=tests
    data['interface_summary']['activation']=stats
