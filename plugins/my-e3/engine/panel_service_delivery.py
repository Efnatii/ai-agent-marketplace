"""Nominal holds at the receiver, not at the expression evaluator.

An armature may lag its winding. Check the whole positive-duration interval
for every demanded literal, including the already satisfied ones. A terminal
that was right and then wrong is reported even if later right again.
Unterminated diagnostic ports remain open. No deadlines are invented.
"""
from collections import Counter,defaultdict
from . import formula as F
from .common import digest
from .panel_service_energy import powered,frames
from .panel_service_endpoints import level


def literals(tree):
    out={}
    def visit(t):
        if isinstance(t,str):name,desired=t,True
        elif t[0]=='!' and isinstance(t[1],str):name,desired=t[1],False
        elif t[0]=='&':return all(visit(c) for c in t[1:])
        else:return False
        if name in out and out[name]!=desired:return False
        out[name]=desired
        return True
    return out if visit(tree) else None


def embedded(d,name,loads,coils,tested):
    """A disjunct compiled directly into one load has no separate output.

    Require a proved transfer, and identify the real parallel branches
    between the actual feed and the receiver. Never use the logical value
    of the inlined expression as its own observation.
    """
    rows=d.get('transfer_proof',{}).get('rows',())
    hit=next((x for x in rows if x['signal']==name),None)
    if (not hit or hit.get('kind')!='inline' or hit.get('uses_proved') is not True
            or len(hit.get('consumers',()))!=1):return
    target=hit['consumers'][0]
    point=loads.get(target)
    if (not point or point.get('type')!='supply' or point.get('consistent') is not True
            or not point.get('loads') or not point.get('back') or not point.get('supply')):return
    expr=d.get('logic',{}).get(name,{})
    if expr.get('behavior')!='comb' or not expr.get('expr'):return
    tree=F.parse(expr['expr'])
    def leaves(t):
        if isinstance(t,str):yield t,'no'
        elif t[0]=='!' and isinstance(t[1],str):yield t[1],'nc'
        elif t[0]=='|':
            for child in t[1:]:yield from leaves(child)
        else:yield None,None
    need=list(leaves(tree))
    if any(x is None for x,_ in need) or len(set(need))!=len(need):return
    poles={}
    for p in d.get('wire_contacts',()):
        term=p['drive'],p['kind']
        if p['output']!=target or term not in need:continue
        k=p['owner']
        c=coils.get(k,{})
        physical=p.get('mechanical',p['kind'])
        if (term in poles or p['left']!=point['supply_node'] or p['right']!=point['end']
                or p.get('supply')!=point['supply'] or not p.get('pins') or not c.get('matched')
                or c.get('driver')!=p['drive'] or physical not in ('no','nc')
                or (physical!=p['kind'])!=bool(c.get('invert'))
                or tested.get(k,{}).get('disagree')!=0):return
        poles[term]=dict(id=p['id'],owner=k,closes_on=physical=='no',pins=p['pins'])
    if set(poles)!=set(need):return
    paths=[poles[t] for t in need]
    return dict(signal=name,kind='embedded',consumer=target,paths=paths,owners={},response=[],
                points=[p['id'] for p in paths],destinations=point['loads'],rail=point['supply'],
                status=True,issues=[])


def branch_value(probe,state,moved,point,period,t):
    if any(p['owner'] not in moved for p in probe['paths']):return None
    closed=any(bool(moved[p['owner']])==p['closes_on'] for p in probe['paths'])
    # The predicate is conductivity. The lamp has separate conditions.
    # Keep a separate witness even when this branch has no supply.
    rail=bool(state.get(probe['rail'],False))
    on=level(point,period,t)
    status=('other_branch' if not closed and on and rail else
            'backfeed' if on and not rail else 'inactive' if not closed else
            'unpowered' if not rail else 'received' if on else 'lost')
    seq=probe['response']
    if not seq or (seq[-1]['period'],seq[-1]['status'])!=(period,status):
        seq.append(dict(period=period,time=t,status=status))
    return closed


def instruments(d,requested):
    """Resolve loads, dry outputs, motor poles and internal receiving contacts."""
    loads={q['signal']:q for q in d['service_endpoints']['rows']}
    motors={q['command']:q for q in d.get('actuator_ports',())}
    routes={q['duty']:q for q in d.get('motor_interfaces',())}
    driven=defaultdict(list)
    for pole in d.get('wire_contacts',()):
        if pole.get('drive') in requested and not pole.get('self_hold'):
            driven[pole['drive']].append(pole)
    coils={q['id']:q for q in d.get('coils',())}
    tested={q['id']:q for q in d['service_energy']['coils']}
    for name in sorted(requested):
        part=loads.get(name)
        if part:
            yield dict(signal=name,kind=part['type'],destinations=part['loads'],points=[part['supply_node'],part['end']],
                       issues=part['issues'],status=part['consistent'],owners={},continuity=part.get('continuity'))
            continue
        output=motors.get(name)
        if output:
            route=routes.get(output['host'],{})
            way=output['role']
            point=route.get('contacts',{}).get(way,{})
            owner=point.get('owner')
            c=coils.get(owner,{})
            ok=(route.get('mapped') and route.get('commands',{}).get(way)==name
                and list(output['pair'])==[route.get('common'),route.get(way)]
                and route.get('feed')==output['feed'] and point.get('kind')=='no'
                and bool(point.get('poles')) and c.get('driver')==name and not c.get('invert')
                and c.get('matched') and tested.get(owner,{}).get('disagree')==0)
            yield dict(signal=name,kind='motor',destinations=[output['host']],points=output['pair'],
                       owners={owner:False} if owner else {},issues=[] if ok else ['motor_route'],
                       pins=point.get('poles',[]),status=True if ok else None)
            continue
        terms=driven.get(name,[])
        if not terms and (branch:=embedded(d,name,loads,coils,tested)):
            yield branch
            continue
        owners={}
        missing=set()
        sinks=set()
        for pole in terms:
            k=pole.get('owner')
            c=coils.get(k,{})
            group=pole.get('shared_by') or [pole.get('output')]
            sinks.update(x for x in group if x)
            if (not k or not c.get('matched') or c.get('driver')!=name or not pole.get('pins')
                    or tested.get(k,{}).get('disagree')!=0
                    or pole.get('mechanical',pole['kind']) not in ('no','nc')
                    or (pole.get('mechanical',pole['kind'])!=pole['kind'])!=bool(c.get('invert'))):
                missing.add('coil_or_pins')
            else:owners[k]=bool(c.get('invert'))
        if not terms or not sinks:missing.add('no_direct_receiver')
        yield dict(signal=name,kind='armature' if terms else 'internal',
                   issues=sorted(missing),owners=owners,destinations=sorted(sinks),
                   points=[q['id'] for q in terms],status=None if missing else True)


def episodes(rows):
    """Yield the nonempty intervals of a premise."""
    current=[]
    for t,until,active,observations in rows:
        if until<=t:continue
        if not active:
            if current:yield current
            current=[]
        else:current.append((t,until,observations))
    if current:yield current


def evaluate(episode,expected,probes):
    opening=episode[0][0]
    end=episode[-1][1]
    evidence=[]
    for k,desired in sorted(expected.items()):
        record=probes[k]
        observed=[(t,values[k]) for t,_,values in episode]
        first=next((t for t,b in observed if b is desired),None)
        gap=next((t for t,b in observed if b is None),None)
        lost=next((t for t,b in observed if first is not None and t>first and b is not desired and b is not None),None)
        missing=record['status'] is None or gap is not None
        # Known disagreement remains an error even when another sample is missing.
        status=('different' if record['status'] is False else 'interrupted' if lost is not None else
                'open' if missing else 'absent' if first is None else 'delayed' if first>opening else 'held')
        evidence.append(dict(signal=k,desired=desired,first=first,lost=lost,unobserved=gap,status=status))
    failures={'absent','interrupted','different'}
    states={p['status'] for p in evidence}
    arrived=[p['first'] for p in evidence if p['first'] is not None]
    seen=False if states&failures else None if 'open' in states else True
    # The contact can be tested electrically even if the receiving device
    # has not been specified. Preserve the stricter end-to-end verdict too.
    ports=set()
    local=[]
    for e in evidence:
        k=e['signal']
        r=probes[k]
        terminal=(r.get('kind')=='contact' and r.get('continuity') is True and
                  r.get('issues')==['recipient'] and not r.get('destinations') and
                  len(r.get('points',()))==2 and r['points'][0]!=r['points'][1])
        if terminal:ports.add(k)
        if e['lost'] is not None or e['status'] in failures:local.append(False)
        elif e['unobserved'] is not None:local.append(None)
        elif e['status']=='open' and not terminal:local.append(None)
        else:local.append(e['first'] is not None)
    contact=False if False in local else None if None in local or not local else True
    return dict(start=opening,until=end,arrived=max(arrived) if seen is True else None,
                held=seen,late=bool('delayed' in states),signals=evidence,
                terminal=contact,terminal_at=max(arrived) if contact is True else None,
                open_recipients=sorted(ports))


def analyse(d):
    properties=d.get('service_implications',{}).get('rows',())
    if not properties or not d.get('service_endpoints') or not d.get('service_energy'):return
    rules={}
    targets=set()
    for p in properties:
        wanted=literals(F.parse(p['must']))
        eligible=p['reference']['status']!='outside'
        rules[p['id']]=dict(id=p['id'],refs=p['refs'],premise=p['given'],must=p['must'],
          requested=wanted,reference=p['reference']['status'],actual=p['actual']['status'],
          eligible=eligible,episodes=[],approval=False)
        if wanted and eligible:targets.update(wanted)
    if not targets:return
    probes={r['signal']:r for r in instruments(d,targets)}
    endpoints={q['signal']:q for q in d['service_endpoints']['rows']}
    for key,trace,windings,travel,end in powered(d):
        samples=[]
        coverage=next((q for q in d['service_endpoints'].get('cases',()) if q['period']==key),{})
        for t,until,state,moved,_,_ in frames(trace,windings,travel,end):
            if t>=until:continue
            values={}
            for n,w in probes.items():
                owners=w['owners']
                if n in endpoints:
                    values[n]=level(endpoints[n],key,t) if coverage.get('duration')==end else None
                elif w['kind']=='embedded':
                    values[n]=branch_value(w,state,moved,endpoints[w['consumer']],key,t) if coverage.get('duration')==end else None
                elif owners and owners.keys()<=moved.keys():
                    positions={bool(moved[k])!=invert for k,invert in owners.items()}
                    # Mixed armatures are physically unsettled. A mixed value
                    # never demonstrates an all-poles level.
                    values[n]=next(iter(positions)) if len(positions)==1 else 'mixed'
                else:values[n]=None
            samples.append((t,until,dict(state),values))
        for r in rules.values():
            if not r['eligible'] or not r['requested']:continue
            given=F.parse(r['premise'])
            keys=F.names(given)
            if not keys<=set(d.get('frame_signals',())):
                r['missing_premise']=True
                continue
            sequence=((t,u,F.ref(given,{k:bool(x.get(k)) for k in keys}),v) for t,u,x,v in samples)
            for span in episodes(sequence):
                result=evaluate(span,r['requested'],probes)
                r['episodes'].append(dict(period=key,**result))
    counts=Counter()
    local_counts=Counter()
    for r in rules.values():
        items=r['episodes']
        r['status']=s=('outside' if not r['eligible'] else 'expression' if not r['requested']
             else 'open' if r.get('missing_premise') else 'unobserved' if not items else
             'different' if any(v['held'] is False for v in items) else
             'open' if any(v['held'] is None for v in items) else
             'actual_only' if r['reference']!='met' else
             'after_travel' if any(v['late'] for v in items) else 'throughout')
        counts[s]+=1
        r['terminal']=('outside' if not r['eligible'] else 'unsupported' if not r['requested']
            else 'unobserved' if not items else 'different' if any(v['terminal'] is False for v in items)
            else 'unresolved' if any(v['terminal'] is None for v in items)
            else 'actual_only' if r['reference']!='met'
            else 'after_travel' if any(v['terminal_at']>v['start'] for v in items) else 'throughout')
        local_counts[r['terminal']]+=1
        r['unconnected']=sorted({k for v in items for k in v['open_recipients']})
    observed={q for r in rules.values() if r['episodes'] for q in r['requested']}
    active=[probes[k] for k in sorted(observed)]
    for p in active:
        if p['kind']!='embedded':continue
        states={x['status'] for x in p['response']}
        p['energized_response']=(False if states&{'backfeed','lost'} else
                                 True if 'received' in states else None)
    rows=list(rules.values())
    summary=dict(rules=len(rules),status=dict(counts),terminal=dict(local_counts),observed=len(observed),
                  unresolved=sum(w['status'] is not True for w in active),
                  kinds=dict(Counter(p['kind'] for p in active)),
                  response_errors=[p['signal'] for p in active if p.get('energized_response') is False],
                  no_supply=[p['signal'] for p in active if any(z['status']=='unpowered' for z in p.get('response',()))],
                  cases=sum(len(r['episodes']) for r in rows),approved=False,
                  deadlines_assessed=False,rated_only=True)
    return dict(summary=summary,rows=rows,subjects=active,
                scope='receiver_state_through_end_of_premise',receipt=digest([rows,active,summary]))
