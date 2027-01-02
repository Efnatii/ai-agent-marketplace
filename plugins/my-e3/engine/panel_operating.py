"""Normal service only. Never inject a failure or carry a previous verdict."""
from copy import deepcopy
from .common import ensure
from .panel_jobs import mark,stage


def currents(m,b):
    if not {'AC_LINE','AIR_LOAD','BUFFER','UPS_UNIT','LOAD_NAMES'}<=m['measures'].keys():return {}
    from .profiles.transfer.energy import Power
    import numpy as np
    power=Power(m,b)
    ensure(all((power.grids,power.hvac,power.rate,power.profiles)) and any(z.ONE==0 for z in power.rate),
           'Нужны питание, рабочие нагрузки, климат и исходная точка без заряда')
    ensure(all(c.A and c.B and not c.TRANSFER for c in power.grids),'В расчёт попала потеря ввода')
    result=power.summary(rated=True)
    # Recompute by the single-point assembly. This checks row alignment, phases
    # and charge scaling but is not a second physical load model.
    errors=[]
    peak_error=0.
    for i,(f,h) in enumerate(power.hvac):
        for j,(c,r,z) in enumerate(power.spec):
            pos=i*len(power.spec)+j
            row=result['electrical'][pos]
            a=np.maximum.reduce([np.linalg.norm(power.single(1.,f,h,c,r,z.ONE*2,w),axis=-1)
                                 for w in (0.,.5,1.)])
            err=float(np.max(np.abs(a-np.array(row['phases']))))
            peak_error=max(peak_error,err)
            lim=np.array([[u]*3+[n] for u,n in zip(power.limits,power.nlim)])
            within=bool((a<=lim+1.e-8).all())
            ensure(np.isfinite(a).all() and np.isfinite(lim).all(),'Расчёт тока не определён')
            if err>.000051 or within!=row['passed']:errors.append(pos)
    result['rated_power']=dict(voltage_v=power.p.V,line_v=power.p.VL,frequency_hz=power.p.F,
        points=len(result['electrical']),independent_assembly=True,errors=errors,
        max_rounding_a=round(peak_error,8),current_division=[0.,1.],sources_operating=True,
        emission_verified=False)
    return result


def applies(c,m):
    """Only structural statements and whole selected observations retain their ID."""
    kind=c['kind']
    if 'case' in c and c['case'] not in m['operating_scope']['whole']:return False
    if 'cases' in c and not set(c['cases'])<=set(m['operating_scope']['whole']):return False
    if kind=='supply_state':return c['profile']=='normal'
    if kind=='function_trace':return c.get('aspect') in ('wiring','revision','mandatory','initial','trace')
    return kind in {'scenario','observation','contacts','pe_route','phase','no_passives',
                    'input_terminals','usage','port_profile','mount_span','ownership','area',
                    'local_residual','feed_origin','feed_load','boundary','tie_settings','pickup','transformer_burden'}


def retain(it,d,t):
    if not it.get('dial_log'):return
    from .panel_breaker import timing_label
    last=it['dial_log'][-1]['option']
    gear={q['id']:q for q in d['network']['devices']}
    selected=[]
    for x in last['changes']:
        dev=gear.get(x['id'],{})
        value=x['next']
        actual=dev.get('settings')
        selected.append(dict(id=x['id'],label=x['label'],actual=actual,expected=value,
                     before=x['previous'],delay=dev.get('delay'),emitted=dev.get('candidate')==x['article'] and
                     dev.get('delay')==timing_label(value) and
                     actual==value and dev.get('trip')==value['trip_a'] and dev.get('neutral')==value['neutral_a']))
    checked={q['id'] for q in selected}
    carried=[]
    for tag,dev in gear.items():
        cfg=dev.get('settings') or {}
        if tag not in checked and 'tr_s'in cfg:
            carried.append(dict(id=tag,label=dev.get('label',tag),actual=cfg,expected=cfg,
                before=cfg,delay=dev.get('delay'),emitted=(dev.get('delay')==timing_label(cfg)
                and dev.get('trip')==cfg.get('trip_a') and dev.get('neutral')==cfg.get('neutral_a'))))
    d['dial_check']=dict(stamp=last['stamp'],settings=selected,retained=carried,
                         emitted=all(q['emitted'] for q in selected+carried),
                         comparison=None,approval=False,points=[],loads=[],nominal_only=True)
    t['dial_check']=dict(changed=len(selected),emitted=d['dial_check']['emitted'],grading=None,approval=False)
    if not t['dial_check']['emitted']:t['passed']=False


def rated(it,m,b,ctrl,pack,run,d,t,proof):
    from .panel_contracts import evaluate_all
    from .panel_trace import observations,coverage
    from .panel_contact_ledger import inspect as ledger
    from .panel_source import source_status
    from .panel_outcome import outcome
    from .panel_search import tree
    from .panel_economy import economics,constraints
    from .panel_authority import summary
    from .panel_boundary import inspect
    from .panel_records import summarize
    from .panel_topology import build
    from .panel_progress import progress
    from .profiles import describe
    start=deepcopy(m['operating_scope'])
    d['applications']=describe(m)
    d['operating_scope']=start
    mark(run,'balance')
    loads=stage(run,'rated_balance',[list(m['duties'].items()),m['measures'],list(m['modes'].items()),b],
                lambda:currents(m,b))
    if loads:
        d.update(loads)
        t['profiles']=loads['loading']
        t['rated_power']=loads['rated_power']
        t['overload']=sum(not a['passed'] for a in d['electrical'] if a['allowed'])
        t['passed']=bool(t['passed'] and not t['overload'] and not t['rated_power']['errors'])
    elif 'AC_LINE' in m['measures']:t['passed']=False
    # The installed CT burden is a nominal load even when protection
    # coordination and non-normal combinations are outside the selected scope.
    from .panel_service_ct import rated as current_measurements
    if metered:=current_measurements(m,b,d):
        d['ct_circuits']=metered['rows']
        t['service_ct']=metered['summary']
        if t['service_ct']['outside']:t['passed']=False
    retain(it,d,t)
    t.update(scenarios=len(d.get('scenarios',[])),checks=len(d.get('states',[])),
             invalid_scenarios=sum(not x['passed'] for x in d.get('scenarios',[])))
    if t['invalid_scenarios']:t['passed']=False
    ensure({x['id'] for x in d.get('scenarios',[])}==set(start['sequences']),'Изменился набор штатных опытов')
    if m.get('properties'):
        from .panel_service_conditions import observe
        d['service_conditions']=observe(m,d)
        t['service_conditions']=seen=d['service_conditions']['summary']
        start['outside_properties']=[row['id'] for row in d['service_conditions']['rows']
                                     if row['status']=='outside']
        if seen['unresolved'] or seen['mismatch']:t['passed']=False
    mark(run,'interfaces')
    if m['logic']:
        from .panel_links import indexes
        from .panel_checks import memory
        from .panel_windows import event_windows
        from .panel_timers import inputs as timer_inputs
        d.update(indexes(m,d))
        d.update(memory(m,d))
        d.update(event_windows(m,d))
        d.update(timer_inputs(m,d))
        t['interfaces_tested']=d['interface_summary']
        t['command_windows']=dict(signals=len(d['command_limits']),observations=len(d['command_windows']),
            outside=sum(x['status']=='outside' for x in d['command_windows']),
            without_envelope=sum(x['low'] is None for x in d['command_limits']),pairs=0,at_risk=0)
    if m['logic']:
        from .panel_demand import attach as attach_demand
        from .panel_release_motion import bindings
        if feeds:=bindings(m,d):
            d['service_release']=feeds
            t['service_release']=dict(targets=len(feeds),matched=sum(z['same_supply'] for z in feeds),
                                      discrepancy=[z['signal'] for z in feeds if not z['same_supply']],approval=False)
        attach_demand(m,d,t)
    d.update(inspect(m,d))
    t['boundary']=d['boundary_status']
    from .panel_dry_ports import inspect as inspect_outputs
    local=inspect_outputs(m,d)
    if local['rows']:
        d['service_pairs']=local
        t['service_pairs']=local['summary']
        if local['summary']['open']:t['passed']=False
    if m.get('service_load'):
        from .panel_service_load import couple
        q=d['service_load']=couple(m,d)
        t['service_load']=q['summary']
        if q['summary']['matched'] is not True:t['passed']=False
    if m.get('service_readings'):
        from .panel_service_readings import collect as instrument_levels
        d['service_readings']=observation=instrument_levels(m,d)
        notice=t['service_readings']=observation['summary']
        if notice['consistent']!=notice['count'] or notice['differences'] or notice['pending']:t['passed']=False
    if m.get('service_messages'):
        from .panel_service_messages import analyse as messages
        d['service_messages']=traffic=messages(m,d)
        t['service_messages']=notice=traffic['summary']
        if notice['matched']!=notice['outputs'] or notice['delivered']!=notice['outputs']:t['passed']=False
    if d.get('wire_contacts') and d.get('circuits'):
        from .panel_ingress import propose as try_inputs
        ingress=try_inputs(m,d)
        if ingress:
            ensure(ingress.get('nominal'),'Режим сопоставления данных изменился')
            d['data_coupling']=ingress
            facts=ingress['tests']
            activation=ingress.get('activation') or {}
            t['data_coupling']=dict(sources=len(ingress['sources']),channels=len(ingress['programs']),
                selected=ingress['selected'],replaced=ingress['replaced'],uncovered=ingress['uncovered'],
                from_port=sum(z['status']=='interface' for z in ingress['sources']),
                addressed=sum(z['address'] is not None for z in ingress['sources']),
                compared=facts.get('comparisons',0),different=facts.get('different'),
                charge_compared=activation.get('comparisons',0),charge_different=activation.get('different'),
                toggling=sum(len(s)==2 for s in activation.get('observed',{}).values()),approval=False)
    d.update(ledger(m,d))
    if 'apparatus_counts' in d:
        from .panel_ratings import attach
        status=attach(it,m,d)
        t['apparatus']=d['apparatus_counts']
        if status.get('conflict') or status.get('disproved'):t['passed']=False
    if d.get('circuits') and 'wire_contacts' in d and 'coils' in d:
        from .panel_transfer_proof import prove
        d['transfer_proof']=prove(m,d)
        t['transfer_proof']=q=d['transfer_proof']['summary']
        if (q['mismatched'] or q['unknown'] or q['embedded_verified']<q['deferred']
                or q['closed']<q['matched'] or q['contained']<q['raw_gaps']):t['passed']=False
    if m['logic'] and d.get('scenarios') and d.get('frame_signals'):
        from .panel_service_trace import analyse
        d['service_trace']=analyse(it,m,d)
        t['service_trace']=progress_trace=d['service_trace']['summary']
        if not progress_trace['trace_complete']:t['passed']=False
        if d.get('coils') and d.get('bodies') and all(k in d for k in ('contacts','actions','receivers','wire_contacts','motor_interfaces')):
            from .panel_service_motion import replay
            d['service_motion']=replay(m,d)
            t['service_motion']=motion=d['service_motion']['summary']
            from .panel_service_drive import analyse as drive_window
            if receiver:=drive_window(d):
                d['service_drive']=receiver
                t['service_drive']=dv=receiver['summary']
                if (dv['routes']!=dv['drives'] or dv['matched']!=dv['observations']
                        or dv['within']!=dv['window_count']):t['passed']=False
            from .panel_service_aperture import analyse as windows
            if aperture:=windows(d):
                d['service_aperture']=aperture
                t['service_aperture']=aperture['summary']
                from .panel_service_cause import analyse as early
                d['service_cause']=early(m,d)
                t['service_cause']=d['service_cause']['summary']
            if (motion['failed_checks'] or motion['unpaired'] or motion['missing_outputs']
                    or motion['linked_misses'] or motion['uncertain_movements'] or motion['order_issues']):t['passed']=False
            if not progress_trace['signals_missing']:
                from .panel_service_delta import measure
                d['service_delta']=measure(m,d)
                t['service_delta']=d['service_delta']['summary']
                if t['service_delta']['changes']:t['passed']=False
            from .panel_service_groups import study
            groups=study(m,d)
            if groups:
                d['service_groups']=groups
                t['service_groups']=groups['summary']
            from .panel_service_actuators import study as actuator_options
            options=actuator_options(m,d)
            if options:
                d['service_actuators']=options
                t['service_actuators']=options['summary']
                if options['summary']['short']:t['passed']=False
            from .panel_service_currents import study as control_load
            measured=control_load(d)
            if measured:
                d['service_currents']=measured
                t['service_currents']=measured['summary']
                from .panel_service_budgets import calculate as dc_balance
                if comparison:=dc_balance(m,d,measured['sequences']):
                    measured['ratings']=comparison['rows']
                    t['service_currents']['ratings']=comparison['summary']
                    if comparison['summary']['negative']:t['passed']=False
    if m.get('settings',{}).get('synthesis',{}).get('service_ratings'):
        ensure(d.get('service_currents',{}).get('ratings'),'Нужна штатная запись с питанием и нагрузками')
    from .panel_service_sources import attach as source_groups
    if binding:=source_groups(d):
        t['service_sources']=binding
        if binding['conflicts'] or binding['missing']:t['passed']=False
    from .panel_service_metering import observe as metering
    if taps:=metering(m,d):
        d['service_metering']=taps
        t['service_metering']=taps['summary']
        if t['service_metering']['inconsistent']:t['passed']=False
    mark(run,'criteria')
    clauses=it.get('contracts',[])
    subset=[c for c in clauses if applies(c,m)]
    selected={c['id'] for c in subset}
    active=dict(it,contracts=subset)
    checks=d['contract_results']=evaluate_all(active,m,d)
    start.update(outside_contracts=[q['id'] for q in clauses if q['id'] not in selected],
                 selected_contracts=sorted(selected),judgement='scope_only')
    t['contracts']=dict(total=len(checks),retired=sum(q['retired'] for q in checks),
        matched=sum(q['passed'] is True for q in checks),failed=sum(q['passed'] is False for q in checks),
        pending=sum(not q['retired'] and q['passed'] is None for q in checks),
        outside=len(clauses)-len(checks),observations=len({q['experiment'] for q in checks if q['experiment']}),
        blocking=[q['id'] for q in checks if q['use']=='condition' and not q['retired'] and q['passed'] is not True])
    if d.get('coils'):
        from .panel_mount import read
        d['mountings']=[dict(id='current',title='По карточкам',**read({},d)[1])]+[
              dict(id=x['id'],title=x['title'],**x['result']) for x in checks
              if x['kind']=='mount_span' and not x['retired']]
    # A scoped observation cannot be evidence for a whole archived case or clause.
    proof=observations(active,d,{})
    origin=proof[start['criterion']]
    origin.update(level='operating',stage='Граница расчёта',assignment='operating',source_checked=True,
                  scope='Штатная работа',accepted=False,tested=False,test_ok=None)
    t['source_check']=source_status(it)
    t['applicability']=coverage(proof)
    d['search_tree']=tree(d)
    d['search_settings']=dict(global_policy=m['settings'],regions=m['regions'])
    d['decision_limits']=constraints(d)
    d['physical_measures']=economics(d,m['settings'])
    outcome(m,d,t,proof)
    progress(m,d,proof,t)
    if d.get('service_delta') and d.get('functions'):
        from .panel_service_effects import collect
        d['service_effects']=effects=collect(m,d)
        t['service_effects']=effects['summary']
        from .panel_service_energy import collect as loops
        from .panel_service_endpoints import ReceiverScan
        terminals=ReceiverScan(d)
        if electrical:=loops(d,endpoints=terminals):
            d['service_energy']=electrical
            t['service_energy']=electrical['summary']
            if electrical['summary']['disagree']:t['passed']=False
            if scanned:=terminals.finish():
                d['service_endpoints']=scanned
                t['service_endpoints']=scanned['summary']
                if scanned['summary']['failed']:t['passed']=False
            from .panel_service_sources import trace_origins
            if paths:=trace_origins(d):
                t['service_sources']['paths']=paths
                if paths['conflicts']:t['passed']=False
        from .panel_service_poles import assemble as auxiliary_poles
        if resolved:=auxiliary_poles(d):
            d['service_poles']=resolved
            t['service_poles']=resolved['summary']
            if resolved['summary']['different']:t['passed']=False
        from .panel_service_domain import inspect as domain
        if boundary:=domain(d):
            d['service_domain']=boundary
            t['service_domain']=boundary['summary']
        from .panel_startup import verify as check_start
        if observation:=check_start(d):
            d['service_startup']=observation
            t['service_startup']=progress_start=observation['summary']
            if progress_start['groups']!=progress_start['matched']:t['passed']=False
        if effects['summary']['direct_mismatches'] or effects['summary']['varying_ends']:
            t['passed']=False
    from .panel_service_implications import evaluate as compare_implications
    if obligations:=compare_implications(m,d):
        d['service_implications']=obligations
        t['service_implications']=obligations['summary']
        from .panel_service_static import analyse as instantaneous
        if static:=instantaneous(dict(d,logic=m['logic'])):
            d['service_static']=static
            t['service_static']=static['summary']
            if static['summary']['counts'].get('replay_conflict'):t['passed']=False
        if any(q[k] for q in (obligations['summary']['actual'],obligations['summary']['reference'])
               for k in ('unresolved','mismatch')):t['passed']=False
    if d.get('service_energy') and d.get('service_motion'):
        from .panel_service_links import measure as observed_edges
        if edges:=observed_edges(d):
            d['service_links']=edges
            t['service_links']=edges['summary']
        from .panel_service_response import analyse as event_check
        if response:=event_check(d,m.get('settings',{}).get('synthesis',{}).get('open_priority',())):
            d['service_response']=response
            t['service_response']=response['summary']
            if response['summary']['order_matched'] is False or response['summary']['chains']['failed']:
                t['passed']=False
            from .panel_service_endpoints import timing
            if arrived:=timing(d):
                d['service_arrivals']=arrived
                t['service_arrivals']=observed=arrived['summary']
                if observed['orders']['failed'] or observed['response']['failed']:t['passed']=False
        from .panel_service_delivery import analyse as observe_receivers
        if delivery:=observe_receivers(d):
            d['service_delivery']=delivery
            t['service_delivery']=delivery['summary']
            if (delivery['summary']['status'].get('different') or delivery['summary']['response_errors']
                    or delivery['summary']['terminal'].get('different')):
                t['passed']=False
            from .panel_service_travel import observe as final_motion
            if travel:=final_motion(d):
                d['service_travel']=travel
                t['service_travel']=travel['summary']
                if travel['summary']['local']['failed']:t['passed']=False
    from .panel_service_ports import projection
    if edges:=projection(d):
        d['service_ports']=edges
        t['service_ports']=edges['summary']
    from .panel_service_consequences import inspect_open
    if outcomes:=inspect_open(d):
        d['service_consequences']=outcomes
        t['service_consequences']=outcomes['summary']
        if outcomes['summary']['failed']:t['passed']=False
    from .panel_basis import nominal as register
    d['basis_queue'],t['basis_queue'],d['service_register']=register(it,d,proof)
    t['service_register']=d['service_register']['summary']
    build(m,d,t)
    d.update(summarize(active,m,d))
    t['evidence']=d['evidence_counts']
    t['current_sets']=d['limit_totals']
    d['authority']=summary(it)
    t['authority']={k:d['authority'][k] for k in ('mode','frozen_from','basis_digest','pending','sealed','approval')}
    start['actual']=dict(scenarios=sorted(x['id']for x in d.get('scenarios',[])),
        modes=list(m['modes']),live_sources=[x['id'] for x in d.get('source_states',[])],
        trials=len(d.get('source_losses',[])),points=len(d.get('electrical',[])),cuts=len(d.get('cuts',[])))
    ensure(not start['actual']['trials'] and not start['actual']['cuts'] and not d.get('failure_coverage') and
           all(not x['faults'] for x in d['trial_sources']),'В расчёт вошёл опыт с отказом')
    t['operating_scope']=dict(profile='nominal',criterion=start['criterion'],
         modes=len(start['modes']),sequences=len(start['sequences']),prefixes=len(start['sequences'])-len(start['whole']),
         excluded_modes=len(start['outside_modes']),excluded_sequences=len(start['outside_sequences']),
         scenario_passed=t['scenarios']-t['invalid_scenarios'],injected_faults=False,approval=False)
    t['scope']='Номинальная работа исправного оборудования'
    t['release'].update(scope=t['scope'],manufacturing=False,physical_approval=False,
                        complete_project=False,excluded_checks=len(clauses)-len(subset))
    if t['release']['decision']=='model_only':t['release']['decision']='open'
    # The delayed-motion replay and its predicates must exist before deriving
    # goals. Otherwise a nominal branch reports only the static contracts.
    from .panel_service_outcomes import goals
    goals(it,d,t)
    t['release']['model_tests_passed']=bool(t['passed'])
    if not t['passed']:t['release']['decision']='failed'
    d['core_summary']=deepcopy(t)
    return t,proof,d
