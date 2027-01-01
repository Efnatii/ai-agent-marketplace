"""Use the timed contact when the receiving load really permits it.

Two independent clock channels are not two poles of the same relay. Only a
single maintained on-delay output on the same rail can be bound here. The
second channel, shared pause/reset, cable landing and coil inrush are not
pre-approved. The nominal minimum is a rejection test, not a certificate.
"""
from collections import defaultdict

from .common import ensure
from .panel_technology import devices
from .panel_rules import VOLTAGES


def eligible(d):
    cells={r['signal']:r for r in d.get('cell_plan',())}
    cards=devices().get('timing_outputs',())
    for name,q in sorted(cells.items()):
        selected=q.get('device') or {}
        interface=selected.get('interface',{})
        if not (selected.get('eligible') and selected.get('chosen') and
                not interface.get('mismatch') and not q.get('buffer') and not q.get('stop')):
            continue
        for card in cards:
            if (selected['article'] in card['articles'] and q['kind']==card['mode']
                and interface.get('function')==card['function']):
                yield name,q,card
                break


def propose(m,d):
    """Choose one NO when it reaches one real coil bank and no other device."""
    groups=defaultdict(list)
    for r in d['group_usage']:groups[r['drive']].append(r)
    circuits={row['signal']:row for row in d['circuits']}
    scheduled={n for pair in m['settings'].get('separate',()) for n in pair}
    chosen={}
    for n,q,card in eligible(d):
        if len(groups[n])!=1 or n in scheduled or m['logic'][n].get('target'):continue
        row=groups[n][0]
        if (row['kind']!='no' or row['source']!=q['supply'] or
            len(row['contacts'])!=1 or len(row['targets'])!=1):continue
        target=row['targets'][0]
        receiver=circuits.get(target) or {}
        # A pulse on a control input and current through an actual holding
        # coil have different limits. Do not equate either to an unknown load.
        if (not receiver.get('self_hold') or receiver['supply']!=q['supply']
            or target in scheduled or m['logic'][target].get('target')):continue
        if not any(z['driver']==target and z['start']==receiver['request'] and
                   z['supply']==q['supply'] for z in d['coils']):continue
        chosen[n]=dict(signal=n,owner=q['id'],device=q['device']['device'],supply=q['supply'],
            article=q['device']['article'],receiver=target,contact=row['contacts'][0],
            source=card['manual'],source_digest=card['sha256'],function=card['function'],
            feed=card['feed'],start=card['start'],pole=card['pole'],other=card['other'],
            minimum_ma=card['min_ma'],minimum_mw=card['min_mw'],minimum_v=card['min_mv']/1000,
            physical_approval=False)
    return chosen


def bind(entry,legs,wires,rule,physical,allocate):
    ensure(len(legs)==1 and legs[0]['points']==[entry['contact']] and
           legs[0]['kind']=='no' and legs[0]['supply']==entry['supply'] and
           legs[0]['load']==entry['receiver'],'Изменена нагрузка встроенной группы')
    allocate(entry['owner'],legs[0],1,entry['pole'])
    for wire in wires[legs[0]['pack']]:
        wire.update(mechanical='no',timed_contact=True)
    physical.append(dict(id=entry['owner'],driver=entry['signal'],source=rule['title'],
        supply='DRY',domain='DRY',category='timed_contact',group='timed_contact',
        article=entry['article'],candidate=None,coil=None,pins=[entry['contact']],assigned=1,
        capacity=1,ma=0,mm=None,make=0,release=0,groups=[entry['pole']],basis=entry['source'],
        refs=rule['refs'],parent=entry['device'],source_digest=entry['source_digest'],
        contact_min_ma=entry['minimum_ma'],contact_min_mw=entry['minimum_mw'],
        contact_min_v=entry['minimum_v'],fixed_contact=True,verified=False))


def evaluate(pack):
    direct=pack.get('integrated_timers',{})
    cards={n:(q,card) for n,q,card in eligible(pack)}
    grouped=defaultdict(list)
    hardware={r['id']:r for r in pack['bodies']}
    for coil in pack['coils']:
        grouped[coil['start']].append(coil)
    loads={r['owner']:r for r in pack.get('contact_margins',())}
    result=[]
    rules=[]
    for n,(q,card) in cards.items():
        domain=pack['supply_map'][q['supply']]['domain']
        v=VOLTAGES[domain]
        floor=max(card['min_ma'],card['min_mw']/v if domain.startswith('DC') else 0)
        assigned=direct.get(n)
        if assigned:
            ensure(assigned['owner']==q['id'] and assigned['article']==q['device']['article']
                   and not grouped.get(q['output']),'Несовместимые назначения временного выхода')
            observation=loads.get(q['id'],{})
            current=observation.get('current_ma')
            downstream=observation.get('loads',[])
            typ='direct'
        else:
            coils=grouped[q['output']]
            if not coils:continue
            downstream=[r['id'] for r in coils]
            current=(round(sum(z['ma']for z in coils),6) if
                     all(z.get('ma') is not None and z['supply']==q['supply'] for z in coils) else None)
            typ='repeaters'
            banks=sorted({hardware[k].get('allocation_key') for k in downstream if hardware[k].get('allocation_key')})
            if banks and all(hardware[k].get('allocation_key') in banks for k in downstream):
                rules.append(dict(bank=q['id'],domain=domain,loads=banks,fixed_ma=0,always_min_ma=floor))
        result.append(dict(signal=n,mode=typ,article=q['device']['article'],supply=q['supply'],function=card['function'],
            control=card['start'],load=downstream,minimum_ma=floor,current_ma=current,
            meets_nominal=None if current is None else current+1e-8>=floor,verified=False,
            measurements=['pickup_current','worst_case_voltage','contact_life','on_restore','short_reset'],
            source=card['manual']))
    ensure(set(direct)<=set(cards),'Установленный канал недоступен')
    return result,rules
