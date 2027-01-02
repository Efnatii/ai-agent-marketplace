"""Physical response in normal operation. Keep all raw literal checks.

An edge can match a calculated delay only if its path runs from the recorded
trigger to the moving contact, through the intervening energized windings.
This is not an equipment tolerance or acceptance of a factory test.
"""
from collections import Counter, defaultdict
from math import isfinite
from .common import digest


def positive(t):
    return type(t) in (int, float) and isfinite(t) and t>0


def index(d):
    from .panel_service_energy import powered
    units={b['id']:b for b in d.get('bodies',())}
    switches={}
    changes=defaultdict(set)
    for case,trace,_,_,_ in powered(d):
        for q in trace:changes[case,q['t']].update(q['delta'])
    for coil in d.get('service_energy',{}).get('coils',()):
        owner=coil['id']
        body=units.get(owner,{})
        states={}
        for row in coil['events']:
            case,t=row['case'],row['t']
            on,moved,edge=states.get(case,(False,False,None))
            if on!=row['conducting']:
                on=row['conducting']
                edge=t
            if moved!=row['moved'] and row['moved']==on and row['reported']==on and edge is not None:
                route=[p for p in coil['periods'] if p['case']==case and p['start' if on else 'end']==edge]
                switches[case,owner,t]=dict(begin=edge,at=t,excited=on,signal=coil['signal'],
                    source=coil['supply'],owner=owner,article=body.get('article'),evidence=body.get('basis'),
                    nominal=body.get('make' if on else 'release'),path=route[0] if len(route)==1 else None,
                    coherent=coil.get('disagree')==0)
            states[case]=(on,row['moved'],edge)
    return switches,changes


def chain(idx,case,trigger,owner,t,ancestors=()):
    """Follow physical continuity backwards. Never fit a delay to a waveform."""
    switches,changes=idx
    edge=switches.get((case,owner,t))
    if not edge or edge['begin']<trigger or (owner,t) in ancestors or len(ancestors)>128:return None
    if not edge['coherent'] or not edge['path'] or not positive(edge['nominal']):return None
    if not edge['article'] or not edge['evidence']:return None
    onset=edge['begin']
    node={k:v for k,v in edge.items() if k!='path'}
    physical=list(edge['path']['feed'])+list(edge['path']['back'])
    node['contacts']=[x['contact'] for x in physical if x.get('contact')]
    node['measured']=round(t-onset,8)
    node['agrees']=node['measured']==node['nominal']
    if trigger==onset:
        active=changes.get((case,onset),set())
        if not (active & {node['signal'],node['source']}):return None
        return [node]
    # The arm that opens an energised path may itself be an NC pole.
    parents=[]
    for pole in physical:
        if pole.get('via')!='pole':continue
        parent=switches.get((case,pole['owner'],onset))
        if not parent or pole.get('kind') not in ('nc','no'):continue
        if (parent['excited']==(pole['kind']=='no'))!=edge['excited']:continue
        parents.append(pole)
    if len(parents)!=1:return None
    via=parents[0]
    prev=chain(idx,case,trigger,via['owner'],onset,ancestors+((owner,t),))
    if prev is None:return None
    node['via']=via.get('contact')
    return prev+[node]


def delay(idx,span):
    t=span['until']
    start=span['start']
    needs=set(span['levels'])
    evidence=[]
    reasons=[]
    if span['end']!='met' or not needs or t is None:reasons.append('not_restored')
    else:
        for q in span.get('switches',()):
            if q['signal'] not in needs:continue
            path=chain(idx,span['period'],start,q['owner'],t)
            if not path:continue
            if not q.get('pins') or q['contact'] not in q.get('path',()):continue
            predicted=round(sum(v['nominal'] for v in path),8)
            measured=round(t-start,8)
            if (not all(v['agrees'] for v in path) or measured!=predicted or
                    measured!=span['duration'] or q.get('agrees') is not True):
                reasons.append('catalogue_mismatch')
            evidence.append(dict(signal=q['signal'],contact=q['contact'],pins=q['pins'],expected_ms=predicted,
                                 measured_ms=measured,stages=path))
            needs.remove(q['signal'])
        if needs:reasons.append('incomplete_path')
    return dict(period=span['period'],properties=span['properties'],trigger_ms=start,settled_ms=t,
        duration_ms=span['duration'],edges=evidence,untraced=sorted(needs),reasons=reasons,
        matched=False if 'catalogue_mismatch' in reasons else (None if reasons else True),
        basis='catalogue_nominal',receiver_verified=False,tolerance_proven=False,approval=False)


def check_orders(d):
    """A valid order means actual open, opposite command absent and YV restored later.
    Never grant a pass just because the two measured edges did not coincide.
    """
    rated={q['duty']:q for q in d.get('joint_plan',{}).get('opening_order',())}
    rows=[]
    for i,record in enumerate(d.get('service_motion',{}).get('paths',())):
        for request in record['orders']:
            duty=request['duty']
            movement=request.get('status')
            comparison=request.get('release_comparison') or {}
            group=rated.get(duty)
            missing=[]
            wrong=[]
            if not group:missing.append('catalogue_order')
            if not request.get('matched') or movement not in ('arrived','already'):wrong.append('position')
            if request.get('events',{}).get('output',{}).get('close') or not request.get('clear'):
                wrong.append('opposite_command')
            if not comparison.get('measured') or not comparison.get('feed'):missing.append('permit')
            else:
                if comparison.get('output_overlap') or comparison.get('command_overlap'):wrong.append('overlap')
                if comparison.get('return_ms') is None or comparison.get('off_ms') is None:missing.append('return')
                elif comparison['return_ms']<=comparison['off_ms']:wrong.append('premature_return')
                if group:
                    if (group['trip']!=request['signal'] or group['permit']!=comparison['permit'] or
                        group['open_body']!=comparison['port_owner'] or not any(q['owner']==group['inhibit_body'] and
                        q['id']==group['inhibit'] for q in comparison.get('related_contacts',()))):wrong.append('unbound_group')
                    if comparison.get('gap_ms') != group['return_ms']:wrong.append('return_delay')
            entered=request.get('arrival_ms')
            first=request.get('issue_ms')
            pulse=request.get('pulse_ms')
            if entered is None or first is None or not positive(pulse):missing.append('drive')
            elif not (0<=first<=entered<request['width']):wrong.append('arrival')
            act=next((a for a in record['results'] if a['duty']==duty and a['action']==request['signal']),None)
            if not act:missing.append('feedback')
            elif movement=='arrived':
                if (act['expected']!=act['observed'] or not act['observed'] or act['level'] is not False or
                    act['time'] is None or act['time']!=act['command']+act['motion_ms']):wrong.append('movement')
            elif movement=='already' and (not act.get('before') or act['expected']!=act['before']):
                wrong.append('prestate')
            rows.append(dict(period='link.'+str(i),duty=duty,source=request.get('source'),trip=request['signal'],
                  permit=comparison.get('permit'),status=movement,arrival_ms=entered,pulse_ms=pulse,
                  end_ms=comparison.get('off_ms'),restore_ms=comparison.get('return_ms'),gap_ms=comparison.get('gap_ms'),
                  result_ms=request.get('result_ms'),catalogue=group,missing=missing,violations=wrong,
                  matched=False if wrong else (None if missing else True),approval=False))
    return rows


def analyse(d, required=()):
    periods=d.get('service_implications',{}).get('intervals',())
    orders=check_orders(d)
    if not periods and not orders and not required:return
    for q in orders:q['required']=q['duty'] in required
    absent=sorted(set(required)-{q['duty'] for q in orders})
    idx=index(d)
    spans=[delay(idx,x) for x in periods]
    def counts(items):
        c=Counter(q['matched'] for q in items)
        return dict(total=len(items),matched=c[True],failed=c[False],unknown=c[None])
    summary=dict(chains=counts(spans),orders=counts(orders),
                 distinct_properties=len({k for v in spans for k in v['properties']}),
                 required=list(required),unobserved=absent,
                 order_matched=(not absent and all(r['matched'] is True for r in orders if r['required'])) if required else None,
                 nominal_only=True,physical_test=False,approval=False)
    from .panel_service_events import observe
    events=observe(d,idx,orders) if d.get('service_motion') else {}
    if events:summary['checkpoints']=events['summary']
    return dict(summary=summary,spans=spans,orders=orders,checkpoints=events,
                receipt=digest([summary,spans,orders,events]))
