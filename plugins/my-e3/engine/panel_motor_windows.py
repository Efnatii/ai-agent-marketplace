"""Terminal dwell envelopes. Compare three realizations after a real pickup.

Continuous tripping, retriggerable minimum on-time and delayed drop-out
have different limits. Do not mask failures of the feed or pickup.
"""
from collections import Counter,defaultdict
from math import floor


def targets(row,cases,feed):
    grouped=defaultdict(list)
    for event in row['events']:
        for obs in event['observations']:
            grouped[event['case']].append(dict(role=event['role'],begin=obs['begin'],
                end=obs['end'],state=event.get('position','unknown'),cause=event['result'],
                cut=obs.get('power')is False,cancel=bool(obs.get('interrupt'))))
    for label,seq in sorted(grouped.items()):
        case=cases[label]
        cuts=[d['t'] for d in case['trace'] if feed in d['delta'] and not d['delta'][feed]]
        for x in sorted(seq,key=lambda p:p['begin']):
            if x['role']!='open':continue
            yield dict(x,case=label,horizon=case['duration'],
                power_end=next((t for t in cuts if t>x['begin']),None),
                next_close=min((p['begin']for p in seq if p['role']=='close'
                                and p['begin']>x['begin']),default=None))


def constrain(events,limit):
    """Integer ms. Output width must be strictly greater than the minimum."""
    answer={}
    for mode in ('off_delay','floor'):
        limits=[]
        for x in events:
            if x['end'] is None or x['cut']:continue
            base=x['begin'] if mode=='floor' else x['end']
            lower=max(0,floor(limit-(base-x['begin']))+1)
            upper=None if x['next_close'] is None else floor(x['next_close']-base)
            limits.append(dict(case=x['case'],at=x['begin'],lower=lower,upper=upper))
        active=[z for z in limits if z['upper']is not None]
        lo=max(limits,key=lambda z:z['lower'],default=None)
        hi=min(active,key=lambda z:z['upper'],default=None)
        ok=lo is not None and (hi is None or lo['lower']<=hi['upper'])
        answer[mode]=dict(feasible=ok,lower=lo,upper=hi,rows=len(limits))
    return answer


def verify(pulses,kind,delay,minimum):
    """Ideal extension with zero rise delay. Track collisions and censoring."""
    hist=Counter()
    witnesses={}
    gaps=[]
    delivered={}
    for x in pulses:
        real=x['end'] if x['end'] is not None else x['horizon']
        planned=max(x['begin']+delay,real) if kind=='floor' else real+delay
        if kind=='maintain':
            planned=max(real,x['next_close'] if x['next_close'] is not None else x['horizon'])
        cut=x.get('power_end')
        until=min(planned,x['horizon'],cut if cut is not None else x['horizon'])
        previous=delivered.get(x['case'])
        width=until-x['begin']
        result='covered'
        if x['next_close'] is not None:
            gap=x['next_close']-until
            gaps.append(gap)
            if gap<0:result='blocks_close'
            elif gap==0:result='coincident'
        if width<=minimum:
            if cut is not None and until==cut:result='supply_lost'
            elif until==x['horizon'] and (x['end'] is None or until<planned):result='unobserved'
            else:result='short'
        if previous is not None and previous>=x['begin'] and result=='covered':result='overlap'
        delivered[x['case']]=max(previous if previous is not None else 0,until)
        hist[result]+=1
        if x['cause']=='short_open':
            hist['previous_short']+=1
            if result=='covered':hist['projected_longer']+=1
            if x['state']=='closed':
                hist['from_closed']+=1
                if result=='covered':hist['closed_longer']+=1
        if result!='covered':
            witnesses.setdefault(result,dict(case=x['case'],at=x['begin'],until=until,
                                             ms=width,next_close=x['next_close']))
    return dict(strategy=kind,parameter_ms=delay if kind!='maintain' else None,
                results=dict(hist),witnesses=witnesses,min_gap=min(gaps,default=None))


def study(data):
    cases={v['id']:v for v in data['scenarios']}
    lines={v['duty']:v for v in data.get('motor_interfaces',())}
    result=[]
    for row in data.get('motor_terminals',()):
        if not row.get('events'):continue
        line=lines[row['duty']]
        minimum=line['minimum_ms']
        pulse=list(targets(row,cases,line['feed']))
        bounds=constrain(pulse,minimum)
        options=[verify(pulse,'floor',0,minimum),verify(pulse,'maintain',0,minimum)]
        for name,limits in bounds.items():
            low,high=limits['lower'],limits['upper']
            if low is None:continue
            # Include an infeasible lower point to show the displaced command.
            value=low['lower']
            options.append(verify(pulse,name,value,minimum))
            if limits['feasible']and high and high['upper']>value+1:
                options.append(verify(pulse,name,(value+high['upper'])//2,minimum))
        result.append(dict(duty=row['duty'],minimum_ms=minimum,windows=bounds,probes=options,
                           misses=[dict(case=p['case'],result=p['result'],role=p['role'],start=p['start'])
                               for p in row['events'] if p['result'] in ('short_input','not_picked','short_close')],
                           scope='Идеальное удержание после срабатывания. Задержка нового устройства не учтена.',
                           confirmation=False,approval=False))
    return result
