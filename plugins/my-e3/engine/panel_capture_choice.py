"""Screen a receiving delay and its physical load as one timing problem.

The command floor is strict. The contact must make *before* removal of the
starting path. Clock error, positive and negative delays and buffer delays
are retained separately. The grid optimum is a proposal for a fresh replay.
"""
from decimal import Decimal as D

from .common import ensure
from .panel_rules import VOLTAGES
from .panel_technology import devices


def fit(floor,deadline,make,spec):
    """Exact maximin on a linear tolerance envelope with discrete settings."""
    step,rate,loss,gain,guard,cut,close=(D(str(x)) for x in
        (spec['step'],spec['rate'],spec['minus'],spec['plus'],floor,deadline,make))
    ensure(step>0 and 0<=rate<1 and min(loss,gain,guard,cut,close)>=0,'Недопустимый интервал захвата')
    low=(guard+loss)/(step*(1-rate))
    high=(cut-close-gain)/(step*(1+rate))
    start=max(1,int(low.to_integral_value(rounding='ROUND_FLOOR'))+1)
    last=int(high.to_integral_value(rounding='ROUND_CEILING'))-1
    if spec.get('capacity') is not None:last=min(last,int(D(str(spec['capacity']))//step))
    bound=max(1,int(cut//step))
    if spec.get('capacity') is not None:bound=min(bound,int(D(str(spec['capacity']))//step))
    # Monotone bounds. The greatest minimum is on one of the two steps
    # adjoining the intersection, or an endpoint of the feasible interval.
    ideal=(cut-close-gain+guard+loss)/(2*step)
    t=int(ideal.to_integral_value(rounding='ROUND_FLOOR'))
    def check(i):
        ms=i*step
        lo=ms*(1-rate)-loss
        hi=ms*(1+rate)+gain
        return dict(nominal_ms=float(ms),earliest_ms=round(float(lo),9),
            latest_ms=round(float(hi),9),after_floor_ms=round(float(lo-guard),9),
            holding_ms=round(float(cut-hi-close),9),
            margin_ms=round(float(min(lo-guard,cut-hi-close)),9),inside=lo>guard and hi+close<cut)
    picked=max((check(i)for i in sorted({min(max(j,1),bound)for j in (start,last,t,t+1)}) if 1<=i<=bound),
               key=lambda z:(z['margin_ms'],-z['nominal_ms']),default=None)
    count=max(0,last-start+1)
    ensure(bool(count)==bool(picked and picked['inside']),'Расхождение границ уставки')
    return dict(passed=bool(count),possible=count,first_ms=float(start*step) if count else None,
                last_ms=float(last*step) if count else None,best=picked,
                min_strict_ms=floor,deadline_ms=deadline,operate_ms=make,
                step_ms=spec['step'],grid_points=bound,installed=False,approval=False)


def profile(card,dc_voltage,ac_voltage,load_ma):
    # Equipment data are fixed library facts. No user-adjustable period is
    # allowed to raise the permitted output current or substitute dry inputs.
    volts=dc_voltage-card['drop_v']
    raw=card['nominal_ma']
    checks=dict(power=card['min_v']<=ac_voltage<=card['max_v'],
        sink=raw<=card['sink_ma'] and dc_voltage<=card['maximum_dc'],
        voltage=card['low_v']<=volts and dc_voltage<=card['high_v'],
        load=load_ma is not None and load_ma>=card['minimum_ac_ma']
             and ac_voltage*load_ma>=card['minimum_mw']
             and ac_voltage*1000>=card['minimum_mv'] and ac_voltage*load_ma/1000<=card['ac15_va'])
    return dict(passed=all(checks.values()),conditions=checks,control_v=volts,
        volts=dc_voltage,nominal_ma=raw,load_ma=load_ma,
        min_dc=round(card['low_v']+card['drop_v'],4),max_dc=min(card['high_v'],card['maximum_dc']),
        open=['peak','dropout_at_leakage','hot_coil','isolation','re-energization',
              'assembly_clearance','controller_power','actuator_response'],verified=False)


def proposals(model,data,pairs):
    """Check only a direct, dedicated start and an in-domain single load."""
    cells={r['signal']:r for r in data.get('cell_plan',[])}
    rails=data.get('supply_map',{})
    dc=[k for k,q in rails.items()if q.get('source')=='CONTROL' and q.get('domain')=='DC24'
        and q.get('found') and len(q.get('pair',[]))==2]
    all_choices=[]
    for pair in pairs:
        source=pair['source'];delay=pair['sink']
        origin=cells[source]
        minimum=origin.get('strict_min_ms')
        cell=cells[delay]
        selected=cell.get('device') or {}
        bind=data.get('integrated_timers',{}).get(delay)
        if not bind or not minimum or not pair.get('observed') or not selected:continue
        samples=[p for trial in pair['trials']for p in trial.get('samples',())]
        active=[(s,r)for s in samples for r in s.get('capture',()) if r['windows']]
        if not active:continue
        hold=active[0][1]
        make=hold.get('make_ms')
        if not make:continue
        path=[r for r in data.get('wire_contacts',()) if r['output']==delay]
        if len(path)!=1 or path[0]['drive']!=source or path[0]['kind']!='no' or not path[0].get('pins'):
            continue
        crossings=[r for r in data.get('group_usage',()) if r['owner']==path[0]['owner'] and
                   r['group']==path[0]['group_no']]
        if len(crossings)!=1 or crossings[0]['targets']!=[delay] or crossings[0]['kind']!='no':continue
        events=[]
        cutoffs=[]
        for trial,row in active:
            for w in row['windows']:
                if not w.get('required_after'):continue
                prior=[(t,off) for t,off in trial['producer_edges'] if t<=w['begin'] and off is not None
                       and off>w['begin']]
                if len(prior)==1:
                    start,stop=prior[0]
                    item=(round(w['until']-start,8),trial['case'])
                    events.append(item)
                    if w['until']<stop:cutoffs.append(item)
        if not events:continue
        deadline,case=min(events)
        nominal=selected['nominal']
        lag=selected['additional']
        tech=model['resources'][selected['device']]['limits']
        err=tech.get('open_ms',0)+(tech.get('capacity') or 0)*tech['tolerance']
        slope=tech.get('range',0)+(0 if tech.get('capacity') else tech['tolerance'])
        current=fit(minimum,deadline,make,dict(step=selected['step'],rate=slope,
                    capacity=tech.get('capacity'),minus=err+lag,plus=err+lag))
        current.update(controller=selected['article'],interface=None,change=False)
        options=[current]
        group=next((x for x in data.get('timer_switching',[]) if x['signal']==delay),{})
        ac=VOLTAGES.get(rails[cell['supply']]['domain'])
        if len(dc)==1 and ac and rails[cell['supply']]['domain'].startswith('AC'):
            for spec in devices().get('timed_isolators',[]):
                profile_check=profile(spec,VOLTAGES[rails[dc[0]]['domain']],ac,group.get('current_ma'))
                candidate=fit(minimum,deadline,make,dict(step=spec['step_ms'],rate=spec['accuracy'],
                              minus=spec['base_error_ms']+lag+spec['pickup_ms'],
                              plus=spec['base_error_ms']+lag+spec['release_ms']))
                candidate.update(controller=spec['controller'],interface=spec['interface'],
                    mode=spec['mode'],rail=dc[0],change=True,compatibility=profile_check,
                    activation='dry',feed=cell['supply'],sender_pins=path[0]['pins'],
                    sender_owner=path[0]['owner'],source=spec['controller_doc'],interface_doc=spec['interface_doc'],
                    conditions=['dry_input','sustained','input_1_ms','separate_supply','no_auto_acceptance'])
                options.append(candidate)
        best=max((r for r in options if r['passed'] and r.get('compatibility',{}).get('passed',True)),
                 key=lambda r:r['best']['margin_ms'],default=None)
        all_choices.append(dict(source=source,timer=delay,coil=hold['sink'],current_ms=nominal,
                        limiting_case=case,external_cut=min(cutoffs) if cutoffs else None,
                        ideal_late_ms=round(nominal+lag+make,8),
                        ideal_gap_ms=round(min(cutoffs)[0]-nominal-lag-make,8) if cutoffs else None,
                        options=options,pick=options.index(best) if best else None,
                        approval=False,adoptable=False,requires_replay=True,
                        scope='Поиск на сетке. Пределы прежнего опыта и паспортные данные. '
                              'Работа входа, нагрузки и возврата питания проверяется отдельно.'))
    return all_choices


def replay(model,data,choice,solution=None):
    """Project a *proposal*, including early termination and power loss.

    Take the union of all source starts, even those that never reached the
    old pickup threshold. Keep the nominal test verdict separate from the
    corner observer. No changing the project, timer selection or contacts.
    """
    from collections import Counter
    from .panel_windows import _edges,_sample
    from .panel_sequence import simulate
    from .panel_wired import Compiled
    from .panel_capture import capture
    if choice.get('pick') is None:return
    q=choice['options'][choice['pick']]
    if not q['passed']:return
    opt=q['best']
    a,b,k=choice['source'],choice['timer'],choice['coil']
    cell=next(z for z in data['cell_plan']if z['signal']==a)
    widths=(_sample(cell,-1,True),cell['device']['nominal'],_sample(cell,1,True))
    times=(opt['earliest_ms'],opt['nominal_ms'],opt['latest_ms'])
    if solution is not None:
        ensure(solution['viable'] and not solution['installed'],'Нужна отдельная расчётная гипотеза')
        widths=tuple(solution['source'][r]for r in ('early','setting','late'))
        times=tuple(solution['timer'][r]for r in ('early','setting','late'))
    ctrl={key:data[key]for key in ('contacts','receivers','actions')}
    exposed=[r for r in data['scenarios']if _edges(r,{a})[a]]
    watched={s for s,p in model['logic'].items()if p.get('role')=='command'} | {a,b,k}
    graph=Compiled(model,data)
    other=watched-{a,b,k}
    def actions(v):
        return sorted((step['t'],s,int(level)) for step in v['trace']
                      for s,level in step['delta'].items()if s in other)
    from .panel_terminal_events import evaluate,counts
    policies=[r for r in data.get('_terminal_policies',())if r['name']==a and r['mapped']]
    corners=[]
    cases=[]
    for i,j in ((1,1),(0,2),(2,0),(0,0),(2,2)):
        width,delay=widths[i],times[j]
        stats=Counter()
        worst=None
        terminal=[]
        for row in exposed:
            # Circuit paths are immutable. Reuse only the conductance
            # cache keyed by the complete vector of pole positions.
            ensure(not graph.positions and not graph.drivers and not graph.reported_inputs,
                   'Посторонняя подмена контакта или сигнала')
            runner=dict(ctrl,_compiled=graph,_hardware_time={a:width,b:delay})
            test=simulate(model,runner,model['scenarios'][row['id']])
            held=next(x for x in capture(data,graph,test,b)if x['sink']==k)
            stats[held['state']]+=1
            for policy in policies:
                observation=evaluate(policy,test)
                if observation:terminal.append(observation)
            old=_edges(row,{a,b,k})
            now=_edges(test,{a,b,k})
            issues=[]
            if not test.get('clock_replay',{}).get('matched'):issues.append('shadow')
            if test.get('uncertain'):issues.append('uncertain')
            if held['state'] in ('lost','race','horizon','path_disagreement','unknown'):issues.append('capture')
            if len(old[k])!=len(now[k]):issues.append('activation')
            if len(old[a])!=len(now[a]):issues.append('starts')
            previous,observed=actions(row),actions(test)
            if Counter(x[1:]for x in previous)!=Counter(x[1:]for x in observed):
                issues.append('actuator')
            if test.get('clock_observation') and not test['clock_observation']['passed']:issues.append('window')
            if test.get('event_observation') and not test['event_observation'].get('passed',True):issues.append('observation')
            for at,_ in now[b]:
                before=[at-t for t,end in now[a]if t<=at and (end is None or end>at)]
                if len(before)!=1 or before[0]<=q['min_strict_ms']:issues.append('floor')
            spans=[w['margin_ms'] for w in held['windows'] if w.get('required_after') and 'margin_ms'in w]
            if spans and (worst is None or min(spans)<worst['margin_ms']):
                worst=dict(case=row['id'],margin_ms=min(spans))
            failed=[x for x in test['checks'] if not x['passed']]
            if not test['passed']:stats['failed']+=1
            if failed:stats['check_misses']+=1
            if not test.get('equivalents'):stats['nominal_offset']+=1
            if issues or failed or not test['passed']:
                cases.append(dict(id=row['id'],producer_ms=width,timer_ms=delay,index=len(corners),
                    issues=sorted(set(issues)),status=held['state'],passed=test['passed'],previous=row['passed'],
                    before={s:old[s]for s in (a,b,k)},after={s:now[s]for s in (a,b,k)},
                    checks=failed,errors=[{k:v.get(k)for k in ('t','signal','intent','contacts')if k in v}
                         for v in test.get('errors',[])if 'signal' in v][:2],
                    command_change=[previous,observed]if 'actuator'in issues else None))
            if row['passed'] and not test['passed']:stats['new_failure']+=1
            if issues:stats['issues']+=1
        corners.append(dict(producer_ms=width,timer_ms=delay,assessed=len(exposed),states=dict(stats),
             worst=worst,event_clear=bool(exposed and not stats['issues']),
             terminals=counts(terminal)if policies else None,
             terminal_cases=[t for t in terminal if t['issues']or t['pending']or t['required']]))
    return dict(cases=cases,exposed=len(exposed),checked=sum(q['assessed']for q in corners),corners=corners,
                event_clear=all(q['event_clear']for q in corners),
                unchanged_criteria=not any(q['states'].get('new_failure')for q in corners),
                installed=False,approval=False,
                scope='Прогноз на прежней топологии при новых задержках. Замена аппарата и питания требует отдельной сборки.')
