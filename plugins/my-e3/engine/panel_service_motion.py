"""Replay the selected operating cases on the same pole assignments.

Logical sampling, coil excitation, terminal delivery and plant response are
four distinct observations. No trace is shifted to satisfy a requirement.
"""
from collections import defaultdict
from .common import digest,ensure
from .panel_sequence import val
from .panel_service_trace import transitions
from .panel_pole_replay import timings,trial


def points(original,actual,changes=()):
    """Measure the exact saved instants, then look forward for information only."""
    checkpoints=[x for x in original['checks'] if x.get('expr') and 'state' in x]
    interesting={s for x in checkpoints for s in x['state']}
    events=defaultdict(dict)
    for x in actual['trace']:
        events[x['t']].update({k:bool(v) for k,v in x['delta'].items() if k in interesting})
    frames={}
    level=dict.fromkeys(interesting,False)
    for ms in sorted(set(events)|{x['t'] for x in checkpoints}):
        level.update(events.get(ms,{}))
        frames[ms]=dict(level)
    rows=[]
    for x in checkpoints:
        t=x['t']
        state={name:frames[t][name] for name in x['state']}
        expr=x['expr']
        passed=val(expr,state)
        # Never look past another command to claim an actual delay.
        boundary=min((ts for ts in changes if ts>t),default=None)
        later=next((ms for ms,q in frames.items() if ms>t and (boundary is None or ms<boundary)
                    and val(expr,q)),None) if not passed else None
        rows.append(dict(t=t,expr=expr,logical=x['passed'],with_poles=passed,
                    state=state,different=[name for name,v in state.items() if bool(x['state'][name])!=v],
                    next_true=later))
    return rows


def reported_misses(record,changes):
    """Keep every failed sample. A later match never overrides the saved check."""
    from . import formula as F
    from .panel_service_implications import failed_literals
    misses=[row for row in record['checks'] if not row['passed']]
    if not misses:return []
    probes=points(dict(checks=misses),record,changes)
    ensure(len(misses)==len(probes),'У пропущенной проверки отсутствует запись уровней')
    result=[]
    for row,probe in zip(misses,probes):
        state=row['state']
        signals=failed_literals(F.normalize(F.parse(row['expr'])),state)
        same=all(probe['state'][k]==bool(v) for k,v in state.items())
        later=probe['next_true'] if same else None
        result.append(dict(row,unmet=signals,same_frame=same,next_true=later,
            elapsed_ms=None if later is None else round(later-row['t'],8),
            next_input=min((ms for ms in changes if ms>row['t']),default=None)))
    return result


def edges(trace,watch):
    q=defaultdict(list)
    for item in trace:
        for k,v in item['delta'].items():
            if k not in watch or bool(v)==bool(q[k] and q[k][-1][1]):continue
            q[k].append((item['t'],bool(v)))
    return q


def output_edges(original,actual,ports,changes=()):
    """Associate a transition only inside the same electrical demand interval."""
    reference=edges(original['trace'],ports)
    command=edges(actual['trace'],ports)
    delivered=edges(actual['pole_events']['terminal_trace'],ports)
    rows=[]
    for name in sorted(ports):
        matched=set()
        pulses=command[name]
        from .panel_service_delta import align
        base=[t for t,_ in reference[name]]
        observed=[t for t,_ in pulses]
        match=align(base,observed,max(base+observed+[0]),sorted(set(changes)))
        sources={pair['got']:pair['t'] for pair in match['deltas']}
        for i,(ms,active) in enumerate(pulses):
            bound=pulses[i+1][0] if i+1<len(pulses) else None
            replies=[at for at,value in delivered[name] if value==active and at>=ms and (bound is None or at<bound)]
            answer=replies[0] if len(replies)==1 else None
            if answer is not None:matched.add((answer,active))
            rows.append(dict(signal=name,level=active,t=ms,until=bound,terminal=answer,
                             delay=None if answer is None else answer-ms,
                             reference=[sources[ms]] if ms in sources else [],
                             owner=ports[name],kind='matched' if answer is not None else 'unpaired'))
        for ms,active in delivered[name]:
            if (ms,active) not in matched:
                rows.append(dict(signal=name,level=active,t=None,terminal=ms,delay=None,
                    owner=ports[name],reference=[],kind='terminal_only'))
    return sorted(rows,key=lambda z:(z['t'] if z['t'] is not None else z['terminal'],z['signal']))


def requests(m,case,actual):
    available=actual['pole_events']['gates']
    rows=[]
    for name,g in available.items():
        button=g['button']
        high=m['inputs'][button].get('default',False)
        for x in case['steps']:
            value=x['set'].get(button,high)
            if value and not high:
                t=x['t']
                active=next(((start,end) for start,end in g['spans'] if start<=t and (end is None or t<end)),None)
                later=next((start for start,_ in g['spans'] if t<start),None)
                rows.append(dict(rule=name,button=button,t=t,available=active is not None,
                    from_ms=active[0] if active else None,until_ms=active[1] if active else None,
                    next_ms=None if active else later))
            high=value
    return sorted(rows,key=lambda q:(q['t'],q['rule']))


def validate_links(links):
    from .common import fields
    from .panel_rules import sig
    ensure(type(links) is list and 1<=len(links)<=8,'Нужны одна или несколько связей штатных последовательностей')
    seen=set()
    for ref in links:
        fields(ref,('run','command','button'))
        for value in ref.values():sig(value)
        key=ref['run'],ref['command'],ref['button']
        ensure(ref['run']!=ref['command'] and key not in seen,'Проверьте повторную связь опыта')
        seen.add(key)


def follow(m,ref):
    """Join a user-selected terminal button action to an operating plant.
    No copying of positions, supplies or feedback from the input-only case.
    Only the action and its original observation intervals move together.
    """
    from .panel_rules import validate_sequence
    from .panel_loop import generated
    ensure(m.get('operating_scope',{}).get('profile')=='nominal','Связь доступна в штатном режиме')
    a,b,button=ref['run'],ref['command'],ref['button']
    source=m['scenarios']
    ensure(a in source and b in source,'Обе исходные последовательности должны входить в выбранный расчёт')
    run,cmd=source[a],source[b]
    ensure('field' in run and 'field' not in cmd and not generated(m).intersection({button}),
           'Нужны пуск с аппаратами и отдельная команда оператора')
    ensure(m['inputs'].get(button,{}).get('kind')=='button' and not m['inputs'][button].get('default'),
           'Укажите штатную кнопку, отпущенную в начале опыта')
    for case in (run,cmd):
        ensure(not case.get('_observation') and not case.get('_clock_rule'),
               'Эти критерии проверяются только в исходном опыте')
    state=False
    for q in run['steps']:
        if button in q['set']:state=q['set'][button]
    ensure(not state,'Перед новой командой кнопка должна быть отпущена')
    presses=[q['t'] for q in cmd['steps'] if q['set'].get(button) is True]
    ensure(len(presses)==1,'Нужно одно нажатие')
    old=presses[0]
    steps=[x for x in cmd['steps'] if x['t']>=old]
    ensure(len(steps)==2 and steps[0]['set']=={button:True} and steps[1]['set']=={button:False},
           'Разрешено продолжить опыт только нажатием и отпусканием одной кнопки')
    last=max(q.get('until',q['t']) for n in ('steps','expect','field') for q in run.get(n,()))
    at=max(run.get('duration',0),last+1)
    shift=at-old
    ensure(not any(x['t']<old<=x.get('until',x['t']) for x in cmd['expect']),'Нельзя обрезать интервал')
    criteria=[dict(x,t=x['t']+shift,**({'until':x['until']+shift} if 'until' in x else {}))
              for x in cmd['expect'] if x['t']>=old]
    ensure(criteria,'После команды нет исходных ожиданий')
    end=max([steps[-1]['t']+shift,cmd.get('duration',0)+shift]+[x.get('until',x['t']) for x in criteria])
    row=dict(id=run['id'],refs=sorted(set(run['refs'])|set(cmd['refs'])),
             title=run['title']+' → '+cmd['title'],steps=run['steps']+[dict(x,t=x['t']+shift) for x in steps],
             field=run['field'],duration=end,expect=run['expect']+criteria)
    validate_sequence(row)
    return row,dict(**ref,at=at,original=old,width=steps[1]['t']-old,source_run=digest(run),
                    source_command=digest(cmd),evidence_only=True)


def feedback(m,d,actual,source,drives,outputs):
    """Require drive identity, command direction, recorded motor start and
    matching observed poles. An already-open device has no new travel."""
    from .panel_pickup import catalog
    sensors=catalog(m,d['network'])
    events=actual['plant_events']
    selected=[]
    for name,mech in drives.items():
        pins={k:q['role'] for k,q in sensors.items() if q['duty']==name
              and q['role'] in ('open','closed') and not q['inferred']}
        if not pins:continue
        for direction in ('open','close'):
            action=mech['commands'][direction]
            requests=[z for z in outputs if z['signal']==action and z['level']
                      and z['terminal'] is not None and z['terminal']>=source['at']]
            for ix,cmd in enumerate(requests):
                at=cmd['terminal']
                until=requests[ix+1]['terminal'] if ix+1<len(requests) else None
                def indication(q):
                    return {k:v for k,v in q.get('levels',{}).items() if k in pins}
                before={}
                for e in events:
                    if e['t']<at:before.update(indication(e))
                requested=direction=='close'
                need={k:(role=='closed')==requested for k,role in pins.items()}
                matches=[e for e in events if e['duty']==name and e['event']=='motion' and
                         e['close']==requested and e['t']>=at and (until is None or e['t']<until)]
                change=matches[0] if matches else None
                observed={}
                if change:
                    for e in events:
                        if e['t']==change['t']:observed.update(indication(e))
                by_motor=bool(change and change.get('mechanism')=='motor' and
                         not change.get('reference_only') and change['t']-change['duration']==at)
                same=before==need
                delta=change['t']-at if change else None
                acquired=bool(change and observed==need and by_motor and not same
                         and delta==mech['timings']['make_ms' if requested else 'open_ms'])
                selected.append(dict(duty=name,action=action,command=at,level=requested,
                    from_button=at-source['at'],time=change['t'] if change else None,
                    motion_ms=delta,expected=need,before=before,observed=observed,
                    status=('arrived' if acquired else 'already' if same and not change else
                        'other_path' if change and not by_motor else 'open'),hardware_verified=False))
    return selected


def joined(m,d,ref,stock,ports):
    from .panel_sequence import simulate
    from .panel_wired import Compiled
    case,source=follow(m,ref)
    from .panel_loop import drives
    from .panel_motion import plan
    drive_groups=drives(m)
    travel=[v['timings'] for v in drive_groups.values()]
    travel.extend(x['times'] for x in plan(m).values() if 'times' in x)
    # Keep expectations on their original interval. Only continue observing
    # the powered plant for one declared travel after the last sample.
    from math import ceil
    span=ceil(max((q[k] for q in travel for k in ('open_ms','make_ms') if q.get(k)),default=0))
    source.update(observe_through=case['duration'],motion_tail=span,
                  steps=[dict(t=r['t']) for r in case['steps']],field=[dict(t=r['t']) for r in case['field']])
    case=dict(case,duration=case['duration']+span)
    # The synthetic key is local and cannot mask a real experiment in the project.
    local=dict(m,scenarios={case['id']:case})
    ctl={k:d[k] for k in ('contacts','actions','receivers')}
    if d.get('network'):ctl['_network']=d['network']
    logic=simulate(local,dict(ctl,_compiled=Compiled(local,d)),case)
    timed=trial(local,d,case['id'],stock)
    start=source['at']
    drop=lambda items:[v for v in items if v['t']>=start]
    at_port=output_edges(logic,timed,ports,[q['t'] for k in ('steps','field') for q in case.get(k,())])
    from .panel_service_order import measure
    confirmed=feedback(m,d,timed,source,drive_groups,at_port)
    orders=measure(case,source,logic,timed,ports,d.get('motor_interfaces',()),confirmed)
    return dict(source=source,title=case['title'],signature=digest(timed),end=case['duration'],
         results=confirmed,orders=orders,separation=timed.get('separation',[]),
         winding_trace=timed['windings'],armatures=timed['armatures'],signal_trace=timed['trace'],ideal_trace=logic['trace'],
         terminals=[r for r in at_port if (r['t'] if r['t'] is not None else r['terminal'])>=start],
         commands=requests(local,case,timed),checks=drop(timed['checks']),
         missed=drop(reported_misses(timed,{x['t'] for k in ('steps','field') for x in case.get(k,())})),
         moves=[e for e in timed['plant_events'] if e['t']>=start and e['event']!='reading'],
         trace=drop(timed['trace']),terminal_trace=drop(timed['pole_events']['terminal_trace']),
         pending=timed.get('pending',{}),contact_pending=timed['pole_events']['pending'],
         inherited=[r for r in timed['checks'] if r['t']<start and not r['passed']],
         input_reference=drop(logic['checks']),approval=False)


def replay(m,d):
    originals={x['id']:x for x in d['scenarios']}
    scope=m['operating_scope']
    ensure(scope['profile']=='nominal' and not scope['injected_faults'] and
           set(originals)==set(m['scenarios'])==set(scope['sequences']),
           'Применимы только выбранные штатные последовательности')
    stock=timings(d,downstream=True)
    ports={}
    missing_ports=[]
    for face in d['motor_interfaces']:
        if not face.get('routed'):continue
        route={face['commands'][a]:face['contacts'][a]['owner'] for a in ('close','open')}
        if set(route.values())<=stock.keys():ports.update(route)
        else:missing_ports.extend(route)
    cases=[]
    for key,case in sorted(m['scenarios'].items()):
        r=trial(m,d,key,stock)
        ref=originals[key]
        observations=points(ref,r,{x['t'] for n in ('steps','field') for x in case.get(n,())})
        physical=r['pole_events']
        terminals=output_edges(ref,r,ports,[q['t'] for k in ('steps','field') for q in case.get(k,())])
        gates=requests(m,case,r)
        # Delay-sensitive intervals include every extra transition created by the replay.
        misses=reported_misses(r,{x['t'] for n in ('steps','field') for x in case.get(n,())})
        cases.append(dict(id=key,title=case['title'],field='field' in case,source_hash=digest(case),
             points=observations,terminals=terminals,commands=gates,moves=transitions(r),
             separation=r.get('separation',[]),winding_trace=r['windings'],armatures=r['armatures'],end=case['duration'],
             checks=len(r['checks']),missed=misses,
             boundary_coincidences=physical['coincident'],uncertain=r['uncertain'],same_at_all_events=r['equivalents'],
             arrivals=physical['arrivals'],mechanical_pending=r.get('pending',{}),coil_pending=physical['pending'],
             physical_signature=digest(r),trace=r['trace'],terminal_trace=physical['terminal_trace'],
             unsettled_inputs=sorted({q['button'] for q in gates if not q['available']})))
    missing=sorted({v['id'] for v in d['coils']}-set(stock))
    brief=dict(cases=len(cases),bodies=len(stock),coils=len(d['coils']),poles=sum(len(q['pins']) for q in stock.values()),
        buffers={n:v['preceding'] for n,v in stock.items() if 'preceding' in v},
        omitted=missing,missing_outputs=sorted(missing_ports),
        points=sum(len(q['points']) for q in cases),same_instants=sum(x['with_poles'] for q in cases for x in q['points']),
        timed_checks=sum(q['checks'] for q in cases),failed_checks=sum(len(q['missed']) for q in cases),
        unpaired=sum(z['kind']!='matched' for q in cases for z in q['terminals']),
        unexplained=sum(not z['reference'] and z['level'] and z['terminal'] is not None
                        for q in cases for z in q['terminals']),
        missed_windows=sum(not z['available'] for q in cases for z in q['commands']),
        equivalent_cases=sum(q['same_at_all_events'] for q in cases),physical_approval=False)
    links=m['settings'].get('synthesis',{}).get('service_links',())
    paths=[joined(m,d,link,stock,ports) for link in links]
    if links and d.get('service_load',{}).get('delayed_trace'):
        from .panel_service_cycle import extend,audit
        extra=[]
        for link in links:
            combined=extend(m,d,link)
            if combined is None:continue
            cycle=joined(combined,d,link,stock,ports)
            cycle['running_load']=audit(m,d,cycle)
            extra.append(cycle)
        if extra:
            paths+=extra
            brief['combined']=len(extra)
            brief['loaded_before_command']=sum(p['running_load']['full_request_before_command'] for p in extra)
    from .panel_service_gap import attach as compare_release
    brief.update(compare_release(m,d,paths))
    orders=[q for p in paths for q in p['orders']]
    brief.update(orders=len(orders),order_issues=sum(not q['matched'] for q in orders),
                 linked=len(paths),linked_misses=sum(len(x['missed']) for x in paths),
                 completed_movements=sum(r['status']=='arrived' for x in paths for r in x['results']),
                 already_in_position=sum(r['status']=='already' for x in paths for r in x['results']),
                 uncertain_movements=sum(r['status'] in ('open','other_path') for x in paths for r in x['results']))
    return dict(summary=brief,cases=cases,paths=paths)
