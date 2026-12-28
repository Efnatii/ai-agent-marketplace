"""Exercise a function with its neighbours replaced by their declared port states.

No generated expression tree and no simulation of the entire cabinet are used.
The test reads terminal numbers from the bill of devices. A separate integrated
check is still required for propagation, common mechanisms and timing.
"""
from __future__ import annotations

from .common import digest


def cut(m,net,rows,out):
    feed=net.get('feeds',{}).get(out)
    groups=[k for k in net['contacts'] if k['owner']==out]
    guards=[g for g in m['guards'] if g['output']==out]
    names={p['drive'] for p in groups}
    if feed:names.add(feed)
    terminals=[]
    for p in groups:
        dev=net['devices'][p['relay']]
        card=m['lib'][dev['code']]
        row=card['groups'][p['group']]
        port=('IN.' if p['drive'] in m['inputs'] else 'Y.')+p['drive']
        terminals.append(dict(ref=p['id'],pins=p['pins'],common=row[0],nc=row[1],no=row[2],
                              device=p['relay'],code=dev['code'],coil=dev['coil'],port=port,
                              group=p['group'],mapped=p['id'] in dev['uses'],kind=p['kind'],
                              drive=p['drive'],left=p['left'],right=p['right']))
    ports=sorted(names)
    vectors=set()
    for row in rows:
        states={**row['inputs'],**row['expected']}
        mask=tuple(bool(states[n]) for n in ports)
        obligations=tuple(sorted(g['ref'] for g in guards if not states[g['input']]))
        vectors.add((mask,bool(states[out]),obligations))
    return dict(name=out,feed=feed,ports=ports,groups=terminals,cases=sorted(vectors),
                rule=m['functions'][out]['ref'],guards={g['ref']:g['fault'] for g in guards})


def bench(config):
    """Independent reachability oracle using actual C/NC/NO pin assignments."""
    import networkx as nx
    issues=[]
    outputs={}
    faults=0
    traces=[]
    pins={}
    used=set()
    poles=config['groups']
    feed=config['feed']
    target='Y.'+config['name']
    source='Y.'+feed if feed else '24V'
    def miss(reason,**details):
        if len(issues)<4:
            issues.append(dict(reason=reason,output=config['name'],**details))
    if not poles or not config['cases']:
        miss('unit_missing')
    for p in poles:
        claim=(p['device'],p['common'])
        throw=p['pins'][1]
        on=p['no'] is not None and throw==p['no']
        if (claim in used or not p['mapped'] or p['pins'][0]!=p['common']
                or p['coil']!=[p['port'],'0V'] or (not on and (throw is None or throw!=p['nc']))
                or on!=(p['kind']=='no')):
            miss('unit_terminal',contact=p['ref'],pins=p['pins'])
        used.add(claim)
        pins[p['ref']]=on

    def observe(states,weld=None,jam=None):
        if feed and not states[feed]:
            return False,[]
        graph=nx.Graph()
        graph.add_nodes_from([source,target])
        for p in poles:
            value=jam[1] if jam and jam[0]==p['device'] else states[p['drive']]
            if value==pins[p['ref']] or p['ref']==weld:
                graph.add_edge(p['left'],p['right'],contact=p['ref'])
        if not nx.has_path(graph,source,target):
            return False,[]
        path=nx.shortest_path(graph,source,target)
        return True,[graph[a][b]['contact']for a,b in zip(path,path[1:])]

    for mask,want,conditions in config['cases']:
        states=dict(zip(config['ports'],mask,strict=True))
        observed,path=observe(states)
        if tuple(mask) in outputs and outputs[tuple(mask)]!=want:
            miss('unit_input_missing',inputs=states)
        outputs[tuple(mask)]=want
        if observed!=want:
            miss('unit_state',inputs=states,expected=want,observed=observed,path=path)
        traces.append(dict(inputs=states,expected=want,observed=observed,path=path))
        for ref in conditions:
            scenarios=[(p['ref'],None) for p in poles]
            if config['guards'][ref]=='mechanism':
                scenarios.extend((None,(d,v)) for d in sorted({p['device']for p in poles})for v in (False,True))
            for weld,jam in scenarios:
                faults+=1
                energized,path=observe(states,weld,jam)
                if energized:
                    miss('unit_guard',ref=ref,weld=weld,jam=jam,inputs=states,path=path)
    return dict(ok=not issues,inputs=config['ports'],feed=feed,output=config['name'],
                state_count=len(outputs),fault_count=faults,terminals=len(poles),
                traces=traces,issues=issues,fingerprint=digest(config))
