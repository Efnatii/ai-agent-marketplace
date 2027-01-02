"""Lower a grouped indication to real auxiliary poles on the selected plant.

The generated device graph refines an upstream predicate. An aggregate wire
and the wires which refine it are never simultaneous conductors. Bringing
pins into the nominal graph does not approve installation or contact ratings.
"""
from collections import Counter
from .common import ensure,digest
from .panel_group_contacts import traverses


def resolve(plan,ports,used):
    """Check endpoint identity, no duplication, series/parallel topology."""
    card=plan['card']
    edges=[]
    keys={member['id'] for member in plan['members']}
    ensure(len(keys)>=2 and len(keys)==len(plan['members']),'Повтор хозяина контакта')
    for leg in plan['wiring']:
        raw=ports[leg['id']]
        ensure((leg['left'],leg['right'],leg['kind'],leg['rail'])==raw[:4],
               'Вывод вышел из исходной ветви '+leg['id'])
        series=leg['kind']=='no'
        conductors=leg['wires']
        ensure({p['device'] for p in conductors}==keys and len(conductors)==len(keys),
               'Состав контактной группы различается')
        node=leg['left']
        visited={node}
        for k,p in enumerate(conductors):
            ensure(p['actual']==('nc' if series else 'no') and p['mirror']==series and
                   p['pins'] in card['mirror' if series else 'no'],'Назначение контакта изменено')
            for pin in p['pins']:
                address=p['device'],pin
                ensure(address not in used,'Вывод занят другим полюсом')
                used.add(address)
            if series:
                ensure(p['left']==node and p['right'] not in visited,'Разрыв или лишний мост в последовательной цепи')
                node=p['right']
                visited.add(node)
            else:
                ensure((p['left'],p['right'])==raw[:2],'Потерян конец параллельной ветви')
            edges.append(dict(**p,id=leg['id']+'.'+str(k+1),aggregate=leg['id'],
                              signal=plan['signal'],rail=leg['rail'],targets=leg['consumers']))
        ensure(not series or node==leg['right'],'Потерян конец ветви')
    ensure({p['aggregate'] for p in edges}==set(ports),'Не все участки имеют физические концы')
    return edges


def observe(group,edges):
    results=[]
    for run in group['evidence']:
        for observation in run['rows']:
            active=observation['positions']
            expected=not any(active.values())
            for leg in group['legs']:
                path=[(p['left'],p['right']) for p in edges if p['aggregate']==leg['id']
                      and active[p['device']]==(p['actual']=='no')]
                seen=traverses(path,leg['left'],leg['right'])
                results.append(dict(branch=leg['id'],run=run['key'],at=observation['t'],
                    captured=expected,observed=seen,required=expected==(leg['kind']=='no'),
                    passed=expected==observation['indication'] and seen==(expected==(leg['kind']=='no'))))
    return results


def assemble(d):
    groups=d.get('service_groups',{})
    if not groups.get('plans') or not d.get('service_endpoints'):return
    coils={q['signal']:q for q in d['service_endpoints']['rows']}
    options=d.get('service_currents',{}).get('options',{})
    arcs={a['id']:a for a in d['network']['arcs']}
    contacts={p['id']:p for p in d['wire_contacts']}
    relays={p['id']+'.IN':p for p in d['repeaters']}
    used=set()
    owners=[]
    points=[]
    rows=[]
    pending=[]
    for plan in groups['plans']:
        sig=plan['signal']
        if not plan.get('selected') or not plan['matched']:
            pending.append(sig)
            continue
        members=[]
        for host in plan['members']:
            point=coils.get(host['command'],{})
            load=[(k,options.get(k,{})) for k in point.get('loads',())]
            v=[(k,p) for k,p in load if p.get('device')==host['id']
               and p.get('article')==plan['selected'] and p.get('voltage')==host['coil_v']]
            if not (point.get('consistent') is True and len(v)==1
                    and point.get('supply')==host['source']
                    and [point.get('end'),point.get('back')]==host['pair']):break
            ensure(host['coil_pins']==['A1','A2'] and host['pair'][0]!=host['pair'][1],
                   'Нет разделения питания и возврата катушки')
            for pole in host['poles']:
                a=arcs[pole['arc']]
                ensure((a['device'],a['gate'],a['left'],a['right'])==
                       (host['id'],host['gate'],pole['left'],pole['right'])
                       and pole['pins'] in plan['card']['nominal_poles'],'Потерян силовой полюс')
            members.append(dict(device=host['id'],article=plan['selected'],load=v[0][0],
                pins=dict(zip(host['coil_pins'],host['pair'])),power=host['poles'],
                source=host['source'],command=host['command'],pickup_ma=v[0][1]['pickup_ma'],
                hold_ma=v[0][1]['holding_ma'],observed=point.get('on',0)>0))
        if len(members)!=len(plan['members']):
            pending.append(sig)
            continue
        for x in members:
            for pin in [*x['pins'],*(k for pole in x['power'] for k in pole['pins'])]:
                address=x['device'],pin
                ensure(address not in used,'Пересекаются силовые и управляющие выводы')
                used.add(address)
        slots={}
        for leg in plan['legs']:
            n=leg['id']
            if n in contacts:
                p=contacts[n]
                ensure(p['drive']==sig and not p.get('pins'),'Контакт уже назначен '+n)
                slots[n]=(p['left'],p['right'],p['kind'],p['supply'])
            else:
                p=relays[n]
                ensure(p['signal']==sig and not p.get('pins'),'Цепь входного реле занята '+n)
                slots[n]=(p['supply'],p['after'],p['gate'],p['origin'])
        links=resolve(plan,slots,used)
        samples=observe(plan,links)
        owners.extend(members)
        points.extend(links)
        rows.append(dict(signal=sig,devices=[q['device'] for q in members],
            substituted=sorted(slots),observations=samples,
            levels=sorted(set(int(q['captured']) for q in samples)),
            matched=bool(samples) and all(q['passed'] for q in samples),
            remaining=plan['pending'],approval=False))
    if not rows:return
    replaced=[key for r in rows for key in r['substituted']]
    ensure(len(set(replaced))==len(replaced),'Группа соединена дважды')
    # The functional layer still names one input. This physical layer
    # replaces each such input with its actual series or parallel poles.
    timers=[]
    for row in d.get('timer_wiring',{}).get('rows',()):
        for name in row['missing_pin']:
            legs=[x for x in points if x['aggregate']==name]
            timers.append(dict(signal=row['signal'],point=name,contacts=[x['id'] for x in legs],
                               assigned=bool(legs),load_verified=False))
    summary=dict(owners=len(owners),paths=len(replaced),poles=len(points),
        owner_active=sum(q['observed'] for q in owners),coil_pairs=len(owners),
        power_poles=sum(len(x['power']) for x in owners),observed_both=sum(q['levels']==[0,1] for q in rows),
        samples=sum(len(q['observations']) for q in rows),different=sum(not q['matched'] for q in rows),
        resolved_timer_inputs=sum(q['assigned'] for q in timers),pending=pending,
        supply_approval=False,physical_approval=False)
    return dict(summary=summary,devices=owners,poles=points,groups=rows,substituted=replaced,
                timers=timers,receipt=digest([summary,owners,points,rows,replaced,timers]))
