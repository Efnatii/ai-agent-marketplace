"""Observation windows for actual TON outputs. Not equipment acceptance limits.

Only decisive, successful point checks are used. A masked Boolean input, a
duration check and an internally synthesized assertion cannot narrow a window.
A lost supply or reset restarts the time origin. The result is a sensitivity
of one unchanged stimulus history, not a simultaneous-tolerance proof.
"""
from collections import defaultdict

from . import formula as F
from .panel_control import body,parse


def observations(m,d):
    selected={r['signal']:r for r in d.get('timer_choices',()) if r.get('chosen')}
    gates={n:body(n,q) for n,q in m.get('logic',{}).items() if q.get('behavior')=='ton'}
    if not gates:return []
    initial={n:q.get('default',False) for n,q in m.get('inputs',{}).items()}
    book=defaultdict(list)
    for run in d.get('scenarios',()):
        if not run.get('passed') or run.get('uncertain'):continue
        origin=m.get('scenarios',{}).get(run['id'],{})
        explicit={(p['t'],p['expr']) for p in origin.get('expect',()) if
                  'until' not in p and 't' in p and 'expr' in p}
        points=defaultdict(list)
        for chk in run.get('checks',()):
            if (not chk.get('passed') or (chk['t'],chk['expr']) not in explicit
                or 'event_index' in chk):continue
            val=chk.get('state',{})
            expr=parse(chk['expr'])
            names=F.names(expr)
            if names-val.keys() or not F.ref(expr,val):continue
            for n in names&gates.keys():
                desired=bool(val[n])
                if F.ref(expr,{**val,n:not desired}):continue
                points[n].append((chk['t'],desired,chk['expr']))
        for n,watched in points.items():
            state=defaultdict(bool,initial)
            rows=run.get('trace',[])
            start=None
            i=0
            nominal=m['logic'][n]['delay_ms']
            for stamp,desired,expr in sorted(watched):
                while i<len(rows) and rows[i]['t']<=stamp:
                    r=rows[i]
                    state.update(r['delta'])
                    if not F.ref(gates[n],state):start=None
                    elif start is None:start=r['t']
                    i+=1
                if start is None or bool(state[n])!=desired:continue
                elapsed=stamp-start
                if (elapsed>=nominal)!=desired:continue
                book[n].append(dict(case=run['id'],at_ms=stamp,start_ms=start,elapsed_ms=elapsed,
                                    expected=desired,clause=expr))
    windows=[]
    for n,marks in sorted(book.items()):
        row=selected.get(n)
        lo=max((t['elapsed_ms'] for t in marks if not t['expected']),default=None)
        hi=min((t['elapsed_ms'] for t in marks if t['expected']),default=None)
        a,b=(row['lower'],row['upper']) if row else (None,None)
        holds=((lo is None or a>lo) and (hi is None or b<=hi)) if row else None
        span=round(b-a,6) if row else None
        forced=bool(lo is not None and hi is not None and span is not None and span>=hi-lo)
        windows.append(dict(signal=n,refs=m['logic'][n].get('refs',[]),
            nominal_ms=m['logic'][n]['delay_ms'],exclusive_min_ms=lo,inclusive_max_ms=hi,
            earliest_ms=a,latest_ms=b,article=row.get('article') if row else None,
            spread_ms=span,spread_too_wide=forced,fits=holds,checks=len(marks),
            marks=[t for t in marks if t['elapsed_ms']==(hi if t['expected'] else lo)],
            assumption='fixed_stimulus',physical_approval=False))
    return windows


def witness(rows,events,clock):
    """Report the peer indication and measured interruption separately.

    Opening the breaker can cancel a timer that has not elapsed. The primary
    indication is part of the existing bench criterion and cannot be waived
    because another device happened to clear the circuit.
    """
    if len(events)!=1 or events[0]['end'] is None:return
    p=events[0]
    inside=[x for x in rows if p['begin']<=x['t']<p['end']]
    if not inside:return
    release=next((x['t'] for x in inside if x['both_coils_released']),None)
    named=next((x['t'] for x in inside if x['observed']),None)
    return dict(clock=clock,begin_ms=p['begin'],end_ms=p['end'],indicated_ms=named,release_ms=release,
                reaction_ms=p['end']-release if release is not None else None,
                named_before_open=named is not None,break_detected=True,measured_in_model=True)


def coordination(d,signal,found,lower,upper):
    """Necessary condition for two paths starting together, given sampled motion.

    If the second relay trips first, the first must still have time to
    operate before mechanical separation. The time from issuing the trip
    to separation is empirical, not a manufacturer's guaranteed minimum.
    """
    primary=next((q for q in d.get('timer_choices',()) if q['signal']==signal and q.get('chosen')),None)
    examples=[(p['id'],p['clock_witness']) for p in d.get('bench',())
              if (p.get('clock_witness') or {}).get('clock')==signal]
    responses=[r['reaction_ms'] for _,r in examples if r['reaction_ms'] is not None]
    if not primary or not responses:return
    shortest=min(responses)
    cut=round(max(lower,primary['upper']-shortest),6)
    room=round(upper-cut,6)
    result=dict(peer=signal,measured_min_ms=shortest,samples=len(responses),
                limiting=[k for k,r in examples if r['reaction_ms']==shortest],
                unobserved=[k for k,r in examples if r['release_ms'] is None],
                missed_peer=[k for k,r in examples if not r['named_before_open']],
                peer_latest_ms=primary['upper'],required_after_ms=cut,required_by_ms=upper,
                available_ms=room,feasible_span=room>0,guaranteed=False,
                scope='coincident_start_sampled_opening')
    if found and found.get('earliest_ms') is not None:
        a,b=found['earliest_ms'],found['latest_ms']
        result.update(margin_to_peer_ms=round(a+shortest-primary['upper'],6),
                      margin_to_upper_ms=round(upper-b,6),fits=a>cut and b<=upper)
    return result
