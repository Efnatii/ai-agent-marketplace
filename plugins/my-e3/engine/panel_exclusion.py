"""Find induction barriers before generating new paired simulations.

If two command memories were not both set and both are now set, at least
one must have received a new set request. This is a necessary condition
even if input pulses are held and release time is nonzero. Prove its
impossibility with arbitrary prior edge detection and no timing guesses.
A certified exclusion does not establish a physical interlock.
"""
from itertools import combinations

import z3

from . import formal
from .panel_control import body
from .panel_links import solver_model

HELD=('hold','edge','latch')


def discover(model,keep):
    """Conservative induction. SAT on a surviving pair is inconclusive."""
    z,l,r=solver_model(model)
    if z.check()!=z3.sat:return None
    requests={k:formal.expr(body(k,model['logic'][k]),l) for k in keep}
    pairs=list(combinations(keep,2))
    found={};unknown=set()
    for wave in range(3):
        added=[]
        for a,b in pairs:
            if (a,b)in found:continue
            both=z3.And(l[a],l[b])
            q=z.check(both)
            if q==z3.unknown:unknown.add((a,b));continue
            result=z.check(both,z3.Or(requests[a],requests[b])) if q==z3.sat else q
            if result==z3.unknown:unknown.add((a,b));continue
            if result==z3.unsat:
                key=(a,b)
                found[key]=dict(wave=wave,first_joint=str(result),prior='not_both',static=str(q))
                unknown.discard(key)
                if q==z3.sat:added.append(key)
        if not added:break
        for a,b in added:
            for x in l,r:z.add(z3.Not(z3.And(x[a],x[b])))
        if z.check()!=z3.sat:return None
    return dict(proof=found,unknown=len(unknown),solver=(z,l,r))


def consistent(checks,records):
    """Retain the first actual conflict and never use a contradicted invariant."""
    if not checks:return {},0
    names={x for sub in checks for x in sub}
    count=0;bad={}
    for q in records:
        if q.get('faults') or q.get('uncertain') or q.get('equivalents') is not True:continue
        on=set()
        for step in q.get('trace',()):
            count+=1
            for k,v in step['delta'].items():
                if k in names:
                    if v:on.add(k)
                    else:on.discard(k)
            for pair in combinations(sorted(on),2):
                if pair in checks and pair not in bad:
                    bad[pair]=dict(case=q['id'],at=step['t'],signals=list(pair))
    return bad,count


def analyse(m,data,*,limit=32):
    pending=[x for x in data.get('joins',())if not x['demonstrated']and not x['requires_history']
             and x.get('status') in ('candidate','coupled')]
    chosen={p for q in pending for p in [q['source'],*q['context']]}
    names=sorted((k for k,q in m['logic'].items()if q.get('behavior')in HELD),
                 key=lambda v:(v not in chosen,v))
    keys=sorted(names[:limit])
    report=dict(held=len(names),screened=len(keys),pair_count=len(keys)*(len(keys)-1)//2,
                certificates=[],failed=[],blocked=[],observations=0,approval=False,
                scope='Из исходного снятого состояния два запроса не могут включиться вместе '
                      'в штатной логике. Это не проверка отказа контакта.')
    if len(keys)<2:return report
    programs=[m]
    if any(q.get('intent',q['expr'])!=q['expr'] for q in m['logic'].values()):
        programs.append(dict(m,logic={k:dict(q,expr=q.get('intent',q['expr'])) for k,q in m['logic'].items()}))
    runs=[discover(h,keys) for h in programs]
    if not all(runs):
        report['unavailable']=True
        return report
    common=set.intersection(*(set(r['proof'])for r in runs))
    report['unknown']=[q['unknown'] for q in runs]
    bad,count=consistent(common,data.get('scenarios',[]))
    report.update(observations=count,failed=list(bad.values()))
    for a,b in sorted(common):
        proof=[q['proof'][a,b]for q in runs]
        report['certificates'].append(dict(left=a,right=b,execution=proof[0],reference=proof[-1],
                                      inductive=any(x['static']=='sat'for x in proof),valid=(a,b)not in bad))
    if bad:return report
    for q in pending:
        a,b=q['source'],q['sink']
        if not any(a in pair and set(q['context']).intersection(pair)
                   for pair in common):continue
        results=[]
        for run in runs:
            z,l,r=run['solver']
            results.append(str(z.check(z3.Not(l[a]),r[a],l[b]!=r[b],*[l[n]==r[n]for n in q['context']])))
        if set(results)!={'unsat'}:continue
        relevant=[list(p)for p in sorted(common)if a in p and set(q['context']).intersection(p)]
        report['blocked'].append(dict(source=a,sink=b,paired=results,exclusions=relevant,
            initial=q['status'],base='all_off',confirmed_execution=False))
    return report
