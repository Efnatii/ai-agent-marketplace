"""Control inputs are distinct from instrument power and load contacts.

Bind local input commons after choosing the actual timer, before evaluating
the assembly. The formal supply stays attached to timer power and sets the
operating condition. It never sources the dry contact circuit.
"""
from collections import Counter
from .common import ensure,digest


def interfaces():
    from .panel_technology import devices
    return {a:p for p in devices().get('timer_inputs',()) for a in p['articles']}


def input_candidates(model):
    cards=interfaces()
    timed={k for k,v in model.get('resources',{}).items()
           if v.get('category')=='time_unit' and v.get('article') in cards}
    if not timed:return set()
    locked=model.get('settings',{}).get('timers',{})
    return {name for name,q in model['logic'].items()
        if (q.get('release_ms') or q.get('delay_ms') or q.get('behavior')=='edge')
        and timed.intersection(locked.get(name) or timed)}


def limits(card,device):
    """Screen min. contact load using a reference point, not a guaranteed minimum."""
    if not device:return 'unknown'
    v=card['approx_v']
    i=card['approx_ma']
    pairs=[(device.get('contact_min_v'),v),(device.get('contact_min_ma'),i),
           (device.get('contact_min_mw'),v*i)]
    if any(limit is not None and limit>sample for limit,sample in pairs):return 'below'
    return 'unknown' if any(value is None for value,_ in pairs) else 'nominal'


def input_assignment(d,circuit,cell,card,wires):
    name=cell['signal']
    article=cell['device']['article']
    feed,back=cell['pair']
    node=cell['id']+'.IN.'+card['common']
    points=set(circuit['points'])
    ensure((circuit['source'],circuit['back'])==(feed,back) and feed!=back and node not in (feed,back)
           and circuit['supply']==cell['supply'] and circuit['request']==cell['start']
           and circuit.get('reset')==cell['stop'],'Изменились границы входа таймера '+name)
    ensure(points and points<=wires.keys() and circuit.get('proof') and circuit['request']!=feed,
           'Нет отдельной входной группы таймера '+name)
    stages=[]
    for key in sorted(points):
        wire=wires[key]
        ensure(wire['output']==name and not wire.get('shared_by'),
               'У входов двух таймеров не может быть общего питающего участка '+key)
        ensure(wire.get('owner'),'Не установлен аппарат входного контакта '+key)
        for end in ('left','right'):
            if wire[end]==feed:wire[end]=node
        # supply is the enable rail in the behavioral graph. The conductor
        # endpoints and contact type define the electrical interface.
        wire.update(input_common=node,input_mode=card['mode'])
    circuit.update(source=node,power_source=feed,input_mode=card['mode'])
    pins={card['supply']['positive']:feed,card['supply']['negative']:back,
          card['common']:node,card['start']:cell['start']}
    if cell['stop']:pins[card['reset']]=cell['stop']
    buffer=cell.get('buffer')
    transistor=article in card['sink_articles']
    if transistor:
        if buffer:
            pins[card['sink_output']['collector']]=buffer['drain']
            pins[card['sink_output']['emitter']]=buffer['pair'][1]
    else:
        pins[card['contact_output']['common']]=feed
        pins[card['contact_output']['no']]=cell['output']
    for port in cell['ports']:
        role=port['role']
        if role in ('start','reset_priority'):
            number=card['start' if role=='start' else 'reset']
            ensure(port['inputs']==[pins[number]],'Цепь и назначение входа расходятся')
            port.update(pair=[card['common'],number],common=node,mode=card['mode'])
            stages.append(role)
        if role=='low_before_edge':
            # This is an obligation on the upstream circuit. Pin 9 is a
            # time gate, not an extra trigger or an anti-restart input.
            port.update(observation=True,hardware_pin=None)
    ensure('start' in stages and (not cell['stop'] or 'reset_priority' in stages),
           'Не назначена функция входа таймера')
    cell.update(terminals=pins,input_common=node)
    return dict(signal=name,id=cell['id'],article=article,mode=card['mode'],common=node,
        terminals=pins,branches=sorted(points),source=card['source'],sha256=card['sha256'],
        missing_pin=[x for x in sorted(points) if not wires[x].get('pins')],
        approx_ma=card['approx_ma'],approx_v=card['approx_v'],isolation=card['isolation'],
        input_ready=not transistor or bool(buffer),needs_guard=bool(cell['device'].get('interface',{}).get('guard')),
        physical_approval=False)


def independent(d,rows):
    """Use every throw, including normally open ones, for an isolation cut.

    This conservative test rejects cross-fed topology before any simulation.
    It does not certify clearance, creepage or behavior of the physical part.
    """
    from networkx.utils import UnionFind
    components=UnionFind()
    for p in d['wire_contacts']:components.union(p['left'],p['right'])
    for r in d.get('repeaters',()):
        if r.get('supply') and r.get('after'):components.union(r['supply'],r['after'])
    live={k for rec in d['supply_map'].values() for k in rec['pair']}
    live.update(k for rec in d.get('coils',()) for k in (rec['start'],rec['back']))
    live.update(k for cell in d['cell_plan'] for k in [*cell['pair'],cell['output']])
    if len({r['common'] for r in rows})!=len(rows):return False
    occupied={components[p] for p in live}
    by_name={v['signal']:v for v in d['circuits']}
    for r in rows:
        k=components[r['common']]
        if k in occupied:return False
        occupied.add(k)
        c=by_name[r['signal']]
        if c['source']!=r['common'] or any(components[p]!=k for p in
            (c['request'],c.get('reset'),c.get('trigger')) if p):return False
    return True


def power_checked(circuit,cell,pair):
    """Independently trace the supply and isolated terminals on the chosen instrument."""
    profile=interfaces().get((cell.get('device') or {}).get('article'))
    if not profile:
        return (not circuit.get('input_mode') and not circuit.get('power_source')
                and circuit.get('source')==pair[0])
    pins=cell.get('terminals') or {}
    common=cell.get('input_common')
    if not (common and common not in pair and circuit.get('source')==common
            and circuit.get('input_mode')==profile['mode'] and circuit.get('power_source')==pair[0]
            and pins.get(profile['supply']['positive'])==pair[0]
            and pins.get(profile['supply']['negative'])==pair[1]
            and pins.get(profile['common'])==common and profile['unused_gate'] not in pins
            and pins.get(profile['start'])==circuit.get('request')==cell.get('start')
            and pins.get(profile['reset'])==circuit.get('reset')==cell.get('stop')):return False
    if cell['device']['article'] in profile['sink_articles']:
        bridge=cell.get('buffer')
        legs=profile['sink_output']
        return bool(bridge and pins.get(legs['collector'])==bridge['drain'] and
                    pins.get(legs['emitter'])==bridge['pair'][1])
    legs=profile['contact_output']
    return pins.get(legs['common'])==pair[0] and pins.get(legs['no'])==cell.get('output')


def assigned_arm(d,c,plan,wires,bodies,by_signal,circuits):
    """Report the real NO pole and latch even when timing is still pending."""
    n=plan['ready']
    arm=by_signal.get(n,{})
    wire=wires.get(arm.get('holding_contact'),{})
    owner=wire.get('owner')
    power=circuits.get(n,{})
    enables=[wires[k] for k in c['points'] if wires[k]['drive']==n]
    coils={a['id']:a for a in d.get('coils',()) if a['driver']==n
           and a.get('matched') and a['start']==power.get('request')
           and a['back']==power.get('back') and a['supply']==c['supply']}
    def assigned(w):
        return bool(w.get('owner') in coils and w.get('mechanical')=='no'
                    and bodies.get(w['owner'],{}).get('article') and len(w.get('pins') or [])==2)
    good=bool(assigned(wire) and arm.get('kind')=='latch' and power.get('self_hold')
              and wire['id'] in power['points'] and wire['drive']==wire['output']==n
              and plan['proof']['inductive'] and c.get('trigger')==c.get('request') and enables
              and all(assigned(q) and q['id']!=wire['id'] for q in enables))
    return dict(signal=n,coil=owner,holding=wire.get('id'),start_contacts=[q['id'] for q in enables],
                assigned=good,stable=plan['proof']['solver'],timing_assessed=False,physical_approval=False)


def signal_contact(d,card,w,device,catalogue):
    """Bind an operator's contact module by physical pole, not its actuator colour."""
    article=(device or {}).get('article')
    if device and device.get('category')=='button':
        slots=[s for a in d.get('operator_assemblies',()) if a['owner']==w['owner']
               for s in a['slots'] if s['number']==w['group_no']
               and len(w.get('pins') or ())==2 and s['pins'][0]==w['pins'][0] and w['pins'][1] in s['pins'][1:]]
        article=slots[0]['article'] if len(slots)==1 else None
    q=catalogue.get(article)
    status=limits(card,device)
    if q:
        volts,ma=card['approx_v'],card['approx_ma']
        if volts>q.get('upper_dc_v',volts) or ma>q.get('upper_ma',ma):status='above'
        elif 'test_points_v_ma' in q:
            # Neither the minimum at one voltage nor the test for reliability
            # is an unconditional rating at another operating point.
            if status!='below':
                status=('reference' if any(volts>=u and ma>=i for u,i in q['test_points_v_ma'])
                        else 'unknown')
        elif status!='below':
            status=('below' if volts<q['minimum_v'] or ma<q['minimum_ma']
                    or volts*ma<q.get('minimum_mw',0) else 'nominal')
    return dict(status=status,article=article,pins=w.get('pins'),owner=w['owner'],
                source=(q or {}).get('source') or (device or {}).get('basis'),
                peak_proven=False,physical_approval=False)


def assign_inputs(d,arms=()):
    all_cards=interfaces()
    selected=[cell for cell in d.get('cell_plan',()) if (cell.get('device') or {}).get('article') in all_cards]
    if not selected:return
    circuits={c['signal']:c for c in d['circuits']}
    wires={p['id']:p for p in d['wire_contacts']}
    hardware={p['id']:p for p in d['bodies']}
    protected={q['signal']:q for q in arms}
    from .panel_technology import devices
    catalogue={k:p for p in devices().get('signal_contact_data',()) for k in p['articles']}
    by_signal={c['signal']:c for c in d['cell_plan']}
    rows=[]
    for cell in selected:
        card=all_cards[cell['device']['article']]
        r=input_assignment(d,circuits[cell['signal']],cell,card,wires)
        if r['needs_guard'] and r['signal'] in protected:
            r['release']=assigned_arm(d,circuits[r['signal']],protected[r['signal']],wires,
                                      hardware,by_signal,circuits)
        rows.append(r)
        r['contacts']={p:signal_contact(d,card,wires[p],hardware.get(wires[p]['owner']),catalogue)
                       for p in r['branches']}
        r['thresholds']={k:v['status'] for k,v in r['contacts'].items()}
    ensure(independent(d,rows),'Вход таймера имеет силовую подпитку либо объединены независимые общие точки')
    counts=Counter(k for q in rows for k in q['thresholds'].values())
    summary=dict(devices=len(rows),contacts=sum(counts.values()),isolated=True,thresholds=dict(counts),
        missing_pin=[x for q in rows for x in q['missing_pin']],
        release_guard_required=sum(q['needs_guard'] for q in rows),
        release_guard_assigned=sum(bool(q.get('release',{}).get('assigned')) for q in rows),
        unresolved_output=sum(not q['input_ready'] for q in rows),
        physical_approval=False)
    d['timer_wiring']=dict(rows=rows,summary=summary,receipt=digest([rows,summary]))
    return summary
