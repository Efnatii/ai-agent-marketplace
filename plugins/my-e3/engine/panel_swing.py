"""Continuous swept-envelope test of an equipment box on a vertical door.

The hinge line comes from several measured axis solids. For 0 to 90 degrees
the support vertex of each rotating rectangle has a fixed index. On each
of four separating axes the two penetration inequalities are trigonometric
polynomials of first order. Roots under tan(angle / 2) cut the whole motion
into sign-invariant intervals. No angular sampling is used for acceptance.
"""
from math import atan,degrees,radians,tan,sqrt,copysign
from .common import ensure,number,string
from .panel_grid import EPS,coords


def axes(spec):
    source={o['id']:o for o in spec['obstacles']}
    owners=set();lines={}
    for f in spec['faces']:
        if 'pins' not in f and 'opening_deg' not in f:continue
        ensure(f['role']=='door','Оси петель разрешены только на дверях')
        ids=f.get('pins')
        ensure(type(ids)is list and 2<=len(ids)<=32,'Для оси нужны минимум два измеренных участка')
        u,w=coords(f)
        points=[]
        for key in ids:
            string(key,80)
            ensure(key in source and key not in owners and source[key]['kind']=='fixed',
                   'Ось отсутствует в исходной описи, повторена или подвижна')
            owners.add(key)
            box=source[key]['box']
            ensure(box[4]-box[1]>max(box[u+3]-box[u],box[w+3]-box[w]),'Ось должна быть вертикальной')
            points.append(tuple((box[k]+box[k+3])/2 for k in (u,w,1)))
        ensure(all(max(p[i] for p in points)-min(p[i] for p in points)<=EPS for i in (0,1))
               and max(p[2] for p in points)-min(p[2] for p in points)>EPS,
               'Оси разных петель не совпали')
        number(f.get('opening_deg'),1,90)
        h=points[0]
        ensure((h[0]<(f['rect'][0]+f['rect'][2])/2)==(f['hinge']=='min'),'Перепутана сторона петель')
        lines[f['id']]=dict(axis=list(h[:2]),pins=ids,opening_deg=f['opening_deg'])
    return lines


def rectangle(f,pivot,b):
    # x increases towards the lock, z points out of the cabinet.
    u,w=coords(f)
    sign=1 if f['hinge']=='min' else -1
    outward=1 if f['axis'][0]=='-' else -1
    a,c=sorted(sign*(v-pivot[0]) for v in (b[u],b[u+3]))
    l,h=sorted(outward*(v-pivot[1]) for v in (b[w],b[w+3]))
    return a,l,c,h


def _zeros(a,b,c):
    if abs(a)<1e-12:return [-c/b] if abs(b)>1e-12 else []
    delta=b*b-4*a*c
    if delta<0:return []
    q=-.5*(b+copysign(sqrt(delta),b))
    return [q/a,c/q] if q else [0.]


def sweep(moving,other,end_deg):
    """Return a witness strictly inside the first collision interval."""
    x,y,r,t=moving
    u,v,s,z=other
    # Positive penetration on two cabinet axes and two rotated axes.
    tests=((r,-y,-u),(-x,t,s),(t,r,-v),(-y,-x,z),
           (s,z,-x),(-u,-v,r),(z,-u,-y),(-v,s,t))
    stop=tan(radians(end_deg)*.5)
    cuts={0.,stop}
    inequalities=[]
    for a,b,c in tests:
        c-=EPS
        # Max support for this quadrant, including the two endpoints.
        if max(a,0)+max(b,0)+c<=0:return None
        coeff=(c-a,2*b,c+a)
        inequalities.append(coeff)
        cuts.update(h for h in _zeros(*coeff) if 0<h<stop)
    splits=sorted(cuts)
    for lo,hi in zip(splits,splits[1:]):
        p=(lo+hi)/2
        if all((a*p+b)*p+c>0 for a,b,c in inequalities):
            return dict(start=round(2*degrees(atan(lo)),6),end=round(2*degrees(atan(hi)),6),
                        witness=round(2*degrees(atan(p)),8))
    return None


def audit(spec,result):
    metrics=axes(spec)
    installed=[o for o in spec['obstacles'] if o['kind']!='rail' and
               not (o['kind']=='legacy' and result['summary']['displaced'])]
    added=result['placements']+result['added']
    proposed={o['id'] for o in added}
    tested=0;events=[];absent=[];doors=[]
    for f in spec['faces']:
        fid=f['id']
        if f['role']!='door':continue
        if fid not in metrics:
            absent.append(fid)
            continue
        spec_line=metrics[fid]
        pivot=spec_line['axis']
        moving=[];obstacles=[]
        for obj in installed+added:
            k=obj['id'];b=obj['box']
            record=(k,b[1],b[4],rectangle(f,pivot,b))
            if obj.get('face')==fid:moving.append(record)
            elif k not in spec_line['pins']:obstacles.append(record)
        count=prior=0;prior_example=None
        for key,b,h,body in moving:
            for other,b2,h2,fixed in obstacles:
                if h<=b2+EPS or h2<=b+EPS:continue
                tested+=1
                contact=sweep(body,fixed,spec_line['opening_deg'])
                if contact is None:continue
                item=dict(door=fid,moving=key,fixed=other,**contact)
                if key not in proposed and other not in proposed:
                    prior+=1
                    if not prior_example:prior_example=item
                else:
                    count+=1
                    events.append(item)
        doors.append(dict(id=fid,**spec_line,moving=len(moving),conflicts=count,
                          original_pairs=prior,original_example=prior_example))
    return dict(doors=doors,missing=absent,conflicts=len(events),events=events[:100],
                tested=tested,continuous=True,clear=not (absent or events),accepted=False,
                scope='Прямоугольные огибающие. Двери открываются по одной. Проверяется новая расстановка внутри шкафа. '
                      'Пересечение огибающих требует сверки формы деталей. Жгуты, нагрузка петель и внешние препятствия не проверены.')


def refine(spec,initial,units):
    """Feed continuous-motion counterexamples into a bounded placement retry.

    A blocked sector is calculated from a stationary feature's real radial
    extent when it obstructs a hinge. Do not edit the measured source or
    declare a working assembly merely because a motion problem went away.
    """
    from .panel_grid import plan,box
    faces={f['id']:f for f in spec['faces']}
    fixed={o['id']:o for o in spec['obstacles']}
    limits=[];tested=[];observed=set()
    best=None;key=None;selection=0
    current=initial
    for attempt in range(3):
        motion=current['swing']=audit(spec,current)
        q=current['summary']
        score=(motion['conflicts']+q['collisions'],q['remaining'],q['new_ducts'])
        tested.append(dict(placed=q['placed'],collisions=q['collisions'],obstructions=motion['conflicts'],
                           examples=motion['events'][:3],keepout=len(limits)))
        if best is None or score<key:
            best=current;key=score;selection=attempt
        if not motion['conflicts'] or attempt==2:break
        elements={p['id']:p for p in current['placements']+current['added']}
        metrics={m['id']:m for m in motion['doors']}
        previous=len(limits)
        for t in motion['events']:
            f=faces[t['door']]
            pivot=metrics[f['id']]['axis']
            moving=elements.get(t['moving'])
            still=elements.get(t['fixed'])
            obj=moving or still
            if not obj:continue
            base=faces[obj['face']]
            keep=obj['box']
            if moving and t['fixed'] in fixed:
                b=fixed[t['fixed']]['box']
                x,z,w,h=rectangle(f,pivot,b)
                radius=sqrt(max(x*x,w*w)+max(z*z,h*h))
                a,bottom,c,top=f['rect']
                # This restriction applies only in the vicinity of the hinge.
                # A remote obstacle cannot remove a whole useful door.
                if radius<.25*(c-a):
                    if f['hinge']=='min':c=min(c,pivot[0]+radius)
                    else:a=max(a,pivot[0]-radius)
                    keep=box(f,a,b[1],c,b[4],max(1,spec['assumptions']['headroom']))
            marker=(base['id'],*keep)
            if marker in observed:continue
            observed.add(marker)
            limits.append(dict(id='$swept.'+str(len(limits)),kind='swing_keepout',
                               face=base['id'],box=keep,moving=t['moving'],fixed=t['fixed']))
        if len(limits)==previous:break
        trial=dict(spec,obstacles=spec['obstacles']+limits)
        current=plan(trial,units,exchange=True,extend=True)
    best['motion_search']=dict(alternatives=tested,selected=selection,excluded=limits[:tested[selection]['keepout']])
    return best
