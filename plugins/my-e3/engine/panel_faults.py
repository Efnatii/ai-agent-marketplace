"""Trace a mechanical failure without accepting, storing or modifying a netlist.

A moving part can operate several poles. Both arms of a changeover follow
one pole. The physical overlay is confined to a fresh execution instance.
The reference is the saved sequence, including its initial conditions.
"""
from collections import Counter, defaultdict
from .common import digest, ensure
from .panel_sequence import simulate, val
from .panel_wired import Compiled

SCOPE = ('Сравнение на тех же входных воздействиях в дискретной модели. '
         'Реакция внешних аппаратов и напряжение на нагрузке требуют отдельного подтверждения.')


def accounting(model, pack):
    groups = defaultdict(list)
    devices = {b['id']: b for b in pack['bodies']}
    demanded = defaultdict(list)
    shared = defaultdict(set)
    tags = defaultdict(set)
    input_specs={r['signal']:r for r in pack.get('input_mechanisms',[])}
    arms=pack['wire_contacts']+pack.get('motor_contacts',[])
    for pin in arms:
        key = (pin['owner'], pin['group_no'])
        groups[key].append(pin)
        shared[pin['owner']].add(pin['output'])
    for c in pack.get('prefixes', []):
        for contact in c['contacts']:
            tags[contact].update(c['signals'])
    for c in pack.get('shared_lamps', []):
        for contact in c['contacts']:
            tags[contact].update(c['names'])
    uses = []
    for (owner, number), legs in sorted(groups.items()):
        obj = devices[owner]
        targets = set()
        for pin in legs:
            targets.update(tags[pin['id']] or [pin['output']])
        shared[owner].update(targets)
        physical = 'co' if len(legs) == 2 else legs[0].get('mechanical', legs[0]['kind'])
        # Input capacity is expressed in signal order. Compare like with like.
        mode = legs[0]['kind'] if len(legs)==1 and legs[0].get('released_input') else physical
        row = dict(owner=owner, group=number, drive=obj['driver'], kind=mode, mechanical=physical,
                   contacts=[p['id'] for p in legs], targets=sorted(targets),
                   source=legs[0]['supply'], pins=[p['pins'] for p in legs],
                   assigned=all(len(p['pins']) == 2 for p in legs))
        if 'terminal'in legs[0]:
            row.update(actuator=legs[0]['host'],terminals=[q['terminal']for q in legs])
        uses.append(row)
        if obj['driver'] in model['inputs'] and not obj.get('candidate'):
            demanded[obj['driver']].append(dict(assignment='direct', **row))
    taken=set(groups)
    for pick in pack['repeaters']:
        if pick['signal'] in model['inputs']:
            coils=sorted(c['id']for c in pack['coils']if c['start']==pick['after'])
            outputs=sorted(set().union(*(shared[k] for k in coils)))
            if pick.get('tap'):
                from .panel_contact_tap import register_shared
                register_shared(pick,pack,uses,demanded,shared,outputs,coils)
                continue
            pins=pick.get('pins',[])
            row=dict(owner=pick['id'],group=pick.get('group_no',1),kind=pick['gate'],
                     mechanical=pick.get('mechanical',pick['gate']),drive=pick['signal'],source=pick['origin'],contacts=[pick.get('contact_id',pick['id']+'.IN')],
                     pins=[pins],targets=outputs,assigned=len(pins)==2,feeds=coils)
            ensure((row['owner'],row['group'])not in taken,'Повторно занята группа питания повторителя')
            taken.add((row['owner'],row['group']))
            uses.append(row)
            demanded[pick['signal']].append(dict(assignment='pickup', **row,
                 driven=pick['assigned'],confirmed=pick['confirmed']))
            if pick['id'] in devices:
                shared[pick['id']].update(outputs)
    ports = defaultdict(list)
    for x in model['external'].values():
        if x['direction'] in ('in','both','through'):
            from .panel_ports import members
            for key in members(x):ports[key].append(x['id'])
    needs = []
    for name, uses_of_source in sorted(demanded.items()):
        inp = model['inputs'][name]
        used = Counter(u['kind'] for u in uses_of_source)
        spec=input_specs.get(name,{})
        group=pack.get('distribution',{}).get(name)
        if group:
            assigned=list(group['groups'].values())
            spec=dict(available={'no':len(assigned)},factory_capacity=dict(Counter(q['kind'] for q in assigned)),
                sense='released' if assigned[0]['kind']=='nc' else 'actuated',card=group['resource'],verified=False)
        capacity = spec.get('available',inp.get('contact_capacity'))
        fits = None
        if capacity is not None:
            # One CO group may serve one NO or one NC, never both independently.
            spare = capacity.get('co',0) - used['co']
            fits = sum(max(0, used[k] - capacity.get(k,0)) for k in ('no','nc')) <= spare
        if spec.get('unassigned'):fits=False
        telemetry=inp['kind']=='telemetry'
        if telemetry and not (spec.get('card') and spec.get('verified')):
            # An electrical implementation of a received bit requires a decoder.
            # Keep its internal demand, but do not grant any external contact.
            capacity=None
            fits=None
        needs.append(dict(signal=name, title=inp['title'], type=inp['kind'], ports=sorted(ports[name]),
            groups=len(uses_of_source), demand=dict(used), available=capacity, fits=fits,
            transport='protocol' if telemetry else 'contact',
            physical_demand=None if telemetry else dict(Counter(r['mechanical'] for r in uses_of_source)),
            factory_capacity=None if telemetry else spec.get('factory_capacity',capacity),
            signal_one=spec.get('sense'),
            mechanism=spec.get('card'),inferred=spec.get('inferred',False),
            verified=bool(fits and spec.get('verified',inp.get('state')=='verified')),
            uses=uses_of_source, refs=spec.get('refs',inp['refs'])))
    common = []
    for owner, outputs in sorted(shared.items()):
        critical = sorted(n for n in outputs if model['logic'].get(n,{}).get('critical'))
        if len(critical) < 2:
            continue
        b = devices[owner]
        refs = set(b.get('refs',[]))
        for n in critical:
            refs.update(model['logic'][n]['refs'])
        common.append(dict(part=owner, signal=b['driver'], supply=b['supply'], outputs=critical,
                           refs=sorted(refs), status='common_source'))
    totals = dict(arms=len(arms), groups=len(uses),logic_groups=len(groups),
                  pickup_groups=len(uses)-len(groups),unverified=[x['signal']for x in needs if not x['verified']],
                  pins_unassigned=sum(not q['assigned'] for q in uses),
                  shared_critical=len(common), inputs=len(needs),
                  multiple=sum(t['groups'] > 1 for t in needs),
                  overdrawn=[t['signal'] for t in needs if t['fits'] is False],
                  missing=[t['signal'] for t in needs if t['fits'] is None],
                  unknown_width=sum(q['mm'] is None for q in pack['coils']))
    return dict(group_usage=uses, input_demand=needs, shared_owners=common, hardware_status=totals)


def _group(pack, scope, part):
    # A physical input may move direct contacts and switch a repeater.
    # Its frozen pickup still depends on the actual coil supply.
    inputs=[dict(id=q.get('contact_id',q['id']+'.IN'),owner=q['id'],group_no=q.get('group_no',1),drive=q['signal'],
                 after=q['after'],released_input=q.get('released_input',False)) for q in pack.get('repeaters',()) if not q.get('tap')]
    points = list(pack['wire_contacts']) + inputs
    if scope == 'device':
        pins = [q for q in points if q['owner'] == part]
    elif scope=='input':
        valid={q['signal']for q in pack.get('input_demand',[])}
        ensure(part in valid,'Нет физических групп входа '+part)
        followers={q['id']for q in pack['coils']}
        pins=[q for q in points if q['drive']==part and q['owner'] not in followers]
    else:
        ensure(scope == 'group', 'Выберите вход, аппарат или группу')
        ref = next((q for q in points if q['id'] == part), None)
        ensure(ref is not None, 'Неизвестный контакт '+part)
        pins = [p for p in points if (p['owner'],p['group_no'])==(ref['owner'],ref['group_no'])]
    ensure(pins, 'Нет назначенных групп у аппарата '+part)
    return pins


class Failure:
    def __init__(self, pack, at, part, scope, fault):
        self.pins = _group(pack, scope, part)
        self.at = at
        self.scope = scope
        self.fault = fault
        self.owner = self.pins[0]['owner'] if scope!='input'else part
        followers={p['after'] for p in self.pins if 'after'in p}
        ids={p['id'] for p in self.pins}
        followers.update(q['after'] for q in pack.get('repeaters',()) if q.get('tap') in ids)
        driven={c['id']for c in pack['coils']if c['start']in followers}
        self.indirect=sorted(p['id']for p in pack['wire_contacts']if p['owner']in driven)
        ensure(fault in ('hold','active','inactive'), 'Неизвестный вид неисправности')
        ensure(fault!='hold' or at>0, 'Удержание требует исходного положения до воздействия')
        self.active = None

    def __call__(self, t, before, backend):
        # A feedback edge can trigger a second sweep at the same instant.
        # Latch the position immediately before the first sweep only.
        if t != self.at or self.active is not None:
            return
        pin = self.pins[0]
        if self.fault == 'hold':
            ensure(before, 'Не определено исходное положение')
            c = backend.coils.get(self.owner)
            value = bool(before[pin['drive']])
            if c:
                value = (value != c['invert']) and bool(before[c['supply']])
            self.active = value!=pin.get('released_input',False)
        else:
            # At an input, “active” is the observation. On a device it is the actuator.
            self.active = (self.fault=='active') != (self.scope=='input' and pin.get('released_input',False))
        observed=self.active!=pin.get('released_input',False)
        if self.scope=='input':
            # Each pole uses its own polarity. A stuck device, by contrast,
            # must leave other mechanisms and the sensor's raw level intact.
            positions={p['id']:observed!=p.get('released_input',False)
                       for p in self.pins if 'after'not in p}
            backend.observe_failure(positions,{p:observed for p in self.indirect},{self.owner:observed})
        else:
            backend.observe_failure({p['id']:self.active for p in self.pins if 'after'not in p},
                                    {p:observed for p in self.indirect})


def _compare(reference, experiment, signals, point):
    states = [{}, {}]
    seq = [{step['t']:step['delta'] for step in run['trace']} for run in (reference, experiment)]
    rows, differences, previous = [], set(), None
    for t in sorted(set(seq[0]) | set(seq[1]) | {point}):
        for side in (0,1):
            states[side].update(seq[side].get(t,{}))
        if t < point:
            continue
        delta = {n:[a,b] for n in signals
                 if (a:=states[0].get(n,0)) != (b:=states[1].get(n,0))}
        differences.update(delta)
        if t == point or delta != previous:
            rows.append(dict(t=t, changes=delta))
        previous=delta
    return rows, sorted(differences)


def reference_checks(baseline, stimulus, broken):
    # A fault can introduce an event not present in the original sequence.
    # A closed interval must also hold at that new instant. A point check
    # never applies earlier or later than its explicit time.
    base={(z['t'],z['expr']):z['passed'] for z in baseline['checks'] if 'event_index' not in z}
    by_event={(z['event_index'],z['expr']):z['passed'] for z in baseline['checks'] if 'event_index'in z}
    spans=defaultdict(list)
    for item in stimulus['expect']:
        if 'until'in item:spans[item['expr']].append((item['t'],item['until']))
    states=defaultdict(bool)
    i=0
    for q in sorted(broken,key=lambda z:z['t']):
        t,expr=q['t'],q['expr']
        if 'event_index' in q:
            q.update(baseline_passed=by_event.get((q['event_index'],expr)),comparison='event')
        elif (t,expr) in base:
            q.update(baseline_passed=base[t,expr],comparison='point')
        elif any(a<=t<=b for a,b in spans[expr]):
            while i<len(baseline['trace']) and baseline['trace'][i]['t']<=t:
                states.update(baseline['trace'][i]['delta'])
                i+=1
            q.update(baseline_passed=val(expr,states),comparison='interval')
        else:q.update(baseline_passed=None,comparison='unobserved')


def run(model, pack, case, at, part, scope, fault='hold', signals=None, baseline=None, *, include_all=False):
    ensure('wire_contacts' in pack and 'cell_plan' in pack,'Нет распределённых групп этой сборки')
    ensure(case in model['scenarios'], 'Неизвестный локальный сценарий '+case)
    stimulus = model['scenarios'][case]
    ensure(signals is None or set(signals)<=set(model['logic']),'Выберите существующие функции')
    watched = sorted(set(signals or model['logic']))
    if pack.get('motor_contacts'):
        from .panel_motor_io import experiment
        terminals=experiment(pack,case,at,part,scope,fault)
        if terminals is not None:return terminals
    failure = Failure(pack,at,part,scope,fault)
    ctrl = {k:pack[k] for k in ('receivers','contacts','actions')}
    ctrl['_compiled'] = Compiled(model,pack)
    if baseline is None:
        baseline = next((x for x in pack['scenarios'] if x['id']==case),None)
    ensure(baseline, 'Нет исходной трассы')
    obs = simulate(model,dict(ctrl,_experiment=failure,_probes=[at]),stimulus)
    ensure(failure.active is not None,'Воздействие не попало в заданный интервал')
    rows,different = _compare(baseline,obs,watched,at)
    ref = {q['expr'] for q in baseline['checks'] if not q['passed']}
    broken = [q for q in obs['checks'] if not q['passed']]
    reference_checks(baseline,stimulus,broken)
    return dict(case=case, at_ms=at, scope=scope, part=part, mechanism=failure.owner, fault=fault,
        affected_contacts=[p['id'] for p in failure.pins], follower_contacts=failure.indirect,held_active=failure.active,
        baseline=baseline['passed'], changed=different, first=next((x for x in rows if x['changes']),None),
        baseline_failed=sorted(ref), failed=broken if include_all else broken[:20], failures=len(broken),
        changed_expectations=sum(t['baseline_passed'] is True for t in broken),
        matched_intent=obs['equivalents'], samples=rows, observed_outputs=len(watched),
        diagnostic=True, approved=False, scope_note=SCOPE, refs=stimulus['refs'])


def probe(name,case,at_ms,part,scope,build_id=None,fault='hold',signals=None,offset=0,limit=20,variant=None):
    from .panel import compiled,engine_hash
    from .panel_rules import join
    from .panel_reader import select
    b=select(dict(name=name,build_id=build_id,variant=variant))
    from .panel_regime import check_scope
    check_scope(name,b['editor']['intent'],'panel_fault')
    model = join(b['editor']['intent'])
    pack = b['results']
    same = b['engine']==engine_hash()
    if not same:
        ensure(case in model['scenarios'] and 'wire_contacts' in pack,'Не найдена трасса с назначенными контактами')
        old = next((q for q in pack['scenarios'] if q['id']==case),None)
        ctrl = {k:pack[k] for k in ('receivers','contacts','actions')}
        ctrl['_compiled']=Compiled(model,pack)
        now=simulate(model,ctrl,model['scenarios'][case])
        ensure(old and digest([now[k] for k in ('trace','checks')])==digest([old[k] for k in ('trace','checks')]),
               'Исходная трасса не воспроизводится в этой версии. Нужна повторная компиляция.')
    result = run(model,pack,case,at_ms,part,scope,fault,signals)
    rows=result.pop('samples')
    return dict(result, build=b['build'], revision=b['revision'], identity=b['identity'],
                engine_match=same, total=len(rows),offset=offset,items=rows[offset:offset+min(limit,100)])


def opportunities(pack):
    """Rank actual mechanical changes, including ones followed by a delayed response."""
    grouped=defaultdict(list)
    coils={q['id']:q for q in pack['coils']}
    for row in pack['shared_owners']:
        grouped[row['signal']].append(row)
        c=coils.get(row['part'])
        if c and c['supply']!=row['signal']:grouped[c['supply']].append(row)
    choices={}
    released={m['owner']:m.get('sense')=='released' for m in pack.get('input_mechanisms',())}
    released.update({r['id']:r['released_input'] for r in pack.get('repeaters',()) if r.get('observer')})
    def position(row,state):
        raw=bool(state.get(row['signal'],0))
        c=coils.get(row['part'])
        return (raw!=released.get(row['part'],False)) if c is None else bool(state.get(c['supply'],0))and (raw!=c['invert'])
    for baseline in pack['scenarios']:
        if not baseline['passed']:
            continue
        tests=defaultdict(set)
        for chk in baseline['checks']:
            tests[chk['t']].update(chk['state'])
        # Traverse the trace backwards once per scenario. Once the mechanism
        # moves again, its next response is no longer attributed to this edge.
        state={};moves=defaultdict(list);trace=baseline['trace']
        for i,event in enumerate(trace):
            delta=event['delta']
            active={row['part']:row for sig in sorted(delta.keys() & grouped.keys()) for row in grouped[sig]}
            last={part:position(row,state)for part,row in active.items()}
            state.update(delta)
            if event['t']==0:continue
            for part,row in active.items():
                if position(row,state)!=last[part]:moves[part].append((i,row,last[part]))
        for part,steps in moves.items():
            end=len(trace)
            for i,row,old in reversed(steps):
                at=trace[i]['t'];targets=set(row['outputs'])
                edge=set(trace[i]['delta'])&targets
                immediate=edge & tests.get(at,set())
                observed=set();tested=set();later=None
                for event in trace[i:end]:
                    changed=targets.intersection(event['delta'])
                    if changed and later is None:later=event['t']
                    observed.update(changed)
                    tested.update(targets.intersection(tests.get(event['t'],())))
                end=i
                category=('same_instant'if edge else 'delayed'if observed else
                          'stable_checked'if tested else 'movement_only')
                # Preserve equally informative earlier experiments. A delay
                # is a witness candidate, never by itself proof of causation.
                merit=(len(immediate),len(edge),len(observed&tested),len(observed),
                       len(tested),int(old),-len(trace),-at)
                previous=choices.get(part)
                if previous is None or previous[0]<merit:
                    choices[part]=(merit,baseline,at,dict(reason=category,before=int(old),
                        after=int(not old),first_target_ms=later,observed=sorted(observed),checked=sorted(tested)))
    return choices


def exposed(model,pack):
    """One selected observation per shared mechanism, no Cartesian product."""
    owners=pack['shared_owners']
    choices=opportunities(pack)
    budget=model['settings'].get('fault_budget',model['settings']['budget']) if 'faults' in model['settings']['passes'] else 0
    selected=sorted(choices,key=lambda p:(choices[p][0],p),reverse=True)[:budget]
    verdicts=[]
    by_part={row['part']:row for row in owners}
    critical=sorted(k for k,v in model['logic'].items() if v.get('critical'))
    for part in selected:
        _,baseline,t,selection=choices[part]
        row=by_part[part]
        scenario=baseline['id']
        diag=run(model,pack,scenario,t,part,'device',signals=critical,baseline=baseline,include_all=True)
        lost=diag['changed_expectations']
        status='failed_condition' if lost else 'changed' if diag['changed'] else 'no_difference_observed'
        verdicts.append(dict(part=part, signal=row['signal'], outputs=row['outputs'], case=scenario,selection=selection,
            at_ms=t, affected=diag['changed'], first=diag['first'], failed=diag['failed'][:3],
            **({'point':diag['point'],'observed':diag['signals'],'command_score':None}
               if diag.get('point')=='actuator_terminals' else {}),
            lost=lost, status=status,failed_count=diag['failures'],all_losses=
                [v for v in diag['failed'] if v.get('baseline_passed') is True],
            baseline=diag['baseline'],unchanged_sample_only=not diag['changed'] and not lost,
            complete_log=diag['failures']==len(diag['failed']),refs=sorted(set(diag['refs']) | set(row['refs']))))
    missing=[row['part'] for row in owners if row['part'] not in choices]
    return dict(failure_cases=verdicts, failure_coverage=dict(common=len(owners),
        simulated=len(verdicts), lost_conditions=sum(r['lost'] for r in verdicts),
        budget=budget,scenarios=len({v['case']for v in verdicts}),
        trigger_times=len({(v['case'],v['at_ms'])for v in verdicts}),
        complete_witnesses=len(owners)==len(verdicts),exhaustive=False,
        attempted_by_reason=dict(Counter(r['selection']['reason']for r in verdicts)),
        unchanged=sum(r['status']=='no_difference_observed'for r in verdicts),
        implicated=sum(r['status']=='changed'for r in verdicts),
        with_loss=sum(r['lost']>0 for r in verdicts), remaining=len(owners)-len(verdicts),
        no_witness=missing, deferred=sorted(set(choices)-set(selected)),
        scope='Один наблюдаемый переход на общий аппарат в пределах бюджета. '
              'Отказ оставляет положение всех его групп до конца сценария. '
              'Воздействие диагностическое. Обязательность задают условия проекта.'))
