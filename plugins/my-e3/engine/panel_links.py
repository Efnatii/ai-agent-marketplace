"""Separate activation, conditional influence and reachability of a transition.

Observed pairs compare all other *direct* predecessors. When no pair exists,
a conservative two-copy abstraction can prove that a static comparison is
inconsistent, or leave a target for real simulation. SAT is never a witness.
"""
from __future__ import annotations

from collections import defaultdict, Counter
from copy import deepcopy
from itertools import product

import z3
import numpy as np

from . import formal,formula as F
from .common import digest,ensure
from .panel_control import body
from .panel_sequence import simulate


def frames(model,data):
    if 'frames' in data:
        return data['frame_signals'],data['frames']
    names=sorted(set(model['logic'])|set(model['inputs']))
    table={}
    for run in data.get('scenarios',[]):
        state=dict.fromkeys(names,False)
        for event in run['trace']:
            state.update(event['delta'])
            code=bytes(state[s] for s in names).hex()
            table.setdefault(code, dict(seq=len(table)+1,scenario=run['id'],t=event['t'],flags=code,faults=[]))
    return names,list(table.values())


def pre_index(model):
    deps=defaultdict(set)
    for u,v in model['arcs']:
        deps[v].add(u)
    return {k:sorted(v)for k,v in deps.items()}


def solver_model(model):
    # No environmental assumptions are inserted. Stateful items are free apart
    # from reset/power and a TON's necessary present demand. Each reachable
    # instantaneous sample belongs to this relaxation of the nominal model.
    s=z3.Solver()
    s.set(rlimit=500000,random_seed=0)
    worlds=[]
    for side in ('a','b'):
        x={k:z3.Bool(side+'_'+k) for k in sorted(set(model['inputs'])|set(model['logic']))}
        for k in model['order']:
            rule=model['logic'][k]
            style=rule.get('behavior','comb')
            if style in ('comb','threshold'):
                s.add(x[k]==formal.expr(body(k,rule),x))
            elif style in ('ton','qualify','watchdog'):
                s.add(z3.Implies(x[k],formal.expr(body(k,rule),x)))
            else:
                if 'supply'in rule:
                    s.add(z3.Implies(x[k],x[rule['supply']]))
                if 'reset'in rule:
                    s.add(z3.Implies(x[k],z3.Not(formal.expr(F.parse(rule['reset']),x))))
        worlds.append(x)
    return s,*worlds


def pair_test(values, columns, left, right, others):
    observed=[0]*4
    pair=None
    patterns={}
    u,v=columns[left],columns[right]
    locked=[columns[a] for a in others]
    for i,row in enumerate(values):
        a,b=row[u],row[v]
        observed[2*a+b]+=1
        if pair is not None:
            continue
        key=bytes(row[n] for n in locked)
        other=patterns.get((key,1-a,1-b))
        if other is not None:
            pair=[other,i] if a else [i,other]
        else:
            patterns.setdefault((key,a,b),i)
    return pair,observed


def local_influence(row,source):
    if not row or source not in row['inputs']:
        return False
    if 'influence' in row:return row['influence'].get(source)
    table=bytes.fromhex(row['bitmap'])
    bit=1<<(len(row['inputs'])-row['inputs'].index(source)-1)
    pairs=np.frombuffer(table,dtype=np.uint8).reshape(-1,2,bit)
    return bool(np.any(pairs[:,0,:]!=pairs[:,1,:]))


def paired_memory(model,frames,values,columns):
    primary=[columns[x]for x in sorted(model['inputs'])]
    states=[x for x in sorted(model['logic'])if model['logic'][x].get('behavior','comb') not in ('comb','threshold')]
    groups=defaultdict(list)
    for i,row in enumerate(values):
        groups[bytes(row[k]for k in primary)].append(i)
    examples=[]
    for n in states:
        pair=None
        col=columns[n]
        for indexes in groups.values():
            first=indexes[0]
            other=next((k for k in indexes if values[k][col]!=values[first][col]),None)
            if other is not None:
                pair=[frames[first]['seq'],frames[other]['seq']]
                break
        rule=model['logic'][n]
        examples.append(dict(signal=n,kind=rule['behavior'],witness=pair,has_pair=pair is not None,
            clears=rule.get('reset'),supplied_by=rule.get('supply'),refs=rule['refs'],
            scope='Входы равны и выход различается' if pair else 'В имеющихся трассах пары нет'))
    return examples


def indexes(model,data):
    names,obs=frames(model,data)
    # A divergent execution must not serve as a positive example of a join.
    # Keep the original sequence numbers for navigation into the full trace.
    failed={s['id'] for section in ('scenarios','bench') for s in data.get(section,[])
            if not s['passed'] or s.get('uncertain') or not s.get('equivalents',True)}
    obs=[f for f in obs if not f.get('faults') and f['scenario']not in failed]
    col={k:i for i,k in enumerate(names)}
    values=[bytes.fromhex(f['flags']) for f in obs]
    ensure(all(len(u)==len(col) for u in values),'Потерян сигнал в кадре')
    gates=pre_index(model)
    unit={(q['name'],q['branch']):q for q in data.get('local',[])}
    joins=[]
    solver=None
    for u,v in model['arcs']:
        first=model['owners'][('logic.' if u in model['logic'] else 'inputs.')+u]
        second=model['owners']['logic.'+v][0]
        # Ownership is metadata. Moving an unchanged rule must never hide
        # a dependency, change the evidence denominator or create a witness.
        internal=second in first
        predecessors=[x for x in gates[v] if x!=u]
        critical=bool(model['logic'][v].get('critical'))
        pair,counts=pair_test(values,col,u,v,predecessors)
        dynamic=model['logic'][v].get('behavior','comb') not in ('comb','threshold')
        toggled=bool(sum(counts[:2]) and sum(counts[2:]))
        test=[local_influence(unit.get((v,k)),u)for k in ('set','reset')]
        depends=True if any(test) else None if None in test else False
        check=None
        if not unit.get((v,'set'),{}).get('passed'):
            status='local_conflict'
        elif depends is None:
            status='undecided'
        elif dynamic:
            status='history'
        elif pair:
            status='paired' if depends else 'unexpected'
        elif not depends:
            status='local_redundant'
        else:
            if solver is None:
                solver=solver_model(model)
            z,a,b=solver
            result=z.check(z3.Not(a[u]),b[u],a[v]!=b[v],*[a[n]==b[n]for n in predecessors])
            check=str(result)
            status={'sat':'candidate','unsat':'coupled','unknown':'undecided'}[check]
        witness=[obs[i]['seq'] for i in pair] if pair else None
        joins.append(dict(source=u,sink=v,first=first[0],producers=first,second=second,observed=counts,
                          internal=internal,both=toggled,critical=critical,status=status,solver=check,
                          context=predecessors,local_influence=depends,witness=witness,
                          demonstrated=bool(status=='paired'),requires_history=dynamic))
    from .panel_joint import explain
    classified=Counter()
    for row in joins:
        if row['status'] not in ('coupled','candidate'):continue
        context=explain(solver,row['source'],row['sink'],row['context'],row['status'],values,col,obs)
        row['isolation']=context
        classified[context['reason']]+=1
    from .panel_association import distinguish
    split=distinguish(model,joins,solver)
    memory=paired_memory(model,obs,values,col)
    summary=dict(total=len(joins),internal=sum(row['internal'] for row in joins),
                 crossing=sum(not row['internal'] for row in joins),conditioning=split,
                 qualified_frames=len(obs),classes=dict(sorted(Counter(t['status'] for t in joins).items())),
                 critical=dict(sorted(Counter(t['status'] for t in joins if t['critical']).items())),
                 activated=sum(t['both']for t in joins),paired=sum(t['demonstrated'] for t in joins),
                 memory=len(memory),distinguished=sum(t['has_pair'] for t in memory),
                 isolation=dict(sorted(classified.items())),
                 scope='Пары кадров с одинаковыми остальными входами получателя. Для памяти нужна история. '
                       'Невозможность пары в статической модели не разрешает удалять блокировку.')
    return dict(joins=joins,memory_evidence=memory,interface_summary=summary,
                **({} if 'frames' in data else dict(frames=obs,frame_signals=names)))


def _values(run,t):
    row={}
    for step in run['trace']:
        if step['t']>t:break
        row.update(step['delta'])
    return row


def shifted(model,data,case,input,at_ms,delay_ms,output,include_trace=False):
    """Move one real stimulus, not a relay, inside a retained scenario."""
    ensure(case in model['scenarios'],'Неизвестный сценарий')
    ensure(input in model['inputs'] and output in model['logic'],'Выберите внешний вход и существующую функцию')
    modified=deepcopy(model['scenarios'][case])
    base=next(x for x in data['scenarios'] if x['id']==case)
    ensure(delay_ms and at_ms+delay_ms<=base['duration'],'Сдвиг должен лежать в исходной истории')
    events={t['t']:t['set'] for t in modified['steps']}
    ensure(input in events.get(at_ms,{}),'Нет такого события на входе')
    ensure(not any(input in row for t,row in events.items() if at_ms<t<=at_ms+delay_ms),
           'Сдвиг пересекает следующее событие того же входа')
    pulse=events[at_ms].pop(input)
    events.setdefault(at_ms+delay_ms,{})[input]=pulse
    modified['steps']=[dict(t=i,set=v) for i,v in sorted(events.items())]
    ctrl={k:data[k]for k in ('contacts','receivers','actions')}
    if 'wire_contacts' in data:
        from .panel_wired import Compiled
        ctrl['_compiled']=Compiled(model,data)
    trial=simulate(model,ctrl,modified)
    gate=pre_index(model).get(output,[])
    compare=sorted(set(gate+[input,output]))
    times=sorted({v['t']for c in (base,trial)for v in c['trace']} | {at_ms,at_ms+delay_ms})
    diffs=[]
    witness=None
    for t in times:
        if t<at_ms:continue
        old=_values(base,t)
        new=_values(trial,t)
        diff={s:[int(old.get(s,0)),int(new.get(s,0))] for s in compare if old.get(s,0)!=new.get(s,0)}
        if not diff:continue
        row=dict(t=t,signals=diff)
        diffs.append(row)
        if witness is None and input in gate and set(diff)=={input,output}:
            witness=row
    result=dict(case=case,input=input,output=output,at_ms=at_ms,delay_ms=delay_ms,after=at_ms+delay_ms,
                pre=gate,differences=diffs,controlled=witness,baseline_passed=base['passed'],
                trial_passed=trial['passed'],original_checks_lost=[e for e in trial['checks'] if not e['passed']][:8],
                equivalent=trial['equivalents'],approved=False,
                scope='Изменён момент одного внешнего события. Отличие от штатного ожидания требует разбора.')
    if include_trace:
        result.update(original=base['trace'],experiment=trial['trace'])
    return result
