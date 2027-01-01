"""Compare nominal event streams in their existing time domain.

A zero in the first sample denotes a level. It is never interpreted as a
request to switch off the rest of the system. Causal pairing is deliberately
conservative. No missing edge is recovered after the next stimulus.
"""
from bisect import bisect_left,bisect_right
from collections import Counter
from math import isfinite
from .common import ensure


def _columns(trace, names, end):
    ensure(trace and trace[0]['t']==0,'Для сравнения требуется начальный отсчёт')
    result={name:[] for name in names}
    prev=-1
    for event in trace:
        t=event['t']
        ensure(isfinite(t) and prev<t<=end,'Нарушен порядок отсчётов')
        prev=t
        for name,value in event['delta'].items():
            if name not in result:continue
            ensure(value in (0,1),'Нужен двоичный отсчёт')
            col=result[name]
            if int(value)!=len(col)%2:col.append(t)
    return result


def _overlap(a,b,end):
    # Series begin at zero unless a high state is supplied at the origin.
    first=last=None
    error=0
    values={}
    for bit,ts in ((1,a),(2,b)):
        for t in ts:values[t]=values.get(t,0)|bit
    state=0
    start=None
    for t,mask in sorted(values.items()):
        state^=mask
        if state in (1,2):
            if start is None:start=t
            if first is None:first=t
        elif start is not None:
            error+=t-start
            last=t
            start=None
    if start is not None:
        error+=end-start
        last=end
    same=state in (0,3)
    return first,last,error,same


def align(a,b,end,borders):
    """Timestamps of alternating positive/negative transitions of one signal.

    A high at origin is an initial condition, recorded separately from edges.
    An observed level that never changes supplies no switching-time evidence.
    """
    used=set()
    hits=[]
    missing=[]
    start=(int(bool(a) and a[0]==0),int(bool(b) and b[0]==0))
    for i,t in enumerate(a):
        k=bisect_right(borders,t)
        cap=min(a[i+1] if i+1<len(a) else float('inf'),
                borders[k] if k<len(borders) else float('inf'))
        j=bisect_left(b,t)
        # Require a change of the correct polarity, not just a previous high level.
        if j<len(b) and j%2!=i%2:j+=1
        if j>=len(b) or j in used or b[j]>=cap:
            missing.append(t)
            continue
        used.add(j)
        hits.append(dict(t=t,got=b[j],level=int(i%2==0),ms=b[j]-t,initial=t==0))
    extra=[t for j,t in enumerate(b) if j not in used]
    delays=[q['ms']for q in hits if not q['initial']]
    first,last,err,same=_overlap(a,b,end)
    if not same:kind='end'
    elif missing or extra:kind='different'
    elif a!=b:kind='lag'
    elif not delays:kind='quiet'
    else:kind='equal'
    return dict(ideal=a,delayed=b,start=list(start),status=kind,deltas=hits,
                lost=missing,extra=extra,low=min(delays,default=None),high=max(delays,default=None),
                first=first,last=last,unequal_ms=err,final_equal=same)


def sequence(reference,actual,source,end,functions,identifier,title,linked=False):
    names=sorted(functions)
    a=_columns(reference,names,end)
    b=_columns(actual,names,end)
    borders=sorted({e['t'] for k in ('steps','field')for e in source.get(k,())})
    observations=[]
    for name in names:
        q=functions[name]
        x=align(a[name],b[name],end,borders)
        if linked:
            at=source['at']
            x['before_command']=[bisect_left(ts,at)%2 for ts in (a[name],b[name])]
        observations.append(dict(signal=name,generated=q.get('generated',False),**x))
    counts=Counter(x['status'] for x in observations if not x['generated'])
    return dict(id=identifier,title=title,linked=linked,at=source.get('at'),end=end,
                borders=borders,rows=observations,counts=dict(counts))


def measure(m,d):
    slots=d['service_motion']
    cases={q['id']:q for q in d['scenarios']}
    functions={q['signal']:q for q in d['service_trace']['functions']}
    ensure(set(functions)==set(m['logic']) and set(functions)<=set(d['frame_signals']),
           'Нет общей области сигналов для сравнения')
    series=[]
    for h in slots['cases']:
        name=h['id']
        a=cases[name]
        ensure(a['duration']==h['end'],'У опытов разные границы времени')
        series.append(sequence(a['trace'],h['trace'],m['scenarios'][name],h['end'],
                               functions,name,h['title']))
    for i,h in enumerate(slots['paths']):
        series.append(sequence(h['ideal_trace'],h['signal_trace'],h['source'],h['end'],
                               functions,'link.'+str(i),h['title'],True))
    facts=[r for span in series for r in span['rows'] if not r['generated']]
    displaced={q['signal'] for q in facts if q['status']=='lag'}
    different={q['signal'] for q in facts if q['status']in ('end','different')}
    toggled={q['signal'] for q in facts if any(t>0 for t in q['ideal']+q['delayed'])}
    observed={q['signal'] for q in facts}
    summary=dict(functions=len(observed),series=len(series),toggling=len(toggled),
                 comparisons=len(facts),changes=len(different),offset_only=len(displaced-different),
                 mismatched_end=len({q['signal'] for q in facts if not q['final_equal']}),
                 exact=len(observed-displaced-different),approval=False,measured_hardware=False)
    return dict(summary=summary,series=series)
