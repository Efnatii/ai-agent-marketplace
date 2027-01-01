"""Power a remote indicator relay after an existing first contact.

The through branch is an actual, exclusive series chain. It may never feed
voltage back to the node used by the relay. The coil and the local chain
share a pole and consequently a common failure. This is a compilation pass:
the project author provides monitored quantities, not contact destinations.
"""
from .common import digest,ensure
from .panel_technology import devices


def series(edges,rail,health,low):
    local=[q for q in edges if q['drive']==health and q['supply']==rail['signal']]
    measures=[q for q in edges if q['drive']==low]
    if len(local)!=1 or len(measures)!=1:return None
    a,b=local[0],measures[0]
    if (a['kind']!='no' or b['kind']!='no' or b['supply']!=a['supply'] or
        a['output']!=b['output'] or a['left']!=rail['pair'][0] or a['right']!=b['left'] or
        a['right'] in rail['pair'] or b['right'] in rail['pair'] or a['right']==b['right']):return None
    # Reject even a normally open parallel feed or a tap further downstream.
    if any(w['id'] not in (a['id'],b['id']) and
           {w['left'],w['right']}&{a['right'],b['right']} for w in edges):return None
    return a,b


def _pick(m,ref,n,cfg,network):
    from .panel_rules import VOLTAGES
    mon=cfg['monitored'];health=cfg['health']
    rail=ref['supply_map'].get(mon,{})
    if not rail.get('found'):return None
    rows=series(ref['wire_contacts'],dict(rail,signal=mon),health,n)
    if not rows:return None
    a,b=rows
    local=m['logic'].get(a['output'],{})
    if local.get('critical') or local.get('role')!='alarm' or local.get('behavior','comb')!='comb':return None
    out=next((x for x in ref['circuits'] if x['signal']==a['output']),{})
    if b['right']!=out.get('request') or any(x.get('start')==a['right'] for x in ref['coils']):return None
    peers=[q for q in ref['wire_contacts'] if q['drive']==health and q['id']!=a['id']]
    if not peers or any(q['supply']==mon or q['supply'] not in ref['supply_map'] or
                       not ref['supply_map'][q['supply']].get('found') for q in peers):return None
    # Do not silently use this trial for interlocks, actuators or reviewed facts.
    for q in peers:
        dest=m['logic'].get(q['output'],{})
        if dest.get('critical') or dest.get('role')!='alarm' or dest.get('behavior','comb')!='comb':return None
    names={n,health}
    if any(names.intersection(row) for row in m['settings'].get('separate',())):return None
    for name in names:
        cell=m['inputs'][name]
        if (cell.get('state')=='verified' or any(k in cell for k in ('contact_capacity','contact_resource',
             'feedback_supply','contact_policy','contact_form','group','device_function'))):return None
    # An unassigned auxiliary supply is not a decision to wire an extra circuit.
    domain=rail['domain']
    volts=VOLTAGES[domain]
    feeds=[key for key,v in m['duties'].items() if v['class']=='watch' and v['domain']==domain and
           set(v['refs']).intersection(m['inputs'][n]['refs'])]
    if len(feeds)>1:return None
    threshold=m['inputs'][n]['threshold']
    from .panel_meter_feed import auxiliary
    candidates=[]
    for c in devices()['insulation']:
        if not c.get('groups') or not c['ac_v'][0]<=volts<=c['ac_v'][1]:continue
        if not c['ohms'][0]<=threshold<=c['ohms'][1]:continue
        if feeds:
            if c.get('aux_ac_v') and c['aux_ac_v'][0]<=volts<=c['aux_ac_v'][1]:
                candidates.append((c,feeds[0],None))
        elif volts>=c.get('minimum_contact',{}).get('volts',0):
            source=auxiliary(m,network,ref,n,mon,peers,c)
            if source:candidates.append((c,source['service'],source))
    if not candidates:return None
    return a,b,peers,*min(candidates,key=lambda p:(p[0]['contacts'],p[0]['article']))


def propose(m,ref,probe,plan,network=None):
    banks=dict(plan)
    claims=[]
    for n,q in sorted(m['inputs'].items()):
        cfg=q.get('instrument')
        if not cfg or cfg['quantity']!='insulation':continue
        health=cfg['health'];mon=cfg['monitored']
        if n in banks or health in banks:continue
        picked=_pick(m,ref,n,cfg,network)
        if not picked:continue
        a,b,peers,card,feed,source=picked
        if any(s['supply_candidate']==feed for s in claims):continue
        loads={e['supply']:mon for e in peers}
        proof={(health,sink):mon for sink in loads}
        keys={k for sig,sink in proof for k in probe.paths[sig][sink]}
        if probe.prove(proof,keys)['level']!='independent':continue
        target='IMD.'+n
        record=dict(id=target,model=card['model'],article=card['article'],monitored=mon,
                    supply_candidate=feed,signal=n,health=health,local=a['output'],node=a['right'],
                    source=card['manual'],sha256=card['sha256'],through=a['id'],alarm=b['id'],
                    consumers=sorted({w['output'] for w in peers}),contacts=[],accepted=False,
                    open=['supply_confirmation','overload','isolation','response_time','alarm_profile',
                          'auxiliary_failure','failure_of_shared_pole'])
        if source:
            record['auxiliary']=source
            record['open'].extend(['dc_branch_protection','common_alarm_supply','secondary_separation'])
        for key,contact,role,paths in ((health,a,'healthy',loads),(n,b,'low',{})):
            part=next(x for x in card['groups'] if x['role']==role)
            common,nc,no=part['pole']
            group=dict(kind='no',pins=[common,no],side='internal',article=card['article'])
            record['contacts'].append(dict(signal=key,terminals=[common,no],unused=nc,
                mode=part['mode'],causes=part['causes'],edges=[contact['id']]))
            banks[key]=dict(groups={mon:group},routing=dict(paths),role=role,
                family=card['article'],source=card['source'],parent=target,resource=target,
                refs=m['inputs'][key]['refs'],confirmed=False,inline=contact['id'],
                through=mon,full_slot=[common,nc,no])
        claims.append(record)
    if claims:
        changes={(sig,old):new for sig,entry in banks.items() for old,new in entry['routing'].items()}
        keys={k for sig,sink in changes for k in probe.paths[sig][sink]}
        proof=probe.prove(changes,keys)
        if proof['level']!='independent':return plan,[]
        signature=digest([(k,probe.c.conditions[k],probe.c.legs[k]) for k in sorted(keys)])
        for c in claims:c.update(joint=len(keys),proof=signature)
    return banks,claims


def inline(bank,uses,switch,rail,signal,attach,physical,bind,q):
    legs=[u for u in uses if bank['inline'] in u['points']]
    ensure(len(legs)==1 and len(legs[0]['points'])==1 and legs[0]['kind']=='no','Повторный ввод общего контакта')
    arm=legs[0]
    edge=switch[arm['pack']][0]
    origin=bank['through']
    ensure(edge['supply']==origin and arm['supply']==origin,'Несовпадение напряжений общей ветви')
    owner=attach(signal,[arm],q,'feedback')
    bind(owner,arm,1,bank['full_slot'])
    edge.update(mechanical='no',released_input=False)
    physical[-1].update(parent=bank['parent'],article=bank['family'],basis=bank['source'],
                        mechanism=bank['resource'],verified=False)
    rest=[u for u in uses if u is not arm]
    if not rest:return rest,None
    ensure(edge['left']==rail['pair'][0] and bank['role']=='healthy','Точка отбора не является началом цепи')
    pick=dict(id=owner,signal=signal,origin=origin,supply=edge['left'],return_path=rail['pair'][1],
              gate='no',active=True,after=edge['right'],assigned=0,groups=1,confirmed=False,
              group_no=1,mechanical='no',released_input=False,pins=edge['pins'],
              parent=bank['parent'],accessory=bank['family'],side='internal',observer=bank['role'],
              tap=edge['id'],contact_id=edge['id'],mode='Общий контакт в начале ветви. Две нагрузки.')
    return rest,pick


def register_shared(pick,pack,uses,demanded,shared,outputs,coils):
    matching=[u for u in uses if u['owner']==pick['id'] and u['contacts']==[pick['tap']]]
    ensure(len(matching)==1,'Потерян общий контакт '+pick['id'])
    entry=matching[0]
    ensure(entry['pins']==[pick['pins']] and entry['source']==pick['origin'] and coils,
           'Условная ветвь не питается от заявленного контакта')
    branch={x['signal']:x for x in pack['circuits']}
    ends={branch[k]['request'] for k in entry['targets']}
    local=sorted(c['id'] for c in pack['coils'] if c['start'] in ends and c['supply']==entry['source'])
    targets=sorted(set(outputs)|set(entry['targets']))
    item=next(v for v in demanded[pick['signal']] if v['owner']==pick['id'] and v['contacts']==[pick['tap']])
    for u in (entry,item):
        u.update(feeds=sorted(set(coils+local)),direct=local,followers=coils,targets=targets,shared_pickup=True)
    item.update(assignment='shared_pickup',driven=pick['assigned'],confirmed=False)
    shared[pick['id']].update(targets)
