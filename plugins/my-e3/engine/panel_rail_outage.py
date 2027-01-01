"""Replay measured supply gaps at active consumers; no forcing of derived signals.

These are diagnostic mutations of external stimuli. They never replace the
published scenario, change an acceptance window or promote a correlated edge.
"""
from collections import defaultdict

from .common import digest
from .panel_association import exclusions
from .panel_histories import _first_fault
from .panel_reach import _change
from .panel_sequence import simulate
from .panel_witness import _compare
from .panel_wired import Compiled


def gaps(model, rails):
    """Use only OFF to ON intervals seen after a powered period on this rail."""
    widths=defaultdict(dict)
    for key,case in sorted(model['scenarios'].items()):
        if 'field' in case:continue
        last={k:bool(model['inputs'][k].get('default',False))for k in rails}
        fell={}
        for event in case['steps']:
            for k,value in event['set'].items():
                if k not in rails or bool(value)==last[k]:continue
                t=event['t']
                if value:
                    if k in fell and t>fell[k]:
                        widths[k].setdefault(t-fell[k],dict(case=key,at=fell[k],back=t))
                        del fell[k]
                else:fell[k]=t
                last[k]=bool(value)
    return dict(widths)


def plan(model,data):
    links=data['joins']
    goals={i:(r['source'],r['sink'])for i,r in enumerate(links)
           if 'supply' in r['roles'] and r['requires_history'] and not r['demonstrated']
           and model['inputs'].get(r['source'],{}).get('kind')=='supply'}
    rails={x for x,_ in goals.values()}
    measured=gaps(model,rails)
    needs={(i,ms) for i,(p,_) in goals.items() for ms in (sorted(measured.get(p,{})) or [None])}
    limits=list(exclusions(model))
    pool=defaultdict(set)
    for case in data['scenarios']:
        k=case['id']
        source=model['scenarios'].get(k,{})
        if (not source or 'field' in source or case.get('plant_events') or case['uncertain']
                or not case['passed'] or case['equivalents'] is not True):continue
        stop=_first_fault(case,limits)
        until=min(case['duration'],stop-1 if stop is not None else case['duration'])
        steps=defaultdict(list)
        for item in source['steps']:
            for rail in rails.intersection(item['set']):steps[rail].append(item['t'])
        state=defaultdict(int)
        for index,event in enumerate(case['trace']):
            state.update(event['delta'])
            t=event['t']+1
            if t>=until or (index+1<len(case['trace']) and case['trace'][index+1]['t']<=t):continue
            for i,(p,target) in goals.items():
                if not state[p] or not state[target]:continue
                for ms in (sorted(measured.get(p,{})) or [None]):
                    end=t+(ms or 0)
                    if end>=until or any(t<=tick<=end for tick in steps[p]):continue
                    pool[k,p,t,ms].add((i,ms))
    # A finite trace may end before a previously observed outage can be
    # replayed in full. Do not extrapolate the trace. Keep that interval open.
    return goals,needs,pool,measured,limits


def levels(record,t):
    state=defaultdict(int)
    for z in record['trace']:
        if z['t']>t:break
        state.update(z['delta'])
    return state


def effect(base,trial,link,t,back,limit=None):
    """Joint disturbances are visible even when they cannot isolate an edge."""
    rail,target=link['source'],link['sink']
    start=levels(base,t)
    cut=levels(trial,t)
    if limit is not None and t>=limit:return dict(result='excluded',isolated=False)
    ok=bool(start[rail] and start[target] and not cut[rail])
    co=[n for n in link['context'] if start[n]!=cut[n]]
    changed=ok and not cut[target]
    row=dict(before=int(start[target]),cut=int(cut[target]),also_changed=co,
             result='dropped' if changed else 'held' if ok else 'no_cut',
             isolated=bool(changed and not co))
    if back is None or not ok:return row
    if limit is not None and back>=limit:
        row.update(recovery='excluded')
        return row
    normal,after=levels(base,back),levels(trial,back)
    row.update(during_ms=back-t,normal=int(normal[target]),restored=int(after[target]),
               recovery='no_supply' if not after[rail] else
                        'returned' if after[target] and normal[target] else
                        'inactive' if not normal[target] and not after[target] else
                        'extra' if after[target] else 'lost')
    return row


def exercise(model,results,budget):
    goals,needs,pool,widths,limits=plan(model,results)
    cases={z['id']:z for z in results['scenarios']}
    ctrl={k:results[k]for k in ('contacts','receivers','actions')}
    ctrl['_compiled']=Compiled(model,results)
    trials=[]
    todo=set(needs)
    proven=set()
    while todo and pool and len(trials)<budget:
        choice=min(pool,key=lambda a:(-len(todo&pool[a]),len(cases[a[0]]['trace']),a))
        keys=todo&pool.pop(choice)
        if not keys:break
        todo-=keys
        name,rail,t,ms=choice
        before=cases[name]
        back=None if ms is None else t+ms
        template=_change(model['scenarios'][name],rail,t,False)
        if back is not None:template=_change(template,rail,back,True)
        result=simulate(model,ctrl,template)
        cuts=[n for n in (_first_fault(result,limits),_first_fault(before,limits)) if n is not None]
        limit=min(cuts) if cuts else None
        matches=bool(result['equivalents'] and not result['uncertain'])
        links=[(i,results['joins'][i])for i,_ in sorted(keys)]
        isolated=_compare(before,result,links,rail,t) if matches else {}
        observations=[]
        for i,link in links:
            sample=effect(before,result,link,t,back,limit)
            one=bool(sample['isolated'] and i in isolated and isolated[i]['observed_at']==t)
            sample.update(sink=link['sink'],isolated=one,comparable=matches)
            if one:proven.add(i)
            observations.append(sample)
        trials.append(dict(case=name,rail=rail,cut_ms=t,return_ms=back,source=widths.get(rail,{}).get(ms),
                           observations=observations,stop_before=limit,matches=matches,
                           equivalent=bool(result['equivalents']),trace=digest(result['trace'])))
    rows=[q for c in trials for q in c['observations'] if q['comparable']]
    totals=dict(targets=len(goals),intervals=len(needs),untried=len(todo),cases=len(trials),
                discrepancies=sum(not c['equivalent']for c in trials),isolated=len(proven),
                lost=sum(q.get('recovery')=='lost' for q in rows),extra=sum(q.get('recovery')=='extra'for q in rows),
                affected=sum(q['result']=='dropped'for q in rows),approval=False)
    return totals,dict(trials=trials,untried=[dict(rail=goals[i][0],signal=goals[i][1],ms=v)
                      for i,v in sorted(todo)],approval=False)
