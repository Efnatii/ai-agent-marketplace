"""Independent, bidirectional comparison of the emitted physical contact paths.

Tests in the project are not used to construct the Boolean proof. At a fixed
instant every rail may disappear independently. The feedback from a mechanical
contact follows its winding supply, polarity and contact type. Actuator delay,
common mode failure, and unmodelled leakage must be assessed separately.
"""
from collections import defaultdict
from functools import lru_cache
from itertools import combinations

import z3

from .common import digest,ensure
from .panel_control import query
from .panel_wired import Compiled


def path(condition, edges, value):
    """Undirected connectivity over the two poles of every active connection.

    Eliminate an internal vertex v by connecting each pair of neighbours
    a,b with live[a,v] AND live[v,b], in parallel with live[a,b]. Every
    conductive walk has a simple path, so using v once preserves all
    possible paths even for bridges, rings and reverse feeds. The same
    Boolean variable is shared by all contacts driven by one actuator.
    """
    source,end,rail,_=condition
    active=z3.BoolVal(True) if rail=='DRY' else value(rail)
    if source==end:
        return active
    graph={source:{},end:{}}
    def join(a,b,term):
        if a==b:return
        before=graph.setdefault(a,{}).get(b)
        if before is not None:
            term=z3.Or(before,term)
        graph[a][b]=graph.setdefault(b,{})[a]=term
    for a,b,driver,supply,inverted,make in edges:
        level=value(driver)
        if inverted:
            level=z3.Not(level)
        if supply:
            level=z3.And(level,value(supply))
        join(a,b,level if make else z3.Not(level))
    todo=set(graph)-{source,end}
    while todo:
        v=min(todo,key=lambda n:(len(graph[n]),str(n)))
        todo.remove(v)
        links=graph.pop(v)
        for a in links:
            del graph[a][v]
        for (a,x),(b,y) in combinations(links.items(),2):
            join(a,b,z3.And(x,y))
    return z3.simplify(z3.And(active,graph[source].get(end,False)))


def proof_footprint(c,slot,expanded):
    """Exact closed Boolean dependency of a slot within a single search.

    Contact endpoints, power, polarity and drive are all part of each leg.
    A retained signal is a free Boolean. Follow only expanded origins and
    composite instruments, exactly as reader() does below. No Z3 object, SAT
    example or unknown result is retained. Keep the final replay independent.
    """
    slots=set()
    devices={}
    seen=set()
    todo=[slot]
    while todo:
        node=todo.pop()
        if node in slots:continue
        ensure(node in c.conditions,'Нет цепи для подстановки '+node[0])
        slots.add(node)
        queue=list(c.conditions[node][3])
        while queue:
            n=queue.pop()
            if n in seen:continue
            seen.add(n)
            if n in c.instruments:
                obj=c.instruments[n]
                devices[n]=obj['method'],tuple(obj['inputs'])
                queue.extend(obj['inputs'])
            elif n in expanded:
                todo.append((n,'SET'))
    return (slot,tuple((k,c.conditions[k],c.legs[k]) for k in sorted(slots)),
            tuple(sorted(devices.items())))


def compare(model,before,after,absorbed=(),inserted=(),*,proven=None):
    """Prove every retained set/reset/trigger path. A new hidden relay
    can only be evaluated from the emitted contacts feeding its own coil.
    """
    left,right=Compiled(model,before),Compiled(model,after)
    hidden=(frozenset(absorbed),frozenset(inserted))
    def kept(p,drop):
        return {key for key in p.conditions if key[0] not in drop}
    old,new=kept(left,hidden[0]),kept(right,hidden[1])
    missing=sorted(old^new)
    same_payloads=left.protocols==right.protocols and all(r['formula_verified'] for r in right.protocols.values())
    valid=same_payloads and all((x,'SET') in pack.conditions and pack.rows[x].get('behavior')=='comb'
              and pack.rows[x].get('closed_supply') and pack.rows[x]['supply']!='DRY'
              for pack,terms in zip((left,right),hidden) for x in terms)
    names={}
    def reader(c,expand):
        busy=set()
        @lru_cache(None)
        def value(k):
            if k in c.instruments:
                obj=c.instruments[k]
                ensure(obj['method']=='all' and obj['inputs'] and all(z in model['inputs'] for z in obj['inputs']),
                       'Потерян измерительный вход прибора '+k)
                return z3.And(*(value(x) for x in obj['inputs']))
            if k not in expand:
                if k not in names:names[k]=z3.Bool(k)
                return names[k]
            ensure(k not in busy and (k,'SET') in c.conditions,'Неполная цепь промежуточного условия '+k)
            busy.add(k)
            val=expr((k,'SET'))
            busy.remove(k)
            return val
        def expr(slot):
            return path(c.conditions[slot],c.legs[slot],value)
        return expr
    first,second=reader(left,hidden[0]),reader(right,hidden[1])
    def signature(c,key):
        return (c.conditions[key],c.legs[key])
    unchanged=0
    proofs=[]
    for key in sorted(old&new):
        a,b=signature(left,key),signature(right,key)
        if a==b and not (set(a[0][3]) & (hidden[0]|hidden[1]|left.instruments.keys()|right.instruments.keys())):
            unchanged+=1
            continue
        memo=None
        if proven is not None:
            memo=(proof_footprint(left,key,hidden[0]),proof_footprint(right,key,hidden[1]))
        if memo is not None and memo in proven:
            status,ex='unsat',{}
        else:
            lhs,rhs=first(key),second(key)
            status,ex=query(lhs!=rhs,names)
            if memo is not None and status=='unsat' and len(proven)<16384:
                proven.add(memo)
        proofs.append(dict(signal=key[0],leg=key[1],before=digest(a),after=digest(b),
                           status=status,passed=status=='unsat',counterexample=ex))
    # The consumers can mask a missing source. Prove the newly energised
    # intermediate as a separate port, even when all downstream paths agree.
    factors=[]
    if hidden[1]:
        from . import formula as F, formal
        from .panel_synthesis import expander
        from .panel_control import body
        free=hidden[0]|{q['signal'] for q in before.get('embedded',())}
        expand=expander(model['logic'],frozenset(free),include_supply=True)
        for node in sorted(hidden[1]):
            if (node,'SET') not in right.conditions:continue
            rule=model['logic'][node]
            rail=right.rows[node]['supply']
            ref=expand(body(node,dict(rule,expr=rule.get('intent',rule['expr']))))
            spec=('&',rail,ref)
            measured=second((node,'SET'))
            inputs=F.names(spec)|{x for key in right.closure((node,'SET'))
                                   for x in right.conditions[key][3] if x not in hidden[1]}
            env={x:z3.Bool(x) for x in sorted(inputs)}
            status,ex=query(measured!=formal.expr(spec,env),env)
            factors.append(dict(signal=node,rail=rail,expected=digest(spec),inputs=sorted(inputs),
                                passed=status=='unsat',status=status,counterexample=ex))
    def connected(info,removed):
        uses=defaultdict(set)
        for (node,_),edges in info.legs.items():
            for e in edges:uses[e[2]].add(node)
        reached={}
        for n in sorted(removed):
            frontier=[n]
            seen=set()
            while frontier:
                k=frontier.pop()
                if k in seen:continue
                seen.add(k)
                if k in removed:frontier.extend(uses[k])
            reached[n]=sorted(seen-removed)
        return reached
    consumers={**connected(left,hidden[0]),**connected(right,hidden[1])}
    affected={x['signal'] for x in proofs}
    passed=bool(old and not missing and valid and all(x['passed'] for x in proofs)
                and len(factors)==len(hidden[1]) and all(x['passed'] for x in factors)
                and all(group and set(group)<=affected for group in consumers.values()))
    return dict(passed=passed,missing=[list(x) for x in missing],valid=valid,identical=unchanged,intermediates=factors,
                compared=len(proofs),consumers=consumers,proofs=proofs,
                scope='Статика на границах сохранённых ветвей. Отпадание питания учитывается. Задержки и отказы проверяются отдельно.')


def certificates(changes,witnesses,pack):
    """A factored expression has no physical output pin of its own.
    A witness for one consumer cannot cover the remaining consumers.
    """
    if not changes['passed']:
        return {}
    rows=defaultdict(list)
    contacts={p['id']:p for p in pack['wire_contacts']}
    result={}
    for row in witnesses:rows[row['signal']].append(row)
    for name,targets in sorted(changes['consumers'].items()):
        examples=rows[name]
        reached=sorted({e['output'] for e in examples if e['matched']})
        physical=sorted({key for e in examples for key in e['contacts']})
        if (reached!=targets or not physical or not all(q['matched'] and q['contacts'] for q in examples)
                or not all(k in contacts and contacts[k]['owner'] for k in physical)):
            continue
        result[name]=dict(kind='embedded',targets=reached,contacts=physical,independent_terminal=False,
                          branches=len(examples),checked_levels=[0,1],equivalence=digest(changes),
                          scope='Функция реализована в перечисленных цепях. Отдельного выхода нет.')
    return result


def same_traces(before,after):
    result={}
    for stage in ('scenarios','bench'):
        a,b=({x['id']:x for x in v.get(stage,[])} for v in (before,after))
        changed=sorted(i for i in a.keys()|b.keys() if a.get(i)!=b.get(i))
        result[stage]=dict(count=len(a),after=len(b),changed=changed,identical=not changed)
    return result
