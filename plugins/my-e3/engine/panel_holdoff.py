"""Reinforce an existing trip-before-permit invariant inside a study.

The caller supplies property IDs, never an apparatus, terminal or voltage.
The implementation keeps the original paths and adds a redundant formal
inhibit. A symbolic check is mandatory. The timing result is assessed later.
"""
from copy import deepcopy

import z3

from . import formula as F, formal
from .common import ensure, digest


def positive(tree,op,kind):
    return [q[1]for q in (tree[1:] if tree[0]==op else (tree,))if q[0]==kind]


def prove(m,permit,trip):
    """All unrelated stateful outputs stay free. Never use a test as an assumption."""
    symbols={n:z3.Bool(n) for n in m['inputs']}
    for n in m['order']:
        q=m['logic'][n]
        if q.get('behavior','comb')!='comb' or 'expr' not in q:
            symbols[n]=z3.Bool(n)
            continue
        args=[formal.expr(F.parse(q['expr']),symbols)]
        if q.get('supply'):args.append(symbols[q['supply']])
        if 'reset' in q:args.append(z3.Not(formal.expr(F.parse(q['reset']),symbols)))
        if 'required' in q:args.append(formal.expr(F.parse(q['required']),symbols))
        symbols[n]=z3.And(*args)
    s=z3.Solver()
    s.set(timeout=800)
    for name in (permit,trip):
        ensure(s.check(symbols[name])==z3.sat,'Нет достижимого уровня включения у '+name)
    delta=s.check(symbols[permit],symbols[trip])
    ensure(delta==z3.unsat,'Запрет изменил бы логику или эквивалентность не доказана · '+permit)
    return True


def pairs(m,selected):
    ensure(type(selected) is list and 1<=len(selected)<=32 and all(isinstance(z,str) for z in selected)
           and len(selected)==len(set(selected)),'Укажите уникальные ID условий отключения')
    found=set()
    for key in selected:
        prop=m.get('properties',{}).get(key)
        ensure(prop and prop.get('mode','instant')=='instant' and 'unless' not in prop and 'cases' not in prop,
               'Нужно исходное безусловное правило приоритета · '+key)
        left=positive(F.normalize(F.parse(prop['given'])),'|','no')
        right=positive(F.normalize(F.parse(prop['must'])),'&','nc')
        bindings=[]
        for x in sorted(set(left)):
            a=m['logic'].get(x,{})
            if a.get('role')!='trip' or not a.get('target'):continue
            for y in sorted(set(right)):
                b=m['logic'].get(y,{})
                if b.get('role')!='permit' or b.get('target')!=a['target']:continue
                if not (set(prop['refs'])&set(a['refs'])&set(b['refs'])):continue
                if any(q.get('behavior','comb')!='comb' or not q.get('supply') for q in (a,b)):continue
                if x in F.names(F.parse(b['expr'])):continue
                bindings.append((x,y))
        ensure(len(bindings)==1,'Нужны однозначные команды отключения и допуска одного аппарата · '+key)
        trip,permit=bindings[0]
        ensure(permit not in found,'Повтор разрешения · '+permit)
        found.add(permit)
        prove(m,permit,trip)
        yield key,trip,permit


def proposal(old,selected,receipt=None):
    from .panel_project import revise_logic
    from .panel_rules import join
    m=join(old)
    item=deepcopy(old)
    updates={}
    for key,x,y in pairs(m,selected):
        b=m['logic'][y]
        updated='('+b['expr']+') & ~'+x
        updates[y]=dict(expr=updated,refs=b['refs'])
        if receipt is not None:
            receipt.append(dict(property=key,trip=x,permit=y,target=b['target'],before=b['expr'],
                 after=updated,basis=digest(m['properties'][key]),static='unsat',physical_approval=False))
    revise_logic(old,item,updates)
    return item
