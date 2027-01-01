"""Check implications on actual nominal events, never on unconstrained input combinations."""
from . import formula as F
from .common import ensure


def observe(m,d):
    ids=d.get('frame_signals',())
    events=[]
    for case in d.get('scenarios',()):
        # Sparse deltas in a compiler trace start at zero. Never borrow another run's history.
        levels=dict.fromkeys(ids,False)
        last=-1
        for tick in case.get('trace',()):
            ensure(last<tick['t']<=case['duration'],'Неверное время проверки условия')
            last=tick['t']
            ensure(all(v in (0,1) for v in tick['delta'].values()),'Ожидаются дискретные состояния сигналов')
            levels.update({k:bool(v) for k,v in tick['delta'].items()})
            events.append((case['id'],last,levels.copy()))
    rows=[]
    for key,q in sorted(m.get('properties',{}).items()):
        mode=q.get('mode','instant')
        row=dict(id=key,title=q['title'],refs=q['refs'],given=q['given'],must=q['must'],
                 mode=mode,events=[],status='outside',missing=[],universal=False)
        rows.append(row)
        if mode!='instant':continue
        left=F.parse(q['given'])
        right=F.parse(q['must'])
        signals=sorted(F.names(left)|F.names(right))
        missing=set()
        failures=0
        for case,t,values in events:
            unseen=set(signals).difference(values)
            if unseen:
                missing.update(unseen)
                continue
            if not F.ref(left,values):continue
            met=bool(F.ref(right,values))
            hit=dict(case=case,t=t,met=met)
            if not met:
                failures+=1
                hit['witness']={k:int(values[k]) for k in signals}
            row['events'].append(hit)
        row.update(missing=sorted(missing),status=('mismatch' if failures else
                   'unresolved' if missing or not events else 'met' if row['events'] else 'absent'))
    summary={s:sum(r['status']==s for r in rows)
             for s in ('met','mismatch','absent','unresolved','outside')}
    summary.update(total=len(rows),points=len(events),evaluated=sum(len(r['events']) for r in rows),
                   failures=sum(not e['met'] for r in rows for e in r['events']),
                   approval=False,universal=False)
    return dict(rows=rows,summary=summary)
