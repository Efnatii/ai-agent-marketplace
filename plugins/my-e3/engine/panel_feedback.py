"""Isolate contradictory position feedback as a fault, never as a normal command.

Use one failed indication upstream of all of its contact families. The intended
response is computed independently by substituting the reported level at the
external input of the formal model. Compare both complete vectors at onset.
No approval or nominal coverage credit is granted by a response to this fault.
"""
from collections import defaultdict, Counter

from .common import digest
from .panel_association import exclusions
from .panel_faults import run
from .panel_histories import _runs
from .panel_reach import _opportunities, _change
from .panel_sequence import simulate


def plan(model,data,links):
    selected={}
    allowed=defaultdict(set)
    limits=list(exclusions(model))
    physical={r['signal'] for r in data.get('input_demand',())}
    coils={c['id']for c in data['coils']}
    actual={p['drive']for p in data['wire_contacts']if p['owner']not in coils}
    actual.update(q['signal']for q in data.get('repeaters',()))
    for i,link in enumerate(links):
        coh=link.get('coherent',{})
        if link['demonstrated'] or coh.get('result')!='unsat':
            continue
        selected[i]=(link['source'],link['sink'],tuple(link['context']))
        for q in coh.get('constraints',()):
            for name in (q['closed'],q['opposite']):
                if name in actual & physical and model['inputs'][name].get('kind')=='feedback':
                    allowed[name].add(i)
    if not selected or not allowed:return set(selected),{}
    calculate=_opportunities(model,selected,sorted(allowed),[])
    names=sorted(set(model['inputs'])|set(model['logic']))
    base={case['id']:case for case in data['scenarios']}
    frames={}
    best={}
    for key,_,_ in _runs(model,data,names):
        obs=base[key]
        steps={r['t']for r in model['scenarios'][key]['steps']}
        values=dict.fromkeys(names,False)
        for event in obs['trace']:
            t=event['t']
            values.update(event['delta'])
            if any(values[a] and values[b] for _,a,b in limits):break
            if t not in steps and len(steps)>=1500:continue
            bits=bytes(values.values())
            if bits not in frames:frames[bits]=calculate(values)
            for name,ids in frames[bits].items():
                if values[name]:continue
                active=tuple(sorted({b if name==a else a for _,a,b in limits if
                              name in (a,b) and (values[b] or values[a])}))
                target=tuple(sorted(ids&allowed[name]))
                if not target or not active:continue
                group=(name,active,target)
                candidate=(t==0,len(obs['trace']),key,t)
                if group not in best or candidate<best[group]:best[group]=candidate
    return set(selected),{(k,key,t,active):set(ids)for (k,active,ids),(_,_,key,t)in best.items()}


def _state(trial,t):
    v={}
    for event in trial['trace']:
        if event['t']>t:break
        v.update(event['delta'])
    return v


def compare(model,data,cap):
    from .panel_wired import Compiled
    links=data['joins']
    targets,options=plan(model,data,links)
    base={case['id']:case for case in data['scenarios']}
    tests=[]
    seen=set()
    counts=Counter()
    ctrl={k:data[k]for k in ('receivers','contacts','actions')}
    if options:ctrl['_compiled']=Compiled(model,data)
    def rank(candidate):
        k,case,t,_=candidate
        ids=options[candidate]-seen
        return (-len(ids),-sum(links[n]['critical'] for n in ids),t==0,len(base[case]['trace']),candidate)
    while options and len(tests)<cap:
        item=min(options,key=rank)
        name,key,t,opposite=item
        ids=sorted(options.pop(item)-seen)
        if not ids:break
        seen.update(ids)
        obs=base[key]
        trial=simulate(model,ctrl,_change(model['scenarios'][key],name,t,True))
        physical=run(model,data,key,t,name,'input','active',baseline=obs)
        before,after=_state(obs,t),_state(trial,t)
        expected={k:[int(before.get(k,0)),int(after.get(k,0))] for k in sorted(model['logic'])
                  if before.get(k,0)!=after.get(k,0)}
        actual=physical['samples'][0]['changes']
        check=trial['equivalents'] and not trial.get('uncertain') and actual==expected and bool(after.get(name))
        hits=[]
        for i in ids:
            link=links[i]
            u,v=link['source'],link['sink']
            if (check and before.get(u,0)!=after.get(u,0) and v in actual
                and all(before.get(q,0)==after.get(q,0) for q in link['context'])):
                hits.append(i)
                link['feedback_fault']=dict(index=len(tests),input=name,case=key,at_ms=t,opposite=list(opposite),
                   before=int(before.get(u,0)),after=int(after.get(u,0)),response=actual[v],nominal=False)
        counts['matched'if check else 'mismatch']+=1
        tests.append(dict(input=name,case=key,at_ms=t,opposite=list(opposite),targets=ids,confirmed=hits,
            groups=physical['affected_contacts'],followers=physical['follower_contacts'],comparison=check,
            difference={k:dict(expected=expected.get(k),actual=actual.get(k))for k in sorted(set(actual)|set(expected))
                        if expected.get(k)!=actual.get(k)},changed=actual,origin=observation_digest(obs),
            physical_trajectory=digest(physical['samples']),first_lost=next(iter(physical['failed']),None),
            later_losses=physical['changed_expectations'],nominal=False,approved=False))
    good={i for r in tests for i in r['confirmed']}
    return dict(total=len(targets),budget=cap,attempts=len(tests),verified=len(good),remaining=sorted(targets-good),
                mismatch=counts['mismatch'],approval=False,nominal=False,
                scope='Противоречие одной обратной связи. В момент отказа сравниваются все выходы проводной модели '
                      'с формальной реакцией на ошибочное показание. Штатный режим и безопасность этим опытом не подтверждаются.'),tests


def observation_digest(row):
    return digest([row['id'],row['trace']])
