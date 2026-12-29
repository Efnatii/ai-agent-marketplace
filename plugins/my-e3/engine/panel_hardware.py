"""Pack physical contacts, account for voltage domains, common coils and incomplete catalogue evidence."""
from __future__ import annotations
from collections import Counter,defaultdict
from functools import lru_cache
from itertools import product
from .common import digest,ensure
from . import library
from .panel_rules import VOLTAGES
from .panel_control import alloc_stock

def inventory(opts,m):
    stock={item['code']:item for item in alloc_stock()}
    for p in library.DEFAULTS:
        if p['family']!='auxiliary'and p['code']not in ('G6','P1','P2','P4'):continue
        stock[p['code']]=dict(code=p['code'],article=p['article'],voltage=24,groups=p['groups'],coil=p['coil'],
            mm=p['mm'],ma=p['ma_typ'],make=p['operate_typ_ms'],release=p['release_typ_ms'],basis=p['link'],
            minimum=p['umin'],maximum=p['umax'],family=p['family'])
    for r in m['resources'].values():
        if r['category']!='ac_contact':continue
        val=r.get('limits',{})
        base=next((x for x in stock.values()if x['article'].startswith(val['model']+'.8.') and len(x['groups'])==val['groups']),None)
        if base:
            stock={k:x for k,x in stock.items()if x['article']!=r['article']}
            stock[r['id']]=dict(base,code=r['id'],article=r['article'],minimum=val['low_v'],maximum=val['high_v'],
                make=val.get('make_ms',base.get('make')),release=val.get('release_ms',base.get('release')),coil=base.get('coil')or ['A1','A2'],
                voltage=val['rated'],ma=1000*val['current'],basis=r['source'])
    stock={k:q for k,q in stock.items()if not opts.get('catalog')or k in opts['catalog']}
    return stock

def planner(stock,policy):
    @lru_cache(None)
    def plans(volts,no,nc,co):
        options=[]
        for code,c in sorted(stock.items()):
            if (volts in (220,240) and c['voltage']!=240)or(volts in (12,24) and c['voltage']!=volts)or volts not in(12,24,220,240):continue
            if not c.get('minimum',0)<=volts<=c.get('maximum',10000):continue
            modes=Counter('co' if a and b else 'no'if b else 'nc' for _,a,b in c['groups'])
            def qty():
                for x in range(1,max(no+nc+co,1)+1):
                    flexible=modes['co']*x-co
                    if flexible>=max(no-x*modes['no'],0)+max(nc-x*modes['nc'],0):return x
            count=qty()
            if not count:continue
            mm=count*c['mm']if c['mm']else None
            # Nominal group fit only. Actual loads/contact life are evaluated separately.
            scores={'count':count,'power':round(c['ma']*count,3),'width':mm or 1e5,'cost':0,
                'delay':c.get('make')or 1e5,'verified':int(not c.get('groups')),'isolation':0}
            if volts==24 and c.get('family')=='auxiliary' and c['make']>20 and 'timing'in policy['passes']:continue
            sort=[scores[t] for t in policy['objectives']]+[scores['power'],scores['width'],code]
            options.append(dict(code=code,count=count,mm=mm,ma=scores['power'],rank=sort))
        return sorted(options,key=lambda o:o['rank'])
    return plans
def mix24(stock,plans,no,nc,co):
    # Dynamic programming on remaining isolated groups, using one body at each step.
    from itertools import combinations_with_replacement
    pool={k:stock[k] for k in sorted({v['code']for v in plans})}
    if not pool:return []
    sizes={}
    for k,p in pool.items():
        kinds=Counter('co' if a and b else 'no'if b else 'nc' for _,a,b in p['groups'])
        sizes[k]=tuple(kinds[z]for z in ('no','nc','co'))
    @lru_cache(None)
    def visit(a,b,c):
        result=[]
        if not(a or b or c):return (0.,0,0.,())
        for k,(aa,bb,rr)in sizes.items():
            # changeover sinks have priority, the remaining changeover poles can serve either polarity
            ar=max(a-aa,0);br=max(b-bb,0);cr=max(c-rr,0);spare=max(rr-c,0)
            for j in range(min(ar,spare)+1):
                q=(ar-j,max(0,br-(spare-j)),cr)
                if q==(a,b,c):continue
                sub=visit(*q)
                if sub is None:continue
                result.append((round(sub[0]+pool[k]['ma'],6),sub[1]+1,sub[2]+(pool[k]['mm']or 1000),tuple(sorted(sub[3]+(k,)))))
        return min(result)if result else None
    opt=visit(no,nc,co)
    return list(opt[3])if opt else []

def assign(m,b,model,formal):
    stock=inventory(m['settings'],m);plans=planner(stock,m['settings'])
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
    def native_stop(n,q,items):
        # One NO and three NC. One NC feeds the release directly; one NC supervises the command chain.
        z=n[-1]
        ordered=sorted(items,key=lambda u:((u['load']!='YV_'+z),(not u['load'].startswith('M')),(u['kind']!='nc'),u['pack']))
        native=[]
        for kind,slots in [('nc',2),('no',1)]:
            candidates=[u for u in ordered if u['kind']==kind]
            native.extend(candidates[:slots])
        uid=make_row(n,native,q,'button')
        physical[-1].update(capacity=4,basis='Четыре группы 1 НО + 3 НЗ. 1 НЗ резервируется для повторителя. При разрыве отпадание.')
        return [v for v in items if v not in native],uid
    for n,uses in sorted(inputsets.items()):
        q=lookups[n];origin,kind=branch(n,q)
        raw=n in m['inputs'];owned=None;pending=[];invert=False
        if n.startswith('STOP_')and n[-1]in 'ABC' and len(n)==6 and q.get('kind')=='button':
            uses,owned=native_stop(n,q,uses);invert=True
        if not uses:continue
        # A single use, e.g. a feedback changeover, is assigned directly. A transfer tree shares one common pole.
        if raw and kind not in ('supervision',) and len(uses)==1 and not owned:
            make_row(n,uses,q,q['kind']);continue
        if not origin:
            make_row(n,uses,q,'boundary');continue
        isolation=defaultdict(list)
        for leg in uses:
            group=leg['supply']
            if 'isolate'not in m['settings']['passes']:group=supplyclass(leg)
            isolation[group].append(leg)
        pickup=None
        for area,legs in sorted(isolation.items()):
            # A contact outside the consuming domain has to be genuinely isolated. Keep dry terminals passive.
            if kind=='interface' and not owned and (area=='DRY' or len(legs)==1):
                make_row(n,legs,q,'passive');continue
            if kind=='interface'and not owned and area in lines:origin=area
            rail=lines[origin];v=VOLTAGES[rail['domain']]
            if kind=='interface':
                if pickup is None or not owned:
                    identifier=owned or 'IN.'+n+'.'+area
                    pickup='PICK.'+identifier
                    drives.append(dict(id=identifier,signal=n,origin=origin,supply=rail['pair'][0],return_path=rail['pair'][1],
                        gate='nc'if invert else 'no',active=not invert,after=pickup,mode='Контакт развязан по питанию потребителя. Число физических групп проверить.',
                        assigned=0,groups=1,confirmed=False))
                    if owned:
                        btn=next(d for d in physical if d['id']==owned);btn['assigned']+=1
                        btn['pins'].append(identifier+'.IN')
            swap={'nc':'no','no':'nc','co':'co'}
            def polarity(u):return swap[u['kind']]if invert else u['kind']
            kinds=Counter(polarity(u)for u in legs)
            opts=plans(v,kinds['no'],kinds['nc'],kinds['co'])
            if v==24 and 'eco'in m['settings']['passes'] and 'power' in m['settings']['objectives']:
                opts=sorted(opts,key=lambda o:(o['count'],o['ma'],o['rank']))
            candidate=opts[0]if opts else None
            cat=stock[candidate['code']]if candidate else None
            nbody=candidate['count']if candidate else 1
            names=[candidate['code']]*nbody if candidate else []
            method='single'
            if v==24 and 'eco'in m['settings']['passes']and rail['source']=='EPO'and opts:
                mixed=mix24(stock,opts,kinds['no'],kinds['nc'],kinds['co'])
                if mixed:
                    old=sum(stock[c]['ma']for c in names)
                    new=sum(stock[c]['ma']for c in mixed)
                    if new+1e-5<old or (new<=old and len(mixed)<len(names)):
                        method='mixed';names=mixed;nbody=len(names)
            key=n+'@'+area
            allocations.append(dict(signal=n,supply=origin,target=area,kind=kind,required=dict(kinds),number=len(legs),options=opts,
                chosen='+'.join(names) if method=='mixed'else cat['code']if cat else None,assortment=names,copies=nbody,method=method,
                saving_ma=round(candidate['ma']-sum(stock[c]['ma']for c in names),3)if method=='mixed'else 0.,
                reason='Минимум тока по совместимым группам резервируемой шины.'if method=='mixed'else'По полюсам, числу и напряжению. Мощность и режим работы требуют проверки.'if cat else 'Нет подходящей карточки. Оставлена функция.'))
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
                coil_start=rail['pair'][0]if kind=='supervision'else pickup if kind=='interface'else circuit[n]['request'] if q['behavior']=='comb'else 'MEM.'+n
                k=cat or {}
                physical.append(dict(id=uid,driver=n,source=q['title'],supply=origin,domain=rail['domain'],category=kind,group=area,article=k.get('article'),candidate=k.get('code'),
                    coil=k.get('coil'),pins=pins,assigned=len(chosen),capacity=len(k['groups'])if cat else None,ma=k.get('ma'),mm=k.get('mm'),
                    make=k.get('make'),release=k.get('release'),basis=k.get('basis','Контактный повторитель требует выбора исполнения'),refs=q['refs']))
                coils.append(dict(id=uid,driver=n,start=coil_start,back=rail['pair'][1],supply=origin,domain=rail['domain'],invert=invert,
                    target=area,ma=k.get('ma'),mm=k.get('mm'),kind=kind,matched=bool(cat),timed=q.get('behavior','comb')!='comb'))
                if kind=='interface':drives[-1]['assigned']+=1
                buses[origin].append(coils[-1])
    owned={x['id'] for x in physical};rows=model['wire_contacts']
    ensure(all(t['owner']in owned for t in rows),'Хозяин контакта не определён')
    unique=Counter((y[0]['owner'],y[0]['group_no'])for y in switch.values())
    ensure(all(v==1 for v in unique.values()),'Двойное использование группы')
    ensure(len({x['id']for x in rows})==len(rows),'Коллизия адресов')
    conditions=[]
    for n,q in sorted(m['logic'].items()):
        if q['behavior']=='comb':continue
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
        raw_contacts=len(physical)-len(coils),fanout=len(drives),memory=len(conditions),unconfirmed=len([e for e in coils if not e['matched']]),
        known_mm=round(sum(z.get('mm')or 0 for z in coils),2),legacy_estimate=len(formal['relays']))
    return dict(bodies=physical,switches=allocations,coils=coils,repeaters=drives,coil_power=ledger,memories=conditions,allocation=status)
