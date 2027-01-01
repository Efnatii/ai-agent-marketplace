"""Physical power inlets and control terminals of selected equipment.

Keep the rated operating estimate separate from the acceptance envelope.
A nameplate maximum is not a measured load. Neither a contact closing time
nor a reference surge at a different voltage is an inrush specification.
"""
from collections import Counter, defaultdict
from math import isclose
from .panel_rules import VOLTAGES
from .panel_technology import devices


def find(index, article, use, line):
    if not line or not line.get('found') or len(set(line.get('pair', ()))) != 2:
        return None
    domain=line.get('domain','')
    voltage=VOLTAGES.get(domain)
    if not voltage:
        return None
    candidates=[c for c in index if c['article']==article and c['use']==use
                and c['ac']==domain.startswith('AC') and c['supply'][0]<=voltage<=c['supply'][1]]
    return candidates[0] if len(candidates)==1 else None


def assign(m,data,components):
    """Resolve only selected devices and routed isolated interfaces.

    Explicit loads are immutable. Unrouted or conflicting pairs keep their
    original demand and a pending review. Group by instance, never by SKU.
    """
    from .panel_motion import plan
    inventory=devices().get('actuator_loads',[])
    resources=m.get('resources',{})
    lines=data.get('supply_map',{})
    items={u['id']:dict(u) for u in components}
    if len(items)!=len(components):
        raise ValueError('Дважды задан потребитель одной цепи')
    pending=[]
    ports=[]
    drives=data.get('motor_interfaces',[])
    count=Counter(u['duty'] for u in drives)
    by_terminal=Counter(n for d in drives for n in d.get('commands',{}).values())
    for drive in drives:
        host=drive['duty']
        commands=drive.get('commands',{})
        feed=drive.get('feed')
        line=lines.get(feed,{})
        card=find(inventory,drive.get('article'),'isolated_shared_common',line)
        def issue(reason):
            pending.append(dict(host=host,supply=feed,reason=reason,commands=commands))
        if not card or not drive.get('mapped') or not drive.get('routed') or not drive.get('proof'):
            issue('interface')
            continue
        pins=card['power_pins']
        if (count[host]!=1 or set(commands)!={'close','open'} or
            any(by_terminal[k]!=1 for k in commands.values()) or
            drive['manual']!=card['sha256'] or drive['pins'].get('power')!=pins or
            drive.get('power')!=dict(zip(pins,line['pair'])) or
            any(drive['pins'].get(key)!=v for key,v in card['pins'].items())):
            issue('pin_or_owner_conflict')
            continue
        demands=['LOAD.'+s for s in commands.values()]
        if any(k not in items or items[k]['ma'] is not None for k in demands):
            issue('explicit_or_missing_load')
            continue
        if any(m['logic'].get(key,{}).get('target')!=host or
               m['logic'][key].get('strategy')!=role for role,key in commands.items()):
            issue('foreign_command')
            continue
        for role,key in sorted(commands.items()):
            item=items.pop('LOAD.'+key)
            ports.append(dict(host=host,command=key,role=role,supply=item['supply'],feed=feed,
                              pair=[drive['common'],drive[role]],power=drive['power'],
                              article=card['article'],proof=drive['proof'],
                              current_ma=drive['switches']['current_ma'],verified=False))
        # Do not infer end of charging of a spring from the command falling.
        # Reserve one operating allowance whenever the power inlet is live.
        name='ACTUATOR.'+host
        items[name]=dict(id=name,kind='drive',signal=feed,supply=feed,invert=False,
                         ma=None,pickup_ma=None,pickup_ms=None,verified=False,basis=card['manual'],
                         owner=host,commands=commands,plate=card,
                         allowance_ma=card['operating_limit_ma'],value_kind='operating_limit')
    for c in items.values():
        if c['kind']!='timer' or c['ma'] is not None:continue
        resource=resources.get(c['basis'],{})
        line=lines.get(c['supply'])
        card=find(inventory,resource.get('article'),'timer',line)
        if card and resource.get('category')=='time_unit':
            c.update(plate=card,value_kind='estimate',allowance_ma=1000*card['approx_va']/VOLTAGES[line['domain']])
    network=data.get('network',{})
    units={u['id']:u for u in network.get('devices',[])}
    gates=defaultdict(set)
    for arc in network.get('arcs',[]):
        if arc.get('gate') and arc.get('device'):gates[arc['gate']].add(arc['device'])
    for (duty,role),action in plan(m).items():
        if len(action['commands'])!=1 or len(action['keys'])!=1:continue
        resource=resources.get(action['card'],{})
        article=resource.get('article')
        if not article:continue
        cmd=next(iter(action['commands'].values()))
        c=items.get('LOAD.'+cmd)
        if not c or c['ma'] is not None:continue
        line=lines.get(c['supply'],{})
        card=find(inventory,article,'switch_response',line)
        hosts=gates.get(action['keys'][0],set())
        if not card:continue
        instance=units.get(next(iter(hosts)),{})if len(hosts)==1 else {}
        if (not instance or instance.get('service')!=duty or instance.get('kind')!='contactor'
                or instance.get('candidate') not in (None,article)):
            pending.append(dict(host=duty,reason='power_path',supply=c['supply'],command=cmd))
            continue
        volts=VOLTAGES[line['domain']]
        if card.get('hold_w'):
            if (instance.get('holding_w') not in (None,card['hold_w']) or
                    instance.get('pickup_w') not in (None,card['pull_w'])):
                pending.append(dict(host=duty,reason='rating_conflict',supply=c['supply'],command=cmd))
                continue
            c.update(allowance_ma=1000*card['hold_w']/volts,
                     start_reference_ma=1000*card['pull_w']/volts,value_kind='rated')
        elif 'hold_va'in card.get('reference',{}):
            ref=card['reference']
            if isclose(volts,ref['voltage']):
                c.update(allowance_ma=1000*ref['hold_va']/volts,
                         start_reference_ma=1000*ref['pull_va']/volts,value_kind='reference')
            else:c.update(value_kind='other_voltage')
        c.update(plate=card,owner=instance['id'])
    for rec in data.get('release_motion',data.get('service_release',[])):
        c=items.get('LOAD.'+rec['signal'])
        if not c or c['ma'] is not None or not rec['same_supply'] or len(rec['profile'])!=1:continue
        p=rec['profile'][0]
        line=lines.get(c['supply'],{})
        if not line.get('found') or line['pair']!=rec['actual'] or not p.get('fits_declared_aux'):continue
        if not p.get('max_va_exclusive') or VOLTAGES[line['domain']]!=p['service_v']:continue
        c.update(plate=dict(article=p['profile'],manual=p['manual'],max_va_exclusive=p['max_va_exclusive']),
                 value_kind='option_limit',owner=rec['duty'],
                 allowance_ma=1000*p['max_va_exclusive']/p['service_v'])
    return list(items.values()),ports,pending
