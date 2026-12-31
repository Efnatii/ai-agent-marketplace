"""Timing interfaces. Exact articles only. A part profile does not imply purchase or approval."""
from collections import defaultdict
from .common import ensure, fields, number, string

FINDER='https://cdn.findernet.com/app/uploads/S84EN.pdf'
OMRON='https://assets.omron.eu/downloads/latest/datasheet/en/l220_h5cc_digital_timer_datasheet_en.pdf?v=1'
FINDER_84={'84.02.0.024.0000','84.02.0.230.0000'}


def validate(q):
    if 'timing_interface'not in q:return
    t=q['timing_interface']
    ensure(q['category']=='time_unit','Условия запуска задаются для таймера')
    fields(t,('function','control','source'),('power_off_ms','ready_ms','on_restore','on_reset'))
    string(t['source'],470)
    string(t['function'],40)
    ensure(t['control']in ('edge','maintained','on_delay','off_delay','unknown'),
           'Укажите, нужен ли фронт или удерживаемый вход')
    for k in ('on_restore','on_reset'):
        ensure(t.get(k,'unknown')in ('high','new_edge','unknown'),'Укажите действие при возврате '+k)
    for k in ('power_off_ms','ready_ms'):
        if k in t:number(t[k],0,10**7)


def profile(q,style):
    model=q.get('limits',{}).get('model')
    art=q.get('article')
    t=q.get('timing_interface')
    code=t['function']if t else model
    ref=dict(control='unknown',on_reset='unknown',on_restore='unknown',power_off_ms=None,
             ready_ms=None,function=code,source=q.get('source'),part=art,declared=t is not None,reference=None)
    if t:ref.update(t)
    if art in FINDER_84 and code in ('AC/DC','AC','DC','DE','BE'):
        n=code if code!='AC/DC'else {'ton':'AC','hold':'DC'}.get(style)
        if n:
            ref.update(function=n,control={'AC':'on_delay','DC':'maintained','DE':'edge','BE':'off_delay'}[n],
                       power_off_ms=max(500,ref['power_off_ms'] or 0),recovery='upper_bound',
                       input_min=40,reset_min=40,reference=FINDER+'#page=3',diagram=FINDER+'#page=6',
                       source='Finder 84.02 · V-2026 · с. 3, 6')
    elif art in ('H5CC-A','H5CC-AD','H5CC-AS','H5CC-ASD') and code in ('E','A-1'):
        w=q['limits'].get('min_ms')
        ref.update(control='edge' if code=='E' else 'on_delay',on_restore='high',on_reset='high',recovery='minimum',
            power_off_ms=max(500,ref['power_off_ms'] or 0),ready_ms=max(250,ref['ready_ms'] or 0),
            input_min=1 if w==1 else 20,setting_known=w in (1,20),reference=OMRON+'#page=5',
            reset_min=1 if w==1 else 20,diagram=OMRON+('#page=22' if code=='E' else '#page=20'),
            source='Omron '+art+' · L220-E1-3-4 · с. 5–7, 20, 22')
    ref['mismatch']=bool(ref['control']=='maintained' and style in ('hold','edge'))
    ref['guard']=bool(style in ('hold','edge') and 'high' in (ref['on_restore'],ref['on_reset']))
    return ref


def readiness(cell,events,case,inputs):
    """Separate low on a powered control input from an interruption of the supply."""
    q=cell['device']
    spec=q['interface']
    rail=cell['supply']
    name=cell['signal']
    if not events:return []
    intervals=[]
    last_down=None
    power_on=None
    last=False
    for frame in events:
        changes=frame['delta']
        t=frame['t']
        new=bool(changes.get(rail,last))
        if new and not last:
            power_on=t
        if last and not new:
            intervals.append((last_down,power_on,t))
            last_down=t
        last=new
    if last:intervals.append((last_down,power_on,None))
    findings=[]
    for loss,back,end in intervals:
        attempts=[r for r in inputs if back<=r['begin'] and (end is None or r['begin']<end)]
        gap=back-loss if loss is not None else None
        power_limit=spec.get('power_off_ms')
        rating=spec.get('ready_ms')
        # A full excursion of the supply inside a longer logical LOW still
        # invalidates an inference based exclusively on the B input.
        for r in attempts:
            if loss is not None and (r['low_ms']is None or r['begin']-r['low_ms']<=back):
                r['power_cycle']=True
                r['power_gap']=gap
                r['power_limit']=power_limit
                r['power_recovery']=('unknown' if power_limit is None else
                                     'unproven' if gap<power_limit else 'sufficient')
                if r['low_ms']is not None:
                    r['low']='power_cycle'
                    if r['status']not in ('unobserved','uncertain') and r['high']!='too_short':
                        r['status']='inside' if r['power_recovery']=='sufficient' and r['high']=='sufficient' else 'partial'
        if loss is not None and gap is not None and (power_limit is None or gap<power_limit):
            findings.append(dict(kind='power_reset',time=back,observed=gap,minimum=power_limit,
                channel=rail,signal=name,case=case,article=q['article'],profile=spec,
                consequence='Возврат питания не доказывает сброс таймера',refs=cell['refs']))
        if rating is not None and attempts and back>0:
            row=attempts[0]
            offset=row['begin']-back
            if offset<rating:
                findings.append(dict(kind='ready',time=row['begin'],observed=offset,minimum=rating,
                    channel=rail,signal=name,case=case,article=q['article'],profile=spec,
                    consequence='Вход может попасть в период готовности после подачи питания',refs=cell['refs']))
    return findings


def compatibility(cell,case,inputs):
    """Compare the requested history with a bare candidate at the actual SET.

    A bare candidate is a diagnostic counterexample. It is never substituted
    into the generated circuit or marked as a tested hardware implementation.
    """
    q=cell['device'];spec=q['interface'];n=cell['signal']
    if not (spec['mismatch']or spec['guard']):return []
    state=defaultdict(bool)
    snapshots=[]
    for frame in case['trace']:
        state.update(frame['delta'])
        snapshots.append((frame['t'],bool(state[n]),bool(state[cell['supply']])))
    findings=[]
    for start in inputs:
        a,b=start['begin'],start['end']
        def emit(kind,t,text):
            findings.append(dict(signal=n,case=case['id'],article=q['article'],kind=kind,time=t,
                channel='SET',observed=t-a,minimum=None,profile=spec,consequence=text,refs=cell['refs']))
        if b is not None and spec['mismatch']:
            if any(t==b and active and powered for t,active,powered in snapshots):
                emit('maintained',b,'Вход снят, функция требует удержания. Режим с поддерживаемым входом сам по себе отпускает выход.')
        if spec['guard']and not start['picked_up']:
            if any(t==a and not active and powered for t,active,powered in snapshots):
                emit('rearm',a,'На SET появился уровень без нового разрешённого пуска. Нужна физическая защита от повторной выдачи.')
    return findings


def assess(model,data,runs):
    events=defaultdict(list)
    for row in runs:events[row['signal'],row['case']].append(row)
    details=[]
    for cell in data.get('cell_plan',[]):
        if not cell.get('device'):continue
        for case in data.get('scenarios',[]):
            if case.get('uncertain')or not case.get('equivalents'):continue
            rows=events.get((cell['signal'],case['id']),[])
            details+=readiness(cell,case['trace'],case['id'],rows)
            details+=compatibility(cell,case,rows)
    return details

def criterion(check,data):
    name=check['output'];aspect=check['aspect'];cases=set(check['cases'])
    traces=[x for x in data.get('timer_inputs',())if x['signal']==name and x['case'] in cases]
    seen=set()
    failures=[];pending=[];values=[]
    if aspect in ('high','low'):
        for x in traces:
            if not x['picked_up']:continue
            if aspect=='low' and (x['low_ms']is None or x.get('power_cycle')):continue
            if x.get('status')=='uncertain':continue
            name0=x['case'];seen.add(name0)
            v=x['ms']if aspect=='high'else x['low_ms']
            requirement=x['required_ms'] if aspect=='high'else x['rearm_ms']
            event=dict(case=name0,at=x['begin'],ms=v,minimum=requirement,article=x['article'],observation=x[aspect])
            if x[aspect]=='too_short':failures.append(event)
            elif x[aspect]!='sufficient':pending.append(event)
            else:values.append(event)
    else:
        # These entries describe risks of the bare device. Silence is not
        # independent evidence of the installed interface.
        for q in data.get('timer_port_events',[]):
            if q['signal']!=name or q['case']not in cases or q['kind']!=aspect:continue
            seen.add(q['case'])
            dest=failures if aspect=='maintained' else pending
            dest.append({k:v for k,v in q.items()if k!='profile'})
    # The model can demonstrate holding after the SET drops even when the
    # candidate is edge triggered. A missing mismatch record does not verify it.
    extra={}
    if aspect=='maintained':
        from .panel_lifecycle import evaluate_cycle
        fit,model=evaluate_cycle(check,data)
        risks=defaultdict(list)
        for q in data.get('timer_port_events',[]):
            if q['signal']==name and q['case'] in cases and q['kind'] in ('power_reset','rearm','ready'):
                risks[q['case']].append({k:q.get(k) for k in ('kind','time','observed','minimum','consequence')})
        kind=next((x.get('device') or {} for x in data.get('cell_plan',[]) if x['signal']==name),{})
        control=(kind.get('interface') or {}).get('control','unknown')
        for p in model['cycles']:
            if not p['pickup'] or p['removed'] is None:continue
            key=p['case']
            seen.add(key)
            pending.append(dict(case=key,control=control,start=p['start'],removed=p['removed'],
                                end=p['end'],held_ms=p['held_ms'],model_only=True,risks=risks[key]))
        extra=dict(held_in_model=fit,model_cycles=model['cycles'],control=control,risks=dict(risks))
    missing=sorted(cases-seen)
    status=False if failures else None if missing or pending or not values else True
    return status,dict(output=name,aspect=aspect,observed=sorted(seen),missing=missing,conforms=values,
                       failed=failures,pending=pending,physical_approval=False,**extra,
                       scope='Проверка совместимости модели с выбранным режимом. Измерения на изделии не выполнялись.')
