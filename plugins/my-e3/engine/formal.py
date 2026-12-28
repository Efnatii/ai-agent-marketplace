"""Independent requirement truth tables and bounded symbolic equivalence."""
from __future__ import annotations
from itertools import product
import z3

from . import formula
from .common import ensure


def states(m):
    for inputs in product([False,True],repeat=len(m['inputs'])):
        v=dict(zip(m['inputs'],inputs))
        if all(sum(v[n] for n in mode['signals'])==1 for mode in m['selectors']):
            yield v


def evaluate(m,sources,reference=True):
    values=dict(sources)
    for name in m['expected_order'] if reference else m['order']:
        body=m['functions'][name] if reference else m['logic'][name]
        values[name]=formula.ref(formula.parse(body['expr']),values)
    return {n:values[n] for n in m['order']}


def expr(term,values):
    if isinstance(term,str):
        return values[term]
    op=term[0]
    if op=='!':
        return z3.Not(expr(term[1],values))
    if op in ('no','nc'):
        x=values[term[1]]
        return x if op=='no' else z3.Not(x)
    fn=z3.And if op=='&' else z3.Or
    return fn(*[expr(c,values) for c in term[1:]])


def _all(m,primary,reference,trees=None):
    values=dict(primary)
    for out in m['expected_order'] if reference else m['order']:
        nodes=m['functions'] if reference else m['logic']
        term=trees[out] if trees is not None else formula.parse(nodes[out]['expr'])
        values[out]=expr(term,values)
    return values


def setup(m):
    sources={n:z3.Bool('port.'+n) for n in m['inputs']}
    s=z3.Solver()
    s.set(timeout=2500)
    for rule in m['selectors']:
        s.add(z3.PbEq([(sources[q],1)for q in rule['signals']],1))
    ensure(s.check()==z3.sat,'Нет разрешённых комбинаций входов')
    return sources,s


def prove(s,violation,sources):
    s.push()
    try:
        s.add(violation)
        result=s.check()
        witness=None
        if result==z3.sat:
            # Lexicographically first model makes replay independent of solver heuristics.
            witness={}
            for key in sorted(sources):
                trial=s.check(z3.Not(sources[key]))
                if trial==z3.unknown:
                    return dict(ok=False,status='unknown',witness=None)
                value=trial==z3.unsat
                witness[key]=value
                s.add(sources[key]==value)
        return dict(ok=result==z3.unsat,status=str(result),witness=witness)
    finally:
        s.pop()


def requirements(m):
    x,s=setup(m)
    want=_all(m,x,True)
    proposed=_all(m,x,False)
    table=[dict(inputs=a,expected=evaluate(m,a),actual=evaluate(m,a,False)) for a in states(m)]
    ensure(table,'Пустая таблица входов')
    rows=[]
    for out in m['order']:
        check=prove(s,want[out]!=proposed[out],x)
        bad=next((u for u in table if u['expected'][out]!=u['actual'][out]),None)
        ensure(check['status']=='unknown' or check['ok']==(bad is None),'Z3 и перебор разошлись для '+out)
        rows.append(dict(ref=m['functions'][out]['ref'],output=out,kind='equivalence',
                         active=sum(t['expected'][out] for t in table),**check))
    for rule in m['guards']:
        cond=z3.And(want[rule['output']],z3.Not(x[rule['input']]))
        rows.append(dict(ref=rule['ref'],output=rule['output'],kind='required_enable',**prove(s,cond,x)))
    for rule in m['mutex']:
        a=[want[key] for key in rule['outputs']]
        rows.append(dict(ref=rule['ref'],outputs=rule['outputs'],kind='mutex',
                         **prove(s,z3.Not(z3.AtMost(*a,1)),x)))
    return dict(ok=all(q['ok']for q in rows),checks=rows,rows=table,count=len(table),
                solver='Z3 '+z3.get_version_string())


def topology(m,trees):
    x,s=setup(m)
    want=_all(m,x,True)
    circuit=_all(m,x,False,trees)
    return {k:prove(s,want[k]!=circuit[k],x)for k in m['order']}


def prove_pins(m,net):
    """Read the *actual assigned two-terminal groups* as an undirected reachability problem.

    For each output, a fixed point over |nodes| - 1 edges handles links in
    either direction. No synthesized Boolean expression is used as a path.
    """
    x,s=setup(m)
    want=_all(m,x,True)
    result={}
    values=dict(x)
    for name in m['order']:
        contacts=[q for q in net['contacts'] if q['owner']==name]
        source=net.get('feeds',{}).get(name)
        seen={'Y.'+source:values[source]} if source else {'24V':z3.BoolVal(True)}
        names=sorted({p[k] for p in contacts for k in ('left','right')})
        active={}
        for q in contacts:
            v=values[net['devices'][q['relay']]['drive']]
            active[q['id']]=v if q['kind']=='no' else z3.Not(v)
        for step in range(max(0,len(names)-1)):
            additions={n:[seen.get(n,z3.BoolVal(False))]for n in names}
            for q in contacts:
                u,v=q['left'],q['right']
                for a,b in ((u,v),(v,u)):
                    if a in seen:
                        additions[b].append(z3.And(seen[a],active[q['id']]))
            seen={p:z3.simplify(z3.Or(*a)) for p,a in additions.items()}
        values[name]=seen.get('Y.'+name,z3.BoolVal(False))
        result[name]=prove(s,want[name]!=values[name],x)
    return result
