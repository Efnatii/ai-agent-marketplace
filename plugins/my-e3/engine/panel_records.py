"""Reproducible denominators and counterexamples from one compilation."""
from collections import defaultdict
from .common import digest


def scope_of(row):
    """Retain the calculated excess even after one point has an assigned owner."""
    scope=row.get('scope',[])
    return dict(assigned=len(scope)==1 and scope[0].get('assigned') is True and not row.get('decision_conflict'),
                conflict=len(scope)>1 or bool(row.get('decision_conflict')),
                decisions=[dict(owner=t.get('owner'),id=t.get('decision'),state=t.get('state')) for t in scope],
                changes_limit=False,physical_approval=False)


def load_actions(data):
    """One action per actual failure. A scope decision never exempts a family."""
    checks=defaultdict(list)
    for row in data.get('limit_points',()):
        for key in row['tests']:checks['contract_results.'+key].append(row)
    for item in data.get('dispatch_effects',()):
        if not item.get('base'):continue
        for key in item.get('checks',()):
            row=dict(point=item['index'],charge_remains=item.get('further_limiting_possible'))
            if item.get('scope'):row.update(responsibility=scope_of(item))
            checks['diagnosis.'+key].append(row)
    for plan in data.get('retry_options',()):
        items=checks.get(plan['target'])
        if not items:continue
        owned=[x for x in items if x.get('responsibility',{}).get('assigned')]
        pending=[x for x in items if x.get('responsibility') and x not in owned]
        named=owned+pending
        if not named:continue
        plan['load_scope']=dict(owned=sorted({x['point'] for x in owned}),pending=sorted({x['point'] for x in pending}),
          other=sorted({x['point'] for x in items if x not in named}),
          details=[dict(point=r['point'],**r['responsibility']) for r in named])
        plan['policy_can_affect']=False
        if len(owned)==len(items):
            plan['assigned_outside']=True
            plan['action']='Все превышения в этой проверке переданы владельцу. Сохраните ток и предел. Возврат при изменении границы или исходного режима.'
        elif len(items)==1 and len(pending)==1:
            plan['action']=('Подтвердите владельца этого режима. '+('Задание заряда уже нулевое. ' if pending[0].get('charge_remains') is False else '')+
                           'Сохраните ток и предел до решения.')
        else:
            plan['action']+=' Зона ответственности задана отдельно для каждой точки. Переданные точки не отменяют остальные.'


def current_sets(it,data):
    """Use the interpreter's actual selector. Never intersect display strings or minima."""
    from .panel_contracts import current
    specs={x['id']:x for x in it.get('contracts',[]) if x['kind']=='current'}
    bank=data.get('sized_electrical',data.get('electrical',[]))
    rejected=defaultdict(set)
    keys=[]
    for row in data.get('contract_results',[]):
        q=specs.get(row['id'])
        if q is None or row.get('retired'):continue
        indexes=[]
        passed,measured=current(q,data,failed_indices=indexes)
        # A newer reader may display older results. Do not assign new
        # memberships to a different count or verdict.
        agrees=measured.get('failed')==row['result'].get('failed') and passed is row.get('passed')
        keys.append(dict(id=q['id'],ref=q['ref'],regime=q['regime'],family=q['family'],passed=row.get('passed'),
                         selected=measured['used'],failed=row['result'].get('failed'),matched=agrees))
        if agrees:
            for i in indexes:rejected[i].add(q['id'])
    marks=[]
    for index,ids in sorted(rejected.items()):
        r=bank[index]
        marks.append(dict(point=index,tests=sorted(ids),common=len(ids)==len(keys),exclusive=len(ids)==1,
                          **{k:r.get(k)for k in ('family','mode','profile','area','unit','line','pole','current_a','limit_a','delta','spare')}))
    boundary={v['index']:v for v in data.get('dispatch_effects',()) if v.get('base') and v.get('scope')}
    for detail in marks:
        row=boundary.get(detail['point'])
        if row:
            detail.update(responsibility=scope_of(row),charge_remains=row.get('further_limiting_possible'))
    for k in keys:
        k['unique']=sum(x['exclusive']and k['id']in x['tests']for x in marks)if k['matched']else None
    return dict(limit_points=marks,limit_membership=keys,limit_totals=dict(
        tests=len(keys),memberships=sum(len(x)for x in rejected.values()),
        union=len(marks),common=sum(x['common']for x in marks),
        exclusive=sum(x['exclusive']for x in marks),matched=all(x['matched']for x in keys)))


def origins(m,data):
    """Supplied feedback cannot attest the physical response of that load."""
    from .panel_loop import generated
    inputs=m.get('inputs',{})
    derived=generated(m)
    observed={s for s,q in inputs.items() if q.get('kind') in ('feedback','supply') or q.get('observe')}
    devices={x['signal'] for x in data.get('instrument_channels',[]) if 'signal' in x}
    observed.update(devices)
    tests=[]
    for run in data.get('scenarios',[]):
        case=m['scenarios'][run['id']]
        supplied=set().union(*(row['set'].keys() for row in case['steps']))
        field='field'in case
        automatic=derived if field else set()
        faults=sorted({k for row in case.get('field',[]) for k in ('stuck_on','stuck_off','welded','jammed','trip') if row.get(k)})
        checks={k for row in run.get('checks',[])for k in row.get('state',{})}
        tests.append(dict(id=run['id'],kind='field' if field else 'inputs',passed=run['passed'],
             supplied=sorted(supplied),calculated=sorted(automatic-supplied),
             stimulus=sorted({k for row in case.get('field',[])for k in row}-{'t'}),
             defaulted=sorted(inputs.keys()-supplied-automatic),overrides=sorted(automatic&supplied),combined=[],
             imposed=sorted(supplied & observed),observed=sorted(checks),checked_logic=sorted(checks & m['logic'].keys()),
             commanded=sorted({p['signal'] for p in run.get('events',[])}),
             faults=faults,refs=case['refs'],criteria=len(case['expect'])+len(case.get('_observation',{}).get('chain',[])),
             results=len(run.get('checks',[])),initial_defects=[q for q in run.get('errors',[]) if q.get('t')==0][:3],
             fingerprint=digest(case),execution_verified=False))
    for run in data.get('bench',[]):
        origin=run.get('origin') or {}
        supplied=set(origin.get('supplied',[]))
        auto=set(origin.get('calculated',[]))
        cols=set().union(*(r.get('delta',{}).keys()for r in run.get('trace',[])))
        tests.append(dict(id=run['id'],kind='bench',passed=run['passed'],case=run.get('case'),profile=run.get('profile'),
             supplied=sorted(supplied),calculated=sorted(auto),stimulus=origin.get('stimulus',[]),
             combined=origin.get('combined',[]),overrides=origin.get('overrides',[]),
             defaulted=sorted(inputs.keys()-supplied-auto-set(origin.get('combined',[]))) if origin else [],
             imposed=sorted(supplied & observed),origin_recorded=bool(origin),observed=sorted(cols),
             criteria=len(run.get('checkpoints',[])),results=len(run.get('checkpoints',[])),
             predicates=[t['criterion'] for t in run.get('checkpoints',[])],execution_verified=False))
    return tests


def bottlenecks(data):
    """Rank recorded dependency deficits. Count impact once per consuming function."""
    counts=defaultdict(lambda:defaultdict(set))
    functions={s['signal']:s for s in data.get('functions',[])}
    for dest,q in functions.items():
        chain=q.get('chain',{})
        review=set(chain.get('gaps',()))|set(chain.get('execution',()))|set(chain.get('diagnostic',()))
        for group in ('calculation_gaps','basis','execution','diagnostic','gaps'):
            gaps=set(chain.get(group,[]))
            for src in gaps:
                hit=counts[group,src]
                hit['affected'].add(dest)
                if q.get('critical'):hit['critical'].add(dest)
                if len(gaps)==1:
                    hit['sole'].add(dest)
                    if review=={src} and not chain.get('ready_for_review') and group in ('gaps','execution','diagnostic'):
                        hit['one_owner'].add(dest)
    rows=[]
    for (group,key),by in counts.items():
        item=functions.get(key,{})
        rows.append(dict(group=group,signal=key,module=item.get('module'),affected=len(by['affected']),
            critical=len(by['critical']),sole=len(by['sole']),destinations=sorted(by['affected']),
            single=sorted(by['sole']),one_owner=sorted(by['one_owner']),reasons=item.get('reasons',[]),
            evidence=[r['id'] for r in item.get('counterexamples',[]) if r.get('id')]))
    def priority(x):
        return (-len(x['one_owner']),-x['sole'] if x['group']=='gaps' else 0,
            -x['sole'] if x['group']=='calculation_gaps' else 0,-x['critical'],-x['affected'],x['signal'],x['group'])
    return sorted(rows,key=priority)


def anchors(it,data):
    """Distinct test IDs can share the same experiment. A title never certifies a repair."""
    by={x['id']:x for x in it.get('contracts',[])}
    out=[]
    for r in data.get('contract_results',[]):
        x=by[r['id']]
        row=dict(id=x['id'],ref=x['ref'],quote=x['quote'],risk=x['title'],use=r.get('use'),
            scope=x['kind'],case=x.get('case'),outputs=r.get('outputs',[]),basis=r.get('basis'),
            key=digest(x),source=r.get('source_digest'),trial=r.get('experiment'),
            passed=r.get('passed'),retired=bool(r.get('retired')),purpose=it.get('test_objectives',{}).get(x['id']))
        if r.get('passed') is False and not row['retired']:
            from .panel_retries import witness
            row['first'],row['negative']=witness(r,'contract_results')
        out.append(row)
    return out


def agreement(q,data):
    """Agreement over all actually sampled edges, including intermediate sweeps."""
    case=next((x for x in data.get('scenarios',[]) if x['id']==q['case']),None)
    if not case or 'equivalents' not in case:return None,dict(missing=q['case'])
    errors=[x for x in case.get('errors',[]) if 'intent'in x and 'contacts'in x]
    status=case['equivalents']
    if status and (case.get('uncertain') or not case.get('observed',True)):status=None
    return status,dict(case=case['id'],signals=sorted({x['signal']for x in errors}),
                       first=next(iter(errors),None),duration=case.get('duration'),samples=len(case.get('trace',[])))


def pin_tests(name,old,contracts,objectives):
    """Pin counterexamples to a real failed observation; never accept a result from a caller."""
    from . import storage as st
    from .common import fields,string,ensure,integer
    from .panel_retries import witness
    tests={t['id']:t for t in contracts}
    ensure(isinstance(objectives,dict) and set(objectives)<=tests.keys(),'Цель задают для нового опыта')
    anchors={}
    prior={}
    for key,test in tests.items():
        spec=objectives.get(key)
        intent=dict(kind='separate_risk',risk=test['title'],source=test['ref'],quote=test['quote'])
        if spec is not None:
            fields(spec,('risk',),('build','prior_test'))
            string(spec['risk'],600)
            ensure(('build'in spec)==('prior_test'in spec),'Укажите и номер сборки, и прежний опыт')
            intent['risk']=spec['risk']
            if 'build'in spec:
                num=integer(spec['build'])
                string(spec['prior_test'],180)
                if num not in prior:
                    with st.opened(name) as conn:
                        b=st.build(conn,build_id=num,selective=True)
                        prior[num]=(b['identity'],b['engine'],{r['id']:r for r in b['results'].get('contract_results',[])},
                                    {q['id']:q for q in b['editor']['intent'].get('contracts',[])},
                                    b['results'].get('scenarios',[]))
                identity,engine,items,criteria,trials=prior[num]
                c=items.get(spec['prior_test'])
                ensure(c and c.get('passed') is False and not c.get('retired') and c.get('ref')==test['ref'],
                    'Нужен отрицательный опыт того же основания в указанной сборке')
                ensure(any(q['id']==c['id'] for q in old.get('contracts',[])),'Опыт отсутствует в текущем проекте')
                first,stamp=witness(c,'contract_results')
                if test['kind']=='trace_equivalence':
                    ensure(criteria[c['id']].get('case')==test['case'],'Исходный отказ относится к другому опыту')
                    before,reading=agreement(test,dict(scenarios=trials))
                    ensure(before is False,'Новая проверка обязана выявлять исходное расхождение')
                    intent.update(detected=True,reading=reading)
                intent.update(kind='prior_failure',build=num,identity=identity,engine=engine,
                              prior_test=c['id'],prior_trial=c.get('experiment'),negative=stamp,first=first)
        anchors[key]=intent
    return anchors


def summarize(it,m,data):
    tests=origins(m,data)
    obligations=anchors(it,data)
    return dict(**current_sets(it,data),trial_sources=tests,
        blocking_dependencies=bottlenecks(data),test_origins=obligations,
        evidence_counts=dict(episodes=len(tests),prescribed_feedback=sum(bool(r['imposed']) for r in tests),
            independent_criteria=sum(r['criteria'] for r in tests),controlled_cases=sum(r['kind']=='field' for r in tests),
            negative_controls=sum('negative'in x for x in obligations),
            pinned_risks=sum(bool(x['purpose']) for x in obligations)))
