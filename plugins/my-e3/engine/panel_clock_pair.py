"""Sensitivity to a pair of existing timer settings. Never changes the design.

The two clocks start together for the local bound. The coupled model verifies
the actual starting conditions and movement. A previous named-timer deadline
remains explicit even when a pair would satisfy every end-effect probe.
"""
from decimal import Decimal

from .panel_cells import timing_bounds


def optimum(m,d,plan):
    import z3
    secondary=(plan.get('actual') or {}).get('signal')
    first=plan['clock']
    observed=plan.get('coordination') or {}
    travel=observed.get('measured_min_ms')
    if not (secondary and travel and secondary!=first):return
    rows={x['signal']:x for x in d.get('timer_choices',()) if x.get('chosen')}
    if not all(q in rows and rows[q].get('eligible') and rows[q]['mode']=='ton'
               for q in (first,secondary)):return
    lo,hi=plan['lower_exclusive'],plan['upper_inclusive']
    if lo>=hi or lo<0:return
    opts=z3.Optimize()
    opts.set(timeout=700)
    def val(v):return z3.RealVal(str(Decimal(str(v))))
    # The timing catalogue and simulator retain six decimal places in ms.
    # An integral objective avoids an infinitesimal at the open boundary.
    guard=z3.Int('guard')
    tick=z3.ToReal(guard)/1000000
    opts.add(guard>=1)
    variables={}
    distances=[]
    for i,k in enumerate((first,secondary)):
        card=rows[k]
        a=m['resources'][card['device']]['limits']
        grid=Decimal(str(a['ms'])).as_integer_ratio()[0]
        if grid<=0:return
        t=z3.Int('n_'+str(i))*grid
        tol=val(a['tolerance'])*(val(a['capacity']) if 'capacity' in a else t)+val(a.get('open_ms',0))+t*val(a.get('range',0))
        buffer=card.get('buffer') or {}
        left=t-tol-val(card['additional'])-val(buffer.get('make_ms',0))
        right=t+tol+val(card['additional'])+val(buffer.get('open_ms',0))
        opts.add(t>=grid,t<=val(a.get('capacity',hi)),left>=val(lo)+tick,right<=val(hi)-tick)
        distances.append(z3.If(t>card['nominal'],t-card['nominal'],card['nominal']-t))
        variables[k]=(t,left,right)
    # A primary which fires exactly at separation is too late.
    opts.add(variables[first][2]+tick<=variables[secondary][1]+val(travel))
    opts.add(variables[first][0]<variables[secondary][0])
    objective=opts.maximize(guard)
    opts.minimize(sum(distances))
    opts.minimize(variables[first][0])
    if opts.check()!=z3.sat:return
    model=opts.model()
    if not z3.is_true(z3.simplify(objective.upper()==model.eval(guard))):return
    observed_windows={x['signal']:x for x in d.get('clock_windows',())}
    def point(k):
        row=rows[k]
        t=model.eval(variables[k][0]).as_long()
        a=m['resources'][row['device']]['limits']
        _,early,late=timing_bounds(a,t,row['additional'],row.get('buffer'))
        w=observed_windows.get(k,{})
        x,y=w.get('exclusive_min_ms'),w.get('inclusive_max_ms')
        active=[r for r in w.get('marks',()) if (r['elapsed_ms']>=t)!=r['expected']]
        return dict(signal=k,article=row.get('article'),device=row['device'],original_ms=row['nominal'],
                    nominal_ms=t,earliest_ms=early,latest_ms=late,
                    observed_window=[x,y],conflicts=active,
                    observed_fit=(x is None or early>x) and (y is None or late<=y) if w else None)
    a,b=point(first),point(secondary)
    margin=round(min(a['earliest_ms']-lo,b['earliest_ms']-lo,hi-a['latest_ms'],
                     hi-b['latest_ms'],b['earliest_ms']+travel-a['latest_ms']),6)
    if margin<=0:return
    if all(t['nominal_ms']==t['original_ms'] for t in (a,b)):return
    return dict(**b,kind='coordinated_study',primary_setting=a,margin_ms=margin,
                requires_movement_over_ms=round(max(0,a['latest_ms']-b['earliest_ms']),6),
                sampled_movement_ms=travel,owner_required=True,eligible_for_adoption=False)


def exposures(m,d,settings):
    """Until a changed clock can fire the stimulus history is unchanged.

    Take the union for both paths. A short activation ending exactly at
    a deadline is retained even though a simultaneous reset may win.
    """
    from .panel_control import body
    from .formula import ref
    test={k:body(k,m['logic'][k]) for k in settings}
    defaults={k:q.get('default',False) for k,q in m['inputs'].items()}
    defaults.update({k:False for k in m['logic']})
    for run in d.get('scenarios',()):
        starts={}
        state=defaults.copy()
        live=set()
        for rec in run['trace']:
            at=rec['t']
            state.update(rec['delta'])
            for k,gate in test.items():
                if k in starts and at-starts[k]>=settings[k]:live.add(k)
                if ref(gate,state):starts.setdefault(k,at)
                else:starts.pop(k,None)
        for k,t in starts.items():
            if run['duration']-t>=settings[k]:live.add(k)
        if live:yield run['id'],sorted(live)


def compare(m,d,slot):
    """Report each conflict with the original points, without retiming them."""
    from itertools import product
    from .panel_wired import Compiled
    from .panel_sequence import simulate
    from .common import digest
    a=slot['primary_setting']
    b=slot
    edges=('earliest_ms','latest_ms')
    samples=sorted({(a[x],b[y]) for x,y in product(edges,repeat=2)}|{(a['nominal_ms'],b['nominal_ms'])})
    limits={q['signal']:min(q['earliest_ms'],q['original_ms']) for q in (a,b)}
    history=[]
    for name,exposed in exposures(m,d,limits):
        for x,y in samples:
            ctrl={k:d[k] for k in ('receivers','contacts','actions')}
            ctrl.update(_compiled=Compiled(m,d),_network=d.get('network'),
                        _hardware_time={a['signal']:x,b['signal']:y})
            example=simulate(m,ctrl,m['scenarios'][name])
            bad=[{k:c.get(k) for k in ('t','expr','state')} for c in example['checks'] if not c['passed']]
            same=example['clock_replay']['matched']
            history.append(dict(case=name,exposed=exposed,ms=[x,y],conflicts=bad,replay=same,
                visited=len(example['checks']),valid=bool(not example['uncertain'] and same and example['checks']),
                trace_digest=digest(example['trace'])))
    return dict(experiments=history,sampled=len(history),mismatches=sum(not r['replay'] for r in history),
                conflicting_cases=sorted({r['case'] for r in history if r['conflicts']}),
                clear=bool(history and all(r['valid'] and not r['conflicts'] for r in history)))
