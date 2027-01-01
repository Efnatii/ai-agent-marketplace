"""Sensitivity of two independent outlets using the same RMS model as the joint run."""
from itertools import product

import numpy as np
from scipy.optimize import brentq

from ...common import ensure
from ...panel_electric import values


def outlet_limits(x, baseline):
    """Return a checked range of demands, without changing the selected design.

    At fixed voltage the current vector is affine in each load until its power
    cap. Norms are convex. The vertices of the demand and supply-share box
    therefore suffice. Voltage extrema are handled by the envelope solver,
    including the separate constant-current breakpoints for both loads.
    """
    cfg=x.data['SEARCH_LIMIT']
    line=x.p
    duty=next(f for f in values(x.m,'duty') if f.BASE)
    climate=next(q for q in values(x.m,'climate') if q.CODE==cfg.BLOCK)
    supply=next(q for q in x.grids if q.A and not q.B)
    stress=x.cfg_names[cfg.STRESS]
    ensure(stress.SOCKET and not stress.SPARE,'Требуется нагрузка розеток без резервных линий')
    labels=['SOCK1','SOCK2']
    items=[x.load(k) for k in labels]
    nominal=[min(float(d['amps']),float(line.SOCKET_A)) for d in items]
    limits=np.array([[a,a,a,n] for a,n in zip(x.limits,x.nlim)],dtype=float)
    bound=(line.ULOW,line.UHIGH)
    def point(left,right,charge,check=False):
        demand=[left,right]
        critical=[1000*d['kw']/(line.V*amp*d['factor'])
                  for d,amp in zip(items,demand) if amp>0]
        def sample(t):
            extra={'outlet_caps':dict(zip(labels,demand))}
            return np.stack([x.single(t,duty,climate,supply,stress,charge,s,extra)
                             for s in (0.,1.)])
        rms,at,_=x.envelopes(*bound,None,sample=sample,pivots=critical)
        actual=rms.max(axis=0)
        idx=np.unravel_index(np.argmax(rms-limits),rms.shape)
        j,k,pole=map(int,idx)
        u=float(at[idx])
        current=float(rms[idx])
        witness=float(np.linalg.norm(sample(u)[idx]))
        ensure(abs(witness-current)<1.e-5,'Расчётная точка не воспроизведена')
        checked=0
        if check:
            for t in sorted(set(np.linspace(*bound,121))|{u}):
                seen=np.linalg.norm(sample(t),axis=-1)
                ensure(np.all(seen<=rms+1.e-5),'Непойманный максимум тока')
                checked+=1
        return dict(outlets=demand,charge=charge,current=round(current,6),limit=float(limits[k,pole]),
                    tie=round(float(actual[2].max()),6),tie_pole=x.cnames[int(actual[2].argmax())],
                    grid=round(float(actual[4].max()),6),device=x.refs[k],pole=x.cnames[pole],voltage=round(u*line.V,5),
                    fraction=j,margin=float(limits[k,pole])-current,checks=checked)
    rows=[]
    for c in sorted({0.,float(x.u.MAX_SINGLE)}):
        for first,second in product([0.,nominal[0]],[0.,nominal[1]]):
            item=point(first,second,c,True)
            item['margin']=round(item['margin'],6)
            item['fits']=item['margin']>=0.
            rows.append(item)
    reference=[q for q in baseline if q['family']==duty.label and q['area']==supply.label
               and q['profile']==cfg.STRESS and q['mode']==cfg.BLOCK and q['unit']==0]
    ensure(len(reference)==1,'Нет однозначного базового режима нагрузки')
    both=next(q for q in rows if q['outlets']==nominal and q['charge']==0)
    ensure(abs(reference[0]['delta']-both['margin'])<1.e-4 and
           abs(reference[0]['peak'][2]-both['tie'])<1.e-4,'Расхождение базового режима двух розеток')
    ranges=[]
    for index in (0,1):
        def envelope(t):
            trial=list(nominal)
            trial[index]=float(t)
            return min(point(l,r,0.)['margin'] for l,r in product((0.,trial[0]),(0.,trial[1])))
        low=envelope(0.)
        high=envelope(nominal[index])
        edge=None
        if low>=0.:
            edge=nominal[index] if high>=0. else brentq(envelope,0.,nominal[index],xtol=1.e-7)
        below=None if edge is None else envelope(max(0.,edge-.01))
        above=None if edge is None or edge>=nominal[index] else envelope(min(nominal[index],edge+.01))
        ensure(below is None or below>=-1.e-5,'Нет допустимого режима ниже границы')
        ensure(above is None or above<0.,'Не подтверждено превышение за границей')
        ranges.append(dict(varied=items[index]['tag'],other=items[1-index]['tag'],
                           other_max=nominal[1-index],maximum=None if edge is None else round(edge,6),
                           below=below,above=above))
    return dict(mode=cfg.BLOCK,grid=supply.label,profile=stress.label,family=duty.label,
                tags=[q['tag'] for q in items],nominal=nominal,rows=rows,ranges=ranges,
                refs=list(dict.fromkeys(k for q in items for k in q['refs'])),
                baseline_match=True,computed_only=True,
                note='Чувствительность при выбранном режиме. Предел нагрузки не является уставкой, командой отключения или изменением схемы.')
