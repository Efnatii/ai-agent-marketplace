"""Dispatch and mitigation experiments. All suggestions retain immutable requirements and do not alter the selected load phases."""
from __future__ import annotations
from collections import defaultdict, Counter
from types import SimpleNamespace as NS
from itertools import product
from math import floor
import numpy as np
from scipy.optimize import brentq
from ...common import digest,ensure
from .energy import Power
from ...panel_electric import inputs,values
from ...panel_sequence import Runtime

def alternate(x,policy):
    """Sensitivity only. The search must never silently replace fixed assignments."""
    from ...panel_acload import indices,decode
    lo=x.p.ULOW;hi=x.p.UHIGH
    dim=[getattr(policy,k) for k in sorted((q for q in vars(policy)if q.startswith('S')and q[1:].isdigit()),
                                         key=lambda n:int(n[1:]))]
    ensure(len(set(dim))==len(dim)and all(i in x.d and x.d[i]['phase'] in ('L1','L2','L3')for i in dim),
           'Для чувствительности нужны разные однофазные нагрузки')
    fixed=[x.d[k]['phase'] for k in dim]
    pins=('L1','L2','L3')
    size=3**len(dim);initial=0
    for k in fixed:initial=initial*3+pins.index(k)
    seed=x.m['settings']['seed']
    ix=indices([3]*len(dim),min(x.m['settings'].get('balance_budget',4096),100000),seed)
    if initial not in ix:ix[-1]=initial
    positions=np.array([decode(i,[3]*len(dim))for i in ix],dtype=int)
    f,z,a,pc,branch=x.reference()
    st=x.cfg_names[policy.STRESS]
    limits=np.array([[q]*3+[n]for q,n in zip(x.limits,x.nlim)])
    cases=[('ЗУ 0 А · номинал',pc,0,x.u.RATED_W),('ЗУ {:g} А · номинал'.format(x.u.MAX_SINGLE),pc,x.u.MAX_SINGLE,x.u.RATED_W),
             ('Рабочая нагрузка',pc,x.u.MAX_SINGLE,None),('Обе розетки',st,0,None),('Розетки и ЗУ',st,x.u.MAX_SINGLE,None)]
    worst=np.full((len(ix),len(cases)),-np.inf)
    where={}
    for start in range(0,len(ix),2048):
        partial=positions[start:start+2048]
        for j,(label,profile,charge,power)in enumerate(cases):
            def sample(t):
                def points(d):
                    if power is not None:d={**d,'real_w':power}
                    return np.stack([x.single(t,f,z,a,profile,charge,share,d)for share in (0.,1.)])
                ref=points({})
                mat=np.broadcast_to(ref,(len(partial),*ref.shape)).copy()
                for col,key in enumerate(dim):
                    mutations=np.stack([points({key:k})-ref for k in pins])
                    mat+=mutations[partial[:,col]]
                return mat
            amps,at,_=x.envelopes(lo,hi,[],sample=sample)
            excess=amps-limits
            worst[start:start+len(partial),j]=np.max(excess,axis=(1,2,3))
            for part in range(len(partial)):
                n=start+part
                if n in where and worst[n,j]<=where[n]['excess']:continue
                p=np.unravel_index(excess[part].argmax(),excess[part].shape)
                where[n]=dict(excess=float(worst[n,j]),case=label,share=int(p[0]),
                              service=x.refs[p[1]],pole=x.cnames[p[2]],amp=round(float(amps[part][p]),6),
                              limit=float(limits[p[1],p[2]]),voltage_ratio=round(float(at[part][p]),8))
    score=[]
    for i,order in enumerate(ix):
        changes={x.d[kk].get('tag',kk):dict(fixed=old,sensitivity=pins[new])
            for kk,old,new in zip(dim,fixed,positions[i])if old!=pins[new]}
        first=where[i];first['excess']=round(first['excess'],7)
        score.append(dict(index=order,changes=changes,count=len(changes),max_excess=round(float(worst[i].max()),5),
                    violations=int((worst[i]>1.e-6).sum()),margin=np.round(-worst[i],5).tolist(),
                    permitted=not changes,worst=first))
    score.sort(key=lambda t:(t['violations'],max(t['max_excess'],0),t['count'],t['max_excess'],t['index']))
    best_by_size=[next(t for t in score if t['count']==n) for n in sorted({t['count']for t in score})]
    return dict(alternatives=score,phase_meta=dict(labels=[v[0]for v in cases],candidates=len(ix),roles=dim,
        total=str(size),enumerated=size==len(ix),initial=initial,source=x.refs[branch],seed=seed,
        fit=sum(t['violations']==0 for t in score),exact_only=sum(t['permitted']for t in score),by_size=best_by_size,
        text='Диагностика для одного отказа и пяти классов. Проверены интервал U и крайние доли источников. '
             'Изменение фазы требует отдельного решения.'))
def headroom(x,p):
    """Bound the working supply, independently of other branch constraints."""
    f,z,single,load,index=x.reference()
    rated=p.LOAD_W
    def top(w,c,eta=None):
        watt=w if eta is None else w*x.u.ETA_INV/eta
        def sample(t):
            return np.stack([x.single(t,f,z,single,load,c,share,dict(real_w=watt))[index]for share in (0.,1.)])
        a,at,_=x.envelopes(x.p.ULOW,x.p.UHIGH,[],sample=sample)
        i=np.unravel_index(a.argmax(),a.shape)
        return float(a[i]),x.cnames[i[1]],float(at[i]),int(i[0])
    cap=x.p.I_GRID-p.RESERVE
    ensure(rated>0 and cap>0 and 0<x.u.ETA_INV<=1,'Проверьте мощность ИБП, резерв и КПД')
    rows=[]
    for current in sorted({0.,p.CAP_LOST,p.CAP_MAIN,p.CAP_ONE,p.CAP_LOST/2,*[2*r.ONE for r in x.rate]}):
        i,pole,ratio,share=top(rated,current)
        root=None
        if top(0,current)[0]<=cap:
            # The upper bound alone consumes at least the whole single-phase allowance.
            high=max(rated,cap*x.p.UHIGH*x.p.V*x.u.ETA_INV*x.u.ETA_T*1.05)
            if top(high,current)[0]>=cap:
                root=float(brentq(lambda w:top(w,current)[0]-cap,0.,high,xtol=1e-4))
        eta=rated*x.u.ETA_INV/root if root and root>0 else None
        rows.append(dict(current=current,grid=round(i,6),output_w=round(root,5)if root is not None else None,
              delta=round(root-rated,5)if root is not None else None,eta_min=round(eta,6)if eta and eta<=1 else None,
              allowed=current<=p.CAP_LOST,possible=bool(i<=cap and current<=p.CAP_LOST),
              profile=load.id,mode=z.id,grid_id=single.id,source=x.refs[index],limit=cap,pole=pole,
              rated=rated,voltage_ratio=round(ratio,9),share=share,scope='Только ток действующего источника'))
    return rows
def link_requests(energy,commands):
    """Compare the actual sum requested with an exact point of the same envelope.

    This model draws both charging loads at one AC port with a common efficiency.
    A missing point cannot be replaced by the nearest row or by the command cap.
    """
    samples=defaultdict(list)
    mains={x['family'] for x in energy['loading']if x['base']}
    working=set()
    for i,row in enumerate(energy['electrical']):
        key=(row['family'],row['mode'],row['area'],row['profile'])
        if row['family'] in mains and not row.get('spare',False):
            working.add(key)
        samples[key+(2*row['unit'],)].append((i,row))
    count=fail=unknown=0
    cases=set()
    unresolved=[]
    for j,q in enumerate(commands):
        key=(q['family'],q['mode'],q['grid'],q['profile'])
        active=key in working
        points=samples.get(key+(sum(q['request']),),[])
        index,row=points[0] if len(points)==1 else (None,None)
        result=bool(row['passed'] and row['allowed']) if row is not None else None
        q.update(command_ok=q['passed'],working=active,point=index,power_ok=result,
                 combined_ok=False if not q['passed'] else result)
        if row is not None:
            q.update(delta_a=row['delta'],limiting=row['line'],pole=row['pole'])
        if active:
            count+=1
            if result is None:
                unknown+=1
                if len(unresolved)<10:unresolved.append(j)
            if result is False:
                fail+=1
                cases.add(index)
    return dict(working=count,missing=unknown,unresolved=unresolved,failed_commands=fail,
                failed_points=len(cases),point_indices=sorted(cases),
                scope='Основной состав без резерва. Совпадение с рассчитанной суммой заданий двух ЗУ на общем вводе. Приём команды оборудованием не проверен.')


def preparation(m,p):
    """Use the declared start sequence or a unique legacy prefix including every preceding event."""
    specific=getattr(p,'START_SCENARIO',None)
    stop_ok=getattr(p,'STOP_OK','REMOTE_OK')
    shift=getattr(p,'STEP_MS',10)
    ensure(type(shift)is int and 1<=shift<=10**7,'Укажите целое STEP_MS в миллисекундах')
    ports=(p.SENSOR,p.BLOCK,p.BLOCK2,p.HEALTH,stop_ok)
    ensure(len(set(ports))==len(ports) and set(ports)<=m['inputs'].keys(),
           'Проверьте отдельные входы разрешений заряда и STOP_OK')
    starts={}
    for key,condition in m['scenarios'].items():
        if (key!=specific if specific is not None else not key.startswith('CHG_')):continue
        events=condition['steps']
        first=next((j for j,s in enumerate(events) if s['set'].get(p.SENSOR) is True),None)
        if first is not None:starts[key]=events[:first+1]
    ensure(starts,'Не задана начальная последовательность заряда с активным сигналом SENSOR. Проверьте START_SCENARIO')
    ensure(len({digest(s)for s in starts.values()})==1,'Расходятся начальные состояния заряда. Выберите START_SCENARIO')
    return starts[min(starts)],dict(scenarios=sorted(starts),stop_ok=stop_ok,step_ms=shift)


def accept_bank(x,energy,m,ctrl,p):
    # Drive generated permissive contacts using electrical margins; simulated equipment feedback is not presumed to be a real terminal.
    rows=energy['electric_limits']
    actions=[p.PERMIT1,p.PERMIT2]
    targets={k:m['logic'][k]['target']for k in actions}
    for k,target in targets.items():
        ensure(target in m['external']and m['external'][target]['expression']==k,'Адрес ЗУ не согласован с формулой')
    controls,setup=preparation(m,p)
    def live(ind,ga,gb,link,stop):
        runtime=Runtime(m,ctrl,True)
        for ev in controls:runtime.sample(ev['t'],ev['set'])
        runtime.sample(controls[-1]['t']+setup['step_ms'],{
           p.SENSOR:ind,p.BLOCK:ga,p.BLOCK2:gb,p.HEALTH:link,setup['stop_ok']:not stop})
        return tuple(runtime.context[k]for k in actions)+(runtime.context[p.CUT],)
    table={key:live(*key)for key in product([False,True],repeat=5)}
    record=[]
    for key,out in sorted(table.items()):
        h,a,b,c,s=key
        ref=h and c and not s
        expect=(ref and a,ref and b,not ref)
        record.append(dict(headroom=h,first=a,second=b,comm=c,stop=s,actual=list(out),expected=list(expect),passed=expect==out))
    seen=[];blocked=Counter()
    for ep in rows:
        mode=next(x0 for x0 in x.grids if ep['grid']==x0.label)
        available=ep['total']if ep['safe']else 0.
        cap=min(available,p.CAP_LOST if mode.TRANSFER else p.CAP_MAIN)
        ensure(cap>=0 and cap<=2*p.CAP_ONE,'Ограничение ЗУ')
        for a,b in product([False,True],repeat=2):
            c1,c2,zero=table[cap>0,a,b,True,False]
            q=min(p.CAP_ONE,cap/max(1,c1+c2))
            command=[q*int(c1),q*int(c2)]
            good=sum(command)<=cap and (not zero or sum(command)==0) and (a or command[0]==0) and (b or command[1]==0)
            if not ep['safe']:blocked[ep['family']]+=1
            seen.append(dict(grid=ep['grid'],profile=ep['load'],mode=ep['mode'],family=ep['family'],permit=[a,b],
                        cap=cap,request=command,allowed=ep['safe'],passed=bool(good)))
    # Aggregate matrix rows still give unambiguous addresses for every operating state.
    checks=dict(states=len(seen),failed=sum(not q['passed']for q in seen),over_limit_without_charge={k:v//4 for k,v in blocked.items()},
         signature=digest(seen),samples=seen[::max(1,len(seen)//40)],proof='Сумма по общей границе. Недостоверные данные блокируют заряд. Поддержка уставки внешним изделием открыта.')
    checks['power']=link_requests(energy,seen)
    checks['power']['start']=setup
    return dict(dispatch=seen,dispatch_check=checks,dispatch_permit=record)
def evaluate(m,net,c,energy):
    if 'BALANCER'not in m['measures']:return {}
    x=Power(m,net);p=x.data['BALANCER']
    alt=alternate(x,x.data['SEARCH_LIMIT'])
    res=dict(**alt,recovery=headroom(x,p))
    if m['logic']:res.update(accept_bank(x,energy,m,c,p))
    return res
