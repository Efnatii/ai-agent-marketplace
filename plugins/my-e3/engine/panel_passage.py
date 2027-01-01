"""Fixed surface cuts and moving-door leads. Each connected net counts once.

The geometric span is the required straight-line reach for two candidate
anchors, not the cut length or proof of a harness. The routing graph never
uses these estimates as electrical or mechanical connections.
"""
from collections import defaultdict,Counter
from itertools import combinations
from math import atan2,cos,degrees,hypot,pi,radians,sin

from .panel_grid import coords,EPS
from .panel_route import group,pins
from .panel_swing import axes


def span(moving,fixed,opening_deg):
    """Exact extrema over the full angular travel around a vertical axis."""
    a,b,y=moving
    c,d,t=fixed
    angle=radians(opening_deg)
    phase=atan2(a*d-b*c,a*c+b*d)
    stops={0.,angle}
    stops.update(phase+i*pi for i in range(-1,3) if 0<phase+i*pi<angle)
    def span_at(x):
        return hypot(a*cos(x)-b*sin(x)-c,a*sin(x)+b*cos(x)-d,y-t)
    length,frame=max((span_at(x),x) for x in stops)
    mm=lambda v:round(v,4)
    return dict(min_mm=mm(min(span_at(x)for x in stops)),max_mm=mm(length),
                at_deg=mm(degrees(frame)),closed_mm=mm(span_at(0)),open_mm=mm(span_at(angle)))


def nearby(f,hinge,d,face):
    # Use the nearest position on the centre line offset by a half width.
    # These are geometric alternatives, not the coordinates of installed ties.
    u,w=coords(f)
    b=d['box']
    x,z=hinge['axis']
    dx,normal=coords(face)
    half=min(b[dx+3]-b[dx],b[4]-b[1])/2
    p=[(b[i]+b[i+3])/2 for i in range(3)]
    preferred=x if dx==u else z
    p[dx]=max(b[dx]+half,min(preferred,b[dx+3]-half))
    sense=1 if f['hinge']=='min'else -1
    out=1 if f['axis'][0]=='-'else -1
    return (sense*(p[u]-x),out*(p[w]-z),b[1]+half,b[4]-half),p


def leads(f,hinge,faces,ducts,paths,*,stations=False,sector=False):
    moving={};fixed={}
    occupied={u['id']:u for u in paths['fill']}
    for d in ducts:
        if not occupied[d['id']]['count']:continue
        ff=faces[d['face']]
        if ff['role'] in ('door','over') and ff['id']!=f['id']:continue
        out=moving if f['id']==ff['id'] else fixed
        point=nearby(f,hinge,d,ff)
        if out is fixed and sector:
            u=coords(f)[0]
            if not f['rect'][0]<=point[1][u]<=f['rect'][2]:continue
        out[d['id']]=point
    winners={}
    for m,((x,z,b,t),p) in sorted(moving.items()):
        for q,((a,c,lo,hi),v) in sorted(fixed.items()):
            center=(max(b,lo)+min(t,hi))/2
            y=max(b,min(center,t));u=max(lo,min(center,hi))
            limits=span((x,z,y),(a,c,u),hinge['opening_deg'])
            cluster=occupied[m]['cluster']
            score=(limits['max_mm'],hypot(x,z),m,q)
            target=(cluster,occupied[q]['cluster']) if stations else cluster
            if target in winners and winners[target][0]<=score:continue
            winners[target]=(score,dict(moving=m,fixed=q,cluster=cluster,
                to=occupied[q]['face'],stationary_component=occupied[q]['cluster'],
                start=[round(p[0],3),round(y,3),round(p[2],3)],
                end=[round(v[0],3),round(u,3),round(v[2],3)],**limits))
    return [entry for _,entry in sorted(winners.values(),key=lambda x:x[0])]


def doors(spec,paths):
    movable={f['id']for f in spec['faces'] if f['role']=='door'}
    surface={q['id']:q['face']for q in paths['fill']}
    count=Counter()
    for q in paths['links'].values():
        choices={surface[k]for k in q['ends']}
        if len(choices)>1:count.update(choices & movable)
    return dict(sorted(count.items()))


def study(spec,result,data):
    faces={f['id']:f for f in spec['faces']}
    hinges=axes(spec)
    ducts=[o for o in spec['obstacles']if o['kind']=='duct']+result['added']
    paths=result['routing'];occ={z['id']:z for z in paths['fill']}
    src=pins(data)[0]
    groups=defaultdict(list);missing=defaultdict(list)
    adjacent=Counter();directions={}
    breaks=Counter()
    for n,q in paths['links'].items():
        adjacent_clusters=sorted({occ[k]['cluster']for k in q['ends']})
        if len(adjacent_clusters)>1:breaks.update(combinations(adjacent_clusters,2))
        pieces=sorted({occ[k]['face']for k in q['ends']})
        if len(pieces)<2:continue
        adjacent.update(combinations(pieces,2))
        domain={group(d) for _,d,_ in src[n].values()}
        for key in pieces:
            for d in domain:directions.setdefault(key,defaultdict(list))[d].append(n)
            groups[key].append(n)
            if set(q['gaps'])-{'disconnected'}:missing[key].append(n)
    cuts=[]
    area=pi*(spec['assumptions']['wire_od']/2)**2
    for k,rows in sorted(groups.items()):
        f=faces[k]
        loads={a:len(v) for a,v in sorted(directions[k].items())}
        leads_here=leads(f,hinges[k],faces,ducts,paths) if k in hinges else []
        requested=sum(1 for q in rows if q not in missing[k])
        cuts.append(dict(id=k,title=f['title'],role=f['role'],movable=f['role']=='door',
             nets=sorted(rows),total=len(rows),fully_located=requested,types=loads,
             min_conductor_area_mm2=round(area*len(rows),3),axis=hinges.get(k),
             anchors=leads_here,approved=False))
    return dict(cuts=cuts,door_min=doors(spec,paths),
             pairs=[dict(a=k,b=j,nets=n) for (k,j),n in sorted(adjacent.items())],
             gaps=[dict(a=k,b=j,nets=n) for (k,j),n in sorted(breaks.items())],
             approved=False,scope='Минимум по уже размещённым выводам. Сеть считается один раз на границе. '
               'Пролёт между расчётными точками учитывает поворот двери. Требуются крепления, '
               'запас жгута, радиусы, проверка изоляции, ресурса и нагрузки петель.')


def reduce_crossings(spec,result,data,initial,*,weights=(180,360,520)):
    """Compare several soft search weights against the same verified layout.

    Weights order proposals only. Selection retains the no-overload, separation
    and continuity totals, and lists every individual change in route status.
    """
    from .panel_locality import optimise,objective
    from .panel_segregation import separate,clear_set
    original=doors(spec,initial)
    trace=dict(original=original,minimum=original,compared=[],used=False,selected=0)
    if not original:return initial,trace
    best=initial
    previous=(sum(original.values()),-initial['clear'],-initial['routed'])
    old_ready=clear_set(initial)
    old_paths={n for n,u in initial['links'].items() if u['complete']}
    placed=result['placements']
    seen=set()
    for penalty in weights:
        alt=dict(result)
        paths,history=optimise(spec,alt,data,initial,door_cost=penalty)
        assignment=tuple((q['row'],*q['box']) for q in alt['placements'])
        if assignment in seen or not history['used']:
            trace['compared'].append(dict(weight=penalty,probes=history.get('probes',0),
                reason='repeat' if assignment in seen else 'no_progress'))
            continue
        seen.add(assignment)
        paths,review=separate(spec,alt,data,paths)
        after=doors(spec,paths)
        movement=sum(after.values())
        missing=[]
        for metric in ('routed','clear','located'):
            if paths[metric]<initial[metric]:missing.append(metric)
        for metric in ('mixed','overfilled'):
            if paths[metric]>initial[metric]:missing.append(metric)
        if any(count>original.get(key,0) for key,count in after.items()):missing.append('door')
        q=(movement,-paths['clear'],-paths['routed'])
        ready=clear_set(paths)
        valid={n for n,u in paths['links'].items() if u['complete']}
        record=dict(weight=penalty,doors=after,blocked=missing,probes=history.get('probes',0),
                swaps=history.get('steps',0),isolation=review['changes'],**objective(paths),
                lost_clear=sorted(old_ready-ready),gained_clear=sorted(ready-old_ready),
                lost_routes=sorted(old_paths-valid),gained_routes=sorted(valid-old_paths))
        if record['lost_routes']:missing.append('lost_routes')
        if record['lost_clear']:missing.append('lost_clear')
        trace['compared'].append(record)
        if missing or q>=previous:continue
        previous=q
        best=paths
        placed=alt['placements']
        trace.update(used=True,selected=penalty,minimum=after)
    result['placements']=placed
    final,step=separate(spec,result,data,best,budget=45000,cross=True)
    trace['protected']=step
    if step['used']:
        trace.update(used=True,minimum=doors(spec,final))
    return final,trace
