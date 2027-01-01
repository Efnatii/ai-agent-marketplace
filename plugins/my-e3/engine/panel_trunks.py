"""Candidate physical links between isolated ducts on one rigid surface.

Each link is an actual stock segment with a three-dimensional volume.
Touching a hinge or the edge of a second mounting plane creates no edge.
"""
from collections import defaultdict
from itertools import combinations
import networkx as nx
from .panel_grid import box,rect,coords,overlaps,cut,EPS


def opening(a,b,normal):
    # A corner is not a transition. A channel whose lid merely touches
    # the back of a second run is likewise not a usable connection.
    transverse=2-normal
    size=[min(a[i+3],b[i+3])-max(a[i],b[i]) for i in range(3)]
    return size[normal]>EPS and min(size[1],size[transverse])>=-EPS and max(size[1],size[transverse])>EPS


def join(spec,estimate,original):
    """Shortest unobstructed links first, at most a spanning forest.

    Only the real occupied envelope is reused after remounting. Declare
    the displaced rail segments separately. No wire enters a virtual row.
    """
    from .panel_route import adjacency
    faces={f['id']:f for f in spec['faces']}
    cfg=spec['assumptions']
    width=cfg['channel']
    ducts=[o for o in original if o['kind']=='duct']+estimate['added']
    blockers=[o for o in original if o['kind']!='rail']+estimate['placements']+estimate['added']
    graph=adjacency(faces,ducts)
    parts=nx.utils.UnionFind(graph.nodes)
    for u,v in graph.edges:parts.union(u,v)
    ids={o['id']for o in blockers}
    items=defaultdict(list)
    for d in ducts:items[d['face']].append(d)
    selected=[]
    for key,options in sorted(items.items()):
        f=faces[key]
        if f['role']=='over':continue
        axis=coords(f)[1]
        l,b,r,h=f['rect']
        edge=cfg['edge']
        l+=edge;b+=edge;r-=edge;h-=edge
        if f['role']=='door':
            if f['hinge']=='min':l+=cfg['door_margin']
            else:r-=cfg['door_margin']
        if l>=r or b>=h:continue
        wall=box(f,l,b,r,h,40)
        # Exclude an out-of-depth duct and all obstacles in front of this
        # construction plane from adjacency and free-space projections.
        window=[o for o in blockers+selected if overlaps(wall,o['box']) and
                (o.get('kind')!='swing_keepout' or o.get('face')==key)]
        shapes=[rect(f,o['box'])for o in window]
        runs=[(d['id'],rect(f,d['box']),d['box'])for d in options if overlaps(wall,d['box'])]
        pairs=[]
        for (u,p,a),(v,q,t) in combinations(runs,2):
            if parts[u]==parts[v]:continue
            for i in (0,1):
                j=1-i
                lo=max(p[j],q[j],(l,b)[j])
                hi=min(p[j+2],q[j+2],(r,h)[j])
                if hi-lo<width-EPS:continue
                start=min(p[i+2],q[i+2])
                end=max(p[i],q[i])
                if start<(l,b)[i] or end>(r,h)[i] or end-start<=EPS:continue
                pairs.append((end-start,u,v,i,start,end,lo,hi,a,t))
        for length,u,v,i,start,end,lo,hi,a,t in sorted(pairs):
            if parts[u]==parts[v]:continue
            j=1-i
            exclude=[(q[j],q[j+2])for q in shapes if q[i]<end-EPS and q[i+2]>start+EPS]
            for left,right in cut(lo,hi,exclude):
                if right-left<width-EPS:continue
                x=(left+right-width)/2
                p=[start,x,end,x+width] if i==0 else [x,start,x+width,end]
                solid=box(f,*p,40)
                if any(overlaps(solid,o['box']) for o in window):continue
                if not opening(solid,a,axis) or not opening(solid,t,axis):continue
                k='new.tie.'+str(len(selected)+1)
                while k in ids:k+='_'
                ids.add(k)
                obj=dict(id=k,kind='duct',face=key,box=solid,serves=[],width=width,
                         title='Участок короба '+str(len(selected)+1),joins=[u,v],length=round(length,3))
                selected.append(obj)
                window.append(obj)
                shapes.append(p)
                parts.union(u,v)
                # Account for any other joined ducts on the same side.
                for s,_,outside in runs:
                    if opening(solid,outside,axis):parts.union(u,s)
                break
    return selected
