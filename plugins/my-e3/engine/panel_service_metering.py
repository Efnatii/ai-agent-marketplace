"""Trace measuring taps in the one normal topology.

The cost of tracing each supply is shared by all of its measuring branches.
Network reachability, consumption by a named device and assignment of a
device contact are separate observations. A lamp never proves metering.
"""
from collections import defaultdict
import networkx as nx
from .panel_power import AC,live_network,domain
from .common import ensure


def loads(d,branch,entry,by_pin):
    """Identify actual loads on a port, not other users of the same neutral."""
    groups=defaultdict(list)
    for a in d.get('phase_monitors',()):
        for end in a.get('groups',()):
            if end['entry']!=entry or end.get('service')!=branch:continue
            for p in end['points']:
                if p['net'] in by_pin and p['phase'] in AC[:3]:
                    groups[(a['host'],a['article'],p['pin'],p['phase'],p['net'],'phase')].append(a['signal'])
    for signal,unit in d.get('instruments',{}).items():
        if unit.get('origin')!=branch:continue
        for pin in unit.get('terminals',()):
            if pin not in AC:continue
            conductors=[k for k,v in by_pin.items() if v==pin]
            if len(conductors)!=1:continue
            groups[(signal,unit.get('model'),pin,pin,conductors[0],'monitor')].append(signal)
    for c in d.get('circuits',()):
        line=d.get('supply_map',{}).get(c.get('supply'),{})
        if not line.get('found') or not line.get('measurement') or line.get('source')!=branch:continue
        if not c.get('closed_supply') or line.get('pair')!=[c['source'],c['back']]:continue
        for address in (c['source'],c['back']):
            if address not in by_pin:continue
            item=(c['signal'],None,None,by_pin[address],address,'indicator' if c.get('role')=='indicator' else 'supply')
            groups[item].append(c['signal'])
    return [dict(device=k[0],article=k[1],pin=k[2],phase=k[3],point=k[4],role=k[5],
                 signals=sorted(set(v)),approved=False) for k,v in sorted(groups.items(),key=lambda r:str(r[0]))]


def observe(m,d):
    duties=m.get('duties',{})
    taps=[a for a in duties.values() if a['class'] in ('premeasure','bus_meter','residual')
          and a.get('domain')=='AC415']
    if not taps or not d.get('network'):return
    net=d['network']
    terminals={a['id']:a['conductors'] for a in net['ports']}
    entries={a['zone']:a['id'] for a in duties.values() if a['class']=='entry' and a['domain']=='AC415'}
    if not entries:return
    graph=live_network(net)
    edges={a['id']:a for a in net['arcs']}
    routes={}
    for key in entries.values():
        for phase,point in zip(AC,terminals.get(key,())):
            routes[key,phase]=nx.single_source_shortest_path(graph,point) if point in graph else {point:[point]}
    source_by_name={r['signal']:r.get('source_groups') for r in d.get('input_demand',())}
    unique=[];rows=[]
    for tap in sorted(taps,key=lambda a:a['id']):
        name=tap['id']
        lead=tap['class']=='premeasure'
        entry=(tap.get('service') or entries.get(tap['zone'].removeprefix('MEASURE_'))) if lead else entries.get(tap['zone'])
        pins=terminals.get(name,[])
        phases=list(domain(tap))
        if not tap.get('voltage_ref') and len(pins)==3 and phases==list(AC):phases=phases[:3]
        tasks=[x for x in d.get('instrument_channels',()) if x['service']==name]
        details=[]
        error=[]
        if entry not in entries.values():error.append('source')
        if not pins or len(pins)!=len(phases) or len(pins)!=len(set(pins)):error.append('ports')
        node_to_phase=dict(zip(pins,phases))
        sinks=loads(d,name,entry,node_to_phase)
        for t in tasks:
            if t['pins']!=pins or t['duty']!=entry:error.append('sensor')
        for phase,end in zip(phases,pins):
            expected=entry,phase
            origins=[token for token,r in routes.items()if end in r]
            points=routes.get(expected,{}).get(end,[])
            path=[]
            errors=[]
            if origins!=[expected]:errors.append('origin')
            for a,b in zip(points,points[1:]):
                parts=sorted(graph[a][b])
                if len(parts)>1:errors.append('parallel')
                for k in parts:
                    link=edges[k]
                    path.append(dict(arc=k,device=link['device'],service=link['service'],kind=link['kind'],
                                     pole=link.get('pole'),left=a,right=b))
            if any(a['service']==entry and a['kind']=='breaker' for a in path)==lead:
                errors.append('side')
            if phase!='N':
                expected_kind='fuse' if lead else 'breaker'
                if not any(q['kind']==expected_kind and q['service']==name for q in path):errors.append('protection')
            receivers=[q for q in sinks if q['point']==end]
            if any(q['phase']!=phase for q in receivers):errors.append('phase')
            details.append(dict(phase=phase,node=end,feed=points[0] if points else None,origins=origins,
                        path=path,matched=not errors,errors=sorted(set(errors)),receivers=receivers))
        signals=sorted({q['signal'] for q in tasks}|{s for x in sinks for s in x['signals']})
        assignments=[]
        for k in signals:
            if item:=source_by_name.get(k):
                assignments.append(dict(signal=k,numbered=item['numbered'],total=item['required']))
        rows.append(dict(duty=name,entry=entry,mode=tap.get('mode'),zone=duties.get(entry,{}).get('zone'),
             role=tap['class'],tag=tap.get('tag'),title=tap.get('title'),signals=signals,refs=tap.get('refs',[]),
             assignments=assignments,conductors=details,before=lead,errors=sorted(set(error)),
             matched=not error and bool(details) and all(k['matched'] for k in details),
             unused=[v['phase'] for v in details if not v['receivers']],approval=False))
        unique.extend((name,q['phase'])for q in details)
    ensure(len(unique)==len(set(unique)),'Повтор измерительного отвода')
    lines=[o for x in rows for o in x['conductors']]
    return dict(rows=rows,summary=dict(branches=len(rows),paths=len(lines),
          matched=sum(q['matched'] for q in lines),inconsistent=sum(not x['matched'] for x in rows),
          observed=sum(bool(q['receivers'])for q in lines),at_device=sum(any(s['pin'] for s in q['receivers'])for q in lines),
          unbound=sum(not q['receivers'] for q in lines),before=sum(x['before'] for x in rows),
          approval=False,measured=False))
