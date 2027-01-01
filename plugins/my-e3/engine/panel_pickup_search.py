"""Joint diagnostic for radial downstream pickups and long delays.

Does not write protection settings. A nominal step, a pair of conventional
test points, a cold time-curve sample and type-pair coordination are kept
separate. Other settings and all original load cases stay in the comparison.
"""
from .panel_grading import profiles,plate,intervals
from .panel_loaded_grading import study


def envelope(up,down,magnitude):
    """All-pole conventional test. No implication for partial or fault load."""
    factor=down['trip_a']/down['ir']
    cap=up['no_trip_a']/factor
    comparable=up['conventional_s']==down['conventional_s'] and up['series']==down['series']
    return dict(up=up['id'],down=down['id'],common_basis=comparable,span_s=up['conventional_s'],
                no_trip_a=up['no_trip_a'],trip_a=down['trip_a'],peak_a=magnitude,
                margin_a=round(up['no_trip_a']-down['trip_a'],6) if comparable else None,
                ceiling_a=round(cap,6) if comparable else None,
                no_interval=magnitude>cap if comparable else None,
                all_poles=True,companion=0,approval=False)


def candidate(device,amps):
    """Typed dial proposal only. Preserve ratios, never reuse stale amperes."""
    x=device['settings']
    ref=x['trip_a']
    spec={k:round(v*amps/ref,6) if k in ('trip_a','neutral_a','isd_a','ii_a') else v
          for k,v in x.items()}
    return plate(dict(device,settings=spec,trip=amps)),spec


def loads(series,index,labels,baseline,choice):
    """Compare identical row numbers, without deleting out-of-domain profiles."""
    ref=baseline['trip_a']
    neutral=baseline.get('neutral_a',ref)
    episodes={}
    for i,q in enumerate(series):
        y=q['family'];v=q['phases'][index]
        n=v[3]
        peak=q['peak'][index]
        # The exported peak includes N. Both poles have the same setting
        # in this study. The per-pole display has two fewer digits.
        a=peak
        frame=episodes.setdefault(y,dict(family=y,base=y in labels,count=0,exceeded=0,
             peak_a=0.,neutral_a=0.,added=0,first_added=None,first=None,normal_count=0,normal_exceeded=0))
        frame['count']+=1
        frame['peak_a']=max(frame['peak_a'],a)
        frame['neutral_a']=max(frame['neutral_a'],n)
        working=q.get('allowed') and not q.get('spare')
        if working:frame['normal_count']+=1
        if a<=choice['trip_a']and n<=choice.get('neutral_a',choice['trip_a']):continue
        frame['exceeded']+=1
        if working:frame['normal_exceeded']+=1
        if frame['first']is None:frame['first']=i
        if a<=ref and n<=neutral:
            frame['added']+=1
            if frame['first_added']is None:frame['first_added']=i
    return list(episodes.values())


def solve(records):
    """Select *studies* on leaf releases with no positive nominal step."""
    grade=records.get('trip_study',{})
    points=records.get('loaded_grading',{}).get('rows')
    if not points or not grade.get('pairs'):return
    meta=records.get('sized_meta',{})
    series=records.get('sized_electrical')
    families={q['family']for q in records.get('sized_summary',[])if q['base']}
    if not series or not families:return
    gear={q['id']:q for q in records['network']['devices']}
    plates={q['id']:q for q in grade['plates'] if not q['errors']}
    upstream={q['up']for q in grade['pairs']}
    leaves=sorted({q['down']for q in grade['pairs']}-upstream)
    selections=[]
    for key in leaves:
        if key not in plates or key not in gear:continue
        last=plates[key];label=last['label']
        if meta.get('refs',[]).count(label)!=1:continue
        index=meta['refs'].index(label)
        sources=sorted({q['up']for q in grade['pairs'] if q['down']==key})
        if not sources or any(k not in plates for k in sources):continue
        paired=[plates[k]for k in sources]
        limit=min(t['ir']for t in paired)
        if last['ir']<limit:continue
        family,card=profiles()[last['article']]
        base=gear[key]['settings']
        if base.get('neutral_a')!=base['trip_a']:continue
        if meta['limits'][index]!=base['trip_a'] or meta['neutral'][index]!=base['neutral_a']:continue
        variants=[]
        for amp in sorted(card['ir_a']):
            if amp>last['ir']:continue
            stages,proposed=candidate(gear[key],amp)
            if stages['errors']:continue
            series_rows=loads(series,index,families,base,proposed)
            main=[r for r in series_rows if r['base']]
            if not main:continue
            load=max(q['peak_a']for q in main)
            short=[dict(up=t['id'],zones=list(intervals(t,stages)),
                        delta_ms=t['short_ms'][0]-stages['short_ms'][1])for t in paired]
            why=[]
            extra=sum(q['added']for q in series_rows)
            if extra:why.append('new_overload')
            if any(q['exceeded']for q in main):why.append('base_load')
            if amp>=limit:why.append('nominal_step')
            if any(q['delta_ms']<=0 for q in short):why.append('short_time')
            trial=None
            if not why or amp==last['ir']:
                group={**plates,key:stages}
                outcome=study(dict(plates=list(group.values())),points)
                trial=outcome.get('schedule')if outcome else None
                if not trial or not trial.get('eligible'):why.append('no_long_schedule')
            comparison=[envelope(t,stages,load)for t in paired]
            variants.append(dict(amp=amp,baseline=amp==last['ir'],settings=proposed,
                sample_reserve=round(amp-load,6),loads=series_rows,added=extra,
                exceeded=sum(q['exceeded']for q in series_rows),
                all_poles=comparison,short=short,schedule=trial,screen=why,approval=False))
        feasible=[q for q in variants if not q['screen']]
        pick=max(feasible,key=lambda q:q['amp'],default=None)
        selections.append(dict(leaf=key,label=label,parents=sources,original=last['ir'],article=last['article'],
            references=family.get('sources',[]),variants=variants,
            proposal=pick['amp']if pick else None,pending=['fault_at_load','inrush','thermal_history',
                'preheating','curve_scatter','cable','type_pair','authorization'],applied=False))
    if not selections:return
    return dict(choices=selections,summary=dict(leaves=len(selections),
            options=sum(len(t['variants'])for t in selections),suggestions=sum(t['proposal']is not None for t in selections),
            compatible=sum(not v['screen'] for t in selections for v in t['variants']),
            applied=False,approval=False))
