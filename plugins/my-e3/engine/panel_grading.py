"""Engineering diagnostics for electronic overcurrent stages.

The time of the trip unit is not the clearing time. The radial, common-current
case below is purposely kept separate from certified type-pair tables and
from the actual prospective fault at any downstream end.
"""
from functools import lru_cache
import json

import z3

from .common import ROOT,ensure


@lru_cache(None)
def profiles():
    cfg=json.loads((ROOT/'resources'/'catalogues'/'protection-profiles.json').read_text('utf-8'))
    ensure(cfg['version']==1,'Неизвестный формат уставок защиты')
    return {sku:(family,meta) for family in cfg['series'] for sku,meta in family['articles'].items()}


def band(nominal,pct):
    return [round(nominal*(1+s*pct/100),7) for s in (-1,1)]


def plate(device):
    sku=device.get('candidate')
    record=profiles().get(sku)
    if not record:return
    family,article=record
    raw=device.get('settings') or {}
    errors=[]
    if not all(device.get(k)==v for k,v in (('curve',family['kind']),('poles',family['poles']),
                                             ('amps',article['rated_a']))):errors.append('execution')
    if raw.get('rated_amps')!=article['rated_a']:errors.append('rated')
    ir=raw.get('trip_a')
    if ir!=device.get('trip') or ir not in article['ir_a']:errors.append('setting')
    if raw.get('tr_s') not in family['long_s']:errors.append('long')
    if raw.get('tol_pct')!=family['threshold_tolerance_pct']:errors.append('tolerance')
    choices={int(k):v for k,v in family['short_ms'].items()}
    delay=round(1000*raw.get('tsd_s',0),7)
    if delay not in choices:errors.append('delay')
    if not ir or raw.get('isd_a') not in [ir*f for f in family['short_multipliers']]:errors.append('short')
    if not ir or raw.get('ii_a') not in [ir*f for f in family['instant_multipliers']]:errors.append('instant')
    from .panel_rules import VOLTAGES
    result=dict(id=device['id'],label=device['label'],article=sku,series=family['name'],
                voltage=VOLTAGES.get(device.get('domain')),
                errors=errors,disputed=article['ii_disputed'],approval=False)
    if errors:return result
    tol=raw['tol_pct']
    conv=family['conventional']
    return dict(result,ir=ir,no_trip_a=round(conv['no_trip']*ir,7),trip_a=round(conv['trip']*ir,7),
                conventional_s=conv['span_s'],reference_a=ir*family['long_multiple'],
                long_ms=band(raw['tr_s']*1000,family['long_tolerance_pct']),
                short_a=band(raw['isd_a'],tol),instant_a=band(raw['ii_a'],tol),
                largest_instant_a=band(ir*max(family['instant_multipliers']),tol)[1],
                choices=choices,delay=int(delay),short_ms=choices[delay],
                instant_ms=[0,family['instant_limit_ms']],zone=family['zones'],
                thermal_memory_s=family['thermal_memory_s'])


def delay_at(p,amps):
    # Exclusive band interiors. Equality with a threshold is not an allowance.
    if amps>p['instant_a'][1]:return 'instant',p['instant_ms']
    if amps<=p['short_a'][1]:return 'unknown',None
    if amps<p['instant_a'][0]:return 'short',p['short_ms']
    return 'either',[0,max(p['instant_ms'][1],p['short_ms'][1])]


def intervals(up,down):
    cut=sorted({n for p in (up,down) for k in ('short_a','instant_a') for n in p[k]})
    for a,z in zip(cut,cut[1:]+[None]):
        at=(a+z)/2 if z is not None else a+1
        first,t1=delay_at(up,at)
        last,t2=delay_at(down,at)
        shift=t1[0]-t2[1] if t1 and t2 else None
        yield dict(min_a=a,max_a=z,up=first,down=last,up_ms=t1,down_ms=t2,delta_ms=shift,
                   status='open' if shift is None else 'separated' if shift>0 else 'overlap')


def relation(r,a,b,faults):
    nominal=None
    if a['reference_a']==b['reference_a']:
        nominal=dict(at_a=a['reference_a'],up_ms=a['long_ms'],down_ms=b['long_ms'],
                     delta_ms=a['long_ms'][0]-b['long_ms'][1])
    bands=list(intervals(a,b))
    tests=[]
    for f in faults:
        if f['voltage']!=a['voltage'] or f['voltage']!=b['voltage']:continue
        # A busbar withstand or reference level is not a calculated maximum
        # at a branch end. Use it only as a boundary sensitivity experiment.
        amps=f['amps']
        tests.append(dict(f,instant_reachable=amps>max(a['instant_a'][1],b['instant_a'][1]),
             all_instant=amps>max(a['largest_instant_a'],b['largest_instant_a']),
             location_verified=False))
    return dict(up=a['id'],down=b['id'],first=a['label'],last=b['label'],
                path_count=len(r['paths']),radial=sum(t['radial'] for t in r['paths']),
                common_point=nominal,short_delta_ms=a['short_ms'][0]-b['short_ms'][1],
                instant_possible_above_a=min(a['instant_a'][0],b['instant_a'][0]),
                both_possible_above_a=max(a['instant_a'][0],b['instant_a'][0]),
                both_certain_above_a=max(a['instant_a'][1],b['instant_a'][1]),
                common_window=bands,reference_tests=tests,approval=False,
                disputed=a['disputed'] or b['disputed'],refs=r.get('refs',[]))


def schedule(plates,pairs):
    """Discrete, global short-time coordination only. Never change current or hardware."""
    if not pairs:return
    names=sorted({e[k]for e in pairs for k in ('up','down')})
    opt=z3.Optimize()
    opt.set(timeout=1800)
    variables={k:z3.Int('delay.'+k) for k in names}
    margin=z3.Int('grade.minimum')
    for k,var in variables.items():
        opt.add(z3.Or(*(var==t for t in plates[k]['choices'])))
    def bound(k,index):
        return z3.Sum([z3.If(variables[k]==t,z[index],0) for t,z in plates[k]['choices'].items()])
    for r in pairs:
        opt.add(margin<=bound(r['up'],0)-bound(r['down'],1))
    current=min(plates[x['up']]['short_ms'][0]-plates[x['down']]['short_ms'][1] for x in pairs)
    # First require a positive worst-case time gap if feasible. Preserve
    # already compatible values before looking at additional margin.
    opt.maximize(z3.If(margin>0,1,0))
    opt.maximize(z3.If(margin>0,0,margin))
    opt.minimize(z3.Sum([z3.If(v==plates[k]['delay'],0,1) for k,v in variables.items()]))
    opt.maximize(margin)
    for k in names:opt.minimize(variables[k])
    decision=opt.check()
    if decision!=z3.sat:return dict(state=str(decision),applied=False,current_ms=current)
    model=opt.model()
    selected={k:model.eval(v).as_long()for k,v in variables.items()}
    delta=min(plates[x['up']]['choices'][selected[x['up']]][0]
              -plates[x['down']]['choices'][selected[x['down']]][1] for x in pairs)
    ensure(delta==model.eval(margin).as_long(),'Расхождение независимого расчёта времени')
    return dict(state='ordered'if delta>0 else 'conflict',current_ms=current,proposed_ms=delta,
                changes={k:dict(old=plates[k]['delay'],trial=v) for k,v in selected.items()
                         if v!=plates[k]['delay']},nodes=len(selected),applied=False,
                scope='Выдержки в режиме t=k. При мгновенной отсечке это упорядочение не действует.')


def study(model,net,adjacent):
    known={}
    for d in net['devices']:
        p=plate(d)
        if p:known[p['id']]=p
    if not known:return
    supported={k:p for k,p in known.items()if not p['errors']}
    references=[]
    for name,q in sorted(model.get('measures',{}).items()):
        v=q.get('values',{})
        if not all(type(v.get(k)) in (int,float) and v[k]>0 for k in ('FAULT_KA','FAULT_S','VL')):continue
        references.append(dict(id=name,amps=v['FAULT_KA']*1000,seconds=v['FAULT_S'],voltage=v['VL'],refs=q['refs']))
    pairs=[]
    for r in adjacent:
        a=supported.get(r['first'])
        b=supported.get(r['last'])
        if a and b:pairs.append(relation(r,a,b,references))
    return dict(plates=list(known.values()),pairs=pairs,schedule=schedule(known,pairs),
                references=[p['sources'] for p in {v['series']:profiles()[v['article']][0]for v in known.values()}.values()],
                unmodelled=len(adjacent)-len(pairs),unsupported=[k for k,q in known.items() if q['errors']],
                approval=False,scope='Один и тот же фазный ток через оба аппарата без преднагрева. '
                'Интервалы открыты. Время гашения, другие нагрузки и основания для гарантий указываются отдельно. '
                'Для T250 на 100 А строка Ii в таблице В.4 расходится с каталогом. Отсечка расчётная.')
