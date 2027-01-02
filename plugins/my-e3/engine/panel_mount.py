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
               'Передайте полную длину ряда. Отдельно укажите занятые участки')
    if 'rail_labels' in q:
        labels=q['rail_labels']
        ensure(type(labels)is list and labels and len(labels)==len(q.get('rails_mm',[])),
               'Для каждой длины укажите обозначение ряда')
        for label in labels:string(label,96)
        ensure(len(set(x.strip().casefold() for x in labels))==len(labels),'Дублируется обозначение ряда')
    if 'rails_source' in q:
        string(q['rails_source'],640)
        ensure('rails_mm'in q,'Источник без размеров реек')
    for key in ('occupied','hardware'):
        ensure(type(q.get(key,[]))is list and len(q.get(key,[]))<=1024,'Нужен список занятых мест')
    names=set()
    for part in q.get('hardware',[]):
        fields(part,('id','pitch_mm','count','source'))
        string(part['id'],80);string(part['source'],640)
        ensure(type(part['count'])is int and 1<=part['count']<=8192 and units(part['pitch_mm'])>0,
               'Укажите количество и шаг дополнительного оборудования')
        ensure(part['id']not in names,'Повтор дополнительного оборудования')
        names.add(part['id'])
    if 'occupied'in q:
        ensure('rails_mm'in q and q.get('rails_source'),'Укажите размеры и источник занятости рядов')
        intervals(q)
    if 'gap_mm'in q:
        ensure('rails_mm'in q,'Зазор задаётся вместе с длинами рядов')
        units(q['gap_mm'])


def intervals(q):
    """Do not combine free fragments separated by an existing device."""
    occupied=defaultdict(list)
    rails=[units(w) for w in q.get('rails_mm',[])]
    for p in q.get('occupied',[]):
        fields(p,('row','from_mm','to_mm','reason','source'))
        string(p['reason'],120);string(p['source'],640)
        row=p['row'];a=units(p['from_mm']);b=units(p['to_mm'])
        ensure(type(row)is int and 1<=row<=len(rails) and a<b<=rails[row-1],'Занятое место вне ряда')
        occupied[row].append((a,b))
    free=[]
    for number,length in enumerate(rails,1):
        start=0
        for a,b in sorted(occupied[number])+[(length,length)]:
            ensure(start<=a,'Перекрываются занятые места ряда')
            if a>start:free.append((number,start,a))
            start=b
    return free


def envelope(q,fragments,widths):
    """Report available positions even when no placement is possible."""
    labels=q.get('rail_labels')
    rows=[]
    for i,mm in enumerate(q.get('rails_mm',[]),1):
        spans=[(a,b)for row,a,b in fragments if row==i]
        free=sum(b-a for a,b in spans)
        rows.append(dict(row=i,label=labels[i-1] if labels else str(i),gross_mm=mm,
                     available_mm=free/1000,blocked_mm=(units(mm)-free)/1000,
                     free=[dict(from_mm=a/1000,to_mm=b/1000)for a,b in spans]))
    space=sum(b-a for _,a,b in fragments)
    gross=sum(units(x)for x in q['rails_mm'])
    # At most one first part with no gap per contiguous free interval.
    # This bound may be optimistic if some intervals are too short.
    gaps=max(0,sum(widths.values())-len(fragments))*units(q.get('gap_mm',0))
    need=sum(w*n for w,n in widths.items())+gaps
    return dict(rails=rows,gross_mm=gross/1000,blocked_mm=(gross-space)/1000,
                available_mm=space/1000,gap_lower_mm=gaps/1000,need_lower_mm=need/1000,
                shortage_lower_mm=max(0,need-space)/1000,
                longest_free_mm=max((b-a for _,a,b in fragments),default=0)/1000)


def fill_fragments(sizes,counts,rails,gap):
    """Look for one exact certificate using bounded subset sums.

    Prefer a balanced mix of sizes in each row. Preserve variety for later
    rows by drawing pieces in order of the fraction already consumed.
    Failure to find a witness is inconclusive and falls back to HiGHS.
    """
    from math import gcd
    unit=gcd(*(s+gap for s in sizes))
    free=[(r+gap)//unit for r in rails]
    edges=[(s+gap)//unit for s in sizes]
    volume=sum(w*n for w,n in zip(edges,counts))
    if volume>sum(free):return False
    if sum(counts)>2500 or max(free)>60000 or sum(free)*sum(counts)>120000000:return
    for order in (sorted(range(len(rails)),key=free.__getitem__),
                  sorted(range(len(rails)),key=free.__getitem__,reverse=True)):
        for offset in (0.5,0.0,1.0):
            left=counts.copy()
            slack=sum(free)-volume
            pattern=[[0]*len(sizes) for r in rails]
            for row in order:
                cap=free[row]
                if not sum(left):return pattern
                pieces=sorted(((n+offset)/count,i) for i,count in enumerate(left)
                              for n in range(min(count,cap//edges[i])))
                mask=(1<<(cap+1))-1
                possible=1
                trace=[]
                for _,i in pieces:
                    new=(possible<<edges[i])&mask&~possible
                    if not new:continue
                    trace.append((i,new))
                    possible|=new
                    if possible.bit_length()==cap+1:break
                k=possible.bit_length()-1
                slack-=cap-k
                if slack<0:break
                for i,reached in reversed(trace):
                    if (reached>>k)&1:
                        pattern[row][i]+=1
                        left[i]-=1
                        k-=edges[i]
                ensure(k==0,'Не восстановлена целочисленная раскладка')
            if not any(left):return pattern


def packing(widths,rails,gap):
    """HiGHS count model. Verify every returned integer with exact lengths."""
    import numpy as np
    from scipy.optimize import milp,Bounds,LinearConstraint
    from scipy.sparse import eye,kron,vstack,csr_matrix
    if not widths:return dict(fit=None,reason='Нет известных размеров',rows=[])
    if not rails:return dict(fit=False,reason='Нет свободной длины',rows=[])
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
    array=fill_fragments(sizes,[widths[s] for s in sizes],rails,gap)
    method='subset_sum'
    if array is False:
        return dict(fit=False,reason='Свободные остатки короче минимального шага раскладки',rows=[])
    if array is None:
        method='HiGHS'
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
    return dict(fit=True,reason='Известные габариты размещаются по длине',method=method,rows=layout)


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
            if part.get('socket') and base['socket']!=part['socket']:
                # Two incompatible mounting options cannot both certify a pitch.
                pitch=0
            else:
                pitch=max(pitch,units(base['pitch_mm']))
            used.add(sku)
        if not c.get('verified'):unconfirmed.append(c['id'])
        if pitch:
            widths[pitch]+=1
            if base or part.get('socket'):by_base+=pitch
            else:known+=pitch
        else:unknown.append(c['id'])
        groups[sku,pitch,raw].append(c['id'])
    items=[]
    for (sku,width,raw),members in sorted(groups.items(),key=lambda p:(-len(p[1]),str(p[0]))):
        base=bases.get(sku,{})
        source=bodies.get(members[0],{})
        items.append(dict(article=sku,socket=base.get('socket')or source.get('socket'),count=len(members),pitch_mm=width/1000 if width else None,
                  device_mm=source.get('device_mm',raw),total_mm=width*len(members)/1000 if width else None,
                  source=base.get('source')or source.get('catalogue_basis')or source.get('basis'),members=sorted(members)))
    missing=sorted(set(bases)-used)
    arrangement=None
    fragments=intervals(q)
    extra=0
    known_count=sum(widths.values())
    for item in q.get('hardware',[]):
        ensure(item['id']not in bodies,'Дополнительное оборудование повторяет корпус')
        width=units(item['pitch_mm'])
        widths[width]+=item['count']
        extra+=width*item['count']
    if q.get('rails_mm'):
        arrangement=packing(widths,[hi-lo for _,lo,hi in fragments],units(q.get('gap_mm',0)))
        for row,(parent,lo,hi) in zip(arrangement['rows'],fragments):
            row.update(rail=parent,from_mm=lo/1000,to_mm=hi/1000)
        arrangement.update(free_segments=len(fragments),**envelope(q,fragments,widths),
                 source=q.get('rails_source'),fit_scope='provided' if q.get('rails_source') else 'example',
                 only_known=bool(unknown),construction_approval=False)
    result=dict(assigned=len(keys),known=known_count,without_body=len(set(bodies)-keys),
        devices_mm=known/1000,assemblies_mm=by_base/1000,minimum_mm=(known+by_base)/1000,
        extras_mm=extra/1000,required_lower_mm=(known+by_base+extra)/1000,hardware=q.get('hardware',[]),
        excluded_segments=q.get('occupied',[]),construction_approval=False,dimensions_complete=not unknown and not missing,
        unknown=unknown,provisional=len(unconfirmed),unused=missing,sets=items,packing=arrangement,
        gap_mm=q.get('gap_mm'),scope='Минимум для известных шагов. Аппараты, зазоры и занятые участки учтены в заданном составе. Проверка длины не подтверждает теплоотвод и доступ для монтажа.')
    if arrangement and arrangement['fit']is False:return False,result
    if not keys or missing or unknown or (arrangement and arrangement['fit'] is None):return None,result
    return True,result
