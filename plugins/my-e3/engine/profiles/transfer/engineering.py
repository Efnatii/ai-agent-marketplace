"""Independent dimensional checks. Separate a bound from an actual manufacturer's guarantee."""
from __future__ import annotations
from itertools import product
from collections import defaultdict, Counter
from math import floor,ceil,sqrt
import numpy as np
from ...common import digest,ensure
from .energy import Power
from ...panel_electric import inputs,values
from ...panel_flow import propagate
from ...panel_power import live_network,linked
from ...panel_sequence import Runtime

def autonomy(x,seen):
    u=x.u;cc=x.data['UPS_LIMIT'];e=x.e
    volts=u.CELL_N*u.CELL_V
    dc=u.RATED_W/u.ETA_T/u.ETA_INV
    nominal=dc/volts/u.CAB_ETA
    worst=dc/u.RUN_V
    eta=u.AH_FACTOR*u.TEMP_FACTOR
    kva=u.RATED_W/.8/u.ETA_T
    it=volts-cc.LOSS_U-u.CUTOFF_V
    reserve=dict(U=volts,current=nominal,worst=worst,Pdc=dc,margin=it,minimum_bus=u.CUTOFF_V+cc.LOSS_U,kva=kva/1000.,module=u.MOD_VA/1000.,
      volt_loss_max=volts-u.CUTOFF_V,raw_margin=u.MOD_VA-kva,watts=u.RATED_W,minutes=u.MIN_SEC/60,
      discharge_15=74.4*eta,discharge_30=50.6*eta,watts_30=95.6*u.CELL_N*eta*u.ETA_T*u.ETA_INV*u.CAB_ETA,
      fits=worst<=50.6*eta and it>=0 and kva<=u.MOD_VA and u.MIN_SEC<=1800,source='Условная характеристика HZB2-50 при 1,85 В на элемент. Используются факторы состояния и температуры. Внешняя АКБ требует подтверждения.')
    rows=[]
    for grids,n,remaining,minutes,loss,hold,portion in product((1,2),(1,2),(1.,.95,.9,.8),(10,30),(1.,1.15,1.25),(0.,2.,4.,6.,8.),(0.,.25,.5,1.)):
        after=u.AH*remaining-worst*minutes/60/n
        req=max(0,u.AH*u.TARGET-after)*loss
        per=min(u.I_UNIT,(u.MAX_SINGLE if grids==1 else u.MAX_NORMAL)/n)
        offer=per*(hold+portion*(u.RECOVER_H-hold))
        ending=min(u.AH*remaining,after+offer/loss)
        rows.append(dict(grids=grids,units=n,capacity=remaining,minutes=minutes,factor=loss,high_h=hold,tail=portion,amps=per,
                need=round(req/u.RECOVER_H,6),provided=round(offer/u.RECOVER_H,6),after=round(after,5),ending=round(ending,5),
                target=u.AH*u.TARGET,passed=ending>=u.AH*u.TARGET-1e-8))
    _,_,_,power=x.buffer()
    stop=seen.get('consumption',[])
    st=[s for s in stop if not s['grid_a']and not s['grid_b']and s['allow']]
    peak=max((sum(s['ma'].get(k,0.)for k in seen.get('reserve_rails',['VEP'])) for s in st),default=None)
    all_max=seen.get('reserve_peak',max((r['maximum_ma']for r in seen.get('observed_power',[])if r['source']=='VEP'),default=None))
    ep=[]
    def calc(lbl,w,basis):
        for fraction in (1.,.95,.9,.85,.8,.75,.70,.60):
            need=w*e.REFERENCE_S/1000
            cap=e.CAP_J*fraction/1000
            ep.append(dict(model=lbl,usable=fraction,w=round(w,6),kj=round(need,6),capacity=cap,margin=round(cap-need,6),
                seconds=round(1000*cap/w,4),min_fraction=round(need*1000/e.CAP_J,7),passed=cap>=need,basis=basis))
    calc('baseline',power,'Проверка принятой верхней оценки в исходной конфигурации')
    for lbl,load in [('Резерв',peak),('Общий пик',all_max)]:
        if load is None:continue
        real=power+(load-e.AUX_COILS*e.COIL_MA)*e.V/1000/e.ETA
        calc(lbl,real,'Оценка при удержании наблюдённой нагрузки весь интервал. Заменена нагрузка повторителей. Возможен консервативный повтор учёта встроенных выходов.')
    reserve.update(recharge_worst=round(max(v['need']for v in rows if v['capacity']==1 and v['factor']==1.15 and v['minutes']==30),5),
         reference_j=power*e.REFERENCE_S,measured_operating=all_max,measured_backup=peak,
         reserve_ma=(e.CAP_J/e.REFERENCE_S-power)*1000*e.ETA/e.V+e.AUX_COILS*e.COIL_MA,backup_states=len(st))
    return dict(battery=reserve,recharge=rows,cap_limits=ep)

def return_induction(m):
    # For any opposite pair of edge-latched requests with reciprocal inhibition,
    # check closure of the invariant over all orderings, including a held button.
    import z3
    from ...panel_control import parse,body,query
    from ... import formula as F,formal
    from itertools import combinations
    pairs=[]
    held={k:q for k,q in m['logic'].items()if q.get('behavior')=='hold'and q.get('reset')and not q.get('release_ms')}
    for a,b in combinations(sorted(held),2):
        qa,qb=held[a],held[b]
        if not (qa['expr']in F.names(parse(qb['reset']))and qb['expr']in F.names(parse(qa['reset']))):continue
        keys=sorted(F.names(body(a,qa))|F.names(body(b,qb)))
        env={k:z3.Bool(k)for k in keys}
        left,right=z3.Bools('lastLeft lastRight')
        env.update(lastLeft=left,lastRight=right)
        def new(old,q,s,reset=True):
            raw=formal.expr(parse(q['expr']),env)
            held=z3.Bool('held_'+s)
            env['held_'+s]=held
            fresh=z3.And(z3.Not(held),raw)
            if 'required'in q:fresh=z3.And(fresh,formal.expr(parse(q['required']),env))
            permitted=env[q['supply']]if q.get('supply')else z3.BoolVal(True)
            allow=z3.Not(formal.expr(parse(q['reset']),env)) if reset else z3.BoolVal(True)
            return z3.And(permitted,allow,z3.Or(old,fresh))
        la,lb=new(left,qa,a),new(right,qb,b)
        safe,ex=query(z3.And(z3.Not(z3.And(left,right)),la,lb),env)
        mutants,neg=query(z3.And(left,z3.Not(right),new(left,qa,a,False),lb),env)
        tests=[]
        for x,y in [(la,lb),(lb,la)]:
            p,_=query(z3.And(z3.Not(left),z3.Not(right),x,z3.Not(y)),env)
            tests.append(p)
        pairs.append(dict(id=a+'/'+b,left=a,right=b,checks=tests,base='При пуске оба запроса сняты',proof=safe,example=ex,mutant=mutants,
             witness=neg,passed=safe=='unsat'and mutants=='sat'and tests==['sat','sat']))
    return pairs

def tolerances(m,x,b=None):
    from ...panel_condition import bindings,assess
    selected=bindings(m,b) if b is not None else {}
    v=x.data['AC_ENVELOPE'];ups=x.data['UPS_LIMIT'];inst=x.data['METER_RANGE']
    cases=[];supply=[]
    for src,volts,lo,hi,duration in [('Нормальный выход ИБП',ups.V,1-ups.U_TOL,1+ups.U_TOL,None),
          ('Прямой обход · длительно',v.CONTROL,v.LO,v.HI,None),('Прямой обход · переход',v.CONTROL,v.SHORT_LO,v.SHORT_HI,v.LENGTH),
          ('После стабилизации · номинал',v.CONTROL,1.,1.,None),('IT · номинал',v.SECONDARY,1.,1.,None)]:
        for i,k in sorted(m['resources'].items()):
            if k['category']not in ('shunt','drive','fast','selector'):continue
            if (src=='IT · номинал')!=(k['category']=='fast'):continue
            if src.startswith('После')and k['category']!='drive':continue
            if src.startswith('Норм') and k['category']=='selector':continue
            limits=k.get('limits',{})
            low=limits.get('low_v');high=limits.get('high_v')
            minimum=round(volts*lo,5);maximum=round(volts*hi,5)
            ok=(minimum>=low and maximum<=high)if low is not None and high is not None else None
            note='Только проверка номинала'if lo==hi else 'Без стабилизации, при прямом питании'
            cases.append(dict(id=i,title=k['title'],source=src,lo=minimum,hi=maximum,catalog_min=low,catalog_max=high,ms=duration,
                 passes_range=ok,basis=note,source_document=k['source'],need_stabilizer=bool(ok is False and k['category']=='drive')))
            freq=([ups.F*(1-ups.F_TOL),ups.F*(1+ups.F_TOL)] if src.startswith('Норм') else
                  [v.F*v.TRANS_MIN,v.F*v.TRANS_MAX] if duration else [v.F*v.FMIN,v.F*v.FMAX])
            assess(cases[-1],selected.get(i),[round(hz,6)for hz in freq])
    for name,l,h,dur in [('Длительно',v.LO,v.HI,None),('Переход',v.SHORT_LO,v.SHORT_HI,v.LENGTH)]:
        vmin=round(v.CONTROL*l,3);vmax=round(v.CONTROL*h,3)
        fmin=v.F*(v.TRANS_MIN if dur else v.FMIN);fmax=v.F*(v.TRANS_MAX if dur else v.FMAX)
        supply.append(dict(source=name,line=[v.PRIMARY*l,v.PRIMARY*h],phase=[vmin,vmax],hz=[fmin,fmax],ms=dur,
             range_v=[inst.MIN,inst.MAX],range_f=[inst.F_MIN,inst.F_MAX],u_pass=vmin>=inst.MIN and vmax<=inst.MAX,
             f_pass=fmin>=inst.F_MIN and fmax<=inst.F_MAX,thd=v.THD,frequency_delay=inst.F_MS,window=v.TRANS_MS,
             timing_only=(inst.F_MS>v.TRANS_MS if dur else None)))
    pulses=[]
    limit=x.data['SAFETY_PULSE'].LIMIT
    command=x.data['SAFETY_PULSE'].CHG
    for series in ([max(0,limit-1)],[limit],[limit+1],[command],[.7*limit,.7*limit],
                   [.5*limit,.5*limit,.25*limit],[.5*limit,limit+1]):
        # A discontinuity ends a physical command. No summing of fragments.
        t=0;ed=[]
        for span in series:
            ed.extend([(t,1),(t+span,0)]);t+=span+1
        start=None;qualifies=False
        for now,state in ed:
            if state:start=now
            elif start is not None:
                if now-start>limit:qualifies=True
                start=None
        pulses.append(dict(pattern=series,total=sum(series),longest=max(series),limit=limit,qualifies=qualifies,
            mutant_sum=sum(series)>limit,passed=bool(qualifies==(max(series)>limit))))
    return dict(voltage_limits=cases,ac_boundaries=supply,pulse_boundary=pulses)

def safety(m,b,x,seen):
    h=x.data['INRUSH'];i=x.data['INSULATE'];r=x.data['METER_RANGE'];line=x.p
    tags={d['service']:d for d in b['devices']if d['kind']=='breaker'and d['role']=='CB'}
    cb={v['label']:v for v in tags.values()}
    wires=[d for d in b['arcs']if d['kind']=='protective']
    g=live_network(b)
    cases=[]
    for y in wires:
        cases.append(dict(id=y['id'],from_pin=y['left'],to_pin=y['right'],passed=y['gate'] is None and linked(g,'PE',y['left'])and linked(g,'PE',y['right'])))
    neutrals=sorted({w[k]for w in b['arcs']for k in ('left','right')if w[k].endswith('.N')})
    earth_bad=[a for a in neutrals if linked(g,'PE',a)]
    local=[]
    for k,q in sorted(tags.items()):
        d=x.d[k];need=d.get('rcd');need=need if need!='NONE'else None
        actual=[w for w in b['devices'] if w['kind']=='rcd'and w['service']==k]
        sensed=actual[0]['id'] if len(actual)==1 else q['id']
        sensor=next((v for v in b['devices'] if v['kind']=='rcd_sensor' and v['service']==k),None)
        local.append(dict(id=k,label=q['label'],area=d['zone'],phase=d['phase'],rating=q['amps'],limit=q.get('trip',q['amps']),poles=q['poles'],
          need=need,integral=need if not actual else None,distinct=[a['id']for a in actual],candidate=q.get('candidate'),
          passed=(not need and not sensor and not actual) or bool(need and sensor and len(actual)<=1 and
              sensor['source']==sensed and sensor['rcd']==need and sensor['integrated']==(not actual))))
    # In/Ir separation and short-time/instantaneous setting comparisons cannot prove selectivity.
    pairs=[]
    for idx,upstream,downstream in [('I',line.A_IN,line.TIE),('II',line.B_IN,line.TIE),('Связь',line.TIE,line.SERVICE),('II напрямую',line.B_IN,line.SERVICE)]:
        a=tags[upstream];z=tags[downstream]
        av=a.get('trip',a['amps']);zv=z.get('trip',z['amps'])
        pairs.append(dict(route=idx,upstream=a['label'],downstream=z['label'],i_up=av,i_down=zv,delta=av-zv,ratio=round(av/zv,3),
            long_time_reserve=av>zv,time_delta=round(h.A_TSD-h.C_TSD,4)if downstream==line.TIE else None,
            threshold_delta=h.A_ISD-h.C_ISD if downstream==line.TIE else None,instantaneous_delta=h.A_II-h.C_II if downstream==line.TIE else None,
            accepted=False,reason='Фактические кривые, допуски и токи КЗ у обоих концов не подтверждены.'if av>zv else'Одинаковая токовая граница. Селективность по уставкам не установлена.'))
    cab=[]
    for title,v in [('40 °C',h.E40_A),('45 °C',h.E45_A),('Группа · 40 °C',h.BUNDLE40_A)]:
        cab.append(dict(title=title,ampacity=v,thermal=round(v-h.BASE_A,3),load=round(v-line.I_GRID,3),section_ok=v>=h.BASE_A,input_ok=v>=line.I_GRID))
    short=dict(thermal_ka=h.IK_1_S,required_ka=line.FAULT_KA,seconds=line.FAULT_S,
          sizing=getattr(h,'IK_FOR',None),max_seconds=round((h.IK_1_S/line.FAULT_KA)**2,7),limit_exceeded=h.IK_1_S<line.FAULT_KA*sqrt(line.FAULT_S),criterion='Адиабатическая оценка при заданном токе за 1 с. Проверьте сечение и полный пропускаемый интеграл.')
    isolated=[]
    for key,volts,bound in [('IT',i.AC_IT,i.LIMIT_IT),('REPAIR',i.T1_V,i.LIMIT_T1)]:
        source=[d['start']for d in b['actions']if d['kind']=='conversion'and d['end']=='BUS.'+key]
        pe=any(linked(g,'PE','BUS.'+key+'.'+k)for k in ('L','N'))
        isolated.append(dict(area=key,voltage=volts,limit=bound,converters=source,ground=pe,passed=bool(source)and not pe))
    ct=dict(primary=r.CT_P,secondary=r.CT_S,ratio=r.CT_P/r.CT_S,reserve_va=r.CT_VA-r.METER_VA,max_loop_ohm=(r.CT_VA-r.METER_VA)/r.CT_S**2,
              scale_a=r.PA,scale_v=r.PV,residual_limit=r.RESIDUAL,actual_wiring=False)
    return dict(earth=cases,pe_issues=earth_bad,protections=local,grading=pairs,cables=cab,short_limit=short,insulated=isolated,ct_budget=ct)

def evaluate_constraints(m,b,seen):
    if 'loading'not in seen or not {'AC_LINE','AC_ENVELOPE','UPS_LIMIT','SAFETY_PULSE','INRUSH','METER_RANGE','INSULATE'}<=m['measures'].keys():return {}
    if not {'LIMIT','CHG'}<=m['measures']['SAFETY_PULSE']['values'].keys():return {}
    x=Power(m,b)
    return {**autonomy(x,seen),**tolerances(m,x,b),**safety(m,b,x,seen),'induction':return_induction(m)}
