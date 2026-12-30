"""Independent reachability on generated multi-conductor arcs, with isolated converters and external AC boundaries."""
from __future__ import annotations
from itertools import product
from collections import defaultdict
import networkx as nx
from .common import ensure
from .panel_power import live_network,linked,bar,domain,poles,AC,LP,DC

def propagate(b,cmd=None,grids=('A','B'),mode='line',store=False,forced=None,*,disabled=(),observe=None):
    """Outputs do not energize their converter inputs. DC OR is direction-sensitive."""
    g=live_network(b,cmd,forced)
    marks=defaultdict(set);active=set()
    def excite(pin,code):
        if pin not in g:g.add_node(pin)
        for k in {pin}|nx.descendants(g,pin):marks[k].add(code)
    inputs={p['zone']:tuple(x.rsplit('.',1)[1]for x in p['conductors'])for p in b['ports']if p['kind']=='entry'}
    for z in grids:
        for pin in inputs.get(z,()):excite('GRID.'+z+'.'+pin,z+':'+pin)
    def live(v):
        if not v or not all(marks.get(pin)for pin in v):return False
        return all(not marks[x].intersection(marks[y])for j,x in enumerate(v)for y in v[:j])
    if store:
        for v in b['actions']:
            if v['kind']=='source' and v['start'] not in disabled:
                for i,y in enumerate(v['output']):excite(y,'HOLD:'+str(i))
    if mode=='battery' or (mode in ('line','static','service') and live(poles('EXT.FEED',LP))):
        for i,y in enumerate(poles('EXT.RETURN',LP)):excite(y,'EXTERNAL:'+LP[i])
    still=[x for x in b['actions']if x['kind']=='conversion' and x['start'] not in disabled]
    for _ in range(len(still)+1):
        newly=[v for v in still if live(v['input'])]
        if not newly:break
        for v in newly:
            still.remove(v);active.add(v['start'])
            for i,y in enumerate(v['output']):excite(y,v['start']+':'+str(i))
    rails={zone:live(poles(bar(zone),cond)) for zone,cond in [('A',AC),('B',AC),('U',LP),('IT',LP),('REPAIR',LP),
           ('CONTROL',DC),('COMM',DC),('AUX',DC),('WATCH',LP),('IND',LP),('RELAY',LP),('DRIVES',LP),('EPO',DC)]}
    for zone,rail,conductors in [('WORK','MODE.U',DC),('START','MODE.B',DC),('RETURN','RETURN.SELECTED',LP)]:
        rails[zone]=live(poles(rail,conductors))
    for zone,conductors in inputs.items():rails[zone]=live(poles(bar(zone),conductors))
    ports={t['id']:live(t['conductors'])for t in b['ports']if t['kind']!='protective'}
    # A lost phase must never stand for complete absence of voltage.
    dead={t['id']:not any(marks.get(pin)for pin in t['conductors'])for t in b['ports']if t['kind']!='protective'}
    for t in b['ports']:
        if t['kind']=='drive' and t['id'].endswith('.ACT'):rails['BYPASS_ACT']=ports[t['id']]
    accepted={pin for x in b.get('banks',())for pin in poles(bar(x['bus']),DC)}
    fault=sorted(n for n,v in marks.items() if n.startswith('BUS.')and len(v)>1 and not n.startswith('BUS.EPO.') and n not in accepted)
    state=dict(rails=rails,ports=ports,dead=dead,external_in=live(poles('EXT.FEED',LP)),external_out=live(poles('EXT.RETURN',LP)),
        active=sorted(active),multiple=fault,any_line=bool(marks.get(bar('U')+'.L')),any_return=bool(marks.get(bar('U')+'.N')))
    if observe is not None:
        state['observed']={k:live(pair) for k,pair in observe.items()}
    return state,g
def audit(model,b):
    duties=model['duties'];duty=list(duties.values())
    if not b['devices']:return dict(paths=[],feeders=[],cuts=[],sources=[],paths_open=[],summary={})
    bykind=defaultdict(list)
    for a in duty:bykind[a['class']].append(a)
    def single(k):
        a=bykind[k];ensure(len(a)==1,'Служба '+k);return a[0]['id']
    def targets(name):return {d['zone']:d['id']for d in bykind[name]}
    entry=targets('entry');tie=single('tie') if bykind['tie'] else None
    paths=[];cuts=[];feeders=[];sources=[];missing=[]
    p0,g=propagate(b)
    ports={x['id']:x for x in b['ports']}
    def get_path(graph,origin,dest):
        if not linked(graph,origin,dest):return []
        nodes=nx.shortest_path(graph,origin,dest)
        return [sorted(graph.get_edge_data(a,c))[0]for a,c in zip(nodes,nodes[1:])]
    for k,j in ports.items():
        owner=duties[j['service']]
        if j['kind']=='protective':
            ps=get_path(g,'PE',j['conductors'][0])
            paths.append(dict(id=k,origin='PE',goal=j['conductors'][0],role=j['kind'],sequence=ps,passed=bool(ps)))
            continue
        if j['kind'] in ('entry','external_return','dc_bank'):continue
        pinset=j['conductors']
        if j['kind']=='spare':g1=live_network(b,{owner['id']+'_CB':True})
        else:g1=g
        # The alternative case is only a trace; the spare remains disconnected by default.
        origins=[p for x in b['ports']if x['kind']=='entry'for p in x['conductors']]+list(poles('EXT.RETURN',LP))
        for t in b['actions']:
            if t['kind']=='conversion':origins+=t['output']
        for k0,goal in enumerate(pinset):
            reachable=[s for s in origins if linked(g1,s,goal)]
            route=get_path(g1,reachable[0],goal) if len(reachable)==1 else []
            ok=len(reachable)==1
            if goal in reachable and len(reachable)==1:
                route=[v['start']for v in b['actions']if v['kind']=='conversion'and goal in v['output']]
            paths.append(dict(id=k,origin=' / '.join(reachable),goal=goal,role=j['kind'],sequence=route,passed=ok))
            if not ok:missing.append(k+' '+goal)
    for q in duty:
        code=q['id']
        if q['class']not in ('feeder','spare','bus_meter','residual','test_light','meter','watch'):continue
        active=live_network(b,{code+'_CB':True})
        trip=live_network(b,{code+'_CB':False})
        if q['class']=='test_light':
            x=next(v for v in b['actions']if v['service']==code and v['kind']=='conversion')
            dst=x['input']
            sec,normal=propagate(b,{code+'_CB':False})
            galvanic=not any(linked(active,s,t)for s in dst for t in x['output'])
            isol=galvanic and not sec['rails']['REPAIR']and p0['rails']['REPAIR']
        else:
            dst=ports[code]['conductors'];isol=True
        wanted=domain(q)[:len(dst)];origin=poles(bar(q['zone']),wanted)
        paths_ok=all(linked(active,s,t) for s,t in zip(origin,dst))
        not_short=not any(linked(active,s,t)for s in origin for t in dst if s!=origin[dst.index(t)])
        # A three-pole measuring breaker interrupts all three live conductors; the voltage reference remains.
        n=q.get('poles',len(dst))
        opens=all(linked(trip,s,t)==(j>=n) for j,(s,t)in enumerate(zip(origin,dst)))
        if n<len(dst):ensure(wanted[n:]==('N',),'Непроверенный рабочий проводник')
        feeds_zero=not p0['ports'].get(code,False) if q['class']=='spare'else True
        exclusive=not any(linked(active,pin,'PE')for pin in dst)
        row=dict(service=code,phase=q['phase'],source=q['zone'],output=dst,tag=q.get('tag',code),rcd=q.get('rcd','—'),
            closes=paths_ok,breaks=opens,galvanic=isol,no_short=not_short,separate_PE=exclusive,default=feeds_zero)
        row['passed']=all((paths_ok,opens,isol,not_short,exclusive,feeds_zero))
        feeders.append(row)
    if tie:
        for a,z,grid in product((True,False),(True,False),('normal','backup','off')):
            cond={entry['A']+'_CB':a,entry['B']+'_CB':z,tie+'_CB':grid!='off',tie+'_FAST':grid=='backup'}
            f,g=propagate(b,cond)
            parallel=a and z and grid=='backup'
            ok=f['rails']['A']==bool(a or z and grid=='backup') and f['rails']['B']==bool(z or a and grid=='backup')
            sources.append(dict(type='dual',inputA=a,inputB=z,mode=grid,sectionA=f['rails']['A'],sectionB=f['rails']['B'],
              parallel=parallel,detected=bool(f['multiple']),passed=ok and parallel==bool(f['multiple'])))
    else:
        for active in product((False,True),repeat=len(entry)):
            present=dict(zip(sorted(entry),active))
            allowed=tuple(z for z in present if present[z])
            f,g=propagate(b,grids=allowed)
            actual={z:f['rails'][z]for z in present}
            sources.append(dict(type='independent',expected=present,actual=actual,passed=actual==present))
    ensure(bool(bykind['ups_in'])==bool(bykind['ups_out']),'Внешний канал должен иметь подачу и возврат')
    if not bykind['ups_in']:
        return dict(paths=paths,feeders=feeders,cuts=cuts,sources=sources,paths_open=missing,
                    summary=CounterSimple(cuts,sources,feeders,paths))
    up,down=single('ups_in'),single('ups_out')
    ia=up+'_SELECT';ob=down+'_SELECT';ch=down+'_CB';p=down+'_MAIN';s=down+'_RESERVE'
    for left,right in product(('I','0','II'),repeat=2):
        permit=left==right and left!='0'
        for mode in ('line','battery','static','service','off'):
            for mains in (True,False):
                grid=('A','B') if mains else ()
                q={ia:left,ob:right}
                raw,network=propagate(b,q,grid,mode)
                could_return=mode=='battery'or (mains and left=='I' and mode in ('line','static','service'))
                delivery=bool(right=='I' and could_return or left==right=='II'and mains)
                energy=raw['rails']['U']
                actual,blocked=propagate(b,{**q,p:permit,s:permit,ch:permit},grid,mode)
                back=any(linked(network,'EXT.RETURN.'+x,'EXT.FEED.'+k)for x in LP for k in LP)
                sources.append(dict(type='selector',left=left,right=right,source=mode,grid=mains,permit=permit,
                  upstream=delivery,voltage=energy,controlled=actual['rails']['U'],backfeed=back,
                  passed=delivery==energy and actual['rails']['U']==bool(delivery and permit) and not back))
    # Counterfactuals of all three interrupting devices. Distinguish the path and the external UPS response.
    for path,mode,left,mains in [('Сеть','line','I',True),('АКБ','battery','I',False),('Статический','static','I',True),('Сервисный внутри ИБП','service','I',True),('Ремонтный','off','II',True)]:
        cmd={ia:left,ob:left}
        grids=('A','B') if mains else ()
        first,_=propagate(b,cmd,grids,mode,True)
        ensure(first['rails']['U'],'Не собран сценарий '+path)
        for qa,main,reserve in product((False,True),repeat=3):
            u,now=propagate(b,{**cmd,ch:qa,p:main,s:reserve},grids,mode,True)
            danger=qa and main and reserve
            cuts.append(dict(path=path,cb_stuck=qa,main_stuck=main,reserve_stuck=reserve,energized=u['rails']['U'],
                line=u['any_line'],neutral=u['any_return'],trip_feed=u['ports'][down+'.TRIP'],after=u['ports'][down+'.DETECT'],
                demanded='нагрузка без напряжения',safe=not(u['any_line']or u['any_return']),
                passed=u['rails']['U']==danger and u['any_line']==danger and u['any_return']==danger and u['ports'][down+'.TRIP'] and u['ports'][down+'.DETECT']==danger))
        for a in [q for q in b['arcs']if q['service']==down and q['gate']in(ch,p,s)]:
            # One welded pole with other two independent stop paths healthy.
            u,now=propagate(b,{**cmd,ch:False,p:False,s:False},grids,mode,True,{a['id']:True})
            cuts.append(dict(path=path,weld=a['id'],energized=u['rails']['U'],line=u['any_line'],neutral=u['any_return'],
                safe=not(u['any_line']or u['any_return']),passed=not(u['any_line']or u['any_return'])))
    if bykind['emergency']:
        pwr=targets('emergency')
        for q,z,remain,fa,fb,post in product((False,True),repeat=6):
            cmd={pwr['A']+'_CB':fa,pwr['B']+'_CB':fb,'BUFFER_FUSE':post}
            x,gg=propagate(b,cmd,tuple(t for t,e in [('A',q),('B',z)]if e),mode='off',store=remain)
            expected=post and (remain or q and fa or z and fb)
            powered=x['rails']['EPO']
            blocked=not any(linked(gg,'BUFFER.+','ENERGY.'+t+'.+')for t in ('A','B'))
            sources.append(dict(type='reserve',A=q,B=z,store=remain,feedA=fa,feedB=fb,output=post,energy=powered,expected=expected,
                backfeed=not blocked,passed=powered==expected and blocked))
    if bykind['cold']:
        regular=[d['id']for d in bykind['aux']+bykind['isolated']]
        start=[d['id']for d in bykind['cold']]
        for norm,boot,key,ii,load in product((False,True),repeat=5):
            # Mechanical states are injected here for testing. Valid arbitration is checked separately.
            cmd={**{i+'_PATH':norm for i in regular},**{i+'_PATH':boot for i in start},
                 **{i+'_AUTHORIZE':key for i in start},p:load}
            f,gg=propagate(b,cmd,('A','B')if ii else ('A',),'line')
            conflict=norm and boot and key
            cross=linked(gg,'BUS.U.L','BUS.B.L2') or linked(gg,'BUS.U.N','BUS.B.N')
            wanted=norm and load or boot and key and ii
            sources.append(dict(type='startup',norm=norm,boot=boot,key=key,second=ii,working=load,
              sources_crossed=cross,drive=f['rails']['DRIVES'],relay=f['rails']['RELAY'],dc=f['rails']['CONTROL'],
              required_interlock=conflict,passed=cross==conflict and all(f['rails'][q]==wanted for q in ('DRIVES','CONTROL','COMM','RELAY','IND'))))
    ds=CounterSimple(cuts,sources,feeders,paths)
    return dict(paths=paths,feeders=feeders,cuts=cuts,sources=sources,paths_open=missing,summary=ds)
def CounterSimple(cuts,sources,feeders,paths):
    return {nm:{'total':len(z),'ok':sum(1 for x in z if x['passed'])}for nm,z in [('cuts',cuts),('sources',sources),('feeders',feeders),('paths',paths)]}
