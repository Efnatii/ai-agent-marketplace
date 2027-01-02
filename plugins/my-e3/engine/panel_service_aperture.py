"""Independent replay of a pushbutton-to-seal circuit on recorded armatures.

Identify poles that every path to the request must cross BEFORE pickup.
Windows are conditional on the given run. Holding contacts are not valid
initial feeds. Never conclude impossibility outside that trajectory.
"""
import itertools
import networkx as nx
from .common import digest
from .panel_service_energy import frames
from .panel_pole_replay import timings


def topology(circuit,contacts,signal,button):
    if circuit.get('proof') is not True or not circuit.get('holding_contact'):return
    poles={p['id']:p for p in contacts if p['id'] in circuit['points']}
    if set(poles)!=set(circuit['points']):return
    hold=poles.get(circuit['holding_contact'])
    if not hold or not hold.get('self_hold') or hold['drive']!=signal:return
    parts=[p for p in poles.values() if p is not hold]
    if any(p.get('self_hold') or p.get('shared_by') or p.get('supply')!=circuit['supply']
           or p.get('mechanical',p['kind']) not in ('no','nc') for p in parts):return
    a,b=circuit['source'],circuit['request']
    def available(no=None):
        net=nx.Graph()
        net.add_nodes_from([a,b])
        net.add_edges_from((p['left'],p['right']) for p in parts if p['id']!=no)
        return nx.has_path(net,a,b)
    if not available():return
    necessary=[p for p in parts if not available(p['id'])]
    if (not necessary or not any(p['drive']==button and p['kind']=='no' for p in necessary)):return
    return hold,parts,necessary


def add(times,t,end):
    if times and times[-1][1]==t:times[-1][1]=end
    else:times.append([t,end])


def analyse_path(spec,bank,signals,positions,window):
    hold,parts,required=spec
    allowed={p['id']:[] for p in required}
    energized=[]
    presses=[]
    secured=[]
    source,target,rail=signals
    button,duration=window
    for t,u,state,moved,_,_ in positions:
        if u<=t:continue
        network=nx.Graph()
        network.add_nodes_from([source,target])
        if state.get(button,False):add(presses,t,u)
        if moved.get(hold['owner']):add(secured,t,u)
        for p in parts:
            key=p['owner']
            if key in bank and key not in moved:return
            level=moved.get(key)
            if level is None:level=bool(state.get(p['drive'],False))!=p.get('released_input',False)
            if bool(level)==(p.get('mechanical',p['kind'])=='no'):
                network.add_edge(p['left'],p['right'])
                if p['id'] in allowed:add(allowed[p['id']],t,u)
        if state.get(rail,False) and nx.has_path(network,source,target):add(energized,t,u)
    if not presses:return
    disjoint=[]
    def address(p):
        return dict(id=p['id'],pin=p['pins'],drive=p['drive'],owner=p['owner'],
                    state=p.get('mechanical',p['kind']),closed=allowed[p['id']])
    for a,b in itertools.combinations(required,2):
        left,right=allowed[a['id']],allowed[b['id']]
        if not left or not right or any(x<z and y>w for x,y in left for w,z in right):continue
        separation=min(max(x-z,w-y) for x,y in left for w,z in right)
        disjoint.append(dict(left=a['id'],right=b['id'],gap_ms=separation,
                             includes_button=button in (a['drive'],b['drive'])))
    make=bank[hold['owner']]['make']
    efforts=[dict(start=t,end=u,room=u-t-make,started=any(t<=x<u for x,y in secured)) for t,u in energized]
    return dict(button=button,presses=presses,hold=hold['owner'],nominal_ms=make,
        necessary=[address(p) for p in required],disjoint=disjoint,
        supply=rail,closed_path=energized,efforts=efforts,holding=secured,horizon=duration,
        result=('picked' if secured else 'no_path' if not efforts else
                'short' if all(r['room']<0 for r in efforts) else 'review'),
        approved=False)


def analyse(d):
    if not d.get('edge_seals') or not d.get('service_motion'):return
    circuits={q['signal']:q for q in d['circuits']}
    bank=timings(d,downstream=True)
    traces=[(c['id'],c['trace'],c) for c in d['service_motion']['cases']]
    traces.extend(('link.'+str(j),c['signal_trace'],c) for j,c in enumerate(d['service_motion']['paths']))
    rows=[]
    for seal in d['edge_seals']:
        key=seal['signal']
        button=seal['before']['expr']
        c=circuits.get(key)
        if not c:continue
        spec=topology(c,d['wire_contacts'],key,button)
        if not spec or spec[0]['owner'] not in bank:continue
        for label,trace,r in traces:
            if not any(e['delta'].get(button) for e in trace):continue
            positions=frames(trace,r['winding_trace'],r['armatures'],r['end'])
            obs=analyse_path(spec,bank,(c['source'],c['request'],c['supply']),positions,(button,r['end']))
            if obs:rows.append(dict(period=label,signal=key,field=r.get('field',True),**obs))
    return dict(rows=rows,summary=dict(paths=len(rows),
        without_path=sum(q['result']=='no_path' for q in rows),
        field_without_path=sum(q['field'] and q['result']=='no_path' for q in rows),
        captured=sum(q['result']=='picked' for q in rows),approval=False),
        receipt=digest(rows),scope='observed_local_paths_only')
