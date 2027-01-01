"""Shared access channels. Work in the absolute enclosure frame.

Two shelves may share just one duct on the same surface. No rule here
connects circuits or changes the presence of a wire.
"""
from collections import defaultdict
from .common import ensure

EPS=1e-6

def compatible(a,b,width):
    """Called only for colliding clearance boxes."""
    if a['face']!=b['face']:return False
    if a['center']>b['center']:a,b=b,a
    return (a['ducts'][1] is None and b['ducts'][0] is None
            and abs(a['bound'][3]-width-b['bound'][1])<=EPS)


def usable(slot,unit):
    if (slot['length']+EPS<unit['width'] or slot['height']+EPS<unit['height']
            or slot.get('clear_depth',float('inf'))+EPS<unit['depth']):return False
    return slot.get('min_height',0)<=unit['height']+EPS


def choose(options,units,cfg):
    """Bounded constructive search with a physical conflict graph.

    A tall gap between channels is useless if no device can reach both.
    Evaluate the rack by the widths that the measured population can use.
    The integer allocation below this step remains authoritative.
    """
    from .panel_grid import overlaps
    if not units:return []
    families={}
    demand=defaultdict(float)
    for u in units:
        t=u['width'],u['height'],u['depth']
        families[t]=u
        demand[t]+=u['width']+cfg['separation']
    total=sum(demand.values())
    rows=[];unique=set();weights=[];accepted=[]
    for r in options:
        key=(r['face'],*r['bound'],r['height'],r['center'],r['clear_depth'],r['style'],*r['ducts'])
        if key in unique:continue
        unique.add(key)
        ok=tuple(t for t,u in families.items()if usable(r,u))
        if not ok:continue
        pitch=cfg['separation']
        best=max(int((r['length']+pitch+EPS)/(t[0]+pitch))*(t[0]+pitch)-pitch for t in ok)
        accepted.append(ok)
        weights.append(.75*r['length']+.25*best)
        rows.append(r)
    if not rows:return []
    w=cfg['channel']
    # Select without a dense quadratic matrix. Alternative orderings favour
    # either wide shelves, shared vertical pitch or measured channels.
    index=range(len(rows))
    reuse={'existing':0,'rail':1,'hybrid':2,'pair':3}
    fit=[sum(demand[t]for t in item)/total for item in accepted]
    cost=[reuse[r['style']]for r in rows]
    pitch=[max(1,r['bound'][3]-r['bound'][1]-w*(cost[i]-1 if cost[i]>=2 else 0)*.5)
            for i,r in enumerate(rows)]
    def merit(kept):
        # A strip suitable for several form factors can only be used
        # once. Compare continuous capacity via a transport relaxation.
        # The following integer seat allocation still checks all sizes.
        import networkx as nx
        g=nx.DiGraph()
        g.add_nodes_from(('bank','needed'))
        for typ,size in demand.items():g.add_edge(('size',typ),'needed',capacity=round(size*1000))
        for i in kept:
            width=round((rows[i]['length']+cfg['separation'])*1000)
            g.add_edge('bank',i,capacity=width)
            for typ in accepted[i]:
                pitch0=typ[0]+cfg['separation']
                limit=int((width/1000+EPS)/pitch0)
                g.add_edge(i,('size',typ),capacity=round(limit*pitch0*1000))
        covered=nx.maximum_flow_value(g,'bank','needed')
        return (covered,round(sum(weights[i]for i in kept),5),
                -sum(cost[i]for i in kept),-len(kept))
    best=None;pick=[]
    for style in range(5):
        def rank(i):
            r=rows[i]
            score=(weights[i],weights[i]/pitch[i],weights[i]*(.6+fit[i]),
                   weights[i]*(.5+fit[i])/pitch[i],weights[i]*(1-.19*cost[i]))[style]
            return (-score,cost[i],-fit[i],r['face'],r['center'],r['start'])
        kept=[];levels=defaultdict(list)
        for i in sorted(index,key=rank):
            if len(kept)>=1000:break
            r=rows[i]
            bins=range(int(r['box'][1]//64),int(r['box'][4]//64)+1)
            if any(overlaps(r['box'],s['box']) and not compatible(r,s,w)
                   for k in bins for s in levels[k]):continue
            kept.append(i)
            for k in bins:levels[k].append(r)
        score=merit(kept)
        if best is None or score>best:best=score;pick=kept
    return [rows[i] for i in pick]


def materialize(rows,faces,cfg,reserved):
    """Merge touching stock on one line. A shared section is counted once."""
    from .panel_grid import box
    new=[];bands=defaultdict(list)
    k=cfg['channel']
    for i,r in enumerate(rows,1):
        r.update(id='R'+str(i))
        left,b,right,d=r['bound']
        for side,y in enumerate((b,d-k)):
            if r['ducts'][side] is None:
                bands[r['face'],round(y,6)].append((left,right,i-1,side))
    for (face,y),spans in sorted(bands.items()):
        blocks=[]
        for left,right,i,side in sorted(spans):
            if blocks and left<=blocks[-1][1]+EPS:
                blocks[-1][1]=max(blocks[-1][1],right)
                blocks[-1][2].append((i,side))
            else:blocks.append([left,right,[(i,side)]])
        for lo,hi,uses in blocks:
            idx='new.duct.'+str(len(new)+1)
            ensure(idx not in reserved,'Дублируется идентификатор нового короба')
            depth=min([40]+[rows[i]['depth']for i,_ in uses])
            new.append(dict(id=idx,face=face,kind='duct',title='Новый короб '+str(len(new)+1),
                            box=box(faces[face],lo,y,hi,y+k,depth),
                            serves=[rows[i]['id']for i,_ in uses]))
            for i,side in uses:rows[i]['ducts'][side]=idx
    return new
