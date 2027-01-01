"""Candidate cable routes with one stationary tree and moving leaves.

Never borrow a door as a through-raceway. The envelope of a moving span is
a lower bound only. A path does not specify a manufactured cable, its strain
relief, insulation, or bend radius. The fixed design remains available.
"""
from collections import defaultdict,Counter
from math import pi
import networkx as nx
from .panel_route import adjacency,walk,pins,group,component_ids
from .panel_joint_routes import separated
from .panel_passage import leads
from .common import ensure


def connection(ends,cluster,moving,stations,grid,shortest):
    """Join door islands to one fixed component. No moving-to-moving edge."""
    grouped=defaultdict(set)
    for k in ends:grouped[cluster[k]].add(k)
    swinging=sorted(set(grouped)&moving)
    fixed=set(grouped)-moving
    if len(fixed)>1:return None,'no_fixed_tree'
    if not swinging and not fixed:return None,'no_ends'
    if not swinging:
        hubs=fixed
    else:
        hubs=set.intersection(*(set(stations.get(c,{}))for c in swinging))
        if fixed:hubs&=fixed
        if not hubs:return None,'no_anchor'
    best=None
    for hub in sorted(hubs):
        used=[stations[c][hub]for c in swinging]
        points=set(ends)
        for a in used:points.update([a['moving'],a['fixed']])
        # Separate trees inside each duct cluster. The leaves get exactly
        # one flexible lead even for a multi-terminal net on the same door.
        _,runs,_=walk(grid,cluster,points,shortest)
        flex=[[a['moving'],a['fixed']]for a in used]
        edges=runs+flex
        g=nx.Graph()
        g.add_nodes_from(points)
        for path in edges:g.add_edges_from(zip(path,path[1:]))
        ensure(nx.is_connected(g),'Не соединены концы расчётной трассы')
        cost=sum(a['max_mm']for a in used)
        fixed_mm=sum(grid[u][v]['distance']for path in runs for u,v in zip(path,path[1:]))
        score=(cost,fixed_mm,hub)
        if best is None or score<best[0]:
            best=(score,dict(hub=hub,length_bound=round(cost,3),segments=edges,
                             flex=[s['id']for s in used],ends=sorted(ends),complete=True))
    return best[1],None


def by_power(spec,faces,hinges,ducts,grid,old,spans,kind,strict):
    """Before picking the shortest wire, remove already incompatible channels."""
    def permit(tag):
        status=old.get(tag,{})
        current=set(status.get('types',()))
        return not status.get('over') and ('unknown' not in current) and (
                not current or (current=={kind} if strict else kind in current))
    allowed={k for k in grid if permit(k)}
    sub=grid.subgraph(allowed)
    labels=component_ids(sub)
    doors={labels[k]for k in sub if faces[sub.nodes[k]['face']]['role']=='door'}
    active=[r for r in ducts if r['id'] in allowed]
    # An empty but present duct can take a lead. Counts and separation are
    # checked again by the joint capacity assignment, including new transitions.
    landings=dict(fill=[dict(id=q['id'],cluster=labels[q['id']],count=1,face=q['face'])for q in active])
    stations=defaultdict(dict)
    for key in sorted(hinges):
        for z in leads(faces[key],hinges[key],faces,active,landings,stations=True,sector=True):
            ident=next((k for k,v in spans.items()if v['face']==key and
                 (v['moving'],v['fixed'])==(z['moving'],z['fixed'])),None)
            if not ident:
                ident='F'+str(len(spans)+1)
                spans[ident]=dict(z,id=ident,face=key)
            stations[z['cluster']][z['stationary_component']]=dict(z,id=ident,face=key)
    return labels,doors,stations,sub,{}


def improve(spec,faces,hinges,ducts,stock,data,grid,old,spans,original,ports,paths,trial):
    """Try alternate sites per AC/DC island. Keep the old feasible routes available."""
    selected=set(trial['used'])
    if len(selected)>=len(paths) or not trial.get('verified'):return paths,trial
    extended=dict(paths)
    models={};changes={}
    for name,path in sorted(paths.items()):
        if name in selected:continue
        domains={group(d)for _,d,_ in ports[name].values()}
        if len(domains)!=1 or 'unknown'in domains:continue
        kind=min(domains)
        for strict in (True,False):
            if (kind,strict) not in models:
                models[kind,strict]=by_power(spec,faces,hinges,ducts,grid,old,spans,kind,strict)
            search=models[kind,strict]
            if not set(path['ends'])<=search[0].keys():continue
            proposal,_=connection(path['ends'],*search)
            if not proposal:continue
            if (path['segments'],path['flex'])==(proposal['segments'],proposal['flex']):continue
            if path.get('accessories'):proposal.update(accessories=path['accessories'])
            proposal['via_compatible']=True
            extended[name]=proposal
            changes[name]=strict
            break
    if not changes:return paths,trial
    # Reserve chosen channels jointly. A second search must keep the earlier
    # feasible list as a subset, even if another tie-break would discard it.
    alt=separated(spec,stock,data,original,dict(links=extended),required=selected)
    if not alt.get('verified') or alt['added']<=trial['added']:return paths,trial
    ensure(selected<=set(alt['used']),'При добавлении трасс потеряны предыдущие')
    alt.update(initial=len(selected),reconsidered=len(changes),
               recovered=sorted(set(alt['used'])-selected))
    return extended,alt


def study(spec,result,data,access=None):
    faces={f['id']:f for f in spec['faces']}
    hinges={q['id']:q['axis']for q in result['passage']['cuts'] if q.get('axis')}
    if not hinges and not access:return
    original=result['routing']
    ducts=[o for o in spec['obstacles']if o['kind']=='duct']+result['added']
    stock=ducts+result['joints']['connections']
    grid=adjacency(faces,stock)
    clusters=component_ids(grid)
    leaf={clusters[k] for k in grid if faces[grid.nodes[k]['face']]['role']=='door'}
    labels=dict(fill=[dict(q,cluster=clusters[q['id']])for q in original['fill']])
    from .panel_grid import coords
    by_cluster=defaultdict(dict)
    spans={}
    outside=0
    for key in sorted(hinges):
        constrained=leads(faces[key],hinges[key],faces,ducts,labels,stations=True,sector=True)
        options=leads(faces[key],hinges[key],faces,ducts,labels,stations=True)
        outside+=len(options)-len(constrained)
        for z in constrained:
            # Keep a flexible span on the hinge side of its own door.
            # Transfer across the enclosure must use the fixed tree.
            face=faces[key]
            u=coords(face)[0]
            left,_,right,_=face['rect']
            if not left<=z['end'][u]<=right:
                raise ValueError('Конец гибкого участка за пределами двери')
            index='F'+str(len(spans)+1)
            span=spans[index]=dict(z,id=index,face=key)
            by_cluster[z['cluster']][z['stationary_component']]=span
    old={x['id']:x for x in original['fill']}
    from .panel_accessory_routes import project,missing_ports
    ports=pins(data)[0]
    projected=project(spec,result,access,ports) if access else None
    paths={};shortest={};skips=Counter();satellites=set()
    for k,q in sorted(original['links'].items()):
        gaps=set(q['gaps'])
        attached=[]
        if 'no_position' in gaps and projected and not gaps-{'disconnected','no_position'}:
            attached=projected['leads'].get(k,())
            if not attached or missing_ports(q,ports[k],attached):continue
            satellites.add(k)
        elif gaps!={'disconnected'}:continue
        ends=set(q['ends'])|{p['channel'] for p in attached}
        attempt,reason=connection(sorted(ends),clusters,leaf,by_cluster,grid,shortest)
        if not attempt:skips[reason]+=1;continue
        if attached:attempt['accessories']=attached
        paths[k]=attempt
    # Reserve all previous sections, prevent a new type conflict, and
    # respect the fill limits again for the union of all selected paths.
    trial=separated(spec,stock,data,original,dict(links=paths))
    paths,trial=improve(spec,faces,hinges,ducts,stock,data,grid,old,spans,original,ports,paths,trial)
    chosen=trial['used']
    bundles=defaultdict(lambda:defaultdict(list))
    samples=[]
    for name in chosen:
        q=paths[name]
        domains={group(d)for _,d,_ in ports[name].values()}
        ensure(len(domains)==1 and 'unknown'not in domains,'Нет единого класса нагрузки')
        kind=min(domains)
        for index in q['flex']:bundles[index][kind].append(name)
        seen=set(q['ends']).union(*q['segments'])
        conditions=[]
        for x in seen:
            if old.get(x,{}).get('mixed'):conditions.append('mixed')
            if old.get(x,{}).get('over'):conditions.append('over')
            if 'unknown' in old.get(x,{}).get('types',()):conditions.append('domain')
        samples.append(dict(net=name,domain=kind,flags=sorted(set(conditions)),**q))
    area=pi*(spec['assumptions']['wire_od']/2)**2
    wires=[]
    for k,b in sorted(bundles.items()):
        for kind,v in sorted(b.items()):
            a=spans[k]
            wires.append(dict(**a,nets=v,domain=kind,wires_min=len(v),
                  travel_mm=round(a['max_mm']-a['min_mm'],4),area_min_mm2=round(area*len(v),3)))
    summary=dict(disconnected=sum(q['gaps']==['disconnected']for q in original['links'].values()),
                 original=original['routed'],proposed=len(paths),screened=len(chosen),
                 flex_nets=sum(bool(q['flex'])for q in samples),fixed_nets=sum(not q['flex']for q in samples),
                 anchors=len(bundles),bundles=len(wires),off_face=outside,
                 flex_wires=sum(q['wires_min']for q in wires),
                 via_compatible=len(trial.get('recovered',())),
                 clean=sum(not q['flags']for q in samples),outside=original['unrouted']-len(samples),
                 verified=trial['verified'],applied=False,approval=False)
    if projected:
        summary.update(plate_pins=projected['positions'],plate_cohort=projected['eligible'],
            plate_owners=projected['matched'],plate_reachable=len(satellites),
            plate_connections=len(satellites&paths.keys()),plate_screened=len(satellites&set(chosen)))
        projected.update(selected=sorted(satellites&set(chosen)),connected=sorted(satellites&paths.keys()),
                         potential=sorted(satellites))
    return dict(summary=summary,routes=samples,anchors=wires,accessories=projected,unreachable=dict(skips),
                budgets=trial,pending=['hinge_loop','strain_relief','clearance','bend','thermal',
                                      'hinge_load','separation','stock','fixed_joint_mount'])
