"""Propose solid transitions between fixed faces. Doors never join this way.

Joints are deliberately separate from the active layout. Even when the two
mouths touch, the mounting detail, slot and bend require an engineering check.
"""
from collections import Counter,defaultdict
from itertools import permutations

from .panel_grid import box,coords,cut,overlaps,rect,EPS
from .panel_trunks import opening
from .panel_swing import audit


def aperture(solid,other,width):
    spans=[min(solid[i+3],other[i+3])-max(solid[i],other[i]) for i in range(3)]
    sizes=sorted(spans)
    return abs(sizes[0])<=EPS and sizes[1]>=width-EPS


def port(faces,a,b):
    # Even an explicit destination cannot bypass the geometry test.
    if faces[a['face']]['role'] in ('door','over') or faces[b['face']]['role'] in ('door','over'):return False
    for source,target in ((a,b),(b,a)):
        if source.get('bridge_to')!=target['id'] or source.get('width',0)<=0:continue
        if aperture(source['box'],target['box'],source['width']):return True
    return False


def anchors(spec,result):
    faces={t['id']:t for t in spec['faces']}
    heights=defaultdict(float)
    for m in result['placements']:
        heights[m['row']]=max(m['height'],heights[m['row']])
    for r in result['rows']:
        if r.get('count') and r.get('rail_extent'):
            u,v=r['rail_extent']
            delta=heights[r['id']]/2+spec['assumptions']['exit']
            yield dict(id='$keep.'+r['id'],box=box(faces[r['face']],u,r['center']-delta,v,
                       r['center']+delta,r['depth']))


def passages(f,g,a,b,cfg,blockers):
    if f['id']==g['id'] or f['role'] not in ('side','plate','back') or g['role'] not in ('side','plate','back'):return
    w=cfg['channel']
    normal=coords(f)[1]
    flat=coords(g)[1]==normal
    if flat and (f['axis']!=g['axis'] or abs(f['plane']-g['plane'])>EPS):return
    # The normal thickness must accommodate a full mouth onto the other run.
    face=f['rect']
    depth=40
    if min(f['plane'],f['plane']+(depth if f['axis'][0]=='+' else -depth))>b['box'][normal+3]-w+EPS:return
    if max(f['plane'],f['plane']+(depth if f['axis'][0]=='+' else -depth))<b['box'][normal]+w-EPS:return
    p,q=rect(f,a['box']),rect(f,b['box'])
    for axis in ((0,1)if flat else (0,)):
        j=1-axis
        lo=max(p[j],q[j],face[j]+cfg['edge'])
        hi=min(p[j+2],q[j+2],face[j+2]-cfg['edge'])
        if flat:
            lo=max(lo,g['rect'][j]+cfg['edge']);hi=min(hi,g['rect'][j+2]-cfg['edge'])
        start=min(p[axis+2],q[axis+2])
        end=max(p[axis],q[axis])
        if hi-lo<w-EPS or end-start<w-EPS or end-start>2000+EPS:continue
        if flat:
            pause=max(0,max(face[axis],g['rect'][axis])-min(face[axis+2],g['rect'][axis+2]))
            if pause>w+EPS:continue
            if not (min(face[axis],g['rect'][axis])<=start and end<=max(face[axis+2],g['rect'][axis+2])):continue
        else:
            if start<face[axis] or end>face[axis+2]:continue
            pause=0
        def volume(x,y,depth):
            bounds=[start,x,end,y] if axis==0 else [x,start,y,end]
            return box(f,*bounds,depth)
        wall=volume(lo,hi,depth+cfg['headroom'])
        blocks=[]
        for o in blockers:
            if not overlaps(wall,o['box']):continue
            r=rect(f,o['box'])
            blocks.append((r[j],r[j+2]))
        for left,right in cut(lo,hi,blocks):
            if right-left<w-EPS:continue
            center=(left+right)/2
            solid=volume(center-w/2,center+w/2,depth)
            if not aperture(solid,a['box'],w) or not aperture(solid,b['box'],w):continue
            if not opening(solid,a['box'],normal):continue
            yield dict(face=f['id'],kind='duct',box=solid,serves=[],width=w,
                        joins=[a['id'],b['id']],bridge_to=b['id'],other=g['id'],
                        gap_mm=round(pause,3),length=round(end-start,3),
                        angle=0 if flat else 90,approval=False)


def separated(spec,ducts,data,prior,paths,*,required=()):
    """Allocate only new paths. Already used branch sections stay charged.

    Clusters are never joined in the accepted cabinet. This alternative
    maximizes additional complete nets under fixed channel and type budgets.
    """
    import math
    from scipy.optimize import Bounds,LinearConstraint,milp
    from scipy.sparse import csr_matrix
    from .panel_route import pins,group
    from .panel_wireway import section
    from .common import ensure
    faces={f['id']:f for f in spec['faces']}
    cfg=spec['assumptions']
    old={z['id']:z for z in prior['fill']}
    known={o['id']for o in spec['obstacles']}
    area=math.pi*(cfg['wire_od']/2)**2
    reserve={};assigned={};skipped=Counter()
    for d in ducts:
        k=d['id'];s=old.get(k,{})
        capacity=section(faces[d['face']],d,cfg,k not in known)[0]
        reserve[k]=max(0,math.floor(capacity/area)-s.get('count',0))
        assigned[k]=set(s.get('types',()))
    ports=pins(data)[0]
    trials=[]
    for name,q in sorted(paths['links'].items()):
        h=prior['links'][name]
        if h['complete'] or not q['complete']:continue
        old_path=set(h['ends']).union(*h['segments'])
        extra=set(q['ends']).union(*q['segments'])-old_path
        domains={group(d) for _,d,_ in ports[name].values()}
        if len(domains)!=1 or 'unknown' in domains:
            skipped['domain']+=1;continue
        if any(not reserve[d] for d in extra):
            skipped['capacity']+=1;continue
        if any('unknown' in assigned[d] or
               (assigned[d] and not assigned[d]&domains) for d in extra):
            skipped['incompatible']+=1;continue
        trials.append((name,min(domains),sorted(extra)))
    available=len(trials)
    if not available:return dict(added=0,trials=0,skipped=dict(skipped),used=[],verified=True,
                                approval=False,mode='none')
    demand=defaultdict(list)
    for i,(_,_,run) in enumerate(trials):
        for d in run:demand[d].append(i)
    rows=[];cols=[];values=[];bounds=[];n=available
    def bound(terms,upper):
        for col,v in terms:
            rows.append(len(bounds));cols.append(col);values.append(v)
        bounds.append(upper)
    for d,ids in sorted(demand.items()):
        bound([(k,1)for k in ids],reserve[d])
        if assigned[d]:continue
        ac=[k for k in ids if trials[k][1]=='AC']
        dc=[k for k in ids if trials[k][1]=='DC']
        if ac and dc:
            # One unused run may be assigned to exactly one class.
            bound([(k,1)for k in ac]+[(n,-len(ac))],0)
            bound([(k,1)for k in dc]+[(n,len(dc))],len(dc))
            n+=1
    cost=[-1.+i/(2*available**2) for i in range(available)]+[0.]*(n-available)
    constraint=LinearConstraint(csr_matrix((values,(rows,cols)),shape=(len(bounds),n)),
                                -math.inf,bounds) if bounds else None
    fixed=set(required)
    ensure(fixed<={name for name,_,_ in trials},'Не найдено продолжение ранее выбранной трассы')
    lower=[int(name in fixed)for name,_,_ in trials]+[0]*(n-available)
    answer=milp(cost,integrality=1,bounds=Bounds(lower,1),constraints=constraint,
                options=dict(node_limit=500,mip_rel_gap=0))
    if answer.x is None:return dict(added=0,trials=available,skipped=dict(skipped),used=[],verified=False,
                                    approval=False,mode='no_incumbent')
    used=[];occupied=Counter();types=defaultdict(set)
    for i,(name,kind,run) in enumerate(trials):
        if answer.x[i]<.5:continue
        occupied.update(run)
        for d in run:types[d].add(kind)
        used.append(name)
    for k,count in occupied.items():
        ensure(count<=reserve[k] and
               (len(types[k]|assigned[k])<=1 or types[k]<=assigned[k]),'Ошибочная загрузка перехода')
    if len(used)<available:skipped['joint_limit']+=available-len(used)
    return dict(added=len(used),used=used,trials=available,skipped=dict(skipped),
                extra=dict(sorted(occupied.items())),verified=True,approval=False,
                mode='optimal_for_list' if answer.status==0 else 'bounded')


def propose(spec,result,data,*,limit=32):
    from .panel_route import route
    from .panel_locality import objective
    from .panel_segregation import clear_set
    faces={t['id']:t for t in spec['faces']}
    cfg=spec['assumptions']
    prior=result['routing']
    clusters={z['id']:z['cluster']for z in prior['fill']}
    original=[o for o in spec['obstacles']if not
             (o['kind']=='legacy' and result['summary']['displaced'] or o['id'] in result['recut'])]
    all_ducts=[d for d in original if d['kind']=='duct']+result['added']
    blockers=original+result['placements']+result['added']+list(anchors(spec,result))
    requested={tuple(sorted((p['a'],p['b']))):p['nets']for p in result['passage']['gaps']}
    choices=defaultdict(list)
    for a,b in permutations(all_ducts,2):
        if a['face']==b['face']:continue
        k=tuple(sorted((clusters[a['id']],clusters[b['id']])))
        if k not in requested:continue
        for z in passages(faces[a['face']],faces[b['face']],a,b,cfg,blockers):
            choices[k].append(z)
    ids={o['id']for o in blockers}
    rejected=Counter();selected=[]
    for k in sorted(choices,key=lambda p:(-requested[p],p)):
        if len(selected)>=limit:break
        for z in sorted(choices[k],key=lambda d:(d['gap_mm'],d['length'],d['box'],d['joins'])):
            if any(overlaps(z['box'],d['box'])for d in selected):
                rejected['overlap']+=1;continue
            name='new.joint.'+str(1+len(selected))
            while name in ids:name+='_'
            z.update(id=name,title='Переход '+str(len(selected)+1),demand=requested[k])
            alt=dict(result,added=result['added']+selected+[z])
            if not audit(spec,alt)['clear']:
                rejected['swing']+=1;continue
            ids.add(name);selected.append(z)
            break
    alt=dict(result,added=result['added']+selected)
    paths=route(spec,alt,data) if selected else prior
    links={n:q for n,q in paths['links'].items() if q!=prior['links'][n]}
    fills={w['id']:w for w in paths['fill']}
    extra=[u for u in fills.values() if u['over']]
    admitted=separated(spec,all_ducts+selected,data,prior,paths) if selected else {}
    return dict(candidates=sum(map(len,choices.values())),rejected=dict(rejected),separated=admitted,
        connections=selected,changes=links,overloaded=extra,
        loads=[fills[o['id']]for o in selected],
        newly_routed=sorted(n for n,q in links.items() if q['complete'] and not prior['links'][n]['complete']),
        lost=sorted(n for n,q in links.items() if not q['complete'] and prior['links'][n]['complete']),
        gained_clear=sorted(clear_set(paths)-clear_set(prior)),lost_clear=sorted(clear_set(prior)-clear_set(paths)),
        before=objective(prior),after=objective(paths),applied=False,approval=False,
        scope='Вариант между неподвижными поверхностями. Отдельно проверить крепление, вырезы, изгибы и разделение жил.')
