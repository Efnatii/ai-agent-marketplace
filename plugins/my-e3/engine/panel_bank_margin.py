"""Size identical reserve modules against gaps and a cold source.

The inventory is a search domain, not an edit. Trials involving more
modules retain their original electrical constraints and the original test.
Escalate topology failures separately from capacity and recharge limits.
"""
from math import ceil

from .common import ensure


def window(rule,net_w,one_j,count):
    """Energy ledger for two full intervals and no undocumented recovery."""
    healthy=max(0,count-rule['lost_units']) if rule['bus_intact']else 0
    total=one_j*healthy
    initial=total*rule['initial']
    single=net_w*rule['duration_s']
    gap=rule['recovery_s']
    first=initial-single
    final=initial-2*single
    want=0 if final>=0 else -final
    recover=None
    if first>=0 and total>=single and rule['bus_intact']:
        if not want:recover=0.
        elif gap:recover=want/gap
    obstacle=('broken_bus' if not rule['bus_intact'] else
              'no_unit' if not healthy else
              'empty' if not rule['initial'] else
              'first_interval' if first<0 else
              'no_gap' if want and not gap else
              'recovery_unverified' if want else None)
    return dict(id=rule['id'],live=healthy,interval_s=rule['duration_s'],available_j=initial,
        first_margin_j=round(first,3),both_margin_j=round(final,3),
        lower_s=round(initial/net_w,4),gap_s=gap,required_recovery_w=recover,
        energy_without_recovery=obstacle is None,obstacle=obstacle)


def indication(count,one_j,need,limits,terminals):
    """Worst admissible energy if a charging indication wire is open.

    A charging NC status and an open circuit overlap. One missing status
    can overstate availability by a whole module. No assumed conversion
    from indicated charge percentage to available output energy.
    """
    if not (limits.get('open_wire_indistinguishable') and terminals.get('charging')):return
    rows=[]
    for votes in range(1,count+1):
        for wiring,unavailable in ((0,0),(1,0),(0,1),(1,1)):
            usable=max(0,votes-wiring-unavailable)
            minimum=need/(usable*one_j) if usable else None
            rows.append(dict(votes=votes,false_reports=wiring,missing=unavailable,
                        credited=usable,required_energy_fraction=minimum,
                        possible=minimum is not None and minimum<=1,
                        observation_sufficient=False))
    return dict(channels=count,threshold=limits.get('threshold'),
        contacts=[terminals['charging'],terminals['common']],states=limits['states'],votes=rows,
        smallest_single_fault=next((v for v in range(1,count+1)if all(
            q['possible']for q in rows if q['votes']==v and q['missing']+q['false_reports']==1)),None),
        diagnostic_only=True,warning_c=limits['warning'],ambient_c=limits['ambient_c'],
        warning_possible=limits.get('warning_possible'),derate_conflict=limits.get('derate_conflict'),
        missing=['charge_to_energy_curve','continuity','common_path','device_temperature'])


def search(unit_j,unit_a,base_a,voltage,allowed,ps,stress,profiles,selected,maximum):
    ensure(unit_j>0 and unit_a>0 and base_a>=0 and voltage>0 and stress>0,'Неверные границы расчёта банка')
    result=[]
    for count in range(1,maximum+1):
        current=unit_a*count
        amps=base_a+current
        watts=amps*voltage
        checks=dict(current=amps<=ps['ampacity'],power=watts<=ps['watts'],
                    charge=current<=allowed+1e-8)
        source=checks['current'] and checks['power']
        results=[window(q,stress,unit_j,count)for q in profiles]
        result.append(dict(count=count,selected=count==selected,current_a=round(amps,6),power_w=round(watts,5),
            charging_a=round(current,6),checks=checks,within_source=source,
            within_policy=all(checks.values()),cycles=results,applied=False))
    boundaries=[]
    for i,r in enumerate(profiles):
        minimum=None
        if r['initial']>0 and r['bus_intact']:
            minimum=ceil(2*r['duration_s']*stress/(r['initial']*unit_j))+r['lost_units']
        actual=next((q for q in result if q['cycles'][i]['energy_without_recovery']),None)
        if minimum is not None and minimum<=maximum:
            ensure(actual and actual['count']==minimum,'Энергия двух циклов не совпала с перебором')
        dst=next((q for q in result if q['within_source']and q['cycles'][i]['energy_without_recovery']),None)
        ok=next((q for q in result if q['within_policy']and q['cycles'][i]['energy_without_recovery']),None)
        prior=result[selected-1]['cycles'][i]
        boundaries.append(dict(id=r['id'],required=minimum,reference=prior,ref=r['ref'],
            feasible_count=ok['count']if ok else None,
            source_only=dst['count']if dst else None,needs_policy=bool(dst and not ok),
            limitation=('topology' if not r['bus_intact'] else 'empty' if r['initial']==0 else
                        'domain' if minimum>maximum else 'source' if not dst else 'charge_limit' if not ok else None)))
    return result,boundaries


def analyse(model,data,contracts):
    group=data.get('battery_selection',{})
    bridge=data.get('buffer_paths')
    if not bridge or not group.get('selected'):return
    options=[q for q in data['reserve_options'] if q.get('chosen')]
    if len(options)!=1:return
    bank=options[0]
    count=bank.get('units',1)
    rules=[q for q in contracts if q.get('kind')=='store_cycle' and
           q['bank']==bank['id'] and q.get('units')==count]
    if not rules or not 1<=count<=8:return
    sources=[q for q in model['resources'].values() if q.get('article')==group.get('source_article')
             and q['category'] in ('source_option','reserve_source')]
    if len(sources)!=1:return
    spec=model['measures']['STORE_DESIGN']['values']
    dc=model['measures']['BUFFER']['values']
    one=bank['available']/count
    peak=group['max_w']
    standing=peak/(dc['ETA_DC']*bank['min_u'])+dc['LEAK']
    source=sources[0]['limits']
    results,bounds=search(one,bank['charging']/count,standing,bank['high_v'],
          spec['MAX_CHARGE_A'],source,peak,rules,count,8)
    reference=results[count-1]
    ensure(abs(reference['current_a']-bank['ps_a'])<.001 and abs(reference['power_w']-bank['ps_w'])<.01,
           'Проверка расходится с током источника')
    signal=indication(count,one,bank['need'],bridge['limits'],bridge['terminals'])
    stats=dict(selected=count,considered=len(results),profiles=len(bounds),
          max_by_charge=max([v['count'] for v in results if v['checks']['charge']] or [0]),
          max_by_source=max([v['count']for v in results if v['within_source']] or [0]),
          impossible_by_size=sum(row['required']is None for row in bounds),
          blocked_by_charge=sum(row['needs_policy']for row in bounds),approval=False)
    return dict(choices=results,limits=bounds,indication=signal,source=sources[0]['article'],
        article=bank['article'],basis=bridge['source'],stress_w=peak,unit_j=one,summary=stats,
        scope='Два одинаковых разряда. Запас после старения. Неизвестное восстановление принято нулевым. '
              'Сеть с исправной общей шиной рассматривается отдельно от обрыва. '
              'Ток включения, нагрев, запас по напряжению и доступная энергия требуют проверки.')
