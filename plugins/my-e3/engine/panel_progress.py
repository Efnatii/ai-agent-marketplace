"""Evidence by individual result, both sides of a dependency and immutable build.

The independent expectation must actually discriminate this signal at this time.
A function name in a tautology, a switching count and general coverage of a
module cannot do that. Flipping a value here probes the *predicate* only.
"""
from collections import Counter,defaultdict
from .panel_control import parse
from . import formula as F
from .common import digest


def discriminating(data):
    direct=defaultdict(dict)
    failures=defaultdict(list)
    mentions=Counter()
    for case in data.get('scenarios',[]):
        for test in case['checks']:
            expected=parse(test['expr'])
            values=test['state']
            val=bool(F.ref(expected,values))
            for signal in sorted(values):
                mentions[signal]+=1
                if val==F.ref(expected,dict(values,**{signal:not values[signal]})):
                    continue
                here=dict(case=case['id'],t=test['t'],check=test['expr'],value=values[signal])
                if not val:
                    if len(failures[signal])<4:failures[signal].append(here)
                elif case['passed'] and case.get('observed',True) and not case.get('uncertain'):
                    direct[signal].setdefault(str(int(values[signal])),here)
    return direct,failures,mentions


def temporal_links(model,data):
    """One isolated input edge with no simultaneous or intervening cofactor change.

    A recorded order is useful for a timed join. Correlation is deliberately kept
    distinct from the intervention replay returned by panel_shift.
    """
    focus=defaultdict(dict)
    for link in data.get('joins',[]):
        if link['requires_history']:
            focus[link['sink']][link['source']]=link
    if not focus:return
    sources=defaultdict(set)
    for first,last in model['arcs']:sources[last].add(first)
    consumers=defaultdict(set)
    for end in focus:
        for k in sources[end]|{end}:consumers[k].add(end)
    for case in data.get('scenarios',[]):
        if not case['passed'] or case.get('uncertain'):continue
        pending={}
        for step in case['trace']:
            delta=step['delta']
            if step['t']==0:continue
            for target in sorted(set().union(*(consumers[n] for n in delta))):
                changed=sources[target].intersection(delta)
                if changed:
                    pending.pop(target,None)
                    if len(changed)==1 and next(iter(changed))in focus[target]:
                        u=next(iter(changed))
                        pending[target]=u,step['t'],delta[u]
                if target in delta and target in pending:
                    u,t,level=pending.pop(target)
                    edge=focus[target][u]
                    if 'transition' in edge:continue
                    edge['transition']=dict(case=case['id'],start=t,end=step['t'],input=level,
                        actual=delta[target],delay_ms=step['t']-t)
    stats=data.get('interface_summary')
    if stats is not None:
        stats['history_observed']=sum('transition'in x for x in data['joins'])


def function_evidence(model,data,proof):
    direct,failures,mentions=discriminating(data)
    components=defaultdict(list)
    for item in data.get('local',[]):components[item['name']].append(item)
    relay={d['signal']:d for d in data.get('receivers',[])}
    seq={r['signal']:r for r in data.get('cell_proof',[])}
    time_cells={r['signal']:r for r in data.get('cell_plan',[]) if r.get('ms')}
    circuits={r['signal']:r for r in data.get('circuits',[])}
    installed={r['id']:r for r in data.get('wire_contacts',[])}
    sent={r['signal']:r for r in data.get('protocol_checks',())}
    predecessors=defaultdict(list)
    successors=defaultdict(list)
    for a,b in model['arcs']:
        predecessors[b].append(a)
        successors[a].append(b)
    joins=defaultdict(list)
    for i,j in enumerate(data.get('joins',[])):
        joins[j['sink']].append(i)
        joins[j['source']].append(i)
    time={r['signal']:r for r in data.get('command_limits',[])}
    observed=defaultdict(set)
    changed=defaultdict(set)
    for s in data.get('scenarios',[]):
        for k in s['switched']:changed[k].add(s['id'])
        for e in s['events']:observed[e['signal']].add(s['id'])
    roots=defaultdict(set)
    memory={x['signal']:x for x in data.get('memory_evidence',[])}
    criteria=data.get('preflight',{})
    expected=criteria.get('forced',{})
    history={x['signal']:x for x in criteria.get('memory',[])}
    unspecified=set(criteria.get('implicit_initial',[]))
    concerns=defaultdict(list)
    targeted=defaultdict(list)
    for test in data.get('contract_results',[]):
        if test.get('passed') is not False or test.get('retired'):continue
        if test['kind']=='function_trace' and test['result'].get('aspect')=='complete':continue
        for signal in test.get('outputs',[]):
            targeted[signal].append(dict(id=test['id'],ref=test['ref'],title=test['title'],use=test['use']))
    for risk in data.get('findings',[]):
        if risk['id']=='timer_basis':continue
        for s in risk['signals']:concerns[s].append(risk['id'])
    used_inputs={q['signal']:q for q in data.get('input_demand',[])}
    boundary=defaultdict(set)
    for row in data.get('interface_roles',[]):
        if row['flags']:
            for k in row['inputs']+row['local']+row['senders']:boundary[k].add(row['id'])
    for k in data.get('boundary_status',{}).get('unbound_inputs',[]):boundary[k].add(k)
    checked_properties=defaultdict(list)
    for t in data.get('properties',[]):
        p=model['properties'][t['id']]
        for n in sorted(F.names(parse(p['must']))):
            checked_properties[n].append(t['id'])
    facts=[]
    for n in model['order']:
        q=model['logic'][n]
        for u in predecessors[n]:
            if u in model['inputs']:roots[n].add(u)
            else:roots[n].update(roots[u])
        truth=components[n]
        rule=q.get('behavior','comb')
        local=bool(truth and all(s['passed']for s in truth) and relay[n]['matched'])
        branch=circuits.get(n)
        actuator=q.get('target')
        as_timed=rule not in ('comb','threshold')
        fw=sorted(predecessors[n])
        deps=joins[n]
        seen=[i for i in deps if data['joins'][i]['demonstrated']]
        pending=[k for k in q['refs'] if proof[k]['level']=='review']
        contextual=[k for k in pending if not proof[k].get('review_all',True) and n not in proof[k].get('review_signals',[])]
        referenced=[k for k in q['refs'] if proof[k]['active'] and (k not in pending or k in contextual)]
        hidden=[k for k in q['refs'] if k not in referenced]
        reasons=[]
        if not local:reasons.append('local')
        if not referenced or hidden:reasons.append('basis')
        if failures[n]:reasons.append('failed')
        if not direct[n]:reasons.append('no_direct_check')
        elif len(direct[n])!=2:reasons.append('single_state')
        if len(direct[n])==2 and len(expected.get(n,{}))<2:reasons.append('ambiguous_expectation')
        initial=sorted(roots[n]&unspecified)
        if initial:reasons.append('initial_assumption')
        if not changed[n]:reasons.append('no_edge')
        if len(seen)!=len(deps):reasons.append('interface')
        if as_timed and (not seq.get(n,{}).get('passed')):reasons.append('state_cell')
        if n in time and (not time[n]['complete'] or time[n]['results'].get('outside')):reasons.append('timing')
        if actuator and not observed[n]:reasons.append('delivery')
        external=sorted(set().union(*(boundary[k]for k in roots[n]|{n})))
        if external:reasons.append('external')
        passive=data.get('passive_map',{}).get(n)
        if passive is not None:
            compiled=passive if passive['complete'] else None
        else:
            compiled=data.get('compiled_predicates',{}).get(n)
        link_ids=branch.get('points',[]) if branch else (compiled or {}).get('contacts',[])
        instrument=data.get('instruments',{}).get(n)
        payload=data.get('protocol_outputs',{}).get(n)
        if payload:
            if not (sent.get(n,{}).get('passed') and payload['formula_verified']):reasons.append('data_check')
            if not payload['transmission_verified']:reasons.append('register_missing')
        elif instrument:
            if not instrument['condition_proven']:reasons.append('local')
            if not instrument['physical_confirmed']:reasons.append('instrument_setting')
        elif not branch and not compiled:reasons.append('logical_only')
        elif branch and (not branch.get('proof') or not branch.get('closed_supply')):reasons.append('physical_path')
        owners=sorted({installed[i]['owner']for i in link_ids if i in installed})
        if any(i not in installed or not installed[i].get('pins')for i in link_ids):reasons.append('terminals_unknown')
        open_in=[u for u in roots[n] if u in used_inputs and not used_inputs[u]['verified']]
        if open_in:reasons.append('input_capacity')
        if concerns[n]:reasons.append('findings')
        if q.get('evidence'):reasons.append('evidence')
        if n in time_cells and not (time_cells[n].get('device')or{}).get('confirmed'):
            reasons.append('timer_mode')
        limits={'input_capacity','external','evidence','terminals_unknown','timer_mode','register_missing','instrument_setting'}
        model_ok=not set(reasons)-limits
        state='failed' if failures[n] or not local else 'observed' if model_ok else 'partial' if direct[n] else 'unobserved'
        address=model['owners']['logic.'+n][0]
        facts.append(dict(signal=n,module=address,title=q['title'],role=q['role'],kind=rule,critical=q.get('critical',False),
             refs=q['refs'],stale_refs=hidden,context_refs=contextual,current_refs=referenced,
             basis_current=bool(referenced and not hidden),calculated=not set(reasons)-limits-{'basis'},
             inputs=fw,driving_inputs=sorted(roots[n]),outputs=successors[n],target=actuator,
             local=local,truth_rows=sum(x['rows']for x in truth),symbolic=[x['branch']for x in truth if x.get('method')=='symbolic_conduction'],state_proof=seq.get(n,{}).get('passed'),
             memory=memory.get(n,{}).get('has_pair'),requires_history=n in history,
             demanded=sorted(expected.get(n,{})),implicit_initial=initial,hardware=owners,path=bool(branch and branch['proof']),
             representation='protocol' if payload else 'instrument' if instrument else 'branch' if branch else 'embedded' if compiled else 'expression',
             compiled_into=(compiled or {}).get('targets',[]),passive_review=passive is not None,
             command_seen=sorted(observed[n]),switched=sorted(changed[n]),properties=sorted(checked_properties[n]),
             mentions=mentions[n],checks=direct[n],conflicts=failures[n],joins=deps,demonstrated=seen,
             uncertain_inputs=sorted(open_in),open_ports=external,findings=concerns[n],reasons=reasons,state=state,
             counterexamples=targeted[n],
             model_observed=model_ok,execution_open=sorted(limits.intersection(reasons)),approved=False))
    return facts


def tally(items):
    return dict(total=len(items),local=sum(x['local']for x in items),direct=sum(bool(x['checks'])for x in items),
                both=sum(len(x['checks'])==2 for x in items),
                joins=sum(bool(x['joins']) and len(x['joins'])==len(x['demonstrated']) for x in items),
                has_joins=sum(bool(x['joins'])for x in items),calculated=sum(x['calculated']for x in items),
                basis_current=sum(x['basis_current']for x in items),
                execution_gaps=sum(bool(x['execution_open']) for x in items),
                model_observed=sum(x['model_observed']for x in items),
                conflicts=sum(x['state']=='failed' for x in items),approved=sum(x['approved']for x in items),
                open=dict(sorted(Counter(s for x in items for s in x['reasons']).items())))


def progress(m,data,proof,summary):
    temporal_links(m,data)
    data['functions']=items=function_evidence(m,data,proof)
    summary['function_progress']=tally(items)
    summary['function_progress']['both_required']=sum(len(k['demanded'])==2 for k in items)
    summary['function_progress']['history_required']=sum(k['requires_history'] for k in items)
    from .panel_lineage import coverage
    coverage(m,data,summary)
    data['module_progress']=[dict(module=mod,title=q['title'],duties=q['duties'],
                                  **tally([x for x in items if x['module']==mod]))for mod,q in sorted(m['modules'].items())]
    if items and (summary['function_progress']['model_observed']<len(items) or
                  any(x['execution_open'] for x in items)):
        if summary['release']['decision']=='model_only':summary['release']['decision']='open'
