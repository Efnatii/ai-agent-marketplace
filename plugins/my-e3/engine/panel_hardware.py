"""Pack physical contacts, account for voltage domains, common coils and incomplete catalogue evidence."""
from __future__ import annotations
from collections import Counter,defaultdict
from .common import ensure
from . import library
from .panel_rules import VOLTAGES
from .panel_control import alloc_stock

def inventory(opts,m):
    stock={item['code']:item for item in alloc_stock()}
    for p in library.DEFAULTS:
        if p['family']!='auxiliary'and p['code']not in ('G6','P1','P2','P4'):continue
        stock[p['code']]=dict(code=p['code'],article=p['article'],voltage=24,groups=p['groups'],coil=p['coil'],
            mm=p['mm'],ma=p['ma_typ'],make=p['operate_typ_ms'],release=p['release_typ_ms'],basis=p['link'],
            minimum=p['umin'],maximum=p['umax'],family=p['family'],price=p.get('price'),verified=False)
    for r in m['resources'].values():
        if r['category']!='ac_contact':continue
        val=r.get('limits',{})
        base=next((x for x in stock.values()if x['article'].startswith(val['model']+'.8.') and len(x['groups'])==val['groups']),None)
        if base:
            stock={k:x for k,x in stock.items()if x['article']!=r['article']}
            stock[r['id']]=dict(base,code=r['id'],article=r['article'],minimum=val['low_v'],maximum=val['high_v'],
                make=val.get('make_ms',base.get('make')),release=val.get('release_ms',base.get('release')),coil=base.get('coil')or ['A1','A2'],
                voltage=val['rated'],ma=1000*val['current'],basis=r['source'],verified=bool(r.get('verified')))
    from .panel_contact_facts import enrich
    enrich(stock,opts)
    ensure(set(opts.get('catalog',[]))<=set(stock),'В ограничении каталога есть неизвестные коды')
    ensure(set(opts.get('costs',{}))<=set(stock),'В прайс-листе есть неизвестные коды')
    return stock

from .panel_choices import planner, partitions

def assign(m,b,model,formal,*,_settled=None,_plans=None):
    stock=inventory(m['settings'],m)
    lag=m['measures'].get('SAFETY_PULSE',{}).get('values',{}).get('RELAY_LAG')
    plans=_plans or planner(stock,m['settings'],lag)
    local={}
    circuit={t['signal']:t for t in model['circuits']};lines=model['supply_map']
    switch=defaultdict(list);physical=[];allocations=[];coils=[];drives=[];buses=defaultdict(list)
    for t in model['wire_contacts']:switch[t.get('pair',t['id'])].append(t)
    inputsets=defaultdict(list)
    for pair,v in switch.items():
        name=v[0]['drive'];kinds={x['kind']for x in v}
        ensure(len({x['drive']for x in v})==len({x['left']for x in v})==1 and len(v)==len(kinds),'Дублирование подвижной части')
        use='co' if len(kinds)==2 else v[0]['kind']
        inputsets[name].append(dict(pack=pair,kind=use,supply=v[0]['supply'],load=v[0]['output'],points=[x['id']for x in v]))
    def bind(native,unit,number,slot=None):
        planned=[]
        for path in switch[unit['pack']]:
            if slot:
                label=slot[1]if path['kind']=='nc'else slot[2]
                ensure(label and slot[0],'Несовместимые НО и НЗ')
                planned=[slot[0],label]
            path.update(owner=native,group_no=number,pins=planned)
    def branch(n,q):
        # A feedback/input signal is not an unlimited number of contacts.
        if n in circuit and circuit[n]['supply']!='DRY':return circuit[n]['supply'],'output'
        # A voltage/frequency/residual monitor is a typed sensing port, not a follower coil on the measured circuit.
        if n in lines and m['inputs'][n]['kind']=='supply':return n,'supervision'
        if q.get('feedback_supply'):
            origin=q['feedback_supply']
            ensure(m['inputs'].get(origin,{}).get('kind')=='supply' and
                   lines.get(origin,{}).get('found') and lines[origin]['domain'] in ('DC24','AC220IT','AC240'),
                   'Нет указанного питания повторителей '+n)
            return origin,'interface'
        sinks=Counter(t['supply']for t in inputsets[n]if t['supply'] in lines and lines[t['supply']]['found'])
        if not sinks:return None,'dry'
        # Interface must not mix two sources. Each domain is counted separately below.
        return sorted(sinks,key=lambda t:(-sinks[t],t))[0],'interface'
    lookups={**m['inputs'],**m['logic']}
    def make_row(n,items,q,group='native'):
        uid='S.'+n+'.'+str(len(physical)+1)
        for i,k in enumerate(items,1):bind(uid,k,i)
        physical.append(dict(id=uid,driver=n,source=q['title'],supply='DRY',domain='DRY',category=group,group=group,article=None,candidate=None,
                    coil=None,pins=sum([k['points']for k in items],[]),assigned=len(items),capacity=len(items),ma=0,mm=None,make=0,release=0,
                    basis='Проверить реальные группы и их исполнение на устройстве',refs=q['refs']))
        return uid
    def supplyclass(leg):
        kind=leg['supply']
        return lines[kind]['domain'] if kind in lines else 'DRY'
    from .panel_inputgroups import description,allocate
    from .panel_operators import choose
    mechanisms=[]
    for n,uses in sorted(inputsets.items()):
        q=lookups[n];origin,kind=branch(n,q)
        raw=n in m['inputs'];owned=None;pending=[];invert=False
        spec=description(m,n,q,uses) if raw else None
        if raw:spec=choose(m,n,q,uses,origin,spec)
        contact=None
        if spec:
            obs,uses,contact=allocate(m,spec,uses,origin)
            # If the count cannot cover the requested number, keep the
            # unmet functions for diagnosis. Never invent extra terminals.
            occupied=[u for u,z in obs]
            owned=make_row(n,occupied,q,q['kind'])
            for u,z in obs:bind(owned,u,z['number'],z['pins'])
            invert=bool(contact and contact['gate']=='nc')
            mechanisms.append(dict(spec,owner=owned,assigned=[dict(group=z['number'],target=u['load'],
                      kind=u['kind'],points=u['points'])for u,z in obs],pickup=contact,
                      unassigned=[]if contact else [u['pack']for u in uses]))
            physical[-1].update(capacity=len(spec['slots']),basis=spec['source'],refs=spec['refs'],
                                 article=spec['article'],mechanism=spec['card'])
            if uses and not contact:
                make_row(n,uses,q,'unavailable')
                continue
        if not uses:continue
        # A single use, e.g. a feedback changeover, is assigned directly. A transfer tree shares one common pole.
        if raw and kind not in ('supervision',) and len(uses)==1 and not owned:
            make_row(n,uses,q,q['kind']);continue
        if not origin:
            make_row(n,uses,q,'boundary');continue
        isolation=defaultdict(list)
        for leg in uses:
            group=leg['supply']
            # Distinct primary contacts cannot be joined by an optional pass.
            if 'isolate'not in m['settings']['passes'] and kind=='output':group=supplyclass(leg)
            isolation[group].append(leg)
        pickup=None
        partitions_at=[(a,i,chunk)for a,batch in sorted(isolation.items())
                       for i,chunk in enumerate(partitions(batch,m['settings']['separate']))]
        for area,bucket,legs in partitions_at:
            # A contact outside the consuming domain has to be genuinely isolated. Keep dry terminals passive.
            if kind=='interface' and not owned and (area=='DRY' or len(isolation[area])==1):
                make_row(n,legs,q,'passive');continue
            if kind=='interface'and not owned and area in lines:origin=area
            rail=lines[origin];v=VOLTAGES[rail['domain']]
            if kind=='interface':
                if pickup is None or (not owned and not bucket):
                    identifier=owned or 'IN.'+n+'.'+area
                    pickup='PICK.'+identifier
                    drives.append(dict(id=identifier,signal=n,origin=origin,supply=rail['pair'][0],return_path=rail['pair'][1],
                        gate='nc'if invert else 'no',active=not invert,after=pickup,mode='Контакт развязан по питанию потребителя. Число физических групп проверить.',
                        assigned=0,groups=1,confirmed=False))
                    if owned:
                        drives[-1].update(group_no=contact['number'],confirmed=spec['verified'],
                                         pins=[contact['pins'][0],contact['pins'][1 if invert else 2]]if contact['pins']else [])
                        btn=next(d for d in physical if d['id']==owned);btn['assigned']+=1
                        btn['pins'].append(identifier+'.IN')
            swap={'nc':'no','no':'nc','co':'co'}
            def polarity(u):return swap[u['kind']]if invert else u['kind']
            kinds=Counter(polarity(u)for u in legs)
            loads=sorted(set(x['load'] for x in legs))
            duties=[m['logic'][dest] for dest in loads if dest in m['logic']]
            roles=tuple(sorted({q['role'] for q in duties}))
            urgent=any(q.get('critical') or q.get('behavior','comb') not in ('comb','threshold') for q in duties)
            from .panel_search import for_functions
            preference,clash=for_functions(m,n,*loads)
            packer=plans
            if preference is not m['settings']:
                stamp=(tuple(preference['objectives']),preference['seed'])
                if stamp not in local:local[stamp]=planner(stock,preference,lag)
                packer=local[stamp]
            opts,considered=packer(v,kinds['no'],kinds['nc'],kinds['co'],roles,urgent)
            key=n+'@'+area+'#'+str(bucket)
            choice=(_settled or {}).get(key,0)
            candidate=opts[choice] if opts else None
            nbody=candidate['count']if candidate else 1
            names=candidate['assortment'] if candidate else []
            method='mixed' if len(set(names))>1 else 'single' if names else 'missing'
            single=next((x for x in opts if len(set(x['assortment']))==1),None)
            cause=', '.join(preference['objectives'])
            if choice:
                opts=[dict(x,chosen=(i==choice),distinguishes=None if i==choice else 'rail_ma')for i,x in enumerate(opts)]
                cause='Совместный предел тока '+origin
            allocations.append(dict(signal=n,supply=origin,target=area,kind=kind,required=dict(kinds),number=len(legs),options=opts,
                key=key,consumers=loads,roles=list(roles),partition=bucket,eligible=bool(names),considered=considered,policy_conflict=clash,
                chosen=candidate['code'] if candidate else None,assortment=names,copies=nbody,method=method,
                saving_ma=round(single['ma']-candidate['ma'],3) if single and candidate else None,
                reason='Порядок подбора · '+cause if candidate else 'Нет подходящей карточки. Оставлена функция.'))
            available=[]
            for j in range(nbody):
                slots=stock[names[j]]['groups']if names else [None]*len(legs)
                for k,slot in enumerate(slots):
                    typ='co'if not slot or(slot[1]and slot[2])else 'no'if slot[2]else'nc'
                    available.append((j,k+1,typ,slot))
            bins=defaultdict(list)
            for leg in sorted(legs,key=lambda t:(polarity(t)!='co',t['pack'])):
                want=polarity(leg)
                choice=min((x for x in available if x[2]in(want,'co')),key=lambda z:(z[2]!=want,z[0],z[1]))
                available.remove(choice);bins[choice[0]].append((leg,*choice[1:]))
            for j,chosen in sorted(bins.items()):
                cat=stock[names[j]]if names else None
                uid='K.'+n+'.'+str(len(physical)+1);pins=[]
                for leg,num,shape,slot in chosen:
                    if invert and slot:slot=[slot[0],slot[2],slot[1]]
                    bind(uid,leg,num,slot)
                    pins+=leg['points']
                    for path in switch[leg['pack']]:
                        path['mechanical']=swap[path['kind']]if invert else path['kind']
                coil_start=rail['pair'][0]if kind=='supervision'else pickup if kind=='interface'else circuit[n]['request'] if q.get('behavior','comb') in ('comb','threshold') else 'MEM.'+n
                k=cat or {}
                physical.append(dict(id=uid,driver=n,source=q['title'],supply=origin,domain=rail['domain'],category=kind,group=area,article=k.get('article'),candidate=k.get('code'),
                    coil=k.get('coil'),pins=pins,assigned=len(chosen),capacity=len(k['groups'])if cat else None,ma=k.get('ma'),mm=k.get('mm'),
                    make=k.get('make'),release=k.get('release'),basis=k.get('basis','Контактный повторитель требует выбора исполнения'),refs=q['refs']))
                physical[-1].update(allocation_key=key,groups=k.get('groups'),**{f:k[f] for f in ('device_mm','socket','catalogue_basis',
                    'minimum','maximum','winding_va','source_version','assumed_nominal','limits_scope') if f in k})
                coils.append(dict(id=uid,driver=n,start=coil_start,back=rail['pair'][1],supply=origin,domain=rail['domain'],invert=invert,
                  target=area,ma=k.get('ma'),mm=k.get('mm'),kind=kind,matched=bool(cat),verified=bool(k.get('verified')),timed=q.get('behavior','comb') not in ('comb','threshold')))
                if kind=='interface':drives[-1]['assigned']+=1
                buses[origin].append(coils[-1])
    if _settled is None:
        from .panel_choices import coordinate
        settled,restrictions=coordinate(allocations,m['settings'])
        if settled:
            output=assign(m,b,model,formal,_settled=settled,_plans=plans)
            output['rail_choices']=restrictions
            return output
    else:
        restrictions=[]
    owned={x['id'] for x in physical};rows=model['wire_contacts']
    from .panel_contact_facts import primary_faces
    primary_faces(m,mechanisms,rows,drives)
    ensure(all(t['owner']in owned for t in rows),'Хозяин контакта не определён')
    unique=Counter((y[0]['owner'],y[0]['group_no'])for y in switch.values())
    ensure(all(v==1 for v in unique.values()),'Двойное использование группы')
    ensure(len({x['id']for x in rows})==len(rows),'Коллизия адресов')
    conditions=[]
    for n,q in sorted(m['logic'].items()):
        if q.get('behavior','comb') in ('comb','threshold'):continue
        row=circuit[n]
        conditions.append(dict(signal=n,behavior=q['behavior'],supply=row['supply'],set_input=row['request'],reset_input=row['reset'],
             returned=row['back'],source=row['source'],trigger=row.get('trigger'),output='MEM.'+n,delay=q.get('delay_ms'),width=q.get('release_ms'),
             condition=q.get('required'),priority='отмена',release=q.get('reset'),evidence=q.get('evidence','Импульс и сброс — заданная функция'),
             functional_only=True))
    for br in drives:
        ensure(br['assigned']>0 and br['supply']!=br['return_path'],'Некорректная буферизация контакта')
    ledger=[]
    for key,items in sorted(buses.items()):
        current=round(sum(x['ma']or 0 for x in items),5);v=VOLTAGES[items[0]['domain']]
        ledger.append(dict(source=key,domain=items[0]['domain'],volt=v,bodies=len(items),known=sum(y['ma']is not None for y in items),
               ma=current,VA=round(current*v/1000.,5),unknown=sum(y['ma']is None for y in items),
               ready=lines[key]['found'],basis='Сумма для всех возбуждённых катушек. Не учитывает прочие нагрузки и пуск, группы могут быть взаимоисключающими.'))
    status=dict(assigned=len(rows),groups=len(unique),bodies=len(physical),catalogue=sum(q['matched']for q in coils),repeaters=len(coils),
        raw_contacts=len(physical)-len(coils),fanout=len(drives),memory=len(conditions),unmatched=sum(not e['matched'] for e in coils),
        unconfirmed=sum(not e['verified'] for e in coils),confirmed=sum(e['verified'] for e in coils),
        known_mm=round(sum(z.get('mm')or 0 for z in coils),2),legacy_estimate=len(formal['relays']))
    return dict(bodies=physical,switches=allocations,coils=coils,repeaters=drives,coil_power=ledger,
                rail_choices=restrictions,memories=conditions,allocation=status,input_mechanisms=mechanisms)
