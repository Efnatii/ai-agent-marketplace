"""One-dimensional footprint of uniquely assigned relay bodies.

A group used on a field device has no additional relay footprint. Body width
and the pitch of the selected socket are alternate lower bounds, not summands.
This is not a mechanical release or a thermal calculation.
"""
from collections import Counter, defaultdict
from decimal import Decimal
from .common import ensure,fields,string,number


def units(width):
    number(width,0,100000)
    mm=Decimal(str(width))*1000
    ensure(mm==mm.to_integral_value(),'Укажите размер с точностью до 0,001 мм')
    return int(mm)


def validate(q):
    ensure(q.get('use','diagnostic')=='diagnostic','Проверка мест не подтверждает конструктивное исполнение')
    ensure(type(q.get('bases',[]))is list and len(q.get('bases',[]))<=128,'Нужен перечень монтажных оснований')
    used=set()
    for spec in q.get('bases',[]):
        fields(spec,('article','socket','pitch_mm','source'))
        for name in ('article','socket','source'):string(spec[name],640)
        ensure(spec['article']not in used,'Укажите одно основание на исполнение в пределах опыта')
        used.add(spec['article'])
        ensure(units(spec['pitch_mm'])>0,'Нужна положительная ширина основания')
    if 'rails_mm'in q:
        rails=q['rails_mm']
        ensure(type(rails)is list and 0<len(rails)<=96 and all(units(x)>0 for x in rails),
               'Передайте доступную длину каждого ряда без уже занятых участков')
    if 'gap_mm'in q:
        ensure('rails_mm'in q,'Зазор задаётся вместе с длинами рядов')
        units(q['gap_mm'])


def packing(widths,rails,gap):
    """HiGHS count model. Verify every returned integer with exact lengths."""
    import numpy as np
    from scipy.optimize import milp,Bounds,LinearConstraint
    from scipy.sparse import eye,kron,vstack,csr_matrix
    if not widths:return dict(fit=None,reason='Нет известных размеров',rows=[])
    sizes=sorted(widths,reverse=True)
    total=sum(widths[s]*(s+gap)for s in sizes)
    capacity=sum(r+gap for r in rails)
    if total>capacity or max(sizes)>max(rails):
        return dict(fit=False,reason='Не хватает длины' if total>capacity else 'Деталь шире любого ряда',
                    deficit_mm=max(0,total-capacity)/1000,rows=[])
    if len(sizes)*len(rails)>16384:
        return dict(fit=None,reason='Сократите число разных типоразмеров или рядов',rows=[])
    d=len(sizes);n=len(rails)
    quantities=np.asarray([widths[s] for s in sizes],dtype=float)
    lengths=np.asarray([s+gap for s in sizes],dtype=float)
    # Store one nonnegative integer per size and rail, not every permutation
    # of electrically indistinguishable relays.
    matrix=vstack([kron(csr_matrix(np.ones((1,n))),eye(d)),kron(eye(n),csr_matrix(lengths[None,:]))],format='csc')
    low=np.r_[quantities,np.zeros(n)]
    high=np.r_[quantities,[k+gap for k in rails]]
    fit=milp(np.zeros(n*d),integrality=1,bounds=Bounds(0,np.tile(quantities,n)),
             constraints=LinearConstraint(matrix,low,high),options={'node_limit':25000})
    if fit.status==2:
        return dict(fit=False,reason='Сумма укладывается, но разбивка по рядам невозможна',rows=[])
    if fit.x is None:return dict(fit=None,reason='Поиск прерван без доказанного результата',rows=[])
    array=fit.x.reshape(n,d)
    layout=[]
    used=Counter()
    for num,(limit,vec) in enumerate(zip(rails,array),1):
        counts={s:int(round(v))for s,v in zip(sizes,vec)if round(v)}
        ensure(all(c>0 for c in counts.values()),'Отрицательное количество на рейке')
        used.update(counts)
        occupied=sum(c*s for s,c in counts.items())+max(0,sum(counts.values())-1)*gap
        ensure(occupied<=limit,'Аппараты вышли за пределы доступной длины')
        layout.append(dict(row=num,limit_mm=limit/1000,used_mm=occupied/1000,
                           free_mm=(limit-occupied)/1000,
                           pieces=[dict(mm=s/1000,count=c)for s,c in counts.items()]))
    ensure(used==widths,'Количество аппаратов после распределения изменилось')
    return dict(fit=True,reason='Известные габариты размещаются по длине',rows=layout)


def read(q,data):
    bases={s['article']:s for s in q.get('bases',[])}
    bodies={x['id']:x for x in data.get('bodies',[])}
    coils=data.get('coils',[])
    keys={c['id']for c in coils}
    ensure(len(keys)==len(coils),'Корпус повторно заявлен для размещения')
    groups=defaultdict(list)
    known,by_base=0,0
    widths=Counter()
    unknown=[]
    unconfirmed=[]
    used=set()
    for c in coils:
        part=bodies.get(c['id'],{})
        sku=part.get('article')
        base=bases.get(sku)
        raw=part.get('mm')
        pitch=units(raw) if raw is not None else 0
        if base:
            used.add(sku)
            pitch=max(pitch,units(base['pitch_mm']))
        if not c.get('verified'):unconfirmed.append(c['id'])
        if pitch:
            widths[pitch]+=1
            if base:by_base+=pitch
            else:known+=pitch
        else:unknown.append(c['id'])
        groups[sku,pitch,raw].append(c['id'])
    items=[]
    for (sku,width,raw),members in sorted(groups.items(),key=lambda p:(-len(p[1]),str(p[0]))):
        base=bases.get(sku,{})
        items.append(dict(article=sku,socket=base.get('socket'),count=len(members),pitch_mm=width/1000 if width else None,
                  device_mm=raw,total_mm=width*len(members)/1000 if width else None,
                  source=base.get('source')or bodies.get(members[0],{}).get('basis'),members=sorted(members)))
    missing=sorted(set(bases)-used)
    arrangement=None
    if q.get('rails_mm'):
        arrangement=packing(widths,[units(x)for x in q['rails_mm']],units(q.get('gap_mm',0)))
    result=dict(assigned=len(keys),known=sum(widths.values()),without_body=len(set(bodies)-keys),
        devices_mm=known/1000,assemblies_mm=by_base/1000,minimum_mm=(known+by_base)/1000,
        unknown=unknown,provisional=len(unconfirmed),unused=missing,sets=items,packing=arrangement,
        gap_mm=q.get('gap_mm'),scope='Только отдельные реле управления. Группы на других аппаратах не добавляют реле. Основания из опыта условны. Исключены силовые аппараты, короба, отвод тепла, крепёж и торцевые ограничители.')
    if arrangement and arrangement['fit']is False:return False,result
    if not keys or missing or unknown or (arrangement and arrangement['fit'] is None):return None,result
    return True,result
