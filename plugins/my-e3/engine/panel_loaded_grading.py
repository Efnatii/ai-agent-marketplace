"""Steady companion loads for one radial cascade. Screening only.

At a downstream reference current, align the companion vector with
that phase as a conservative stress experiment. Only use the cold I²t
segment. Do not infer fault currents, thermal history or clearing times.
"""
from itertools import product
from math import sqrt
from .panel_grading import profiles


def reference(up,down,companion,tu=None,td=None):
    u=up['long_ms'][0] if tu is None else tu
    z=down['long_ms'][1] if td is None else td
    # Control point for the downstream release. Companion magnitudes
    # refer to the same phase and feed state, before a hypothetical fault.
    d=down['reference_a']
    a=d+companion
    cap=up['reference_a']*sqrt(u/z)-d
    outside=[]
    if d>=down['short_a'][0] or a>=up['short_a'][0]:outside.append('short')
    if d<down['trip_a'] or a<up['trip_a']:outside.append('overload_envelope')
    early=None if outside else u*(up['reference_a']/a)**2
    return dict(down_a=d,companion_a=round(companion,6),up_limit_a=round(a,6),
                boundary_a=round(cap,6),distance_a=round(cap-companion,6),
                cold_up_ms=round(early,3) if early is not None else None,down_ms=z,
                delta_ms=round(early-z,3) if early is not None else None,open=outside,
                accepted=None)


def schedules(plates,rows):
    """Preserve the existing pickups. Change no release merely to pass a check."""
    cases=[v for v in rows if v['base'] and v['scope']=='within']
    names=sorted({r[k] for r in cases for k in ('up','down')})
    if not names or len(names)>6:return
    menu={}
    nominal={}
    for key in names:
        p=plates[key]
        family=profiles()[p['article']][0]
        pct=family['long_tolerance_pct']/100
        menu[key]={s:(1000*s*(1-pct),1000*s*(1+pct)) for s in family['long_s']}
        nominal[key]=round(sum(p['long_ms'])/2000)
    if any(p['point']['open'] for p in cases):
        return dict(considered=0,eligible=0,reason='outside_envelope',applied=False)
    valid=[]
    symmetric=[]
    sources=sorted({q['up'] for q in cases}-{q['down']for q in cases})
    for times in product(*(menu[n]for n in names)):
        tr=dict(zip(names,times))
        reserve=min(plates[x['up']]['reference_a']*sqrt(menu[x['up']][tr[x['up']]][0]/
                    menu[x['down']][tr[x['down']]][1])-x['point']['up_limit_a']for x in cases)
        if reserve>1e-6:
            valid.append((sum(tr[n]!=nominal[n] for n in names),sum(times),-reserve,times))
            if len(sources)>1 and len({tr[n]for n in sources})==1:
                symmetric.append(valid[-1])
    candidate=None
    if valid:
        changes,_,r,pick=min(valid)
        candidate=dict(seconds=dict(zip(names,pick)),changed=changes,smallest_margin_a=round(-r,5))
    count=1
    for v in menu.values():count*=len(v)
    equal=dict(zip(names,min(symmetric)[-1]))if symmetric else None
    return dict(considered=count,eligible=len(valid),current_s=nominal,candidate=candidate,
             symmetric_s=equal,symmetric=len(symmetric),applied=False,
             scope='По одной расчётной точке каждой пары. Проверить нагрев, кабель и полное отключение.')


def study(grade,samples):
    plates={p['id']:p for p in grade.get('plates',()) if not p.get('errors')}
    rows=[]
    for row in samples:
        u,d=row['up'],row['down']
        if u not in plates or d not in plates:continue
        point=reference(plates[u],plates[d],row['background_a'])
        directional=None
        if row.get('parallel_a') is not None:
            i=point['down_a']
            total=sqrt(max(0,i*i+2*i*row['parallel_a']+row['background_a']**2))
            directional=reference(plates[u],plates[d],total-i)
            directional['vector_norm_a']=round(total,6)
            directional.pop('companion_a')
        rows.append(dict(row,point=point,directional=directional))
    if not rows:return
    points=[r for r in rows if r['base'] and r['scope']=='within']
    return dict(rows=rows,schedule=schedules(plates,rows),approval=False,base_points=len(points),
           unresolved=sum(r['point']['delta_ms'] is None for r in points),
           nonpositive=sum(1 for r in points if r['point']['delta_ms'] is not None and r['point']['delta_ms']<=0),
           scope='Холодный участок I²t при токе нижней защиты 1,5 Ir. Фоновый ток взят по той же фазе. '
                 'Для верхней границы модули сложены. Проверьте ток КЗ, нагрев и время отключения.')
