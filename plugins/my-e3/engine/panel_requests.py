"""Numerical requests and hard permissions are different interfaces.

Check the smallest useful output vocabulary and derive a sequence from
the current to the requested pair. A successful discrete schedule cannot
establish plant slew, timeouts, registers or an actual current response.
"""
from collections import Counter,defaultdict
from decimal import Decimal,InvalidOperation
from itertools import product
from .common import digest


def _ticks(amps,step):
    try:
        scale=Decimal(str(step))
        value=Decimal(str(amps))
        if (not value.is_finite() or not scale.is_finite() or scale<=0 or value<0 or
                max(abs(v.adjusted())for v in (value,scale))>12):return None
        whole,rest=divmod(value,scale)
        return None if rest else int(whole)
    except (ValueError,TypeError,InvalidOperation):
        return None


def _amps(steps,step):
    return float(Decimal(str(step))*steps)


def route(start,target,cap,order):
    """One writable channel per transaction. Sample only settled assignments."""
    states=[list(start)]
    for j in order:
        if states[-1][j]==target[j]:continue
        states.append(states[-1].copy())
        states[-1][j]=target[j]
    excess=[max(0,sum(s)-cap) for s in states]
    return dict(states=states,excess=excess,peak=max(excess),outside=sum(bool(x)for x in excess),
                inserted=any(x>excess[0] for x in excess),completed=tuple(states[-1])==target)


def schedule(src,dst,step):
    start,prior_cap=src
    target,cap=dst
    order=sorted((j for j in (0,1) if start[j]!=target[j]),key=lambda j:(target[j]-start[j],j))
    fixed=[route(start,target,cap,path) for path in ((0,1),(1,0))]
    pick=route(start,target,cap,order)
    def state(q):
        return [_amps(x,step)for x in q]
    transactions=[]
    for j,old,new in zip(order,pick['states'],pick['states'][1:]):
        transactions.append(dict(channel=j+1,before=state(old),after=state(new),
              write=_amps(new[j],step),direction='reduce' if new[j]<old[j]else 'increase',
              residual=_amps(max(0,sum(new)-cap),step),
              prerequisites=['fresh_sample','matching_request','acknowledged_value','current_feedback']))
    failed=[int(x['inserted']) for x in fixed]
    # Where a decrease and increase are concurrent, acceptance of the
    # request does not imply that physical current has fallen.
    opposite=len(order)==2 and target[order[0]]<start[order[0]] and target[order[1]]>start[order[1]]
    transient=max(q['peak'] for q in fixed) if opposite else pick['peak']
    return dict(start=state(start),target=state(target),old_cap=_amps(prior_cap,step),cap=_amps(cap,step),
                direct_ab=failed[0],direct_ba=failed[1],requires_reduction=bool(pick['excess'][0]),
                initial_excess=_amps(pick['excess'][0],step),
                after_first=_amps(pick['excess'][min(len(order),1)],step),
                inserted=pick['inserted'],blocked=not pick['completed'] or sum(target)>cap,
                peak_without_wait=_amps(transient,step),settle_before_rise=transient>pick['peak'],
                order=[q+1 for q in order],steps=transactions,
                corrected_limit=not pick['excess'][-1],approval=False)


def compile_table(data,step,maximum=128):
    """Collapse only identical (pair, limit) points. Retain their row indices."""
    groups=defaultdict(list)
    invalid=[]
    record_counts=Counter()
    masks=defaultdict(set)
    for i,row in enumerate(data):
        values=row.get('request')
        if not isinstance(values,(tuple,list))or len(values)!=2:
            invalid.append(dict(row=i,reason='arity'));continue
        entries=tuple(_ticks(t,step) for t in (*values,row.get('cap')))
        if None in entries:
            invalid.append(dict(row=i,reason='quantization'));continue
        pair,limit=entries[:2],entries[2]
        protocol=row.get('permit')
        if not isinstance(protocol,(tuple,list)) or len(protocol)!=2 or any(type(v)is not bool for v in protocol):
            invalid.append(dict(row=i,reason='permission'));continue
        if sum(pair)>limit or any(v and not ok for v,ok in zip(pair,protocol)) or (not row.get('allowed') and sum(pair)):
            invalid.append(dict(row=i,reason='capacity'));continue
        mask=''.join('1' if v else '0'for v in pair)
        masks[mask].add(pair)
        key=(pair,limit)
        groups[key].append(i)
        record_counts[tuple(pair)]+=1
    ordered=sorted(groups)
    variants=sorted(record_counts)
    code={q:i for i,q in enumerate(variants)}
    entries=[dict(index=j,code=code[q],cap=_amps(maximum_here,step),
                  amps=[_amps(i,step)for i in q],rows=groups[q,maximum_here])
             for j,(q,maximum_here) in enumerate(ordered)]
    collisions=[dict(bits=k,codes=[code[n]for n in sorted(g)],multiple=len(g))
                for k,g in sorted(masks.items()) if len(g)>1]
    summary=dict(rows=len(data),mapped=sum(record_counts.values()),invalid=len(invalid),
                 unique=len(ordered),pairs=len(variants),bits=max(0,len(variants)-1).bit_length(),
                 ambiguous=len(collisions),magnitude_required=bool(collisions),
                 complete=False,parameterized=True,receiver_confirmed=False,approved=False)
    result=dict(step=step or None,summary=summary,states=entries,conflicts=collisions,
                invalid=invalid,transitions=[],digest=digest(data))
    if not ordered or len(ordered)>maximum:
        summary['reason']='empty' if not ordered else 'pair_budget'
        return result
    changes=result['transitions']
    for a,b in product(range(len(ordered)),repeat=2):
        r=schedule(ordered[a],ordered[b],step)
        changes.append(dict(source=a,goal=b,**r))
    summary.update(transitions=len(changes),a_first=sum(v['direct_ab']for v in changes),
        b_first=sum(v['direct_ba']for v in changes),additional=sum(v['inserted'] for v in changes),
        initial=sum(v['requires_reduction']for v in changes),
        after_one=sum(bool(v['after_first']) for v in changes),
        blocked=sum(v['blocked']for v in changes),
        settle_first=sum(v['settle_before_rise']for v in changes),
        worst_a=max(v['peak_without_wait']for v in changes),
        complete=not invalid and all(not v['inserted'] and not v['blocked']for v in changes))
    return result


def acknowledge(command,response):
    """Gate a further increase on correlated readback, not a latched bit."""
    if response.get('enabled') is not True or response.get('link')is not True:return 'inhibited'
    if response.get('valid')is not True:return 'quality'
    if not command.get('id')or response.get('id')!=command['id']:return 'stale'
    if response.get('readback')!=command['value']:return 'different'
    measured=response.get('upper')
    if not isinstance(measured,list)or len(measured)!=2 or any(type(v)not in (int,float)or not 0<=v<1e9 for v in measured):
        return 'unknown'
    # Upper bounds are supplied by a measurement contract. No invented tolerance.
    if any(a>b for a,b in zip(measured,command['value'])):return 'unsettled'
    return 'observed'


def protocol_test(routes):
    """Exercise synthetic replies only. A failed reply never authorizes an increase."""
    totals=Counter()
    examples={}
    for row in routes:
        for ordinal,part in enumerate(row['steps']):
            key=(row['source'],row['goal'],ordinal)
            token='.'.join(map(str,key))
            command=dict(id=token,value=part['after'])
            base=dict(enabled=True,link=True,valid=True,id=token,readback=part['after'],upper=part['after'])
            bad=list(part['after'])
            bad[0]+=1
            variants=dict(observed={},stale={'id':token+'.old'},inhibited={'link':False},quality={'valid':False},
                          different={'readback':part['before']},unsettled={'upper':bad},unknown={'upper':None})
            for expected,change in variants.items():
                result=acknowledge(command,{**base,**change})
                totals[expected]+=1
                if result!=expected:examples.setdefault(expected,list(key))
    return dict(outcomes=dict(totals),disagreements=examples,model=bool(totals and not examples),
                zero_on_timeout='unproved',observed_hardware=False)


def mapping(model,records,ports):
    """Expose whether a data receiver exists ahead of each proposed contact."""
    from .panel_grid_review import upstream
    targets={x['signal'] for x in ports}
    scope=set().union(*(upstream(model,t)for t in targets))
    needed={k:q for k,q in model['inputs'].items()if k in scope and q['kind'] in ('derived','telemetry')}
    assignments=defaultdict(list)
    for q in records.get('group_usage',()):
        if q['drive'] in needed:
            assignments[q['drive']].append(dict(rail=q['source'],owner=q['owner'],loads=q['targets'],
                       assigned=q['assigned'],pins=q['pins'],contacts=q['contacts']))
    senders=defaultdict(list)
    related=defaultdict(list)
    for port in model['external'].values():
        if port.get('expression') in needed:
            related[port['expression']].append(port['id'])
        for n in port.get('receives',()):
            if n in needed:
                senders[n].append(dict(port=port['id'],medium=port['medium'],confirmed=port.get('confirmed',False)))
    return [dict(signal=n,kind=needed[n]['kind'],source=needed[n].get('source'),title=needed[n]['title'],
                 inputs=senders.get(n,[]),mentions=related.get(n,[]),poles=assignments.get(n,[]),refs=needed[n]['refs'],
                 completed=False)for n in sorted(needed)]


def compile_targets(model,records,criteria):
    measure=model.get('measures',{}).get('BALANCER',{}).get('values')
    points=records.get('sized_dispatch') or records.get('dispatch')
    if not (measure and points):return
    calc=compile_table(points,measure.get('STEP'))
    signals=[measure['PERMIT1'],measure['PERMIT2']]
    interfaces=[]
    for s in signals:
        target=model['logic'][s].get('target')
        q=model['external'].get(target,{})
        interfaces.append(dict(signal=s,destination=target,medium=q.get('medium'),
                               confirmed=q.get('confirmed',False),function=q.get('purpose')))
    checks=[q for q in criteria if q.get('kind')=='charge_exchange']
    paths=mapping(model,records,interfaces)
    handshake=protocol_test(calc['transitions'])
    if calc['summary']['complete'] and not handshake['model'] and len(calc['states'])>1 and calc['summary']['pairs']>1:
        calc['summary']['complete']=False
    physical=records.get('sized_dispatch_check')or records.get('dispatch_check',{})
    residual=physical.get('power',{})
    calc['summary'].update(routes=len(paths),missing=sum(not z['inputs'] and z['kind']=='telemetry' for z in paths),
        derived=sum(z['kind']=='derived' for z in paths),
        unassigned=sum(not p['assigned'] for z in paths for p in z['poles']),
        source_failures=residual.get('failed_commands'),power_cases=residual.get('point_indices',[]),
        model_only=True)
    calc.update(outputs=interfaces,withdraw=measure['CUT'],headroom=measure['SENSOR'],
                routes=paths,feedback=handshake,
                sources=[dict(id=q['id'],ref=q['ref'],ack=q['feedback'],sensors=q['sensors']) for q in checks],
                reference='sized_dispatch' if records.get('sized_dispatch') else 'dispatch',
                restrictions=['receiver_registers','write_sequence','timeout','fresh_feedback',
                              'slew_rate','initial_overload','loss_of_power','partial_commit'])
    return calc
