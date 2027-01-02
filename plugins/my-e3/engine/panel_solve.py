"""Dispatch of the reproducible panel pipeline. The emitted graph is never taken from an argument."""
from .panel_rules import join
from .panel_power import power,check_buses
from .panel_jobs import stage,mark,experiment_signature
from contextlib import nullcontext
from copy import deepcopy
def solve(it,run=None,previous=None):
    from .panel_trial_guard import bind
    if it.get('study'):
        from .panel_campaign import compile_study
        answer=compile_study(it,run,previous)
    else:answer=solve_single(it,run,previous)
    return bind(it,answer)
def solve_single(it,run=None,previous=None,*,screen=None):
    if it.get('space_studies') and not screen:
        from .common import digest
        from .panel import engine_hash
        stamp=dict(version=1,engine=engine_hash(geometry=False),intent=digest(it))
        answer=run.previous_electrical(it,stamp) if run and previous is None else None
    else:
        stamp=answer=None
    if answer is None:
        answer=_electrical(it,run,previous,screen=screen)
    if it.get('regime_log') and not screen:
        from .panel_regime import audit_results
        audit_results(answer[2],complete=True)
    if stamp:answer[2]['calculation_stamp']=stamp
    if it.get('clock_log') and not screen and not it.get('regime_log'):
        from .panel_clock_acceptance import recheck as verify_clocks
        verify_clocks(it,answer[0],answer[2])
    if it.get('reservation_log') and not screen and not it.get('regime_log'):
        from .panel_reservation import recheck
        recheck(it,answer[0],answer[2])
    if it.get('dial_log') and not screen and not it.get('regime_log'):
        from .panel_release_dials import recheck as check_dials
        check_dials(it,answer[0],answer[2])
    if it.get('space_studies') and not screen:
        mark(run,'installation')
        totals,proof,results=answer
        from .panel_space import evaluate,valid
        study=it['space_studies'][-1]['study']
        valid(study,it['contracts'])
        claim=next(q for q in it['contracts'] if q['id']==study['contract'])
        assessment=evaluate(study,results,claim)
        results['installation']=assessment
        totals['installation']=assessment['spatial_summary']
        totals['installation']['electrical_passed']=totals.get('passed',False)
        totals['installation']['approval']=False
        if 'release' in totals:totals['release']['manufacturing']=False
    return answer


def _electrical(it,run,previous,*,screen=None):
    if 'synthesis' in it['settings'] and previous is None and not screen:
        from .panel_candidates import select
        answer=select(it,run,_compute)
    else:
        answer=_compute(it,run,previous,screen=screen)
    if it.get('regime_log'):return answer
    if not screen and 'annunciator' in it['settings'].get('synthesis',{}).get('technology',[]):
        from .panel_annunciators import compile_options
        totals,proof,results=answer
        bank=results['annunciation_study']=compile_options(join(it),results)
        totals['annunciation_study']=dict(examined=bank['examined'],eligible=bank['eligible'],
            alternatives=len(bank['options']),applied=bank['applied'])
    if not screen and 'integral' in it['settings'].get('synthesis',{}).get('technology',[]):
        from .panel_integral import assess
        totals,proof,results=answer
        if 'accessory_options' not in results:
            from .panel_broadcast import explore
            results['accessory_options']=assess(join(it),results)
            explore(join(it),results,results['accessory_options'])
        cases=results['accessory_options']
        totals['accessory_options']=dict(examined=len(cases),direct=sum(r['possible'] for r in cases),
            distributed=sum('chosen' in r.get('broadcast',{})for r in cases),
            possible=sum(r['possible'] or r.get('broadcast',{}).get('independent',{}).get('valid',False) for r in cases),
            catalogues=sum(bool(r.get('catalogue')) for r in results.get('input_mechanisms',())))
    if not screen and answer[2].get('joins'):
        from .panel_acload import resolved
        from .panel_implication import analyse as analyse_masks
        totals,proof,results=answer
        m=resolved(join(it),results.get('ac_plan'))
        summary=results['interface_summary']
        if 'sensitivity' not in summary:
            summary['sensitivity']=analyse_masks(m,results['joins'])
        budget=it['settings'].get('synthesis',{}).get('reach_budget',0)
        if budget and 'wire_contacts' in results and 'feedback_faults' not in results:
            from .panel_feedback import compare as feedback
            summary['fault_comparison'],results['feedback_faults']=feedback(m,results,budget)
        if budget and 'wire_contacts' in results and 'rail_interruptions' not in results:
            from .panel_rail_outage import exercise
            summary['rail_interruptions'],results['rail_interruptions']=exercise(m,results,budget)
        if budget and 'common_observations' not in results:
            from .panel_common_observation import analyse as follow_indications
            if parallels:=follow_indications(m,results,budget):
                results['common_observations']=parallels
                summary['same_position']=dict(pairs=len(parallels),cases=sum(r['tested'] for r in parallels),
                    lost=sum(r['lost'] for r in parallels),mismatch=sum(r['mismatches'] for r in parallels),
                    failures=sum(len(q['faults'])for q in parallels),
                    changed_acceptance=sum(f['loss'] for q in parallels for f in q['faults']),
                    merged=False,approval=False)
        if budget and 'wire_contacts' in results and 'physical_barriers' not in results:
            from .panel_barriers import analyse as barriers
            summary['physical_barriers'],results['physical_barriers']=barriers(m,results)
        totals['interfaces_tested']=summary
        if (summary.get('fault_comparison',{}).get('mismatch') or
                summary.get('rail_interruptions',{}).get('discrepancies')):
            totals['passed']=False
            if 'release' in totals:totals['release']['manufacturing']=False
    if not screen and it.get('contracts') and answer[2].get('contract_results'):
        from .panel_retention import study as study_retention
        totals,proof,results=answer
        cases=study_retention(join(it),results,it['contracts'])
        if cases:
            results['retention_study']=cases
            totals['retention_study']=dict(trials=len(cases),unchanged=sum(x['original']==x['supply'] for x in cases),
                recovered=sorted({n for x in cases if not x['at_risk'] for n in x['recovered']}),approval=False)
    if not screen and answer[2].get('prepared_conditions'):
        answer[0]['prepared_conditions']=len(answer[2]['prepared_conditions'])
    terminals=[]
    if not screen and answer[2].get('motor_interfaces') and it.get('contracts'):
        from .panel_terminal_events import bindings,study as terminal_study
        totals,proof,results=answer
        terminals=list(bindings(join(it),results,it['contracts'],it.get('decisions',())))
        if terminals:
            rows=results['terminal_events']=terminal_study(terminals,results)
            from .panel_pole_replay import study as inertial
            from .panel_acload import resolved
            from .common import digest
            motor_model=resolved(join(it),results.get('ac_plan'))
            key=[experiment_signature(motor_model,results.get('network'),results,results),
                 digest(motor_model['scenarios']),digest([results.get(k)for k in
                    ('scenarios','wire_contacts','bodies','motor_interfaces','motor_contacts','input_mechanisms',
                     'group_usage','receivers','actions','contacts','coils','circuits','supply_map')]),
                 digest(motor_model.get('settings',{}).get('controls',{})),terminals]
            mark(run,'timing')
            records=stage(run,'pole_replay',key,lambda:inertial(motor_model,results,terminals))
            if records:
                results['pole_replay']=records
                totals['pole_replay']=[dict(signal=r['signal'],stats=r['stats'],approved=False)for r in records]
                if 'release' in totals and totals['release']['decision']=='model_only':
                    totals['release']['decision']='open'
            totals['terminal_events']=[dict(r['summary'],duty=r['duty'],ref=r['ref'],
                                            mapped=r['mapped'],missing=r['missing'])for r in rows]
            if 'release' in totals:
                totals['release']['manufacturing']=False
                if totals['release']['decision']=='model_only' and any(
                   r['missing'] or r['summary']['issues'] or r['summary']['pending'] for r in rows):
                    totals['release']['decision']='open'
    if not screen and answer[0].get('coil_capture',{}).get('failures'):
        from .panel_acload import resolved
        from .panel_capture_refine import study as study_capture,overview
        totals,proof,results=answer
        mark(run,'timing')
        hints=study_capture(resolved(join(it),results.get('ac_plan')),dict(results,_terminal_policies=terminals),
                           results['timing_couplings'],run)
        if hints:
            results['capture_choices']=hints
            totals['capture_choices']=overview(hints)
        if 'release' in totals:totals['release']['manufacturing']=False
    return answer

def _compute(it,run=None,previous=None,*,screen=None,inline=(),reuse=None,prior_pack=None,factors=None,joint=None,technology=None,preserve_cells=()):
    from .panel_regime import project
    m=project(it,join(it))
    nominal=bool(m.get('operating_scope'))
    from .panel_ir import index as index_logic
    from . import profiles
    ir=index_logic(m)
    from .panel_acload import choose as balance,resolved,verify as verify_ac
    if previous is not None and not nominal:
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
    energy_basis=[m['duties'],m['resources'],m['settings']['objectives'],m['settings']['seed'],nominal] if has_bank else []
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
    b=stage(run,'power',[list(m['duties'].items()),check['banks'],m.get('mechanisms'),m.get('resources')],lambda:power(m,banks=check['banks']))
    from .panel_banks import verify as verify_banks
    supply_paths=verify_banks(b)
    poles=check_buses(m,b)
    from .panel_flow import audit
    flow=stage(run,'topology',[list(m['duties'].items()),b,nominal],lambda:audit(m,b))
    complete=(bool(poles) if m['duties'] else bool(m['logic'])) and all(t['passed']for t in poles)and all(a['ok']==a['total'] for a in flow['summary'].values())
    complete=complete and all(t['passed'] for t in supply_paths)
    totals=dict(modules=len(m['modules']),services=len(m['duties']),automatic=len(m['logic']),poles=len(poles),passed=complete,
                banks=len(check['banks']),bank_paths=len(supply_paths),
                scope='Заданные функции распределения · дискретная проводимость',manufacturing=False,flow=flow['summary'])
    results=dict(formal_nodes=ir,preflight=check,network=b,sections=poles,tree=b['choices'],modules=m['modules'],bank_paths=supply_paths,**{k:v for k,v in flow.items()if k!='summary'})
    if m.get('pooled_guards'):
        results['pooled_guards']=m['pooled_guards']
        totals['pooled_guards']=len(m['pooled_guards'])
        totals['declared_functions']=len(m['logic'])-len(m['pooled_guards'])
    if m.get('dry_port_plan'):
        results['dry_port_plan']=m['dry_port_plan']
        totals['dry_port_plan']=len(results['dry_port_plan'])
        totals['declared_functions']=totals.get('declared_functions',len(m['logic']))-sum(
            x['derived'] for x in m['dry_port_plan'])
    if m.get('edge_seals'):
        results['edge_seals']=m['edge_seals']
        totals['edge_seals']=len(m['edge_seals'])
        totals['declared_functions']=totals.get('declared_functions',len(m['logic']))-sum(
            len(x['derived']) for x in m['edge_seals'])
    if m.get('interval_arms'):
        results['interval_arms']=m['interval_arms']
        totals['interval_arms']=len(m['interval_arms'])
        totals['declared_functions']=totals.get('declared_functions',len(m['logic']))-sum(
            1+len(x.get('permission',{})) for x in m['interval_arms'])
    if m.get('series_release'):
        results['series_release']=m['series_release']
        totals['series_release']=len(m['series_release'])
        totals['declared_functions']=totals.get('declared_functions',len(m['logic']))-len(m['series_release'])
    if m.get('mechanisms'):
        results['mechanisms']=list(m['mechanisms'].values())
        totals['mechanisms']=dict(count=len(m['mechanisms']),declared_only=True,
            selected=[q['card'] for q in m['mechanisms'].values()])
    from .panel_isolation import analyse as disconnect
    cuts=stage(run,'disconnect',[list(m['duties'].items()),b,nominal],lambda:disconnect(m,b))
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
    ctrl=pack={}
    if nominal and not m['logic'] and not screen:
        from .panel_operating import rated
        return rated(it,m,b,ctrl,pack,run,results,totals,proof)
    if screen and not m['logic']:
        from .panel_diagnosis import screening
        return screening(m,{},b,{},pickups,totals,screen)
    if m['logic']:
        from .panel_control import control,constraints
        mark(run,'formulas')
        with (run.reading() if run else nullcontext()):
            ctrl=control(m,run)
            # The universal check admits inputs and memories outside a selected service profile.
            properties=[] if nominal else stage(run,'static',[m['order'],m['logic'],m['inputs'],m['properties']],
                                                 lambda:constraints(m,ctrl))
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
                pack=lower(m,b,ctrl,run,inline=inline,reuse=reuse,factors=factors,technology=technology,prior=prior_pack,
                           preserve_cells=preserve_cells)
            from .panel_hardware import realize
            realize(m,b,pack,ctrl,joint=joint)
            totals['passed']=bool(totals['passed'] and not pack['allocation']['unmatched']
                                  and all(a['passed'] is True for a in pack['rail_choices']+pack['separation']))
            totals['contact_window']=pack['contact_window']
            if 'timer_wiring' in pack:
                io=totals['timer_wiring']=pack['timer_wiring']['summary']
                if (not io['isolated'] or io['unresolved_output'] or io['missing_pin'] or io['thresholds'].get('below')
                        or io['thresholds'].get('above') or io['thresholds'].get('reference')
                        or io['thresholds'].get('unknown') or io['release_guard_required']):
                    totals['passed']=False
            if pack.get('timer_switching'):
                switches=pack['timer_switching']
                totals['timer_switching']=dict(outputs=len(switches),
                    direct=len(pack.get('integrated_timers',{})),
                    below=sum(t['meets_nominal'] is False for t in switches),
                    unknown=sum(t['meets_nominal'] is None for t in switches),approval=False)
                # Nominal current cannot establish turn-on or reset behaviour.
                if totals['timer_switching']['direct']:totals['passed']=False
            if pack.get('phase_monitors'):
                from .panel_synchronism import outputs as phase_summary
                totals['synchronism']=results['phase_equipment']=phase_summary(m,pack)
                totals['passed']=False
            if pack.get('factory_outputs'):
                ports=pack['factory_outputs']
                totals['factory_outputs']=dict(occupied=len(ports),confirmed=0,
                      branches=sum(len(x['transfer']) for x in ports),approval=False)
                totals['passed']=False
            if technology:
                totals['technology']=dict(passes=list(technology),rail_gates=len(pack['rail_proofs']),
                    instruments=len(pack['instruments']),proposals=sorted(pack['instruments']),
                    source_changes=len(pack['predicate_sources']))
                if pack.get('diverse_release'):
                    from .panel_dual_reset import replay
                    pack['release_faults']=replay(m,prior_pack,{**ctrl,**pack})
                    totals['technology']['release_groups']=len(pack['diverse_release'])
                    totals['passed']=False
                if pack.get('side_indication'):
                    from .panel_indication import width
                    aux=list(pack['side_indication'].values())
                    totals['technology'].update(passive_auxiliaries=len(aux),side_mm=width(pack),
                        aligned=sum(x['trials']['normal'] for x in aux),
                        divergent=sum(len(x['trials']['counterexamples']) for x in aux))
                    totals['passed']=False
                if pack.get('distribution') or pack['predicate_sources'] or any(not x['physical_confirmed'] for x in pack['instruments'].values()):
                    totals['passed']=False
            totals['passed']=bool(totals['passed'] and not totals['contact_window']['rejected'])
            totals['controls']=pack['control_summary']
            totals['passed']=bool(totals['passed'] and not totals['controls']['missing'])
            from .panel_supply import evaluate as probe_power
            pack.update(stage(run,'supply_loss' if not nominal else 'supply_nominal',[m['duties'],b,pack['supply_map'],sorted(n for n,v in m['inputs'].items()if v['kind']=='supply')],
                              lambda:probe_power(m,b,pack['supply_map'])))
            totals['supply']=pack['source_analysis']
            totals['contact_limits']=dict((k,v) for k,v in pack['hardware_status'].items() if k!='missing')
            totals['passed']=bool(totals['passed'] and not pack['hardware_status']['overdrawn'])
            totals['cells']=pack['cell_summary']
            totals['passed']=bool(totals['passed'] and totals['cells']['passed'] and not totals['cells']['restricted_missing'])
            from .panel_replay import observed,Watch
            ctrl['_watch']=Watch(m)
            from .panel_wired import Compiled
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
        if nominal:
            from .panel_operating import rated
            if run:run.close()
            if '_watch' in ctrl:
                results.update(observed(m,pack,ctrl['_watch']))
                totals['conduction']=results['conduction']
                totals['passed']=bool(totals['passed'] and not results['conduction']['violations'])
            _verify_contacts(m,ctrl,pack,run,inline,prior_pack,factors,results,totals)
            return rated(it,m,b,ctrl,pack,run,results,totals,proof)
        from .panel_events import timed_properties
        from .panel_observations import evidence as measurement_evidence
        results['measurement_quality']=measurement_evidence(m,results)
        if any('instrument' in q for q in m['inputs'].values()):
            from .panel_insulation import evaluate as instrument_study
            inputs=results['instrument_comparison']=instrument_study(m,results)
            from .panel_meter_feed import report as meter_feed
            powers=results['monitor_power']=meter_feed(m,results)
            totals['monitor_power']=dict(assigned=len(powers),tested=sum(len(p['cases'])for p in powers),
                blind=sum(p['blind']for p in powers),inconsistent=sum(len(p['inconsistent_health'])for p in powers),
                confirmed=False)
            rows=[c for obs in inputs for c in obs['options']]
            totals['instrument_comparison']=dict(systems=len(inputs),compared=len(rows),
                exact_separation=sum(c['split']['possible'] is True for c in rows),
                shared=sum(c['assigned'] for c in rows),
                direct_candidates=sum(c['voltage_ok'] and not c['shortfall'] and c['in_range']
                                      and c['line_compatible'] for c in rows),
                approval=False)
            # A hypothesis is never silently promoted by an ideal comparator.
            totals['passed']=False
        timed=timed_properties(m,results)
        results['properties'].extend(timed)
        results['responses']=[dict(property=q['id'],**u) for q in timed for u in q['observations']]
        totals.update(properties=len(results['properties']),invalid=sum(not x['passed'] for x in results['properties']),
                      incomplete_properties=sum(not x.get('observed',True) for x in results['properties']),
                      analog_uncertain=sum(x['uncertain']for x in results['measurements']))
        totals['passed']=bool(totals['passed'] and not totals['invalid'])
        if '_compiled' in ctrl:
            from .panel_release_feed import audit as trace_releases
            if checks:=trace_releases(m,results):
                results['release_feeds']=checks
                totals['release_feeds']=dict(branches=len(checks),tests=sum(len(t['tests']) for t in checks),
                    failures=sum(not c['passed'] for t in checks for c in t['tests']),
                    pending=[t['signal'] for t in checks if not t['consistent']],approval=False)
                if totals['release_feeds']['pending']:totals['passed']=False
                from .panel_release_outage import compare as compare_release
                if detail:=compare_release(m,results,checks):
                    results['release_outages']=detail
                    traces=[x for q in detail for x in q['scripted']]
                    field=[x for q in detail for c in q['field'] for x in c['tests']]
                    totals['release_outages']=dict(scripted=len(traces),coupled=len(field),
                        changed=sorted({x['id']for x in traces if x['original']!=x['outage']}),
                        coupled_match=sum(x['match'] and x['equivalent'] for x in field),
                        approval=False)
            if results.get('phase_monitors'):
                from .panel_synchronism import trace as trace_angles
                phase_detail=results['phase_motion']=trace_angles(m,results)
                events=[row for q in phase_detail for row in q['events']]
                totals['synchronism']=dict(totals['synchronism'],closures=len(events),
                    maintained=sum(p['maintained']for p in events),phasors_confirmed=False)
            from .panel_release_motion import probe as check_releases
            if releases:=check_releases(m,results):
                results['release_motion']=releases
                scans=[x for q in releases for x in q['traces']]
                totals['release_motion']=dict(matched=sum(q['same_supply'] for q in releases),
                     unconfirmed=[q['signal'] for q in releases if q['verified_open_ms'] is None],
                     references=len(scans),changed=sum(t['reference']['matched']!=t['first_step']['matched']for t in scans),
                     no_backup=sum(t['failure']['open_at'] is None for t in scans),
                     order_risk=[t['id'] for t in scans if t['reference']['event_check'] is True
                                 and t['first_step']['event_check'] is False],approval=False)
            from .panel_demand import attach as attach_demand
            attach_demand(m,results,totals)
            from .panel_lights import study as pilot_study
            if indicators:=pilot_study(m,results):
                results.update(indicators)
                options=indicators['pilot_options']
                grouped=indicators['pilot_branches']
                totals['pilot_lights']=dict(lamps=sum(o['count'] for o in options),supplies=len(options),
                    cases=sum(p.get('total',0)for p in grouped),matched=sum(p.get('matched',0)for p in grouped),
                    stable_errors=[o['supply']for o in options if o['consistent'] is False],
                    open_groups=[p['group']for p in grouped if not p['eligible']],
                    open_outputs=sum(len(p.get('missing_receiver',[]))for p in grouped),
                    branch_faults=sum(p.get('fault_trials',0)for p in grouped),
                    pole_faults=sum(p.get('mechanical_trials',0)for p in grouped),approval=False)
                lights=totals['pilot_lights']
                if lights['stable_errors'] or lights['matched']!=lights['cases']:totals['passed']=False
            from .panel_faults import exposed
            mark(run,'shared_failures')
            results.update(stage(run,'shared_failures',[ctrl.get('_basis'),pack['wire_contacts'],pack['repeaters'],
                                 pack['shared_owners'],pack.get('motor_contacts'),pack.get('motor_interfaces'),
                                 m['scenarios'],m['settings']['passes'],
                                 m['settings'].get('fault_budget',m['settings']['budget'])],
                                 lambda:exposed(m,results)))
            totals['failure_probe']={k:t for k,t in results['failure_coverage'].items() if k not in ('deferred','no_witness')}
        totals.update(scenarios=len(results['scenarios']),checks=len(results['states']),invalid_scenarios=sum(not d['passed']for d in results['scenarios']))
        totals['passed']=bool(totals['passed'] and not totals['invalid_scenarios'])
        adapter=profiles.plant(m)
        mark(run,'coupled')
        with (run.reading() if run else nullcontext()):
            coupled=adapter.experiments(m,b,ctrl,run,pack.get('supply_map',{}),pickups) if adapter else {}
        if run:run.close()
        if coupled:
            results.update(coupled);totals['rig']=coupled['bench_stats']
            totals['passed']=bool(totals['passed'] and all(q['passed'] for q in coupled['bench']))
    mark(run,'balance')
    energy=stage(run,'balance',[list(m['duties'].items()),m['measures'],list(m['modes'].items()),b],
                 lambda:profiles.electrical(m,b)) if profiles.selected(m)['energy'] else {}
    if energy:
        results.update(energy)
        totals['profiles']=energy['loading']
        totals['overload']=sum(x['over']for x in energy['loading']if x['base'])
        from .profiles.transfer.dispatch import evaluate
        if m['logic']and '_watch'in ctrl:ctrl['_watch'].label='Лимит ЗУ'
        results.update(evaluate(m,b,ctrl if m['logic'] else {},energy))
        if 'dispatch_check'in results:
            totals['dispatch']=results['dispatch_check']
            totals['passed']=bool(totals['passed'] and not totals['dispatch']['failed']and all(t['passed']for t in results['dispatch_permit']))
    if energy and 'STORE_DESIGN' not in m['measures']:
        from .profiles.transfer.energy import Power
        from .panel_grid_review import spot_checks
        results['scalar_checks']=spot_checks(Power(m,b),energy,results.get('dispatch'))
    if m['logic'] and '_watch'in ctrl:
        results.update(observed(m,pack,ctrl['_watch']))
        totals['conduction']=results['conduction']
        totals['passed']=bool(totals['passed'] and not results['conduction']['violations'])
    mark(run,'protection')
    results.update(profiles.constraints(m,b,results))
    from .panel_protection import evaluate as protections
    results.update(protections(m,b,results))
    totals['protection']=results['protection_scope']
    from .panel_grading import study as study_trips
    grade=study_trips(m,b,results['adjacent_protections'])
    if grade:
        results['trip_study']=grade
        totals['trip_study']=dict(compared=len(grade['pairs']),unmodelled=grade['unmodelled'],
            disputed=sum(x['disputed']for x in grade['plates']),invalid=len(grade['unsupported']),
            shift=(grade['schedule'] or {}).get('current_ms'),approval=False)
        if grade['unsupported']:totals['passed']=False
    from .panel_mcb import study as mcb_study
    if profile:=mcb_study(b,results['adjacent_protections'],grade):
        results['magnetic_study']=profile
        checks=profile['checks']
        from .panel_cascade_search import design
        if option:=design(profile):
            results['magnetic_search']=option
            act=option.get('solution') or {}
            totals['magnetic_search']=dict(state=option['status'],options=option.get('domain'),
                changes=len(act.get('changes',())),clearance_a=act.get('minimum_a'),approval=False,applied=False)
        totals['magnetic_study']=dict(compared=len(checks),provisional=sum(p['provisional']for p in checks),
            unsupported=len(profile['unsupported']),touching=sum(p['gap_a']<=0 for p in checks),
            possible_inversion=sum(bool(p['overlap_a'])for p in checks),approval=False)
    if totals['protection']['table_failed']:totals['passed']=False
    totals['passed']=bool(totals['passed'] and all(
        x['passed'] is True for x in results['time_bands']+results['ct_circuits'] if 'test'in x or 'matched'in x))
    if 'induction'in results:
        totals['sequence_invariants']=len(results['induction'])
        totals['passed']=bool(totals['passed'] and all(i['passed']for i in results['induction']+results['pulse_boundary']+results['earth']+results['insulated']))
    if 'induction'in results and 'conduction'in results:
        from .profiles.transfer.reserve import reserve
        tuned=reserve(m,b,results,ctrl)
        results.update(tuned)
        if 'battery_selection'in tuned:
            totals['reserve']=tuned['battery_selection']
            totals['passed']=bool(totals['passed'] and totals['reserve']['passed'])
            if 'loaded_grading'in tuned:
                g=tuned['loaded_grading']
                totals['loaded_grading']={k:g[k] for k in ('base_points','unresolved','nonpositive','schedule','approval')}
            if 'sized_summary'in tuned:
                totals['revised_profiles']=tuned['sized_summary']
                totals['passed']=bool(totals['passed'] and tuned['sized_dispatch_check']['failed']==0)
    _verify_contacts(m,ctrl,pack,run,inline,prior_pack,factors,results,totals)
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
        from .profiles.transfer.audit import perform
        proof=perform(m,results);cov=results['coverage'];totals['coverage']=cov
        totals['passed']=bool(totals['passed']and not any(cov[k]for k in ('raised','unmatched','unused_inputs'))and cov['total']==cov['formal']and cov['inputs']==cov['input_exercised'])
        totals['scope']='Модель щита. Успех тестов означает совпадение с критерием, включая известные отказы.'
    results.update(profiles.measurements(m,results))
    if m['logic']:
        from .panel_windows import event_windows,tandem
        results.update(event_windows(m,results))
        from .panel_bounds import bounds
        results.update(bounds(m,results))
        if 'interval_scope'in results:totals['interval_scope']=results['interval_scope']
        if results.get('motor_interfaces'):
            from .panel_motor_io import traces as motor_traces
            lines=results['motor_interfaces']
            captures=results['motor_terminals']=motor_traces(results)
            totals['motor_terminals']=dict(count=len(lines),
                routed=sum(bool(v.get('routed'))for v in lines),
                combinations=sum(len(v.get('tests',()))for v in lines),
                tested=sum(v['tested']for v in captures),
                different=sum(len(v['mismatches'])for v in captures),
                approvals=0,approval=False)
            from .panel_motor_windows import study as terminal_windows
            results['motor_windows']=terminal_windows(results)
            # A terminal assignment alone is not proof of the actuator.
            totals['passed']=False
        trials=results['timing_couplings']=tandem(m,results,ctrl,it.get('contracts',()))
        from .panel_capture import summarize as summarize_capture
        if capture:=summarize_capture(trials):
            totals['coil_capture']=capture
            if capture['failures']:totals['passed']=False
        from .panel_order_windows import report as order_report
        order=order_report(trials)
        if order:
            totals['order_windows']=order['summary']
            results['order_windows']=order
            if order['summary']['failed']:totals['passed']=False
        from .panel_clock_replay import summary as timed_response
        if timing:=timed_response(trials):
            totals['device_response']=timing
            if timing['same_time']<timing['experiments']:totals['passed']=False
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
def _verify_contacts(m,ctrl,pack,run,inline,prior_pack,factors,results,totals):
    from .panel_wired import conductor_check
    from .common import ensure
    if m['logic'] and '_compiled'in ctrl:
        results.update(conductor_check(m,pack,ctrl['_watch'],ctrl['_compiled']))
        if pack.get('protocol_outputs'):
            from .panel_channels import observe
            audits=results['protocol_checks']=observe(pack['protocol_outputs'],ctrl['_watch'])
            unresolved=sorted(k for k,v in pack['protocol_outputs'].items() if not v['transmission_verified'])
            totals['telemetry']=dict(signals=len(audits),observed=sum(c['passed'] for c in audits),
                                     missing_registers=unresolved,accepted=False)
            if unresolved or not all(c['passed'] for c in audits):totals['passed']=False
        totals['wiring']=results['global_contacts']
        totals['passed']=bool(totals['passed'] and totals['wiring']['passed'])
        if 'memory_scope' in results:
            totals['memory_history']=results['memory_scope']
            if totals['memory_history']['errors']:totals['passed']=False
        from .panel_inline import trace as terms,summary as term_summary
        with (run.reading() if run else nullcontext()):
            results['inline_terms']=terms(m,pack,run)
        totals['inline_terms']=term_summary(results['inline_terms'])
        if prior_pack is not None:
            from .panel_equivalence import compare,certificates
            change=results['wire_equivalence']=compare(m,prior_pack,pack,inline,factors or {})
            evidence=results['compiled_predicates']=certificates(change,results['inline_terms'],pack)
            ensure(change['passed'] and set(evidence)==set(inline),'Потеря электрической реализации функции')
        from .panel_embedded import review as examine_embedded
        mapped=results['passive_map']=examine_embedded(m,results)
        totals['inline_terms']['fully_traced']=sum(item['complete'] for item in mapped.values())
        totals['physical']['unassigned']=[c['signal']for c in pack['circuits']if c.get('supply_unassigned')]
        if totals['physical']['unassigned']:
            from .panel_feeds import diagnose
            results.update(diagnose(m,results))
            totals['feed_review']=results['feed_review']
        if totals['inline_terms']['states'].get('mismatch'):
            totals['passed']=False

def finish(it,m,results,totals,proof):
    from .panel_contracts import evaluate_all
    from .panel_trace import observations,coverage
    from .profiles import delivery_paths as transfer_events,describe as describe_profiles
    results['applications']=describe_profiles(m)
    if any(q.get('observe') in ('work_separated','cold_separated') for q in m['inputs'].values()):
        from .panel_group_contacts import assemble as group_study,interlock_pairs,summary as group_counts
        offers=group_study(m,results)
        if offers:
            locks=interlock_pairs(offers,results['network'])
            results['switch_groups']=dict(groups=offers,locks=locks,applied=False)
            totals['switch_groups']=dict(**group_counts(offers),locks=len(locks))
    if results.get('selector_units'):
        from .panel_selectors import audit as inspect_selectors
        examined=results['selector_witness']=inspect_selectors(results)
        totals['selectors']=dict(units=len(examined),bound=sum(x['connected'] for x in examined),approved=False)
        if not all(x['connected'] for x in examined):totals['passed']=False
    if any(q.get('kind') in ('derived','telemetry') for q in m['inputs'].values()):
        from .panel_ingress import propose as try_inputs
        io=try_inputs(m,results)
        if io:
            results['data_coupling']=io
            trial=io['tests']
            totals['data_coupling']=dict(sources=len(io['sources']),addressed=sum(v['address'] is not None for v in io['sources']),
                channels=len(io['programs']),gates=io['interfaces'],direct=io['direct'],selected=io['selected'],
                compared=trial.get('comparisons',0),different=trial.get('different'),stale=trial.get('replay_unsafe'),
                after_expiry=trial.get('after_expiry'),false_stamp=trial.get('untrusted_time'),approval=False)
    from .panel_contact_ledger import inspect as apparatus
    results.update(apparatus(m,results))
    from .panel_ratings import attach
    ratings=attach(it,m,results) if 'apparatus_counts' in results else {}
    if ratings.get('conflict') or ratings.get('disproved'):totals['passed']=False
    if 'apparatus_counts' in results:totals['apparatus']=results['apparatus_counts']
    results['transfer_paths']=transfer_events(m,results)
    checks=results['contract_results']=evaluate_all(it,m,results)
    from .panel_source_cut import evaluate as power_limit
    cuts=power_limit(m,results,checks)
    if cuts:
        results['feed_limits']=cuts
        totals['feed_limits']=dict(cases=len(cuts),constraints=sum(len(x['targets'])for x in cuts),
            impossible=sum(x['impossible']for x in cuts),approval=False)
    if any(v.get('kind')=='common_source' and v.get('passed') is False for v in checks):
        from .panel_alias import resolve as alias_replays
        from .panel_supervised import proposals as loop_options
        alias=results['input_aliases']=alias_replays(m,results)
        cases=results['line_receivers']=loop_options(m,results,alias)
        totals['input_aliases']=dict(experiments=len(alias),equal=sum(a['counterexample']for a in alias),
              monitored=len(cases),approval=False)
    from .panel_clock_windows import observations as clock_windows
    windows=clock_windows(m,results)
    if windows:
        results['clock_windows']=windows
        totals['clock_windows']=dict(count=len(windows),outside=[r['signal'] for r in windows if r['fits'] is False],
            missing=[r['signal'] for r in windows if r['fits'] is None],approval=False)
    from .panel_rescue import propose as rescue_options
    rescue=rescue_options(m,results,checks)
    if rescue:
        results['timed_proposals']=rescue
        totals['timed_proposals']=dict(count=len(rescue),retained=sum(t['applied'] for t in rescue),
            proposed=sum(t['experiment'] is not None for t in rescue),approval=False)
        from .panel_reserve_witness import reserve as witness
        separation=witness(it,m,results)
        if separation:
            results['reserve_witness']=separation
            totals['reserve_witness']=dict(cases=len(separation),detected=sum(q['detected'] for q in separation),
                early=sum(r['early']['observed'] for r in separation),missing=sum(r['absent']['observed'] for r in separation),
                direct_expectation=False,approval=False)
            from .panel_reserve_corners import assess as corner_assessment
            corners=corner_assessment(m,results)
            if corners:
                results['reserve_corners']=corners
                totals['reserve_corners']=dict(options=len(corners),response_matches=sum(bool(x['covered'] and
                    x['deadline_met'] and x['bench_passed'] and x['indication'] and x['separation'])
                    for x in corners),point_conflicts=sum(len(z.get('conflicts',())) for x in corners
                    for z in (x,x.get('primary_setting',{}))),approval=False)
    from .panel_ports import collect as port_status
    results.update(port_status(m,results,checks))
    totals['ports']=results['port_counts']
    if results['port_banks']:
        from .panel_port_design import project as plan_channels
        plans=results['channel_plans']=plan_channels(m,results['port_banks'],results['port_profiles'])
        totals['channel_plans']=dict(banks=len(plans),additional=sum(p['extra'] for p in plans),
                                     changed=sum(p['changed'] for p in plans),applied=False)
    if totals['ports']['collisions']:totals['passed']=False
    from .panel_field_evidence import review as examine_installation
    results.update(examine_installation(m,results,checks))
    totals['field_evidence']=results['field_counts']
    from .panel_resilience import review as examine_power
    results.update(examine_power(m,results,checks))
    totals['power_envelope']=results['power_envelope']
    if results.get('reserve_options'):
        from .panel_buffers import examine as reserve_paths
        bridge=reserve_paths(it,m,results,checks)
        if bridge:
            results['buffer_paths']=bridge
            totals['buffer_paths']=bridge['summary']
            from .panel_bank_margin import analyse as size_charge
            bank_margin=size_charge(m,results,it.get('contracts',()))
            if bank_margin:
                results['bank_margin']=bank_margin
                totals['bank_margin']=bank_margin['summary']
        from .panel_storage_window import examine as analyse_storage
        envelope=analyse_storage(it,m,results)
        if envelope:
            results['storage_window']=envelope
            totals['storage_window']=dict(peak_w=envelope['peak_w'],hold_w=envelope['hold_w'],
                cases=len(envelope['cycles']),traces=len(envelope['traces']),qualified=False)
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
    from .panel_requests import compile_targets
    transfer=compile_targets(m,results,it.get('contracts',[]))
    if transfer:
        results['setpoint_transfer']=transfer
        totals['setpoint_transfer']=transfer['summary']
        if not transfer['summary']['complete']:
            totals['passed']=False
            totals['release'].update(model_tests_passed=False,decision='failed')
        elif transfer['summary']['magnitude_required'] and not transfer['summary']['receiver_confirmed']:
            totals['release']['manufacturing']=False
            if totals['release']['decision']=='model_only':totals['release']['decision']='open'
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
    if totals.get('release_motion',{}).get('unconfirmed') and totals['release']['decision']=='model_only':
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
    if results.get('loaded_grading'):
        from .panel_pickup_search import solve as review_pickups
        offers=review_pickups(results)
        if offers:
            results['pickup_search']=offers
            totals['pickup_search']=offers['summary']
            from .panel_release_dials import proposals
            results['dial_proposals']=proposals(results)
    if results.get('circuits') and 'wire_contacts' in results and 'coils' in results:
        from .panel_transfer_proof import prove as prove_transfer
        comparison=results['transfer_proof']=prove_transfer(m,results)
        p=totals['transfer_proof']=comparison['summary']
        if p['mismatched']:
            totals['passed']=False
            totals['release'].update(model_tests_passed=False,decision='failed',manufacturing=False)
        elif p['unknown'] or p['contained']<p['raw_gaps']:
            totals['release']['manufacturing']=False
            if totals['release']['decision']=='model_only':totals['release']['decision']='open'
    from .panel_residual import synthesize as residual_topology
    monitors=residual_topology(results)
    if monitors:
        results['residual_sensing']=monitors
        totals['residual_sensing']=monitors['summary']
        totals['release']['manufacturing']=False
        if monitors['summary']['invalid']:
            totals['passed']=False
            totals['release'].update(model_tests_passed=False,decision='failed')
        elif totals['release']['decision']=='model_only':totals['release']['decision']='open'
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
    if results.get('functions'):
        from .panel_basis import summarize as basis_summary
        results['basis_queue'],totals['basis_queue']=basis_summary(it,results,proof)
    from .panel_authority import summary as authority_summary
    results['authority']=authority_summary(it)
    totals['authority']={k:results['authority'][k] for k in ('mode','frozen_from','basis_digest','pending','sealed','approval')}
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
