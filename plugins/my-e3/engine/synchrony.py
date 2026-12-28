"""Search timing-compatible implementations without editing any generated net."""
from __future__ import annotations
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import combinations, combinations_with_replacement
from math import prod
import z3

from . import formula as f,library,packing
from .common import digest

def _subject(m,node,forbidden):
    return (node[0]=='no' and node[1] in m['functions'] and node[1] not in forbidden)


def _plug(node,up,m,forbidden):
    if node[0] in ('no','nc'):
        return up[node[1]] if _subject(m,node,forbidden) else node
    return f.flatten(node[0],[_plug(x,up,m,forbidden) for x in node[1:]])


def split(m,plan,mode):
    """A series dependency can feed a branch. Never do that across a disjunction."""
    forbidden={q['signal']for q in m['hardware']}|set(plan['separate'])|set(m['options']['products'])|set(m['options']['families'])
    focus=set(m['options']['focus'] or m['order'])
    feeds={}
    local={}
    expanded={}
    for name in m['order']:
        tree=plan['trees'][name]
        if mode=='cascade' and name in focus and tree[0]=='&' and len(tree)>2:
            choices=[v for v in tree[1:] if _subject(m,v,forbidden)]
            if choices:
                source=max(choices,key=lambda q:(len(m['successors'][q[1]]),q[1]))
                rest=list(tree[1:])
                rest.remove(source)
                tree=f.flatten('&',rest)
                feeds[name]=source[1]
        elif mode=='substitute' and name in focus and m['functions'][name]['role']!='alarm':
            tree=_plug(tree,expanded,m,forbidden)
        if len(f.leaves(tree))>32:
            return None
        local[name]=tree
        expanded[name]=f.flatten('&',[expanded[feeds[name]],tree]) if name in feeds else tree
    return local,expanded,feeds


def _simple(t):
    if t[0] in ('no','nc'):
        return tuple(t)
    return f.flatten(t[0],[_simple(x) for x in t[1:]],True)


def _pairs(t,order):
    if t[0] in ('no','nc'):
        return {tuple(t)}
    sets=[_pairs(x,order) for x in t[1:]]
    for a,b in combinations(sets,2):
        for u in a:
            for v in b:
                if u[1]!=v[1]:
                    order.add((t[0],*sorted([u,v])))
    return set().union(*sets)


def _bounds(card,kind):
    close=library.delay(card,kind=='no')
    opening=library.delay(card,kind=='nc')
    if card.get('time_basis')=='upper':
        close[0]=opening[0]=.001
    return tuple(round(x*1000)for x in close+opening)


def _domain(m,plan,kind,sig,required,roles):
    valid=[]
    for name in packing.card_candidates(m,sig,plan['goals']):
        card=m['lib'][name]
        if not set(roles)<=set(card['functions']) or not any(group[2 if kind=='no' else 1]for group in card['groups']):
            continue
        valid.append(name)
    if not valid or len(valid)>12 or required>2:
        return []
    offers=([(x,) for x in valid] if required==1 else [])+list(combinations_with_replacement(valid,2))
    options=[]
    for combo in offers:
        limits=[_bounds(m['lib'][key],kind) for key in combo]
        # Series contacts. Closing needs both, opening needs either one.
        rise=tuple(max(v[i]for v in limits) for i in (0,1))
        fall=tuple(min(v[i]for v in limits) for i in (2,3))
        width=sum(round(10*m['lib'][x]['mm']) for x in combo)
        options.append((combo,rise+fall,width))
    return options


def _constraint_pick(m,plan,expanded,work,margin_us,amps=False):
    multiplicity=defaultdict(int)
    roles=defaultdict(set)
    occurrence=Counter()
    order=set()
    for who in work:
        tree=expanded[who]
        flat=f.leaves(tree)
        for pole,qty in Counter(tuple(q) for q in flat).items():
            multiplicity[pole]=max(multiplicity[pole],qty)
            roles[pole].add(m['functions'][who]['role'])
            occurrence[pole]+=1
        _pairs(_simple(tree),order)
    if not order or any(k[1] not in m['inputs'] for k in roles):
        return None
    solver=z3.Optimize()
    solver.set(timeout=2800)
    choices={}
    stamps={}
    a=[]
    b=[]
    current=[]
    for i,key in enumerate(sorted(roles)):
        kind,sig=key
        pool=_domain(m,plan,kind,sig,multiplicity[key],roles[key])
        if not pool:
            return None
        tokens=[z3.Bool(f'choice_{i}_{k}')for k in range(len(pool))]
        choices[key]=(tokens,pool)
        solver.add(z3.PbEq([(x,1)for x in tokens],1))
        def pick(fn):
            return z3.Sum([z3.If(var,fn(v),0)for var,v in zip(tokens,pool)])
        stamps[key]=[pick(lambda v:v[1][k]) for k in range(4)]
        a.append(occurrence[key]*pick(lambda v:len(v[0])))
        b.append(occurrence[key]*pick(lambda v:v[2]))
        if amps:
            current.append(occurrence[key]*pick(lambda v:sum(round(1000*m['lib'][c]['ma_typ'])for c in v[0])))
    for op,p,q in sorted(order):
        r,s=stamps[p],stamps[q]
        if op=='&':
            solver.add(r[3]+margin_us<=s[0],s[3]+margin_us<=r[0])
        else:
            solver.add(r[1]+margin_us<=s[2],s[1]+margin_us<=r[2])
    solver.minimize(z3.Sum(a))
    if current:
        solver.minimize(z3.Sum(current))
    solver.minimize(z3.Sum(b))
    for key,(tokens,options) in sorted(choices.items()):
        solver.minimize(z3.Sum([z3.If(v,i,0) for i,v in enumerate(tokens)]))
    status=solver.check()
    if status!=z3.sat:
        return {'status':str(status),'margin_us':margin_us}
    model=solver.model()
    slots={}
    for key,(tokens,options) in choices.items():
        slots[key]=next(option[0] for x,option in zip(tokens,options) if z3.is_true(model.eval(x)))
    return dict(status='sat',margin_us=margin_us,slots=slots,relations=len(order))


def _make(tree,slots):
    if tree[0] in ('no','nc'):
        p=slots[tuple(tree)]
        t=tuple(tree) if len(p)==1 else ('&',*[tuple(tree)]*len(p))
        return t,list(p)
    groups=[_make(t,slots) for t in tree[1:]]
    return (tree[0],*[k for k,_ in groups]),[p for _,seq in groups for p in seq]


def proposals(m,base,trigger):
    """Return a bounded list of hypotheses and every failed matching attempt."""
    allowed=m['options']['passes']
    focus=set(m['options']['focus'] or m['order'])
    safety=sorted(k for k in focus if m['functions'][k]['role']!='alarm')
    items=[]
    log=[]
    seen=set()
    for mode in ('cascade','substitute','own'):
        if mode!='own' and mode not in allowed:
            continue
        shape=split(m,base,mode)
        if not shape:
            log.append(dict(mode=mode,status='size_limit'))
            continue
        local,expanded,feeds=shape
        if mode!='own' and not feeds and digest(local)==digest(base['trees']):
            continue
        target=max([1000]+[rule['minimum_us']+2*rule['tolerance_us']+rule['skew_us']
                             for rule in m.get('separation',[])])
        tries=[(target,False),(0,False)] if 'synchronize' in allowed else []
        if tries and 'opposite' in allowed and any(len(q['signals'])==2 for q in m['selectors']):
            tries.insert(1,(target,True))
        if feeds:tries.append((None,False))
        for edge,amps in tries:
            item=deepcopy(base)
            # An exclusion refers to assignments of the original topology only.
            item.pop('excluded',None)
            item.update(feeds=feeds,trees=deepcopy(local),pool_by_contact={},round=1,parent=base['id'],trigger=trigger,
                        focus=','.join(safety),branches=[] if mode=='own' else [mode])
            if edge is not None:
                result=_constraint_pick(m,base,expanded,safety,edge,amps)
                if result is None:
                    log.append(dict(mode=mode,status='not_applicable',margin_us=edge))
                    break
                log.append(dict(mode=mode,criterion='coil_ma' if amps else 'width',
                                **{k:v for k,v in result.items() if k!='slots'}))
                if result['status']!='sat':
                    continue
                item['branches'].append('synchronize')
                item['edge_margin_us']=edge
                for out in safety:
                    tree,codes=_make(_simple(local[out]),result['slots'])
                    item['trees'][out]=tree
                    item['pool_by_contact'].update({f'{out}.{j}':[code] for j,code in enumerate(codes,1)})
            if sum(len(f.leaves(v))for v in item['trees'].values())>144:
                log.append(dict(mode=mode,status='size_limit'))
                continue
            for out,tree in item['trees'].items():
                if out in feeds or digest(tree)!=digest(base['trees'][out]) or (out in safety and edge is not None):
                    item['methods'][out]+=item['branches']
            shape_id=digest([item['trees'],feeds])
            code=digest([shape_id,base['goals'],base['separate'],item['pool_by_contact']])
            if code in seen:
                continue
            seen.add(code)
            item.update(tree_id='T'+shape_id[:12],id='V'+code[:14])
            items.append(item)
    return dict(items=items,log=log)
