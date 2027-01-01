"""Show a computed physical quantity alongside a declared measurement.

A primary current is not a reading. Rows never populate command data,
a selector position, meter register, protocol, quality bit, or acceptance.
"""
from collections import defaultdict


def taps(data,line):
    entries=[q for q in data.get('service_metering',{}).get('rows',()) if q['duty']==line]
    if len(entries)!=1 or not entries[0]['matched']:return
    row=entries[0]
    if len(row['conductors'])!=4 or {x['phase'] for x in row['conductors']}!={'L1','L2','L3','N'}:return
    for conductor in row['conductors']:
        if not conductor['matched'] or [tuple(k) for k in conductor['origins']]!=[(row['entry'],conductor['phase'])]:return
    return row


def primary(data,entry):
    power=data.get('rated_power',{})
    if not power.get('sources_operating') or power.get('errors'):return
    by_phase=defaultdict(list)
    for q in data.get('ct_circuits',()):
        if q['service']!=entry or not q.get('primary_source') or not q.get('points'):continue
        by_phase[q['phase']].append(q)
    result=[]
    for phase,items in sorted(by_phase.items()):
        # Several independent meters on the same primary conductor.
        # Only the unique current before their different ratios is shared.
        def key(row):
            source=row['primary_source']
            return (source['index'],source['tag'],source['phase'],row['points'],
                    row['low']['primary_a'],row['high']['primary_a'])
        if len({key(q) for q in items})!=1:return
        one=items[0]
        src=one['primary_source']
        axis=src['phase']
        if phase!='L'+str(axis+1) or axis not in (0,1,2):return
        result.append(dict(phase=phase,devices=sorted({q['device'] for q in items}),
                           tag=src['tag'],index=src['index'],points=one['points'],
                           low_a=one['low']['primary_a'],high_a=one['high']['primary_a'],
                           at_low=one['low']['index'],at_high=one['high']['index']))
    if [q['phase'] for q in result]!=['L1','L2','L3']:return
    if len({(q['tag'],q['index'],q['points']) for q in result})!=1:return
    return result


def basis(data,profile,item):
    line=item.get('line')
    unit=item.get('unit')
    out=dict(unit=unit,line=line,quantity=item.get('quantity'),mode='unbound',
             readback=False,transmitted=False,physical_approval=False)
    if item['role']=='setpoint':
        load=data.get('service_load',{})
        config=load.get('config',{})
        keys=[key for key,dest in config.get('outlets',{}).items() if dest==profile['interface']
              and key in config.get('permits',()) and any(p['signal']==key and
                  p['role']=='permission' and p.get('mapped') for p in profile['points'])]
        if (len(keys)==1 and unit in ('A','А') and item.get('quantity') in ('Ток','Current')
                and load.get('summary',{}).get('matched') is True):
            rates=sorted({r['unit'] for r in load.get('groups',()) if r.get('available',0)>0})
            if rates:out.update(mode='load_points',rates_a=rates,permission=keys[0])
        return out
    if not line or item['role']!='measurement':return out
    if unit in ('кВт·ч','kWh','kW·h'):
        # Distinct load points have no common time base.
        out.update(mode='energy_no_series')
        return out
    if (item.get('basis') or {}).get('id')!=line:return out
    tap=taps(data,line)
    if unit in ('A','А') and item.get('quantity') in ('Ток','Ток по фазам','Current','Phase currents'):
        if tap is None and (not item['basis'].get('ct') or set(item['basis'].get('phases',()))!={'L1','L2','L3'}):return out
        entry=tap['entry'] if tap else line
        if phases:=primary(data,entry):
            out.update(mode='line_current',entry=entry,phases=phases,
                       via='tap' if tap else 'entry')
    if unit in ('В','V') and item.get('quantity') in ('Напряжение','Voltage') and tap:
        power=data.get('rated_power',{})
        if (not power.get('sources_operating') or power.get('errors') or
                not power.get('line_v') or not power.get('voltage_v')):return out
        out.update(mode='nominal_voltage',entry=tap['entry'],before=tap['before'],
                   line_v=power['line_v'],phase_v=power['voltage_v'],
                   nodes={x['phase']:x['node'] for x in tap['conductors']})
    return out
