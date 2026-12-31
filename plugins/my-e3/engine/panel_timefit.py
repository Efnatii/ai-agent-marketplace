"""Separate the source minimum, chosen settings, sampled guards and real trace.

The feasibility check is local and conditional. A positive fit is a new
hypothesis only. Pulse segments never straddle a break or a power reset.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import z3

from . import formula as F
from .panel_windows import _edges


def measure(q,model,data):
    k=q['output']
    cancel=F.parse(q['unless']) if q.get('unless') else None
    cases={c['id']:c for c in data.get('scenarios',[])}
    segments=[]
    unknown=[]
    missed=[]
    for name in q['cases']:
        c=cases.get(name)
        if c is None or c.get('uncertain') or not c.get('equivalents',False):
            unknown.append(name)
            continue
        state=defaultdict(bool)
        begin=None
        full=0
        for step in c['trace']:
            t=step['t']
            state.update(step['delta'])
            active=bool(state[k])
            abort=bool(cancel and F.ref(cancel,state))
            if active and abort:
                missed.append(dict(case=name,t=t,reason='live_during_cancel'))
            if begin is None and active:begin=t
            if begin is not None and not active:
                width=t-begin
                allowed=width>q['min_exclusive_ms'] and ('max_ms' not in q or width<=q['max_ms'])
                passed=(width<=q.get('max_ms',width)) if abort else allowed
                row=dict(case=name,start=begin,end=t,width_ms=width,cancelled=abort,passed=passed)
                segments.append(row)
                if not passed:missed.append(row)
                if not abort:full+=1
                begin=None
        if begin is not None:
            # A cut record cannot prove a completed command, even if its
            # current length already exceeds the lower bound.
            width=c['duration']-begin
            bad='max_ms' in q and width>=q['max_ms']
            row=dict(case=name,start=begin,end=None,width_ms=width,cancelled=False,passed=False if bad else None)
            segments.append(row)
            if bad:missed.append(row)
            unknown.append(name)
        if not full:unknown.append(name)
    complete=[r['width_ms'] for r in segments if not r['cancelled'] and r['end'] is not None]
    return (False if missed else None if unknown or not complete else True),dict(
        output=k,minimum_exclusive_ms=q['min_exclusive_ms'],maximum_ms=q.get('max_ms'),completed=len(complete),
        shortest_ms=min(complete,default=None),longest_ms=max(complete,default=None),unknown=sorted(set(unknown)),
        first_failed=next(iter(missed),None),segments=segments,
        scope='Непрерывные импульсы на выходе модели. Останов выделен отдельно. Исполнение на клеммах требует измерения.')


def sampled(m,data):
    """Independent logical brackets, from forced observations only.

    A rise in (a,b] and a fall in (c,d] bound one continuous pulse to
    (c-b,d-a). These are open bounds, not the generator's nominal setting.
    A cancellation or a second pulse invalidates the one-shot assumption.
    """
    from .panel_cells import pulse_spec
    cases={x['id']:x for x in data.get('scenarios',[])}
    opened={}
    rows=[]
    for z in data['preflight'].get('sampled_edges',[]):
        key=z['case'],z['signal']
        rule=m['logic'][z['signal']]
        if rule.get('behavior') not in ('hold','edge'):continue
        if z['edge']=='rise':
            opened[key]=z
            continue
        first=opened.pop(key,None)
        if first is None:continue
        code,signal=key
        case=cases.get(code)
        low=z['after']-first['through']
        high=z['through']-first['after']
        stop=F.parse(rule['reset']) if rule.get('reset') else None
        observed=False
        cancelled=False
        start=finish=None
        if case:
            edges=_edges(case,{signal})[signal]
            offered=[pair for pair in edges if first['after']<pair[0]<=z['through']]
            early=any(t<=first['after'] and (u is None or u>first['after'])for t,u in edges)
            if len(offered)==1 and not early:
                start,finish=offered[0]
                states=defaultdict(bool)
                for event in case['trace']:
                    states.update(event['delta'])
                    if start<=event['t']<=z['through'] and (
                        (stop and F.ref(stop,states)) or ('supply' in rule and not states[rule['supply']])):
                        cancelled=True
                        break
                observed=bool(first['after']<start<=first['through'] and finish is not None and z['after']<finish<=z['through'])
        spec=pulse_spec(m,rule)
        nominal=rule.get('release_ms',1)
        rows.append(dict(case=code,signal=signal,refs=z['refs'],start_interval=[first['after'],first['through']],
            end_interval=[z['after'],z['through']],after_start=first['expected'],before_end=z['previous'],after_end=z['expected'],
            min_exclusive=low,max_exclusive=high,ticks=[low+1,high-1],nominal=nominal,
            strict_min=spec['values'].get('LIMIT') if spec else None,measure=spec['id'] if spec else None,
            sampled_only=True,one_tick=high-low==2,observed=observed,actual=[start,finish],cancelled=cancelled,
            aligned=low<nominal<high if start is not None and not cancelled else None))
    return rows


def real(number):
    return z3.RealVal(str(Decimal(str(number))))


def limit_settings(res,receiver,lag,threshold,bounds,trigger_min=0,*,configured=None):
    """Solve on integer milliseconds and the actual device pitch.

    Compare using exact decimal inputs. Treat a result within the rounding
    quantum of a bound conservatively and recheck the displayed tolerance.
    """
    t=z3.Int('duration_ms')
    step=z3.Int('steps')
    a=res['limits']
    formula=(real(a.get('capacity',0)) if 'capacity' in a else t)*real(a['tolerance'])
    tolerance=formula+real(a.get('open_ms',0))+t*real(a.get('range',0))
    # Integer nanoseconds. Round ties to even, matching the catalogue model.
    x=tolerance*1_000_000
    n=z3.ToInt(x)
    rounded=z3.If(x-n<real('0.5'),n,z3.If(x-n>real('0.5'),n+1,z3.If(n%2==0,n,n+1)))
    width=1_000_000*t-rounded-real(lag)*1_000_000
    longest=1_000_000*t+rounded+real(lag)*1_000_000
    minimum=max(threshold,receiver)
    support=[t>=1,t<=10**7,t<=real(a.get('capacity',10**7)),step>=1,t==step*real(a['ms']),
             width>real(minimum)*1_000_000,width>=real(trigger_min)*1_000_000]
    def first(extra):
        opt=z3.Optimize()
        opt.set(rlimit=150000)
        opt.add(*support,*extra)
        opt.minimize(t)
        r=opt.check()
        if r!=z3.sat:return str(r),None
        value=opt.model().eval(t).as_long()
        return 'sat',value
    status,shortest=first([])
    out=dict(status=status,minimum_ms=shortest,sampled_fit='absent',including_spread='absent')
    if bounds and shortest is not None:
        low,high=bounds
        include=[t>low,t<high]
        common,nominal=first(include)
        robust_rules=include+[width>low*1_000_000,longest<high*1_000_000]
        robust,guaranteed=first(robust_rules)
        if configured is not None:
            marker,_=first(robust_rules+[t==real(configured)])
            out.update(configured_ms=configured,configured_robust=marker)
        out.update(sampled_fit=common,nominal_with_samples=nominal,including_spread=robust,with_samples_and_spread=guaranteed)
    return out


def outputs(data):
    """Observe the actual signal. Boundary fixtures assess only the measuring algorithm."""
    cases={q['id']:q for q in data.get('scenarios',[])}
    measured=[]
    for cell in data.get('cell_plan',[]):
        if not cell.get('pulse_ref'):continue
        signal=cell['signal']
        limit=cell['strict_min_ms']
        candidates=[t for t in data.get('command_windows',[])if t['signal']==signal]
        valid=[]
        incomplete=[]
        cancelled=[]
        for t in candidates:
            c=cases.get(t['case'])
            if not c or c.get('uncertain') or not c.get('equivalents',False):incomplete.append(t)
            elif t['status']=='cancelled':cancelled.append(t)
            elif t['kind']=='width' and t.get('end') is not None and t.get('ms') is not None:valid.append(t)
            else:incomplete.append(t)
        failed=[t for t in valid if t['ms']<=limit]
        measured.append(dict(signal=signal,limit_ms=limit,basis=cell['pulse_ref'],
            binding=cell['pulse_basis'],complete=len(valid),cancelled=len(cancelled),unknown=len(incomplete),
            shortest_ms=min((q['ms']for q in valid),default=None),longest_ms=max((q['ms']for q in valid),default=None),
            failed=len(failed),first_failed=next(iter(failed),None),cases=sorted({r['case']for r in valid}),
            passed=False if failed else None if not valid or incomplete else True,
            scope='Участки команды в модели. Отмена и потеря питания выделены отдельно. Измерение на зажимах требуется.'))
    return measured


def study(m,data):
    guards=sampled(m,data)
    by_signal=defaultdict(list)
    for g in guards:
        if g['aligned'] is not None:by_signal[g['signal']].append(g)
    cells={u['signal']:u for u in data.get('cell_plan',[])}
    fits=[]
    for pair in data.get('timing_couplings',[]):
        a,b=pair['source'],pair['sink']
        src=cells[a]
        target=cells[b]
        rec=target.get('device')
        selected=src.get('device')
        if not rec or not selected:continue
        guards_a=by_signal[a]
        lower=max((x['min_exclusive'] for x in guards_a),default=None)
        upper=min((x['max_exclusive'] for x in guards_a),default=None)
        bounds=[lower,upper] if guards_a else None
        threshold=src.get('strict_min_ms') or 0
        receiver=rec['upper']
        lag=selected['additional']
        details=[]
        for row in data.get('timer_choices',[]):
            if row['signal']!=a:continue
            deny=[k for k,v in row['tests'].items() if not v and k not in ('precision','duration')]
            spec=m['resources'][row['device']]
            form=dict(device=row['device'],article=row['article'],explicit=row['explicit'],step=row['step'],
                      current=row['chosen'],excluded=deny)
            if deny:form.update(status='excluded')
            else:form.update(limit_settings(spec,receiver,lag,threshold,bounds,rec.get('minimum',0),
                                                  configured=src['ms'] if row['chosen'] else None))
            details.append(form)
        current=next(q for q in details if q['current'])
        binding=[g['case'] for g in guards_a if g['min_exclusive']==lower or g['max_exclusive']==upper]
        fits.append(dict(source=a,sink=b,nominal=src['ms'],wait_ms=target['ms'],strict_min=threshold,
             basis=src.get('pulse_ref'),refs=pair['refs'],sender=selected['article'],receiver=rec['article'],
             additional=lag,receiver_upper=receiver,trigger_min_ms=rec.get('minimum',0),
             margin=pair.get('minimum'),joint=pair.get('verified'),
             current=current,alternatives=details,sampled_bounds=bounds,
             guards=[q['case']for q in guards_a],tight=binding,integer_setting=[lower+1,upper-1] if bounds else None,
             scope='Отдельная оценка пары при фиксированном получателе. Интервалы наблюдений ограничивают одиночный импульс без отмены. Сценарии остаются неизменны.',
             application='Указанная ступень не является рекомендацией к наладке. Численная совместимость не подтверждает режим прибора.'))
    return dict(pulse_guards=guards,time_fit=fits,pulse_outputs=outputs(data))
