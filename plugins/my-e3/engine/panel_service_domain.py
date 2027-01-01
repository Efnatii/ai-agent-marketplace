"""Conditional transmission checks for power-dependent feedback.

No levels are injected. A sufficient electrical condition is derived symbolically
from declared input supplies. It is checked against both sides of each recorded
trace. No conditional result replaces the original, independent comparison.
"""
from collections import Counter

import z3

from .common import ensure, digest


def sufficient(delta, model, symbols):
    """Small sufficient set of implications. Never assume the requested output."""
    candidates=[(key,r.get('feedback_supply')) for key,r in sorted(model['inputs'].items())
                if r.get('kind')=='feedback' and key in symbols
                and r.get('feedback_supply') in symbols
                and model['inputs'].get(r.get('feedback_supply'),{}).get('kind')=='supply'
                and key!=r['feedback_supply']]
    if not candidates:return None
    solver=z3.Solver()
    solver.set(timeout=2000,random_seed=0)
    solver.add(delta)
    rules=[z3.Implies(symbols[k],symbols[rail]) for k,rail in candidates]
    if solver.check(*rules)!=z3.unsat:return None
    keep={x.get_id() for x in solver.unsat_core()}
    chosen=[i for i,g in enumerate(rules) if g.get_id() in keep]
    if not chosen:return None
    # The reduced set must still exclude every difference. Unsat cores need
    # not be minimum. Bound reduction work and recheck the exact set retained.
    for index in list(chosen)[:12]:
        rest=[i for i in chosen if i!=index]
        if rest and solver.check(*(rules[j] for j in rest))==z3.unsat:
            chosen=rest
    if solver.check(*(rules[j] for j in chosen))!=z3.unsat:return None
    # Second proof: pin ONLY the declared supply variables. Do not force
    # any feedback, memory bit, actuator or expected output. Confirm both
    # input levels remain possible, independently of the recorded examples.
    rails=sorted({candidates[i][1] for i in chosen})
    sensors=sorted({candidates[i][0] for i in chosen})
    on=[symbols[r] for r in rails]
    check=z3.Solver()
    check.set(timeout=2000,random_seed=0)
    check.add(*on)
    possible=all(check.check(symbols[k])==z3.sat and check.check(z3.Not(symbols[k]))==z3.sat
                 for k in sensors)
    check.add(delta)
    status=str(check.check())
    return dict(status='unsat',terms=[dict(input=candidates[i][0],supply=candidates[i][1])
                                     for i in chosen],unconditional=False,
                powered=dict(status=status,rails=rails,both_levels=possible,inputs=sensors))


def traces(d):
    """Reference and contact observations. A zero in the delta coding is an initial level."""
    originals={row['id']:row for row in d.get('scenarios',())}
    motion=d.get('service_motion',{})
    for event in motion.get('cases',()):
        k=event['id']
        yield k,'plant' if event['field'] else 'inputs',originals[k]['trace'],event['trace']
    for i,path in enumerate(motion.get('paths',())):
        yield 'link.'+str(i),'linked',path['ideal_trace'],path['signal_trace']
    load=d.get('service_load',{})
    if load.get('trace') and load.get('delayed_trace'):
        yield 'supply.0','load',load['trace'],load['delayed_trace']


def track(trace,signal,rail):
    q={signal:0,rail:0}
    last=-1
    first=None
    encountered=set()
    for point in trace:
        ensure(point['t']>=last and (last>=0 or point['t']==0),'Нарушено начало наблюдения')
        last=point['t']
        for n in q:
            if n in point['delta']:
                level=point['delta'][n]
                ensure(level in (False,True),'Нужен дискретный сигнал')
                q[n]=int(level)
        encountered.add(str(q[signal])+str(q[rail]))
        if first is None and q[signal] and not q[rail]:first=last
    return dict(levels=sorted(encountered),first=first,records=len(trace),
                observed=any(s.startswith('1') for s in encountered),
                holds=bool(trace) and first is None)


def inspect(d):
    """Track the reason a non-local comparison remains open, down to the origin."""
    checks=d.get('transfer_proof',{}).get('rows',[])
    links={q['signal']:q for q in checks}
    if not links:return None
    samples=list(traces(d))
    roots={}
    sensors={}
    def experience(k,rail):
        key=k,rail
        if key not in sensors:
            pairs=[dict(period=p,kind=kind,reference=track(a,k,rail),contact=track(b,k,rail))
                   for p,kind,a,b in samples]
            fields=[w[view] for w in pairs if w['kind']!='inputs' for view in ('reference','contact')]
            all_parts=[w[view] for w in pairs for view in ('reference','contact')]
            sensors[key]=dict(signal=k,supply=rail,periods=pairs,seen_high=any(q['observed'] for q in fields),
                covered=bool(fields) and all(q['holds'] for q in all_parts),applies='recorded_levels_only')
        return sensors[key]
    for q in checks:
        deps=set()
        for k in q.get('parents',()):
            if k in links:deps.update(roots.get(k,{k}))
        if q.get('passed') is not True and q['kind']!='inline':
            deps.add(q['signal'])
        roots[q['signal']]=deps
    rated=[s for s in d.get('source_states',()) if s.get('id')=='normal']
    rails=d.get('supply_map',{})
    def normal(line):
        pair=rails.get(line,{}).get('pair') or ()
        return (len(rated)==1 and not rated[0].get('unresolved') and
                rated[0]['state'].get(line) is True and rails.get(line,{}).get('found') is True and
                len(pair)==2 and all(pair) and pair[0]!=pair[1])
    exposed=[]
    for entry in d['service_trace']['functions']:
        if entry['generated']:continue
        n=entry['signal']
        q=links.get(n,{})
        deps=roots.get(n,{n}).copy()
        if q.get('kind') in ('inline','powered_predicate'):
            ends=q.get('consumers',[])
            if not ends:deps.add(n)
            for user in ends:deps.update(roots.get(user,{user}))
        if entry['transfer']:
            ensure(not deps,'Противоречивое основание передачи сигнала '+n)
            continue
        guarded=[]
        powered=[]
        missing=[]
        for base in sorted(deps):
            proof=links.get(base,{}).get('when') or {}
            if not proof.get('terms') or proof.get('status')!='unsat':
                missing.append(base)
                continue
            guarded.extend(experience(t['input'],t['supply']) for t in proof['terms'])
            if proof.get('powered'):powered.append(proof['powered'])
        witnesses=list({(x['signal'],x['supply']):x for x in guarded}.values())
        state=('open' if not witnesses or missing else
               'outside' if not all(x['covered'] for x in witnesses) else
               'inactive' if not all(x['seen_high'] for x in witnesses) else 'conditional')
        needs=sorted({s for x in powered for s in x['rails']})
        valid=bool(needs and len(powered)==len(deps) and not missing and
            all(x['status']=='unsat' and x['both_levels'] for x in powered))
        attached=valid and all(normal(line) for line in needs)
        exposed.append(dict(signal=n,kind=q.get('kind'),origins=sorted(deps),
             power_bound=dict(rails=needs,both_levels=valid,normal_sources=attached,
                              scope='static_under_declared_power',observations_replaced=False),
             sensors=[dict(signal=x['signal'],supply=x['supply'])for x in witnesses],
             levels=entry['seen'],direct=bool(entry.get('direct') or entry.get('via_checked')),
             state=state,unresolved=missing,approved=False))
    ordered=sorted(exposed,key=lambda q:(q['signal'] not in q['origins'],q['signal']))
    details=[sensors[k] for k in sorted(sensors)]
    stats=Counter(r['state'] for r in exposed)
    summary=dict(unconditional=d['service_trace']['summary']['static'],affected=len(ordered),
            origins=sorted({z for x in exposed for z in x['origins']}),feedback=len(details),
            under_power=sum(x['power_bound']['normal_sources'] for x in exposed),
            powered_origins=sorted({z for x in exposed if x['power_bound']['normal_sources']
                                    for z in x['power_bound']['rails']}),
            conditional=stats['conditional'],inactive=stats['inactive'],open=stats['open'],
            outside=stats['outside'],approved=False,scope='same_prestate_boolean_transfer')
    return dict(rows=ordered,conditions=details,summary=summary,receipt=digest([ordered,details]))
