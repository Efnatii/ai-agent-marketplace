"""Joint terminal assignment and lexicographic selection with SciPy / HiGHS.

Each physical group has one common pole. At most one throw can serve a demand.
Every relay has a single, named drive signal even if it supplies several outputs.
"""
from __future__ import annotations
from collections import defaultdict,Counter
import math

import numpy as np
from scipy.optimize import Bounds,LinearConstraint,milp
from scipy.sparse import coo_matrix

from .common import digest,ensure


class Binary:
    def __init__(self):
        self.size=0
        self.row=[]
        self.col=[]
        self.data=[]
        self.lo=[]
        self.hi=[]

    def var(self):
        self.size+=1
        return self.size-1

    def constraint(self,weights,low=-np.inf,high=np.inf):
        for j,v in weights.items():
            if v:
                self.row.append(len(self.lo))
                self.col.append(j)
                self.data.append(v)
        self.lo.append(low)
        self.hi.append(high)

    def solve(self,weights):
        mat=coo_matrix((self.data,(self.row,self.col)),shape=(len(self.lo),self.size)).tocsc()
        obj=np.zeros(self.size,dtype=float)
        for j,v in weights.items():
            obj[j]=v
        answer=milp(obj,integrality=np.ones(self.size,dtype=np.uint8),bounds=Bounds(0,1),
                    constraints=LinearConstraint(mat,self.lo,self.hi),
                    options={'time_limit':5.,'mip_rel_gap':0.0,'node_limit':30000})
        if answer.status!=0:
            return None,'infeasible' if answer.status==2 else 'unknown'
        x=np.rint(answer.x).astype(int)
        ensure(np.all((x==0)|(x==1)) and np.all(mat@x>=np.array(self.lo)-1.e-7)
               and np.all(mat@x<=np.array(self.hi)+1.e-7),'Получено недопустимое округление целочисленного решения')
        value=int(sum(v*x[j] for j,v in weights.items()))
        self.constraint(weights,value,value)
        return x,value


def card_candidates(m,drive,goals):
    opts=m['options']
    codes=set(opts['catalog'])
    if drive in opts['products']:
        codes.intersection_update(opts['products'][drive])
    for d in m['hardware']:
        if d['signal']==drive:
            codes={k for k in codes if m['lib'][k]['family'] in d['families']}
    if drive in opts['families']:
        codes={k for k in codes if m['lib'][k]['family'] in opts['families'][drive]}
    return [k for k in sorted(codes)
            if m['lib'][k]['umin']<=24<=m['lib'][k]['umax'] and
            ('price' not in goals or 'price' in m['lib'][k])]


def mechanism_limits(m,wire):
    """Separate repeated drives in each protected output's actual upstream cone.

    Follow both shared supplies and coils driven by earlier outputs. Never infer
    a requirement for other, unrelated consumers of the same binary input.
    """
    parents=defaultdict(set)
    for name,source in wire.get('feeds',{}).items():
        parents[name].add(source)
    for pole in wire['contacts']:
        if pole['drive'] in m['functions']:
            parents[pole['owner']].add(pole['drive'])
    rules=[]
    for guard in m.get('guards',()):
        if guard['fault']!='mechanism':
            continue
        pending=[guard['output']]
        upstream=set()
        while pending:
            name=pending.pop()
            if name not in upstream:
                upstream.add(name)
                pending.extend(parents[name]-upstream)
        ids=sorted(p['id'] for p in wire['contacts']
                   if p['owner'] in upstream and p['drive']==guard['input'])
        rules.append(dict(ref=guard['ref'],drive=guard['input'],output=guard['output'],contacts=ids))
    return rules


def full_separation(m,separate):
    """A user- or hardware-imposed restriction always applies to the entire signal."""
    return (set(separate)|set(m['options'].get('separate',()))|
            {a['signal'] for a in m['hardware'] if a['separate']})


def resource_input(m,wire,plan,omit=()):
    """The solver depends on required contacts and resources, not delay settings."""
    cp=m['options']
    relevant=sorted({c['drive'] for c in wire['contacts']})
    parts={s:card_candidates(m,s,plan['goals']) for s in relevant}
    return dict(wire=wire,goals=plan['goals'],separate=sorted(full_separation(m,plan['separate'])&set(relevant)),
                mechanism_limits=mechanism_limits(m,wire),
                per=cp['max_per_signal'],codes=parts,
                width_mm=min(m['supply']['width_mm'],cp['width_mm']),
                cards={k:{f:v for f,v in m['lib'][k].items()if f in
                    ('mm','groups','ma_typ','price','functions','contact','coil','upper_ma','lower_ma')}
                    for k in sorted(set().union(*parts.values()))},omit=list(omit))


def allocate(config):
    blocked=lambda why,**kw:dict(ok=False,cause=why,**kw)
    wire=config['wire']
    cards=config['cards']
    sep=set(config['separate'])
    grouped=defaultdict(list)
    for demand in wire['contacts']:
        grouped[demand['drive']].append(demand)
    s=Binary()
    choice={}
    usage={}
    assignments=defaultdict(list)
    capacity=defaultdict(list)
    goals={k:{} for k in ['housings','width','coil_ma','price','stable']}
    slot_ids=defaultdict(list)
    for drive,requests in sorted(grouped.items()):
        codes=config['codes'][drive]
        if not codes:
            return blocked('no_equipment',drive=drive,
                           note='Нет разрешённой карточки для выбранных функций и критериев. Проверьте в том числе наличие цены.')
        top=min(config['per'],len(requests))
        if drive in sep and len(requests)>top:
            return blocked('separation_limit',drive=drive,needed=len(requests),available=top)
        protected={tuple(rule['contacts']) for rule in config.get('mechanism_limits',())
                   if rule['drive']==drive and len(rule['contacts'])>1}
        for refs in sorted(protected):
            if len(refs)>top:
                return blocked('separation_limit',drive=drive,needed=len(refs),available=top,
                               protected=list(refs))
        for slot in range(top):
            ids=[]
            for number,code in enumerate(codes):
                card=cards[code]
                x=s.var()
                choice[drive,slot,code]=x
                ids.append(x)
                goals['housings'][x]=1
                goals['width'][x]=round(10*card['mm'])
                goals['price'][x]=card.get('price',0)
                goals['coil_ma'][x]=round(1000000*card['ma_typ'])
                goals['stable'][x]=(number+1)*(top-slot)
                occupied={}
                for group,pins in enumerate(card['groups']):
                    for req in requests:
                        t=2 if req['kind']=='no' else 1
                        if code not in config.get('pool_by_contact',{}).get(req['id'],codes):
                            continue
                        if pins[t] is None or req['role'] not in card['functions']:
                            continue
                        y=s.var()
                        usage[y]=(req['id'],drive,slot,code,group,pins[0],pins[t])
                        assignments[req['id']].append(y)
                        occupied[y]=1
                        capacity[x,group].append(y)
                        # A tie-break within a fixed configuration. Never changes a higher goal.
                        goals['stable'][y]=(group+1)*(len(requests)-requests.index(req))
                s.constraint({**occupied,x:-1},low=0)
                if drive in sep:
                    s.constraint({**occupied,x:-1},high=0)
                else:
                    for refs in sorted(protected):
                        same={y:1 for y in occupied if usage[y][0] in refs}
                        if same:
                            s.constraint({**same,x:-1},high=0)
                if s.size>30000:
                    return blocked('size_limit',drive=drive)
            s.constraint({j:1 for j in ids},high=1)
            if slot:
                prev=slot_ids[drive][-1]
                # Sort active slots by code, all empty slots at the end.
                for prefix in range(1,len(ids)+1):
                    row={q:1 for q in ids[:prefix]}
                    row.update({q:-1 for q in prev[:prefix]})
                    s.constraint(row,high=0)
            slot_ids[drive].append(ids)
    for req in wire['contacts']:
        candidates=assignments[req['id']]
        if not candidates:
            return blocked('no_pole',drive=req['drive'],pin_request=req['id'],contact=req['kind'],role=req['role'])
        s.constraint({col:1 for col in candidates},1,1)
    for (part,_),ys in capacity.items():
        s.constraint({**{j:1 for j in ys},part:-1},high=0)
    s.constraint(goals['width'],high=math.floor(10*config['width_mm']+1e-8))
    for old in config['omit']:
        previous={choice[tuple(slot)] for slot in old if tuple(slot) in choice}
        if len(previous)==len(old):
            s.constraint({j:1 if j in previous else -1 for j in choice.values()},high=len(previous)-1)
    scores={}
    for goal in [*[k for k in config['goals'] if k in goals],'stable']:
        x,value=s.solve(goals[goal])
        if x is None:
            return blocked(value,objective=goal,variables=s.size,width_mm=config['width_mm'],
                           previous=len(config['omit']))
        scores[goal]=value
    slots=sorted([p for p,j in choice.items()if x[j]])
    code_map={p:f'K.{p[0]}.{p[1]+1}' for p in slots}
    devices={}
    for key,ref in code_map.items():
        drive,idx,code=key
        coil=['Y.'+drive if drive in wire['shapes']else 'IN.'+drive,'0V']
        devices[ref]=dict(id=ref,code=code,drive=drive,slot=idx+1,coil=coil,
                          pins=cards[code]['coil'],uses=[])
    mapped={}
    for j,job in usage.items():
        if not x[j]:
            continue
        n,d,i,c,g,p,q=job
        ref=code_map[d,i,c]
        mapped[n]=dict(relay=ref,group=g,pins=[p,q])
        devices[ref]['uses'].append(n)
    contacts=[dict(req,**mapped[req['id']]) for req in wire['contacts']]
    active=[cards[c]for _,_,c in slots]
    price=sum(c['price'] for c in active)if all('price'in c for c in active) else None
    metrics=dict(housings=len(slots),contacts=len(contacts),width=round(sum(c['mm']for c in active),1),
                 coil_ma=round(sum(c['ma_typ']for c in active),6),price=price)
    net=dict(contacts=contacts,devices=devices,shapes=wire['shapes'],feeds=wire.get('feeds',{}))
    return dict(ok=True,net=net,metrics=metrics,slots=[list(s)for s in slots],
                solver='HiGHS',objectives=config['goals'],scores=scores,
                variables=s.size,constraints=len(s.lo),schema=digest(net))


def audit(net,m,separate=()):
    """Read back contact group number, physical common and its selected throw."""
    separate=full_separation(m,separate)
    for out,src in net.get('feeds',{}).items():
        ensure(out in m['order'] and src in m['order'] and m['order'].index(src)<m['order'].index(out),
               'Некорректная общая ветвь')
        ensure(any(q['owner']==out and q['left']=='Y.'+src for q in net['contacts']),
               'Не подтверждено питание общей ветви')
    claims=set()
    graph={}
    allocated=defaultdict(set)
    for link in net['contacts']:
        ensure(link['id'] not in graph,'Повтор контактного ID')
        graph[link['id']]=link
        device=net['devices'][link['relay']]
        card=m['lib'][device['code']]
        group=link['group']
        ensure(type(group)is int and 0<=group<len(card['groups']),'У аппарата нет такой группы')
        row=card['groups'][group]
        ensure(link['pins']==[row[0],row[2 if link['kind']=='no' else 1]] and all(link['pins']),
               'Контакт не соответствует фактическим выводам')
        ensure((link['relay'],row[0]) not in claims,'Повтор общего полюса '+link['relay']+'.'+row[0])
        claims.add((link['relay'],row[0]))
        ensure(device['drive']==link['drive'] and link['role'] in card['functions']
               and m['functions'][link['owner']]['role']==link['role'],'Несовпадение функциональной роли')
        ensure(device['code'] in card_candidates(m,link['drive'],[]),'Запрещённый тип аппарата')
        owner=link['owner']
        supply=net.get('feeds',{}).get(owner)
        src='Y.'+supply if supply else '24V'
        ensure((link['left']==src or link['left'].startswith('N.'+owner+'.')) and
               (link['right']=='Y.'+owner or link['right'].startswith('N.'+owner+'.')),
               'Цепь подключена к посторонней ветви')
        ensure(link['left']!=link['right'],'Выводы замкнуты перемычкой')
        allocated[link['relay']].add(link['id'])
    for ref,dev in net['devices'].items():
        ensure(dev['id']==ref and allocated[ref] and sorted(dev['uses'])==sorted(allocated[ref]),'Состав групп не совпал')
        drive=dev['drive']
        feed='Y.'+drive if drive in m['functions']else 'IN.'+drive
        ensure(dev['coil']==[feed,'0V'],'Потеря источника или возврата '+ref)
        if drive in separate:
            ensure(len(allocated[ref])==1,'Общий механизм в независимых каналах')
    protected=mechanism_limits(m,net)
    for rule in protected:
        refs=rule['contacts']
        devices=[graph[contact]['relay'] for contact in refs]
        ensure(len(set(devices))==len(refs),
               'Общий механизм в защищённой цепи '+rule['ref']+' → '+rule['output'])
        rule['relays']=devices
    count=Counter(d['drive']for d in net['devices'].values())
    ensure(all(q<=m['options']['max_per_signal']for q in count.values()),'Превышен лимит аппаратов')
    width=sum(m['lib'][d['code']]['mm']for d in net['devices'].values())
    ensure(width<=min(m['options']['width_mm'],m['supply']['width_mm'])+1.e-7,'Превышено место')
    return dict(checked=len(claims),devices=len(count) and len(net['devices']),independent=sorted(separate),
                protected=protected,
                shared=[k for k,d in net['devices'].items()if len({graph[q]['owner'] for q in d['uses']})>1])
