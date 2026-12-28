"""Issue-driven generation of *new* candidates. No changes to existing circuits."""
from __future__ import annotations
from copy import deepcopy

from . import formula as f, packing, library, recipes
from .common import digest


def reinforce(tree,m):
    """Use the drive contact and an extra check of the immediate upstream condition."""
    if tree[0] in ('no','nc'):
        n=tree[1]
        if n not in m['functions']:
            return tuple(tree)
        direct=f.simplify(f.normalize(f.parse(m['logic'][n]['expr']),tree[0]=='nc'))
        # Keep both conditions even if a Boolean simplifier could remove one.
        return f.flatten('&',[tuple(tree),direct])
    return f.flatten(tree[0],[reinforce(ch,m) for ch in tree[1:]])


def pick_times(m,plan,tree,row,next_row,strict):
    """Try fast dropout and later pickup on *changed* positive permissives.

    A candidate heuristic only. A rejected product or assignment cannot be
    reintroduced by this pass, and the new design is simulated independently.
    """
    coils=set(sig for k,sig in f.leaves(tree) if k=='no' and sig in m['inputs'])
    changed=[d for d in sorted(coils) if row[d]!=next_row[d]]
    available={d:packing.card_candidates(m,d,plan['goals']) for d in changed}
    limits={}
    floor=0
    for d in changed:
        if next_row[d] or not available[d]:
            continue
        times={k:library.delay(m['lib'][k],False)[1] for k in available[d]}
        best=min(times.values())
        floor=max(floor,best)
        limits[d]=[k for k,t in times.items()if t==best]
    for d in changed:
        if not next_row[d] or not available[d] or not floor:
            continue
        options=[k for k in available[d] if library.delay(m['lib'][k],True)[0]>=floor
                 and (not strict or library.delay(m['lib'][k],True)[0]>floor)]
        if options:
            limits[d]=options
    return {k:v for k,v in limits.items() if v!=available[k]}


def config(m,plan,omit=()):
    wire=recipes.emit(m,plan['trees'],plan.get('feeds'))
    result=packing.resource_input(m,wire,plan,omit)
    for k,scope in plan.get('narrow',{}).items():
        if k in result['codes']:
            result['codes'][k]=[p for p in result['codes'][k] if p in scope]
    if plan.get('pool_by_contact'):
        result['pool_by_contact']=plan['pool_by_contact']
    return result


def propose(m,base,waves,rows):
    allowed=m['options']['passes']
    focus=set(m['options']['focus'] or m['order'])
    changed={}
    timed={}
    for issue in waves['issues']:
        out=issue.get('output')
        if issue['reason'] not in ('transient','deadline') or out not in focus:
            continue
        event=waves['cases'][issue['case']]
        changed.setdefault(out,issue)
        if issue.get('phase')==1:
            timed.setdefault(out,(rows[event['row']]['inputs'],rows[event['next']]['inputs']))
    if not changed:
        return
    # Only generate topologies in the failing area. Share unchanged functions.
    for out,problem in sorted(changed.items()):
        alternatives=[]
        old=base['trees'][out]
        if 'feedback' in allowed:
            candidate=reinforce(old,m)
            if digest(candidate)!=digest(old) and len(f.leaves(candidate))<=32:
                alternatives.append((candidate,['feedback']))
        alternatives.append((old,[]))
        seen=set()
        for tree,method in alternatives:
            for flag in ([True,False,None] if 'balance' in allowed and out in timed else [None]):
                narrow=pick_times(m,base,tree,*timed[out],flag) if flag is not None else {}
                if not narrow and not method:
                    continue
                item=deepcopy(base)
                item['round']=1
                item['trees'][out]=tree
                if sum(len(f.leaves(v)) for v in item['trees'].values())>144:
                    continue
                item['narrow']=narrow
                item['tree_id']='T'+digest(item['trees'])[:12]
                code=digest([item['tree_id'],item['goals'],item['separate'],item['round'],narrow])
                if code in seen:
                    continue
                seen.add(code)
                item.update(id='V'+code[:14],parent=base['id'],focus=out,trigger=problem,
                            branches=method+(['balance'] if narrow else []))
                item['methods'][out]=list(item['methods'][out])+item['branches']
                yield item
