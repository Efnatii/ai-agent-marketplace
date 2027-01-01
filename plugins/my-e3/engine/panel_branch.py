"""Independent, read-only path checks on the compiled multipole network."""
from collections import defaultdict

import networkx as nx

from .panel_flow import propagate
from .panel_power import bar, domain, poles, linked


def _opened(net, device):
    return {edge['id']:False for edge in net['arcs'] if edge['device']==device}


def _path(graph, a, b):
    if not linked(graph,a,b):
        return []
    nodes=nx.shortest_path(graph,a,b)
    return [sorted(graph[u][v])[0] for u,v in zip(nodes,nodes[1:])]


def feed(q,m,data):
    """In normal operation require the named section, not a parallel look-alike.

    A successful path alone is not sufficient. Opening each actual pole in
    isolation must break that conductor. Opening either whole breaker must
    remove *all* available potential on the outgoing working conductors.
    """
    network=data['network']
    service=q['service']
    zone=q['expected']
    d=m['duties'][service]
    ports=[p for p in network['ports'] if p['id']==service and p['kind'] in ('load','external_input')]
    inlets=[p for p in network['ports'] if p['kind']=='entry' and p['zone']==zone]
    sources=[p['id'] for p in network['ports'] if p['kind']=='external_input']
    single=d['class']=='ups_in'
    report=dict(service=service,expected=zone,external_inputs=sources if single else [],
                scope='Нормальная коммутация. Линия до границы потребителя, рабочие полюса.',
                paths=[],cuts=[])
    if len(ports)!=1:
        return False,dict(report,reason='Нет единственного выходного порта')
    if len(inlets)!=1:
        return False,dict(report,reason='Нет единственного ввода указанной секции')
    port=ports[0]
    start=poles(bar(zone),domain(d))
    loads=port['conductors']
    members=(inlets[0]['service'],service)
    devices=[dev['id'] for dev in network['devices']
             if dev['service'] in members and dev['kind']=='breaker'
             and dev['id']==dev['service']+'.CB']
    if len(start)!=len(loads) or len(devices)!=2:
        return False,dict(report,reason='Отсутствует коммутация или рабочий полюс')
    routes=None
    if m.get('operating_scope'):
        from .panel_routes import ActiveRoutes
        normal,graph,routes=ActiveRoutes.for_network(network)
        report.update(basis='active_paths',operated=False)
    else:
        normal,graph=propagate(network)
    report.update(actual=port['zone'],live=normal['ports'].get(service,False))
    result=[port['zone']==zone,d['zone']==zone,report['live']]
    if single:
        result.append(sources==[service] and port['kind']=='external_input')
    arcs={x['id']:x for x in network['arcs']}
    for src,end in zip(start,loads):
        origin='GRID.'+zone+'.'+src.split('.')[-1]
        path=_path(graph,origin,end)
        before=_path(graph,origin,src)
        after=_path(graph,src,end)
        blocked=[]
        for dev,part in ((members[0]+'.CB',before),(service+'.CB',after)):
            edges=[e for e in part if arcs[e]['device']==dev]
            if len(edges)==1:
                if routes is not None:
                    if edges[0] in routes.mandatory(end):blocked.append(edges[0])
                    continue
                # Remove both directions of one real contact, keeping all
                # parallel edges intact. A bypass on either L or N is a failure.
                _,g=propagate(network,forced={edges[0]:False})
                if not linked(g,origin,end):
                    blocked.append(edges[0])
        ok=bool(before and after and len(blocked)==2 and path==before+after)
        report['paths'].append(dict(origin=origin,via=src,end=end,edges=path,
                                    necessary=blocked,passed=ok))
        result.append(ok)
    if routes is not None:
        report['mandatory']=[routes.through(dev,loads) for dev in sorted(devices)]
        return all(result) and all(t['passed']for t in report['mandatory']),report
    for dev in sorted(devices):
        test,_=propagate(network,forced=_opened(network,dev))
        cleared=test['dead'].get(service,False)
        report['cuts'].append(dict(device=dev,dead=cleared))
        result.append(cleared)
    return all(result),report


def differential(q,m,data):
    """Check local sensing and real breaks. Omitted capability is unknown."""
    net=data['network']
    exceptions=set(q['exceptions'])
    candidates={k for k,d in m['duties'].items() if d['class']=='feeder'}
    by_device={d['id']:d for d in net['devices']}
    sensors=defaultdict(list)
    for d in by_device.values():
        if d['kind']=='rcd_sensor':
            sensors[d['service']].append(d)
    trials=defaultdict(list)
    for v in data.get('residual_test',[]):
        trials[v['service']].append(v)
    common=[d['id'] for d in by_device.values()
            if m['duties'].get(d.get('service'),{}).get('class') in ('entry','tie')
            and (d['kind'] in ('rcd_sensor','rcd') or d.get('rcd') not in (None,'NONE'))]
    routes=None
    if m.get('operating_scope'):
        from .panel_routes import ActiveRoutes
        normal,_,routes=ActiveRoutes.for_network(net)
    else:
        normal,_=propagate(net)
    monitors={(a['start'],a['end'])for a in net['actions'] if a['kind']=='monitor'}
    rows=[]
    for role in sorted(candidates):
        present=sensors[role]
        targets=[v['source']for v in present]
        cuts=[]
        required=[]
        for device in targets:
            if routes is not None:
                loads=[p for p in net['ports'] if p['kind']=='load' and p['id']==role]
                terminals=loads[0]['conductors'] if len(loads)==1 else ()
                cert=routes.through(device,terminals)
                required.append(cert)
                continue
            positions=_opened(net,device)
            after,_=propagate(net,forced=positions)
            cuts.append(bool(positions) and after['dead'].get(role,False))
        local=[d for d in by_device.values() if d['service']==role and d['kind'] in ('rcd','breaker')]
        specified=any('rcd' in d for d in local)
        enabled=any(d['kind']=='rcd' or d.get('rcd')not in (None,'NONE')for d in local)
        t=trials[role]
        confirmed=bool(t) and any(x['toggle']for x in t) and any(not x['toggle']for x in t)
        associated=all((d['id'],d['source']) in monitors for d in present)
        live=normal['ports'].get(role,False)
        if not live:
            ok=None
        elif role in exceptions:
            ok=False if present or enabled else (True if specified else None)
        elif len(present)!=1 or not enabled:
            ok=False if specified or present else None
        elif (not associated or targets[0] not in {d['id'] for d in local} or not all(cuts)
              or any(not x['passed'] or x['receiver']!=targets[0] for x in t)):
            ok=False
        elif routes is not None:
            ok=bool(required) and all(p['passed'] for p in required)
        else:
            ok=True if confirmed else None
        rows.append(dict(service=role,expected='without' if role in exceptions else 'local',live=live,
                         targets=targets,receivers=[d['id'] for d in local],observations=len(t),
                         cut=all(cuts) if cuts else None,passed=ok))
        if routes is not None:
            rows[-1].update(mandatory=required,detectors=[d['id'] for d in present],links=associated)
    result=False if common or any(x['passed']is False for x in rows) or exceptions-candidates else (
           True if rows and all(x['passed']is True for x in rows) else None)
    if routes is not None:
        return result,dict(feeders=len(rows),common=sorted(common),branches=rows,
            missing=sorted(exceptions-candidates),basis='active_paths',operated=False,
            scope='Штатный путь тока через местную защиту, её связь с датчиком и исключения. Срабатывание не проверялось.')
    return result,dict(feeders=len(rows),common=sorted(common),branches=rows,
                       missing=sorted(exceptions-candidates),
                       scope='Вводные и секционные аппараты, местные УДТ отходящих потребителей класса feeder. Проверка модели.')
