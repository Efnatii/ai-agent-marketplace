"""Rated secondary loops and the calculated current through their primary arcs.

No device reading is assigned from the existence of a pick-up. The current
series is a prediction for an ideal ratio, distinct from the burden at the
nameplate current. No input connection or register mapping is created here.
"""
from collections import defaultdict
import math

from .common import ensure
from .panel_protection import channels


def primary(channel,network,model,refs):
    """Find the monitored current through an unbranched sequence of series sensors."""
    service=channel['service']
    duty=model['duties'][service]
    arc={q['id']:q for q in network['arcs']}
    start=arc[channel['arc']]
    tag=duty.get('tag')
    if (duty.get('phase')!='3L' or channel['phase'] not in ('L1','L2','L3') or
        duty.get('class')!='entry' or not tag or refs.count(tag)!=1):
        return None
    breaker=[g for g in network['devices'] if g.get('service')==service
             and g.get('kind')=='breaker' and g.get('label')==tag]
    if len(breaker)!=1:return None
    incident=defaultdict(list)
    for e in network['arcs']:
        for n in ('left','right'):incident[e[n]].append(e)
    electrical=[start]
    current=start
    while True:
        # A lateral tap invalidates equality of currents even if IDs match.
        junction=incident[current['left']]
        if len(junction)!=2:return None
        upstream=next((e for e in junction if e['right']==current['left']),None)
        if not upstream or upstream in electrical:return None
        if upstream['pole']!=start['pole'] or upstream['service']!=service:return None
        electrical.append(upstream)
        if upstream['device']==breaker[0]['id']:break
        if upstream.get('kind')!='current_sensor' or upstream.get('gate'):return None
        current=upstream
    return dict(tag=tag,phase=start['pole']-1,index=refs.index(tag),
                route=[z['id'] for z in reversed(electrical)])


def rated(model,network,data):
    loops=[s for s in model.get('measures',{}).values() if s['category']=='ct_loop']
    readings=channels(model,network,loops,{},rated_only=True)
    if not readings:return None
    samples=data.get('electrical',())
    refs=data.get('electric_meta',{}).get('refs',[])
    names={z['id']:z.get('title') for z in loops}
    records=[]
    for row in readings:
        tag=primary(row,network,model,refs)
        s=row['scale']
        valid=bool(s and min(s)>0 and row.get('ratio_match') is not False)
        holder=dict(row,primary_source=tag,label=names.get(row.get('test')),points=0,
                    approval=False,physical_approval=False,readback=False,estimate_only=True,
                    bound_positive=bool(row.get('minimum_va',0)>0),
                    known_loop='test'in row,high=None,low=None)
        records.append(holder)
        if not valid or not tag or not samples:continue
        def rate(pair):
            index,point=pair
            phase=point['phases'][tag['index']][tag['phase']]
            ensure(type(phase) in (float,int) and math.isfinite(phase) and phase>=0,
                   'Нет действующего тока фазы')
            return dict(index=index,primary_a=phase,secondary_a=round(phase*s[1]/s[0],8),
                     **{k:point[k] for k in ('mode','profile','family','unit','area') if k in point})
        points=[rate(pair) for pair in enumerate(samples) if pair[1].get('allowed')]
        if not points:continue
        by=lambda q:q['primary_a']
        holder.update(points=len(points),low=min(points,key=by),high=max(points,key=by))
    idents={(z['service'],z['phase'],z['channel']) for z in records}
    ensure(len(idents)==len(records),'Одна вторичная цепь назначена дважды')
    return dict(rows=sorted(records,key=lambda z:(z['service'],z['channel'],z['phase'])),
         summary=dict(series=len(records),devices=len({r['device'] for r in records}),
             calculated=sum(q['points']>0 for q in records),values=sum(q['points'] for q in records),
             within=sum(r['passed'] is True for r in records),outside=sum(r['passed'] is False for r in records),
             unknown=sum(r['passed'] is None for r in records),assumed=sum(bool(r.get('estimated')) for r in records),
             positive_lower=sum(r['bound_positive'] for r in records),measured=False,approval=False,
             domain='nominal_secondary_burden_and_ideal_current'))
