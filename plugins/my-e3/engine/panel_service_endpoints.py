"""Independent observation at the output of the last switching element.

A dry circuit is tested for continuity only. A receiver fed from a rail
requires a return and that same source, with its actual supply state.
No voltage, current rating or remote acknowledgement is inferred here.
"""
from collections import Counter,defaultdict
from .common import digest


def destinations(data):
    loads=defaultdict(list)
    contacts=defaultdict(list)
    for q in data.get('power_components',()):
        if q['kind']=='load':loads[q['signal']].append(q)
    for q in data.get('service_pairs',{}).get('rows',()):
        contacts[q['signal']].append(q)
    circuits={q['signal']:q for q in data.get('circuits',())}
    for name in sorted(set(loads)|set(contacts)|{k for k,v in circuits.items() if v['supply']=='DRY'}):
        item=circuits.get(name,{})
        dry=item.get('supply')=='DRY'
        receivers=contacts[name] if dry else loads[name]
        issues=[]
        pair=data['supply_map'].get(item.get('supply'),{}).get('pair')
        if not item or not item.get('source') or not item.get('request'):issues.append('boundary')
        if not receivers:issues.append('recipient')
        if dry:
            if loads[name] or item.get('back'):issues.append('mixed')
            if any(not r.get('isolated') or (r['source'],r['end'])!=(item['source'],item['request'])
                   for r in receivers):issues.append('terminal')
        else:
            if contacts[name]:issues.append('mixed')
            if (not pair or list(pair)!=[item.get('source'),item.get('back')] or
                any(r.get('supply')!=item.get('supply') or r.get('invert') for r in receivers)):
                issues.append('rail')
        yield dict(signal=name,type='contact' if dry else 'supply',supply=item.get('supply'),
             supply_node=item.get('source'),end=item.get('request'),back=item.get('back'),
             kind=item.get('kind'),loads=[x['id'] for x in receivers],issues=issues,
             verified=False,refs=item.get('refs',[]),protected=any(
                 x['id'] in data.get('service_currents',{}).get('cutoffs',{}) for x in receivers))


class ReceiverScan:
    def __init__(self,data):
        self.known=set(data.get('frame_signals',()))
        self.routes={p['signal']:p for p in destinations(data)}
        self.stats={}
        self.cases={}
        self.opened={}
        for key,c in self.routes.items():
            if key not in self.known:c['issues'].append('unknown_signal')
            if c['type']=='supply' and c['supply'] not in self.known:c['issues'].append('unknown_rail')
            self.stats[key]=dict(c,frames=0,on=0,different=0,ambiguous=0,periods=[])

    def observe(self,case,at,until,state,net,sources):
        # Crucially, opposite sides of a break are never joined for this test.
        dry_source=defaultdict(set)
        for q in self.routes.values():
            if q['type']=='contact' and q['supply_node']:dry_source[net[q['supply_node']]].add(q['signal'])
        idx=self.cases.setdefault(case,dict(period=case,steps=0,duration=0))
        idx.update(steps=idx['steps']+1,duration=until)
        for key,p in self.stats.items():
            if any(k in p['issues'] for k in ('boundary','rail','mixed','unknown_signal','unknown_rail')):continue
            supply,pin=p['supply_node'],p['end']
            src,tgt=net[supply],net[pin]
            conduct=src==tgt
            if p['type']=='contact':
                alien=bool(sources.get(tgt) or sources.get(src) or
                       (dry_source.get(tgt,set())|dry_source.get(src,set()))-{key})
                active=conduct
            else:
                return_net=net[p['back']]
                alien=bool(sources.get(tgt,set())-{supply} or sources.get(return_net) or
                           src==return_net or tgt==return_net or dry_source.get(tgt))
                active=conduct and bool(state.get(p['supply'],False)) and tgt!=return_net
            expected=bool(state.get(key,False))
            p['frames']+=1
            p['on']+=int(active)
            p['different']+=int(active!=expected)
            p['ambiguous']+=int(alien)
            if active or active!=expected or alien:
                flags=(case,active,expected,alien)
                prev=self.opened.get(key)
                if prev is not None and prev[0]==flags and prev[1]['until']==at:
                    prev[1]['until']=until
                    continue
                rec=dict(period=case,start=at,until=until,conducting=active,reference=expected,alien=alien)
                self.opened[key]=(flags,rec)
                p['periods'].append(rec)
            else:self.opened.pop(key,None)

    def finish(self):
        if not self.stats:return
        records=list(self.stats.values())
        cases=list(self.cases.values())
        n=sum(c['steps'] for c in cases)
        for p in records:
            p['seen_both']=0<p['on']<p['frames']
            # A bare pair can be probed at the two internal limits of the
            # assembly. This says nothing about the remote receiver.
            p['continuity']=(False if p['ambiguous'] or p['different'] else
                 None if set(p['issues'])-{'recipient'} or not n or p['frames']!=n else True)
            p['consistent']=None if p['issues'] and p['continuity'] is True else p['continuity']
        counts=Counter(r['consistent'] for r in records)
        stats=dict(points=len(records),loads=sum(r['type']=='supply' for r in records),
              dry=sum(r['type']=='contact' for r in records),frames=n,periods=len(cases),
              comparisons=sum(r['frames'] for r in records),both=sum(r['seen_both'] for r in records),
              traceable=sum(r['continuity'] is True for r in records),
              open_pairs=[r['signal'] for r in records if r['issues']==['recipient'] and r['type']=='contact'],
              matched=counts[True],failed=counts[False],missing=counts[None],
              different=sum(r['different'] for r in records),ambiguous=sum(r['ambiguous'] for r in records),
              protected=sum(r['protected'] for r in records),approval=False)
        return dict(summary=stats,rows=records,cases=cases,receipt=digest([stats,records,cases]),
                    scope='path_to_receiver_or_dry_pair',load_test=False)


def level(row,period,t):
    """Right-continuous level at a recorded instant, including the horizon."""
    return any(p['period']==period and p['start']<=t<p['until'] and p['conducting']
               for p in row['periods'])


def bound_state(data,request,case,point,period):
    """Check the shunt command and its release inhibit from separate observations."""
    at=case['source']['at']
    trip=request['trip']
    rec=next((r for r in case['orders'] if r['signal']==trip),None)
    if not rec or request['matched'] is not True or point.get('consistent') is not True:return None
    active=rec['events']['output']['open']
    if len(active)!=1 or active[0].get('pending') or rec['events']['output']['close']:return False
    start,end=active[0]['start']+at,active[0]['end']+at
    restore=request['restore_ms']+at
    if (restore>=case['end'] or end!=at+request['end_ms'] or end>=restore or
        start!=at+request['arrival_ms']):return False
    # Check the whole electrical order, not only the two end points.
    if any(p['period']==period and p['conducting'] and p['start']<restore and p['until']>start
           for p in point['periods']):return False
    if not level(point,period,restore):return False
    route=next((q for q in data.get('motor_interfaces',()) if q['duty']==request['duty']),None)
    if not route or not route['mapped']:return None
    contact=route['contacts']['open']
    pole=next((q for q in data['wire_contacts'] if q['id']==request['catalogue']['inhibit']),None)
    if (not pole or pole['output']!=point['signal'] or pole['owner']!=request['catalogue']['inhibit_body']
        or contact['owner']!=request['catalogue']['open_body'] or contact['kind']!='no'):return False
    marks=[q for q in case['armatures']['events'] if q['owner']==contact['owner'] and at<=q['t']<restore]
    if [(q['t'],bool(q['excited'])) for q in marks]!=[(start,True),(end,False)]:return False
    return dict(start=start,end=end,restore=restore,delta=restore-end,contact=contact['arm'],
                output=route['open'],ref=route['common'],load=point['loads'],interlock=pole['id'])


def timing(data):
    """Join each raw discrepancy to its effective condition and the last output.

    A matching observation says exactly what the recorded model did. It cannot
    supply a missing tolerance, contact rating, receiver or permission.
    """
    from . import formula as F
    from .panel_service_energy import powered
    from .panel_service_events import stable,value
    from .panel_service_response import positive
    evidence=data.get('service_endpoints')
    events=data.get('service_response')
    if not events or not evidence:return
    index={x['signal']:x for x in evidence['rows']}
    spans=data.get('service_implications',{}).get('intervals',())
    if not spans and not events.get('orders'):return
    sources={k:(trace,end) for k,trace,_,_,end in powered(data)}
    props={p['id']:p for p in data['service_implications']['rows']}
    actions=[]
    for request in events.get('orders',()):
        p=request['period']
        case=data['service_motion']['paths'][int(p.split('.')[1])]
        result=bound_state(data,request,case,index.get(request['permit'],{}),p)
        actions.append(dict(period=p,duty=request['duty'],permit=request['permit'],trip=request['trip'],
                     matched=bool(result) if result is not None else None,
                     witness=result if result else None,approval=False))
    rows=[]
    for span in spans:
        name,ids,at,end=span['period'],span['properties'],span['start'],span['until']
        missing=[]
        errors=[]
        report=next((q for q in events['spans'] if q['period']==name and q['properties']==ids and
                         q['trigger_ms']==at and q['settled_ms']==end),None)
        trace,horizon=sources[name]
        if not report or report['matched'] is None:missing.append('untraced')
        elif report['matched'] is False:errors.append('switching')
        if end is None or not positive(end-at) or end>=horizon:errors.append('no_residence')
        windows=[]
        receivers=[]
        subjects=set()
        if any(props[k]['reference']['status']!='met' for k in ids):missing.append('ideal')
        if end is not None and end<horizon:
            for k in ids:
                rule=props[k]
                must=F.parse(rule['must'])
                if (not stable(trace,rule['given'],at,end)
                    or not F.ref(must,{k:bool(value(trace,k,end)) for k in F.names(must)})):
                    errors.append('condition')
                subjects.update(F.names(F.parse(rule['must'])))
            for signal,was in span['levels'].items():
                point=index.get(signal)
                if not point:
                    missing.append('internal')
                    continue
                if point['consistent'] is None:missing.append('recipient')
                elif not point['consistent']:errors.append('endpoint')
                if level(point,name,at)!=bool(was) or level(point,name,end)==bool(was):
                    errors.append('response')
                witness=next((v for v in actions if v['period']==name and v['permit']==signal),None)
                if witness:
                    if witness['matched'] is False:errors.append('opening')
                    elif not witness['witness']:missing.append('opening')
                    elif end!=witness['witness']['restore']:errors.append('restore')
                receivers.extend(point['loads'])
                windows.append(dict(signal=signal,period=name,at=at,end=end,
                    before=bool(was),after=level(point,name,end),loads=point['loads']))
        if not windows and not missing:missing.append('no_endpoint')
        # Store associated physical outputs even when the unmatched term is
        # only an internal predicate. Never turn an absent recipient into a pass.
        peers=[k for k in sorted(subjects-set(span['levels'])) if k in index]
        if end is not None:
            for key in peers:
                point=index[key]
                if point['consistent'] is False:errors.append('related')
                if point['consistent'] is None:missing.append('related')
        rows.append(dict(period=name,properties=ids,at=at,settled=end,windows=windows,
                recipients=sorted(set(receivers)),peers=peers,issues=sorted(set(missing+errors)),
                matched=False if errors else (None if missing else True),approval=False))
    def totals(rows):
        n=Counter(q['matched'] for q in rows)
        return dict(total=len(rows),matched=n[True],failed=n[False],unknown=n[None])
    stats=dict(orders=totals(actions),response=totals(rows),approval=False,
               raw_preserved=True,nominal_only=True,equipment_tolerances=False)
    return dict(summary=stats,orders=actions,rows=rows,receipt=digest([stats,actions,rows]))
