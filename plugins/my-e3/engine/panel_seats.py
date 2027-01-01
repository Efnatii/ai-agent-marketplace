"""Test replacement envelopes on the same mounting panel.

Only measured slots may be released. The replacement hypothesis never
changes the evidence or the adopted installation. The rail calculation
assumes a 96 mm high band with 84 mm total projection and a 2 mm foot
recess. These are explicit study parameters, not manufacturer approvals.
"""
from collections import defaultdict
from .panel_grid import cut,overlaps,EPS
from .panel_access import T

HEIGHT=96.
DEPTH=84.
FOOT=2.


def clean(x):
    return round(x,4)


def measured_rail(o,surf):
    if o.get('face')!=surf['id'] or o['kind'] not in ('rail','fixed'):return False
    a,b,z,r,t,d=o['box']
    title=o['title'].casefold().replace('т','t').replace('н','h')
    return (('рейка' in title or 'th35' in title) and abs(t-b-35)<.2 and
            abs(z-surf['plane'])<.2 and abs(d-z-7.5)<.2)


def rail_spans(rail,objects,removed,cfg):
    a,b,z,r,t,d=rail['box']
    y=(b+t)/2
    low,high=y-HEIGHT/2,y+HEIGHT/2
    left=a+cfg['edge'];right=r-cfg['edge']
    margin=cfg['separation']
    blocks=[]
    for p in objects:
        if p['id']in removed or p['id']==rail['id']:continue
        i,j,k,x,q,h=p['box']
        if q<=low+EPS or j>=high-EPS or h<=z+FOOT+EPS or k>=z+DEPTH-EPS:continue
        if x+margin>left and i-margin<right:blocks.append((i-margin,x+margin))
    for l,u in cut(left,right,blocks):
        if u-l>EPS:
            yield dict(rail=rail['id'],face=rail['face'],span=[clean(l),clean(u)],
                       zone=[clean(l),clean(low),z+FOOT,clean(u),clean(high),z+DEPTH],
                       length=clean(u-l))


def candidates(spec,access,face):
    objects=spec['obstacles']
    old={x['id']:x for x in objects}
    hardware=[o for o in objects if measured_rail(o,face)]
    here=[q for q in access['devices']if q['footprint'] and q['footprint']['surface']==face['id']
          and q['mounting'] and not set(q['warnings'])-{'wider'}]
    rail_hosts=defaultdict(list)
    plate_hosts=[];fits=[];changed=[]
    for q in here:
        finger=q['footprint']
        l,u=finger['extent'];b,t=finger['level']
        a,z,c,r,w,d=old[finger['id']]['box']
        near=[o for o in hardware if l>=o['box'][0]-EPS and u<=o['box'][3]+EPS and
              b<o['box'][1]<o['box'][4]<t and abs(c-o['box'][2])<8]
        if len(near)==1:
            rail_hosts[near[0]['id']].append(q)
            if q['mounting']=='plate' or q['width_delta_mm']>EPS:changed.append(near[0]['id'])
        elif not near and abs(c-face['plane'])<.2:
            if q['mounting']=='rail':plate_hosts.append(q)
            elif abs(r-a-140)<.1 and abs(w-z-165)<.1:fits.append(q)
    return ({o['id']:o for o in hardware if o['id'] in changed},
            rail_hosts,plate_hosts,fits)


def plate_position(face,free,plates,objects,removed):
    # Single width-mismatched stationary breaker. Front connections,
    # partitions, U <=440 V. Check the swept rectangle, including A-D.
    if not free or not plates:return
    y=max(q['footprint']['level'][1] for q in plates)-165
    z=face['plane']
    if y-50<face['rect'][1] or y+215>face['rect'][3]:return
    left=min(q['footprint']['extent'][0] for q in free)
    right=max(q['footprint']['extent'][1] for q in free)
    slab=[left-10,y-50,z,right+10,y+215,z+118]
    blocks=[(o['box'][0]-10,o['box'][3]+10)for o in objects if o['id']not in removed and overlaps(slab,o['box'])]
    choices=[(r-l,l,r)for l,r in cut(max(face['rect'][0]+10,left),min(face['rect'][2]-10,right),blocks)
             if r-l>=140-EPS]
    if not choices:return
    size,l,r=max(choices)
    cx=clean((l+r)/2)
    return dict(box=[cx-70,y,z,cx+70,y+165,z+118],keepout=[cx-80,y-50,z,cx+80,y+215,z+118],
                spare=clean(size-140),interval=[clean(l),clean(r)])


def distribute(spans,fixed,new,gap,*,limit=4096):
    """Retain order within each measured rail. Move only released units."""
    from itertools import product
    chosen=[[]for _ in spans]
    remain=[p['length']+gap for p in spans]
    for q in sorted(fixed,key=lambda t:t['footprint']['extent'][0]):
        x=sum(q['footprint']['extent'])/2
        where=[i for i,p in enumerate(spans)if p['rail']==q['rail'] and p['span'][0]<=x<=p['span'][1]]
        if len(where)!=1:return dict(state='support',device=q['device'])
        index=where[0];chosen[index].append(q)
        remain[index]-=q['minimum_mm']+gap
    if any(x<-EPS for x in remain):return dict(state='capacity')
    best=None
    tried=0;total=len(spans)**len(new)
    for path in product(range(len(spans)),repeat=len(new)):
        if tried>=limit:break
        tried+=1
        res=remain.copy()
        for q,k in zip(new,path):
            res[k]-=q['minimum_mm']+gap
            if res[k]<-EPS:break
        else:
            # Prefer a larger minimum clear margin on occupied rows.
            score=min([z for i,z in enumerate(res)if chosen[i]or i in path]or[0])
            if best is None or score>best[0]+EPS:best=(score,path,res)
    if best is None:return dict(state='budget' if tried<total else 'capacity',tried=tried,total=total)
    score,path,res=best
    for q,k in zip(new,path):chosen[k].append(q)
    allocations=[];used=[]
    for k,seq in enumerate(chosen):
        if not seq:continue
        zone=spans[k]['zone']
        # Half of the reserve on each end, equal inter-unit separation.
        x=zone[0]+max(0.,res[k])/2
        for q in seq:
            w=q['minimum_mm']
            allocations.append(dict(device=q['device'],position=q['position'],article=q['article'],
                rail=spans[k]['rail'],box=[clean(x),*zone[1:3],clean(x+w),*zone[4:6]]))
            x+=w+gap
        used.append(dict(spans[k],used=clean(spans[k]['length']-res[k]),spare=clean(res[k])))
    return dict(state='candidate',tried=tried,total=total,optimal_for_list=tried==total,
                spare=clean(score),positions=allocations,rows=used)


def alternatives(spec,result,data,access):
    from itertools import combinations
    trials=[]
    index={o['id']:o for o in spec['obstacles']}
    cfg=spec['assumptions']
    objects=[*spec['obstacles'],*result.get('added',[]),*result.get('placements',[])]
    drives={m['device']for m in access['motors']}
    networks={d['id']:d for d in data.get('network',{}).get('devices',[])}
    for face in spec['faces']:
        if face['axis']!='+z' or face['role']!='plate':continue
        rails,host,slots,fit=candidates(spec,access,face)
        if not rails:continue
        fixed=[dict(q,rail=k)for k in rails for q in host[k]if q['mounting']=='rail']
        shift=[q for k in rails for q in host[k]if q['mounting']=='plate']
        note=dict(face=face['id'],approved=False,applied=False,choices=0,proposals=[])
        trials.append(note)
        if (len(shift)>1 or (shift and (shift[0]['device']in drives or
            networks[shift[0]['device']].get('domain') not in ('AC415','AC240','AC220IT')))):
            note['state']='need_mounting_type';continue
        base={z for k in rails for q in host[k]for z in q['footprint']['members']}
        poss=[s for k in rails for s in rail_spans(rails[k],objects,base,cfg)]
        if not shift:
            a=distribute(poss,fixed,[],cfg['separation'])
            note.update(state=a['state'],choices=1)
            if a['state']=='candidate':note['proposals'].append(dict(a,withdraw=sorted(base)))
            continue
        options=[pair for n in (1,2)for pair in combinations(slots,n)
                 if len({q['footprint']['level'][1]for q in pair})==1]
        note.update(state='no_window',choices=len(options))
        for free in options[:48]:
            # Do not implicitly discard screws belonging to another assembly.
            release={id_ for q in free for id_ in q['footprint']['members']}
            screws=set()
            for p in spec['obstacles']:
                if p['kind']!='fixed' or p.get('face')!=face['id']:continue
                a,b,c,r,t,d=p['box']
                for q in free:
                    body=index[q['footprint']['id']]['box']
                    if (p['title'].split()[-1:]==[q['position']] and p['title'].startswith(('М4','M4'))
                         and body[0]<=a<r<=body[3] and body[1]<=b<t<=body[4] and c<=face['plane']<d):
                        screws.add(p['id'])
            removed=release|screws|base
            seat=plate_position(face,free,fit,objects,removed)
            if not seat:continue
            a=distribute(poss,fixed,free,cfg['separation'])
            if a['state']!='candidate':
                if not note['proposals']:note['state']=a['state']
                continue
            if any(overlaps(z['box'],seat['keepout'])for z in a['positions']):continue
            q=shift[0]
            note['state']='candidate'
            note['proposals'].append(dict(a,plate=dict(seat,position=q['position'],device=q['device'],
                article=q['article']),withdraw=sorted(removed),withdraw_screws=sorted(screws)))
    return dict(trials=trials,applied=False,approval=False,
        hypotheses=dict(rail_height=HEIGHT,rail_depth=DEPTH,rail_recess=FOOT,
                        plate_body=[140,165,118],side=10,vertical=50,
                        source=[T.split('#')[0]+'#page='+str(n)for n in (34,49)]),
        scope='Перераспределение мест на существующих рейках. Монтажная зона рассчитана для '
              'передних выводов до 440 В с межфазными перегородками. Нужны проверка допуска, '
              'сверления, прокладки, нагрева и доступа. Остальные аппараты не переставлены.')
