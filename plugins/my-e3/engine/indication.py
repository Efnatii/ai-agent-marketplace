"""Optional local optimization of unwanted indication pulses after verification."""
from __future__ import annotations
from copy import deepcopy
from collections import Counter
from itertools import combinations_with_replacement,product
from . import formula as f,library,packing
from .common import digest


def _negative(m,node,base):
    # For a normally closed branch, release makes the contact, pickup breaks it.
    choices=[]
    shared=Counter()
    if 'opposite' in m['options']['passes']:
        for out,tree in base['trees'].items():
            for j,(_,sig) in enumerate(f.leaves(tree),1):
                pool=base.get('pool_by_contact',{}).get(f'{out}.{j}',[])
                if len(pool)==1:
                    code=pool[0]
                    if len(m['lib'][code]['groups'])>1 and sig not in base['separate']:
                        shared[sig,code]=1
    for q in node[1:]:
        if q[0]!='nc' or q[1] not in m['inputs']:
            return None
        pool=[c for c in packing.card_candidates(m,q[1],base['goals']) if
              any(g[1] for g in m['lib'][c]['groups']) and 'alarm' in m['lib'][c]['functions']]
        if not pool or len(pool)>8:
            return None
        choices.append([(c,)for c in pool]+list(combinations_with_replacement(pool,2)))
    if len(choices)!=2:
        return None
    def edges(e):
        return (min(library.delay(m['lib'][c],False)[1]for c in e),
                max(library.delay(m['lib'][c],True)[0]for c in e))
    feasible=[]
    for x,y in product(*choices):
        if edges(x)[0]<=edges(y)[1] and edges(y)[0]<=edges(x)[1]:
            rank=(len(x)+len(y),sum(m['lib'][c]['mm']for c in (*x,*y)),x,y)
            if 'opposite' in m['options']['passes']:
                # Estimate additional housings. HiGHS will verify actual free groups.
                used=Counter((node[idx][1],c) for idx,codes in enumerate([x,y],1) for c in codes)
                extra=used-shared
                rank=(sum(m['lib'][c]['mm']*v for (_,c),v in extra.items()),
                      sum(m['lib'][c]['ma_typ']*v for (_,c),v in extra.items()),*rank)
            feasible.append(rank)
    if not feasible:
        return None
    x,y=min(feasible)[-2:]
    return ('|',*[node[1]]*len(x),*[node[2]]*len(y)),[*x,*y]


def _opposite(m,plan,focus):
    """Add a limited search on the two positions, never on arbitrary signals."""
    if 'opposite' not in m['options']['passes']:
        return
    mates={s:(d['signals'][1-i],d['ref']) for d in m['selectors'] if len(d['signals'])==2
           for i,s in enumerate(d['signals'])}
    constrained={g['input'] for g in m['guards']}
    def visit(t,start=1):
        if t[0] in ('nc','no'):
            return
        if (t[0]=='&' and len(t)==3 and t[1][0]=='no' and tuple(t[1])==tuple(t[2])
                and t[1][1] in mates and t[1][1] not in constrained):
            sig=t[1][1]
            other,ref=mates[sig]
            yield ('&',('nc',other),('no',sig)),start,sig,other,ref
        for j,sub in enumerate(t[1:],1):
            for tree,*where in visit(sub,start):
                yield (t[0],*t[1:j],tree,*t[j+1:]),*where
            start+=len(f.leaves(sub))
    def options(sig,out,k):
        return [c for c in packing.card_candidates(m,sig,plan['goals'])
                if m['functions'][out]['role'] in m['lib'][c]['functions']
                and any(g[k] for g in m['lib'][c]['groups'])]
    for out in sorted(focus):
        for tree,i,sig,other,ref in visit(plan['trees'][out]):
            keys=[f'{out}.{i+j}'for j in range(2)]
            prior=[plan['pool_by_contact'].get(k,[])for k in keys]
            if not all(len(q)==1 for q in prior):
                continue
            before=[m['lib'][q[0]]for q in prior]
            # Preserve a quick opening and try narrower closing paths. The full
            # checker decides actual timing, shared use, faults and rail current.
            cutoff=min(library.delay(q,False)[1]for q in before)
            span=sum(q['mm'] for q in before)
            pairs=[]
            for nc,no in product(options(other,out,1),options(sig,out,2)):
                fast,slow=m['lib'][nc],m['lib'][no]
                if library.delay(fast,True)[1]>cutoff or fast['mm']+slow['mm']>=span:
                    continue
                pairs.append((-library.delay(slow,True)[0],fast['ma_typ']+slow['ma_typ'],nc,no))
            reverse=[]
            for nc,no in product(options(other,out,1),options(sig,out,2)):
                slow,fast=m['lib'][nc],m['lib'][no]
                if library.delay(fast,False)[1]>cutoff or fast['mm']+slow['mm']>span:
                    continue
                reverse.append((-library.delay(slow,False)[0],fast['ma_typ']+slow['ma_typ'],nc,no))
            seen=set()
            for _,_,nc,no in sorted(reverse)[:1]+sorted(pairs)[:2]:
                if (nc,no) in seen:continue
                seen.add((nc,no))
                result=deepcopy(plan)
                result['trees'][out]=tree
                result['methods'][out].append('opposite')
                result['pool_by_contact'].update({keys[0]:[nc],keys[1]:[no]})
                result['trigger'].update(selector=ref,direct=sig,inverse=other)
                result['branches'].append('opposite')
                result['focus']=','.join(sorted(set(result['focus'].split(','))|{out}))
                yield result


def reduce(m,base,checked,record):
    opt=m['options']
    if 'quiet' not in opt['passes'] or checked['state'] not in ('passed','open') or not checked['warnings']:
        return []
    focus=set(opt['focus'] or m['order'])
    selected={s:[k for k in d['signals']if k!=s] for d in m['selectors'] for s in d['signals']}
    child=deepcopy(base)
    zones=[]
    proposals=[]
    def capture():
        plan=deepcopy(child)
        key=digest([plan['trees'],plan['pool_by_contact'],plan.get('feeds',{}),plan['separate'],plan['goals']])
        plan.update(id='V'+key[:14],tree_id='T'+digest([plan['trees'],plan.get('feeds',{})])[:12],
                    parent=base['id'],trigger=dict(reason='indication',warnings=checked['warnings']),
                    focus=','.join(zones),branches=['quiet'],round=1)
        if sum(len(f.leaves(v)) for v in plan['trees'].values())<=144:
            proposals.append(plan)
    child.setdefault('pool_by_contact',{})
    for negative in (False,True):
        changed=False
        for out in sorted(focus):
            if m['functions'][out]['role']!='alarm' or out not in record.get('notes_by',{}):
                continue
            t=base['trees'][out]
            guard=None
            if negative:
                if t[0]=='|':
                    guard=_negative(m,t,base)
            else:
                # Add the complementary position check at the indicator only.
                items=[t] if t[0]=='no' else t[1:] if t[0]=='&'else []
                blockers=sorted({v for c in items if c[0]=='no' for v in selected.get(c[1],[])})
                if blockers:
                    p=('&',t,*[('nc',v)for v in blockers])
                    guard=p,[]
            if guard:
                tree,pool=guard
                child['trees'][out]=tree
                child['methods'][out]=[*child['methods'][out],'quiet']
                for j,c in enumerate(pool,1):
                    child['pool_by_contact'][f'{out}.{j}']=[c]
                zones.append(out)
                changed=True
        if changed:
            capture()
    if proposals:
        for item in _opposite(m,proposals[-1],focus):
            key=digest([item['trees'],item['pool_by_contact'],item.get('feeds',{}),item['separate'],item['goals']])
            item.update(id='V'+key[:14],tree_id='T'+digest([item['trees'],item.get('feeds',{})])[:12])
            proposals.append(item)
            if len(proposals)>=5:break
    return proposals
