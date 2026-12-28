"""Alternative topologies. Branches are reusable derivations, not mutable schematics."""
from __future__ import annotations
from collections import defaultdict
from itertools import product
import random

from . import formula as f
from .common import digest,ensure,canonical


def recipes_for(expr,guards,allowed):
    raw=f.normalize(f.parse(expr))
    compact=f.simplify(raw)
    kinds={'direct':raw,'factor':compact}
    if 'expand' in allowed:
        try:
            kinds['expand']=f.expand(raw)
        except OverflowError:
            kinds['expand']=None
    if guards:
        guarded=compact
        duplicated=compact
        for sig in sorted({a['input'] for a in guards}):
            guarded=f.flatten('&',[guarded,('no',sig)])
            duplicated=f.duplicate(duplicated,sig)
        kinds['guard']=guarded
        kinds['duplicate']=duplicated
    # Guards are irrelevant to unrelated outputs. A base realization is still needed.
    use=[k for k in allowed if k in kinds]
    if not use:
        use=['direct']
    unique={}
    omissions=[]
    for key in use:
        node=kinds[key]
        if not node or len(f.leaves(node))>32:
            omissions.append(dict(recipe=key,cause='expression_limit'))
            continue
        entry=unique.setdefault(digest(node),dict(tree=node,methods=[]))
        entry['methods'].append(key)
    return dict(candidates=list(unique.values()),omitted=omissions)


def topology_options(m,locals_by_name):
    """Explore shared default and single-zone changes before cross products."""
    order=m['order']
    rng=random.Random(m['options']['seed'])
    focus=set(m['options']['focus'] or order)
    pools={}
    for name in order:
        pool=list(locals_by_name[name]['candidates'])
        if not pool:
            return [],0
        pool.sort(key=lambda z:(
            not bool({'guard','duplicate'}.intersection(z['methods'])),
            len(f.leaves(z['tree'])),digest(z['tree'])))
        if name not in focus:
            pool=pool[:1]
        pools[name]=pool
    limits=[len(pools[k])for k in order]
    all_count=1
    for v in limits:
        all_count*=v
    zero=[0]*len(order)
    todo=[tuple(zero)]
    singles=[]
    for i,n in enumerate(limits):
        for j in range(1,n):
            v=zero.copy()
            v[i]=j
            singles.append(tuple(v))
    rng.shuffle(singles)
    todo+=singles
    budget=m['options']['budget']
    for value in product(*(range(n)for n in limits)):
        if len(todo)>=budget:
            break
        if value not in todo:
            todo.append(value)
    results=[]
    for sequence in todo[:budget]:
        chosen={k:pools[k][j] for k,j in zip(order,sequence)}
        trees={k:x['tree'] for k,x in chosen.items()}
        methods={k:x['methods'] for k,x in chosen.items()}
        results.append(dict(tree_id='T'+digest(trees)[:12],trees=trees,methods=methods))
    return results,all_count


def requests(m,local):
    opt=m['options']
    plans,topCount=topology_options(m,local)
    seed=opt['seed']
    order=list(dict.fromkeys(['priority',*opt['explore']]))
    if len(order)>2:
        rest=order[1:]
        random.Random(seed).shuffle(rest)
        order=[order[0],*rest]
    merged={}
    for r in range(opt['rounds']):
        for engine in order:
            for plan in plans:
                goals=list(opt['objectives'])
                if engine not in ('priority','separate'):
                    goals=[engine]+[k for k in goals if k!=engine]
                divided=set(opt['separate'])
                divided.update(a['signal']for a in m['hardware'] if a['separate'])
                # Output-specific mechanism guards are applied to the emitted wiring in packing.
                if engine=='separate':
                    targets=set(opt['focus'] or m['order'])
                    divided.update(d[1] for name,v in plan['trees'].items() if name in targets for d in f.leaves(v))
                slot=r+1
                code=digest([plan['tree_id'],goals,sorted(divided),slot])
                # A second pass requests a distinct feasible equipment combination.
                item=merged.setdefault(code,dict(**plan,id='V'+code[:14],round=slot,goals=goals,
                                                 separate=sorted(divided),branches=[]))
                item['branches'].append(engine)
    pool=list(merged.values())
    # Do not open a new round at the expense of its first solution.
    return pool[:opt['budget']],dict(topologies=topCount,generated=len(plans),branches_before_cap=len(pool),
                                    tested=len(pool[:opt['budget']]),limited=topCount>len(plans)or len(pool)>opt['budget'])


def emit(m,trees,feeds=None):
    """Make endpoints first. Assign terminals only after the resource solve."""
    feeds=dict(feeds or {})
    contacts=[]
    shapes={}
    for out in sorted(trees):
        idx=0
        joint=0
        def term(t,left,right):
            nonlocal idx,joint
            if t[0] in ('no','nc'):
                idx+=1
                key=f'{out}.{idx}'
                entry=dict(id=key,owner=out,drive=t[1],kind=t[0],left=left,right=right,
                           role=m['functions'][out]['role'])
                contacts.append(entry)
                return key
            children=[]
            if t[0]=='&':
                nodes=[left]
                for _ in t[1:-1]:
                    joint+=1
                    nodes.append(f'N.{out}.{joint}')
                nodes.append(right)
                for j,c in enumerate(t[1:]):
                    children.append(term(c,nodes[j],nodes[j+1]))
            elif t[0]=='|':
                children=[term(c,left,right)for c in t[1:]]
            else:
                raise ValueError('Неизвестная топология')
            return [t[0],*children]
        name=feeds.get(out)
        ensure(name is None or (name in m['order'] and m['order'].index(name)<m['order'].index(out)),
               'Выход питается от последующего каскада')
        shapes[out]=term(trees[out],'Y.'+name if name else '24V','Y.'+out)
    ensure(len(contacts)<=144,'Более 144 контактных групп в одном вычислительном блоке')
    return dict(contacts=contacts,shapes=shapes,feeds=feeds)
