"""Reproduce a missed stop in a closed plant for two operator actions.

A configurable ordinary contact is *not* an emergency-stop device. Never
replace an installed button or a qualification trace. A new action needs
owner acceptance. Durations below are stimulus choices, not product data.
"""
from math import floor
from .panel_windows import _edges
from .panel_technology import devices
from .panel_pole_replay import trial


def press(model,case,button,begin,end,horizon):
    """Add two external switch levels to an independent diagnostic only."""
    row=model['scenarios'][case]
    if 'field'not in row or model['inputs'][button]['kind']!='button':return
    if not (0<begin<end<=horizon and int(begin)==begin and int(end)==end):return
    begin,end=int(begin),int(end)
    if any(button in q['set'] for q in row['steps']):return
    steps={q['t']:dict(q['set'])for q in row['steps']}
    for t,value in ((begin,True),(end,False)):steps.setdefault(t,{})[button]=value
    change=dict(row,steps=[dict(t=t,set=steps[t])for t in sorted(steps)])
    return dict(model,scenarios={case:change})


def status(policy,result,at,release):
    host=policy['unit']
    start,stop=[host['commands'][k] for k in ('close','open')]
    def pairs(rows,signal):
        return _edges(dict(trace=rows),{signal})[signal]
    until=result['duration']
    def width(a,b):
        return (b if b is not None else until)-a
    trace=result['pole_events']['terminal_trace']
    closures=[(a,b) for a,b in pairs(trace,start) if b is None or b>=at]
    opening=[(a,b) for a,b in pairs(trace,stop) if a<=release and (b is None or b>at)]
    events=[p for p in result.get('plant_events',()) if p.get('duty')==host['duty']]
    gaps=host.get('feedback',{})
    feedback=gaps.get('full_gap')
    observed=pairs(result['trace'],feedback) if feedback else []
    threshold=policy['ms']
    rejected=[]
    pending=[]
    if not feedback:pending.append('no_gap_sensor')
    elif not observed or observed[-1][1] is not None:rejected.append('gap_not_restored')
    if any(t>=at for t,v in closures):rejected.append('start_after_stop')
    if any(t>=release for t,v in closures):rejected.append('start_after_release')
    if any(p['t']>=at and p['event']=='motion'and p.get('close')for p in events):
        rejected.append('closed_after_stop')
    if not opening:rejected.append('no_open_pulse')
    elif max(width(a,b)for a,b in opening)<=threshold:
        if any(b is None for a,b in opening):pending.append('horizon')
        else:rejected.append('short_open')
    if any(a<at and at-a<=threshold<width(a,b)for a,b in closures):
        pending.append('threshold_after_stop')
    if any(b is None for a,b in closures):rejected.append('close_remains')
    if any(p.get('reference_only')for p in events if p['event']=='motion'and p['t']>=at):
        pending.append('assumed_motion')
    if result['pole_events']['coincident']:pending.append('coincident')
    if any(a<at and at-a==threshold for a,b in closures):
        pending.append('zero_margin')
    return dict(closure=closures,opening=opening,issues=rejected,pending=pending,
        motions=[{k:r.get(k) for k in ('t','close','mechanism','reference_only')}for r in events
                 if r['event']=='motion' and r['t']>=at],
        gap_from=observed[-1][0]if observed and observed[-1][1] is None else None,
        time_left_ms=until-release,screened=not rejected and bool(opening) and
            not any(v in pending for v in ('no_gap_sensor','horizon','threshold_after_stop','assumed_motion')),
        approved=False)


def cut_option(data,policy,cfg,button):
    """Synthesize an optional, isolated series break from a free holder slot.

    Keep both existing working groups and both pickup circuits exactly as
    allocated. Never use a vacant terminal of a changeover as another pole.
    The experiment measures the new break at the time its NC separates.
    """
    from .panel_operators import ARTICLE,layout
    from itertools import product
    from .panel_motor_io import path
    host=policy['unit']
    slots=button.get('slots',())
    if (cfg.get('family')!='3SU1' or 'C' not in cfg.get('allow',())or not slots
       or any(q.get('assignment')!='calculated'for q in slots)):return
    held={s['slot']for s in slots}
    free=sorted({1,2,3}-held)
    if not free:return
    place=free[0]
    terminals,_=layout([() for _ in range(place-1)]+[('C',)])
    pole=terminals[0]
    if any(pole['number']==q['number'] for q in slots):return
    if any(r['owner']==button['owner']and r['group']==pole['number']for r in data['group_usage']):return
    duty=host['duty']
    lookup={q['id']:q for q in data['motor_contacts']}
    # Synthesize another full command leg. Never modify the source drawing.
    if any(k not in lookup for k in host['ids']):return
    contacts=[dict(lookup[k])for k in host['ids']]
    if len(contacts)!=3 or contacts[-1]['right']!=host['close']:return
    joint='INTERRUPT.'+duty+'.MID'
    if any(joint in (leg['left'],leg['right']) for leg in lookup.values()):return
    target=host
    contacts=[*contacts[:-1],dict(contacts[-1],right=joint)]
    extra=dict(id='INTERRUPT.'+duty,owner=button['owner'],host=duty,drive=policy['watch'],
            left=joint,right=target['close'],kind='nc',supply='DRY',group_no=pole['number'],
            article=ARTICLE['C'],pins=[k for k in pole['pins']if k])
    if extra['id'] in lookup:return
    check=[]
    for close,opened,pressed in product((False,True),repeat=3):
        # Current through a held, released, stuck, or disconnected pole.
        isolated=path(target,contacts,close,opened)
        closed=path(target,contacts+[extra],close,opened,additional={policy['watch']:pressed})
        welded=path(target,contacts+[extra],close,opened,weld=extra['id'],additional={policy['watch']:pressed})
        check.append(dict(request=close,trip=opened,button=pressed,close=closed[0],open=closed[1],
              match=closed==(close and not opened and not pressed,opened),welded=welded[0],
              missed_stop=bool(pressed and welded[0]),isolated=isolated[0]))
    if not all(q['match'] and not q['isolated']for q in check):return
    return dict(signal=policy['watch'],close=host['commands']['close'],part=extra,leg=target['close'],
        common=target['common'],open=target['open'],paths=contacts+[extra],
        place=place,truth=check,interlock=True,installed=False,approval=False,
        pending=['occupancy','insulation','minimum_load','contact_motion','weld','mechanism','owner'])


def source_window(model,data,ref,policy,stock,at,release,cut,run):
    """Test continued battery operation on loss of the input of an external unit.

    Do not assert that the unit implements this transfer. Never inject the
    voltage of the receiving rail. Let its presence emerge from the model.
    """
    records=run['pole_events'].get('transfer',())
    host=policy['unit']
    feed=host['feed']
    edges=_edges(run,{feed})[feed]
    moments={b for a,b in edges if b is not None and a<=at<=b}
    case=model['scenarios'][ref]
    field=case['field']
    for before,step in zip(field,field[1:]):
        if step['t']not in moments or before.get('mode')!='battery' or step.get('mode')!='line':continue
        at_event=[q for q in records if q['t']==step['t']]
        if not at_event or any(q['energized'] or q['returning'] for q in at_event):continue
        compare=[dict(q,mode='battery') if q['t']==step['t'] else q for q in field]
        hyp=dict(model,scenarios={ref:dict(case,field=compare)})
        other=trial(hyp,data,ref,stock,cut=cut,release_response={host['duty']:None})
        obs=status(policy,other,at,release)
        return dict(source_step=step['t'],before=step['mode'],after='battery',assumed=True,
            observed=at_event[-1],drive=feed,base=edges,
            comparison=_edges(other,{feed})[feed],responses=obs,
            external=other['pole_events']['transfer'],approval=False)


def study(model,data,policy,stock,closed):
    button=policy['watch']
    if model['inputs'].get(button,{}).get('kind')!='button':return
    cfg=model['settings'].get('controls',{}).get(button,{})
    if (cfg.get('service')!='ordinary'or cfg.get('action')!='pressed_high'or
        not cfg.get('family')or not cfg.get('color')):return
    rows=[r for r in data.get('input_mechanisms',())if r['signal']==button
          and r.get('actuator')==policy['unit']['duty']]
    if len(rows)!=1:return
    choice=next((r for r in devices().get('maintained_trials',()) if
                 r['prior']==rows[0]['article'] and r['family']==cfg['family'] and
                 r['color']==cfg['color'] and r['service']==cfg['service'] and r['type']=='push_release'),None)
    if not choice or not policy.get('cancellation'):return
    cut=cut_option(data,policy,cfg,rows[0])
    shortest=[]
    for case in data['scenarios']:
        if case['id'] not in policy['cancellation']:continue
        for a,b in _edges(case,{button})[button]:
            if b is not None and b>a:shortest.append((b-a,case['id']))
    if not shortest:return
    short,source=min(shortest)
    name=policy['name']
    host=policy['unit']
    threshold=policy['ms']
    delay=host['contacts']['open']['make']
    floor_ms=floor(threshold+delay)+1
    if short>=floor_ms:return
    runs=[]
    modes=[('original',short),('held',floor_ms)]
    if cut:modes.append(('isolated',floor_ms))
    # Keep one independent origin per entry. Failed or welded tests are not
    # normal operating origins. The source chain must include a measured
    # transfer and an authorized return request in the source experiment.
    for origin in closed:
        ref=origin['id']
        if ref not in model['scenarios']or not model['scenarios'][ref].get('_observation'):continue
        rises=_edges(dict(trace=origin['pole_events']['terminal_trace']),{name})[name]
        if len(rises)!=1:continue
        base=rises[0][0]
        commands=_edges(origin,{name})[name]
        if not commands:continue
        for key,t in (('before',commands[0][0]-1),('in_motion',base+1),('limit',base+floor(threshold))):
            for mode,width in modes:
                scenario=press(model,ref,button,t,t+width,origin['duration'])
                if scenario is None:continue
                result=trial(scenario,data,ref,stock,cut=cut if mode=='isolated' else None)
                observed=status(policy,result,t,t+width)
                # A voltage coil may open before a motor. Retain the
                # comparison and re-run without borrowing its response.
                motor=None
                energy=None
                if ('assumed_motion'in observed['pending'] and host.get('release_feed') and
                    any(row.get('event')=='release_loss' and row['duty']==host['duty']
                        for row in result.get('plant_events',[]))):
                    standalone=trial(scenario,data,ref,stock,cut=cut if mode=='isolated' else None,
                                     release_response={host['duty']:None})
                    motor=status(policy,standalone,t,t+width)
                    if 'gap_not_restored'in motor['issues']:
                        energy=source_window(scenario,data,ref,policy,stock,t,t+width,
                                             cut if mode=='isolated' else None,standalone)
                runs.append(dict(case=ref,event=key,mode=mode,at=t,width=width,motor_only=motor,energy=energy,**observed))
    if not runs:return
    per_mode={}
    for mode,_ in modes:
        records=[v for v in runs if v['mode']==mode]
        per_mode[mode]=dict(samples=len(records),screened=sum(q['screened']for q in records),
                 issues=sum(bool(q['issues'])for q in records),
                 late=sum('start_after_stop'in q['issues'] for q in records),
                 gaps=sum(q['gap_from']is not None for q in records),
                 no_margin=sum('zero_margin' in q['pending']for q in records),
                 motor_failed=sum(bool((q.get('motor_only')or{}).get('issues'))for q in records))
    return dict(button=button,source_case=source,observations=runs,option=choice,cut=cut,summary=per_mode,
                approval=False,changed=False,present_ms=short,test_ms=floor_ms,
                scope='Два уровня на входе кнопки. Короткое нажатие и отдельная гипотеза фиксации со вторым '
                      'нажатием в расчётной точке. Прямой контакт считаем мгновенным. '
                      'У порога отражён нулевой запас. Проверка задержки, совмещения контактов '
                      'и резервного отключения обязательна. Изделие не изменено.')
