"""Input mechanisms. Resource constraints operate on types, never on final pole assignments."""
from collections import Counter
from .common import ensure, fields, string

CATEGORIES={'button','switch','feedback','contact_set','monitor','selector','physical','external'}
ORDER=('co','nc','no')


def shared_release(article):
    # Schneider Electric, LVCATM9OEM_EN, page 63, wiring diagram DB406929.
    if str(article or '').strip().upper()=='A9A26946':
        return dict(article='A9A26946',pins=['11','C2'],independent=False,
                    cutoff=dict(coil=['C2','C1'],common=['C2','11'],indication=['12','14'],
                        interrupt_on='open',figure='DB406929',
                        source='https://www.se.com/fr/fr/faqs/FA20994/'),
                    ac_pulse=dict(range_v=[100,415],min_ms=8,inrush_ma=[400,1500],frequency_hz=[50,60],
                       basis='Schneider Electric · Acti 9 · Auxiliary trip units · iMX + OF · A9A26946',
                       url='https://tem.com.lb/admin/products/uploads/1620125606-A9%20Catalogue_compressed.pdf#page=498'),
                    reason='Общий вывод 11 и C2 расцепителя. Исключить из независимых контактов.',
                    page=63,figure='DB406929',
                    url='https://download.se.com/doc/M9F22101_Cat_EN/LVCATM9OEM_EN%20%28web%29.pdf#page=63')


def slots_from(card):
    restriction=shared_release(card.get('article'))
    if restriction and card.get('contact_sets'):
        raise ValueError(restriction['article']+' · '+restriction['reason'])
    rows=[]
    seen=set()
    for i,z in enumerate(card.get('contact_sets',[]),1):
        fields(z,('common',),('no','nc'))
        ensure('no'in z or 'nc'in z,'Нет неподвижного контакта '+card['id'])
        for pin in z.values():
            string(pin,40)
            ensure(pin==pin.strip()and pin not in seen,'Повтор или пробел в выводе '+pin)
            seen.add(pin)
        nc,no=z.get('nc'),z.get('no')
        # A position auxiliary follows the main switch. The logical OPEN
        # observation is active on its NC side, with unchanged factory labels.
        from .panel_contact_facts import released
        if released(card):
            nc,no=no,nc
        rows.append(dict(kind='co'if nc and no else 'nc' if nc else 'no',
                         number=i,pins=[z['common'],nc,no]))
    return rows


def check_card(card):
    ensure(card['category']in CATEGORIES and isinstance(card['contact_sets'],list)and
           0<len(card['contact_sets'])<=256,'Нужны группы коммутационного аппарата')
    mapped=slots_from(card)
    for table in ('limits','require'):
        q=card.get(table,{})
        if 'groups'in q:ensure(q['groups']==len(mapped),'Количество групп в карточке '+card['id'])
    if card.get('verified'):ensure(card.get('article') and card.get('source'),'Нет исполнения контактной группы')


def auxiliaries(model,owners):
    """Recheck the *selected* parent plus the mechanical position of every kit.
    Two isolated groups in one accessory may share its part number, never a pin.
    """
    fitted={}
    for name,q in model['inputs'].items():
        card=model['resources'].get(q.get('contact_resource'),{})
        r=card.get('require',{})
        if 'mount' not in r:continue
        if ban:=shared_release(card.get('article')):
            raise ValueError(ban['article']+' · '+ban['reason'])
        fields(r,('mount','model','kind','duty','groups'))
        ensure(card['category']=='feedback' and q['kind']=='feedback' and card.get('article') and card.get('url')
               and q.get('observe')==r['kind'] and r['kind'] in ('closed','open','tripped')
               and r['duty']==q.get('sensing') and type(r['groups'])is int
               and r['groups']==len(card['contact_sets']), 'Роль обратной связи не соответствует аппарату '+name)
        d=owners.get(r['duty']+'.CB')
        ensure(d and d.get('candidate')==r['model'],'Изменился выключатель для '+name)
        pos=r['mount']
        string(pos,30)
        ensure(pos.strip()==pos,'Уточните место принадлежности '+name)
        key=(d['id'],pos)
        pins={s for item in card['contact_sets']for s in item.values()}
        part=fitted.setdefault(key,dict(mount=pos,article=card['article'],pins=[],signals=[],roles=[]))
        ensure(part['article']==card['article'] and not set(part['pins']) & pins and
               r['kind'] not in part['roles'],'Конфликт принадлежности или повтор вывода '+name)
        part['pins'].extend(sorted(pins))
        part['signals'].append(name)
        part['roles'].append(r['kind'])
    for (key,mount),group in sorted(fitted.items()):
        owners[key].setdefault('auxiliaries',[]).append(group)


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
    from .panel_integral import legends
    form,catalogue=legends(m,q)
    if catalogue:verified=False
    if form.get('blocks'):
        from .panel_contact_facts import slots
        rows=slots(form)
    elif not resource:
        rows=[dict(kind=kind,pins=None) for kind in ORDER for _ in range(cap.get(kind,0))]
        for i,row in enumerate(rows,1):row['number']=i
    return dict(signal=signal,card=source['id']if source else None,policy=mode,
                actuator=actuator,inferred=inferred,available=cap,verified=verified,
                refs=sorted(set(q['refs']+((source or {}).get('refs',[])))),
                article=(source or {}).get('article') or form.get('article'),source=(source or {}).get('source',q.get('source')),
                slots=rows,**({'catalogue':catalogue} if catalogue else {}))


def allocate(m,spec,items,origin):
    free=list(spec['slots'])
    target=spec['actuator']
    source=m.get('inputs',{}).get(spec.get('signal'),{})
    def upstream(leg,q):
        # The lamp showing a live incomer must already work before any
        # control relay has picked up. Reserve a direct contact on its own
        # measured feeder, never on a neighboring or unprotected circuit.
        if source.get('observe')!='supply_quality' or q.get('role')!='indicator':return False
        feed=m['inputs'].get(leg['supply'],{})
        tap=m.get('duties',{}).get(feed.get('source'),{})
        return (tap.get('class')=='premeasure' and tap.get('service') and
                tap['service']==source.get('sensing'))
    def priority(leg):
        q=m['logic'].get(leg['load'],{})
        direct=bool(target) and q.get('target')==target and (
            (q['role'],leg['kind']) in (('trip','no'),('permit','nc')))
        # Preserve the common movable part, and prefer the local release over
        # remote indication. Break ties using stable function and group IDs.
        return (not direct,not upstream(leg,q),leg['kind']!='co',q.get('role')!='interlock',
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
