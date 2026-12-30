"""Undirected switching networks whose complete truth table is too large to store."""
from collections import defaultdict
from time import monotonic

import z3

from . import formal,formula


def reachability(edges,start,end,env):
    # Reaching either end of a closed contact energises the other. Any reachable
    # node has a simple path of length at most |V|-1, including cyclic networks.
    graph=defaultdict(list)
    for p in edges:
        a,b=p['left'],p['right']
        key=env[p['drive']]
        enabled=key if p['kind']=='no' else z3.Not(key)
        graph[a].append((b,enabled))
        graph[b].append((a,enabled))
    active={start:z3.BoolVal(True)}
    todo={start}
    # Each step uses the previous round only. Unpowered cycles cannot bootstrap.
    for _ in range(max(len(graph)-1,0)):
        updates=defaultdict(list)
        for k in sorted(todo):
            if k==end:continue
            for node,guard in graph[k]:
                if node!=start:updates[node].append(z3.And(active[k],guard))
        todo=set()
        for k,terms in updates.items():
            previous=active.get(k,z3.BoolVal(False))
            next_=z3.simplify(z3.Or(previous,*terms))
            if not previous.eq(next_):
                active[k]=next_
                todo.add(k)
        if not todo:break
    return active.get(end,z3.BoolVal(False))


def prove(name,branch,names,items,start,end,expected,*,seconds=5):
    from .panel_control import closed,traverses
    env={k:z3.Bool(k)for k in names}
    incoming=reachability(items,start,end,env)
    expression=formal.expr(expected,env)
    solver=z3.Solver()
    until=monotonic()+seconds

    def ask(term):
        timeout=int((until-monotonic())*1000)
        if timeout<1:return 'unknown'
        solver.set(timeout=timeout,random_seed=0)
        return str(solver.check(term))
    verdict=ask(incoming!=expression)
    witness=None
    if verdict=='sat':
        answer=solver.model()
        example={k:z3.is_true(answer.eval(v,model_completion=True))for k,v in env.items()}
        actual=bool(traverses(closed(items,example),start,end))
        want=bool(formula.ref(expected,example))
        if want==actual:
            verdict='disagreement'
        else:witness=dict(inputs=example,expected=want,actual=actual)
    influence={}
    # A timeout says nothing about the absence of an influence.
    for k,v in env.items():
        first=z3.substitute(incoming,(v,z3.BoolVal(False)))
        second=z3.substitute(incoming,(v,z3.BoolVal(True)))
        influence[k]={'sat':True,'unsat':False}.get(ask(first!=second))
    return dict(name=name,branch=branch,inputs=names,rows=0,active=None,failed=None,
                nominal_space='2^'+str(len(names)),method='symbolic_conduction',solver=verdict,
                counterexample=witness,influence=influence,passed=verdict=='unsat')
