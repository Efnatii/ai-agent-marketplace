"""Independent timing paths.

1. Compute piecewise signal histories by reducing each contact expression.
2. Replay asynchronous coil pickup/drop with SimPy using only actual wires.
A change at the exact scheduled end counts as a completed pickup/drop.
Equal-time changes are sampled atomically, without fictitious zero pulses.
"""
from __future__ import annotations
from collections import defaultdict
from itertools import product

import simpy

from .common import ensure
from . import continuity,library

TICKS=1000


def delays(m,net):
    out={}
    for k,d in sorted(net['devices'].items()):
        card=m['lib'][d['code']]
        arr=[]
        for on in (False,True):
            bounds=library.delay(card,on)
            ticks=[max(1,round(x*TICKS)) for x in bounds]
            arr.append(sorted(set(ticks)))
        out[k]=arr
    return out


def corners(m,net):
    ranges=delays(m,net)
    varying=[(k,b) for k,v in ranges.items()for b in [0,1]if len(v[b])>1]
    base={k:[v[0][0],v[1][0]] for k,v in ranges.items()}
    if len(varying)<=4:
        for bits in product((0,1),repeat=len(varying)):
            r={k:list(v)for k,v in base.items()}
            for (k,mode),bit in zip(varying,bits):
                r[k][mode]=ranges[k][mode][bit]
            yield r,True
    else:
        for policy in (0,1,2,3):
            r={k:list(v)for k,v in base.items()}
            for i,(k,mode) in enumerate(varying):
                index=policy if policy<=1 else (i+policy)%2
                r[k][mode]=ranges[k][mode][index]
            yield r,False


def _drive(steps,on_off):
    """Inertial delay on a binary waveform. Adjacent samples are already distinct."""
    actual=False
    future=None
    result=[]
    for t,new in steps:
        if future and future[0]<=t:
            result.append(future)
            actual=future[1]
        future=None if new==actual else (t+on_off[int(new)],new)
    if future:
        result.append(future)
    return result


def _through(shape,positions,contacts):
    if type(shape)is str:
        q=contacts[shape]
        return positions[q['relay']]==(q['kind']=='no')
    vals=(_through(k,positions,contacts) for k in shape[1:])
    return all(vals) if shape[0]=='&' else any(vals)


def analytical(m,net,scenes,delays):
    ext={k:[] for k in m['inputs']}
    rail=[]
    last={}
    for t,inputs,live in scenes:
        if live!=last.get('24V',False):
            rail.append((t,live))
            last['24V']=live
        for key,bit in inputs.items():
            powered=bool(live and bit)
            if last.get(key,False)!=powered:
                ext[key].append((t,powered))
                last[key]=powered
    contacts={q['id']:q for q in net['contacts']}
    waves={'24V':rail}
    dev,loads=continuity.groups(net)
    dest={}
    for key in [*m['inputs'],*m['order']]:
        if key in ext:
            origin=ext[key]
        else:
            changes=defaultdict(dict)
            feed=net.get('feeds',{}).get(key)
            for t,y in waves['Y.'+feed] if feed else rail:
                changes[t]['24V']=y
            for q in loads[key]:
                ref=q['relay']
                for t,y in waves[ref]:
                    changes[t][ref]=y
            statuses=defaultdict(bool)
            value=False
            origin=[]
            for t,patch in sorted(changes.items()):
                statuses.update(patch)
                y=statuses['24V'] and _through(net['shapes'][key],statuses,contacts)
                if value!=y:
                    origin.append((t,y))
                    value=y
            waves['Y.'+key]=origin
        for relay in dev[key]:
            waves[relay]=_drive(origin,delays[relay])
    return waves


def simulate(m,net,scenes,delays,inject_us=0):
    env=simpy.Environment()
    drv,groups=continuity.groups(net)
    paths={}
    for name in m['order']:
        up=net.get('feeds',{}).get(name)
        paths[name]=paths.get(up,[])+groups[name]
    positions=dict.fromkeys(net['devices'],False)
    desired=positions.copy()
    counters=dict.fromkeys(positions,0)
    inputs=dict.fromkeys(m['inputs'],False)
    outputs=dict.fromkeys(m['order'],False)
    tlog={n:[]for n in ['24V',*positions,*['Y.'+n for n in m['order']]]}
    rail=False
    queue=defaultdict(list)
    triggers=set()

    def enqueue(t,cmd):
        queue[t].append(cmd)
        if t not in triggers:
            triggers.add(t)
            env.process(dispatch(t))

    def dispatch(t):
        nonlocal rail
        yield env.timeout(t-env.now)
        updates=queue.pop(t)
        for entry in updates:
            if entry[0]=='source':
                _,signals,new=entry
                inputs.update(signals)
                if rail!=new:
                    tlog['24V'].append((t,new))
                    rail=new
            else:
                _,ref,wanted,token=entry
                if counters[ref]==token and positions[ref]!=wanted:
                    positions[ref]=wanted
                    tlog[ref].append((t,wanted))
        for name in m['order']:
            out=bool(rail and continuity.trace(paths[name],positions,name))
            if out!=outputs[name]:
                outputs[name]=out
                tlog['Y.'+name].append((t,out))
        for ref,item in net['devices'].items():
            sig=item['drive']
            wanted=bool(rail and (inputs[sig]if sig in inputs else outputs[sig]))
            if desired[ref]==wanted:
                continue
            desired[ref]=wanted
            counters[ref]+=1
            if positions[ref]!=wanted:
                delta=delays[ref][int(wanted)]+inject_us
                ensure(delta>0,'Некорректная задержка')
                enqueue(t+delta,('relay',ref,wanted,counters[ref]))
    for t,signals,live in scenes:
        enqueue(t,('source',signals,live))
    env.run()
    return tlog


def event_list(signals):
    return [[us/TICKS,tag,int(bit)] for us,tag,bit in sorted(
        (t,key,value) for key,seq in signals.items() for t,value in seq)]


def _value(steps,cut):
    return next((v for t,v in reversed(steps) if t<cut),False)


def _first(steps,stop):
    return next((t for t,v in steps if v and t<stop),None)


def _settle(steps,stop):
    return next((t for t,v in reversed(steps)if t<stop and v),None)


def _pairs(times,record,idx):
    for name,t in times.items():
        if t is None:
            continue
        for other,finish in times.items():
            if finish is None:
                continue
            values=record.setdefault((name,other),[None,None,0,None,None])
            gap=finish-t
            if values[0] is None or gap<values[0]:
                values[0],values[3]=gap,idx
            if values[1] is None or gap>values[1]:
                values[1],values[4]=gap,idx
            values[2]+=1


def _tests(rows,stop):
    # One startup and one deterministic transfer per allowed word, then full loss of supply.
    for i,base in enumerate(rows):
        j=(i+1)%len(rows)
        scenes=[(0,base['inputs'],True),(stop,rows[j]['inputs'],True),(stop*2,rows[j]['inputs'],False)]
        yield i,j,scenes


def check(m,net,rows,*,inject_us=0):
    labels=['24V',*sorted(net['devices']),*['Y.'+n for n in m['order']]]
    ranges=delays(m,net)
    # One relay can switch more than once but the DAG has bounded causal depth.
    period=(sum(max(p[-1] for p in a)for a in ranges.values())//TICKS+10)*TICKS
    analytic={}
    replay={}
    scenes_log=[]
    deviations=[]
    warnings=[]
    limits=defaultdict(list)
    for rule in m['settle']:
        limits[rule['output']].append(rule)
    worst={k:None for k in m['order']}
    traces=0
    full=True
    ccount=0
    unstable=0
    for corner,(d,corner_full) in enumerate(corners(m,net)):
        full=full and corner_full
        ccount+=1
        for i,j,scenes in _tests(rows,period):
            q=len(scenes_log)
            theory=analytical(m,net,scenes,d)
            simulation=simulate(m,net,scenes,d,inject_us=inject_us)
            traces+=len(labels)
            mismatch=[k for k in labels if theory[k]!=simulation[k]]
            if mismatch:
                deviations.append(dict(reason='timing_drift',case=q,signals=mismatch))
            _pairs({a:_first(theory[a],period)for a in labels},analytic,q)
            _pairs({a:_first(simulation[a],period)for a in labels},replay,q)
            pulses=[]
            for output in m['order']:
                key='Y.'+output
                seq=simulation[key]
                expected=rows[i]['expected'][output]
                test=[_value(seq,period),_value(seq,2*period),_value(seq,3*period)]
                if test!=[expected,rows[j]['expected'][output],False]:
                    deviations.append(dict(reason='steady_mismatch',case=q,output=output))
                if expected and test[0]:
                    ms=_settle(seq,period)/TICKS
                    if worst[output] is None or worst[output][0]<ms:
                        worst[output]=[ms,q]
                    for item in limits[output]:
                        if ms>item['max_ms']:
                            deviations.append(dict(reason='deadline',case=q,output=output,ref=item['ref'],
                                                   observed=ms,limit=item['max_ms']))
                for phase in (0,1):
                    events=[(t,v)for t,v in seq if phase*period<=t<(phase+1)*period]
                    a=False if phase==0 else expected
                    b=expected if phase==0 else rows[j]['expected'][output]
                    if len(events)>int(a!=b):
                        pulse=dict(reason='transient',output=output,case=q,phase=phase,
                                   transitions=[[t/TICKS,int(v)]for t,v in events])
                        pulses.append(output)
                        if m['functions'][output]['role'] in ('control','interlock'):
                            deviations.append(pulse)
                        else:
                            warnings.append(pulse)
            for lock in m['mutex']:
                events=sorted({t for k in lock['outputs']for t,v in simulation['Y.'+k]})
                for t in events:
                    on=[k for k in lock['outputs']if _value(simulation['Y.'+k],t+1)]
                    if len(on)>1:
                        # The declared mutex concerns steady states. Show dynamic overlap separately.
                        warnings.append(dict(reason='overlap',outputs=on,case=q,at=t/TICKS,ref=lock['ref'],phase=t//period))
            if any(_value(simulation[k],period*3)for k in labels):
                deviations.append(dict(reason='loss_of_supply',case=q))
            def firsts(history):
                return {key:step/TICKS for key in labels if (step:=_first(history[key],period)) is not None}
            entry=dict(row=i,next=j,corner=corner,events=event_list(simulation),pulses=pulses,
                       calculated=firsts(theory),observed=firsts(simulation))
            if mismatch:
                entry['prediction']=event_list(theory)
            scenes_log.append(entry)
    matrix=[]
    for a in labels:
        line=[]
        for b in labels:
            p,o=analytic.get((a,b)),replay.get((a,b))
            if not p and not o:
                line.append(None)
                continue
            same=bool(p and o and p[:3]==o[:3])
            line.append(dict(predicted=[u/TICKS for u in p[:2]]if p else None,
                             observed=[u/TICKS for u in o[:2]]if o else None,
                             count=o[2]if o else 0,extremes=o[3:]if o else None,ok=same))
        matrix.append(line)
    for name,spec in limits.items():
        if worst[name] is None:
            deviations.append(dict(reason='not_exercised',output=name,ref=spec[0]['ref']))
    if not full:
        deviations.append(dict(reason='delay_corners_limited',tested=ccount))
    return dict(ok=not deviations,issues=deviations[:64],violations=len(deviations),warnings=warnings[:64],
                warning_count=len(warnings),startup_notes=sum(v.get('phase')==0 for v in warnings),
                worst=worst,labels=labels,matrix=matrix,tests=traces,
                cases=scenes_log,switch_ms=period/TICKS,power_off_ms=period*2/TICKS,
                corners=ccount,full_corners=full,
                scope='Первый фронт при пуске. Номинальные задержки или явно заданные края. '
                      'Один переход в следующее состояние на комбинацию, затем снятие питания.')
