"""Separate logic checks, terminal continuity and evidence of movement.

This observer reads the selected paths, supplies and pole delays. It never
rewrites the trace or the original verdict. A command terminal is neither a
coil nor proof that a mechanism moved. All times are relative to one trace.
"""
from collections import Counter
from .panel_motor_io import observe
from .panel_windows import _edges


def bindings(model,data,contracts,decisions=()):
    for rule in contracts:
        if rule.get('kind')!='pulse' or rule.get('retired'):continue
        name=rule['output']
        spec=model['logic'].get(name,{})
        for unit in data.get('motor_interfaces',()):
            if unit['commands'].get('close')!=name:continue
            ready=unit.get('routed') and all(z.get('make')and z.get('release')
                                           for z in unit.get('contacts',{}).values())
            signal=spec.get('expr','').strip()
            # Only a named, retained source can delimit an occupation.
            request=signal if model['logic'].get(signal,{}).get('behavior')=='hold' else None
            related=[x for x in contracts if x.get('kind')=='priority' and not x.get('retired')
                     and x['ref']==rule['ref'] and x.get('given')==rule.get('unless')]
            yield dict(unit=unit,name=name,watch=rule.get('unless'),request=request,
                ms=max(rule['min_exclusive_ms'],unit['minimum_ms']),
                reference=rule['ref'],contract=rule['id'],required=rule.get('cases',[]),
                cancellation=sorted({k for x in related for k in x.get('cases',())}),
                decisions=[d['id'] for d in decisions if d.get('target')==rule['ref']],
                mapped=bool(ready))


def span(edges,t):
    return next(((a,b)for a,b in edges if a<=t and (b is None or t<b)),None)


def assess(policy,run,physical):
    unit=policy['unit']
    name,watch,request=policy['name'],policy['watch'],policy['request']
    feedback=unit.get('feedback',{}).get('closed')
    opening=unit['commands']['open']
    keys={name,opening,request,watch,feedback}-{None}
    edges=_edges(run,keys)
    requests=edges[name]
    attempted=[x for x in physical['pulses'] if x['role']=='close']
    openings=[x for x in physical['pulses'] if x['role']=='open']
    hard=run['id'] in policy['required']
    priority=run['id'] in policy['cancellation']
    problems=set()
    flags=set()
    bound=policy['ms']
    groups=Counter()
    samples=[]
    assigned=set()
    late=[]
    stop_log=[]
    if not requests and hard:problems.add('missing_request')
    if priority and not edges[watch]:flags.add('missing_stop')
    if physical['unexpected']:problems.add('spurious_closure')
    if not request:flags.add('occupation_unbound')
    for stop,until in edges[watch]:
        onset=next((v for v in attempted if v['begin']<stop and
                    (v['end'] is None or v['end']>stop)),None)
        active=span(requests,stop) is not None
        if active:problems.add('stop_ignored')
        if any(span(edges[watch],v['begin']) for v in attempted):problems.add('pickup_under_stop')
        opening_edge=span(edges[opening],stop)
        transferred=next((x['begin']for x in openings if x['begin']>=stop
                          and opening_edge and (opening_edge[1] is None or x['begin']<=opening_edge[1])),None)
        if opening_edge and transferred is None:flags.add('open_unobserved')
        item=dict(t=stop,until=until,active=active,live=bool(onset),open_start=transferred)
        if onset:
            item['tail_ms']=round(onset['end']-stop,8) if onset['end'] is not None else None
            item['before_ms']=round(stop-onset['begin'],8)
            if item['tail_ms'] is None:flags.add('stop_censored')
            elif item['tail_ms']>unit['contacts']['close']['release']+1e-8:problems.add('continued_after_release')
            duration=(onset['end'] if onset['end'] is not None else run['duration'])-onset['begin']
            if item['before_ms']<=bound<duration:
                flags.add('threshold_after_stop')
                late.append(stop)
        stop_log.append(item)
    for index,(start,until) in enumerate(requests):
        next_start=requests[index+1][0]if index+1<len(requests)else None
        occupation=span(edges[request],start)
        if request and not occupation:flags.add('occupation_missing')
        if occupation:
            groups[occupation]+=1
            if groups[occupation]>1:problems.add('retrigger')
        if watch and span(edges[watch],start):problems.add('start_under_stop')
        observed=[(i,x) for i,x in enumerate(attempted) if start<=x['begin'] and
                  (until is None or x['begin']<=until) and (next_start is None or x['begin']<next_start)]
        assigned.update(i for i,_ in observed)
        item=dict(start=start,end=until,occupation=occupation,count=len(observed))
        samples.append(item)
        if len(observed)>1:
            item.update(state='multiple',pulses=[x for i,x in observed])
            problems.add('retrigger')
            continue
        if not observed:
            if until is None:
                item['state']='unobserved'
                if run['duration']-start>=unit['contacts']['close']['make']:problems.add('no_pickup')
                else:flags.add('censored')
            elif span(edges[watch],until) or span(edges[opening],until):
                item['state']='cancel_before_pickup'
            else:
                item['state']='missed'
                problems.add('no_pickup')
            if hard:problems.add('required_not_observed')
            continue
        p=observed[0][1]
        end=p['end']
        horizon=run['duration'] if end is None else end
        width=round(horizon-p['begin'],8)
        if until is not None and p['begin']>=until:problems.add('pickup_after_end')
        if any(v['begin']<horizon and (v['end'] is None or v['end']>p['begin'])for v in openings):
            problems.add('simultaneous')
        cut=any(start<=t<=horizon for t,_ in edges[watch]+edges[opening])
        if width>bound:state='continuous'
        elif end is None:
            state='unobserved'
            flags.add('censored')
        elif not p['power']:
            state='supply_loss'
            flags.add('power_cut')
        elif cut:state='cancelled'
        else:
            state='truncated'
            flags.add('unexpected_cut')
        if hard and width<=bound and end is not None:problems.add('required_short')
        if hard and cut:flags.add('criteria_exception')
        item.update(begin=p['begin'],off=end,visible_ms=width,above=width>bound,
                    censored=end is None,state=state,aborted=cut)
        if feedback:
            arrived=next((t for t,_ in edges[feedback] if start<=t and
                          (next_start is None or t<next_start) and
                          not any(start<=t0<=t for t0,_ in edges[opening]+edges[watch])),None)
            item['closed_at']=arrived
            item['already_closed']=bool(span(edges[feedback],start))
            if arrived is not None and arrived<=p['begin']:flags.add('feedback_before_motion')
            if hard and arrived is None:flags.add('movement_unconfirmed')
        elif hard:flags.add('feedback_absent')
    if len(assigned)!=len(attempted):problems.add('unsolicited')
    if not requests and not priority and not hard and not attempted:return
    if run.get('uncertain'):flags.add('uncertain')
    return dict(case=run['id'],required=hard,priority=priority,
        logic_passed=bool(run['passed']),events=samples,stops=stop_log,
        issues=sorted(problems),pending=sorted(flags),delayed=late,
        ties=physical['ties'],approved=False)


def evaluate(policy,run):
    if not policy['mapped']:return
    result=assess(policy,run,observe(policy['unit'],run,True))
    if result and result['ties']:
        alt=assess(policy,run,observe(policy['unit'],run,False))
        if alt!=result:
            result['pending']=sorted(set(result['pending'])|{'order_sensitive'})
            result['other_order']=alt
    return result


def counts(rows):
    trials=[e for r in rows for e in r['events']]
    issues=Counter(k for r in rows for k in r['issues'])
    pending=Counter(k for r in rows for k in r['pending'])
    widths=[e['visible_ms']for r in rows if r['required'] for e in r['events'] if 'visible_ms'in e]
    return dict(tested=len(rows),commands=len(trials),required=sum(r['required']for r in rows),
                required_min_ms=min(widths,default=None),priority=sum(r['priority'] for r in rows),
                states=dict(Counter(e['state']for e in trials)),issues=dict(issues),pending=dict(pending),
                tail_cases=sorted({r['case']for r in rows if r['delayed']}),
                observed_only=True,approved=False)


def study(policies,data):
    details=[]
    for policy in policies:
        cases=[t for r in data['scenarios'] if (t:=evaluate(policy,r))]
        missing=sorted((set(policy['required'])|set(policy['cancellation']))-{q['case']for q in cases})
        summary=counts(cases)
        details.append(dict(duty=policy['unit']['duty'],signal=policy['name'],bound=policy['ms'],
               ref=policy['reference'],contract=policy['contract'],decisions=policy['decisions'],
               mapped=policy['mapped'],missing=missing,summary=summary,cases=cases,
               scope='Состояние на командных выводах по модели контактов. Обратная связь задана отдельно.'))
    return details
