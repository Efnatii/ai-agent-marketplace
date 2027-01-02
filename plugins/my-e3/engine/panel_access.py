"""Check the mounting envelope of each assembly, independently of wire numbering.

A repeated STEP product name is not an occurrence label. A successful width
test never establishes actual mounting, terminal reach or approved hardware.
"""
from collections import Counter,defaultdict
from .panel_grid import EPS

# Dimensions are lower bounds, in millimetres. No wildcard SKU matching.
T='https://files.keaz.ru/f/59131/katalog-optimat-t.pdf#page=7'
S='https://library.e.abb.com/public/580e60db881d42ce8320ee8fa38a5ca0/102468_1SXU400208C0201_1116.pdf'
I='https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf#page=11'
BODY={
    **{s:(4,140.,T)for s in ('356362','356363')},
    **{s:(2,36.,I)for s in ('A9F84240','A9F85263')},
    **{s:(2,35.,S)for s in ('2CDS282001R0024','2CDS282001R0064','2CDS282001R0065',
                              '2CDS282001R0104','2CDS282001R0164','2CDS282001R0204')},
}
# Catalogue p. 24, diagram for electronic trips. Only the indicated side
# of this specific family occupies an internal pocket with no added width.
INTERNAL={('L_CS','357153'),('L_CS','357155'),('R_FTS','357149')}
SIDE={
    '2CDS200912R0001':(8.8,'https://www.electricautomationnetwork.com/PDF/ENGLISH/ABB/ABB2CDS200912R0001.pdf'),
    '2CDS200922R0001':(8.8,'https://asset.conrad.com/media10/add/160267/c1/-/en/001826879DS01/datasheet-1826879-abb-s2c-sh6r-auxiliary-switch-1-pcs.pdf'),
    '2CDS200936R0001':(8.8,'https://docs.rs-online.com/87b4/A700000008277202.pdf'),
    'A9A26914':(9.,'https://shop.se.com/pro/ae/en/product/a9a26914-auxiliary-contact-acti9-a9a-iof-1-c-o-2ma-to-100ma-24vac-to-250vac-24vdc-to-220vdc-bottom-connection/'),
    'A9A26919':(9.,'https://shop.se.com/pro/ae/en/product/a9a26919-auxiliary-contact-acti9-a9a-isd-of-2-c-o-2ma-to-100ma-24vac-to-250vac-24vdc-to-220vdc-top-and-bottom-connection/')
}


def name_of(item):
    title=item.get('title') or ''
    return title.strip().split(' ',1)[0]


def window(label,body,index):
    """Contiguous, depth-aligned existing family envelopes on one face."""
    x,y,z,right,top,front=body['box']
    objects=[body['id']]
    companions=[p for p in index if name_of(p).startswith(label+'.') and
                p.get('face')==body.get('face') and p.get('kind') in ('service','fixed')]
    while True:
        found=False
        for p in companions:
            if p['id'] in objects:continue
            a,b,c,r,t,d=p['box']
            if min(t,top)-max(b,y)<=EPS or min(front,d)-max(z,c)<=EPS:continue
            if a>right+EPS or r<x-EPS:continue
            if r<=right+EPS and a>=x-EPS:continue
            x=min(a,x);right=max(right,r);found=True
            objects.append(p['id'])
        if not found:break
    return dict(id=body['id'],surface=body.get('face'),members=objects,
                reference=body['title'],body_mm=round(body['box'][3]-body['box'][0],4),
                envelope_mm=round(right-x,4),extent=[x,right],level=[y,top])


def motors(spec,data,cases):
    """Project the catalogue aperture along the motor axis.

    AABB intersection marks a candidate only. A hole in the screen cannot
    be established by its bounding box. The underlying CAD is authoritative.
    """
    from .panel_grid import overlaps
    surfaces={f['id']:f for f in spec.get('faces',[])}
    objects={p['id']:p for p in spec['obstacles']}
    host={c['device']:c for c in cases}
    seen=Counter()
    rows=[]
    for demand in data.get('motor_demands',()):
        duty=demand.get('duty')
        ids={a['end'] for a in data['network'].get('actions',())
             if duty and a.get('service')==duty and a.get('kind')=='mechanical' and a.get('end') in host}
        row=dict(service=duty,article=demand.get('article'),hosts=sorted(ids),device=None,
                 verified=False,approval=False,conflicts=[],reason='link')
        rows.append(row)
        if len(ids)!=1 or demand.get('mapped') is not True:continue
        key=next(iter(ids));seen[key]+=1
        case=host[key];ref=case.get('footprint')
        row.update(device=key,position=case['position'],reason='model')
        if demand['article']!='357177' or case['mounting']!='plate':continue
        row.update(reason='location',depth_mm=192.,source=T.split('#')[0]+'#page=55')
        if not ref or surfaces.get(ref['surface'],{}).get('axis')!='+z':continue
        a,b,c,r,t,d=objects[ref['id']]['box']
        if abs(r-a-140)>.1 or abs(t-b-165)>.1:continue
        x=a+52.5;y=(b+t)/2
        probe=[x-45,y-31,c,x+45,y+62,c+192.]
        # Inspect only the added depth, not the already occupied case.
        probe[2]=max(c,d)
        hits=[]
        if probe[2]<probe[5]:
            for part in spec['obstacles']:
                if part['id'] in ref['members'] or not overlaps(probe,part['box']):continue
                hits.append(dict(id=part['id'],title=part['title'],box=part['box']))
        row.update(reference_mm=round(d-c,4),added_mm=round(max(0,c+192-d),4),probe=probe,
                   conflicts=hits,reason='aperture' if hits else 'review_mount')
    for row in rows:
        if row['device'] and seen[row['device']]>1:row['reason']='multiple'
    return rows


def compare(spec,data):
    catalogue=defaultdict(list)
    for x in spec['obstacles']:
        if x['kind'] in ('service','fixed'):catalogue[name_of(x)].append(x)
    extensions=defaultdict(dict)
    source=defaultdict(set)
    for spec_in in data.get('input_mechanisms',[]):
        signal=spec_in.get('signal')
        if spec_in.get('owner'):source[signal].add(spec_in['owner'])
        item=spec_in.get('extension')
        if item and item.get('owner'):
            extensions[signal][item['owner']]=item.get('article')
            source[signal].add(item['owner'])
    devices=[u for u in data.get('network',{}).get('devices',())if u.get('kind')=='breaker']
    labels=Counter(u.get('label')for u in devices)
    cases=[];usage=Counter()
    for dev in devices:
        tag=dev.get('label') or ''
        sku=dev.get('candidate');point=BODY.get(sku)
        poles_ok=point and point[0]==dev.get('poles')
        cost=point[1] if poles_ok else None
        matches=catalogue.get(tag,[]) if tag else []
        loc=window(tag,matches[0],spec['obstacles']) if len(matches)==labels[tag]==1 else None
        attention=[];owners=set();attached={}
        if not matches:attention.append('position_not_found')
        elif not loc:attention.append('ambiguous')
        if cost is None:attention.append('poles' if point else 'unknown_body')
        bundle=[]
        for slot,feature in enumerate(dev.get('auxiliaries',[])):
            article=feature.get('article')
            bundle.append((feature.get('mount',str(slot)),article))
            for key in feature.get('signals',[]):
                owners.update(source[key])
                attached.update(extensions[key])
        bundle.extend(sorted(attached.items()))
        parts=[]
        for key,article in bundle:
            inside=sku in ('356362','356363') and poles_ok and (key,article) in INTERNAL
            dim=(0.,T.split('#')[0]+'#page=24') if inside else SIDE.get(article)
            extra=dim[0] if dim else None
            if extra is None:attention.append('accessory')
            elif cost is not None:cost+=extra
            parts.append(dict(mount=key,article=article,width_mm=extra,internal=bool(inside),
                              source=dim[1] if dim else None))
        if cost is not None:cost=round(cost,4)
        lack=round(cost-loc['envelope_mm'],4) if loc and cost is not None else None
        if lack is not None and lack>EPS:attention.append('wider')
        usage.update(owners)
        cases.append(dict(device=dev['id'],position=tag,article=sku,parts=parts,
            mounting=('plate' if point[2]==T else 'rail') if poles_ok else None,
            owners=sorted(owners),footprint=loc,minimum_mm=cost,
            width_delta_mm=lack,source=point[2]if point else None,
            warnings=sorted(set(attention)),fits=None,approved=False))
    repeated={k:n for k,n in usage.items()if n>1}
    for case in cases:
        if repeated.keys()&set(case['owners']):case['warnings'].append('owner_conflict')
    drives=motors(spec,data,cases)
    return dict(devices=cases,motors=drives,aperture_risks=sum(bool(z['conflicts']) for z in drives),
        measurements=sum(c['width_delta_mm'] is not None for c in cases),
        total=len(cases),shared_bodies=repeated,
        issues=dict(Counter(k for c in cases for k in c['warnings'])),
        width_conflicts=sum('wider' in c['warnings'] for c in cases),approval=False,
        scope='Сравнение по позициям вхождений. Учитываются известные боковые блоки. '
              'Общая ширина приведена снизу. Исполнение, ориентация и фактические точки крепления требуют проверки.')
