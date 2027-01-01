"""Route a common perpendicular channel past the ends of occupied rows.

The search uses free intervals on the actual mounting face. No cabinet
corner, coincident projection or hinge creates a conductor.
"""
from collections import defaultdict
from itertools import chain
import networkx as nx

from .panel_grid import box,coords,cut,overlaps,rect,EPS
from .panel_trunks import opening


def free_window(f,cfg):
    l,b,r,t=f['rect']
    l+=cfg['edge'];b+=cfg['edge'];r-=cfg['edge'];t-=cfg['edge']
    if f['role']=='door':
        if f['hinge']=='min':l+=cfg['door_margin']
        else:r-=cfg['door_margin']
    return [l,b,r,t]


def links_on_face(f,cfg,obstacles,ducts,components):
    area=free_window(f,cfg)
    w=cfg['channel']
    if min(area[i+2]-area[i] for i in range(2))<w-EPS:return
    plane=box(f,*area,40)
    shapes=[rect(f,o['box']) for o in obstacles if overlaps(plane,o['box'])
            and (o.get('kind')!='swing_keepout' or o['face']==f['id'])]
    runs=[(d['id'],rect(f,d['box']))for d in ducts if overlaps(plane,d['box'])]
    for axis in (0,1):
        cross=1-axis
        stops=defaultdict(list)
        for k,r in runs:
            stops[r[cross]-w].append((k,r))
            stops[r[cross+2]].append((k,r))
        for x,edges in sorted(stops.items()):
            if x<area[cross]-EPS or x+w>area[cross+2]+EPS:continue
            if len({components[k]for k,_ in edges})<2:continue
            blocks=[(q[axis],q[axis+2])for q in shapes
                    if q[cross]<x+w-EPS and q[cross+2]>x+EPS]
            for lo,hi in cut(area[axis],area[axis+2],blocks):
                # Require a full slot, not a corner or a hairline opening.
                hits=[(k,max(lo,r[axis]),min(hi,r[axis+2])) for k,r in edges
                      if min(hi,r[axis+2])-max(lo,r[axis])>=w-EPS]
                reach=len({components[k]for k,_,_ in hits})
                if reach<2:continue
                start=min(a for _,a,_ in hits)
                end=max(b for _,_,b in hits)
                if end-start>2000+EPS:continue
                coords2=[start,x,end,x+w]if axis==0 else [x,start,x+w,end]
                yield -reach,end-start,coords2,sorted(k for k,_,_ in hits)


def connect(spec,estimate,original,*,passes=3):
    from .panel_route import adjacency
    faces={u['id']:u for u in spec['faces']}
    cfg=spec['assumptions']
    ducts=[z for z in original if z['kind']=='duct']+estimate['added']
    blockers=[z for z in original if z['kind']!='rail']+estimate['placements']+estimate['added']
    ids={z['id']for z in chain(blockers,original)}
    graph=adjacency(faces,ducts)
    components=nx.utils.UnionFind(graph.nodes)
    for a,b in graph.edges:components.union(a,b)
    sides=defaultdict(list)
    for z in ducts:sides[z['face']].append(z)
    selected=[]
    for cycle in range(passes):
        count=len(selected)
        for key,side in sorted(sides.items()):
            f=faces[key]
            if f['role']=='over':continue
            candidates=sorted(links_on_face(f,cfg,blockers,side,components))
            for _,length,bounds,hits in candidates:
                if len({components[k] for k in hits})<2:continue
                solid=box(f,*bounds,40)
                if any(overlaps(solid,x['box']) for x in blockers
                       if x.get('kind')!='swing_keepout' or x['face']==key):continue
                joints=[d['id']for d in side if opening(solid,d['box'],coords(f)[1])]
                if not set(hits)<=set(joints):continue
                k='new.spine.'+str(1+len(selected))
                while k in ids:k+='_'
                ids.add(k)
                obj=dict(id=k,kind='duct',face=key,box=solid,serves=[],width=cfg['channel'],
                         title='Продольный короб '+str(1+len(selected)),joins=sorted(joints),
                         length=round(length,3),pass_no=cycle+1)
                selected.append(obj)
                side.append(obj);blockers.append(obj)
                components.union(k,*joints)
        if len(selected)==count:break
    return selected
