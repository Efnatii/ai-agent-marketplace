"""Check existing implications on powered events, including terminal motion.

A sustained disagreement is one interval, even when unrelated contacts move.
Several obligations can point to the same literal. Neither condition counts
nor interval groups stand for independent hardware defects.
"""
from collections import Counter, defaultdict

from . import formula as F
from .common import ensure,digest
from .panel_service_domain import traces
from .panel_service_conditions import observe


def failed_literals(tree,values):
    """List only necessary literals in a conjunction. Never infer why an OR failed."""
    result=[]
    for part in (tree[1:] if tree[0]=='&' else (tree,)):
        if part[0] in ('no','nc'):
            name=part[1]
            if bool(values[name])!=(part[0]=='no'):result.append(name)
    return sorted(set(result))


def segments(row,events,by_case):
    records=[]
    for name,indices in by_case.items():
        if name not in events:continue
        bad=events[name]
        cur=None
        for t in indices:
            if t not in bad:
                if cur is not None:
                    cur.update(until=t,end='met' if t in events[name].good else 'released',
                               duration=round(t-cur['from_ms'],8))
                    cur=None
                continue
            witness=bad[t]
            expected=failed_literals(F.normalize(F.parse(row['must'])),witness)
            if cur is not None and cur['unmet']==expected:
                cur['samples']+=1
                continue
            if cur is not None:
                cur.update(until=t,end='changed',duration=round(t-cur['from_ms'],8))
            cur=dict(period=name,from_ms=t,until=None,end='pending',duration=None,
                     samples=1,witness=witness,unmet=expected)
            records.append(cur)
    return records


class Track(dict):
    def __init__(self):
        super().__init__()
        self.good=set()


def side(model,d,source):
    cases=[]
    times={}
    for name,kind,trace,end in source:
        ensure(name not in times and trace and trace[0]['t']==0,
               'Нужно одно наблюдение штатного периода с начала')
        cases.append(dict(id=name,trace=trace,duration=end))
        times[name]=[r['t'] for r in trace]
    report=observe(model,dict(frame_signals=d['frame_signals'],scenarios=cases))
    rows={}
    for row in report['rows']:
        tracks=defaultdict(Track)
        for e in row['events']:
            if e['met']:tracks[e['case']].good.add(e['t'])
            else:tracks[e['case']][e['t']]=e['witness']
        spans=segments(row,tracks,times)
        ensure(sum(s['samples']for s in spans)==sum(not e['met']for e in row['events']),
               'Потеряно наблюдение условия')
        rows[row['id']]=dict(status=row['status'],missing=row['missing'],spans=spans,
              observations=len(row['events']),active=sorted(tracks))
    from .panel_opposed import discords
    return report['summary'],rows,discords(report,cases,d['frame_signals'])


def evaluate(m,d):
    periods={x['id']:x for x in d.get('service_effects',{}).get('periods',())if x['kind']!='inputs'}
    if not periods or not m.get('properties'):return
    samples=[(key,role,left,right,periods[key]['duration']) for key,role,left,right in traces(d)
             if key in periods and role!='inputs']
    ensure({key for key,*_ in samples}==set(periods),'Нет записи расчётного периода')
    ideal,reference,static_conflicts=side(m,d,[(n,k,a,t)for n,k,a,b,t in samples])
    timed,plant,time_conflicts=side(m,d,[(n,k,b,t)for n,k,a,b,t in samples])
    groups={}
    items=[]
    for key,item in sorted(plant.items()):
        q=m['properties'][key]
        items.append(dict(id=key,title=q['title'],given=q['given'],must=q['must'],refs=q['refs'],
                           reference=reference[key],actual=item))
        for z in item['spans']:
            # Group only identical time, period and explicitly failed literal.
            failed=[(s,z['witness'][s])for s in z['unmet']]
            ident=(z['period'],z['from_ms'],z['until'],z['end'],tuple(failed),key if not failed else None)
            line=groups.setdefault(ident,dict(period=z['period'],start=z['from_ms'],until=z['until'],
                 duration=z['duration'],end=z['end'],levels=dict(failed),properties=[]))
            line['properties'].append(key)
    segments_out=sorted(groups.values(),key=lambda r:(r['period'],r['start'],tuple(r['levels'])))
    stats=dict(reference=ideal,actual=timed,opposed=len(time_conflicts),ideal_opposed=len(static_conflicts),periods=len(periods),intervals=len(segments_out),
         observations=sum(len(v['spans'])for v in plant.values()),
         open=sum(r['end']=='pending' for r in segments_out),
         by_end=dict(Counter(v['end']for v in segments_out)),hardware_proved=False,approval=False)
    from .panel_service_timing import explain
    if timing:=explain(d,segments_out):stats['switching']=timing
    clashes=dict(reference=static_conflicts,actual=time_conflicts)
    return dict(summary=stats,rows=items,intervals=segments_out,conflicts=clashes,
                receipt=digest([stats,items,segments_out,clashes]))
