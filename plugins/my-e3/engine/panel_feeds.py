"""Diagnose missing feeds from independent requirements and observed commands.

This is a necessary test on the existing model. A rail cannot be assigned by
an observation, by equality of nominal voltages or by an arbitrary name.
"""
from __future__ import annotations
from collections import Counter, defaultdict
import numpy as np


def obligations(model,data,targets,supplies):
    # Each independent expectation has a time, including times at which the
    # contacts never closed. Using only successful output events is circular.
    cases=defaultdict(list)
    for p in data.get('preflight',{}).get('history_points',()):
        selected=[n for n,v in p['forced'].items() if n in targets and v]
        if selected:cases[p['case']].append((p['t'],selected))
    observations=defaultdict(list)
    for name,points in sorted(cases.items()):
        steps=iter(sorted(model['scenarios'].get(name,{}).get('steps',()),key=lambda s:s['t']))
        step=next(steps,None)
        values={k:(bool(q['default']),'default')for k,q in supplies.items()if 'default'in q}
        for t,names in sorted(points):
            while step and step['t']<=t:
                for k,v in step['set'].items():
                    if k in supplies:values[k]=(bool(v),'step')
                step=next(steps,None)
            for key in sorted(names):
                observations[key].append((name,t,values.copy()))
    return observations


def diagnose(model,data):
    pending={x['signal'] for x in data.get('circuits',()) if x.get('supply_unassigned')}
    if not pending:return {}
    rails={k:q for k,q in model['inputs'].items()if q['kind']=='supply'}
    required=obligations(model,data,pending,rails)
    actual=data.get('frames',())
    cols={x:i for i,x in enumerate(data.get('frame_signals',()))}
    # A frame is a distinct joint state, not an elapsed time or a probability.
    matrix=np.asarray([np.frombuffer(bytes.fromhex(f['flags']),dtype=np.uint8) for f in actual],dtype=np.bool_)
    explicit=np.zeros_like(matrix)
    # A state can have several witnesses. Only count a loss as explicitly
    # commanded if the saved witness itself prescribes that level.
    for i,f in enumerate(actual):
        known={}
        for step in sorted(model['scenarios'].get(f['scenario'],{}).get('steps',()),key=lambda s:s['t']):
            if step['t']>f['t']:break
            known.update(step['set'])
        for k in rails.keys()&known.keys()&cols.keys():
            explicit[i,cols[k]]=bool(known[k])==matrix[i,cols[k]]
    results=[]
    for name in sorted(pending):
        target=model['logic'][name]
        demand=required[name]
        active=matrix[:,cols[name]] if actual and name in cols else None
        for key,rail in sorted(rails.items()):
            feed=data.get('supply_map',{}).get(key,{})
            domain=rail.get('domain','DC24')
            same=domain==target['domain']
            events=[]
            for case,t,values in demand:
                v,origin=values.get(key,(None,'unknown'))
                events.append(dict(case=case,t=t,present=v,origin=origin))
            counts=Counter(q['origin'] if q['origin']!='step' else 'on'if q['present'] else 'off'for q in events)
            wanted=misses=first=losses=None
            if active is not None and key in cols:
                wanted=int(active.sum())
                absent=active & ~matrix[:,cols[key]]
                missing=np.flatnonzero(absent)
                stated=np.flatnonzero(absent & explicit[:,cols[key]])
                losses=int(stated.size)
                misses=int(missing.size)
                if misses:
                    f=actual[stated[0] if losses else missing[0]]
                    first=dict(frame=f['seq'],case=f['scenario'],t=f['t'],explicit=bool(losses))
            if not same:status='voltage'
            elif not feed.get('found'):status='no_path'
            elif counts['off']:status='off'
            elif not demand or counts['unknown'] or counts['default']:status='unconfirmed'
            elif losses:status='gap'
            elif misses:status='implicit'
            elif not wanted:status='no_command'
            else:status='review'
            results.append(dict(signal=name,domain=target['domain'],rail=key,title=rail['title'],rail_domain=domain,
                source=feed.get('source'),resolved=bool(feed.get('found')),compatible=same,required=len(demand),
                present=counts['on'],absent=counts['off'],default=counts['default'],unknown=counts['unknown'],
                checks=events,requested_states=wanted,missing_states=misses,explicit_losses=losses,first=first,status=status,
                refs=target['refs'],rail_refs=rail.get('refs',[])))
    return dict(feed_options=results,feed_review=dict(outputs=sorted(pending),rails=len(rails),pairs=len(results),
        states=len(actual),required=sum(len(x) for x in required.values()),statuses=dict(Counter(x['status']for x in results)),
        scope='Отбор по напряжению, обязательным моментам и разным состояниям модели. Назначение цепи, нагрузка и защита требуют проверки при новой сборке. Соединений не добавлено.'))
