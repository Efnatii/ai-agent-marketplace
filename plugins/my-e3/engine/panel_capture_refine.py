"""Coupled setting search after a failed pulse-to-latch experiment.

Use counterexamples as conditional design restrictions. No inferred bound
is a new requirement. Retain the original observations and their owner.
"""
from decimal import Decimal as D

from .common import ensure
from .panel_capture_choice import profile,replay
from .panel_rules import VOLTAGES
from .panel_technology import devices


def conflicts(report,choice):
    """Distinguish a fast qualification from an overlong request.

    Only reduce a counterexample to a local bound when the same producer
    start occurs in both runs and the extra arm is unambiguous. Others
    remain visible and require an independent explanation.
    """
    prevent,terminate={},{}
    a,b,k=choice['source'],choice['timer'],choice['coil']
    others=[]
    for row in report['cases']:
        if not row['issues']:continue
        one,two=row['before'],row['after']
        if (set(row['issues'])-{'activation','actuator'} or 'activation' not in row['issues'] or
            len(one[a])!=1 or len(two[a])!=1 or
            one[k] or len(two[k])!=1 or one[a][0][0]!=two[a][0][0]):
            others.append(row['id'])
            continue
        x,y=one[a][0]
        u,v=two[a][0]
        pickup=two[k][0][0]
        if (one[a]==two[a] and y is not None and x<pickup<y and
            not one[b] and len(two[b])==1 and two[b][0][0]==pickup):
            prevent[row['id']]=round(y-x,6)
        elif (y is not None and v is not None and y<=pickup<v and two[b] and
              two[b][0][0]<pickup and row['status']=='made'):
            terminate[row['id']]=round(pickup-u,6)
        else:
            others.append(row['id'])
    return dict(wait=prevent,expiry=terminate,unclassified=sorted(set(others)),
                required=False,kind='counterexample')


def optimise(source,timer,*,floor,ceiling,gate,make):
    """Maximise the smallest of four strict gaps at discrete settings."""
    import z3
    solver=z3.Optimize()
    solver.set(timeout=1500)
    def val(x):return z3.RealVal(str(D(str(x))))
    guard=z3.Int('capture_margin_tick')
    g=z3.ToReal(guard)/1000000
    solver.add(guard>=1)
    def band(spec,key):
        ensure(0<=spec['rate']<1 and spec['step']>0 and min(spec['minus'],spec['plus'])>=0,
               'Неверный шаг или точность таймера')
        u=z3.Int(key)
        nominal=val(spec['step'])*u
        solver.add(u>=1,nominal<=val(ceiling))
        if spec.get('capacity') is not None:solver.add(nominal<=val(spec['capacity']))
        t=nominal*val(spec['rate'])
        return dict(early=nominal-t-val(spec['minus']),setting=nominal,late=nominal+t+val(spec['plus']))
    a=band(source,'width_ticks')
    b=band(timer,'qualify_ticks')
    gaps=dict(early=b['early']-val(floor),late=val(ceiling)-a['late'],
              capture=a['early']-b['late']-val(make),gate=val(gate)-b['late']-val(make))
    for gap in gaps.values():solver.add(gap>=g)
    best=solver.maximize(guard)
    solver.minimize(a['setting'])
    solver.minimize(b['setting'])
    state=solver.check()
    result=dict(viable=False,installed=False,authorised=False,proof=str(state),source_card=source,
                timer_card=timer,bounds=dict(floor=floor,ceiling=ceiling,gate=gate,make=make))
    if state!=z3.sat:return result
    model=solver.model()
    if not z3.is_true(z3.simplify(best.upper()==model.eval(guard))):
        result.update(proof='inconclusive')
        return result
    def point(band):
        return {k:round(float(model.eval(v).as_fraction()),8)for k,v in band.items()}
    row=point(gaps)
    ensure(all(t>0 for t in row.values()),'Нулевой запас после пересчёта')
    result.update(source=point(a),timer=point(b),margins=row,viable=True,margin_ms=min(row.values()))
    return result


def study(m,data,pairs,run=None):
    """Report only a candidate, retaining both conflicting original tests.

    Keep the cache specific to this physical graph, duty, comparator,
    firmware profile, terminal selection, authority and exogenous stimuli.
    """
    from .panel_jobs import stage,experiment_signature
    from .panel_capture_choice import proposals
    from .common import digest
    options=proposals(m,data,pairs)
    if not options:return []
    for q in options:
        if q['pick'] is None:continue
        def calculate():
            projection=replay(m,data,q)
            answer=dict(projection=projection)
            if not projection['event_clear']:
                answer['refinement']=refine(m,data,q,projection)
            return answer
        key=[q,experiment_signature(m,data.get('network'),data,data),digest(m['scenarios']),
             digest([data.get(z)for z in ('group_usage','bodies','timer_switching','wire_contacts',
                                          'integrated_timers','scenarios','motor_interfaces','_terminal_policies')])]
        q.update(stage(run,'capture_choices',key,calculate))
    return options


def overview(choices):
    rows=[]
    for q in choices:
        alt=q.get('refinement',{})
        report=alt.get('observation',q.get('projection',{}))
        rows.append(dict(source=q['source'],timer=q['timer'],coil=q['coil'],part=q['pick'],
            initial_checked=q.get('projection',{}).get('checked',0),
            refined=alt.get('pick') is not None,checked=report.get('checked',0),
            timing_consistent=report.get('event_clear',False),
            cases_with_changes=sorted({r['id']for r in report.get('cases',[]) if r['checks']}),
            approval=False))
    return dict(pairs=rows,installed=False,approval=False)


def refine(m,d,choice,report,*,execute=True):
    """Try alternate interfaces on the same supply and declared load."""
    cause=conflicts(report,choice)
    result=dict(cause=cause,choices=[],pick=None,approval=False,
        scope='Границы из наблюдений. Ни критерии, ни настройки действующего варианта не изменены.')
    if choice['pick'] is None or cause['unclassified'] or not cause['expiry']:return result
    pick=choice['options'][choice['pick']]
    cut=choice['external_cut']
    if not pick['change'] or not cut:return result
    src=next(x for x in d['cell_plan']if x['signal']==choice['source'])
    receiver=next(x for x in d['cell_plan']if x['signal']==choice['timer'])
    dev=src['device']
    s=m['resources'][dev['device']]['limits']
    buffer=dev.get('buffer')
    if not buffer or dev['article']!=pick['controller'] or s.get('capacity'):return result
    profile_card=next(x for x in devices()['timed_isolators'] if
        x['controller']==pick['controller'] and x['interface']==pick['interface'])
    req_lag=receiver['device']['additional']+profile_card['base_error_ms']
    timer=dict(article=pick['controller'],buffer=pick['interface'],step=pick['step_ms'],
        rate=profile_card['accuracy'],minus=req_lag+profile_card['pickup_ms'],
        plus=req_lag+profile_card['release_ms'])
    source_lag=dev['additional']+s['open_ms']
    def clock(part,down,up):
        return dict(article=dev['article'],buffer=part,step=dev['step'],rate=s['tolerance'],
                    minus=source_lag+down,plus=source_lag+up)
    fixed=clock(buffer['article'],buffer['make_ms'],buffer['open_ms'])
    floor=max([pick['min_strict_ms'],*cause['wait'].values()])
    ceiling=min(cause['expiry'].values())
    def find(primary):
        return optimise(primary,timer,floor=floor,ceiling=ceiling,gate=cut[0],make=pick['operate_ms'])
    result['choices'].append(find(fixed))
    loads=[r for r in d['coils']if r['start']==src['output']]
    if (loads and buffer['rail']==pick['rail'] and
        all(r['supply']==src['supply'] and r.get('ma') for r in loads)):
        feed=VOLTAGES[d['supply_map'][src['supply']]['domain']]
        check=profile(profile_card,VOLTAGES['DC24'],feed,sum(r['ma'] for r in loads))
        if check['passed']:
            new=clock(profile_card['interface'],profile_card['pickup_ms'],profile_card['release_ms'])
            test=find(new)
            test.update(loaded=[r['id']for r in loads],screen=check,driver_proven=False)
            result['choices'].append(test)
    choices=result['choices']
    pick=max((i for i,z in enumerate(choices)if z['viable']),key=lambda i:choices[i]['margin_ms'],default=None)
    if pick is not None:
        result['pick']=pick
        if execute:
            result['observation']=replay(m,d,choice,choices[pick])
    return result
