"""Opposite hard literals from simultaneously active, instantaneous implications.

Do not introduce new input states. A disjunction in a conclusion supplies no
necessary literal by itself. Facts here identify a conflict *on this trace*,
not a claim that the original text or the whole design is inconsistent.
"""
from collections import defaultdict
from . import formula as F


def compulsory(expr):
    root=F.normalize(F.parse(expr))
    return {(part[1],part[0]=='no') for part in
            (root[1:] if root[0]=='&' else [root]) if part[0] in ('no','nc')}


def discords(report,cases,signals):
    literals={}
    candidates=set()
    roles=defaultdict(set)
    for row in report['rows']:
        if not row['events']:continue
        bits=literals[row['id']]=compulsory(row['must'])
        for key,high in bits:
            roles[key].add(high)
            if len(roles[key])>1:candidates.add(key)
    if not candidates:return []
    active=defaultdict(lambda:defaultdict(lambda:[[],[]]))
    lookup={q['id']:q for q in report['rows']}
    for row in report['rows']:
        for signal,positive in literals.get(row['id'],()):
            if signal not in candidates:continue
            for step in row['events']:
                active[step['case'],step['t']][signal][int(positive)].append(row['id'])
    out=[]
    for case in cases:
        previous={}
        period=case['id']
        values=dict.fromkeys(signals,0)
        for tick in case['trace']:
            t=tick['t']
            values.update(tick['delta'])
            now={}
            for signal,(low,high) in sorted(active.get((period,t),{}).items()):
                if not (low and high):continue
                symptoms=tuple(sorted(low)),tuple(sorted(high)),int(values[signal])
                now[signal]=symptoms
            for signal,(signature,conflict) in previous.items():
                if now.get(signal)==signature:continue
                conflict['until']=t
                conflict['duration']=round(t-conflict['start'],8)
                conflict['pending']=False
            current={}
            for signal,sig in now.items():
                if signal in previous and previous[signal][0]==sig:
                    current[signal]=previous[signal]
                    continue
                lo,hi,level=sig
                states=sorted(set().union(*(F.names(F.parse(lookup[i]['given']))for i in lo+hi)))
                evidence={n:int(values[n])for n in states}
                record=dict(period=period,signal=signal,level=level,start=t,until=None,duration=None,
                     zero=list(lo),one=list(hi),pending=True,trigger=evidence,
                     refs=sorted(set().union(*(set(lookup[i]['refs'])for i in lo+hi))))
                out.append(record)
                current[signal]=(sig,record)
            previous=current
    return out
