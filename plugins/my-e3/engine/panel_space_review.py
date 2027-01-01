"""Read back final envelopes after placement and route optimisation.

All values below refer to known devices or a distinct, uninstalled proposal.
A sum of free gaps is not an available rail of that length.
"""
from collections import defaultdict
from .common import ensure
from .panel_grid import rect, overlaps

TOL=0.0002


def occupied(spec,result):
    by_row=defaultdict(list)
    faces={f['id']:f for f in spec['faces']}
    for part in result['placements']:
        by_row[part['row']].append(part)
    separation=spec['assumptions']['separation']
    report=[]
    for r in result['rows']:
        key=r['id']
        parts=by_row.pop(key,[])
        ensure(len(parts)==r['count'] and all(p['face']==r['face']for p in parts),
               'Не совпало назначение аппаратов на рейку '+key)
        if not parts:continue
        xy=sorted((rect(faces[r['face']],p['box']),p['id']) for p in parts)
        left,right=xy[0][0][0],xy[-1][0][2]
        spaces=[b[0]-a[2]for (a,_),(b,_)in zip(xy,xy[1:])]
        widths=sum(b[2]-b[0]for b,_ in xy)
        span=right-left
        ensure(left>=r['start']-TOL and right<=r['stop']+TOL and
               all(d>=separation-TOL for d in spaces),'Нарушены отступы в ряду '+key)
        ensure(abs(span-r['used'])<TOL and abs(widths-sum(p['width']for p in parts))<TOL,
               'Не совпала длина ряда после размещения '+key)
        ends=r['rail_extent']
        ensure(ends[0]<=left+TOL and ends[1]>=right-TOL,'Рейка короче ряда '+key)
        report.append(dict(id=key,face=r['face'],devices=len(xy),articles_mm=round(widths,4),
            spaces=len(spaces),spacing_mm=round(sum(spaces),4),span_mm=round(span,4),
            extent_mm=round(ends[1]-ends[0],4),added=r['style']!='existing'))
    ensure(not by_row,'Аппарат вне определённых рядов')
    s=result['summary']
    def total(attr):return round(sum(item[attr] for item in report),4)
    out=dict(active=len(report),offered=len(result['rows']),articles_mm=total('articles_mm'),
          spaces=total('spaces'),spacing_mm=total('spacing_mm'),span_mm=total('span_mm'),
          extent_mm=total('extent_mm'),added_mm=round(sum(q['extent_mm'] for q in report if q['added']),4),
          devices=total('devices'),planned_mm=s['available_mm'],approval=False)
    ensure(out['devices']==s['placed'] and abs(out['articles_mm']-s['occupied_mm'])<TOL and
           abs(out['span_mm']-out['articles_mm']-out['spacing_mm'])<TOL,'Не сошлась общая длина рядов')
    return dict(summary=out,rows=report)


def verification(spec,result,access,proposal):
    """Check a proposed breaker group against retained bodies and all new parts.

    Use the original file's obstacles, including any not assigned to a face.
    A support is excluded only for the device it holds. A withdrawn part
    still matters for the original option, which this routine never edits.
    """
    items=list(proposal['positions'])
    if proposal.get('plate'):items.append(proposal['plate'])
    withdrawn=set(proposal['withdraw'])
    retained=[q for q in spec['obstacles'] if q['id'] not in withdrawn]
    retained.extend(result['placements'])
    retained.extend(result['added'])
    hosts={q['device']:q for q in access['devices']}
    needed={q['device']for q in hosts.values() if 'wider' in q['warnings']}
    seen=set()
    clashes=[]
    minimum=[]
    for idx,item in enumerate(items):
        key=item['device']
        ensure(key not in seen and key in hosts,'Аппарат потерян или повторён в варианте '+key)
        seen.add(key)
        host=hosts[key]
        b=item['box']
        if (item['article']!=host['article']or host['minimum_mm']is None or
                (b[3]-b[0])<host['minimum_mm']-TOL):
            minimum.append(key)
        zone=item.get('keepout',b)
        for q in retained:
            if q['id']==item.get('rail'):continue
            if overlaps(zone,q['box']):clashes.append([key,q['id']])
        for earlier in items[:idx]:
            if overlaps(zone,earlier.get('keepout',earlier['box'])):clashes.append([key,earlier['device']])
    return dict(count=len(items),covered=sorted(seen&needed),remaining=sorted(needed-seen),
                wrong_size=minimum,collisions=clashes,outline_clear=bool(items and not minimum and not clashes),
                applied=False,approval=False)


def attach(spec,cases,access):
    for v in cases:
        v['measured']=occupied(spec,v)
        v['summary']['measured']=v['measured']['summary']
        if v['summary']['variant']!='expanded':continue
        for trial in access.get('rearrange',{}).get('trials',[]):
            for p in trial['proposals']:p['audit']=verification(spec,v,access,p)
