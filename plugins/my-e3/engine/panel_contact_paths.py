"""Trace contact loads through the synthesized network without assigning field currents."""
from collections import defaultdict, Counter

import networkx as nx


def incidences(legs,origin,sink):
    """Union of all simple routes and mandatory legs, including parallel arms.

    Vertices and biconnected components form a forest. Edges in components on
    its origin-to-sink path are the possible conductors. A single-edge block
    with one actual leg is unavoidable. This ignores operating state, thus only
    a bound and never evidence that all loads energise together.
    """
    if not origin or not sink or origin==sink:return {}
    graph=nx.Graph()
    members=defaultdict(list)
    for x in legs:
        u,v=x['left'],x['right']
        if u==v:continue
        graph.add_edge(u,v)
        members[frozenset((u,v))].append(x['id'])
    if origin not in graph or sink not in graph or not nx.has_path(graph,origin,sink):return {}
    forest=nx.Graph()
    parts={}
    for i,edges in enumerate(nx.biconnected_component_edges(graph)):
        key=('block',i)
        parts[key]=[w for e in edges for w in members[frozenset(e)]]
        for n in {v for e in edges for v in e}:forest.add_edge(key,n)
    path=nx.shortest_path(forest,origin,sink)
    return {leg:len(parts[k])==1 for k in path if k in parts for leg in parts[k]}


def inspect(data,rows):
    """The same physical load may be switched by several contacts. Never sum across rows."""
    edges={p['id']:p for p in data.get('wire_contacts',())}
    receivers={r['signal']:r for r in data.get('circuits',())}
    taps={c['id']:c for c in data.get('power_components',())}
    on_pin=defaultdict(list)
    output=defaultdict(list)
    for c in data.get('coils',()):
        on_pin[c['start']].append(c)
    for r in taps.values():
        if r['kind']=='load':output[r['signal']].append(r)
    where=defaultdict(list)
    missing=[]
    taps_direct=[]
    for sig,c in receivers.items():
        pins=('request','reset','trigger')
        for pin in pins:
            sink=c.get(pin)
            if not sink or (pin=='trigger' and sink==c.get('request')):continue
            if sink==c.get('source') and not c.get('points'):
                taps_direct.append(dict(signal=sig,terminal=pin,source=sink))
                continue
            routes=incidences((edges[a] for a in c['points'] if a in edges),c['source'],sink)
            if not routes:
                missing.append(dict(signal=sig,terminal=pin))
                continue
            remote=[]
            causes=[]
            if c['supply']=='DRY':causes.append('external_load')
            elif (c.get('behavior','comb') not in ('comb','threshold') and not c.get('self_hold')) or pin!='request':
                # The input of a time or memory unit is not its switched output.
                causes.append('command_port')
            else:
                for q in on_pin[sink]:
                    if q.get('supply')!=c['supply'] or q.get('back')!=c.get('back'):
                        causes.append('different_return')
                    else:remote.append(q['id'])
                for q in output[sig]:
                    if q.get('supply')!=c['supply']:causes.append('different_return')
                    else:remote.append(q['id'])
                if not remote:causes.append('unmapped_port')
            if c.get('supply')!='DRY' and (c.get('supply_unassigned') or not c.get('closed_supply')):
                causes.append('source')
            for k,required in routes.items():
                where[k].append(dict(signal=sig,role=pin,required=required,loads=sorted(set(remote)),
                                     unknown=sorted(set(causes))))
    counts=Counter()
    for r in rows:
        paths=[]
        unknown=set()
        consumers=set(r.get('feeds',()))
        if r['mode']!='pickup':
            for k in r['contacts']:
                if not where.get(k):unknown.add('missing_path')
                for edge in where.get(k,()):
                    paths.append(dict(edge,contact=k))
                    consumers.update(edge['loads'])
                    unknown.update(edge['unknown'])
        if r['mode']=='pickup':kind='pickup'
        elif not paths:kind='missing'
        elif not consumers:kind='port'
        elif len({p['signal'] for p in paths})>1 or not all(p['required'] for p in paths):kind='envelope'
        else:kind='series'
        values=[taps.get(key,{'id':key}) for key in sorted(consumers)]
        no_steady=[q['id'] for q in values if q.get('ma') is None]
        no_peak=[q['id'] for q in values if q.get('pickup_ma') is None or q.get('pickup_ms') is None]
        if any(q.get('supply')!=r['source'] for q in values):unknown.add('different_return')
        if not values and not unknown:unknown.add('unmapped_port')
        if not r.get('domain'):unknown.add('domain')
        def sum_all(key,absent):
            return round(sum(c[key] for c in values),6) if values and not absent and not unknown else None
        r['paths']=dict(kind=kind,branches=paths,consumers=sorted(consumers),
            nominal_ma=sum_all('ma',no_steady),peak_ma=sum_all('pickup_ma',no_peak),
            missing_current=no_steady,missing_peak=no_peak,unknown=sorted(unknown),physical_approval=False)
        if r['mode']=='direct' and kind=='series' and not unknown and values:
            from .panel_contact_ledger import load_check
            r['load']=load_check(values,r.get('domain'),r.get('rating'))
        if r.get('load') and r['mode'] in ('stage','shared') and (kind!='series' or unknown or consumers!=set(r['feeds'])):
            # Do not qualify the entire pole by the first matched coil.
            r['load']['missing'].append('network')
            if r['load']['within'] is not False:r['load']['within']=None
        counts[kind]+=1
    return dict(by_method=dict(counts),without_path=missing,direct=taps_direct,
                known_nominal=sum(p['paths']['nominal_ma'] is not None for p in rows),
                known_peak=sum(p['paths']['peak_ma'] is not None for p in rows))
