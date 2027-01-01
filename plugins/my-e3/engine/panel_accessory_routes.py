"""Project factory accessories to the measured envelope of their own device.

The functional graph stays unchanged. This optional pass reuses only identified,
unambiguous device occurrences. A lead is a projected straight path to the duct edge.
An actual terminal, a knockout or bend radius cannot be inferred from the envelope.
"""
from collections import Counter,defaultdict
from .common import ensure
from .panel_grid import cut,EPS,rect
from .panel_route import exit_side


def candidates(access):
    rows=[r for r in access.get('devices',())if r.get('owners')]
    entries=Counter(v for q in rows for v in q['owners'])
    footprints=Counter(v for q in access.get('devices',())if q.get('footprint')
                       for v in q['footprint']['members'])
    for r in rows:
        f=r.get('footprint')
        if (r.get('warnings') or not f or not r.get('source') or r.get('minimum_mm') is None or
            r.get('width_delta_mm') is None or r['width_delta_mm']>EPS or not f.get('surface') or
            not f['members'] or any(footprints[k]>1 for k in f['members'])):continue
        for owner in r['owners']:
            if entries[owner]==1:yield owner,r


def landings(face,fp,side,ducts,blocks,settings,used):
    """Find disjoint exits on a free top or bottom strip of a projected assembly."""
    lo,hi=fp['extent']
    y=fp['level'][side]
    space=settings['separation']
    pitch=settings['wire_od']+space
    for channel in ducts:
        if channel.get('face')!=face['id']:continue
        left,bottom,right,top=rect(face,channel['box'])
        if right-left<top-bottom:continue
        edge=bottom if side else top
        delta=(edge-y) if side else (y-edge)
        distance=abs((top+bottom)/2-y)
        if delta<0 or distance>settings['reach']+EPS:continue
        x0=max(lo,left+settings['wall'])
        x1=min(hi,right-settings['wall'])
        if x1-x0<pitch:continue
        # Project only where the two solid envelopes have a common depth.
        # A panel behind the rail is not an obstacle to a lead above it.
        first=max(fp['back'],channel['box'][2]+settings['wall'])
        last=min(fp['front'],channel['box'][5]-settings['wall'])
        if last-first<pitch:continue
        z=(first+last)/2
        start,end=sorted((y,edge))
        avoid=list(used)
        for tag,(a,b,low,c,d,high) in blocks:
            if tag==channel['id'] or tag in fp['members']:continue
            if low>=z+pitch/2 or high<=z-pitch/2 or c<=x0-space or a>=x1+space:continue
            if max(start,b)<min(end,d)-EPS:avoid.append((a-space,c+space))
        for a,b in cut(x0,x1,avoid):
            if b-a<pitch-EPS:continue
            # Assign from one edge so a following lead can use the remaining width.
            yield (round(distance,6),channel['id'],round(a+pitch/2,5),round(y,5),
                   round(edge,5),round(delta,5),round(z,5),a,a+pitch)


def project(spec,result,access,nets):
    """Return addresses by net and original (body,pin), never by a text prefix."""
    from .panel_joint_routes import anchors
    faces={f['id']:f for f in spec['faces']}
    prior=result['routing']
    parts=dict(candidates(access))
    needed=set(parts)&set(prior['absent'])
    if not needed:return
    keep=[o for o in spec['obstacles']if not (o['id'] in result['recut'] or
          o['kind']=='legacy' and result['summary']['displaced'])]
    ducts=[o for o in keep if o['kind']=='duct']+result['added']
    stock=keep+result['added']+result['placements']+list(anchors(spec,result))+result['joints']['connections']
    solids=[(piece['id'],piece['box'])for piece in stock]
    index={q['id']:q for q in keep}
    leads=defaultdict(list);blocked=Counter()
    used=defaultdict(list)
    checked=set()
    for key,link in sorted(prior['links'].items(),key=lambda z:(len(z[1]['gaps']),z[0])):
        if not set(link['absent'])&needed:continue
        for (owner,pin),(_,domain,side) in sorted(nets[key].items()):
            if owner not in needed:continue
            part=parts[owner]
            fp=part['footprint']
            fid=fp['surface']
            face=faces.get(fid)
            if (not face or face['role']!='plate' or face['axis'][1]!='z' or
                fp['id'] not in index or any(index.get(tag,{}).get('face')!=fid for tag in fp['members'])):
                blocked['reference']+=1;continue
            body=index[fp['id']]['box']
            fp=dict(fp,back=body[2],front=body[5])
            level=exit_side(side)
            slots=used[fp['id'],level]
            best=min(landings(face,fp,level,ducts,solids,spec['assumptions'],slots),default=None)
            if best is None:
                blocked['reach']+=1;continue
            distance,channel,x,y,end,width,z,l,r=best
            ensure(not any(min(r,d)-max(l,a)>EPS for a,d in slots),'Повтор выхода из аппарата')
            slots.append((l,r))
            checked.add(owner)
            leads[key].append(dict(owner=owner,pin=pin,device=part['device'],position=part['position'],
              rectangle=fp['id'],face=fid,side=level,channel=channel,x=x,y=y,end=end,
              z=z,reach_mm=distance,gap_mm=width,domain=domain,terminal_verified=False))
    return dict(eligible=len(needed),matched=len(checked),nets=len(leads),
                leads=dict(leads),positions=sum(map(len,leads.values())),
                skipped=dict(blocked),approval=False,applied=False)


def missing_ports(link,ports,leads):
    """A partially projected net does not gain a complete route."""
    need={(body,pin)for body,pin in ports if body in link['absent']}
    seen={(k['owner'],k['pin'])for k in leads}
    return need-seen
