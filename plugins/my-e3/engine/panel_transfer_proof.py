"""One-step symbolic comparison of the intent and emitted switching network.

Use common arbitrary external levels and previous memory at the boundary. The
reference expands formal expressions. The implementation eliminates vertices
of real contact nets and evaluates register programs. Never use this check as
a witness of actual travel, installed conductors, sensor quality or reachability.
"""
from collections import Counter
import z3

from . import formal
from .common import digest,ensure
from .panel_control import parse,query
from .panel_equivalence import path
from .panel_wired import Compiled


def prove(model,records):
    net=Compiled(model,records)
    symbols={}
    def var(name):
        if name not in symbols:symbols[name]=z3.Bool(name)
        return symbols[name]
    ref={n:var(n)for n in model['inputs']}
    physical=ref.copy()
    embedded={q['signal'] for q in records.get('embedded',[])}
    unconditional=z3.BoolVal(True)
    no=z3.BoolVal(False)
    rows=[]
    known={}
    children={n:set()for n in model['logic']}
    interval={r['signal']:r for r in model.get('interval_arms',())}
    for fr,to in model.get('arcs',[]):
        if fr in children:children[fr].add(to)
    def endpoints(n):
        # Follow inlines all the way to a retained consumer. Deduplicate
        # converging branches without treating a name as a physical contact.
        seen=set()
        todo=[n]
        leaves=set()
        while todo:
            parent=todo.pop()
            if parent in seen:continue
            seen.add(parent)
            for user in children.get(parent,()):
                if user in embedded:todo.append(user)
                else:leaves.add(user)
        return sorted(leaves)
    for n in model['order']:
        spec=model['logic'][n]
        mode=spec.get('behavior','comb')
        if mode=='threshold' or 'expr'not in spec:
            rows.append(dict(signal=n,kind='analog',status='separate',passed=None))
            physical[n]=ref[n]=var(n)
            known[n]=False
            continue
        def read(env,key,fallback):
            return formal.expr(parse(spec[key]),env)if key in spec else fallback
        raw=formal.expr(parse(spec.get('intent',spec['expr'])),ref)
        power=ref[spec['supply']]if 'supply'in spec else unconditional
        clear=read(ref,'reset',no)
        allow=z3.And(power,z3.Not(clear))
        demand=z3.And(raw,read(ref,'required',unconditional),allow)
        expected={'value':demand}
        previous=var('stored:'+n) if mode not in ('comb','threshold') else no
        edge=mode in ('edge','hold')
        ready=var('armed:'+n) if edge else unconditional
        timed=mode in ('ton','qualify','watchdog','tof')
        elapsed=var('elapsed:'+n) if timed else no
        if mode!='comb':
            expected.update(cancel=z3.Not(allow),demand=demand)
            if edge:
                if n in interval:
                    from .panel_interval_arm import proof
                    arm=interval[n]
                    name=arm['ready']
                    # The sole released level at the instrument is START.
                    # Reprove that its rising edges encode the raw request
                    # before applying this relation to the actual conductors.
                    terms={k:model['logic'][k] for k in arm.get('permission',{})}
                    result=proof(arm['before'],model['logic'][name],spec,name,terms)
                    ensure(result['inductive'] and arm['after']==spec and arm['release']==model['logic'][name],
                           'Схема взвода расходится с логикой команды '+n)
                    expected['arm']=z3.And(power,z3.Not(demand))
                else:
                    expected['arm']=z3.And(power,z3.Not(raw))
            if mode in ('ton','qualify','watchdog'):
                expected['value']=z3.And(demand,elapsed)
            elif mode=='tof':
                expected['value']=z3.Or(demand,z3.And(allow,previous,z3.Not(elapsed)))
            else:
                expected['value']=z3.Or(z3.And(allow,previous),z3.And(demand,ready))
        ref[n]=z3.simplify(expected['value'])
        branch=net.rows.get(n,{})
        provenance={n}
        checked={}
        mismatch=[]
        gap=None
        def value(key):
            provenance.add(key)
            if key in embedded:mismatch.append('orphan:'+key)
            if key==n and branch.get('self_hold'):return previous
            ensure(key in physical,'Нет предшественника перед '+n+' · '+key)
            return physical[key]
        def contact(role):
            slot=(n,role)
            if slot not in net.conditions:
                mismatch.append(role)
                return no
            return path(net.conditions[slot],net.legs[slot],value)
        if n in net.protocols:
            source='program'
            p=net.protocols[n]
            provenance.update(p.get('variables',[]))
            actual=formal.expr(p['program'],physical)
        elif n in net.instruments:
            source='instrument'
            obj=net.instruments[n]
            ensure(obj['method']=='all' and obj['inputs'],'Неизвестная передача прибора')
            actual=z3.And(*(value(k)for k in obj['inputs']))
        elif branch:
            source='poles'
            actual=contact('SET')
            if n in net.predicates:
                # These relays materialise DRY predicates on a selected rail.
                # The raw mathematical value stays independent of that rail.
                # Keep the raw counterexample and compare ALL consumers below
                # against the raw intent, never against the gated substitute.
                source='powered_predicate'
                gate=value(branch['supply']) if branch['supply']!='DRY' else unconditional
                if branch['supply']!=net.conditions[(n,'SET')][2]:mismatch.append('rail')
                st,w=query(ref[n]!=actual,symbols)
                gap=dict(rail=branch['supply'],status=st,example=w)
                expected['value']=z3.And(ref[n],gate)
            elif branch.get('self_hold'):
                source='self_hold'
                if mode!='latch':mismatch.append('latch')
                expected={'value':expected['value']}
                # Check release even when the previous armature was energised.
                if 'supply' in spec:actual=z3.And(actual,value(spec['supply']))
            elif mode!='comb':
                source='cell'
                cell=net.cells.get(n,{})
                time=spec.get('delay_ms') if timed else spec.get('release_ms',1 if mode=='edge' else None)
                for k,want in [('kind',mode),('ms',time),('edge',edge)]:
                    if cell.get(k)!=want:mismatch.append(k)
                supply=cell.get('supply')
                if supply and supply!='DRY':
                    energized=value(supply)
                else:
                    energized=unconditional
                cancel=contact('RESET')if 'reset'in spec else no
                off=z3.Or(z3.Not(energized),cancel)
                start=z3.And(actual,z3.Not(off))
                checked.update(cancel=off,demand=start)
                if edge:
                    if n in interval and cell.get('raw')!=cell.get('start'):mismatch.append('interval_start')
                    direct=contact('TRIGGER') if cell.get('raw')!=cell.get('start') else actual
                    checked['arm']=z3.And(energized,z3.Not(direct))
                    start=z3.And(start,direct,ready)
                if mode in ('ton','qualify','watchdog'):
                    actual=z3.And(start,elapsed)
                elif mode=='tof':
                    actual=z3.And(z3.Not(off),z3.Or(start,z3.And(previous,z3.Not(elapsed))))
                else:
                    actual=z3.And(z3.Not(off),z3.Or(previous,start))
        elif n in embedded:
            # No independent output. Its consumers must realize the expanded
            # expression in their own contact paths. Never count an absent pole.
            source='inline'
            actual=ref[n]
        else:
            source='missing'
            mismatch.append('no_path')
            actual=no
        physical[n]=z3.simplify(actual)
        checked['value']=physical[n]
        delta=[z3.Xor(x,checked.get(k,no))for k,x in expected.items()]
        test=z3.simplify(z3.Or(*delta))
        answer,witness=('unsat',{})if z3.is_false(test)else query(test,symbols)
        if mismatch:answer='configuration'
        if source=='inline':answer='inline'
        parents=sorted(provenance-{n})
        passed=answer=='unsat' if source!='inline'else None
        known[n]=bool(passed and all(known.get(t,True)for t in parents))
        rows.append(dict(signal=n,kind=source,status=answer,passed=passed,parents=parents,
                         closed=known[n],counterexample=witness,discrepancies=mismatch,raw=gap,
                         branches=sorted(expected),ports=sum(len(net.legs[s])for s in net.legs if s[0]==n)))
        if answer=='sat' and model.get('operating_scope'):
            from .panel_service_domain import sufficient
            bound=sufficient(test,model,symbols)
            if bound:rows[-1]['when']=bound
    lookup={q['signal']:q for q in rows}
    for item in rows:
        if item['kind'] not in ('inline','powered_predicate'):continue
        ends=endpoints(item['signal'])
        item['consumers']=ends
        item['uses_proved']=bool(ends) and all(lookup.get(k,{}).get('closed') for k in ends)
    raw_gaps=[q for q in rows if q.get('raw') and q['raw']['status']=='sat']
    summary=dict(consumers=sum(len(q['consumers']) for q in raw_gaps),raw_gaps=len(raw_gaps),contained=sum(q.get('uses_proved',False) for q in raw_gaps),
                 embedded_verified=sum(q['kind']=='inline'and q['uses_proved']for q in rows),
                 compared=sum(q['passed']is not None for q in rows),matched=sum(q['passed']is True for q in rows),
                 closed=sum(known.values()),deferred=sum(q['passed']is None for q in rows),
                 unknown=sum(q['status']=='unknown'for q in rows),
                 mismatched=sum(q['status']in ('configuration','sat')for q in rows),
                 by_kind=dict(Counter(q['kind']for q in rows)),approval=False)
    return dict(summary=summary,rows=rows,receipt=digest(rows),scope='one_step_ideal_shared_memory')
