"""Event-based loads of the actual selected hardware.

Compute the sum before taking maxima. Rectangular pickup over [t,t+duration)
is used only for declared peaks. No unknown peak is certified as zero.
"""
from collections import defaultdict
from .panel_rules import VOLTAGES


def components(m,data):
    bodies={q['id']:q for q in data.get('bodies',[])}
    for coil in data.get('coils',[]):
        body=bodies[coil['id']]
        card=m['resources'].get(body.get('candidate'),{})
        a=card.get('limits',{})
        ma=coil['ma']
        peak=a.get('peak_a')
        yield dict(id=coil['id'],kind='coil',signal=coil['driver'],supply=coil['supply'],
                   invert=coil['invert'],ma=ma,pickup_ma=1000*peak if peak is not None else None,
                   pickup_ms=a.get('peak_ms'),basis=body.get('candidate'),verified=coil.get('verified',False))
    for key,q in m['logic'].items():
        if not q.get('supply'):continue
        if 'load_ma'in q or q.get('target') or q['role']=='indicator':
            yield dict(id='LOAD.'+key,signal=key,kind='load',supply=q['supply'],
                       invert=False,ma=q.get('load_ma'),pickup_ma=q.get('pickup_ma'),
                       pickup_ms=q.get('pickup_ms'),basis=q['refs'],verified=False)
    for q in data.get('cell_plan',[]):
        if not q['ms'] or not q['volts']:continue
        dev=(q.get('device') or {}).get('device')
        card=m['resources'].get(dev,{})
        lim=card.get('limits',{})
        value=lim.get('watts' if q['volts']==24 else 'VA')
        yield dict(id=q['id'],kind='timer',signal=q['supply'],supply=q['supply'],
                   invert=False,ma=value*1000/q['volts'] if value is not None else None,
                   pickup_ma=lim.get('peak_a')*1000 if 'peak_a' in lim else None,
                   pickup_ms=lim.get('peak_ms'),basis=dev,verified=card.get('verified',False))


def profile(rail,items,case):
    active={}
    used=set()
    flags={}
    events=[]
    finish=case['duration']
    for i,frame in enumerate(case['trace']):
        t=frame['t']
        flags.update(frame['delta'])
        if not flags.get(rail):
            active.clear()
            continue
        for item in items:
            k=item['id']
            if bool(flags.get(item['signal']))!=item['invert']:
                used.add(k)
                if k not in active:active[k]=(item,t)
            else:active.pop(k,None)
        if not active:continue
        end=case['trace'][i+1]['t'] if i+1<len(case['trace']) else finish
        # Inside an interval only the ends of known pickup pulses can change current.
        changes={t}|{s+p['pickup_ms'] for p,s in active.values() if p['pickup_ms'] and t<s+p['pickup_ms']<end}
        times=sorted(changes)+[end]
        for when,until in zip(times,times[1:]):
            running=0.;est=0.;unknown=0;unsized=0;surge=[]
            for comp,start in active.values():
                a=comp['ma'];delta=comp['pickup_ms'];pulse=comp['pickup_ma']
                if a is None:unknown+=1
                else:running+=a
                if pulse is None or delta is None:
                    unsized+=1
                    if a is not None:est+=a
                elif when-start<delta:
                    est+=pulse
                    surge.append(comp['id'])
                elif a is not None:est+=a
            events.append(dict(t=when,end=until,case=case['id'],steady_ma=round(running,6),
                               envelope_ma=round(est,6),active=len(active),missing=unknown,
                               missing_pickup=unsized,pickup=sorted(surge)))
    return events,used


def evaluate(m,data):
    by=defaultdict(list)
    flat=list(components(m,data))
    for c in flat:by[c['supply']].append(c)
    cases=[]
    summary=[]
    for rail,items in sorted(by.items()):
        info=data['supply_map'].get(rail)
        if not info:continue
        supply=info['source']
        volts=VOLTAGES[info['domain']]
        plan=next((p for p in data['network'].get('banks',[])if supply in (p['bus'],p['id'])),None)
        limit=plan['selected'] if plan else {}
        maximum_a=limit.get('continuous_ma')
        maximum_peak=limit.get('peak_ma')
        used=set()
        local=[]
        for case in data.get('scenarios',()):
            rows,active=profile(rail,items,case)
            if not rows:continue
            used.update(active)
            peak=max(rows,key=lambda r:r['envelope_ma'])
            cont=max(rows,key=lambda r:r['steady_ma'])
            # Enforce a minimum recovery at continuous rating before restarting
            # the duration credit. Never renew a peak window at each command edge.
            interval=None
            excess=0
            violated=[]
            if limit:
                for q in rows:
                    if q['steady_ma']>maximum_a:violated.append(dict(reason='steady_ma',**q))
                    if q['envelope_ma']>maximum_peak:violated.append(dict(reason='peak_ma',**q))
                    if q['envelope_ma']>maximum_a:
                        if not interval or interval[1]<q['t']:
                            interval=[q['t'],q['end']]
                        else:interval[1]=q['end']
                        excess=max(excess,interval[1]-interval[0])
                        if excess>limit['peak_ms']:violated.append(dict(reason='peak_ms',**q))
                    else:interval=None
            row=dict(supply=rail,case=case['id'],peak=peak,steady=cont,over_ms=excess,
                     missing=any(p['missing']for p in rows),
                     missing_pickup=any(p['missing_pickup']for p in rows),first=violated[0]if violated else None)
            local.append(row)
            cases.append(row)
        peak=max((x['peak'] for x in local),key=lambda r:r['envelope_ma'],default=None)
        cont=max((x['steady'] for x in local),key=lambda r:r['steady_ma'],default=None)
        gaps=sorted(q['id']for q in items if q['ma']is None)
        surge_gaps=sorted(q['id']for q in items if q['pickup_ma']is None or q['pickup_ms']is None)
        missed=sorted(set(x['id']for x in items)-used)
        fail=next((r['first']for r in local if r['first']),None)
        full=bool(peak and limit and not gaps and not surge_gaps and not missed)
        summary.append(dict(supply=rail,source=supply,volts=volts,items=len(items),seen=len(used),unseen=missed,
            peak=peak,steady=cont,no_ma=gaps,no_peak=surge_gaps,unverified=sum(not x['verified']for x in items),
            maximum_ma=maximum_a,maximum_pickup_ma=maximum_peak,first=fail,
            passed=False if fail else True if full else None,
            scope='Одновременные состояния сценариев. Пуск учитывается только по заданным характеристикам.'))
    return dict(power_components=flat,power_cases=cases,load_envelope=summary)
