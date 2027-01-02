"""Compare compiled physical alternatives. A compact result keeps the rejection trail."""
from contextlib import nullcontext
from copy import deepcopy
from .common import digest,ensure
from .panel_synthesis import DEFAULT, choose_nodes, frontier, prove
from .panel_equivalence import compare, certificates, same_traces


def metrics(data):
    a = data.get('allocation', {})
    from .panel_portfolio import winding_totals
    coils = data.get('coils', [])
    from .panel_indication import width
    total=round(a['known_mm']+width(data),3) if 'known_mm' in a else None
    return dict(width=total, count=a.get('repeaters'), groups=a.get('groups'),
                power=winding_totals(coils)[0],
                minimum_current=data.get('contact_window',{}).get('rejected',0),
                unspecified=sum(v.get('ma') is None or v.get('mm') is None for v in coils),
                unmatched=a.get('unmatched',0),
                missing_controls=len(data.get('control_summary',{}).get('missing',[])),
                invalid_cells=sum(not c.get('passed',True) for c in data.get('cell_proof',[])),
                separate=sum(q['passed'] is not True for q in data.get('separation',[])),
                overload=sum(q['passed'] is not True for q in data.get('rail_choices',[])),
                unassigned=sorted(c['signal'] for c in data.get('circuits',[]) if c.get('supply_unassigned')),
                failed_wires=sum(not q['passed'] for q in data.get('wire_proof',[])),
                wiring=digest([data.get(s) for s in ('circuits','wire_contacts','coils','instruments','protocol_outputs')]))


def preserve_inputs(base,pack):
    """Input evidence for a formerly internal signal cannot be made up later.

    This is exactly the emitted input-demand check used by the verifier.
    Apply it before committing a full replay to a known loss of evidence.
    """
    retained={f['signal'] for f in base.get('functions',[])
              if f.get('chain',{}).get('calculated')}
    return sorted({q['signal'] for q in pack.get('input_demand',[])
                   if q['signal'] in retained and not q.get('verified')})


def instrument_blocks(pack,retained):
    """Fingerprint a *consumed* replacement with no field evidence.

    Only assignment-invariant blockers count. A change to source, settings,
    hardware, supervision or release evidence invalidates the old decision.
    """
    used={q['drive'] for q in pack.get('wire_contacts',())}
    return {k:digest([k,v]) for k,v in pack.get('instruments',{}).items()
            if k in retained and k in used and v.get('physical_confirmed') is False
            and v.get('assignment')=='trial'}


def previous_blocks(pack,retained,history):
    blocks=instrument_blocks(pack,retained)
    return {k:history[key][:2] for k,key in sorted(blocks.items())
            if len(history.get(key,()))>=2}


def families(rows,goal,slots):
    """Retain a different implementation method as well as a local optimum."""
    ranked=sorted(rows,key=lambda x:(x['actual'][goal],x['id']))
    if len(ranked)<=slots:return ranked
    keep={}
    for row in ranked:
        signature=(tuple(sorted((k,v['model']) for k,v in row.get('devices',{}).items())),
                   tuple(sorted((k,v['power']) for k,v in row.get('sources',{}).items())))
        keep.setdefault(signature,row)
    ids={row['id']for row in keep.values()}
    return (list(keep.values())+[row for row in ranked if row['id'] not in ids])[:slots]


def screening(m, network, base, run, opts, users, top, baseline, reuse, trials=None,*,joint=None):
    """Assignment is the compiler's. Agent options contain no list of nodes or edges."""
    from .panel_physical import lower
    from .panel_hardware import realize
    from .panel_inline import trace
    goal = opts['goal']
    seen = {baseline['wiring']:'BASE'}
    finalists = []
    excluded=set()
    agenda=list(top)
    plan_cache={}
    eliminated={}
    proven=set()
    confirmed={q['signal'] for q in base.get('functions',()) if q.get('chain',{}).get('calculated')}
    rejected={}
    def placements(row):
        coiled=row.get('factors',{})
        return {k:row.get('sources',{}).get(k,{}).get('power',rail) for k,rail in coiled.items()}
    def feedback_retry(row,failed,cascade=False):
        if 'feedback_rail' not in (opts.get('technology') or ()) or row.get('technology'):return
        from .panel_technology import feedback_origins
        sources=feedback_origins(m,base['supply_map'],row['factors'],cascade=cascade)
        if not any((k,t['consumer']) in failed for k,t in sources.items()):return
        remaining={k:v for k,v in row['factors'].items() if
                   (k,sources[k]['power'] if k in sources else v) not in failed}
        sources={k:t for k,t in sources.items() if k in remaining}
        if not sources or any(t.get('factors')==remaining and t['inline']==row['inline']
                and t.get('sources')==sources for t in agenda):return
        methods=['feedback_rail']+(['cascade_feedback'] if cascade else [])
        retry=dict(id=row['id']+('.c' if cascade else '.s'),parent=row['id'],inline=row['inline'],technology=methods,
                   state='screened',factors=remaining,sources=sources,
                   removed=sorted(set(row['factors'])-set(remaining)))
        agenda.append(retry)
        if trials is not None:trials.append(retry)
    def refine(row,failed):
        if row.get('technology'):return
        feedback_retry(row,failed)
        if 'cascade_feedback' in (opts.get('technology') or ()):feedback_retry(row,failed,True)
        # Each descent strictly reduces a placement. Never repeat the same
        # rejected intermediate on the same rail in this placement family.
        remaining={k:v for k,v in row['factors'].items() if (k,v) not in failed}
        if not remaining or any(q.get('factors')==remaining and q['inline']==row['inline'] for q in agenda):
            return
        retry=dict(id=row['id']+'.r',inline=list(row['inline']),factors=remaining,
                   parent=row['id'],state='screened',removed=sorted(set(row['factors'])-set(remaining)))
        agenda.append(retry)
        if trials is not None:trials.append(retry)
    # Width and current constraints apply jointly to all banks. Shortlist
    # actual eligible topologies first to avoid solving the same MILP twice.
    planned=set()
    def joint_trial(parent):
        key=digest([parent['inline'],parent.get('factors',{}),parent.get('technology'),parent.get('preserve_cells',[])])
        if key in planned:return
        planned.add(key)
        next_row=dict(id='J'+str(len(planned)),parent=parent['id'],inline=parent['inline'],
                      factors=parent.get('factors',{}),state='screened',joint=True)
        if 'technology'in parent:next_row['technology']=parent['technology']
        if parent.get('preserve_cells'):next_row['preserve_cells']=parent['preserve_cells']
        if 'sources'in parent:next_row['sources']=parent['sources']
        agenda.append(next_row)
        if trials is not None:trials.append(next_row)
    def device_trials():
        from .panel_technology import proposals
        methods=opts.get('technology') or []
        native=proposals(m,base,opts)
        seeds=[dict(id='BASE',inline=[])]+families(finalists,goal,opts['finalists'])
        variants=[]
        if 'rail_gate' in methods:variants.append(['rail_gate'])
        if 'partition' in methods:
            variants.append(['partition'])
            if 'rail_gate' in methods:variants.append(['rail_gate','partition'])
        if native:
            variants.append(['instrument'])
            if 'rail_gate' in methods:variants.append(['rail_gate','instrument'])
            if 'partition' in methods:
                variants.append([k for k in ('rail_gate','instrument','partition') if k in methods])
        tried=set()
        for options in variants:
            for parent in seeds:
                factors={k:v for k,v in parent.get('factors',{}).items() if 'instrument' not in options or k not in native}
                sources={k:t for k,t in parent.get('sources',{}).items() if k in factors}
                methods_used=options+(['feedback_rail'] if sources else [])
                if any(p.get('cascade') for p in sources.values()):methods_used.append('cascade_feedback')
                key=digest([parent['inline'],factors,methods_used])
                if key in tried:continue
                tried.add(key)
                trial=dict(id='T'+str(len(tried)),parent=parent['id'],inline=parent['inline'],
                           state='screened',factors=factors,technology=methods_used)
                if sources:trial['sources']=sources
                if trials is not None:trials.append(trial)
                yield trial
    def queue():
        yield from agenda
        if opts.get('technology'):yield from device_trials()
        if joint:
            last=len(agenda)
            shortlist=families(finalists,goal,opts['finalists'])
            methods=opts.get('technology') or ()
            if 'side_indication' in methods:
                for x in shortlist[:2]:
                    if 'distribution' in methods:
                        joint_trial(dict(x,technology=[*x.get('technology',[]),'distribution','side_indication']))
                    joint_trial(dict(x,technology=[*x.get('technology',[]),'side_indication']))
            if 'distribution' in methods:
                for x in shortlist[:2]:
                    joint_trial(dict(x,technology=[*x.get('technology',[]),'distribution']))
            for x in shortlist:
                joint_trial(x)
            joint_trial(dict(id='BASE',inline=[]))
            for ix in range(last,len(agenda)):yield agenda[ix]
            if 'changeover_reset' in methods:
                new=len(agenda)
                eligible=[x for x in finalists if x.get('joint')]
                for i,x in enumerate(sorted(eligible,key=priority)[:2]):
                    joint_trial(dict(x,technology=[*x.get('technology',[]),'changeover_reset']))
                    if i==0 and 'changeover_feedback' in methods:
                        joint_trial(dict(x,technology=[*x.get('technology',[]),'changeover_reset','changeover_feedback']))
                for ix in range(new,len(agenda)):
                    child=agenda[ix]
                    yield child
                    if child.get('incompatible_cells'):
                        # Counterexamples, never a user-edited netlist. Keep the old
                        # circuit only for the affected cells. One retry, whole model.
                        last_try=len(agenda)
                        joint_trial(dict(child,preserve_cells=child['incompatible_cells']))
                        if len(agenda)>last_try:yield agenda[-1]
            if 'common_monitor' in methods:
                new=len(agenda)
                eligible=[x for x in finalists if x.get('joint')]
                if eligible:
                    x=min(eligible,key=priority)
                    joint_trial(dict(x,technology=[*x.get('technology',[]),'common_monitor']))
                for ix in range(new,len(agenda)):yield agenda[ix]
            if 'rail_budget' in methods:
                new=len(agenda)
                eligible=[x for x in finalists if x.get('joint')]
                by_length=sorted(eligible,key=lambda v:(v['assignment'].get('control_mm',float('inf')),priority(v)))
                if eligible:
                    for x in (min(eligible,key=priority),by_length[0]):
                        joint_trial(dict(x,technology=[*x.get('technology',[]),'rail_budget']))
                for ix in range(new,len(agenda)):yield agenda[ix]
            if 'dual_reset' in methods:
                from .panel_dual_reset import targets
                if targets(m,base):
                    # Only extend a viable architecture. A release problem
                    # cannot be fixed by retrying an unrelated allocation.
                    new=len(agenda)
                    eligible=[x for x in finalists if x.get('joint') and 'changeover_reset' not in x.get('technology',[])]
                    for x in sorted(eligible,key=priority)[:1]:
                        joint_trial(dict(x,technology=[*x.get('technology',[]),'dual_reset']))
                    for ix in range(new,len(agenda)):yield agenda[ix]
    def priority(row):
        actual=row['actual']
        value=row['assignment']['pitch_mm'] if goal=='width' and row.get('joint') else actual[goal]
        uncovered=len([r for r in base.get('input_demand',()) if r['signal'] not in row.get('distribution',{})
                       and r.get('fits') is None]) if 'distribution' in (opts.get('technology') or ()) else 0
        over='rail_budget' in (opts.get('technology') or ()) and row.get('joint') and row['assignment'].get('rail_budget',{}).get('discrete_fit') is not True
        return uncovered,not row.get('recovered_internal'),bool(over),value,actual['count'],actual['groups'],actual['power'],row['id']
    for row in queue():
        cut = row['inline']
        if row.get('factors') and excluded.intersection(placements(row).items()):
            row.update(state='pruned',lost=['previous_intermediate'])
            refine(row,excluded)
            continue
        selection=tuple(sorted(cut))
        if selection not in eliminated:eliminated[selection]=prove(m,cut,users)
        equations=eliminated[selection]
        row.update(equivalence=equations)
        if (cut and not equations) or not all(eq['passed'] for eq in equations):
            row.update(state='not_equivalent')
            continue
        pack={}
        try:
            pack = lower(m,network,base,run,inline=cut,reuse=reuse,factors=row.get('factors'),technology=row.get('technology'),
                         preserve_cells=row.get('preserve_cells',()))
            if row.get('technology'):
                ensure(pack['predicate_sources']==row.get('sources',{}),'Изменилось питание условий')
                row['devices']=pack['instruments']
                row['rail_proofs']=pack['rail_proofs']
                if pack.get('instruments'):
                    locked=previous_blocks(pack,confirmed,rejected)
                    if locked:
                        row.update(state='pruned',lost_inputs=sorted(locked),lost=['verified_input_missing'],
                                   blocked_by=locked,skipped=['assignment','simulation'])
                        continue
            realize(m,network,pack,base,joint=joint if row.get('joint') else None,plan_cache=plan_cache)
            if pack.get('diverse_release'):
                from .panel_dual_reset import replay
                row['diverse_release']=pack['diverse_release']
                tests=row['release_faults']=replay(m,base,{**base,**pack})
                required={z['test'] for r in pack['diverse_release'] for z in r['tests']}
                row['recovered_internal']=bool(required and required<={t['test']for t in tests}
                                               and all(t['secondary_pass'] for t in tests))
                ensure(row['recovered_internal'],'Повторная проверка не подтвердила сброс')
            if pack.get('instruments'):
                from .panel_sensing import propose_ports
                row['instrument_wiring']=propose_ports(pack)
            if 'partition' in row.get('technology',()):
                selected=[a for a in pack.get('wire_choices',()) if a['selected'] and a.get('partition')]
                row['partition']=dict(branches=len(selected),visited=sum(a['partition']['visited']for a in selected),
                                      functions=sorted({a['function'] for a in selected}))
            if pack.get('side_indication'):
                from .panel_indication import width
                row['extensions']=dict(signals=sorted(pack['side_indication']),mm=width(pack),verified=False)
            if pack.get('distribution'):
                from .panel_device_io import describe_routes
                row.update(describe_routes(pack))
            evidence = trace(m,pack,run,only=cut)
        except ValueError as exc:
            if row.get('joint') and 'joint_plan' in pack:row['assignment']=pack['joint_plan']
            row.update(state='no_assignment',detail=str(exc)[:300])
            continue
        if row.get('joint'):row['assignment']=pack['joint_plan']
        actual = metrics(pack)
        row.update(actual=actual, witnesses=[{k:t.get(k) for k in ('signal','output','status','actual','expected')}
                                            for t in evidence])
        faults = [k for k in ('unspecified','unmatched','separate','overload','failed_wires','missing_controls','invalid_cells')
                  if actual[k] > baseline[k]]
        held=preserve_inputs(base,pack)
        if held:
            row['lost_inputs']=held
            for k,stamp in instrument_blocks(pack,confirmed).items():
                if k in held and row['id'] not in rejected.setdefault(stamp,[]):
                    rejected[stamp].append(row['id'])
            faults.append('verified_input_missing')
        if row.get('joint') and actual['minimum_current']:faults.append('minimum_current')
        if not joint and actual['minimum_current']>baseline['minimum_current']:faults.append('minimum_current')
        wires=row['wires']=compare(m,base,pack,cut,row.get('factors',{}),proven=proven)
        if pack.get('reset_selectors') and not wires['passed'] and not row.get('preserve_cells'):
            affected={q['signal'] for q in wires.get('proofs',()) if q.get('counterexample')
                      and q.get('status')=='sat' and q.get('leg') in ('RESET','SET')}
            if affected and affected < set(pack['reset_selectors']):
                row['incompatible_cells']=sorted(affected)
        if not wires['passed']:faults.append('path_equivalence')
        if any(not q['passed'] for q in wires['intermediates']):
            excluded.update((q['signal'],q['rail']) for q in wires['intermediates'] if not q['passed'])
            faults.append('intermediate_supply')
            refine(row,excluded)
        if set(certificates(wires,evidence,pack))!=set(cut):faults.append('missing_certificate')
        if set(actual['unassigned'])-set(baseline['unassigned']):
            faults.append('unassigned')
        if set(cut) != {t['signal'] for t in evidence} or not all(t['matched'] for t in evidence):
            faults.append('no_independent_witness')
        if faults:
            row.update(state='hardware_conflict',lost=faults)
        elif row.get('joint'):
            # Even an unchanged assembly may be the only one with a
            # certificate under the whole-panel limits.
            row.update(state='shortlist',same=seen.get(actual['wiring']))
            finalists.append(row)
        elif actual['wiring'] in seen:
            row.update(state='duplicate',same=seen[actual['wiring']])
        elif actual[goal] >= baseline[goal]:
            row.update(state='no_gain')
        else:
            row.update(state='shortlist')
            finalists.append(row)
        seen.setdefault(actual['wiring'], row['id'])
    if joint:
        finalists=[x for x in finalists if x.get('joint')]
    return sorted(finalists,key=priority)


def outcomes(it,baseline,candidate,row):
    from .panel_campaign import profile
    from .panel_compare import diff
    delta = diff(profile(it,baseline,'BASE'),profile(it,candidate,row['id']))
    lost = {k:v['lost'] for k,v in delta['confirmations'].items() if v['lost']}
    new = delta['issues']['new']
    removed = delta['issues']['no_longer_observed']
    changed = delta['issues']['changed_test']
    traces=same_traces(baseline[2],candidate[2])
    reasons = []
    if not all(q['identical'] for q in traces.values()):reasons.append('trace')
    if any('startup_order' in g for g in candidate[2].get('shared_lamps',())):
        receipt=candidate[2].get('service_startup',{}).get('rows',())
        target=[g['id'] for g in candidate[2]['shared_lamps'] if 'startup_order' in g]
        if [row['service'] for row in receipt if row['matched']]!=target:
            reasons.append('start_indication')
            row['indication_diagnostics']=[{key:value for key,value in r.items() if key in
                   ('service','same_inputs','same_events','power_end_changes','observed','assigned','equivalent')}
                   for r in receipt if not r['matched']]
    removed_proof={}
    for flag in ('calculated','complete','ready_for_review'):
        a,b=({q['signal'] for q in v.get('functions',[]) if q.get('chain',{}).get(flag)}
             for v in (baseline[2],candidate[2]))
        if a-b:removed_proof[flag]=sorted(a-b)
    if removed_proof:reasons.append('chain')
    if lost:reasons.append('lost')
    if new:reasons.append('new_failures')
    if removed or changed:reasons.append('evidence')
    prev, now = baseline[0], candidate[0]
    if prev['passed'] and not now['passed']:reasons.append('model')
    for key in ('wiring','supply','cells','timing','structure','operational_safety'):
        if (prev.get(key) or {}).get('passed') is True and (now.get(key) or {}).get('passed') is not True:
            reasons.append(key)
    if set(now.get('screening',{}).get('blocked',[]))-set(prev.get('screening',{}).get('blocked',[])):
        reasons.append('scope')
    if candidate[2].get('conduction',{}).get('violations',0)>baseline[2].get('conduction',{}).get('violations',0):
        reasons.append('individual_contacts')
    if candidate[2].get('global_contacts',{}).get('errors'):
        reasons.append('conduction')
    if not candidate[2].get('scenarios'):
        reasons.append('no_scenarios')
    row['review'] = dict(traces=traces, lost_functions=removed_proof, lost=lost, new=new, no_longer_observed=removed, changed=changed,
        assigned_controls=delta['issues']['assigned_controls'],
        recovered=delta['issues']['recovered'], persistent=len(delta['issues']['persistent']),
        changed_observation=delta['issues']['different_observation'], reasons=reasons,
        scenarios=len(candidate[2].get('scenarios', [])), model_passed=bool(now['passed']),
        failed_scenarios=[q['id'] for q in candidate[2].get('scenarios', []) if q.get('passed') is False])
    return not reasons


def select(it, run, compute):
    from .panel_rules import join
    from .panel_acload import resolved
    from .panel_jobs import mark
    from .panel_regime import project
    opts = {**DEFAULT,**it['settings']['synthesis']}
    if it.get('regime_log'):
        opts.update(project(it,join(it))['settings']['synthesis'])
    goal = opts['goal']
    previous = run.branch if run else None
    selected = 'BASE'
    reuse = {}
    winner = baseline = compute(it,run,reuse=reuse)
    base = baseline[2]
    score = metrics(base)
    def rank(result,values):
        # Eligibility precedes economic cost. A cheaper failing realization is
        # retained only as a diagnostic alternative to a failing reference.
        from .panel_compare import operation
        status,_,data=result
        positive,failed,pending=operation(dict(results=data))
        assigned=not opts.get('joint') or data.get('joint_plan',{}).get('validated')
        return (not bool(assigned),not bool(status['passed']),len(failed),len(pending),-len(positive),
                values[goal] if values.get(goal) is not None else float('inf'))
    best=rank(baseline,score)
    trials = []
    users, suppressed = {}, {}
    placement, explored = [],[]
    examined=0
    if 'circuits' in base:
        mark(run,'mapping')
        m = resolved(project(it,join(it)), base.get('ac_plan'))
        users,suppressed = choose_nodes(m,base,opts)
        trials, top = frontier(m,base,opts,users)
        examined=len(trials)
        from .panel_ir import layouts
        placement,explored=layouts(m,base,trials,top,opts)
        from .panel_portfolio import specification
        joint=specification(it,opts,base)
        with (run.reading() if run else nullcontext()):
            finalists = screening(m,base['network'],base,run,opts,users,top,score,reuse,trials,joint=joint)
        try:
            for row in finalists[:opts['replay']]:
                if run:
                    run.close()
                    run.branch = (previous+'.' if previous else '')+'mapping.'+row['id']
                try:
                    other = compute(it,run,inline=row['inline'],reuse=reuse,prior_pack=base,factors=row.get('factors'),joint=joint if row.get('joint') else None,
                                    technology=row.get('technology'),**({'preserve_cells':row['preserve_cells']}
                                    if row.get('preserve_cells') else {}))
                except ValueError as exc:
                    row.update(state='infeasible', detail=str(exc)[:400])
                    continue
                actual = metrics(other[2])
                ensure(row['actual']==actual,'Проверка и расчёт получили разную физическую реализацию')
                ensure(other[2].get('wire_equivalence')==row['wires'],'Не совпало доказательство эквивалентности')
                if row.get('diverse_release'):
                    ensure(row['release_faults']==other[2].get('release_faults') and
                           row['diverse_release']==other[2].get('diverse_release'),
                           'Не совпали проверки раздельных ветвей сброса')
                if row.get('factory_outputs') or other[2].get('factory_outputs'):
                    ensure(row.get('factory_outputs')==other[2].get('factory_outputs'),
                           'Не совпало распределение штатных выходов аппаратов')
                if other[2].get('side_indication') and not it.get('regime_log'):
                    from .panel_indication import differential
                    other[2]['indication_comparison']=differential(base,other[2])
                if outcomes(it,baseline,other,row):
                    current=rank(other,actual)
                    row['disposition']='model' if other[0]['passed'] else 'diagnostic'
                    row.update(state='compared')
                    if current<best:
                        selected,winner,best = row['id'],other,current
                    continue
                row.update(state='regression')
        finally:
            if run:
                run.close()
                run.branch=previous
    now = metrics(winner[2])
    if selected!='BASE':
        stop='best_replayed_in_shortlist' if winner[0]['passed'] else 'diagnostic_only'
        next(row for row in trials if row['id']==selected)['state']='selected' if winner[0]['passed'] else 'diagnostic'
    elif opts.get('joint'):stop='joint_unresolved'
    elif not users and not placement:stop='no_admissible_nodes'
    elif any(r['state']=='shortlist' for r in trials):stop='replay_budget'
    else:stop='no_verified_reduction'
    brief = dict(goal=goal, base=score, result=now, selected=selected, stop=stop,
                 eligible=len(users), evaluated=examined, possible=(1<<len(users))-1 if len(users)<=52 else None,
                 assigned=sum('actual' in r for r in trials),
                 simulated=sum('review' in r for r in trials),
                 exhaustive_mapping=examined==(1<<len(users))-1,
                 layout_nodes=len(placement), layouts=len(explored),
                 inserted=sum(bool(r.get('predicate')) for r in winner[2].get('circuits',[])),
                 exhaustive_replay=bool(trials) and all('review' in r for r in trials),
                 improved=selected!='BASE' and now[goal]<score[goal], approval=False)
    if opts.get('joint'):
        brief['joint']=dict(selected=selected if selected!='BASE' else None,
                            solved=sum(x.get('assignment',{}).get('validated',False) for x in trials),
                            requested=opts['joint'],passed=bool(winner[2].get('joint_plan',{}).get('validated')))
        if not brief['joint']['passed']:
            winner[0]['passed']=False
            winner[2]['core_summary']['passed']=False
    totals,proof,results = winner
    brief['model_passed']=bool(totals['passed'])
    brief['qualified']=selected if totals['passed'] else None
    brief['diagnostic']=None if totals['passed'] else selected
    if not totals['passed']:
        if selected!='BASE':brief['stop']='diagnostic_only'
        if 'release' in totals:
            totals['release'].update(model_tests_passed=False,decision='failed')
    if opts.get('technology'):
        brief['technology']=totals.get('technology',dict(passes=[],instruments=0,rail_gates=0))
    totals['mapping']=brief
    results['core_summary']['mapping']=deepcopy(brief)
    results['mapping']=dict(**brief, policy=opts, consumers=users, preserved=suppressed)
    results['mappings']=trials
    if not it.get('regime_log') and opts.get('technology') and 'instrument' in opts['technology'] and 'circuits' in base:
        from .panel_sensing import analyse
        alternatives=analyse(m,results)
        if alternatives:
            results['sensing_options']=alternatives
            totals['sensing_options']=dict(signals=len(alternatives),
                candidates=sum(len(z['branches']) for z in alternatives),
                approval=False)
    results['predicates']=placement
    results['layouts']=explored
    return totals,proof,results
