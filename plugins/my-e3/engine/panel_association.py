"""Separate coherent indication constraints, joint contrasts and isolated probes.

Observed faults remain in the model. The two-world solver relaxes *history*.
An impossibility in this larger set excludes a nominal pair, not a sensor fault.
No diagnostic from here approves an output or a particular device.
"""
from collections import Counter,defaultdict
import z3
from . import formula as F
from .panel_control import body


def exclusions(model):
    """Simultaneously reported positions excluded in nominal probes only."""
    roles=(('closed','open'),('closed','tripped'),('closed','full_gap'),
           ('fast_closed','fast_open'),('fast_closed','fast_gap'),
           ('position_I','position_II'),('position_I','position_Z'),('position_II','position_Z'))
    by_unit=defaultdict(lambda:defaultdict(list))
    for k,q in model['inputs'].items():
        if q.get('sensing') and q.get('observe'):
            by_unit[q['sensing']][q['observe']].append(k)
    for unit,groups in sorted(by_unit.items()):
        for one,other in roles:
            for c in sorted(groups[one]):
                for u in sorted(groups[other]):
                    yield unit,c,u


def _limits(model,a,b):
    return [(dict(device=unit,closed=c,opposite=u),
             z3.And(*(z3.Not(z3.And(x[c],x[u])) for x in (a,b))))
            for unit,c,u in exclusions(model)]


def _contrast(edge,rule,solver):
    z,a,b=solver
    q=edge['isolation']
    pair=q['observed']
    others=sorted(q['must_change'])
    if not pair or q['reason'] not in ('required','one_of'):return None
    changed=sorted(pair['changed'])
    # An alternative core is disjunctive. Do not assign causal credit to
    # every member, or ignore any additional concurrent change.
    if not set(changed).intersection(others):return None
    source,sink=edge['source'],edge['sink']
    levels=pair['levels']
    valid=True
    expr=body(sink,rule)
    for i in (0,1):
        inputs={k:bool(v[i])for k,v in levels.items() if k!=sink}
        if F.names(expr)-inputs.keys() or int(bool(F.ref(expr,inputs)))!=levels[sink][i]:
            valid=False
    exact=[world[k]==bool(v[i]) for i,world in enumerate((a,b)) for k,v in sorted(levels.items())]
    possible=str(z.check(*exact))
    clean=len(changed)==1 and changed[0]in others and levels[sink][0]!=levels[sink][1]
    result=bool(valid and clean and possible=='sat' and edge['local_influence'])
    return dict(observed=changed,frames=pair['frames'],disjunction=others,cofactors_equal=clean,
                evaluated=valid,projection=possible,joint_observed=result,isolated=False,
                source=source,sink=sink,output=levels[sink],
                scope='Изменение сочетания на двух кадрах. Отдельное влияние входа и движение аппарата не подтверждены.')


def _feasibility(edge,solver,limits):
    z,a,b=solver
    source,sink=edge['source'],edge['sink']
    rules=[z3.Not(a[source]),b[source],a[sink]!=b[sink],
           *(a[k]==b[k]for k in edge['context'])]
    result=z.check(*rules,*(v for _,v in limits))
    if result!=z3.unsat:return dict(result=str(result),constraints=[],timed=False)
    # Fixed order avoids engine-specific ordering when several cores suffice.
    core=list(limits)
    for item in limits:
        smaller=[v for v in core if v is not item]
        if z.check(*rules,*(v for _,v in smaller))==z3.unsat:core=smaller
    return dict(result='unsat',constraints=[d for d,_ in core],timed=False,
                scope='При согласованных сигналах положения раздельная пара невозможна даже без ограничений времени. Рассмотреть отдельный отказ обратной связи.')


def distinguish(model,joins,solver):
    stats=Counter()
    limits=_limits(model,*solver[1:]) if solver else []
    for edge in joins:
        if edge['status']=='coupled':
            evidence=_contrast(edge,model['logic'][edge['sink']],solver)
            if evidence:
                edge['joint']=evidence
                stats['joint_observed' if evidence['joint_observed']else 'joint_unresolved']+=1
        if edge['status']=='candidate' and limits:
            x=edge['coherent']=_feasibility(edge,solver,limits)
            stats['coherent_'+x['result']]+=1
    return dict(stats)


def instruction(edge):
    if edge['demonstrated']:return 'covered'
    if edge.get('induction_barrier'):return 'invariant'
    if edge.get('joint',{}).get('joint_observed'):return 'joint_observed'
    if edge.get('coherent',{}).get('result')=='unsat':return 'fault_feedback'
    if edge['status']=='history':return 'history'
    reason=edge.get('isolation',{}).get('reason')
    if reason in ('required','one_of'):return 'joint'
    if reason=='static_only':return 'trajectory'
    if reason=='no_joint_change':return 'invariant'
    return 'review'
