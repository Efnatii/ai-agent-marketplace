"""Paired histories of a stateful consumer, reconstructed from its two verified runs.

A pair at the final level is insufficient. Every direct input except the
one under examination, including reset, permissives and the supply, must
have an identical prefix up to the first divergence of the consumer.
"""
from bisect import bisect_right
from collections import defaultdict

from . import formula as F
from .common import digest
from .panel_control import body, parse


def _first_fault(case,limits):
    state=defaultdict(bool)
    for step in case['trace']:
        state.update(step['delta'])
        if any(state[c] and state[u] for _,c,u in limits):
            return step['t']
    return None


def _prefix(times, t):
    return times[:bisect_right(times,t)]


def _runs(model, data, names):
    for case in data.get('scenarios', ()):
        key=case['id']
        # A closed-loop trace can compress two observations at one timestamp.
        # Its final state would lose the intermediate stimulus.
        if (key not in model['scenarios'] or 'field' in model['scenarios'][key]
                or case.get('plant_events') or not case.get('passed')
                or case.get('uncertain') or case.get('equivalents') is not True):
            continue
        last=-1
        edges=defaultdict(list)
        for event in case.get('trace',()):
            t=event['t']
            if t<=last or (last<0 and t!=0) or t>case['duration']:
                break
            last=t
            for name, value in event['delta'].items():
                if name in names and bool(value)!=bool(len(edges[name])%2):
                    edges[name].append(t)
        else:
            if last>=0:
                yield key,case['duration'],{k:tuple(v) for k,v in edges.items()}


def _comparison(target, source, context, t, a, b):
    # Both traces are represented by toggle times from the same cold start.
    # This retains pulses which disappeared long before the observation.
    def history(c, n):
        return _prefix(c[2].get(n,()),t)
    a0,b0=history(a,source),history(b,source)
    if a0==b0 or a[0]==b[0]:
        return
    first=min(set(a0)^set(b0))
    def row(c):
        return dict(case=c[0],source_edges=list(history(c,source)),
                    result_edges=list(history(c,target)),value=len(history(c,target))%2)
    return dict(observed_at=t,source_at=first,delay_ms=t-first,left=row(a),right=row(b),
                equal_history=list(context),history_digest=digest({k:history(a,k)for k in context}),
                scope='В двух сценариях до первого различия выхода совпадает история остальных входов узла. '
                      'Проверено действие в модели, включая разрешение, сброс и питание.')


def compare(model, data):
    pending=defaultdict(dict)
    for edge in data['joins']:
        if (edge['status']=='history' and edge.get('requires_history') and edge.get('local_influence')
                and not edge['demonstrated']):
            pending[edge['sink']][edge['source']]=edge
    if not pending:
        return 0
    inputs={}
    for v in pending:
        q=model['logic'][v]
        # Include the original predicate even after optimisation and the
        # unqualified trigger of an edge relay. Reject incomplete metadata.
        inputs[v]=F.names(body(v,q)) | F.names(parse(q.get('intent',q['expr'])))
        if 'reset' in q:inputs[v].update(F.names(parse(q['reset'])))
        if 'required' in q:inputs[v].update(F.names(parse(q['required'])))
        if 'supply' in q:inputs[v].add(q['supply'])
    relevant=set(pending).union(*inputs.values())
    from .panel_association import exclusions
    limits=list(exclusions(model)) if model.get('inputs') else []
    stop={s['id']:_first_fault(s,limits) for s in data['scenarios']}
    runs=[(case,duration if stop[case] is None else min(duration,stop[case]-1),events)
          for case,duration,events in _runs(model,data,relevant)]
    found=0
    for v, links in pending.items():
        required=inputs[v]
        moments=sorted({t for _,_,trace in runs for t in trace.get(v,()) if t>0})
        for u,edge in links.items():
            context=tuple(sorted(edge['context']))
            if u in context or u not in required or required-{u}-set(context):
                continue
            witness=None
            for t in moments:
                pairs={}
                for run in runs:
                    if t>run[1]:
                        continue
                    trace=run[2]
                    out=_prefix(trace.get(v,()),t)
                    # Compare the first different result with all earlier
                    # transitions of the receiver equal, even across a reset.
                    change=bool(out and out[-1]==t)
                    key=(out[:-1] if change else out,tuple(_prefix(trace.get(k,()),t) for k in context))
                    other=pairs.get((key,not change))
                    if other:
                        witness=_comparison(v,u,context,t,other,run)
                        if witness:
                            break
                    pairs[(key,change)]=run
                if witness:
                    break
            if witness:
                edge.update(status='history_pair',history_pair=witness,demonstrated=True,prior_status='history')
                found+=1
    return found
