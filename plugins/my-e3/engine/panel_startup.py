"""Choose between equally sized indication trees from powered start-up traces.

A changeover on the repeated bit cannot report its high state before coil
pickup. Keep the position which is already true at power-up on the direct
switch. Only a tied order of the same formal decision tree can be exchanged.
"""


def records(data):
    # An input-vector sequence does not describe actual switch positions.
    motion=data.get('service_motion',{})
    for row in motion.get('cases',()):
        if row.get('field'):yield row['id'],row['trace'],row['end']
    for i,row in enumerate(motion.get('paths',())):
        yield 'link.'+str(i),row['signal_trace'],row['end']
    q=data.get('service_load') or {}
    if q.get('delayed_trace'):yield 'supply.0',q['delayed_trace'],q['duration']


def intervals(group,data):
    source=group['source']
    bits=group['order']
    outputs=group['names']
    truth={tuple(int(q['inputs'][n]) for n in bits):q['output'] for q in group['table']}
    for period,trace,end in records(data):
        state={}
        for i,event in enumerate(trace):
            state.update(event['delta'])
            if not state.get(source):continue
            stop=trace[i+1]['t'] if i+1<len(trace) else end
            if stop<=event['t']:continue
            row=tuple(int(state.get(n,0)) for n in bits)
            expected=truth[row]
            shown=sorted(n for n in outputs if state.get(n))
            yield dict(period=period,start=event['t'],stop=stop,inputs=dict(zip(bits,row)),
                       expected=expected,shown=shown,correct=shown==[expected])


def signatures(rows):
    # Adjacent intervals with the same electrical inputs may be split by
    # unrelated events and by the repeater itself. Compare the input windows.
    out=[]
    for part in rows:
        row={k:part[k] for k in ('period','start','stop','inputs','expected')}
        if out and dict(out[-1],start=row['start'],stop=row['stop'])==row and out[-1]['stop']==row['start']:
            out[-1]['stop']=row['stop']
        else:out.append(row)
    return out


def deviations(rows):
    out=[]
    for row in rows:
        if row['correct']:continue
        q={k:row[k] for k in ('period','start','stop','expected','shown')}
        if out and out[-1]['stop']==q['start'] and dict(out[-1],start=q['start'],stop=q['stop'])==q:
            out[-1]['stop']=q['stop']
        else:out.append(q)
    return out


def transpose(item,a,b):
    if isinstance(item,str):return item
    n,l,r=item
    if n==a:
        if not (isinstance(l,list) and isinstance(r,list) and l[0]==r[0]==b):return None
        return [b,[a,l[1],r[1]],[a,l[2],r[2]]]
    left=transpose(l,a,b)
    right=transpose(r,a,b)
    return [n,left,right] if left is not None and right is not None else None


def ending(data,source,record):
    """Bind the loss of lamp voltage to the last reported motor movement.

    Only an end caused by the same action can move. A changed start, input
    level, operator action, travel time or unconfirmed position fails closed.
    """
    from .common import digest
    edges={f'link.{i}':p for i,p in enumerate(data.get('service_motion',{}).get('paths',()))}
    path=edges.get(record['period'])
    if not path:return None
    stop=record['stop']
    controls=path['source']
    if source not in {k for e in path['signal_trace'] if e['t']==stop for k,v in e['delta'].items() if not v}:
        return None
    if any(e['delta'].get(source) for e in path['signal_trace'] if e['t']>stop):return None
    arrived=[]
    for result in path.get('results',()):
        if result['status']=='already':continue
        if (result['status']!='arrived' or result.get('level') is not False
                or not result.get('observed') or result['observed']!=result['expected']
                or result['time']!=stop or result['command']!=controls['at']+result['from_button']
                or result['command']+result['motion_ms']!=stop):return None
        orders=[p for p in path.get('orders',()) if p['duty']==result['duty'] and p['signal']==result['action']]
        if len(orders)!=1 or not orders[0]['matched'] or orders[0]['arrival_ms']!=result['from_button']:return None
        if not any(e['t']==stop and e.get('duty')==result['duty'] and e.get('event')=='motion'
                   and e.get('mechanism')=='motor' for e in path['moves']):return None
        arrived.append(dict(duty=result['duty'],command=result['action'],motion_ms=result['motion_ms'],
                            observed=result['observed'],arrival_ms=result['from_button']))
    return dict(source=source,press=digest(controls),arrivals=arrived) if arrived else None


def endings_match(a,b,before,after):
    if not a or not b or a['source']!=b['source'] or a['press']!=b['press']:return False
    if not a['arrivals'] or len(a['arrivals'])!=len(b['arrivals']):return False
    return all(dict(x,arrival_ms=x['arrival_ms']+after-before)==y for x,y in zip(a['arrivals'],b['arrivals']))


def choose(m,group,base):
    if not base.get('service_motion') or len(group['order'])!=3 or group['size']!=4:return
    root,a,b=group['order']
    qs=m['inputs']
    if ({qs[n].get('observe') for n in (a,b)}!={'open','closed'} or
            qs[root].get('observe')!='tripped' or any(
            qs[n].get('contact_policy','auto')!='auto' or qs[n].get('feedback_supply') or
            not qs[n].get('contact_resource') for n in (a,b))):return
    if any(x in (a,b) and y not in group['names'] for x,y in m['arcs']):return
    if any(x in group['names'] for x,_ in m['arcs']):return
    tied=[root,b,a]
    if not any(c['order']==tied and c['size']==group['size'] for c in group['tried']):return
    parts={s['signal']:s for s in base.get('input_mechanisms',()) if s['signal'] in (a,b)}
    if set(parts)!={a,b} or any(p.get('factory_capacity')!={'co':1} for p in parts.values()):return
    if not parts[b].get('pickup') or parts[a].get('pickup'):return
    coils=[c for c in base.get('coils',()) if c['driver'] in (a,b)]
    if len(coils)!=1 or coils[0]['driver']!=b or coils[0]['supply']!=group['source'] or coils[0].get('invert'):return
    # Under the new order the spare pole is repeated. It must stay released
    # for the whole powered observation, not just the first sample.
    samples=list(intervals(group,base))
    if not samples or not all((v['inputs'][b],v['inputs'][a],v['inputs'][root])==(1,0,0)
                             for v in samples):return
    misses=deviations(samples)
    if not misses:return
    proposed=transpose(group['tree'],a,b)
    if not proposed or proposed==group['tree']:return
    for row in group['table']:
        p=proposed
        while isinstance(p,list):p=p[1+int(row['inputs'][p[0]])]
        if p!=row['output']:return
    group['startup_order']=dict(previous=group['order'],selected=tied,previous_driver=b,driver=a,
              baseline=misses,stimuli=signatures(samples),before_parts=len(coils),previous_ma=coils[0]['ma'])
    group['startup_order']['power_ends']=[ending(base,group['source'],s) for s in group['startup_order']['stimuli']]
    group.update(order=tied,tree=proposed)


def verify(d):
    rows=[]
    for g in d.get('shared_lamps',()):
        plan=g.get('startup_order')
        if not plan:continue
        pair=(plan['previous_driver'],plan['driver'])
        parts=[c for c in d['coils'] if c['driver'] in pair]
        valid=(len(parts)==plan['before_parts']==1 and parts[0]['driver']==plan['driver']
               and parts[0]['supply']==g['source'] and not parts[0].get('invert'))
        samples=list(intervals(g,d))
        seen=signatures(samples)
        same=seen==plan['stimuli']
        offsets=[]
        equivalent=False
        if not same and len(seen)==len(plan['stimuli'])==len(plan.get('power_ends',[])):
            for prev,now,prior in zip(plan['stimuli'],seen,plan['power_ends']):
                if prev==now:continue
                if dict(prev,stop=now['stop'])!=now:break
                new=ending(d,g['source'],now)
                if not endings_match(prior,new,prev['stop'],now['stop']):break
                offsets.append(dict(period=now['period'],old_ms=prev['stop'],new_ms=now['stop'],
                                  delta_ms=now['stop']-prev['stop'],feedback=new))
            else:equivalent=bool(offsets)
        gaps=deviations(samples)
        rows.append(dict(**plan,service=g['id'],outputs=g['names'],source=g['source'],
              proof_rows=len(g['table']),equivalent=g['passed'],same_inputs=same,assigned=valid,
              after_parts=len(parts),after_ma=parts[0]['ma'] if valid else None,observed=gaps,
              same_events=same or equivalent,power_end_changes=offsets,
              matched=(same or equivalent) and valid and not gaps and g['passed'],approval=False))
    if rows:
        return dict(rows=rows,summary=dict(groups=len(rows),matched=sum(q['matched'] for q in rows),
            proof_rows=sum(q['proof_rows'] for q in rows),before=sum(len(q['baseline']) for q in rows),
            after=sum(len(q['observed']) for q in rows),approval=False))
