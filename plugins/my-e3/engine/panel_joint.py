"""Explain missing static comparisons. A formal pair is never a measured pair."""
from __future__ import annotations
import numpy as np
import z3
from scipy.spatial import cKDTree


def closest(values,cols,source,sink,others):
    """Minimise changed *other* direct inputs in two distinct observations.

    Only pairs that change both ports are eligible. Preserve the first actual
    row for each projection, then break all ties by the two original indices.
    """
    groups={(i,j):{} for i in (0,1) for j in (0,1)}
    left,right=cols[source],cols[sink]
    locked=[cols[x] for x in others]
    for i,row in enumerate(values):
        groups[row[left],row[right]].setdefault(tuple(row[k] for k in locked),i)
    best=None
    for old in (0,1):
        before=groups[0,old]
        after=groups[1,1-old]
        if not before or not after:continue
        if not others:return (0,min(before.values()),min(after.values()))
        a,b=np.asarray(list(before),dtype=np.int16),np.asarray(list(after),dtype=np.int16)
        # Exact L1 is the number of changed bits. The raw nearest-neighbour
        # index is not used, as equal distances can occur in different orders.
        dist,_=cKDTree(b).query(a,k=1,p=1,eps=0)
        i=int(np.argmin(dist))
        j=int(np.argmin(np.count_nonzero(b!=a[i],axis=1)))
        entry=(int(dist[i]),list(before.values())[i],list(after.values())[j])
        if best is None or entry<best:best=entry
    return best


def explain(solver,source,sink,others,status,values,cols,obs):
    z,a,b=solver
    required=[z3.Not(a[source]),b[source],a[sink]!=b[sink]]
    locks={s:a[s]==b[s] for s in sorted(others)}
    nearest=closest(values,cols,source,sink,others)
    detail=dict(observed=None,reason='unknown',must_change=[],target=None)
    prefer={}
    if nearest:
        count,i,j=nearest
        fields=[source,sink,*others]
        pair={s:[values[i][cols[s]],values[j][cols[s]]] for s in fields}
        prefer={s:levels[0] for s,levels in pair.items()}
        detail['observed']=dict(frames=[obs[i]['seq'],obs[j]['seq']],levels=pair,
                  changed=[n for n in others if pair[n][0]!=pair[n][1]],count=count)
    if status=='coupled':
        # Delete one equality at a time. A remaining set means at least one
        # member must change. It is not a list of individually forced changes.
        core=list(locks)
        for k in sorted(locks):
            state=z.check(*required,*(locks[x] for x in core if x!=k))
            if state==z3.unknown:return detail
            if state==z3.unsat:core.remove(k)
        if not core:
            detail['reason']='no_joint_change'
        else:
            detail.update(reason='one_of' if len(core)>1 else 'required',must_change=core)
        if nearest and not set(core).intersection(detail['observed']['changed']):
            detail['reason']='model_conflict'
        return detail
    # Choose a reproducible truth vector. The first observed context is a
    # preference only. Nothing from it is imposed as a stimulus or wiring.
    rules=[*required,*locks.values()]
    target={}
    for s in [*sorted(others),sink]:
        val=bool(prefer.get(s,0))
        test=a[s] if val else z3.Not(a[s])
        reply=z.check(*rules,test)
        if reply==z3.unknown:return detail
        if reply==z3.unsat:
            val=not val
            test=z3.Not(test)
        rules.append(test)
        target[s]=int(val)
    if z.check(*rules)!=z3.sat:return detail
    detail.update(reason='static_only',target={source:[0,1],sink:[target[sink],1-target[sink]],
                        **{s:[target[s],target[s]]for s in others}})
    return detail
