"""Trace compiled nets on a measured duct grid, without terminal-box nodes.

Only the shared part of a net is counted once per channel. This is a lower
bound, not an installed cable schedule. Flexible links/door loops are never
inferred from coincident endpoints on two distinct surfaces.
"""
from collections import defaultdict, Counter
from itertools import combinations
import networkx as nx
import math

from .panel_grid import rect,coords
from .panel_trunks import opening
from .panel_wireway import section


def group(domain):
    return 'DC' if domain.startswith('DC') else 'AC' if domain.startswith('AC') else 'unknown'


def component_ids(grid):
    """Stable identifiers for full grids and filtered NetworkX subgraphs."""
    groups=sorted(nx.connected_components(grid),key=min)
    return {k:i for i,part in enumerate(groups) for k in sorted(part)}


def adjacency(faces,ducts):
    g=nx.Graph()
    flat={}
    for d in ducts:
        r=rect(faces[d['face']],d['box'])
        k=d['id']
        flat[k]=r
        g.add_node(k,face=d['face'],center=((r[0]+r[2])/2,(r[1]+r[3])/2))
    from .panel_joint_routes import port
    for a,b in combinations(ducts,2):
        if a['face']!=b['face']:
            if not ('bridge_to' in a or 'bridge_to' in b) or not port(faces,a,b):continue
            cost=sum(abs(a['box'][i]+a['box'][i+3]-b['box'][i]-b['box'][i+3])/2 for i in range(3))
        else:
            if not opening(a['box'],b['box'],coords(faces[a['face']])[1]):continue
            p,q=g.nodes[a['id']]['center'],g.nodes[b['id']]['center']
            cost=abs(p[0]-q[0])+abs(p[1]-q[1])
        g.add_edge(a['id'],b['id'],distance=max(.01,cost))
    return g


def pins(data):
    remaining=set()
    rows=defaultdict(dict)
    links=data.get('supply_map',{})
    def add(net,owner,pin,domain,label):
        if not net:return
        key=(owner,pin or label)
        rows[net][key]=(owner,domain,label)
    for c in data.get('coils',[]):
        add(c['start'],c['id'],'A1',c['domain'],'coil')
        add(c['back'],c['id'],'A2',c['domain'],'return')
    for w in data.get('wire_contacts',[]):
        label=w.get('pins') or [None,None]
        domain=links.get(w['supply'],{}).get('domain','unknown')
        add(w['left'],w['owner'],label[0],domain,'common.'+str(w['group_no']))
        add(w['right'],w['owner'],label[1],domain,w['id'])
    for p in data.get('repeaters',[]):
        if p.get('tap'):continue
        label=p.get('pins') or [None,None]
        domain=links.get(p['origin'],{}).get('domain','unknown')
        add(p['supply'],p['id'],label[0],domain,'source')
        add(p['after'],p['id'],label[1],domain,'target')
    for rail in links.values():
        for tag in rail.get('pair',[]):
            if tag in rows:remaining.add(tag)
    for c in data.get('circuits',[]):
        if c.get('request') in rows and c.get('request')!=c.get('source') and not any(
                y[2]=='coil' for y in rows[c['request']].values()):
            remaining.add(c['request'])
    return rows,remaining


def exit_side(label):
    return 0 if label in ('return','target') or label.startswith('common.') else 1


def walk(grid,clusters,endpoints,shortest):
    """Share the same tree calculation between the placer and the final report."""
    islands=defaultdict(set)
    for k in sorted(endpoints):islands[clusters[k]].add(k)
    split=len(islands)>1
    walked=set(endpoints)
    parts=[]
    for _,points in sorted(islands.items()):
        connected={min(points)}
        targets=set(points)-connected
        while targets:
            best=None
            for a in sorted(connected):
                if a not in shortest:
                    shortest[a]=nx.single_source_dijkstra(grid,a,weight='distance')
                lengths,paths=shortest[a]
                for b in sorted(targets):
                    if b not in lengths:continue
                    rec=(lengths[b],a,b)
                    if best is None or rec<best:best=rec
            if best is None:
                split=True
                break
            _,a,b=best
            path=shortest[a][1][b]
            parts.append(path)
            walked.update(path)
            connected.update(path)
            targets-=connected
    return walked,parts,split


def route(spec,result,data):
    faces={f['id']:f for f in spec['faces']}
    placed={d['id']:d for d in result['placements']}
    bins={r['id']:r for r in result['rows']}
    cfg=spec['assumptions']
    ducts=[x for x in spec['obstacles'] if x['kind']=='duct']+result['added']
    grid=adjacency(faces,ducts)
    clusters=component_ids(grid)
    routes={};occupancy=defaultdict(set);power=defaultdict(set)
    nets,open_ends=pins(data)
    broken=Counter();resolved=0;port_count=0;contacts=0
    without=Counter();domain_by_net={};internals=0
    shortest={}
    for net,ports in sorted(nets.items()):
        endpoints=set()
        domains=set()
        missing=set();absent=set()
        if net in open_ends:missing.add('boundary')
        if len(ports)<2:missing.add('single_pin')
        if not missing:internals+=1
        for owner,domain,side in ports.values():
            contacts+=1
            if owner not in placed:
                missing.add('no_position');absent.add(owner);without[owner]+=1
                continue
            unit=placed[owner]
            row=bins[unit['row']]
            fid=row['face']
            view=rect(faces[fid],unit['box'])
            # A routing sketch can use either exit only under a declared
            # convention. Terminal heights require the actual part drawing.
            level=exit_side(side)
            channel=row['ducts'][level]
            duct=grid.nodes[channel]['center']
            if abs(duct[1]-view[1+2*level])>cfg['reach']:missing.add('reach')
            endpoints.add(channel)
            domains.add(group(domain))
            port_count+=1
        walked,parts,split=walk(grid,clusters,endpoints,shortest)
        if split:missing.add('disconnected')
        for duct in walked:
            occupancy[duct].add(net);power[duct].update(domains)
        if missing:broken.update(missing)
        else:resolved+=1
        domain_by_net[net]=domains
        routes[net]=dict(ports=len(ports),ends=sorted(endpoints),segments=parts,absent=sorted(absent),
                         gaps=sorted(missing),complete=not missing)
    fill=[]
    proposed={q['id']for q in result['added']}
    for d in ducts:
        key=d['id']
        f=faces[d['face']]
        capacity,stock=section(f,d,cfg,key in proposed)
        used=len(occupancy[key])*math.pi*(cfg['wire_od']/2)**2
        fill.append(dict(id=key,face=f['id'],cluster=clusters[key],count=len(occupancy[key]),
                         article=stock['article'] if stock else None,
                         capacity_mm2=round(capacity,3),required_mm2=round(used,3),
                         ratio=round(used/capacity,4) if capacity else None,over=used>capacity,
                         types=sorted(power[key]),mixed={'AC','DC'}<=power[key]))
    over={s['id']for s in fill if s['over']}
    mixed={s['id']for s in fill if s['mixed']}
    clear=0;available=0
    for name,q in routes.items():
        path=set(q['ends'])
        for segment in q['segments']:path.update(segment)
        limits=[]
        if path & over:limits.append('capacity')
        if path & mixed:limits.append('separation')
        if not domain_by_net[name] or 'unknown' in domain_by_net[name]:limits.append('domain')
        q['limits']=limits
        clear+=q['complete'] and not limits
        available+=not (set(q['gaps'])-{'disconnected'})
    return dict(nets=len(routes),routed=resolved,unrouted=len(routes)-resolved,issues=dict(broken),
            internal=internals,located=available,absent=dict(sorted(without.items())),clear=clear,
            pins=contacts,placed_pins=port_count,groups=len(set(clusters.values())),
            overfilled=sum(z['over'] for z in fill),mixed=sum(z['mixed'] for z in fill),
            fill=fill,links=routes,accepted=False,
            scope='Короба на одной поверхности. Перемычки между панелями и гибкие участки дверей требуют своих трасс. '
                  'Одна жила на общую часть сети. Наполнение предварительное, смешение AC/DC требует проверки.')
