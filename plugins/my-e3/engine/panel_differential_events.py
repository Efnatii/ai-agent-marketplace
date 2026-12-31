"""Explain the first divergence of a held signal using the two actual traces.

The substitution below is a local evaluation of a Boolean condition. It never
writes a control input, changes a candidate or claims that a changed condition
is independently reachable.
"""
from collections import defaultdict
from . import formula as F
from .panel_control import parse


def _role(rule,a,b):
    how=[]
    rail=rule.get('supply')
    if rail and bool(a.get(rail))!=bool(b.get(rail)):
        how.append(dict(role='supply',condition=rail,levels=[int(bool(x.get(rail))) for x in (a,b)],
                        changed=[rail],necessary=[rail],sufficient=[rail]))
    for role in ('reset','required','expr'):
        if not isinstance(rule.get(role),str):continue
        parsed=parse(rule[role])
        keys=sorted(F.names(parsed))
        left,right=[{k:bool(x.get(k,False))for k in keys} for x in (a,b)]
        l,r=bool(F.ref(parsed,left)),bool(F.ref(parsed,right))
        if l==r:continue
        diff=[k for k in keys if left[k]!=right[k]]
        required=[k for k in diff if bool(F.ref(parsed,{**right,k:left[k]}))!=r]
        enough=[k for k in diff if bool(F.ref(parsed,{**left,k:right[k]}))==r]
        how.append(dict(role=role,condition=rule[role],levels=[int(l),int(r)],changed=diff,
                        necessary=required,sufficient=enough))
    return how


def inspect(q,model,by_time):
    rules=model.get('logic',{})
    stored={x['signal'] for x in q['observations'] if
            rules.get(x['signal'],{}).get('behavior')in ('hold','edge','latch','ton','tof','qualify','watchdog')}
    if not stored:return []
    aa,bb=by_time
    a,b={},{}
    rows={}
    previous=defaultdict(lambda:(False,False))
    actions=sorted(q['changes'],key=lambda x:(x['t'],x['input']))
    end=max(r['t']for r in q['observations'])
    # Compare both sides at a common timestamp. A trace uses delta encoding.
    for t in sorted(set(aa)|set(bb)):
        if t>end:break
        a.update(aa.get(t,{}));b.update(bb.get(t,{}))
        for key in sorted(stored):
            u,v=bool(a.get(key)),bool(b.get(key))
            before=previous[key]
            if key not in rows and u!=v:
                roles=_role(rules[key],a,b)
                actions_now=[a['input']for a in actions if a['t']==t]
                rows[key]=dict(signal=key,t=t,before=list(map(int,before)),levels=[int(u),int(v)],
                    changed_now=sorted(k for k in set(aa.get(t,{}))|set(bb.get(t,{}))
                                       if k in model['inputs'] and bool(a.get(k))!=bool(b.get(k))),
                    controls=actions_now,roles=roles,joined_at=None,physical_approval=False,
                    after=[e for e in actions if e['t']>t],
                    subsequent=[dict(signal=r['signal'],t=r['t']) for r in q['observations']if r['t']>t])
            if key in rows and u==v and rows[key]['joined_at'] is None:rows[key]['joined_at']=t
            previous[key]=u,v
    return list(rows.values())
