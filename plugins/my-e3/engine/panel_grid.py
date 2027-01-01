"""Conservative 3D bin generation from *measured* cable-duct and enclosure geometry.

A row is admissible only where two-sided wiring access exists. A second tier
requires positive evidence for the entire footprint below it. A door volume
is valid in the closed position only. Hinge sweeps are checked separately.
"""
from collections import Counter,defaultdict
import math
from .common import ensure
from .panel_rows import choose,materialize,usable

EPS=1e-6


def coords(f):
    return (0,2) if f['axis'][1]=='z' else (2,0)


def box(f,left,bottom,right,top,depth):
    u,w=coords(f)
    z=f['plane'];far=z+(depth if f['axis'][0]=='+' else -depth)
    a=[left,bottom,right,top]
    return ([a[0],a[1],min(z,far),a[2],a[3],max(z,far)] if u==0 else
            [min(z,far),a[1],a[0],max(z,far),a[3],a[2]])


def rect(f,b):
    u,w=coords(f)
    return [b[u],b[1],b[u+3],b[4]]


def overlaps(a,b):
    return all(a[i]<b[i+3]-EPS and b[i]<a[i+3]-EPS for i in range(3))


def overlap2(a,b):
    return a[0]<b[2]-EPS and b[0]<a[2]-EPS and a[1]<b[3]-EPS and b[1]<a[3]-EPS


def cut(a,b,blocks):
    left=a
    for lo,hi in sorted(blocks):
        if hi<=left+EPS:continue
        if lo>=b-EPS:break
        if lo>left+EPS:yield left,lo
        left=max(left,hi)
    if left<b-EPS:yield left,b


def under(f,objects,clearance):
    u,w=coords(f)
    if f['role']!='over':return []
    is_pos=f['axis'][0]=='+'
    result=[]
    for o in objects:
        b=o['box']
        low=(f['plane']-b[w+3] if is_pos else b[w]-f['plane'])
        if low<0:continue
        if o['kind']=='nonservice' and o.get('access_basis') and low>=clearance:
            result.append((o['id'],rect(f,b)))
    return result


def eligible_lanes(f,obs,cfg,units,*,extend,limit_depth=None):
    u,w=coords(f)
    edge=cfg['edge'];gap=cfg['exit'];extra=cfg['separation']
    maxdepth=limit_depth or max((d['depth'] for d in units),default=100)
    depth=cfg['rail']+cfg['headroom']+maxdepth
    low=min((x['height'] for x in units),default=76)
    high=max((x['height'] for x in units),default=96)
    smallest=min((d['width'] for d in units),default=6.2)
    a,b,c,d=f['rect']
    a+=edge;c-=edge;b+=edge;d-=edge
    if f['role']=='door':
        if f['hinge']=='min':a+=cfg['door_margin']
        else:c-=cfg['door_margin']
    if c<=a or d<=b:return []
    permitted=under(f,obs,cfg['over_gap'])
    if f['role']=='over' and not permitted:return []
    obstacle=[]
    strips=[];rails=[]
    body=box(f,a,b,c,d,depth)
    for o in obs:
        if o['kind']=='swing_keepout' and o['face']!=f['id']:continue
        r=rect(f,o['box'])
        if o['kind']=='rail' and o.get('face')==f['id'] and r[2]-r[0]>r[3]-r[1]:
            rails.append((r,o['id']))
            continue
        if o.get('face')==f['id'] and o['kind']=='duct' and r[2]-r[0]>r[3]-r[1]:
            strips.append((r,o['id']))
        if not overlap2(r,[a,b,c,d]):continue
        if not overlaps(body,o['box']):
            if f['role']!='over':continue
            # A second tier cannot seal maintenance access to switches,
            # handles, terminal screws, duct covers or unclassified items.
            if o['kind'] in ('backing','nonservice'):continue
            if (o['box'][w]>=f['plane'] if f['axis'][0]=='+' else o['box'][w+3]<=f['plane']):continue
        obstacle.append((r,o['id']))
    def spans(y0,y1,left,right,skip=()):
        blocks=[(p[0]-extra,p[2]+extra) for p,key in obstacle
                if key not in skip and y0<p[3]-EPS and y1>p[1]+EPS]
        for lo,hi in cut(max(a,left),min(c,right),blocks):
            if hi-lo+EPS<smallest+2*edge:continue
            if f['role']=='over':
                for ref,r in permitted:
                    if y0>=r[1] and y1<=r[3] and min(hi,r[2])-max(lo,r[0])>=smallest+2*edge:
                        yield max(lo,r[0]),min(hi,r[2]),ref
            else:yield lo,hi,None
    possible=[]
    axes={key:(r[1]+r[3])/2 for r,key in strips}
    def propose(center,left,right,h,kind,y0,y1,ducts,rail=None):
        if h<low-EPS or y0<b-EPS or y1>d+EPS:return
        k=cfg['channel']
        lower=axes[ducts[0]] if ducts[0] is not None else y0+k/2
        upper=axes[ducts[1]] if ducts[1] is not None else y1-k/2
        min_h=max(0,2*(max(upper-center,center-lower)-cfg['reach']))
        if min_h>min(high,h)+EPS:return
        for lo,hi,ref in spans(y0,y1,left,right,ducts):
            possible.append(dict(face=f['id'],height=h,center=center,start=lo+edge,stop=hi-edge,
                depth=depth,clear_depth=maxdepth,min_height=min_h,length=round(hi-lo-2*edge,5),style=kind,ducts=list(ducts),
                bound=[lo,y0,hi,y1],box=box(f,lo,y0,hi,y1,depth),rail=rail,base=ref))
    # Measured lanes must have a top and a bottom opening on that surface.
    for p,pid in strips:
        for q,qid in strips:
            y0=p[3];y1=q[1]
            if y1-y0<low+2*gap-EPS or y1-y0>2*cfg['reach']+high:continue
            left=max(p[0],q[0]);right=min(p[2],q[2])
            if right-left<smallest:continue
            for r,rail in rails:
                center=(r[1]+r[3])/2
                h=2*min(center-y0-gap,y1-center-gap)
                if h>=low-EPS:
                    propose(center,max(left,r[0]),min(right,r[2]),h,'existing',y0,y1,[pid,qid],rail)
            if extend:
                # A new or re-cut rail can use the entire measured duct interval.
                propose((y0+y1)/2,left,right,y1-y0-2*gap,'rail',y0,y1,[pid,qid])
    if extend:
        # Plan new duct pairs only in common *clear* corridors. A reserved
        # channel consumes its full width and can serve the neighbouring row.
        k=cfg['channel']
        # A measured duct can feed either side of a new row.
        levels=sorted({low,high}|{u['height'] for u in units if u['depth']<=maxdepth+EPS},reverse=True)
        if len(levels)>10:levels=[levels[0],levels[len(levels)//2],levels[-1]]
        for r,key in strips:
            for h in levels:
                dy=h+2*gap
                propose(r[3]+dy/2,r[0],r[2],h,'hybrid',r[3],r[3]+dy+k,[key,None])
                propose(r[1]-dy/2,r[0],r[2],h,'hybrid',r[1]-dy-k,r[1],[None,key])
        if d-b<low+2*gap+2*k:return possible
        stops={b,d}
        stops.update(v for r,_ in strips+rails for v in (r[1],r[3]) if b<v<d)
        for h in levels:
            step=h+2*gap+k
            ys=set()
            for y in stops:
                ys.update((y,y-step-k,y-step,y-k))
            for shift in range(4):
                first=b+shift*step/4
                ys.update(first+i*step for i in range(min(512,1+int((d-first)/step))))
            for y in sorted(ys):
                propose(y+k+gap+h/2,a,c,h,'pair',y,y+step+k,[None,None])
    return possible


def grid(spec,units,exchange,extend):
    cfg=spec['assumptions']
    obs=[row for row in spec['obstacles'] if not (exchange and row['kind']=='legacy')]
    faces={f['id']:f for f in spec['faces']}
    options=[]
    if units:
        depths=sorted({q['depth'] for q in units},reverse=True)
        if len(depths)>3:depths=[depths[0],depths[len(depths)//2],depths[-1]]
        for f in faces.values():
            for z in depths:
                options+=eligible_lanes(f,obs,cfg,units,extend=extend,limit_depth=z)
    kept=choose(options,units,cfg)
    added=materialize(kept,faces,cfg,{d['id']for d in obs})
    return kept,added,obs


def assign(bins,units,gap):
    """Integer allocation with a limited search tree and independent readback.

    Maximise occupied device width first. A feasible partial allocation is
    explicitly partial. The ranking never converts a search bound into proof
    that another cabinet arrangement is impossible.
    """
    import numpy as np
    from scipy.optimize import Bounds,LinearConstraint,milp
    from scipy.sparse import csr_matrix
    bykey=defaultdict(list)
    for unit in units:
        k=(unit['width'],unit['height'],unit['depth'])
        bykey[k].append(unit)
    types=sorted(bykey)
    locs=[];rows=[];cols=[];coeff=[];cost=[];bounds=[]
    lim=[len(bykey[t]) for t in types]+[round((b['length']+gap)*1000) for b in bins]
    for i,typ in enumerate(types):
        width,h,dep=typ
        for k,r in enumerate(bins):
            if not usable(r,bykey[typ][0]):continue
            j=len(locs)
            rows.extend([i,len(types)+k]);cols.extend([j,j])
            coeff.extend([1,round((width+gap)*1000)])
            locs.append((typ,k));bounds.append(len(bykey[typ]))
            cost.append(-round(width*1000)-.00001/(1+k))
    if not locs:return {},'no_candidates'
    a=csr_matrix((coeff,(rows,cols)),shape=(len(lim),len(locs)))
    ans=milp(cost,integrality=np.ones(len(locs)),bounds=Bounds(0,bounds),
             constraints=LinearConstraint(a,0,lim),
             options=dict(node_limit=350,mip_rel_gap=0.00005,presolve=True))
    assignment=defaultdict(list)
    if ans.x is None:return {},'incomplete'
    for k in bykey:bykey[k].sort(key=lambda u:(u['domain'],u['supply'],u['name'],u['id']))
    for value,(typ,i) in zip(ans.x,locs):
        count=round(value)
        ensure(abs(value-count)<EPS and 0<=count<=len(bykey[typ]),'Ошибка целочисленного назначения')
        for _ in range(count):assignment[i].append(bykey[typ].pop())
    return assignment,'bounded' if ans.status else 'solved'


def plan(spec,units,*,exchange,extend):
    cfg=spec['assumptions']
    bins,added,obs=grid(spec,units,exchange,extend)
    faces={f['id']:f for f in spec['faces']}
    assignment,method=assign(bins,units,cfg['separation'])
    placed=[];by_face=Counter()
    for i,r in enumerate(bins):
        f=faces[r['face']]
        x=r['start']
        items=sorted(assignment.get(i,()),key=lambda t:(t['domain'],t['supply'],t['name'],t['id']))
        for unit in items:
            w,h,z=unit['width'],unit['height'],unit['depth']
            y=r['center']
            ensure(x+w<=r['stop']+EPS and usable(r,unit),'Аппарат не входит в ряд с доступом к коробам')
            q=box(f,x,y-h/2,x+w,y+h/2,z+cfg['rail'])
            placed.append(dict(id=unit['id'],driver=unit['name'],row=r['id'],face=f['id'],domain=unit['domain'],
                         box=[round(a,5) for a in q],article=unit['article'],socket=unit.get('socket'),
                         width=w,height=h,depth=z))
            x+=w+cfg['separation']
            by_face[f['id']]+=1
        r.update(used=round(max(0,x-cfg['separation']-r['start']),5),count=len(items))
    lookup={p['id'] for p in placed}
    missing=sorted(u['id'] for u in units if u['id'] not in lookup)
    ensure(len(lookup)==len(placed) and len(placed)+len(missing)==len(units),'Потеря или повтор аппарата')
    # Empty optional rows are reserve space. No construction and no path
    # may depend on their unused stock. Cut occupied runs to the opening
    # retained over the active row, then connect physical duct sections.
    live={r['id']for r in bins if r['count']}
    added=[q for q in added if live.intersection(q['serves'])]
    for q in added:q['serves']=[r for r in q['serves']if r in live]
    for r in bins:
        if not r['count'] and r['style']!='existing':r.update(ducts=[],reserve=True)
    # A connector may pass beyond the *end* of a cut rail. It must not
    # run through a fixing allowance, or block the wire exit of a seat.
    protected=[]
    for index,r in enumerate(bins):
        if not r['count']:continue
        f=faces[r['face']]
        ls=r['start']-cfg['edge'];rs=r['start']+r['used']+cfg['edge']
        height=max(q['height']for q in assignment[index])
        dy=height/2+cfg['exit']
        r['rail_extent']=[ls,rs]
        protected.append(dict(id='$keep.'+r['id'],box=box(f,ls,r['center']-dy,rs,r['center']+dy,r['depth'])))
    links=[];spines=[]
    if extend and placed:
        from .panel_trunks import join
        links=join(spec,dict(placements=placed+protected,added=added),obs)
        added.extend(links)
        from .panel_spines import connect
        spines=connect(spec,dict(placements=placed+protected,added=added),obs)
        added.extend(spines)
    # Independent collision check on actual dimensions, in the same XYZ frame
    # for doors, backplate, side walls and every generated cable duct.
    collisions=[]
    fixed=[o for o in obs if o['kind'] not in ('rail','swing_keepout')]
    for i,channel in enumerate(added):
        for other in fixed+added[:i]:
            if overlaps(channel['box'],other['box']):
                collisions.append([channel['id'],other['id']])
    fixed.extend(added)
    rails=[o for o in obs if o['kind']=='rail']
    recut=[o['id'] for o in rails if any(overlaps(d['box'],o['box'])for d in added)
           or any(r['count']and r['rail']!=o['id']and overlaps(r['box'],o['box']) for r in bins)]
    for i,m in enumerate(placed):
        for other in fixed+placed[:i]:
            if overlaps(m['box'],other['box']):
                collisions.append([m['id'],other['id']])
    measures=[]
    for key,f in faces.items():
        subset=[r for r in bins if r['face']==key]
        measures.append(dict(id=key,rows=len(subset),placed=by_face[key],
              usable=round(sum(r['length'] for r in subset),3),used=round(sum(r['used'] for r in subset),3),
              over_allowed=len(under(f,obs,cfg['over_gap']))))
    total=round(sum(x['width'] for x in units),4)
    opened=round(sum(x['width'] for x in placed),4)
    return dict(rows=bins,placements=placed,added=added,unplaced=missing,faces=measures,recut=recut,
        collisions=collisions[:50],summary=dict(placed=len(placed),required=len(units),remaining=len(missing),
            collisions=len(collisions),method=method,occupied_mm=opened,required_mm=total,
            available_mm=round(sum(r['length']for r in bins),4),new_ducts=len(added),
            new_rails=sum(r['style']!='existing' and bool(r['count']) for r in bins),
            cut_rails=len(recut),connections=len(links)+len(spines),spines=len(spines),
            shared_ducts=sum(len(d.get('serves',()))>1 for d in added),
            reserved=0 if exchange else sum(r['kind']=='legacy'for r in obs),
            displaced=sum(r['kind']=='legacy' for r in spec['obstacles']) if exchange else 0,
            fit=not (missing or collisions),assumptions=True))
