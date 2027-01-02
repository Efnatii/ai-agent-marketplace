"""Trace the excitation loop at every recorded switching instant.

Only normal, powered observations are admitted. This is an independent
continuity calculation on the emitted net names. It uses the observed memory
outputs, external inputs, rails and armature positions as boundary conditions.
It does not call the simulation's boolean evaluator or regenerate its events.
"""
from collections import defaultdict, Counter

from networkx import Graph,shortest_path
from networkx.utils import UnionFind

from .common import ensure


def powered(data):
    motion=data.get('service_motion',{})
    for case in motion.get('cases',()):
        if case.get('field'):
            yield case['id'],case['trace'],case['winding_trace'],case['armatures'],case['end']
    for i,path in enumerate(motion.get('paths',())):
        yield 'link.'+str(i),path['signal_trace'],path['winding_trace'],path['armatures'],path['end']
    demand=data.get('service_load',{})
    if demand.get('delayed_trace'):
        yield 'supply.0',demand['delayed_trace'],demand['windings'],demand['armatures'],demand['duration']


def frames(trace,windings,travel,end):
    states=defaultdict(dict)
    expected=defaultdict(dict)
    moves=defaultdict(dict)
    for history,merged in ((trace,states),(windings,expected)):
        for event in history:merged[event['t']].update(event['delta'])
    for event in travel['events']:moves[event['t']][event['owner']]=event['excited']
    mechanical=dict.fromkeys(travel['tracked'],False)
    logic=defaultdict(bool)
    log=defaultdict(bool)
    changes=sorted({0,end}|states.keys()|expected.keys()|moves.keys())
    ensure(changes[0]==0 and changes[-1]==end,'Событие за границами опыта')
    for i,at in enumerate(changes):
        # The state on [at, following) includes all committed movements.
        # Observe the last state at the horizon too, with zero residence.
        mechanical.update(moves.get(at,{}))
        logic.update(states.get(at,{}))
        log.update(expected.get(at,{}))
        yield at,changes[i+1] if i+1<len(changes) else at,logic,mechanical,log,at in moves and at not in states


def conductor_set(data,logic,actual):
    nodes=UnionFind()
    paths=Graph()
    def join(a,b,kind,ref):
        nodes.union(a,b)
        # One witness suffices. Parallel alternatives must not turn this
        # into a claim about how current divides between individual legs.
        if not paths.has_edge(a,b):
            paths.add_edge(a,b,kind=kind,ref=ref,first=a)
    for pole in data['wire_contacts']:
        lever=actual.get(pole['owner'])
        if lever is None:
            lever=bool(logic[pole['drive']])!=pole.get('released_input',False)
        if lever==(pole.get('mechanical',pole['kind'])=='no'):
            join(pole['left'],pole['right'],'pole',pole)
    for pickup in data['repeaters']:
        if pickup.get('tap'):continue  # shared contact already handled above
        lever=bool(logic[pickup['signal']])!=pickup.get('released_input',False)
        if lever==(pickup.get('mechanical',pickup['gate'])=='no'):
            join(pickup['supply'],pickup['after'],'input',pickup)
    for cell in data['cell_plan']:
        if cell['output']==cell['start']:continue  # actual holding loop
        enabled=logic[cell['signal']]
        bridge=cell.get('buffer')
        if bridge:
            if enabled and logic[bridge['rail']]:join(bridge['drain'],bridge['pair'][1],'sink',cell)
            enabled=actual[bridge['id']]
        if enabled and logic[cell['supply']]:join(cell['pair'][0],cell['output'],'buffer' if bridge else 'memory',cell)
    return nodes,paths


def path_witness(paths,start,end):
    """One contiguous path at the instant of pickup, in traversal order."""
    if start==end:return []
    seq=shortest_path(paths,start,end)
    result=[]
    for left,right in zip(seq,seq[1:]):
        arc=paths[left][right]
        q=arc['ref']
        special=arc['kind'] not in ('input','pole')
        kind=q.get('mechanical',q.get('kind',q.get('gate')))
        pins=list(q.get('pins') or ()) if not special else []
        reverse=arc['first']!=left
        if reverse:pins.reverse()
        unit=q.get('owner',q.get('id'))
        if arc['kind']=='buffer':unit=q['buffer']['id']
        # Use precisely the same input contact and group as the compiler's
        # inventory. A GROUP number is not a terminal assignment.
        contact=q.get('id')
        group=q.get('group_no')
        if arc['kind']=='input' and contact:
            contact=q.get('contact_id',contact+'.IN')
            group=q.get('group_no',1)
        result.append(dict(left=left,right=right,reverse=reverse,via=arc['kind'],
            owner=unit,contact=contact,pins=pins,signal=q.get('drive',q.get('signal')),
            kind=kind,group=group,conditional=special))
    return result


def collect(data,*,endpoints=None):
    """Distinguish physically timed poles, observed inputs and imposed memory."""
    coils={c['id']:c for c in data.get('coils',())}
    if not coils:return
    pairs={s:row['pair'] for s,row in data['supply_map'].items() if row.get('pair')}
    seen=set()
    arrived=set()
    rows=[]
    intervals=[]
    by_id={}
    for key,trace,windings,travel,end in powered(data):
        tracked=set(travel['tracked'])
        ensure(tracked<=coils.keys(),'Проверьте перечень физических катушек')
        if not tracked:continue
        poles=data['wire_contacts']
        timed=sum(p['owner'] in tracked for p in poles)
        totals=Counter()
        last={}
        high=set()
        low=set()
        opened={}
        toggles={}
        names=sorted(tracked)
        for at,following,state,positions,expected,extra in frames(trace,windings,travel,end):
            totals['frames']+=1
            totals['moves_only']+=int(extra)
            net,paths=conductor_set(data,state,positions)
            sources=defaultdict(set)
            for s,(positive,negative) in pairs.items():
                if state[s]:sources[net[positive]].add(positive)
            if endpoints is not None:endpoints.observe(key,at,following,state,net,sources)
            for name in names:
                c=coils[name]
                pos,neg=pairs[c['supply']]
                src=net[c['start']]
                back=net[c['back']]
                own=bool(state[c['supply']]) and src==net[pos]
                returned=back==net[neg]
                live=own and returned and src!=back
                desired=bool(expected[name])
                other=sorted(sources.get(src,set())-{pos})
                wrong=sorted(sources.get(back,set()))
                issue=live!=desired or other or wrong
                rec=by_id.setdefault(name,dict(id=name,signal=c['driver'],supply=c['supply'],
                    start=c['start'],back=c['back'],pair=[pos,neg],frames=0,live=0,disagree=0,ms=0,periods=[],events=[]))
                status=(desired,live,positions[name])
                if toggles.get(name,(False,False,False))!=status:
                    rec['events'].append(dict(case=key,t=at,reported=desired,conducting=live,moved=positions[name]))
                    toggles[name]=status
                if live:
                    if name not in opened:
                        opened[name]=dict(case=key,start=at,end=following,
                            feed=path_witness(paths,pos,c['start']),back=path_witness(paths,c['back'],neg))
                        rec['periods'].append(opened[name])
                    else:opened[name]['end']=following
                else:opened.pop(name,None)
                rec['frames']+=1
                rec['live']+=int(live)
                rec['ms']+=following-at if live else 0
                (high if live else low).add(name)
                if not issue:
                    last.pop(name,None)
                    continue
                rec['disagree']+=1
                totals['disagree']+=1
                details=dict(expected=desired,live=live,source=own,returned=returned,other=other,back_live=wrong)
                if name in last and last[name]['state']==details:
                    last[name]['end']=following
                else:
                    last[name]=dict(case=key,id=name,signal=c['driver'],start=at,end=following,state=details)
                    intervals.append(last[name])
        seen.update(tracked)
        arrived.update(high)
        rows.append(dict(case=key,duration=end,tracked=len(tracked),driven=len(high),both=len(high&low),
            frames=totals['frames'],moves_only=totals['moves_only'],timed_poles=timed,
            observed_poles=len(poles)-timed,disagree=totals['disagree'],ties=len(travel['ties'])))
    if not rows:return
    summary=dict(paths=len(rows),coils=len(coils),tracked=len(seen),ever_energized=len(arrived),
        frames=sum(row['frames'] for row in rows),moves_only=sum(row['moves_only'] for row in rows),
        samples=sum(q['frames'] for q in by_id.values()),disagree=sum(q['disagree'] for q in by_id.values()),
        windows=len(intervals),ties=sum(row['ties'] for row in rows),
        conditioned_outputs=sum(c['output']!=c['start'] for c in data['cell_plan']))
    receipts=[z for c in by_id.values() for z in c['periods']]
    summary.update(pickups=len(receipts),
        initial_live=sum(r['start']==0 for r in receipts),
        later_pickups=sum(r['start']>0 for r in receipts),
        without_pins=sum(any(not v['conditional'] and len(v['pins'])!=2
                     for v in r['feed']+r['back']) for r in receipts),
        conditional_pickups=sum(any(v['conditional'] for v in r['feed']+r['back']) for r in receipts))
    return dict(summary=summary,rows=rows,coils=list(by_id.values()),windows=intervals,
                scope='continuity_at_recorded_events',hardware_approval=False)
