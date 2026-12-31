"""Independent oracle from requested observations, with no read of the output circuit.

A bit can be fixed by a set of source assertions even when it occurs in a
disjunction. Conversely, the name alone and a value in a successful trace do
not establish an obligation. Derive the bit using the opposite-value query.
"""
from collections import defaultdict
import z3

from . import formula as F,formal
from .common import digest
from .panel_events import prepare
from .panel_sequence import samples


def derive(model):
    inputs=sorted(model['inputs'])
    variables={k:z3.Bool(k)for k in inputs+sorted(model['logic'])}
    compiled={}
    depends={}
    mandatory={}
    conflicts=[]
    by_now={}
    by_history={}
    required=defaultdict(dict)
    necessary={}
    sampled=[]
    not_projected=defaultdict(int)
    temporal=[]
    unconfirmed=0
    snapshots=0
    unknown_initial=set()
    solver=z3.Solver()
    solver.set(rlimit=500000,random_seed=0)
    def parse(expression):
        if expression not in compiled:
            field=F.parse(expression)
            compiled[expression]=formal.expr(field,variables)
            depends[expression]=F.names(field)
        return compiled[expression]
    def check(terms,point):
        nonlocal unconfirmed
        key=terms,point
        if key in mandatory:return mandatory[key]
        expressions=[parse(x)for x in terms]+[variables[n]==v for n,v in point]
        outcome=solver.check(*expressions)
        if outcome==z3.unknown:unconfirmed+=1
        forced={}
        if outcome==z3.sat:
            possible=solver.model()
            for name in sorted(set().union(*(depends[s] for s in terms))&model['logic'].keys()):
                val=z3.is_true(possible.eval(variables[name],model_completion=True))
                alternative=solver.check(*expressions,variables[name]!=val)
                if alternative==z3.unsat:forced[name]=val
                if alternative==z3.unknown:unconfirmed+=1
        mandatory[key]=(str(outcome),forced)
        return mandatory[key]
    for code,case in sorted(model['scenarios'].items()):
        last={}
        from .panel_loop import generated
        dynamic=generated(model) if 'field' in case else set()
        steps,sensor=prepare(model,case['steps'])
        uncertain=defaultdict(dict)
        for change in sensor:uncertain[change['t']][change['signal']]=change['uncertain']
        external=samples(model)
        missing={n for n,v in model['inputs'].items()if 'default'not in v}-steps.get(0,{}).keys()
        unknown_initial.update(missing-dynamic)
        # Hash canonical changes, omitting repeated writes of the same value.
        # Two identical timelines may use different sampling rates.
        history='field' if dynamic else ''
        unstable=False
        condition={x['t']:x for x in case.get('field',())}
        times=set(steps)|set(condition)
        for point in case['expect']:
            times.update([point['t'],point.get('until',point['t'])])
            parse(point['expr'])
        masks={}
        for t in sorted(times):
            if t in condition:history=digest([history,condition[t]])
            changed=sorted((n,v)for n,v in steps.get(t,{}).items()if external[n]!=v)
            if changed:history=digest([history,t,changed])
            external.update(steps.get(t,{}))
            masks.update(uncertain.get(t,{}))
            unstable=unstable or any(masks.values())
            terms=tuple(sorted({z['expr']for z in case['expect']if z['t']<=t<=z.get('until',z['t'])}))
            if not terms:continue
            snapshots+=1
            keys=set().union(*(depends[e]for e in terms)) & external.keys()
            fixed=tuple((n,external[n])for n in sorted(keys-dynamic)if not masks.get(n))
            status,bits=check(terms,fixed)
            reason=('inconsistent' if status=='unsat' else 'unknown' if status!='sat' else
                    'uncertain_earlier' if unstable else 'field_response' if dynamic else
                    'incomplete_initial' if missing else 'no_forced_output' if not bits else None)
            if reason:not_projected[reason]+=1
            if status=='unsat':
                conflicts.append(dict(case=code,t=t,refs=case['refs'],expected=list(terms),fixed=dict(fixed),
                    kind='within_case',reason='Ожидания несовместимы даже при свободном выборе внутренних выходов.'))
                continue
            if status!='sat' or unstable:continue
            now=bytes(external[n]for n in inputs)
            row=dict(case=code,t=t,refs=case['refs'],expected=list(terms))
            if bits and not dynamic and not missing:
                sampled.append(dict(case=code,t=t,forced=bits,inputs=digest(now.hex())))
            previous=by_history.get((history,t))
            if previous:
                # Also covers conflicts expressed as different combinations
                # of outputs, none individually fixed in either scenario.
                combined=tuple(sorted(set(terms)|previous['terms']))
                conditions=tuple(sorted(set(fixed)|previous['fixed']))
                coexist,_=check(combined,conditions)
                if coexist=='unsat':
                    conflicts.append(dict(row,kind='same_history',also=previous['cases'][:12],
                        conditions=list(combined),history=history,
                        reason='Одинаковые входы и предыстория требуют несовместимых ответов в тот же момент.'))
                else:
                    previous['terms'].update(terms)
                    previous['fixed'].update(fixed)
                    previous['cases'].append(code)
            else:
                by_history[history,t]=dict(terms=set(terms),fixed=set(fixed),cases=[code])
            for name,value in bits.items():
                if model['logic'][name].get('behavior') in ('hold','ton','tof','edge','qualify','watchdog'):
                    if name in last and last[name][1]!=value:
                        before,_,expr=last[name]
                        temporal.append(dict(signal=name,case=code,edge='rise' if value else 'fall',
                            after=before,through=t,previous=list(expr),expected=list(terms),refs=case['refs']))
                    last[name]=(t,value,terms)
                slot=required[name].setdefault(str(int(value)),[])
                if len(slot)<4:slot.append(row)
                if dynamic:continue
                key=(now,name,not value)
                if key in by_now and name not in necessary:
                    first,earlier=by_now[key]
                    if earlier!=history or first['t']!=t:
                        necessary[name]=dict(signal=name,first=dict(first,required=not value),
                            second=dict(row,required=value),input_digest=digest(now.hex()),
                            inputs_high=[s for s in inputs if external[s]],
                            scope='При одинаковых наблюдаемых уровнях условия требуют разных выходов. '
                                  'Нужна информация о времени или предыстории, возможно в другом узле.')
                by_now.setdefault((now,name,value),(row,history))
    return dict(checked=len(mandatory),points=snapshots,conflicts=conflicts,unknown=unconfirmed,
        blocked=bool(conflicts),forced=dict(required),memory=[necessary[k]for k in sorted(necessary)],
        implicit_initial=sorted(unknown_initial),sampled_edges=temporal,history_points=sampled,
        outside_history=dict(not_projected),
        scope='Проверка совместности ожиданий во времени и по общему входному прошлому. '
              'Для незаданных начальных битов использован нулевой уровень модели. Достижимость проверяется отдельно.')
