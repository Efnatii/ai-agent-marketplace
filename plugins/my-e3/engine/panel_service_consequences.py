"""Trace demanded effects independently of an untargeted dry diagnostic.

Do not relabel a dry pair as an alarm lamp or a communications channel.
If a rule names multiple results, verify each real sink and keep every
unassigned pair. A falling permit is never evidence of numeric transmission.
"""
from collections import Counter
from .common import digest


def terminal(point,period,after,end,demand):
    """Require the entire right-open interval, including any later bounce."""
    if not point or point.get('continuity') is not True:return None
    active=[]
    for p in point.get('periods',()):
        if p['period']!=period or p['until']<=after or p['start']>=end:continue
        if p.get('alien') or p['conducting']!=p['reference']:return False
        if p['conducting']:active.append((max(after,p['start']),min(end,p['until'])))
    if not demand:return not active
    covered=after
    for a,b in sorted(active):
        if a>covered:return False
        covered=max(covered,b)
    return covered>=end


def inspect_open(data):
    travel=data.get('service_travel',{})
    delivery=data.get('service_delivery',{})
    boundary=data.get('service_endpoints',{})
    if not travel or not delivery or not boundary:return
    ends={x['period']:x['duration'] for x in boundary['cases'] if x['steps']}
    facts={q['signal']:q for q in delivery['subjects']}
    rules={q['id']:q for q in delivery['rows']}
    points={p['signal']:p for p in boundary['rows']}
    requests=data.get('service_ports',{}).get('rows',[])
    results=[]
    for t in travel['rows']:
        if not t['open_recipients']:continue
        period=t['period']
        stamp=t['terminal']
        end=ends.get(period)
        issue=set()
        demanded={}
        unresolved=set()
        outputs={}
        refs=set()
        legs=[]
        for key in t['properties']:
            rule=rules.get(key,{})
            hits=[p for p in rule.get('episodes',()) if p['period']==period and p['start']==t['start']]
            if len(hits)!=1 or not rule.get('requested'):
                issue.add('missing_episode')
                continue
            ep=hits[0]
            if not ep.get('terminal') or ep.get('held') is False:issue.add('not_held')
            refs.update(rule.get('refs',()))
            end=min(end,ep['until']) if end is not None else None
            for k,v in rule['requested'].items():
                if k in demanded and demanded[k]!=v:issue.add('conflicting_targets')
                demanded[k]=v
        if set(t['at'])!=set(demanded):issue.add('not_complete')
        if stamp is None or end is None or not t['start']<=stamp<end or t['local'] is not True:
            issue.add('empty_window')
        if not issue:
            for k,v in sorted(demanded.items()):
                q=facts.get(k,{})
                point=points.get(k)
                if point:
                    if point['type']=='contact' and not point['loads'] and point['issues']==['recipient']:
                        unresolved.add(k)
                    elif point['consistent'] is not True or not point['loads']:
                        issue.add('unproven_boundary')
                    outputs[k]=v
                elif q.get('kind')=='armature' and q.get('status') and v is False:
                    # An armature is an intermediate stage. Its direct powered
                    # consumers must each have a terminal and a return path.
                    targets=[n for n in q['destinations'] if n in points]
                    if not targets:issue.add('no_final_load')
                    for n in targets:
                        if (points[n]['type']!='supply' or points[n]['consistent'] is not True or
                            not points[n]['loads'] or not points[n].get('back')):
                            issue.add('no_powered_load')
                        # Never assume that releasing an NC arm removes power.
                        legs_to_n=[p for p in data.get('wire_contacts',()) if p['drive']==k and p['output']==n]
                        if not legs_to_n or any(p['kind']!='no' or not p.get('pins') for p in legs_to_n):
                            issue.add('unknown_polarity')
                        if outputs.get(n,False):issue.add('conflicting_targets')
                        outputs[n]=False
                else:issue.add('no_witness')
            for key,value in sorted(outputs.items()):
                p=points[key]
                ok=terminal(p,period,stamp,end,value)
                if ok is not True:issue.add('changed_again' if ok is False else 'unknown')
                legs.append(dict(signal=key,ports=[p['supply_node'],p['end'],p.get('back')],
                    loads=p['loads'],required=value,matched=ok,type=p['type']))
        if unresolved!=set(t['open_recipients']):issue.add('unclassified_pair')
        if not outputs.keys()-unresolved:issue.add('no_physical_result')
        ports=[dict(signal=r['signal'],via=r['estimate']['permission'],sink=r.get('sink'),
                    missing=r.get('missing'),transmitted=r['estimate'].get('transmitted'),
                    readback=r['estimate'].get('readback')) for r in requests
               if r.get('role')=='setpoint' and (r.get('estimate') or {}).get('permission') in outputs]
        results.append(dict(period=period,start=t['start'],stable=stamp,until=end,
                   properties=t['properties'],contacts=sorted(unresolved),requested=demanded,
                   destinations=legs,refs=sorted(refs),setpoints=ports,open_recipients=t['open_recipients'],
                   matched=False if 'changed_again' in issue else None if issue else True,
                   issues=sorted(issue),receiver=False if t['receiver'] is False else None,
                   approval=False))
    count=Counter(r['matched'] for r in results)
    summary=dict(episodes=len(results),matched=count[True],unknown=count[None],failed=count[False],
                 assignments=len({k for r in results for k in r['open_recipients']}),
                 endpoints=len({k for r in results for q in r['destinations'] for k in q['loads']}),
                 setpoints=len({k['signal'] for r in results for k in r['setpoints']}),
                 receiver_approval=False,physical_approval=False)
    return dict(rows=results,summary=summary,receipt=digest([results,summary]),
                scope='Изменение у местных потребителей и на парах шкафа. Получение команды смежником проверяется отдельно.')
