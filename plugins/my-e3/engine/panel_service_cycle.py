"""Continue the declared running-load observation with the authorised button.

The replay always starts at the original initial conditions. In particular,
no supply, armature, controller memory or position is injected at the join.
Only the previously bound appliance input sample and operator action move.
"""
from .common import digest,ensure
from .panel_service_events import value


def prefix(events,cut):
    return [p for p in events if p['t']<cut]


def extend(m,d,reference):
    """Reconstruct the bound observation. Never turn a guessed value into an input."""
    obs=d.get('service_load',{})
    if not obs.get('delayed_trace') or obs['config']['run']!=reference['run']:return
    from .panel_loop import generated
    cfg=m['service_load']
    source=m['scenarios'][reference['run']]
    ensure(not obs['injected'] and obs['config']==cfg and digest(source)==cfg['run_hash'],
           'Изменился источник штатной работы')
    sample=obs['inputs_seen']
    ensure(reference['button'] not in sample and not generated(m).intersection(sample)
           and sample.keys()<=m['inputs'].keys(),'Совмещение подменяет сигнал объекта')
    start=max(source.get('duration',0),1+max(v.get('until',v['t'])
                    for k in ('steps','expect','field') for v in source.get(k,())))
    until=start+cfg['observe_ms']
    ensure(start==obs['started_at'] and until==obs['duration'] and until>start,
           'Начало или длительность исходной записи изменились')
    run=dict(source,steps=source['steps']+[dict(t=start,set=sample)],duration=until)
    return dict(m,scenarios={**m['scenarios'],source['id']:run})


def audit(m,d,joined):
    load=d['service_load']
    link=joined['source']
    at=link['at']
    ensure(at==load['duration'],'Нажатие должно следовать за измерением')
    checks={}
    for k,j in [('trace','ideal_trace'),('delayed_trace','signal_trace'),('windings','winding_trace')]:
        checks[k]=prefix(load[k],at)==prefix(joined[j],at)
    checks['armatures']=prefix(load['armatures']['events'],at)==prefix(joined['armatures']['events'],at)
    ensure(all(checks.values()),'Состояния до нажатия не совпадают с рассчитанным режимом')
    # Event identity includes the applied sample and button, never a hash of
    # the device response. Its waveforms remain independently attested below.
    link.update(original_run=load['config']['run_hash'],sample=digest(load['inputs_seen']),
                loaded_at=load['started_at'])
    signals=sorted(q for q,v in m['logic'].items() if v['role']=='alarm')
    def alarms(trace,t):
        return [n for n in signals if value(trace,n,t)]
    history=joined['signal_trace']
    before=prefix(history,load['started_at'])
    prior=prefix(history,at)
    initial=alarms(before,load['started_at'])
    ready=alarms(prior,at)
    active=sorted(n for n in load['config']['permits'] if value(prior,n,at))
    all_times=sorted({load['started_at']}|{p['t'] for p in prior if p['t']>=load['started_at']})
    last_bad=max((t for t in all_times if alarms(prior,t)),default=-1)
    clear=next((t for t in all_times if t>last_bad),None)
    last_incomplete=max((t for t in all_times if
                not all(value(prior,n,t) for n in load['config']['permits'])),default=-1)
    closed_at=next((t for t in all_times if t>max(last_bad,last_incomplete)),None)
    complete=(not ready and set(active)==set(load['config']['permits']) and
              load['summary']['matched'] is True and not load.get('pending'))
    return dict(period_ms=at-load['started_at'],prefix=checks,alarms_before=initial,
        alarms_before_command=ready,last_clear=clear,first_joint=closed_at,requests_before=active,
        inputs=sorted(load['inputs_seen']),assumed=load['assumptions'],receiver_approval=False,
                original=link['original_run'],response_hash=load['delayed_hash'],sample=link['sample'],
        full_request_before_command=complete,positive_observation_ms=at-closed_at if complete and closed_at is not None else 0)
