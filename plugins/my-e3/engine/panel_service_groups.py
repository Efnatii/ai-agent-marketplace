"""Auxiliary feedback on the nominal plant. Only measured positions are visited.

This is an optional terminal proposal. It does not alter the chosen physical
ledger or substitute a contactor data sheet for the commissioned assembly.
"""
from .common import ensure
from .panel_group_contacts import (_members,_ports,catalog,choices,interlock_pairs,
                                   rating,refine,traverses)


def continuity(members,wires,signal,samples):
    """Compare independently traced NO/NC paths with the measured indication."""
    used=set()
    legs=set()
    for leg in wires:
        ensure(leg['id'] not in legs and leg['left']!=leg['right'],'Повторился вход или выход группы')
        legs.add(leg['id'])
        for q in leg['wires']:
            for k in q['pins']:
                key=q['device'],k
                ensure(key not in used,'Две ветви занимают один вывод')
                used.add(key)
    result=[]
    for point in samples:
        sample=point['value']
        pos={m['id']:sample['gates'][m['gate']] for m in members}
        value=sample['signals'][signal]
        ensure(type(value) is bool and all(type(z) is bool for z in pos.values()),
               'Вместо положения получено неопределённое значение')
        paths=[]
        for leg in wires:
            connections=[(x['left'],x['right']) for x in leg['wires']
                         if pos[x['device']]==(x['actual']=='no')]
            observed=traverses(connections,leg['left'],leg['right'])
            need=value if leg['kind']=='no' else not value
            paths.append(dict(leg=leg['id'],required=need,actual=observed,matched=observed==need))
        status=all(x['matched'] for x in paths) and bool(paths) and value== (not any(pos.values()))
        result.append(dict(t=point['t'],indication=value,positions=pos,paths=paths,matched=status))
    return result


def sources(motion):
    # An operator-only fixture has no physical plant. A linked run includes
    # the full startup and must not double the count of independent sequences.
    paths=motion.get('paths',[])
    linked={x['source']['run'] for x in paths if x.get('separation')}
    return [dict(key=q['id'],title=q['title'],samples=q['separation'])
            for q in motion['cases'] if q['field'] and q.get('separation') and q['id'] not in linked]+[
            dict(key=p['source']['run'],command=p['source']['command'],button=p['source']['button'],
                 title=p['title'],samples=p['separation']) for p in paths if p.get('separation')]


def study(m,d):
    scope=m.get('operating_scope',{})
    ensure(scope.get('profile')=='nominal' and not scope.get('injected_faults'),
           'Проверка требует штатной последовательности')
    runs=sources(d['service_motion'])
    if not runs or not d.get('input_demand'):return
    index=catalog(m,d['network'])
    plans=[]
    occupied=set()
    for inp in d['input_demand']:
        key=inp['signal']
        src=index.get(key,{})
        if src.get('inferred') or not 2<=len(src.get('members',()))<=4:continue
        members=_members(m,d,src)
        legs=_ports(d,inp)
        if not members or not legs:continue
        if occupied.intersection(src['members']):continue
        options=[rating(card,members,legs) for card in choices()]
        feasible=[(card['hold_w'],card['begin_w'],len(card.get('components',())),
                   card['mm'][0]*card['mm'][1]*card['mm'][2],card['article'],card)
                  for card,q in zip(choices(),options) if q['matched']]
        detail=dict(signal=key,role=src['role'],refs=inp['refs'],members=members,selected=None,
             options=options,legs=legs,applied=False,approval=False)
        plans.append(detail)
        if not feasible:continue
        card=min(feasible,key=lambda item:item[:-1])[-1]
        wires=refine(card,members,legs)
        evidence=[]
        for run in runs:
            rows=continuity(members,wires,key,run['samples'])
            evidence.append(dict(**{k:v for k,v in run.items() if k!='samples'},rows=rows,
                changes=sum(a['indication']!=b['indication'] for a,b in zip(rows,rows[1:])),
                levels=sorted({int(r['indication']) for r in rows})))
        occupied.update(src['members'])
        for host in members:
            for pole,pins in zip(host['poles'],card['nominal_poles']):pole['pins']=pins
            host['coil_pins']=['A1','A2']
        rows=[r for tr in evidence for r in tr['rows']]
        detail.update(card=card,selected=card['article'],wiring=wires,evidence=evidence,
            coverage=sorted({int(v['indication']) for v in rows}),
            matched=bool(rows) and all(x['matched'] for x in rows),
            poles=sum(len(z['wires']) for z in wires),
            pickup_w=round(len(members)*card['begin_w'],4),holding_w=round(len(members)*card['hold_w'],4),
            pending=['minimum_current','control_power','auxiliary_timing','utilisation','installation'])
    if not plans:return
    locks=interlock_pairs(plans,d['network'],observed=runs)
    chosen=[q for q in plans if q['selected']]
    paths=[r for q in chosen for e in q['evidence'] for s in e['rows'] for r in s['paths']]
    summary=dict(candidates=len(plans),proposals=len(chosen),branches=sum(len(x['legs']) for x in chosen),
                 poles=sum(x['poles'] for x in chosen),devices=sum(len(x['members']) for x in chosen),
                 matched=sum(r['matched'] for r in paths),samples=len(paths),
                 both_levels=sum(x['coverage']==[0,1] for x in chosen),locks=len(locks),
                 simultaneous=sum(sum(not r['admissible'] for r in s['states']) for s in locks),
                 approved=False,applied=False)
    return dict(summary=summary,plans=plans,locks=locks)
