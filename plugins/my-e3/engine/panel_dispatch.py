"""Dispatch and mitigation experiments. All suggestions retain immutable requirements and do not alter the selected load phases."""
from __future__ import annotations
from collections import defaultdict, Counter
from types import SimpleNamespace as NS
from itertools import product
from math import floor
import numpy as np
from scipy.optimize import brentq
from .common import digest,ensure
from .panel_electric import Power,inputs,values
from .panel_sequence import Runtime

def alternate(x,policy):
    # Independent sensitivity on source demands. No layout is ever committed by the search.
    lo=x.p.ULOW;hi=x.p.UHIGH;dim=[v for k,v in vars(policy).items()if k.startswith('S')and k[1:].isdigit()]
    assigned=[x.d[k]['phase'] for k in dim];listings=list(product(('L1','L2','L3'),repeat=len(dim)))
    positions=np.array([[('L1','L2','L3').index(t)for t in walk]for walk in listings])
    f=next(a for a in values(x.m,'duty')if a.BASE)
    z=next(j for j in values(x.m,'climate') if j.CODE==policy.BLOCK)
    a=next(j for j in x.grids if j.A and not j.B)
    pc=x.cfg_names[policy.PROFILE];st=x.cfg_names[policy.STRESS]
    limits=np.array([[q]*3+[n]for q,n in zip(x.limits,x.nlim)])
    cases=[('ЗУ 0 А · номинал',pc,0,x.u.RATED_W),('ЗУ 4 А · номинал',pc,x.u.MAX_SINGLE,x.u.RATED_W),
             ('Рабочая нагрузка',pc,x.u.MAX_SINGLE,None),('Обе розетки',st,0,None),('Розетки и ЗУ',st,x.u.MAX_SINGLE,None)]
    worst=np.zeros((len(listings),len(cases))) - 1e6
    for j,(label,profile,charge,power)in enumerate(cases):
        for t,share in product([lo,x.load('SOCK1')['kw']*1000/(x.p.V*x.p.SOCKET_A),1.,hi],[0.,1.]):
            def points(d):
                if power:d={**d,'real_w':power}
                return x.single(t,f,z,a,profile,charge,share,d)
            ref=points({})
            mat=np.broadcast_to(ref,(len(listings),*ref.shape)).copy()
            for col,id in enumerate(dim):
                mutations=np.stack([points({id:k})-ref for k in ['L1','L2','L3']])
                mat+=mutations[positions[:,col]]
            worst[:,j]=np.maximum(worst[:,j],np.max(np.linalg.norm(mat,axis=-1)-limits,axis=(1,2)))
    score=[]
    for i,cand in enumerate(listings):
        changes={x.d[kk]['tag']:dict(fixed=old,sensitivity=new) for kk,old,new in zip(dim,assigned,cand)if old!=new}
        score.append(dict(index=i,changes=changes,count=len(changes),max_excess=round(float(worst[i].max()),5),
                    violations=int((worst[i]>1.e-6).sum()),margin=np.round(-worst[i],5).tolist(),permitted=not changes))
    score.sort(key=lambda t:(t['violations'],max(t['max_excess'],0),t['count'],t['max_excess'],t['index']))
    best_by_size=[next(t for t in score if t['count']==n) for n in range(len(dim)+1)]
    return dict(alternatives=score,phase_meta=dict(labels=[x[0]for x in cases],candidates=len(listings),roles=dim,
        fit=sum(t['violations']==0 for t in score),exact_only=sum(t['permitted']for t in score),by_size=best_by_size,
        text='Диагностический перебор для одного отказа и пяти классов. Допуски проверены в четырёх точках U. Перефазировка требует изменения решения.'))
def headroom(x,p):
    f=next(d for d in values(x.m,'duty')if d.BASE);k=x.data['SEARCH_LIMIT']
    z=next(d for d in values(x.m,'climate')if d.CODE==k.BLOCK)
    single=next(s for s in x.grids if s.A and not s.B)
    load=x.cfg_names[k.PROFILE]
    rated=p.LOAD_W
    def top(w,c,eta=None):
        def cur(t,portion):
            watt=w if not eta else w*x.u.ETA_INV/eta
            return np.linalg.norm(x.single(t,f,z,single,load,c,portion,dict(real_w=watt))[4],axis=-1).max()
        return max(cur(t,b) for t,b in product([x.p.ULOW,1.,x.p.UHIGH],[0.,1.]))
    cap=x.p.I_GRID-p.RESERVE; rows=[]
    for current in [0,2.,4.,6.,12.]:
        i=top(rated,current)
        topW=brentq(lambda w:top(w,current)-cap,0.,rated*2)if top(0,current)<=cap else 0
        eta=brentq(lambda z0:top(rated,current,z0)-cap,.3,1.) if top(rated,current,1.)<=cap else None
        rows.append(dict(current=current,grid=round(float(i),6),output_w=round(float(topW),5),
              delta=round(float(topW-rated),5),eta_min=round(eta,6)if eta else None,allowed=current<=p.CAP_LOST,
              possible=bool(i<=cap and current<=p.CAP_LOST)))
    return rows
def accept_bank(x,energy,m,ctrl,p):
    # Drive generated permissive contacts using electrical margins; simulated equipment feedback is not presumed to be a real terminal.
    rows=energy['electric_limits']
    actions=[p.PERMIT1,p.PERMIT2]
    targets={k:m['logic'][k]['target']for k in actions}
    for k,target in targets.items():
        ensure(target in m['external']and m['external'][target]['expression']==k,'Адрес ЗУ не согласован с формулой')
    controls=[]
    for condition in m['scenarios'].values():
        if condition['id'].startswith('CHG_')and any(p.SENSOR in s['set']for s in condition['steps']):
            controls=[j for j in condition['steps']if p.SENSOR not in j['set']or j['set'][p.SENSOR]]
            controls=controls[:next(i+1 for i,j in enumerate(controls)if p.SENSOR in j['set'])]
            break
    ensure(controls,'Не задана начальная последовательность проверки заряда')
    def live(ind,ga,gb,link,stop):
        runtime=Runtime(m,ctrl,True)
        for ev in controls:runtime.sample(ev['t'],ev['set'])
        runtime.sample(controls[-1]['t']+10,{p.SENSOR:ind,p.BLOCK:ga,p.BLOCK2:gb,p.HEALTH:link,'REMOTE_OK':not stop})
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
    return dict(dispatch=seen,dispatch_check=checks,dispatch_permit=record)
def evaluate(m,net,c,energy):
    if 'BALANCER'not in m['measures']:return {}
    x=Power(m,net);p=x.data['BALANCER']
    alt=alternate(x,x.data['SEARCH_LIMIT'])
    res=dict(**alt,recovery=headroom(x,p))
    if m['logic']:res.update(accept_bank(x,energy,m,c,p))
    return res
