"""Check instant requirements at the recorded input vectors.

Only measurements of powered, fault-free runs enter the set of boundary
vectors. Hidden memory, edges and delay completion are universally quantified
through a counterexample search. A static counterexample is not proof of
reachability. Never convert an absent premise into a successful test.
"""
from collections import Counter
import z3
from .common import digest,ensure
from . import formal,formula as F
from .panel_service_domain import traces


def assignments(data,keys):
    out={}
    for period,kind,ideal,actual in traces(data):
        if kind=='inputs':continue
        for category,trace in (('reference',ideal),('contacts',actual)):
            values=dict.fromkeys(keys,False)
            if not trace or trace[0]['t']!=0:continue
            for point in trace:
                for k,v in point['delta'].items():
                    if k in values:values[k]=bool(v)
                bitstring=tuple(values[k] for k in keys)
                out.setdefault(bitstring,dict(period=period,side=category,t=point['t']))
    return out


def interpret(data,keys):
    # Model necessary constraints at a single instant. A hold cannot survive
    # reset or loss of supply. Time completion is never assumed from an input.
    exogenous={n:z3.Bool('input:'+n) for n in keys}
    env=dict(exogenous)
    missing=set()
    rules=data['logic']
    for row in data['transfer_proof']['rows']:
        n=row['signal']
        q=rules.get(n,{})
        mode=q.get('behavior','comb')
        def term(field,default):
            return formal.expr(F.parse(q[field]),env) if field in q else z3.BoolVal(default)
        try:
            allowed=z3.And(env[q['supply']] if 'supply' in q else True,z3.Not(term('reset',False)))
            request=z3.And(allowed,term('intent' if 'intent' in q else 'expr',False),term('required',True))
            latent=z3.Bool('memory:'+n)
            if 'expr' not in q or mode not in ('comb','hold','latch','ton','qualify','watchdog','edge','tof'):
                raise KeyError(n)
            if mode=='comb':expr=request
            elif mode in ('hold','edge'):expr=z3.And(allowed,latent)
            elif mode in ('ton','qualify','watchdog'):expr=z3.And(request,latent)
            else:expr=z3.Or(request,z3.And(allowed,latent))
            env[n]=z3.simplify(expr)
        except KeyError:
            missing.add(n)
            env[n]=z3.Bool('absent:'+n)
    return env,exogenous,missing


def analyse(data,timeout=1000):
    clauses=data.get('service_implications',{}).get('rows',[])
    if not clauses or not data.get('transfer_proof') or not data.get('logic'):return
    keys=sorted(set(data.get('frame_signals',()))-data['logic'].keys())
    vectors=assignments(data,keys)
    if not vectors:return
    env,params,missing=interpret(data,keys)
    tree={p['signal']:p for p in data['transfer_proof']['rows']}
    reached={k for k,p in tree.items() if p.get('closed') is True and
             (not p.get('raw') or p.get('uses_proved') is True)}
    linked=reached|{k for k,p in tree.items() if p.get('kind')=='inline' and p.get('uses_proved') is True}
    allowed=z3.Or(*(z3.And(*(params[k]==v for k,v in zip(keys,b))) for b in vectors))
    solver=z3.Solver()
    solver.set(timeout=timeout,random_seed=0)
    solver.add(allowed)
    rows=[]
    for r in clauses:
        original=r['reference']
        key=r['id']
        item=dict(id=key,refs=r['refs'],observed=original['status'],hits=original['observations'],
                  status='outside',delayed=r['actual']['status'],approval=False)
        rows.append(item)
        if original['status']=='outside':continue
        left,right=F.parse(r['given']),F.parse(r['must'])
        names=F.names(left)|F.names(right)
        absent=(names-env.keys())|(names&missing)
        item['unbound']=sorted(names-params.keys()-linked)
        if absent or missing:
            # No claim on an incomplete assembled interpreter.
            item.update(status='incomplete',missing=sorted(missing|absent))
            continue
        a,b=formal.expr(left,env),formal.expr(right,env)
        possible=solver.check(a)
        if possible==z3.unknown:item.update(status='unknown');continue
        if possible==z3.unsat:
            item.update(status='inactive' if item['hits']==0 else 'replay_conflict')
            continue
        failure=solver.check(z3.And(a,z3.Not(b)))
        if failure==z3.unknown:item.update(status='unknown');continue
        if failure==z3.unsat:
            item.update(status='entails' if item['hits'] and original['status']=='met' else
                        'unobserved' if not item['hits'] else 'replay_conflict')
            continue
        # There is no claim about which prestate was reached. Do not select a
        # solver-specific witness for a permanent receipt.
        item.update(status='needs_sequence')
    counts=Counter(row['status'] for row in rows)
    stats=dict(properties=len(rows),inputs=len(keys),vectors=len(vectors),counts=dict(counts),
               with_mapping=sum(v['status']=='entails' and not v['unbound'] for v in rows),
               hidden_free=True,reachable=False,approval=False)
    ensure(sum(counts.values())==len(clauses),'Утрачен пункт проверки импликаций')
    return dict(summary=stats,rows=rows,boundary=digest([keys,sorted(vectors)]),
                receipt=digest([stats,rows,keys,sorted(vectors)]),scope='powered_inputs_one_step')
