"""Named, bounded observations. None means that a requested result is absent.

There is no project-specific rule number here. A contract chooses a physical
quantity or a falsifiable observation. It cannot supply a verdict.
"""
from collections import Counter,defaultdict

METHODS={
    'pulse_duration','memory_rationale','history_fulfilled','state_reset','common_paths',
    'all_contacts','voltage','thresholds','selectivity','burden','pe','layout',
    'explicit_initial','independent_expectations','active_basis','current_revision',
    'command_windows','event_response','formal_scope','alternatives','snapshot',
    'physical_status','all_feeds','first_power','coordination','unrelated_commands','time_margin',
}


def status(observed,failed,pending=0):
    return False if failed else None if pending or not observed else True


def split(items,predicate,label):
    counts=Counter()
    failed=[];opened=[]
    for i,r in enumerate(items):
        flag=predicate(r)
        counts[flag]+=1
        if flag is not True:
            (failed if flag is False else opened).append(r.get(label,i))
    return status(len(items),failed,opened),dict(checked=len(items),positive=counts[True],
        failed=len(failed),pending=len(opened),first_failed=failed[:12],first_open=opened[:12])


def memory(m,d):
    expected={x['signal']:x for x in d['preflight']['memory']}
    evidence={x['signal']:x for x in d.get('memory_evidence',[])}
    paths=defaultdict(set)
    for u,v in m['arcs']:paths[v].add(u)
    sets={}
    for k in m['order']:
        sets[k]=set().union(*(sets[u]for u in paths[k]if u in sets))
        if k in evidence:sets[k].add(k)
    support=defaultdict(set)
    demanded=[]
    for k,r in sorted(expected.items()):
        origins=sorted(sets[k])
        for n in origins:support[n].add(k)
        def evaluate(x):
            s=next((a for a in d.get('scenarios',[])if a['id']==x['case']),None)
            if not s or s.get('uncertain') or not s['equivalents']:return None
            val=False
            for f in s['trace']:
                if f['t']>x['t']:break
                val=bool(f['delta'].get(k,val))
            return val
        pair=[r['first'],r['second']]
        actual=[evaluate(x)for x in pair]
        wanted=[x['required']for x in pair]
        demanded.append(dict(signal=k,cells=origins,actual=actual,required=wanted,
            passed=None if None in actual else bool(actual==wanted and origins),first=pair[0],second=pair[1]))
    roles=[]
    for k,row in sorted(evidence.items()):
        direct=k in expected
        necessary=sorted(x for x in support[k] if len(sets[x])==1)
        roles.append(dict(signal=k,paired=row['has_pair'],direct=direct,possible_dependents=sorted(support[k]),
                          only_state_for=necessary,passed=True if row['has_pair'] and necessary else None,
                          scope='Единственный узел состояния в области входов проверяемой функции. '
                                'Минимальность числа реле не следует из этого наблюдения.'))
    return dict(memory_demand=demanded,memory_rationale=roles)


def check(test,it,m,d):
    method=test['method']
    if method=='memory_rationale':
        return split(d.get('memory_rationale',[]),lambda x:x['passed'],'signal')
    if method=='history_fulfilled':
        return split(d.get('memory_demand',[]),lambda x:x['passed'],'signal')
    if method=='state_reset':
        return split(d.get('cell_proof',[]),lambda x:x['passed'],'signal')
    if method=='explicit_initial':
        missing=d['preflight']['implicit_initial']
        return (None if missing or not m['scenarios'] else True),dict(required_inputs=len(m['inputs']),implicit=missing)
    if method=='independent_expectations':
        forced=d['preflight']['forced']
        absent=[n for n in sorted(m['logic'])if n not in forced]
        partial=[n for n in sorted(m['logic'])if len(forced.get(n,{}))==1]
        return status(len(m['logic']),False,absent or partial),dict(
            both=len(m['logic'])-len(partial)-len(absent),one=len(partial),missing=absent,example=partial[:8])
    if method=='formal_scope':
        from .panel_trace import scope_index
        scope=scope_index(it)
        return status(scope['active'],False,scope['missing']),scope
    if method in ('active_basis','current_revision'):
        from .panel_project import effective
        from .panel_trace import retired
        state=effective(it)
        used=defaultdict(set)
        for group in ('logic','duties','inputs','resources','properties','scenarios','measures','external','modes'):
            for k,q in m[group].items():
                for r in q['refs']:used[r].add(group+'.'+k)
        bad={r:sorted(v) for r,v in used.items() if retired(m['sources'][r],state.get(r,{}))}
        changes={r:s['amendments'] for r,s in state.items()if s.get('amendments') and r in used}
        revisions=[q['id'] for q in it.get('reviews',[])]
        pending=[x['id']for x in it.get('decisions',[])if x['state']=='pending']
        if method=='active_basis':
            return status(len(used),bad),dict(entries=len(used),retired_still_used=bad)
        stale=[q['id'] for q in it.get('contracts',[]) if q['ref']in changes and q.get('basis')!=changes[q['ref']][-1]]
        return status(len(used),bad,stale or revisions or pending),dict(
            stale=stale,pending_impact=revisions,pending_decisions=pending,changes=changes)
    if method in ('common_paths','all_contacts'):
        trace=d.get('global_contacts',{})
        observed=d.get('conduction',{})
        history=d.get('memory_scope',{})
        n=trace.get('samples',0)
        values=dict(sampled=n,actual=trace.get('actuation'),memory_conditional=trace.get('conditional_coils'),
                    mixed=trace.get('mixed'),faults=observed.get('violations'),errors=trace.get('errors',[])[:5],
                    unpowered=trace.get('unpowered',[]),unresolved=trace.get('unresolved',[]),
                    memory_history=history.get('coil_points'),memory_errors=history.get('errors'),
                    scope='Только состояния и трассы наблюдаемой модели')
        inconsistent=not trace.get('paths_consistent',trace.get('passed',True))
        if method=='common_paths':
            return status(n,trace.get('mixed') or inconsistent,values['unpowered']),values
        mismatch=[r['id']for r in d.get('scenarios',[]) if not r['equivalents']]
        pending=values['unpowered'] or values['unresolved'] or (trace.get('memory_coils') and not values['memory_history'])
        return status(n,values['faults'] or values['errors'] or mismatch or inconsistent or values['memory_errors'],
                      not observed or not d.get('scenarios') or pending),dict(**values,scenarios=mismatch)
    if method=='voltage':
        return split(d.get('voltage_limits',[]),lambda x:x.get('passes_range'),'id')
    if method=='pulse_duration':
        boundary=d.get('pulse_boundary',[])
        signals=d.get('pulse_outputs',[])
        flag,rep=split(signals,lambda v:v['passed'],'signal')
        return flag,dict(**rep,signals=signals,algorithm_cases=len(boundary),
                         algorithm_errors=sum(not b['passed']for b in boundary),
                         continuous_only=True,distinguishes=[s['pattern']for s in boundary if s['mutant_sum']!=s['qualifies']])
    if method=='thresholds':
        # A Boolean stimulus is not a calibration exercise.
        return split(d.get('measurement_quality',[]),lambda x:None if x['open'] or x['uncertain']else True,'signal')
    if method in ('selectivity','coordination','time_margin'):
        rows=d.get('adjacent_protections',d.get('grading',[]))
        def grade(x):
            if method=='coordination':return x.get('long_time_reserve')
            if method=='time_margin':return x.get('band_ok')
            return True if x.get('accepted') else None
        vals=[dict(x,name=x['upstream']+' → '+x['downstream'])for x in rows]
        ok,report=split(vals,grade,'name')
        return ok,dict(**report,scope={'coordination':'Положительный запас между уставками',
            'time_margin':'Зазор между огибающими на заданном интервале',
            'selectivity':'Подтверждение селективности по аппаратам и фактическому диапазону токов'}[method])
    if method=='burden':
        b=d.get('ct_budget',{})
        if d.get('ct_circuits'):
            cases=[dict(x,name=x['device']+' · '+x['phase'])for x in d['ct_circuits']]
            ok,items=split(cases,lambda t:None if t.get('estimated') and t['passed'] else t['passed'],'name')
            return ok,dict(**items,loop_limit_ohm=b.get('max_loop_ohm'),reserve_va=b.get('reserve_va'),
                           estimated=sum(bool(x.get('estimated')) for x in cases),
                           scope='Потребление прибора и потери петли. Расчётные пределы требуют измерения после монтажа.')
        ok=None if not b.get('actual_wiring') else b.get('passed')
        return ok,dict(loop_limit_ohm=b.get('max_loop_ohm'),installed=b.get('actual_wiring'),reserve_va=b.get('reserve_va'))
    if method=='pe':
        rows=d.get('earth',[])
        pe=[a for a in d['network']['arcs'] if a['kind']=='protective']
        touched=sorted({x['id']for x in pe if x.get('gate')})
        missing=sorted({x['id']for x in pe}-{x['id']for x in rows})
        return status(len(pe),touched or any(not x['passed']for x in rows),missing),dict(
            bonds=len(pe),missing=missing,switched=touched,scope='Топология PE, без измерения сопротивления')
    if method=='layout':
        from .panel_mount import read
        available,span=read({},d)
        return available,dict(unknown=len(span['unknown']),first=span['unknown'][:10],
             assigned=span['assigned'],without_body=span['without_body'],
             known_mm=span['minimum_mm'],scope=span['scope'])
    if method=='command_windows':
        return split(d.get('command_limits',[]),lambda a:False if a['results'].get('outside') else
                     None if not a['complete'] or a['low']is None or a['results'].get('open')else True,'signal')
    if method=='event_response':
        def observed(x):
            if not x.get('observed') or not x.get('trials'):return None
            if x.get('verified') is False:return False
            if any(t.get('failed') or t.get('responded') is False for t in x['trials']):return False
            return True if x.get('minimum',0)>0 and all(t.get('responded')for t in x['trials']) else None
        return split(d.get('timing_couplings',[]),observed,'source')
    if method=='snapshot':
        rows=d.get('scenarios',[])
        ids=set(m['scenarios'])
        ran={q['id']for q in rows}
        bad=[q['id'] for q in rows if not q['equivalents']]
        uncertain=[q['id']for q in rows if q.get('uncertain')]
        return status(len(rows),bad or ids!=ran,uncertain),dict(scopes=len(ids),missing=sorted(ids-ran),
                    unexpected=sorted(ran-ids),divergent=bad,uncertain=uncertain,
                    scope='Совпадение выходов приложения и расчётного выражения в заданных испытаниях')
    if method=='alternatives':
        options=d.get('choices',[])
        seen=Counter(q['function'] for q in options)
        chosen=Counter(q['function']for q in options if q['chosen'])
        multiple=[n for n in sorted(seen)if seen[n]>1]
        missing=[k for k in sorted(m['logic'])if chosen[k]!=1]
        # A local rewrite is not a tested change of principle for a fault.
        # The separate campaign comparison is keyed by the target and a wire digest.
        return status(len(seen),missing,True),dict(with_choices=len(multiple),missing=missing,
             formulas_complete=bool(seen and not missing),physical_comparison=None,
             scope='Сравнение формул. Физические варианты одного отказа показаны отдельно в поисковой серии.')
    if method=='physical_status':
        total=len(m['logic'])
        open_signals=sorted(k for k,x in m['logic'].items()if x.get('evidence'))
        conductors=d.get('global_contacts',{})
        hardware=d.get('hardware_status',{})
        faults=bool(conductors.get('errors') or conductors.get('mixed') or hardware.get('overdrawn'))
        open_items=(bool(open_signals) or not conductors.get('tests') or conductors.get('unpowered') or
                    conductors.get('unresolved') or hardware.get('pins_unassigned') or
                    hardware.get('missing') or any(not t.get('verified')for t in d.get('coils',[])) or
                    any(not t.get('backed')for t in d.get('cell_plan',[])))
        return status(total,faults,open_items),dict(functions=total,explicit_limits=len(open_signals),
                         example=open_signals[:6],without_pins=hardware.get('pins_unassigned'),
                         scope='Исполнимость по составу модели и данным карточек. Физическое испытание отдельно.')
    if method=='all_feeds':
        src=d.get('source_analysis',{})
        return status(src.get('monitored'),src.get('gains'),src.get('unknown')),src
    if method=='first_power':
        return split([x for x in d.get('sources',[])if x['type']=='startup'],lambda x:x.get('passed'),'id')
    if method=='unrelated_commands':
        def authority(x):
            if 'different_command' in x['flags']:return False
            if 'undeclared_read' in x['flags'] or 'role_only' in x['flags']:return None
            return True
        return split(d.get('interface_roles',[]),authority,'id')
    raise ValueError('Неизвестный метод проверки '+str(method))
