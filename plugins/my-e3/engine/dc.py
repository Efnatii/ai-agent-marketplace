"""24 V resistive equilibrium, mV / mA / mΩ.

Check two ways: reduction of a series/parallel tree and nodal equations on
the assigned wires. A coil from an output is a load on that output. An
external binary input supplies an ideal switch from the *same* positive rail.
The feed resistance includes return. No inrush, arcing or thermal rating.
"""
from __future__ import annotations
from collections import defaultdict
import math
import numpy as np

from .continuity import closed
from .common import ensure

EPS_MV=.001
EPS_MA=.001
INF=float('inf')


def ohms(x):
    return x/1000.


def inverse(x):
    return 1./x if math.isfinite(x) else 0.


def combine(shape,active,res):
    if type(shape) is str:
        return res if active[shape] else INF
    xs=[combine(child,active,res) for child in shape[1:]]
    if shape[0]=='&':
        return sum(xs)
    total=sum(inverse(v)for v in xs)
    return 1./total if total else INF


def currents(shape,amps,active,res,out):
    if type(shape) is str:
        out[shape]=amps
        return
    if shape[0]=='&':
        for k in shape[1:]:
            currents(k,amps,active,res,out)
        return
    conduct=[inverse(combine(k,active,res)) for k in shape[1:]]
    s=sum(conduct)
    for k,c in zip(shape[1:],conduct):
        currents(k,amps*c/s if s else 0.,active,res,out)


def reduce_network(m,net,inputs,positions):
    cfg=m['supply']
    source=cfg['mv']
    active={q['id']:closed(q,positions)for q in net['contacts']}
    resistance=ohms(cfg['contact_mohm'])
    roles={k:v['load_ma']/source for k,v in m['functions'].items()}
    coil={}
    main=0.
    for key,d in net['devices'].items():
        g=m['lib'][d['code']]['ma_typ']/source
        name=d['drive']
        coil[key]=g
        if name in roles:
            roles[name]+=g
        elif inputs[name]:
            main+=g
    output_g={}
    feeds=net.get('feeds',{})
    for key in reversed(m['order']):
        tree=net['shapes'][key]
        output_g[key]=inverse(combine(tree,active,resistance)+1./roles[key])
        if key in feeds:
            roles[feeds[key]]+=output_g[key]
    g=main+sum(v for k,v in output_g.items() if k not in feeds)
    bus=source/(1.+g*ohms(cfg['feed_mohm']))
    total=g*bus
    outputs={}
    feeds_mv={}
    for k in m['order']:
        feeds_mv[k]=outputs[feeds[k]] if k in feeds else bus
        outputs[k]=feeds_mv[k]*output_g[k]/roles[k]
    coils={}
    for key,d in net['devices'].items():
        drv=d['drive']
        coils[key]=outputs.get(drv,bus if inputs.get(drv)else 0.)
    poles={}
    for n,branch in net['shapes'].items():
        currents(branch,feeds_mv[n]*output_g[n],active,resistance,poles)
    return dict(bus=bus,total=total,outputs=outputs,coils=coils,poles=poles)


def nodal(m,net,inputs,positions):
    cfg=m['supply']
    source=cfg['mv']
    edges=[('source','24V',1000./cfg['feed_mohm'])]
    for key,row in m['functions'].items():
        edges.append(('Y.'+key,'0V',row['load_ma']/source))
    drives={}
    for key,d in net['devices'].items():
        u,v=d['coil']
        if u.startswith('IN.'):
            u='24V' if inputs[u[3:]] else '0V'
        drives[key]=(u,v)
        if u!=v:
            edges.append((u,v,m['lib'][d['code']]['ma_typ']/source))
    conducting=[]
    for q in net['contacts']:
        if closed(q,positions):
            edges.append((q['left'],q['right'],1000./cfg['contact_mohm']))
            conducting.append(q)
    # Floating nodes have no reference. Omit their zero-current components.
    neighbours=defaultdict(set)
    for u,v,g in edges:
        neighbours[u].add(v)
        neighbours[v].add(u)
    reachable={'source','0V'}
    work=list(reachable)
    while work:
        q=work.pop()
        fresh=neighbours[q]-reachable
        reachable.update(fresh)
        work.extend(sorted(fresh))
    volt={'source':source,'0V':0.}
    loc={n:i for i,n in enumerate(sorted(reachable-set(volt)))}
    mat=np.zeros((len(loc),len(loc)))
    rhs=np.zeros(len(loc))
    for u,v,g in edges:
        if u not in reachable:
            continue
        for a,b in ((u,v),(v,u)):
            if a not in loc:
                continue
            i=loc[a]
            mat[i,i]+=g
            if b in loc:
                mat[i,loc[b]]-=g
            else:
                rhs[i]+=g*volt[b]
    solved=np.linalg.solve(mat,rhs)
    ensure(np.all(np.isfinite(solved)),'Не удалось определить напряжения узлов')
    volt.update({n:float(solved[i]) for n,i in loc.items()})
    poles={q['id']:0. for q in net['contacts']}
    for q in conducting:
        poles[q['id']]=abs(volt.get(q['left'],0.)-volt.get(q['right'],0.))*1000./cfg['contact_mohm']
    bus=volt['24V']
    return dict(bus=bus,total=(source-bus)*1000./cfg['feed_mohm'],
                outputs={name:volt['Y.'+name] for name in m['functions']},
                coils={k:abs(volt[u]-volt[v]) for k,(u,v) in drives.items()},poles=poles)


def interval(values):
    return [round(min(values),6),round(max(values),6)] if values else None


def evaluate(m,net,rows,steady,*,full=False):
    cfg=m['supply']
    errors=[]
    pairs=[]
    nchecked=0
    worst=0.
    def issue(row,key,actual,bound,kind):
        errors.append(dict(row=row,key=key,actual=round(actual,6),limit=bound,reason=kind,ref=cfg['ref']))
    for i,(r,state) in enumerate(zip(rows,steady,strict=True)):
        a=reduce_network(m,net,r['inputs'],state['positions'])
        b=nodal(m,net,r['inputs'],state['positions'])
        av={'rail':a['bus'],'feed':a['total']}
        bv={'rail':b['bus'],'feed':b['total']}
        for family in ('outputs','coils','poles'):
            av.update({family+'.'+k:v for k,v in a[family].items()})
            bv.update({family+'.'+k:v for k,v in b[family].items()})
        for name,v in av.items():
            err=abs(v-bv[name])
            nchecked+=1
            worst=max(worst,err)
            if err>(EPS_MA if name.startswith('poles.')or name=='feed'else EPS_MV):
                issue(i,name,bv[name],v,'balance')
        if max(a['total'],b['total'])>cfg['limit_ma']+1.e-7:
            issue(i,'feed',b['total'],cfg['limit_ma'],'overload')
        if min(a['bus'],b['bus'])<cfg['min_mv']-1.e-7:
            issue(i,'rail',b['bus'],cfg['min_mv'],'sag')
        for name,active in state['outputs'].items():
            mv=b['outputs'][name]
            if active and mv<cfg['min_mv']-1.e-7:
                issue(i,'outputs.'+name,mv,cfg['min_mv'],'sag')
            if not active and mv>EPS_MV:
                issue(i,'outputs.'+name,mv,0,'backfeed')
        for key,d in net['devices'].items():
            card=m['lib'][d['code']]
            u=b['coils'][key]
            supplied=state.get('energized',state['positions'])[key]
            if supplied and not card['umin']*1000-1.e-6 <=u<=card['umax']*1000+1.e-6:
                issue(i,'coils.'+key,u,[card['umin']*1000,card['umax']*1000],'coil_voltage')
            if not supplied and u>EPS_MV:
                issue(i,'coils.'+key,u,0,'coil_backfeed')
        for q in net['contacts']:
            ma=b['poles'][q['id']]
            card=m['lib'][net['devices'][q['relay']]['code']]
            if ma>EPS_MA and b['outputs'][q['owner']]+1.e-7<card.get('min_signal_mv',0):
                issue(i,'outputs.'+q['owner'],b['outputs'][q['owner']],card['min_signal_mv'],'contact_voltage')
            if ma>EPS_MA and not card['lower_ma']-1.e-7<=ma<=card['upper_ma']+1.e-7:
                issue(i,'poles.'+q['id'],ma,[card['lower_ma'],card['upper_ma']],'contact_current')
        pairs.append((av,bv))
    limits=[]
    for key in pairs[0][0]:
        scale='мА' if key=='feed' or key.startswith('poles.')else 'мВ'
        cols=[[v[x][key] for v in pairs] for x in (0,1)]
        active=[x for x in cols[1] if x>EPS_MA]
        fail=[k for k in errors if k['key']==key]
        limits.append(dict(key=key,units=scale,calculated=interval(cols[0]),observed=interval(cols[1]),
                           active=interval(active),worst_row=cols[1].index(max(cols[1])),
                           active_low_row=cols[1].index(min(active))if active else None,
                           issues=len(fail),example=fail[0]if fail else None))
    # Row measurements can be reconstructed without displaying rounded limits as bounds.
    records=[{k:round(v,6)for k,v in pair[1].items()}for pair in pairs]
    return dict(ok=not errors,violations=len(errors),issues=errors if full else errors[:64],points=nchecked,
                matrix=limits,readings=records,peak_error=round(worst,9),
                reference=cfg['ref'],scope='Установившийся DC. Номинальные сопротивления, без пускового броска.')
