"""Dispatch of the reproducible panel pipeline. The emitted graph is never taken from an argument."""
from .panel_rules import join
from .panel_power import power,check_buses
from .panel_jobs import stage,mark,experiment_signature
from contextlib import nullcontext
from copy import deepcopy
def solve(it,run=None,previous=None):
    if it.get('study'):
        from .panel_campaign import compile_study
        return compile_study(it,run,previous)
    return solve_single(it,run,previous)
def solve_single(it,run=None,previous=None,*,screen=None):
    m=join(it)
    from .panel_acload import choose as balance,resolved,verify as verify_ac
    if previous is not None:
        run.hits['model' if run.branch is None else 'study_model']+=1
        mark(run,'criteria')
        # A changed study can reuse an unchanged solution. Campaign indices,
        # other branches and decisions about the new target are never inherited.
        sections=previous['results']
        results={k:sections[k] for k in sections if k!='study' and not k.startswith('trial.')}
        m=resolved(m,results.get('ac_plan'))
        return finish(it,m,results,deepcopy(results['core_summary']),previous['proof'])
    mark(run,'feasibility')
    from .panel_preflight import feasibility
    from .common import ensure
    has_bank=any(v['class']=='dc_bank' for v in m['duties'].values())
    energy_basis=[m['duties'],m['resources'],m['settings']['objectives'],m['settings']['seed']] if has_bank else []
    check=stage(run,'feasibility',[m['inputs'],m['logic'],m['measures'],m['order'],m['scenarios'],energy_basis],lambda:feasibility(m,run))
    if check['blocked']:
        fail=check['conflicts'][0]
        if fail.get('kind')=='dc_bank':
            ensure(False,'Недостижимо питание '+fail['case']+'. '+', '.join(fail['reasons']+fail['missing'])+'. Запросите panel_preflight.')
        if fail.get('kind')=='pulse':
            ensure(False,'Недостаточная длительность '+fail['case']+' · '+str(fail['nominal'])+
                   ' мс. Требуется строго больше '+str(fail['strict_min'])+' мс. Запросите panel_preflight.')
        ensure(False,'Несовместимые ожидания '+fail['case']+' в '+str(fail['t'])+' мс. Запросите panel_preflight.')
    mark(run,'distribution')
    ac={}
    if any(q['category']=='ac_case'for q in m['modes'].values()):
        ac=stage(run,'ac_balance',[m['duties'],m['modes'],check['banks'],m['settings']['seed'],
                   m['settings'].get('balance_budget')],lambda:balance(m,check['banks']))
        m=resolved(m,ac['ac_plan'])
    b=stage(run,'power',[list(m['duties'].items()),check['banks']],lambda:power(m,banks=check['banks']))
    from .panel_banks import verify as verify_banks
    supply_paths=verify_banks(b)
    poles=check_buses(m,b)
    from .panel_flow import audit
    flow=stage(run,'topology',[list(m['duties'].items()),b],lambda:audit(m,b))
    complete=(bool(poles) if m['duties'] else bool(m['logic'])) and all(t['passed']for t in poles)and all(a['ok']==a['total'] for a in flow['summary'].values())
    complete=complete and all(t['passed'] for t in supply_paths)
    totals=dict(modules=len(m['modules']),services=len(m['duties']),automatic=len(m['logic']),poles=len(poles),passed=complete,
                banks=len(check['banks']),bank_paths=len(supply_paths),
                scope='Заданные функции распределения · дискретная проводимость',manufacturing=False,flow=flow['summary'])
    results=dict(preflight=check,network=b,sections=poles,tree=b['choices'],modules=m['modules'],bank_paths=supply_paths,**{k:v for k,v in flow.items()if k!='summary'})
    from .panel_isolation import analyse as disconnect
    cuts=stage(run,'disconnect',[list(m['duties'].items()),b],lambda:disconnect(m,b))
    if cuts:
        results.update(cuts)
        totals['disconnect']=cuts['disconnect_scope']
        totals['passed']=bool(totals['passed'] and not any(row['failed'] for row in totals['disconnect'].values()))
    if ac:
        results.update(ac)
        results.update(verify_ac(m,b,ac))
        totals['ac']=results['ac_review']
        totals['passed']=bool(totals['passed'] and totals['ac']['passed']is True)
    from .panel_pickup import catalog as pickup_map
    pickups=pickup_map(m,b)
    results['instrument_channels']=list(pickups.values())
    totals['instruments']=dict(assigned=len(pickups),inferred=sum(v['inferred'] for v in pickups.values()))
    from .panel_loop import drives
    results['drive_models']=list(drives(m).values())
    proof={s:dict(method='section_poles',scope='Только связь 4P',tested=all(t['passed']for t in poles))
           for a in m['duties'].values()if a['class']=='tie' for s in a['refs']}
    if screen and not m['logic']:
        from .panel_diagnosis import screening
        return screening(m,{},b,{},pickups,totals,screen)
    if m['logic']:
        from .panel_control import control,constraints
        mark(run,'formulas')
        with (run.reading() if run else nullcontext()):
            ctrl=control(m,run)
            properties=stage(run,'static',[m['order'],m['logic'],m['inputs'],m['properties']],lambda:constraints(m,ctrl))
        complete=totals['passed'] and all(x['passed'] for x in ctrl['local']+properties)and all(x['matched']for x in ctrl['receivers'])
        totals.update(passed=bool(complete),scope='Проводимость и логические условия · модель',relays=len(ctrl['relays']),
                      contacts=len(ctrl['contacts']),local=sum(x['rows']for x in ctrl['local']),properties=len(properties),
                      symbolic=sum(x.get('method')=='symbolic_conduction'for x in ctrl['local']),
                      invalid=sum(not x['passed']for x in properties),interfaces=len(m['external']))
        results.update(**ctrl,properties=properties,logic=m['logic'],signals=m['inputs'],external=list(m['external'].values()),dependencies=m['arcs'])
        pack={}
        mark(run,'hardware')
        if any(t['class']=='ups_out'for t in m['duties'].values()) or any(q.get('kind')=='supply'for q in m['inputs'].values()):
            from .panel_physical import lower
            with (run.reading() if run else nullcontext()):
                pack=lower(m,b,ctrl,run)
            from .panel_hardware import assign
            pack.update(assign(m,b,pack,ctrl))
            from .panel_choices import separation
            pack['separation']=separation(m,pack)
            totals['passed']=bool(totals['passed'] and not pack['allocation']['unmatched']
                                  and all(a['passed'] is True for a in pack['rail_choices']+pack['separation']))
            from .panel_cells import catalog
            pack.update(catalog(m,pack))
            from .panel_faults import accounting
            pack.update(accounting(m,pack))
            from .panel_operators import report as equipment_report
            pack.update(equipment_report(m,pack))
            totals['controls']=pack['control_summary']
            totals['passed']=bool(totals['passed'] and not totals['controls']['missing'])
            from .panel_supply import evaluate as probe_power
            pack.update(stage(run,'supply_loss',[m['duties'],b,pack['supply_map'],sorted(n for n,v in m['inputs'].items()if v['kind']=='supply')],
                              lambda:probe_power(m,b,pack['supply_map'])))
            totals['supply']=pack['source_analysis']
            totals['contact_limits']=dict((k,v) for k,v in pack['hardware_status'].items() if k!='missing')
            totals['passed']=bool(totals['passed'] and not pack['hardware_status']['overdrawn'])
            totals['cells']=pack['cell_summary']
            totals['passed']=bool(totals['passed'] and totals['cells']['passed'] and not totals['cells']['restricted_missing'])
            from .panel_replay import observed,Watch
            ctrl['_watch']=Watch(m)
            from .panel_wired import Compiled,conductor_check
            ctrl['_compiled']=Compiled(m,pack)
            totals['allocation']=pack['allocation']
            totals['relays']=pack['allocation']['repeaters']
            totals['contacts']=pack['allocation']['groups']
            results.update(pack)
            totals['physical']={'paths':len(pack['circuits']),'contacts':len(pack['wire_contacts']),'checks':len(pack['wire_proof']),
                'bad':sum(not t['passed']for t in pack['wire_proof']),'shared':len(pack['shared_lamps'])}
            totals['passed']=bool(totals['passed']and not totals['physical']['bad']and all(q['passed']for q in pack['shared_lamps']))
        if screen:
            from .panel_diagnosis import screening
            return screening(m,ctrl,b,pack,pickups,totals,screen)
        from .panel_sequence import run_all
        ctrl['_network']=b
        mark(run,'scenarios')
        if m['settings']['timers']and not results.get('cell_plan') and not pack.get('cell_plan'):
            totals['passed']=False
        if run:
            from .panel_jobs import timing_context
            ctrl['_basis']=experiment_signature(m,b,ctrl,pack)
            ctrl['_timing_context']=timing_context(m,b,ctrl,pack)
            from .panel_transfer import reference
            ctrl['_trajectory']=reference(run,m,ctrl)
        with (run.reading() if run else nullcontext()):
            results.update(run_all(m,ctrl,run))
        totals['coupled_cases']=sum('field' in c for c in m['scenarios'].values())
        from .panel_events import timed_properties
        from .panel_observations import evidence as measurement_evidence
        results['measurement_quality']=measurement_evidence(m,results)
        timed=timed_properties(m,results)
        results['properties'].extend(timed)
        results['responses']=[dict(property=q['id'],**u) for q in timed for u in q['observations']]
        totals.update(properties=len(results['properties']),invalid=sum(not x['passed'] for x in results['properties']),
                      incomplete_properties=sum(not x.get('observed',True) for x in results['properties']),
                      analog_uncertain=sum(x['uncertain']for x in results['measurements']))
        totals['passed']=bool(totals['passed'] and not totals['invalid'])
        if '_compiled' in ctrl:
            from .panel_demand import evaluate as demand
            results.update(demand(m,results))
            totals['demand']=dict(rails=len(results['load_envelope']),
                critical=[x['supply']for x in results['load_envelope']if x['passed']is False],
                unknown=[x['supply']for x in results['load_envelope']if x['passed']is None])
            totals['passed']=bool(totals['passed'] and not totals['demand']['critical'])
            from .panel_faults import exposed
            mark(run,'shared_failures')
            results.update(stage(run,'shared_failures',[ctrl.get('_basis'),pack['wire_contacts'],pack['repeaters'],
                                 pack['shared_owners'],m['scenarios'],m['settings']['passes'],
                                 m['settings'].get('fault_budget',m['settings']['budget'])],
                                 lambda:exposed(m,results)))
            totals['failure_probe']={k:t for k,t in results['failure_coverage'].items() if k not in ('deferred','no_witness')}
        totals.update(scenarios=len(results['scenarios']),checks=len(results['states']),invalid_scenarios=sum(not d['passed']for d in results['scenarios']))
        totals['passed']=bool(totals['passed'] and not totals['invalid_scenarios'])
        from .panel_plant import experiments
        mark(run,'coupled')
        with (run.reading() if run else nullcontext()):
            coupled=experiments(m,b,ctrl,run,pack.get('supply_map',{}),pickups)
        if run:run.close()
        if coupled:
            results.update(coupled);totals['rig']=coupled['bench_stats']
            totals['passed']=bool(totals['passed'] and all(q['passed'] for q in coupled['bench']))
    from .panel_electric import electric
    mark(run,'balance')
    energy=stage(run,'balance',[list(m['duties'].items()),m['measures'],list(m['modes'].items()),b],
                 lambda:electric(m,b)) if 'AC_LINE' in m['measures'] else electric(m,b)
    if energy:
        results.update(energy)
        totals['profiles']=energy['loading']
        totals['overload']=sum(x['over']for x in energy['loading']if x['base'])
        from .panel_dispatch import evaluate
        if m['logic']and '_watch'in ctrl:ctrl['_watch'].label='Лимит ЗУ'
        results.update(evaluate(m,b,ctrl if m['logic'] else {},energy))
        if 'dispatch_check'in results:
            totals['dispatch']=results['dispatch_check']
            totals['passed']=bool(totals['passed'] and not totals['dispatch']['failed']and all(t['passed']for t in results['dispatch_permit']))
    if energy and 'STORE_DESIGN' not in m['measures']:
        from .panel_electric import Power
        from .panel_grid_review import spot_checks
        results['scalar_checks']=spot_checks(Power(m,b),energy,results.get('dispatch'))
    if m['logic'] and '_watch'in ctrl:
        results.update(observed(m,pack,ctrl['_watch']))
        totals['conduction']=results['conduction']
        totals['passed']=bool(totals['passed'] and not results['conduction']['violations'])
    from .panel_engineering import evaluate_constraints
    mark(run,'protection')
    results.update(evaluate_constraints(m,b,results))
    from .panel_protection import evaluate as protections
    results.update(protections(m,b,results))
    totals['protection']=results['protection_scope']
    if totals['protection']['table_failed']:totals['passed']=False
    totals['passed']=bool(totals['passed'] and all(
        x['passed'] is True for x in results['time_bands']+results['ct_circuits'] if 'test'in x or 'matched'in x))
    if 'induction'in results:
        totals['sequence_invariants']=len(results['induction'])
        totals['passed']=bool(totals['passed'] and all(i['passed']for i in results['induction']+results['pulse_boundary']+results['earth']+results['insulated']))
    if 'induction'in results and 'conduction'in results:
        from .panel_reserve import reserve
        tuned=reserve(m,b,results,ctrl)
        results.update(tuned)
        if 'battery_selection'in tuned:
            totals['reserve']=tuned['battery_selection']
            totals['passed']=bool(totals['passed'] and totals['reserve']['passed'])
            if 'sized_summary'in tuned:
                totals['revised_profiles']=tuned['sized_summary']
                totals['passed']=bool(totals['passed'] and tuned['sized_dispatch_check']['failed']==0)
    if m['logic'] and '_compiled'in ctrl:
        results.update(conductor_check(m,pack,ctrl['_watch'],ctrl['_compiled']))
        totals['wiring']=results['global_contacts']
        totals['passed']=bool(totals['passed'] and totals['wiring']['passed'])
        if 'memory_scope' in results:
            totals['memory_history']=results['memory_scope']
            if totals['memory_history']['errors']:totals['passed']=False
        from .panel_inline import trace as terms,summary as term_summary
        with (run.reading() if run else nullcontext()):
            results['inline_terms']=terms(m,pack,run)
        totals['inline_terms']=term_summary(results['inline_terms'])
        totals['physical']['unassigned']=[c['signal']for c in pack['circuits']if c.get('supply_unassigned')]
        if totals['physical']['unassigned']:
            from .panel_feeds import diagnose
            results.update(diagnose(m,results))
            totals['feed_review']=results['feed_review']
        if totals['inline_terms']['states'].get('mismatch'):
            totals['passed']=False
    if m['logic']:
        mark(run,'interfaces')
        from .panel_links import indexes
        results.update(indexes(m,results))
        from .panel_checks import memory
        results.update(memory(m,results))
        from .panel_statecost import analyse
        results.update(analyse(m,results))
        totals['history_cost']=results['history_cost']
        from .panel_witness import run_probes
        run_probes(m,results)
        if results['interface_summary']['intervention_mismatches'] or results['interface_summary']['isolation'].get('model_conflict'):
            totals['passed']=False
        totals['interfaces_tested']=results['interface_summary']
    if 'sized_dispatch'in results and m['obligations']and results.get('bench'):
        from .panel_audit import perform
        proof=perform(m,results);cov=results['coverage'];totals['coverage']=cov
        totals['passed']=bool(totals['passed']and not any(cov[k]for k in ('raised','unmatched','unused_inputs'))and cov['total']==cov['formal']and cov['inputs']==cov['input_exercised'])
        totals['scope']='Модель щита. Успех тестов означает совпадение с критерием, включая известные отказы.'
    from .panel_metrics import metrics
    results.update(metrics(m,results))
    if m['logic']:
        from .panel_windows import event_windows,tandem
        results.update(event_windows(m,results))
        from .panel_bounds import bounds
        results.update(bounds(m,results))
        if 'interval_scope'in results:totals['interval_scope']=results['interval_scope']
        trials=results['timing_couplings']=tandem(m,results,ctrl)
        from .panel_timers import inputs as check_timer_inputs
        results.update(check_timer_inputs(m,results))
        from collections import Counter
        totals['timer_inputs']=dict(timers=len(results['timer_limits']),sets=len(results.get('timer_sets',[])),
            port_events=dict(Counter(d['kind']for d in results['timer_port_events'])),
            triggered=sum(int(q['starts']>0)for q in results['timer_limits']),
            violations=sum(q['failed']for q in results['timer_limits']),
            untested_rearm=sum(not q['repeated'] for q in results['timer_limits']))
        from .panel_timefit import study
        results.update(study(m,results))
        totals['fit']=dict(pairs=len(results['time_fit']),sampled=len(results['pulse_guards']),
            tight=sum(q['one_tick'] for q in results['pulse_guards']),
            conflicts=sum(q['current'].get('sampled_fit')=='unsat' for q in results['time_fit']))
        totals['command_windows']=dict(signals=len(results['command_limits']),observations=len(results['command_windows']),
            outside=sum(x['status']=='outside'for x in results['command_windows']),
            without_envelope=sum(x['low'] is None for x in results['command_limits']),
            pairs=len(trials),at_risk=sum(x['status']!='positive' or not x.get('verified') for x in trials))
    if 'measured_windows'in results:
        w=results['measured_windows']
        totals['timing']=w
        totals['passed']=bool(totals['passed'] and not w['deviations']and not w['open_intervals']and w['diagnosed'])
    from .panel_boundary import inspect
    results.update(inspect(m,results))
    totals['boundary']=results['boundary_status']
    from .panel_visibility import assess as visibility
    results.update(visibility(m,results))
    if 'withdrawal' in results:
        totals['withdrawal']=results['withdrawal']
    totals['passed']=bool(totals['passed'] and not totals['boundary']['flags'].get('different_command'))
    results['core_summary']=deepcopy(totals)
    mark(run,'criteria')
    return finish(it,m,results,totals,proof)
def finish(it,m,results,totals,proof):
    from .panel_contracts import evaluate_all
    from .panel_trace import observations,coverage
    from .panel_transfer_chain import analyse as transfer_events
    from .panel_contact_ledger import inspect as apparatus
    results.update(apparatus(m,results))
    from .panel_ratings import attach
    ratings=attach(it,m,results) if 'apparatus_counts' in results else {}
    if ratings.get('conflict') or ratings.get('disproved'):totals['passed']=False
    if 'apparatus_counts' in results:totals['apparatus']=results['apparatus_counts']
    results['transfer_paths']=transfer_events(m,results)
    checks=results['contract_results']=evaluate_all(it,m,results)
    from .panel_ports import collect as port_status
    results.update(port_status(m,results,checks))
    totals['ports']=results['port_counts']
    if totals['ports']['collisions']:totals['passed']=False
    from .panel_field_evidence import review as examine_installation
    results.update(examine_installation(m,results,checks))
    totals['field_evidence']=results['field_counts']
    from .panel_resilience import review as examine_power
    results.update(examine_power(m,results,checks))
    totals['power_envelope']=results['power_envelope']
    if results.get('memory_episodes'):
        from .panel_winding import analyse as check_motion
        results['coil_motion']=check_motion(results)
    from .panel_safety import review as examine_loss
    results.update(examine_loss(results,checks))
    totals['operational_safety']={k:t for k,t in results['safety_counts'].items() if k!='exposure'}
    pairs=[dict(x['result'],test=x['id'],ref=x['ref'],use=x['use'],passed=x['passed'])
           for x in checks if x['kind']=='common_source' and not x['retired']]
    if pairs:results['common_failures']=pairs
    if results.get('coils'):
        from .panel_mount import read as footprint
        results['mountings']=[dict(id='current',title='По карточкам',**footprint({},results)[1])]+[
             dict(id=t['id'],title=t['title'],**t['result']) for t in checks
             if t['kind']=='mount_span' and not t['retired']]
    totals['contracts']=dict(total=len(checks),retired=sum(t['retired'] for t in checks),
        matched=sum(t['passed'] is True for t in checks),failed=sum(t['passed'] is False for t in checks),
        pending=sum(not t['retired'] and t['passed'] is None for t in checks))
    totals['contracts']['blocking']=[q['id']for q in checks if q['use']=='condition' and not q['retired'] and q['passed'] is not True]
    totals['contracts']['observations']=len({q['experiment']for q in checks if q['experiment']})
    if results.get('timer_choices'):
        from .panel_timer_screen import compare_choices
        from collections import Counter
        screened=results['timer_screen']=compare_choices(it,results)
        totals['timer_screen']=dict(signals=len({r['signal'] for r in screened}),options=len(screened),
            states=dict(Counter(r['status']for r in screened)),physical_approval=False)
    totals['passed']=bool(totals['passed'] and not totals['contracts']['blocking'])
    baseline_proof=proof
    proof=observations(it,results,baseline_proof)
    totals['evidence']=coverage(proof)
    from .panel_source import source_status
    totals['source_check']=source_status(it)
    from .panel_outcome import outcome
    outcome(m,results,totals,proof)
    from .panel_grid_review import analyse as check_dispatch
    results.update(check_dispatch(m,results,checks))
    if 'grid_response'in results:
        totals['grid_response']=grid=results['grid_response']
        if results['power_envelope']['different'] or grid['scalar_errors'] or (grid['commands'] and (grid['primary']!=1 or grid['incomplete'] or grid['invalid_commands'])):
            totals['passed']=False
            totals['release'].update(model_tests_passed=False,decision='failed')
    from .panel_search import tree
    results['search_tree']=tree(results)
    results['search_settings']=dict(global_policy=m['settings'],regions=m['regions'])
    from .panel_economy import economics,constraints as decision_limits
    results['decision_limits']=decision_limits(results)
    results['physical_measures']=economics(results,m['settings'])
    from .panel_progress import progress
    progress(m,results,proof,totals)
    from .panel_casefile import reconcile
    if reconcile(checks,results.get('functions',[])):
        # A derived diagnostic can only lose credit. It has no authority to
        # change the model or its tests and cannot become its own input.
        totals['contracts'].update(matched=sum(t['passed'] is True for t in checks),
            pending=sum(not t['retired'] and t['passed'] is None for t in checks))
        proof=observations(it,results,baseline_proof)
        totals['evidence']=coverage(proof)
        outcome(m,results,totals,proof)
        if totals['release']['decision']=='model_only':totals['release']['decision']='open'
    from .panel_chronology import enrich as enrich_timing
    enrich_timing(it,m,results)
    from .panel_drive_time import events as strokes,statistics as drive_counts
    drive_events=results['drive_times']=strokes(m,results)
    if drive_events:
        times=totals['drive_times']=drive_counts(drive_events)
        if (times['early_cut'] or times['short'] or times['incomplete'] or times['review_gaps']) and (
               totals['release']['decision']=='model_only'):
            totals['release']['decision']='open'
    from .panel_topology import build as trace_routes
    trace_routes(m,results,totals)
    from .panel_scope import evaluate as evaluate_scope
    observed=results['requirement_groups']=evaluate_scope(it,m,results,proof)
    totals['contracts'].update(distinct=len(observed['experiments']),
                               distinct_required=sum(x['required'] for x in observed['experiments']))
    if 'screening' in it:
        from .common import digest,ensure
        ensure(it['screening']['receipt']==digest(it['registry'].get('source_receipt')),
               'Изменились поля источника. Повторите отбор')
        from .panel_scope_checks import evaluate as check_basis,boundaries
        others=results['scope_tests']=check_basis(it,m,results,proof)
        sides=results['source_interfaces']=boundaries(it,results)
        results['scope_counts']=dict(comparisons=len(others),sources=len(sides),
            with_points=sum(bool(s['points'])for s in sides),
            with_tests=sum(bool(s['checks'])for s in sides),accepted=0)
        governed=observed['policies']+others
        block=[q['id']for q in governed if q['blocking']]
        totals['screening']=dict(it['screening']['summary'],blocked=block,families=len(observed['families']))
        if block:
            totals['passed']=False
            totals['release'].update(model_tests_passed=False,decision='failed' if any(
                q['blocking'] and q['passed'] is False for q in governed) or
                totals['release']['decision']=='failed' else 'open')
        elif totals['release']['decision']=='model_only' and any(not r['selected'] and r['action']!='omit'
                  for r in it['screening']['rows']):
            totals['release']['decision']='open'
    from .panel_compare import operation,measured
    from .panel_retries import plans
    totals['measurements']=measured(dict(results=results))
    failures=operation(dict(results=results))[1]
    results['retry_options']=plans(it,results,failures)

    if 'interface_summary' in results:
        totals['interfaces_tested']=results['interface_summary']
    from .panel_records import summarize,load_actions
    results.update(summarize(it,m,results))
    load_actions(results)
    totals['retry_options']=dict(targets=len(failures),
        fixed=sum(x['policy_can_affect'] is False for x in results['retry_options']),
        search=sum(x['policy_can_affect'] is True for x in results['retry_options']))
    totals['evidence']=results['evidence_counts']
    totals['current_sets']=results['limit_totals']
    return totals,proof,results
def test(b,scenario):
    from .panel_sequence import simulate
    from .panel_rules import join
    from . import panel
    raw=b['editor']['intent']
    model=join(raw)
    if type(scenario)==str:scenario=model['scenarios'][scenario]
    assignments=dict(b['results'])
    if 'wire_contacts'in assignments:
        from .panel_wired import Compiled
        assignments['_compiled']=Compiled(model,assignments)
    return simulate(model,assignments,scenario)
