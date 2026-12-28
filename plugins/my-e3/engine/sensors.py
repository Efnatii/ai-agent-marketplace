"""Trace hysteretic inputs into the actual relay graph.

The independent reference is the guaranteed low/high region and memory between
the selected thresholds. The measured channel sees both signs of sensor noise
and setpoint error. Each distinct digital waveform is simulated once per
background state and relay-delay corner, including de-energization.
"""
from __future__ import annotations

from itertools import product
from . import waves


def signals(band):
    if not band['ok']:
        return [],[]
    c=band['criteria']
    lo,hi=band['pick']['low'],band['pick']['high']
    n,q=c['noise'],c['tolerance']
    bottom=c['off_at']+n
    top=c['on_at']-n
    center=(lo+hi)/2
    paths=[]
    bad=[]
    for first in (0,1):
        values=[bottom,center-n,center+n,top,center+n,center-n,bottom]
        if first:
            values=[top,center+n,center-n,bottom,center-n,center+n,top]
        expected=[first]*3+[1-first]*3+[first]
        for low,high,initial in product(sorted({lo-q,lo+q}),sorted({hi-q,hi+q}),(0,1)):
            answer=[]
            y=initial
            for x in values:
                if x<=low:
                    y=0
                elif x>=high:
                    y=1
                answer.append(y)
            record=dict(low=low,high=high,initial=initial,values=values,actual=answer,
                        expected=expected)
            (paths if answer==expected and low<high else bad).append(record)
    return paths,bad


def route(m,net,rows,bands):
    result={}
    issues=[]
    period=(sum(max(p[-1]for p in a)for a in waves.delays(m,net).values())//waves.TICKS+10)*waves.TICKS
    for name,band in sorted(bands.items()):
        ref=band['ref']
        paths,bad=signals(band)
        if bad or not paths:
            problem=dict(reason='sensor_range',input=name,ref=ref,example=bad[0]if bad else None)
            issues.append(problem)
            result[name]=dict(ok=False,ref=ref,input=name,issues=[problem],examples=[],tests=0)
            continue
        settings={}
        for idx,r in enumerate(rows):
            fixed=tuple((n,b)for n,b in sorted(r['inputs'].items())if n!=name)
            settings.setdefault(fixed,{})[int(r['inputs'][name])]=idx
        unique={tuple(r['actual']):r for r in paths}
        reachable=sorted(m['successors'][name])
        differences=set()
        high_scores={}
        total=0
        mismatches=0
        emergencies=0
        failure=None
        absolute_count=0
        corners_ok=True
        for corner,(d,full) in enumerate(waves.corners(m,net)):
            corners_ok &= full
            for states in settings.values():
                if len(states)!=2:
                    failure=dict(reason='sensor_missing_state',ref=ref,input=name)
                    continue
                zero=rows[states[0]]['expected']
                one=rows[states[1]]['expected']
                responsive=[n for n in reachable if zero[n]!=one[n]]
                differences.update(responsive)
                for bits,path in unique.items():
                    scenes=[(i*period,rows[states[b]]['inputs'],True)for i,b in enumerate(bits)]
                    scenes.append((len(bits)*period,scenes[-1][1],False))
                    calculated=waves.analytical(m,net,scenes,d)
                    observed=waves.simulate(m,net,scenes,d)
                    total+=1
                    absolute_count+=len(m['order'])*(len(bits)+1)
                    wanted=[rows[states[t]]['expected']for t in path['expected']]
                    wanted.append({n:False for n in m['order']})
                    seen=[{k:waves._value(observed['Y.'+k],(i+1)*period)for k in m['order']}
                          for i in range(len(bits)+1)]
                    error=calculated!=observed or seen!=wanted
                    errors=[]
                    for i,step in enumerate(wanted):
                        for key in m['order']:
                            if m['functions'][key]['role']=='alarm':
                                continue
                            before=wanted[i-1][key] if i else False
                            changes=[(t/waves.TICKS,int(v)) for t,v in observed['Y.'+key]
                                     if period*i<=t<period*(i+1)]
                            if len(changes)>int(before!=step[key]):
                                errors.append(dict(output=key,step=i,events=changes))
                    mismatches+=int(error)
                    emergencies+=len(errors)
                    if (error or errors) and failure is None:
                        failure=dict(reason='sensor_route',input=name,ref=ref,corner=corner,case=total-1,
                                     row=states[bits[0]],events=errors[:3],wrong_steady=seen!=wanted,
                                     simulation_mismatch=calculated!=observed)
                    score=(int(error or bool(errors)),len(responsive),
                           sum(m['functions'][n]['role']=='control' for n in responsive),sum(one.values()))
                    first=bits[0]
                    if first not in high_scores or score>high_scores[first][0]:
                        points=[dict(value=x,signal=b,row=states[b],expected=wanted[i],actual=seen[i])
                                for i,(b,x) in enumerate(zip(bits,path['values']))]
                        record=dict(corner=corner,case=total-1,responsive=responsive,points=points,
                                    power_off=seen[-1],events=waves.event_list(observed))
                        high_scores[first]=(score,record)
        if not corners_ok and not failure:
            failure=dict(reason='delay_corners_limited',ref=ref,input=name)
        if not differences and not failure:
            failure=dict(reason='sensor_unused',ref=ref,input=name)
        if failure:
            issues.append(failure)
        result[name]=dict(ok=not failure,ref=ref,input=name,tests=total,issues=[failure]if failure else [],
                          errors=mismatches,pulses=emergencies,checks=absolute_count,backgrounds=len(settings),
                          samples=len(paths),unique=len(unique),interval_ms=period/waves.TICKS,
                          consumers=sorted(differences),wired=reachable,examples=[x[1]for x in high_scores.values()])
    return dict(ok=not issues,channels=result,issues=issues)
