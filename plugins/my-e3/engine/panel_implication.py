"""Separate causal probes from logically masked and nonseparable uses.

A local replacement is symbolic substitution in one consumer. The upstream
network is identical on both sides. No contact is deleted and no internal bit
is forced in the execution model. A countermodel suggests a test, never a pass.
"""
from collections import Counter

import z3

from . import formal
from .panel_association import exclusions
from .panel_control import body,parse
from .panel_links import solver_model


def predicates(name,rule):
    """Inputs that can change the instantaneous or the *next* evaluation."""
    gates={'request':body(name,rule)}
    if 'reset' in rule:gates['reset']=parse(rule['reset'])
    if 'supply' in rule and rule.get('behavior','comb') not in ('comb','threshold'):
        gates['power']=rule['supply']
    if rule.get('behavior') in ('hold','edge'):
        gates['front']=parse(rule['expr'])
    return gates


def _result(checks):
    return [i for i,c in enumerate(checks)if c=='unsat']


def analyse(model,links):
    pending=[r for r in links if not r['demonstrated'] and r['status'] in
             ('history','candidate','coupled','local_redundant','undecided')]
    if not pending:return {}
    z,variables,_=solver_model(model)
    if z.check()!=z3.sat:
        return dict(total=len(pending),scope='unavailable',classes={'unknown':len(pending)})
    stops=[z3.Not(z3.And(variables[a],variables[b]))for _,a,b in exclusions(model)]
    coherent=bool(stops) and z.check(*stops)==z3.sat
    kinds=Counter()
    for row in pending:
        source,sink=row['source'],row['sink']
        controls=predicates(sink,model['logic'][sink])
        base={k:formal.expr(v,variables)for k,v in controls.items()}
        checks=[]
        normal=[]
        for level in (False,True):
            other={**variables,source:z3.BoolVal(level)}
            diff=z3.Or(*(base[k]!=formal.expr(t,other)for k,t in controls.items()))
            check=z.check(diff)
            checks.append(str(check))
            if coherent:
                normal.append('unsat' if check==z3.unsat else str(z.check(diff,*stops)))
        if _result(checks):kind='masked'
        elif _result(normal):kind='position_masked'
        elif 'unknown'in checks+normal:kind='unknown'
        elif row.get('coherent',{}).get('result')=='unsat':kind='fault_feedback'
        elif row.get('induction_barrier'):kind='exclusive'
        elif row['status']=='coupled':kind='joint'
        elif row['status']=='history':kind='history'
        else:kind='trajectory'
        row['influence']=dict(kind=kind,controls=list(controls),
              unrestricted=checks,coherent=normal,masked=_result(checks),when_coherent=_result(normal))
        kinds[kind]+=1
    return dict(total=len(pending),classes=dict(sorted(kinds.items())),positions=len(stops),
                coherent_model=coherent if stops else None,
                scope='Подстановка 0 и 1 у одного потребителя. Состояние таймеров и памяти свободно в пределах питания и сброса. '
                      'Равенство учитывает условия установки, фронта, питания и сброса. Отказы контактов требуют отдельной проверки.',
                installed=False,approval=False)
