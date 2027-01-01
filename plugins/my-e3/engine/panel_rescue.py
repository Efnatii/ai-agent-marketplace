"""Synthesize a timed trip proposal from failed common-source experiments.

Unlike a Boolean rewrite this can add behaviour. Never apply it to a build
or treat the observation window as a user-specified protection setting.
"""
from collections import defaultdict
from decimal import Decimal
from math import ceil, floor

from . import formula as F
from .common import digest
from .panel_cells import timing_bounds
from .panel_control import body,parse


def _terms(tree,op):
    if isinstance(tree,str):return [tree]
    if tree[0]!=op:return []
    parts=[_terms(t,op) for t in tree[1:]]
    return sum(parts,[]) if all(parts)else []


def conjunction(m,root,rail):
    """Expand only positive memoryless series conditions. Never drop a guard."""
    leaves=[]
    pending=[root]
    seen=set()
    while pending:
        k=pending.pop()
        if k in seen:continue
        seen.add(k)
        if k in m['inputs']:
            if k!=rail:leaves.append(k)
            continue
        row=m['logic'].get(k)
        if not row or row.get('behavior','comb')!='comb' or any(a in row for a in ('admit','intent','reset')):
            return []
        nxt=_terms(body(k,row),'&')
        if not nxt:return []
        pending.extend(reversed(nxt))
    return leaves


def setpoints(m,records,lo,hi):
    """Maximise the smaller margin to both observations on a real time grid.

    The centre adjusted for asymmetric buffer times is the only crossover
    of the two margins. Per-card offset and proportional error are affine.
    Examine the two adjacent integer settings and the feasible endpoints.
    """
    solutions=[]
    for row in records:
        tests=row['tests']
        if not tests['mode'] or not tests['voltage'] or not tests.get('output_stage',True):continue
        card=m['resources'][row['device']]
        a=card['limits']
        buf=row.get('buffer')
        step=Decimal(str(a['ms']))
        # Formal time is whole milliseconds. The reduced numerator is
        # the least whole-millisecond multiple of a decimal resolution.
        grid=step.as_integer_ratio()[0]
        if grid<=0 or hi<=lo:continue
        middle=(lo+hi+((buf['make_ms']-buf['open_ms']) if buf else 0))/2
        upper=min(hi,a.get('capacity',hi))
        best=None
        choices={max(grid,(floor(lo/grid)+1)*grid),floor(upper/grid)*grid,
                 floor(middle/grid)*grid,ceil(middle/grid)*grid}
        for t in sorted(choices):
            if t<=lo or t>upper:continue
            tol,low,high=timing_bounds(a,t,row['additional'],buf)
            if low<=lo or high>hi:continue
            margin=round(min(low-lo,hi-high),6)
            score=(margin,-abs(middle-t),-t)
            data=dict(device=row['device'],article=row.get('article'),nominal_ms=t,resolution_ms=float(step),
                      earliest_ms=low,latest_ms=high,margin_ms=margin,spread_ms=tol,
                      confirmed=False,typed=bool(row.get('explicit')),peer_allowed=tests.get('permitted',True))
            if not best or score>best[0]:best=score,data
        if best:solutions.append(best[1])
    return sorted(solutions,key=lambda s:(-s['margin_ms'],not s['typed'],s['device']))


def observation(trace,inputs,rail,head,point):
    """Last uninterrupted active interval and latest discriminating inhibit check."""
    start=None
    state=defaultdict(bool)
    for step in trace['trace']:
        if step['t']>point:break
        state.update(step['delta'])
        active=bool(state[rail] and F.ref(inputs,state))
        if not active:start=None
        elif start is None:start=step['t']
    if start is None or point<=start or not state[head]:return
    forbidden=[]
    for check in trace['checks']:
        values=check.get('state',{})
        if not check.get('passed') or values.get(head)!=False:continue
        t=check.get('until',check['t'])
        if not start<=t<point:continue
        tree=parse(check['expr'])
        if F.names(tree)-values.keys():continue
        if F.ref(tree,values) and not F.ref(tree,{**values,head:True}):
            forbidden.append(t)
    return dict(case=trace['id'],start=start,early=max(forbidden) if forbidden else None,
                end=point,exclusive_ms=max(forbidden)-start if forbidden else 0,
                inclusive_ms=point-start)


def propose(m,d,checks):
    """Search alternative sensing on the same mechanical product. It is
    explicitly not a claim that two groups are mechanically independent.
    """
    scenarios={q['id']:q for q in d.get('scenarios',()) if q.get('passed') and not q.get('uncertain')}
    pending=defaultdict(list)
    for test in checks:
        if test['kind']!='common_source' or test.get('retired') or test.get('passed') is None:continue
        r=test.get('result',{})
        src=m['inputs'].get(r.get('source'),{})
        if not r.get('baseline') or not r.get('common') or r['case'] not in scenarios:continue
        if src.get('observe')!='closed' or not src.get('sensing') or not src.get('contact_resource'):continue
        implicated=any(x['shared'] and x['lost'] for x in r['experiments'])
        if not implicated and not test['passed']:continue
        for err in r['experiments']:
            if err.get('kind')=='timer' and (err.get('lost') or test['passed'] and err['id'] in err.get('lost_commands',())):
                pending[(r['source'],err['id'])].append(test)
    answers=[]
    for (signal,clock),tests in sorted(pending.items()):
        src=m['inputs'][signal]
        peer=m['logic'][clock]
        rail=peer.get('supply')
        if peer.get('behavior')!='ton' or not rail:continue
        records=[r for r in d.get('timer_choices',()) if r['signal']==clock]
        terms=_terms(parse(peer['expr']),'&')
        if len(terms)!=1 or any(k in peer for k in ('admit','intent','required','reset')):continue
        names=conjunction(m,terms[0],rail)
        if signal not in names or not 1<len(names)<=16:continue
        for n,q in sorted(m['logic'].items()):
            if (q.get('role')!='trip' or q.get('domain')!='DRY' or q.get('behavior','comb')!='comb' or
                not set(peer['refs']).issubset(q['refs']) or {'required','reset','intent','admit'}&q.keys() or
                clock not in _terms(parse(q['expr']),'|')):continue
            if m['owners']['logic.'+n]!=m['owners']['logic.'+clock]:continue
            for other,obj in sorted(m['inputs'].items()):
                if (obj.get('sensing')!=src['sensing'] or obj.get('observe')!='open'
                    or not obj.get('contact_resource') or other in names
                    or obj['contact_resource']==src['contact_resource']):continue
                expr=' & '.join([u for u in names if u!=signal]+['~'+other])
                tree=parse(expr)
                windows=[]
                for test in tests:
                    r=test['result']
                    w=observation(scenarios[r['case']],tree,rail,n,r['check_ms'])
                    if w:windows.append(dict(id=test['id'],**w))
                if len(windows)!=len(tests):continue
                lo=max(w['exclusive_ms'] for w in windows)
                hi=min(w['inclusive_ms'] for w in windows)
                available=setpoints(m,records,lo,hi)
                label='LIMIT_'+digest([signal,clock,n,other])[:8].upper()
                action=None
                found=None
                for other_term in _terms(parse(q['expr']),'|'):
                    entry=m['logic'].get(other_term,{})
                    if (entry.get('behavior')!='ton' or entry.get('supply')!=rail or
                        parse(entry['expr'])!=tree or {'admit','required','intent','reset'}&entry.keys()):
                        continue
                    chosen=next((x for x in d.get('timer_choices',()) if x['signal']==other_term and x['chosen']),None)
                    found=dict(signal=other_term,nominal_ms=entry['delay_ms'],
                               device=chosen['device'] if chosen else None,
                               earliest_ms=chosen['lower'] if chosen else None,
                               latest_ms=chosen['upper'] if chosen else None,
                               fits=chosen['lower']>lo and chosen['upper']<=hi if chosen else None,
                               witnessed=sum(t['passed'] is True for t in tests),
                               effects=sum(len(t['result']['experiments'])for t in tests))
                    break
                if not found and all(t['passed'] is True for t in tests):continue
                from .panel_clock_windows import coordination
                sync=coordination(d,clock,found,lo,hi)
                scoped=setpoints(m,records,sync['required_after_ms'],hi) if sync else available
                if scoped and not found and label not in m['inputs'] and label not in m['logic']:
                    spec=dict(title='Затянувшееся переключение',expr=expr,timing_like=clock,
                        behavior='ton',delay_ms=scoped[0]['nominal_ms'])
                    formula=q['expr']+' | '+label
                    try:parse(formula)
                    except ValueError:continue
                    action=dict(id='T_'+label[6:],title='Ограничение по второму признаку положения',
                        logic={n:dict(expr=formula,refs=list(q['refs']),stages={label:spec})})
                answers.append(dict(source=signal,pickup=other,receiver=n,clock=clock,rail=rail,
                    sensing=src['sensing'],condition=expr,windows=windows,lower_exclusive=lo,upper_inclusive=hi,
                    alternatives=available,coordinated=scoped,coordination=sync,
                    experiment=action,applied=bool(found),actual=found,approved=False,
                    mechanical_independence=False,
                    needs=['terminal_groups','gap_state','common_supply','false_trip','reaction','full_replay']))
    return answers
