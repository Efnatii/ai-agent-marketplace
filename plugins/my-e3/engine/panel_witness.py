"""Causal probes for uncovered connections in the compiled cabinet.

No forced internal bits, no second graph. Choose a real transition in the
declared source scenario, delay one external event, replay both interpreters
and compare *the entire direct input history* of the receiver. A predicted
difference is not recorded as a witness until both executions produce it.
"""
from collections import defaultdict,Counter
from copy import deepcopy

from . import formula as F
from .panel_control import body,parse
from .panel_sequence import simulate
from .panel_wired import Compiled


def _sources(model):
    direct=defaultdict(set)
    for a,b in model['arcs']:
        direct[b].add(a)
    roots={k:{k} for k in model['inputs']}
    for k in model['order']:
        roots[k]=set().union(*(roots[u] for u in direct[k]))
    return direct,roots


def _affects(name,state,formula):
    """Avoid probing a cofactor that cannot affect SET, RESET or the raw edge."""
    before={**state,name:not state.get(name,False)}
    return any(bool(F.ref(t,before))!=bool(F.ref(t,state)) for t in formula)


def plan(model,results):
    _,roots=_sources(model)
    waiting=defaultdict(list)
    for index,row in enumerate(results['joins']):
        if row['status'] not in ('candidate','history') or not row['local_influence']:continue
        if row.get('coherent',{}).get('result')=='unsat':continue
        if row.get('induction_barrier'):continue
        waiting[row['source']].append((index,row['sink']))
    formulas={}
    for items in waiting.values():
        for i,v in items:
            rule=model['logic'][v]
            terms=[body(v,rule)]
            if rule.get('reset'):terms.append(parse(rule['reset']))
            if rule.get('behavior') in ('edge','hold'):terms.append(parse(rule['expr']))
            formulas[v]=terms
    # Do not break simultaneous feedback groups or fabricate initial power.
    # A real edge is eligible once, even if many joins could be explained by it.
    pool=defaultdict(set)
    for base in results['scenarios']:
        if not base['passed'] or base.get('uncertain') or not base.get('equivalents',True):continue
        case=model['scenarios'][base['id']]
        schedule={s['t']:s['set'] for s in case['steps']}
        history={n:False for n in model['order']+list(model['inputs'])}
        latest={}
        for evt in base['trace']:
            t=evt['t']
            history.update(evt['delta'])
            step=schedule.get(t,{})
            for k in step:
                latest.pop(k,None)
                if t and len(step)==1 and k in evt['delta'] and type(step[k]) is bool and t<base['duration']:
                    latest[k]=t
            if t==0:continue
            for u in waiting.keys() & evt['delta'].keys():
                stimuli=roots[u] & latest.keys()
                if not stimuli:continue
                last=max(latest[k] for k in stimuli)
                # A cause before another change in the same cone is ambiguous.
                candidates=sorted(k for k in stimuli if latest[k]==last)
                if len(candidates)!=1:continue
                k=candidates[0]
                if schedule.get(last+1,{}).get(k) is not None:continue
                for index,v in waiting[u]:
                    if not _affects(u,history,formulas[v]):continue
                    if u!=k and not t==last and t-last>max(model['logic'][u].get('delay_ms',0),
                                                            model['logic'][u].get('release_ms',0)):continue
                    pool[base['id'],k,last].add(index)
    return pool


def _perturb(case,input,at):
    changed=deepcopy(case)
    times={r['t']:r['set']for r in changed['steps']}
    step=times[at]
    assert len(step)==1 and input in step and input not in times.get(at+1,{})
    times.setdefault(at+1,{})[input]=step.pop(input)
    changed['steps']=[dict(t=t,set=s)for t,s in sorted(times.items())]
    return changed


def _compare(left,right,links,driver,at):
    """Keep a witness only if no other direct predecessor diverged, even briefly."""
    a,b={},{}
    samples=[{z['t']:z['delta']for z in run['trace']}for run in (left,right)]
    since={}
    observed={}
    changed=set()
    for now in sorted(set(samples[0])|set(samples[1])):
        a.update(samples[0].get(now,{}));b.update(samples[1].get(now,{}))
        keys=samples[0].get(now,{}).keys()|samples[1].get(now,{}).keys()
        delta={k for k in keys if a.get(k,0)!=b.get(k,0)}
        if now<at and delta:return {}
        if not delta:continue
        if not changed and (now!=at or driver not in delta):return {}
        for k in delta:since.setdefault(k,now)
        changed.update(delta)
        for j,r in links:
            u,v=r['source'],r['sink']
            if j in observed or v not in delta or u not in since or u==v:continue
            if since[u]>since[v] or changed.intersection(r['context']):continue
            if now!=since[v]:continue
            state={n:[int(a.get(n,0)),int(b.get(n,0))]for n in [u,v]+r['context']}
            first=since[u]
            if first!=now:
                # Earlier edges must be inspectable even when the shifted
                # input has long since returned to its initial value.
                level=lambda case:next((e['delta'][u] for e in reversed(case['trace'])if e['t']<=first and u in e['delta']),0)
                trigger=[level(left),level(right)]
            else:trigger=state[u]
            observed[j]=dict(input=driver,at_ms=at,shifted_ms=at+1,case=left['id'],source_at=first,
                source_state=trigger,observed_at=now,state=state,delay_ms=now-first,
                equal_history=r['context'],source=u,sink=v,trial_passed=right['passed'],
                original_check=next((dict(t=y['t'],expr=y['expr']) for y in right['checks']if not y['passed']),None),
                scope='Изменён один внешний фронт. У остальных входов получателя совпадает вся предшествующая история. '
                      'Номинальные ожидания исходного сценария не являются обязательными после сдвига.')
    return observed


def run_probes(model,results):
    from .panel_lineage import response
    incoming,_=_sources(model)
    links=results['joins']
    context=results['interface_summary']
    from .panel_exclusion import analyse
    audit=results['exclusion_check']=analyse(model,results)
    blocked={(q['source'],q['sink']):q for q in audit['blocked']}
    for row in links:
        key=row['source'],row['sink']
        if key in blocked:row['induction_barrier']=blocked[key]
    context['invariants']=dict(examined=audit['pair_count'],verified=sum(bool(q['valid'])for q in audit['certificates']),
        dynamic=sum(q['inductive']and q['valid']for q in audit['certificates']),
        failed=len(audit['failed']),observations=audit['observations'],blocked=len(blocked),
        avoided=sum(q['initial']=='candidate'for q in audit['blocked']),approval=False)
    cap=model['settings'].get('interventions',min(32,model['settings']['budget']))
    pool=plan(model,results) if cap else {}
    # Optimize what the next experiment could add, do not spend the budget by
    # repeating seeds. One attempt per target, additional distinct joins may
    # benefit from the same transition.
    baseline={q['id']:q for q in results['scenarios']}
    config={k:results[k]for k in ('contacts','receivers','actions')}
    if 'wire_contacts' in results:config['_compiled']=Compiled(model,results)
    seen=set()
    tests=[]
    def rank(key):
        candidates=pool[key]-seen
        return (-sum(links[j]['critical'] for j in candidates),-len(candidates),key)
    while pool and len(tests)<cap:
        key=min(pool,key=rank)
        ids=pool.pop(key)-seen
        if not ids:break
        seen.update(ids)
        label,input,t=key
        original=model['scenarios'][label]
        new=_perturb(original,input,t)
        alt=simulate(model,config,new)
        comparable=alt['equivalents'] and not alt.get('uncertain')
        found=_compare(baseline[label],alt,[(i,links[i]) for i in sorted(ids)],input,t)if comparable else {}
        record=dict(case=label,input=input,at_ms=t,shifted_ms=t+1,targets=sorted(ids),
            demonstrated=sorted(found),comparable=comparable,retained=alt['passed'],
            mismatch=alt['errors'][0] if alt['errors'] else None)
        if comparable:
            record['response']=response(baseline[label],alt,input,t,incoming,model)
        tests.append(record)
        for i in sorted(ids):
            link=links[i]
            link['probe']=len(tests)-1
            if i not in found:continue
            link['intervention']=found[i]
            link['prior_status']=link['status']
            link['status']='temporal' if link['requires_history'] else 'controlled'
            link['demonstrated']=True
    from .panel_histories import compare as compare_histories
    history_pairs=compare_histories(model,results)
    from .panel_reach import reach
    reach_budget=model['settings'].get('synthesis',{}).get('reach_budget',0)
    reach(model,results,config,reach_budget)
    remaining=max(0,reach_budget-len(results.get('stimulus_tests',())))
    if remaining>=2:
        from .panel_pairsearch import probe
        probe(model,results,config,remaining//2)
    remaining=max(0,remaining-2*len(results.get('paired_stimuli',())))
    if remaining:
        from .panel_omission import evaluate
        experiment=evaluate(model,results,config,remaining)
        results['missed_requests']=experiment['trials']
        context['missed_requests']={k:v for k,v in experiment.items()if k!='trials'}
        context['missed_requests']['attempts']=len(experiment['trials'])
    context.update(history_pairs=history_pairs,interventions=len(tests),controlled=sum('intervention'in row for row in links),
        demonstrated=sum(row['demonstrated']for row in links),
        intervention_mismatches=sum(not q['comparable']for q in tests)+context.get('activation',{}).get('mismatches',0)
                                +len(audit['failed'])+context.get('missed_requests',{}).get('mismatches',0)
                                +context.get('conditioned',{}).get('mismatches',0),intervention_budget=cap,
        classes=dict(sorted(Counter(x['status']for x in links).items())),
        critical=dict(sorted(Counter(x['status']for x in links if x['critical']).items())))
    results['interventions']=tests
    context['scope']+=' Контролируемое изменение события является свидетельством чувствительности внутри модели. '
    context['scope']+='Для переноса на аппараты нужны допустимые времена внешних воздействий и подтверждения исполнения.'
