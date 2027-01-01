"""Timed contact motion after the cell command, including a separate local dropout bench.

Cell command times are reconstructed using electrical inputs. Recorded
positions never drive the relay. The coil parameters may be typical values.
"""
from collections import defaultdict, Counter
from .panel_memory import Interval


def contact(events,make,release,until):
    """Inertial NO switch. An edge at the deadline is marked, not certified."""
    position=False
    due=None
    lost=0
    ties=0
    edges=[]
    for t,drive in events:
        if due is not None and due<=t:
            if due==t:ties+=1
            position=not position
            edges.append([due,int(position)])
            due=None
        if bool(drive)==position:
            if due is not None:lost+=1
            due=None
        elif due is None:due=t+(make if drive else release)
    if due is not None and due<=until:edges.append([due,int(not position)])
    return edges,lost,ties


def replay(cell,steps,offset):
    clock=Interval(cell)
    command=[]
    for t,_,power,demand,cancel,trigger,*_ in steps:
        on,edge=clock.evaluate(t,power,demand,cancel,trigger,offset)
        if edge:command.append([t,int(on)])
    return command


def bench(cell,lag,back,preceding):
    """Local reference requests. Deliberately separate from field evidence."""
    width=cell.get('ms')or 0
    kind=cell['kind']
    enable=kind in ('ton','watchdog','qualify')
    front=width if enable else 0
    make=lag+(preceding[0] if preceding else 0)
    off=back+(preceding[1] if preceding else 0)
    t0=1
    pulse=kind in ('edge','hold') and bool(width)
    t1=t0+front+make+1
    t2=t1+off+width+1
    final=t2+front+make+3
    experiment=[]
    # Drop the common source down to zero. A pulse long enough to drop
    # every stage is distinct from a dip shorter than one release time.
    for cause,duration in [('reset',off+1),('dip',max(0.001,back/2)),('outage',off+1)]:
        end=t1+duration
        timeline=sorted(set([0,t0,t0+width,t1,end,end+width,t2,t2+1,t2+1+width,final]))
        # Keep a low sample between return and a new command, even when
        # the nominal operating time is zero.
        t_low=max(end+1,t2)
        t_high=t_low+1
        final_at=t_high+front+make+off+width+2
        timeline=sorted(set(timeline+[t_low,t_high,t_high+width,final_at]))
        steps=[]
        for t in timeline:
            lost=t1<=t<end
            demand=(t0<=t<t_low or t>=t_high)
            stop=cause=='reset' and lost
            state=bool(demand and not stop)
            steps.append([t,0,not (lost and not stop),state,stop,demand])
        raw=replay(cell,steps,0)
        driven=contact(raw,*preceding,final_at)[0] if preceding else raw
        actual,miss,tied=contact(driven,lag,back,final_at)
        rises=[t for t,v in actual if v]
        drops=[t for t,v in actual if not v]
        initial=next((x for x in rises if x<t1),None)
        drop=next((x for x in drops if t1<=x<t_low),None)
        restart=next((x for x in rises if end<=x<t_low),None)
        rearmed=next((x for x in rises if x>=t_high),None)
        # A non-edge demand may legitimately pick up again while held.
        experiment.append(dict(cause=cause,at_ms=t1,return_ms=end,low_ms=t_low,
            request_ms=t_high,duration_ms=duration,pickup_ms=initial,release_ms=drop,
            before_new_request=restart,rearmed_ms=rearmed,held_across_gap=bool(initial is not None and drop is None),
            short=miss,ties=tied,drive=raw,position=actual,edge_required=bool(cell.get('edge')),pulse=pulse))
    return experiment


def analyse(data):
    plans={q['signal']:q for q in data.get('cell_plan',())}
    episodes=defaultdict(list)
    for row in data.get('memory_episodes',()):
        episodes[row['signal']].append(row)
    bodies={b['id']:b for b in data.get('bodies',())}
    holding={q['id']:q for q in data.get('wire_contacts',()) if q.get('self_hold')}
    result=[]
    for plan in plans.values():
        signal=plan['signal']
        probes=[]
        for ep in episodes[signal]:
            seq=replay(plan,ep['changes'],ep.get('offset_ms',0))
            if seq:probes.append((ep['case'],seq,ep.get('end_ms',ep['changes'][-1][0])))
        buffer=plan.get('buffer')
        for coil in data.get('coils',()):
            if coil['driver']!=signal or not coil.get('timed') or coil['kind']=='timer_buffer':continue
            part=bodies[coil['id']]
            prec=None if not buffer else (buffer.get('make_ms'),buffer.get('open_ms'))
            lag=part.get('make');back=part.get('release')
            row=dict(signal=signal,part=coil['id'],supply=coil['supply'],kind=plan['kind'],article=part.get('article'),
                delay=plan.get('ms'),make_ms=lag,release_ms=back,cascade_depth=2 if prec else 1,
                series=buffer.get('id') if buffer else None,upstream_times=prec,
                episodes=len(episodes[signal]),active=len(probes),physical_approval=False,
                open=['field_time','circuit_feedback'],nominal_only=True,bench=[])
            if not lag or not back or (prec and not all(prec)):
                row['open'].append('missing_delay')
                result.append(row)
                continue
            row['bench']=bench(plan,lag,back,prec)
            if not plan.get('ms') and not prec and plan['kind'] in ('latch','hold'):
                from .panel_latch_trial import assessment
                trial=row['latch_trial']=assessment(plan,episodes[signal],lag,back)
                groups=part.get('groups') or []
                used={g['group'] for g in data.get('group_usage',()) if g['owner']==part['id']}
                trial['unassigned_no']=sum(bool(g[2]) and k not in used for k,g in enumerate(groups,1)) if groups else None
                trial['terms_recorded']=all('end_ms' in ep for ep in episodes[signal])
                pin=holding.get(plan.get('holding_contact'))
                if pin:
                    local=bool(pin.get('owner')==part['id'] and pin.get('group_no') in used
                               and pin['kind']=='no' and len(pin.get('pins',()))==2)
                    trial.update(assigned=local,feedback_part=pin['owner'],group=pin['group_no'],
                                 pins=pin['pins'],coil=coil['start'],contact=pin['id'],
                                 scope=('Через собственную группу. Проверены появление и сброс в модели. '
                                        'Отпускание при коротком провале требуется измерить.' if local else
                                        'Обратная связь от параллельной катушки.'))
            counts=Counter()
            sample=None
            for case,wave,end in probes:
                stage=wave
                if prec:
                    stage,lost,same=contact(wave,*prec,end)
                    counts['filter']+=lost
                    counts['ties']+=same
                returned,lost,same=contact(stage,lag,back,end)
                counts['filtered']+=lost
                counts['ties']+=same
                counts['switched']+=len(returned)
                if (lost or same or prec and len(stage)<len(wave)) and sample is None:
                    sample=dict(case=case,command=wave[:16],coil=stage[:16],position=returned[:16],end_ms=end)
            row.update(switched=counts['switched'],filtered=counts['filtered']+counts['filter'],
                       ties=counts['ties'],example=sample)
            result.append(row)
    return result
