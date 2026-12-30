"""Input mechanisms. Resource constraints operate on types, never on final pole assignments."""
from collections import Counter
from .common import ensure, fields, string

CATEGORIES={'button','switch','feedback','contact_set','monitor','selector','physical','external'}
ORDER=('co','nc','no')


def slots_from(card):
    rows=[]
    seen=set()
    for i,z in enumerate(card.get('contact_sets',[]),1):
        fields(z,('common',),('no','nc'))
        ensure('no'in z or 'nc'in z,'Нет неподвижного контакта '+card['id'])
        for pin in z.values():
            string(pin,40)
            ensure(pin==pin.strip()and pin not in seen,'Повтор или пробел в выводе '+pin)
            seen.add(pin)
        rows.append(dict(kind='co'if 'nc'in z and 'no'in z else 'nc' if 'nc'in z else 'no',
                         number=i,pins=[z['common'],z.get('nc'),z.get('no')]))
    return rows


def check_card(card):
    ensure(card['category']in CATEGORIES and isinstance(card['contact_sets'],list)and
           0<len(card['contact_sets'])<=256,'Нужны группы коммутационного аппарата')
    mapped=slots_from(card)
    for table in ('limits','require'):
        q=card.get(table,{})
        if 'groups'in q:ensure(q['groups']==len(mapped),'Количество групп в карточке '+card['id'])
    if card.get('verified'):ensure(card.get('article') and card.get('source'),'Нет исполнения контактной группы')


def drive_boundary(model,items):
    """Find the one actuator that has both a trip and a separate release path."""
    targets={'trip':set(),'permit':set()}
    for item in items:
        q=model['logic'].get(item['load'],{})
        role=q.get('role')
        if q.get('target')and (role,item['kind'])in (('trip','no'),('permit','nc')):
            targets[role].add(q['target'])
    common=targets['trip'] & targets['permit']
    if len(common)==len(targets['trip'])==1:
        return next(iter(common))
    return None


def description(m,signal,q,items):
    resource=q.get('contact_resource')
    mode=q.get('contact_policy','auto')
    actuator=drive_boundary(m,items) if q['kind']=='button' else None
    source=None
    cap=q.get('contact_capacity')
    verified=q.get('state')=='verified'
    inferred=False
    if resource:
        source=m['resources'][resource]
        rows=slots_from(source)
        cap=dict(Counter(k['kind'] for k in rows))
        verified=verified and bool(source.get('verified'))
    elif cap is None and actuator and mode=='auto':
        # Compatibility with older declarations that describe one unnamed
        # local trip button. Matching a role is not a verified purchase record.
        candidates=[r for r in m['resources'].values() if r['category']=='button' and
            r['require'].get('groups')==4 and r['require'].get('contacts')=='1NO 3NC' and
            {'trip','permit'}<=set(m['logic'][u['load']]['role'] for u in items
                                   if m['logic'].get(u['load'],{}).get('target')==actuator) and
            set(q['refs']).intersection(r['refs']) and not r.get('contact_sets')]
        if len(candidates)!=1:return
        source=candidates[0]
        cap={'no':1,'nc':3}
        mode='closed_repeater'
        verified=False
        inferred=True
    elif not cap:return
    if not resource:
        rows=[dict(kind=kind,pins=None) for kind in ORDER for _ in range(cap.get(kind,0))]
        for i,row in enumerate(rows,1):row['number']=i
    return dict(signal=signal,card=source['id']if source else None,policy=mode,
                actuator=actuator,inferred=inferred,available=cap,verified=verified,
                refs=sorted(set(q['refs']+((source or {}).get('refs',[])))),
                article=(source or {}).get('article'),source=(source or {}).get('source',q.get('source')),
                slots=rows)


def allocate(m,spec,items,origin):
    free=list(spec['slots'])
    target=spec['actuator']
    def priority(leg):
        q=m['logic'].get(leg['load'],{})
        direct=bool(target) and q.get('target')==target and (
            (q['role'],leg['kind']) in (('trip','no'),('permit','nc')))
        # Preserve the common movable part, and prefer the local release over
        # remote indication. Break ties using stable function and group IDs.
        return (not direct,leg['kind']!='co',q.get('role')!='interlock',
                leg['supply']!=origin,leg['load'],leg['pack'])
    def take(kind):
        z=min((x for x in free if x['kind'] in (kind,'co')),
              key=lambda x:(x['kind']!=kind,x['number']),default=None)
        if z:free.remove(z)
        return z
    ordered=sorted(items,key=priority)
    def fit():
        direct=[]
        rest=[]
        for leg in ordered:
            z=take(leg['kind'])
            if z:direct.append((leg,z))
            else:rest.append(leg)
        return direct,rest
    first,remaining=fit()
    if not remaining or spec['policy']=='direct' or not origin:
        return first,remaining,None
    free[:]=spec['slots']
    allowed={'auto':('no',),'closed_repeater':('nc',),'open_repeater':('no',)}[spec['policy']]
    gate=allowed[0]
    bypass=take(gate)
    if not bypass:return first,remaining,None
    direct,remaining=fit()
    if target:
        # An inferred remote group must not displace a proven direct trip path.
        if any(not priority(z)[0] for z in remaining):return first,[v for v in ordered if v not in [x[0]for x in first]],None
    return direct,remaining,dict(**bypass,gate=gate)
