"""Separate pickup/hold demand and energy constraints, independent of the approved envelope."""
from math import isclose
import simpy
from .common import ensure


def replay(capacity,initial,duration,idle,peak,boost,gap,replenishment):
    """Integrate event by event, including zero duration, depletion and charge clipping."""
    env=simpy.Environment()
    slices=[]
    def run():
        value=initial
        for seq in (1,2):
            used=0
            elapsed=0
            for rate,dt in [(peak,boost),(idle,duration-boost)]:
                if dt<=0:continue
                dt_supply=min(dt,max(value,0)/rate)
                used+=dt_supply*rate
                value=max(0,value-rate*dt_supply)
                elapsed+=dt_supply
                yield env.timeout(dt)
            slices.append(dict(cycle=seq,end_s=env.now,used_j=used,remaining_j=value,
                               served_s=elapsed,met=elapsed+1e-8>=duration))
            if seq==1:
                yield env.timeout(gap)
                value=min(capacity,value+gap*replenishment)
    env.process(run())
    env.run()
    ensure(len(slices)==2,'Нет пары циклов')
    return slices


def bound(capacity,initial,duration,idle,peak,gap,charge):
    """Tight total time at the maximum rate per identical blackout.

    For demand E, both cycles require E <= E0, E <= C and 2E <= E0 + R.
    This follows directly by substituting the clipped recovery min(C,E0-E+R).
    """
    ensure(0<=initial<=capacity and 0<idle<=peak and duration>0 and gap>=0 and charge>=0,
           'Ошибочные пределы расчёта накопителя')
    ceiling=min(initial,capacity,(initial+gap*charge)/2)
    def duration_cap(value):
        if value<idle*duration-1e-7:return None
        if peak==idle:return duration
        return min(duration,max(0,(value-idle*duration)/(peak-idle)))
    first=duration_cap(initial);both=duration_cap(ceiling)
    trace=replay(capacity,initial,duration,idle,peak,both or 0,gap,charge)
    ensure(all(item['met'] for item in trace)==(both is not None),'Не совпал расчёт граничной длительности')
    exceeded=None
    if both is not None and duration-both>.001:
        exceeded=replay(capacity,initial,duration,idle,peak,both+.001,gap,charge)
        ensure(not all(item['met'] for item in exceeded),'Не воспроизведено превышение энергетической границы')
    return dict(first_s=first,each_s=both,limit_j=ceiling,charge_w=charge,simulation=trace,
                plus_ms=exceeded,always=both==duration)


def calculate(episode,hold,peak):
    t=episode['duration_s'];gap=episode['recovery_s']
    available=episode['available_j'] if episode['bus_intact'] else 0
    initial=available*episode['initial']
    charge=episode.get('recovery_w')
    lower=bound(available,initial,t,hold,peak,gap,charge or 0)
    upper=lower if charge is not None or not gap else bound(available,initial,t,hold,peak,gap,available/gap)
    minimum=hold*t
    missing=max(0,2*minimum-initial)
    possible=initial>=minimum and (gap>0 or not missing)
    rate=missing/gap if possible and gap else 0 if possible else None
    status=('energy_low' if upper['each_s'] is None else 'within' if lower['always']
            else 'needs_recovery' if lower['each_s'] is None else 'needs_pickup')
    return dict(id=episode['id'],bank=episode['bank'],first_j=initial,capacity_j=available,
        gap_s=gap,duration_s=t,original=episode.get('passed'),ref=episode.get('ref'),charge_known=charge is not None,
        hold_min_recovery_w=rate,repeat_hold_j=2*minimum,repeat_peak_j=2*peak*t,lower=lower,upper=upper,
        constraint=status,physical_approval=False)


def traces(data,m,eta,pull,hold):
    """Recorded commands constrain a model interval. No inferred coil time from mechanical travel."""
    keys=data.get('frame_signals',())
    pair={d['id'] for d in m['duties'].values() if d.get('pair_resource')}
    feeds={v['strategy']:n for n,v in m['logic'].items() if v.get('target') in pair and
           v.get('strategy') in ('main','reserve')}
    if len(feeds)!=2 or not set(feeds.values())<=set(keys):return []
    pos=[keys.index(k) for k in sorted(feeds.values())]
    frames={x['seq']:bytes.fromhex(x['flags']) for x in data.get('frames',())}
    answer=[]
    for run in data.get('backup_traces',()):
        floor=ceiling=integral=span=0
        steps=[]
        for x in run['samples']:
            frame=frames[x['seq']]
            if any(frame[i] not in (0,1) for i in pos):return []
            dt=(x['end']-x['t'])/1000
            active=sum(frame[i] for i in pos)
            # Other terms, including any design margin above pull, remain unchanged.
            if x['rate']==0:continue
            base=x['rate']-pull/eta
            if dt<0 or base<-.00001:raise ValueError('Несогласованный интервал резерва')
            pmin=base+hold*active/2/eta
            pmax=base+pull*active/2/eta
            floor+=pmin*dt;ceiling+=pmax*dt;integral+=x['rate']*dt
            span+=dt
            if not steps or steps[-1]['active']!=active:
                steps.append(dict(t=x['t'],seq=x['seq'],active=active))
        ensure(isclose(integral,run['kj']*1000,abs_tol=.012),'Расход разошёлся с исходным интегралом')
        answer.append(dict(id=run['id'],duration_s=span,interrupted=run['lost'],complete=run['sufficient'],
            hold_j=round(floor,4),pull_j=round(ceiling,4),input_j=round(integral,4),commands=steps))
    return answer


def examine(it,m,data):
    sizes=data.get('battery_selection',{})
    if not sizes.get('selected') or 'pair_pull_w' not in sizes:return
    q=m['measures']['BUFFER']['values']
    eta=q['ETA'];max_w=sizes['max_w']
    pull,hold=sizes['pair_pull_w'],sizes['pair_hold_w']
    if not 0<eta<=1 or not 0<=hold<=pull<=q['KM_W'] or max_w<=0:return
    idle=max_w-(pull-hold)/eta
    if idle<=0:return
    catalogue={x['id']:x for x in data['reserve_options']}
    outcomes={r['id']:r for r in data['contract_results'] if r['kind']=='store_cycle' and not r['retired']}
    cases=[]
    for c in it.get('contracts',()):
        if c['id'] not in outcomes:continue
        opt=catalogue.get(c['bank'])
        if not opt or opt.get('units',1)!=c['units']:continue
        available=opt['available']*(c['units']-c['lost_units'])/c['units']
        cases.append(dict(calculate(dict(c,available_j=available,passed=outcomes[c['id']]['passed']),idle,max_w),
                          applied=opt['chosen'],eligible=opt['eligible']))
    if not cases:return
    journal=traces(data,m,eta,pull,hold)
    return dict(article=sizes['disconnect'],hold_w=idle,peak_w=max_w,unit_hold_w=hold/2,
                unit_pull_w=pull/2,efficiency=eta,cycles=cases,traces=journal,qualified=False,
                scope='Другие потребители сохранены. Длительность пускового потребления катушек и условия заряда требуют измерения.')
