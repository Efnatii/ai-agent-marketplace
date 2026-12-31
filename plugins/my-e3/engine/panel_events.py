"""Time predicates on a sampled piecewise-constant trace and dimensioned sensors."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from itertools import chain
from .common import ensure, fields, integer, number, string
from . import formula as F

TIMED=('event','transition')


def sensor_definition(name, q):
    explicit={'direction','hysteresis','inclusive','on_invalid','lower','upper','calibration'}
    if not explicit.intersection(q):
        return
    ensure(q['kind']=='analog' and q.get('unit') and
           q.get('direction') in ('below','above','inside','outside'),
           'Для преобразования нужны аналоговый вход, порог, единица и направление '+name)
    if 'hysteresis' in q:
        number(q['hysteresis'],0,10**7)
    for k in ('inclusive','on_invalid'):
        if k in q:
            ensure(type(q[k]) is bool, 'Ожидается логическое значение '+k)
    if q['direction'] in ('inside','outside'):
        ensure('threshold' not in q and {'lower','upper'}<=q.keys(),'Нужны две границы окна '+name)
        for k in ('lower','upper'):number(q[k],-1e10,1e10)
        ensure(q['upper']>q['lower'],'Перепутаны границы окна '+name)
        if q['direction']=='outside':
            ensure(2*q.get('hysteresis',0)<q['upper']-q['lower'],'Нет зоны возврата '+name)
    else:
        ensure('threshold' in q and not {'lower','upper'}.intersection(q),'Нужен один порог '+name)
    if 'calibration' in q:
        a=q['calibration']
        fields(a,('input_unit','points','source'),('tolerance',))
        string(a['input_unit'],80);string(a['source'],500)
        number(a.get('tolerance',0),0,1e10)
        ensure('on_invalid' in q,'Нужна реакция на выход из области калибровки '+name)
        pts=a['points']
        ensure(isinstance(pts,list)and 2<=len(pts)<=1024,'Нужны точки калибровки '+name)
        for p in pts:
            fields(p,('raw','value'),())
            for k in ('raw','value'):number(p[k],-1e10,1e10)
        ensure(all(a['raw']<b['raw']for a,b in zip(pts,pts[1:])),'Не возрастают отсчёты датчика '+name)


def sample_shape(x):
    if type(x) is bool:
        return
    fields(x, ('unit',), ('value','valid'))
    string(x['unit'], 80)
    valid = x.get('valid',True)
    ensure(type(valid) is bool, 'Неверный признак достоверности измерения')
    if valid:
        ensure('value' in x, 'Нет численного измерения')
        number(x['value'],-10**10,10**10)
    else:
        ensure('value' not in x, 'Недостоверное измерение задаётся без численного значения')


def step_sensor(q, x, previous=False):
    """Hysteresis in the declared input unit. No guessed polarity or fault response."""
    if type(x) is bool:
        return x
    if not x.get('valid',True):
        return q['on_invalid']
    if q['direction'] in ('inside','outside'):
        expand=(1 if q['direction']=='inside'else -1)*q.get('hysteresis',0) if previous else 0
        lo,hi=q['lower']-expand,q['upper']+expand
        signed=min(x['value']-lo,hi-x['value'])*(1 if q['direction']=='inside'else -1)
        return signed>=0 if q.get('inclusive',False) else signed>0
    upper=q['direction']=='above'
    boundary=q['threshold']+((-1 if upper else 1)*q.get('hysteresis',0) if previous else 0)
    diff=(x['value']-boundary)*(1 if upper else -1)
    return diff>=0 if q.get('inclusive',False) else diff>0


def input_unit(q):
    return q.get('calibration',{}).get('input_unit',q.get('unit'))


def interval(q,x):
    """Return the measured value, the image of its interval and possible invalidity.
    Include every inner discontinuity of slope, including non-monotone tables.
    """
    raw=x.get('value')
    if raw is None:return None,None,True
    e=q.get('tolerance',0)
    a=q.get('calibration')
    if not a:return raw,(raw-e,raw+e),False
    import numpy as np
    pts=a['points']
    xp=[v['raw']for v in pts];yp=[v['value']for v in pts]
    tol=a.get('tolerance',0)
    lower,upper=raw-tol,raw+tol
    lo,hi=max(lower,xp[0]),min(upper,xp[-1])
    if lo>hi:return None,None,True
    value=float(np.interp(raw,xp,yp)) if xp[0]<=raw<=xp[-1] else None
    edges=list(map(float,np.interp([lo,hi],xp,yp)))
    edges.extend(v for k,v in zip(xp,yp)if lo<k<hi)
    return value,(min(edges)-e,max(edges)+e),lo>lower or hi<upper


def variants_at(q,span,invalid,old):
    result={q['on_invalid']} if invalid else set()
    if not span:return result
    lo,hi=span
    candidates={lo,hi}
    # An interval can cross both set points even while both ends agree.
    if q['direction'] in ('inside','outside'):
        center=(q['lower']+q['upper'])/2
        if lo<=center<=hi:candidates.add(center)
    result.update(step_sensor(q,dict(value=v),p)for v in candidates for p in old)
    return result


def prepare(model, steps):
    """Convert only boundary events. Keep raw values and uncertainty as evidence."""
    converted={}
    log=[]
    previous={}
    possible={}
    for step in steps:
        t=step['t']
        values={}
        for name,x in sorted(step['set'].items()):
            ensure(name in model['inputs'],'Внешнее событие не может устанавливать внутренний выход '+name)
            q=model['inputs'][name]
            if type(x) is bool:
                values[name]=x
                if q['kind']=='analog':
                    previous[name]=x
                    possible[name]={x}
                    log.append(dict(t=t,signal=name,mode='discrete',output=x,uncertain=False))
                continue
            ensure(q['kind']=='analog' and 'direction' in q,'Не задана передаточная характеристика '+name)
            ensure(x['unit']==input_unit(q),'Другая единица измерения '+name+' · ожидается '+input_unit(q))
            ensure(x.get('valid',True) or 'on_invalid' in q,
                   'Не определено поведение при потере измерения '+name)
            last=previous.get(name,q.get('default',False))
            old=possible.get(name,{last})
            measured,span,invalid=interval(q,x)
            active=step_sensor(q,dict(value=measured,valid=measured is not None),last)
            variants=variants_at(q,span,invalid,old)
            previous[name]=values[name]=active
            possible[name]=variants
            log.append(dict(t=t,signal=name,mode='measurement',unit=q['unit'],value=measured,
                            raw=x.get('value'),raw_unit=x['unit'],interval=list(span) if span else None,
                            possible_invalid=invalid,valid=measured is not None,output=active,before=last,
                            threshold=q.get('threshold'),lower=q.get('lower'),upper=q.get('upper'),
                            direction=q['direction'],inclusive=q.get('inclusive',False),tolerance=q.get('tolerance',0),
                            hysteresis=q.get('hysteresis',0),uncertain=len(variants)>1,
                            possible=sorted(variants)))
        converted[t]=values
    return converted,log


def validate_time(q):
    mode=q.get('mode','instant')
    ensure(mode in ('instant','steady')+TIMED,'Неизвестный режим проверки')
    timed={'within_ms','after_ms','hold_ms','response','unless','cases'}
    if mode not in TIMED:
        ensure(not timed.intersection(q),'Для временного условия задайте mode=event или transition')
        return
    integer(q.get('within_ms',0),0,10**7)
    integer(q.get('after_ms',0),0,q.get('within_ms',0))
    integer(q.get('hold_ms',0),0,10**7)
    ensure(q.get('response','level') in ('level','rise'),'Укажите уровень или фронт результата')
    if 'unless' in q:
        F.parse(q['unless'])
    if 'cases' in q:
        ensure(type(q['cases']) is list and 0<len(q['cases'])<=4000,'Выберите сценарии')
        for s in q['cases']:
            string(s,180)
        ensure(len(set(q['cases']))==len(q['cases']),'Повтор сценария')


def evaluated(case, exprs):
    """The first trace delta is relative to all zero; changes at one tick are atomic."""
    names=sorted(set(chain.from_iterable(F.names(x) for x in exprs)))
    context={n:False for n in names}
    ticks=[]
    values=[]
    for step in case['trace']:
        context.update({n:bool(v) for n,v in step['delta'].items() if n in context})
        vals=tuple(bool(F.ref(a,context)) for a in exprs)
        if not values or values[-1]!=vals:
            ticks.append(step['t'])
            values.append(vals)
    return ticks,values


def monitor(spec, case):
    exprs=[F.parse(spec[n]) for n in ('given','must','unless') if n in spec]
    ticks,values=evaluated(case,exprs)
    ends=case['duration']
    rising=spec.get('response','level')=='rise'
    lower,upper,held=spec.get('after_ms',0),spec.get('within_ms',0),spec.get('hold_ms',0)
    responses=[]
    stops=[]
    starts=[]
    for i,(t,state) in enumerate(zip(ticks,values)):
        if state[0] and ((i==0 and spec['mode']=='event') or (i>0 and not values[i-1][0])):
            starts.append(t)
        if state[1] and (i==0 or not values[i-1][1]):
            responses.append([t,None])
        if i and not state[1] and values[i-1][1]:
            responses[-1][1]=t
        if len(state)>2 and state[2] and (i==0 or not values[i-1][2]):
            stops.append(t)
    begin=[t for t,_ in responses]
    out=[]
    for t in starts:
        lo,hi=t+lower,t+upper
        sample=values[bisect_right(ticks,t)-1]
        i=bisect_left(stops,t)
        stop=t if len(sample)>2 and sample[2] else stops[i] if i<len(stops) else None
        first=bisect_left(begin,lo) if rising else max(0,bisect_right(begin,lo)-1)
        onset=None
        pending=False
        for start,end in responses[first:]:
            if start>hi or (stop is not None and start>=stop):
                break
            if rising and start==0:  # no rising edge is known at initialization
                continue
            candidate=max(lo,start)
            if (end is not None and candidate>=end) or candidate>hi:
                continue
            # Half-open response interval. A pulse dropping exactly at the minimum qualifies.
            if end is not None and end<candidate+held:
                continue
            if stop is not None and (candidate>=stop or candidate+held>stop):
                continue
            if candidate+held>ends:
                pending=True
                continue
            onset=candidate
            break
        if onset is not None:
            result='met'
        elif stop is not None and stop<=hi:
            result='cancelled'
        elif ends<hi or pending:
            result='incomplete'
        else:
            result='late_or_missing'
        out.append(dict(case=case['id'],start=t,earliest=lo,deadline=hi,response=onset,
                        elapsed_ms=None if onset is None else onset-t,hold_ms=held,
                        cancel=stop,margin_ms=None if onset is None else hi-onset,result=result))
    return out


def evaluate(spec, scenarios):
    chosen=set(spec.get('cases',[]))
    selected=[s for s in scenarios if not chosen or s['id'] in chosen]
    ensure(not chosen or chosen=={s['id'] for s in selected}, 'Не найдены сценарии временного условия')
    events=[e for case in selected for e in monitor(spec,case)]
    missed=[e for e in events if e['result']=='late_or_missing']
    seen=[e['elapsed_ms'] for e in events if e['result']=='met']
    pending=sum(e['result']=='incomplete' for e in events)
    uncertain=sorted(s['id'] for s in selected if s.get('uncertain') or not s.get('equivalents',True))
    no_trigger=sorted(chosen-{e['case'] for e in events})
    no_response=sorted(chosen-{e['case'] for e in events if e['result']!='cancelled'}-set(no_trigger))
    observed=bool(missed) or bool(seen and not pending and not uncertain and not no_trigger and not no_response)
    return dict(id=spec['id'],title=spec['title'],refs=spec['refs'],mode=spec['mode'],
                within_ms=spec.get('within_ms',0),after_ms=spec.get('after_ms',0),
                triggers=len(events),matched=len(seen),incomplete=pending,observed=observed,
                without_trigger=no_trigger,cancelled_only=no_response,
                cancelled=sum(e['result']=='cancelled' for e in events),failed=len(missed),
                uncertain_sources=uncertain,passed=bool(observed and not missed),
                minimum=min(seen,default=None),maximum=max(seen,default=None),
                counterexample=next(iter(missed),{}),scope='Только наблюдавшиеся истории и заданное окно',
                observations=events)


def relative_order(spec,scenarios):
    """Match fresh, separate response edges before the next request, without inventing a deadline."""
    chosen=set(spec['cases'])
    terms=[F.parse(spec[n]) for n in ('given','must')]
    matches=[]
    indeterminate=set()
    missing=set(chosen)
    for case in scenarios:
        key=case['id']
        if key not in chosen:continue
        ticks,values=evaluated(case,terms)
        starts=[t for i,t in enumerate(ticks) if i and values[i][0] and not values[i-1][0]]
        rises=[t for i,t in enumerate(ticks) if i and values[i][1] and not values[i-1][1]]
        if case.get('uncertain') or not case.get('equivalents',True):indeterminate.add(key)
        for i,start in enumerate(starts):
            missing.discard(key)
            nxt=starts[i+1] if i+1<len(starts) else None
            j=bisect_left(rises,start)
            reply=rises[j] if j<len(rises) and (nxt is None or rises[j]<nxt) else None
            high_before=values[bisect_left(ticks,start)-1][1]
            status=('preexisting' if high_before else 'same_instant' if reply==start else
                    'responded' if reply is not None else 'overrun' if nxt is not None else 'open')
            matches.append(dict(case=key,start=start,response=reply,next_start=nxt,status=status,
                    observed_until=case['duration'],elapsed_ms=reply-start if reply is not None else None))
    failed=[x for x in matches if x['status'] in ('preexisting','same_instant','overrun')]
    incomplete=bool(missing or indeterminate or any(x['status']=='open' for x in matches))
    return (False if failed else None if incomplete or not matches else True),dict(
        without_trigger=sorted(missing),uncertain=sorted(indeterminate),rows=matches,
        failed=[x['case'] for x in failed],deadline_ms=None,physical_approval=False)


def timed_properties(model, results):
    return [evaluate(spec,results['scenarios']) for _,spec in sorted(model['properties'].items())
            if spec.get('mode') in TIMED]
