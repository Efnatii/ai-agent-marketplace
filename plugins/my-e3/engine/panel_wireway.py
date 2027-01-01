"""Stock dimensions for proposed sections only. No measured part is resized."""
import json
import math
from collections import Counter
from functools import lru_cache

from .common import ROOT, digest
from .panel_grid import box, coords, overlaps, rect, EPS


@lru_cache(maxsize=1)
def catalogue():
    return json.loads((ROOT/'resources'/'catalogues'/'wireways.json').read_text('utf-8'))


def dimensions(f,d):
    r=rect(f,d['box'])
    n=coords(f)[1]
    width=d.get('width',min(r[2]-r[0],r[3]-r[1]))
    return width,d['box'][3+n]-d['box'][n],max(r[2]-r[0],r[3]-r[1])


def match(width,depth,length):
    return next((s for s in catalogue()['items'] if abs(s['width']-width)<EPS and
                 abs(s['depth']-depth)<EPS and s['length']+EPS>=length),None)


def usable(cfg,w,h,part):
    # Keep the stricter of the input wall allowance and usable catalogue area.
    area=max(0,w-2*cfg['wall'])*max(0,h-2*cfg['wall'])
    if part:area=min(area,part['area'])
    available=area*cfg['fill']
    if part and abs(cfg['wire_od']-part['reference_od'])<EPS and cfg['fill']<=part['reference_fill']:
        available=min(available,part['reference_count']*math.pi*(cfg['wire_od']/2)**2)
    return available


def section(f,d,cfg,proposed):
    w,h,length=dimensions(f,d)
    stock=match(w,h,length) if proposed else None
    return usable(cfg,w,h,stock),stock


def enlarge(spec,result,data,paths):
    from .panel_route import route
    from .panel_swing import audit
    cfg=spec['assumptions']
    faces={f['id']:f for f in spec['faces']}
    fixed=[o for o in spec['obstacles'] if not (
           o['kind']=='legacy' and result['summary']['displaced'] or
           o['kind']=='rail' and o['id'] in result.get('recut',()))]
    extra=result['added']
    loads={o['id']:o for o in paths['fill'] if o['over']}
    chosen=[];rejected=[];untouched=[]
    # Larger sections can change topology. Recompute actual paths, rather than
    # reusing the old utilization number on the changed enclosure.
    before=paths
    for d in sorted(extra,key=lambda o:o['id']):
        if d['id'] not in loads:continue
        f=faces[d['face']]
        need=loads[d['id']]['count']*math.pi*(cfg['wire_od']/2)**2
        w,h,length=dimensions(f,d)
        if f['role']=='over':continue
        for part in sorted(catalogue()['items'],key=lambda s:s['depth']):
            z=part['depth']
            if abs(part['width']-w)>EPS or z<=h+EPS or length>part['length']+EPS:continue
            if usable(cfg,w,z,part)<need:continue
            old=d['box']
            b=box(f,*rect(f,old),z)
            reserve=box(f,*rect(f,old),z+cfg['headroom'])
            # Added runs are mounted flush against the studied plane.
            n=coords(f)[1]
            if min(abs(f['plane']-old[i]) for i in (n,n+3))>EPS:continue
            blocker=next((o for o in fixed+result['placements']+extra
                          if o is not d and overlaps(reserve,o['box'])),None)
            event=dict(id=d['id'],face=f['id'],before=h,after=z,article=part['article'],
                       length=round(length,3),catalogue_area=part['area'])
            if blocker:
                rejected.append(dict(event,cause='clearance',obstacle=blocker['id']))
                continue
            d['box']=b
            motion=audit(spec,result)
            if not motion['clear']:
                d['box']=old
                rejected.append(dict(event,cause='motion',details=motion['events'][:1]))
                continue
            trial=route(spec,result,data)
            if (trial['overfilled']>=paths['overfilled'] or trial['routed']<paths['routed'] or
                    trial['clear']<paths['clear'] or trial['mixed']>paths['mixed']):
                d['box']=old
                rejected.append(dict(event,cause='route'))
                continue
            chosen.append(event)
            paths=trial
            break
    for d in paths['fill']:
        if d['over']:untouched.append(d['id'])
    result['sections']=dict(catalogue=digest(catalogue()),offered=dict(Counter(
            u['article']for u in paths['fill']if u.get('article'))),
            changed=chosen,rejected=rejected,over_before=before['overfilled'],over_after=paths['overfilled'],
            remaining=untouched,approved=False,
            scope='Оценка площади при заданном диаметре жилы. Реальная укладка, перегородки и исполнение требуют проверки.')
    return paths
