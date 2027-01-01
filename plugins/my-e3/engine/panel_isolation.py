"""Examine actual emitted poles, before and after opening their owner.

The challenge changes switching state only. Its views and predicates consume the
same result. Potential origins include converter outputs as boundary sources,
never an invented internal model or an external connection.
"""
from __future__ import annotations

from collections import defaultdict
import networkx as nx

from .panel_power import live_network,domain
from .panel_branch import _path

RADIAL={'feeder','spare','bus_meter','residual','test_light'}


def grids(m):
    entries={d['zone']:d for d in m['duties'].values()if d['class']=='entry'}
    link=next((d for d in m['duties'].values()if d['class']=='tie'),None)
    if not entries:return []
    states=[('split',set(entries))]
    if len(entries)==2 and link:
        states.extend(('only_'+k,{k})for k in sorted(entries))
    return [(name,{**{x['id']+'_CB':k in live for k,x in entries.items()},
                 **({link['id']+'_'+r:name!='split'for r in ('CB','FAST')}if link else {})})for name,live in states]


def origins(b):
    roots=set()
    for p in b['ports']:
        if p['kind'] in ('entry','external_return'):roots.update(p['conductors'])
    for a in b['actions']:
        if a['kind']=='conversion':roots.update(a.get('output',()))
    return roots


def sources(g,dest,roots):
    if dest not in g:return []
    return sorted((nx.ancestors(g,dest)|{dest})&roots)


def routes(m):
    """Profiles for every radial load. Never draw a wire through a remote UPS."""
    duties=list(m['duties'].values())
    for profile,state in grids(m):
        yield profile,state,False,None
    if not any(d['zone']=='U' and d['class']in RADIAL for d in duties):return
    entry=next((d for d in duties if d['class']=='ups_in'),None)
    ret=next((d for d in duties if d['class']=='ups_out'),None)
    if ret is None:return
    common={ret['id']+'_'+name:True for name in ('CB','MAIN','RESERVE')}
    picks=[ret['id']+'_SELECT']
    if entry:
        common[entry['id']+'_CB']=True
        picks.append(entry['id']+'_SELECT')
    for profile,state in grids(m):
        if profile=='split':
            yield 'return',{**state,**common,**dict.fromkeys(picks,'I')},True,None
        if entry:
            yield 'bypass_'+profile,{**state,**common,**dict.fromkeys(picks,'II')},True,entry


def output_cuts(m,b):
    """A load can have a deliberately unswitched neutral. No live phase may pass its open pole."""
    entries={d['zone']:d for d in m['duties'].values() if d['class']=='entry'}
    duties=[d for d in m['duties'].values() if (d['zone']in entries or d['zone']=='U') and d['class']in RADIAL]
    ports={p['id']:p for p in b['ports']}
    # A transformer ends the primary path. A conductive bridge to the
    # secondary terminals would defeat the purpose of its own separation test.
    for d in duties:
        if d['class']!='test_light':continue
        stages=[a for a in b['actions']if a['kind']=='conversion' and a['service']==d['id']]
        if len(stages)==1:
            ports[d['id']]=dict(conductors=stages[0]['input'],phase=d['phase'],zone=d['zone'])
    roots=origins(b)
    arcs=defaultdict(set)
    for a in b['arcs']:
        if a['kind']=='breaker':arcs[a['service']].add(a['id'])
    out=[]
    for profile,state,via_return,send in routes(m):
        # Activate spare branches for their own connectivity test. The test does not assign load.
        closed=dict(state)
        closed.update({d['id']+'_CB':True for d in duties})
        g=live_network(b,closed)
        for d in sorted(duties,key=lambda d:d['id']):
            if via_return!=(d['zone']=='U'):continue
            tag=d['id'];zone=d['zone'];feed=zone if profile=='split'else profile[-1]
            if via_return:feed=('A'if profile.endswith('_split')else profile[-1]) if send else 'ИБП'
            pins=domain(d);port=ports.get(tag,{})
            if d['class']in ('bus_meter','residual')and d.get('poles')==3 and not d.get('voltage_ref'):pins=pins[:3]
            conductors=port.get('conductors',[])
            opened=live_network(b,{**closed,tag+'_CB':False})
            tests=[]
            for i,pin in enumerate(pins):
                dest=conductors[i]if i<len(conductors)else ''
                origin='GRID.'+feed+'.'+pin
                if via_return:
                    origin=('GRID.'+feed+'.'+domain(send)[i])if send and i<len(domain(send))else 'EXT.RETURN.'+pin
                normal=sources(g,dest,roots);cut=sources(opened,dest,roots)
                on=_path(g,origin,dest)
                change=i<d.get('poles',0)
                expected=[]if change else [origin]
                crossing=sorted(arcs[tag].intersection(on))
                ok=bool((on or (not change and dest==origin)) and normal==[origin]and cut==expected and
                    len(crossing)==int(change) and (change or pin=='N'))
                tests.append(dict(pin=pin,from_node=origin,to_node=dest,
                    live=normal,after=cut,path=on,breaks=change,contact=crossing,
                    remaining=[dict(source=x,path=_path(opened,x,dest))for x in cut],passed=ok))
            mapped=bool(len(pins)==len(conductors) and port.get('phase')==d['phase']and port.get('zone')==d['zone']
                        and len(arcs[tag])==d.get('poles'))
            owners=[p for p in b['devices'] if p['service']==tag and p['kind']=='breaker']
            mapped=bool(mapped and len(owners)==1 and owners[0].get('poles')==d.get('poles')
                        and all(a['device']==owners[0]['id'] for a in b['arcs']if a['id']in arcs[tag]))
            out.append(dict(profile=profile,section=zone,from_section=feed,service=tag,title=d['title'],
                tag=d.get('tag',tag),role=d['class'],refs=d['refs'],poles=tests,mapped=mapped,
                passed=bool(mapped and tests and all(t['passed']for t in tests))))
    return out


def protective(m,b):
    fixed=nx.MultiDiGraph()
    wrong=set();nodes=set();by_service=defaultdict(list)
    for a in b['arcs']:
        if a['kind']!='protective':
            nodes.update((a['left'],a['right']));continue
        by_service[a['service']].append(a['id'])
        if a['gate']is not None:
            wrong.add(a['service']);continue
        u,v=a['left'],a['right'];fixed.add_edge(u,v,key=a['id']);fixed.add_edge(v,u,key=a['id'])
    for d in m['duties'].values():
        if d['class']in ('pe','entry'):by_service.setdefault(d['id'],[])
    mixed=sorted(set(fixed)&nodes)
    rows=[]
    for tag,ids in sorted(by_service.items()):
        d=m['duties'][tag]
        end='GRID.'+d['zone']+'.PE' if d['class']=='entry'else 'CASE.'+tag
        route=_path(fixed,'PE',end)
        rows.append(dict(service=tag,title=d['title'],endpoint=end,
            path=route,switched=tag in wrong,foreign=mixed,refs=d['refs'],
            passed=bool(route and set(route)&set(ids) and tag not in wrong and not mixed)))
    return rows


def separate(m,b):
    """Condition for galvanic separation inside the declared conduction model."""
    grouped={v['id']:v for v in b['devices']if v['kind']=='isolation'}
    points={a['start']:a for a in b['actions'] if a['kind']=='conversion'and a['start'] in grouped}
    out=[]
    for name,dev in sorted(grouped.items()):
        rec=points.get(name,{})
        start=rec.get('input',[]);end=rec.get('output',[])
        for profile,state in grids(m)or [('default',{})]:
            g=live_network(b,state)
            other={'PE',*start}
            for q in b['ports']:
                if q['kind']in ('entry','external_return'):other.update(q['conductors'])
            for d,a in points.items():
                if d!=name:other.update(a.get('output',[]))
            hits=[]
            for pin in end:
                if pin not in g:continue
                seen=nx.ancestors(g,pin)|nx.descendants(g,pin)|{pin}
                for k in sorted(seen&(other|(set(end)-{pin}))):
                    hits.append(dict(source=pin,connected=k,path=_path(g,pin,k)or _path(g,k,pin)))
            present=len(end)>=2 and len(start)>=2 and len(end)==len(set(end))
            used={pin:any(pin in p['conductors']for p in b['ports'])or pin in g for pin in end}
            out.append(dict(service=dev['service'],device=name,profile=profile,primary=start,secondary=end,
                bridges=hits,observed=used,refs=dev['refs'],
                passed=False if hits or not present else True if all(used.values()) else None))
    return out


def incoming(m,b):
    """Trace a protected source to its own bus and a closed tie in both directions."""
    entries={d['zone']:d for d in m['duties'].values() if d['class']=='entry'}
    link=next((d for d in m['duties'].values() if d['class']=='tie'),None)
    roots=origins(b)
    by_edge={a['id']:a for a in b['arcs']}
    sources_in=[p for p in b['ports'] if p['kind']=='entry']
    out=[]
    for profile,state in grids(m):
        through=profile!='split'
        closed=live_network(b,state)
        for feed in sorted(entries):
            if through and feed!=profile[-1]:continue
            zone=next(z for z in entries if z!=feed)if through else feed
            d=link if through else entries[feed]
            tag=d['id']
            pins=domain(d)
            port=[p for p in sources_in if p['zone']==feed and p['service']==entries[feed]['id']]
            control=tag+'_CB'
            opened=live_network(b,{**state,control:False})
            fast=live_network(b,{**state,tag+'_FAST':False}) if through else None
            breakers=[x for x in b['devices'] if x['service']==tag and x['kind']=='breaker']
            edges=[a for a in b['arcs'] if a['service']==tag and a['kind']=='breaker']
            poles=[]
            for i,pin in enumerate(pins,1):
                origin='GRID.'+feed+'.'+pin
                dest='BUS.'+zone+'.'+pin
                on=_path(closed,origin,dest)
                normal=sources(closed,dest,roots)
                off=sources(opened,dest,roots)
                other=sources(fast,dest,roots) if through else []
                crossed=[k for k in on if by_edge[k]['service']==tag and by_edge[k]['kind']=='breaker']
                fast_keys=[k for k in on if by_edge[k]['service']==tag and by_edge[k]['kind']=='contactor']
                owned=(len(crossed)==1 and by_edge[crossed[0]]['pole']==i and
                       by_edge[crossed[0]]['gate']==control and len(breakers)==1 and
                       by_edge[crossed[0]]['device']==breakers[0]['id'])
                if through:
                    owned=owned and len(fast_keys)==1 and by_edge[fast_keys[0]]['pole']==i
                ok=bool(owned and normal==[origin] and not off and not other)
                poles.append(dict(pin=pin,from_node=origin,to_node=dest,live=normal,after=off,
                            path=on,breaks=True,contact=crossed,fast=fast_keys,after_fast=other,
                            remaining=[dict(source=x,path=_path(opened,x,dest))for x in off],passed=ok))
            mapped=bool(len(port)==1 and port[0]['conductors']==['GRID.'+feed+'.'+p for p in pins]
                   and len(breakers)==1 and len(edges)==d['poles']==len(pins)==breakers[0].get('poles'))
            out.append(dict(profile=profile,section=zone,from_section=feed,service=tag,title=d['title'],
                   tag=d.get('tag',tag),role=d['class'],refs=d['refs'],poles=poles,mapped=mapped,
                   passed=mapped and all(x['passed']for x in poles)))
    return out


def count_sections(q,data):
    actual=[s for s in data.get('inlet_paths',[]) if s['role']=='entry']
    sections=sorted({s['section']for s in actual})
    number=q['amount']
    ports=[p for p in data.get('network',{}).get('ports',[]) if p['kind']=='entry']
    exact=(len(sections)==len(actual)==len(ports)==number and all(s['passed']for s in actual))
    return exact,dict(required=number,sections=sections,ports=[p['id']for p in ports],rows=actual,
                 scope='Каждый ввод питает свою секцию при разомкнутой связи. Открытие своего автомата снимает питание. Независимость внешних сетей не установлена.')


def analyse(m,b):
    sections=dict(pe_routes=protective(m,b))
    if not m.get('operating_scope'):
        sections.update(feeder_cuts=output_cuts(m,b),isolated_outputs=separate(m,b),inlet_paths=incoming(m,b))
    count={key:dict(views=len(rows),services=len(set(x['service']for x in rows)),
                     failed=sum(x['passed']is False for x in rows),unknown=sum(x['passed']is None for x in rows))
           for key,rows in sections.items()}
    if any(count[k]['views']for k in count):
        return dict(**sections,disconnect_scope=count)
    return {}


MODES={'open_feeder':('feeder_cuts','Смена проводимости при отключении своей отходящей защиты в режимах щита.'),
       'inlet_breaker':('inlet_paths','Каждый рабочий полюс прослеживается до шины. Для секционной связи проверяются оба направления и два независимых разрыва.'),
       'pe_route':('pe_routes','Непрерывный путь PE без коммутируемых участков. Сечение и измеренное сопротивление не проверялись.'),
       'galvanic':('isolated_outputs','Разделение вторичных цепей по электрическому графу. Уставка и срабатывание прибора контроля изоляции требуют отдельной проверки.')}


def observe(q,data):
    section,scope=MODES[q['kind']]
    rows=[x for x in data.get(section,()) if x['service']==q['service']]
    bad=[r for r in rows if r['passed']is False]
    if q['kind']=='open_feeder':
        seen={r['profile']for r in rows}
        groups={r['section']=='U' for r in rows}
        expected={r['profile']for r in data.get(section,())if (r['section']=='U')in groups}
        if 'allowed_poles' in q:
            bad.extend(r for r in rows if sum(p['breaks'] for p in r['poles'])not in q['allowed_poles'])
    elif q['kind']=='inlet_breaker' and rows:
        seen={r['profile']for r in rows}
        expected={'split'}if rows[0]['role']=='entry'else {'only_A','only_B'}
        bad.extend(r for r in rows if len(r['poles'])!=q['amount'])
    elif q['kind']=='galvanic':
        seen={r['profile'] for r in rows}
        expected={r['profile'] for r in data.get(section,())}
    else:seen=expected=set()
    passed=False if bad else None if not rows or expected-seen or any(r['passed']is None for r in rows)else True
    return passed,dict(service=q['service'],rows=rows,missing=sorted(expected-seen),scope=scope,
                       **(dict(required=q['amount'])if 'amount'in q else {}),
                       **(dict(allowed_poles=q['allowed_poles'])if 'allowed_poles'in q else {}))
