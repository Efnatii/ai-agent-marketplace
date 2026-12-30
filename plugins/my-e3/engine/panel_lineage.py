"""Coverage up to one output, and paired histories for a single input intervention.

Evidence already in the build is reused.  No new electrical edges or constraints
are inferred from an ordering in time.
"""
from collections import Counter, defaultdict

import networkx as nx


def command_shape(base,trial,signal,target,start):
    """Only classify complete intervals. Keep the horizon open for a live coil."""
    def profile(run):
        prior=0
        events=[]
        for q in run['events']:
            if q['signal']!=signal or q['target']!=target:continue
            if q['t']<start:prior=q['command']
            else:events.append([q['t'],q['command']])
        active=None
        spans=[]
        for t,value in events:
            if value:
                active=t
            elif active is not None:
                spans.append([active,t,t-active])
                active=None
        return dict(before=prior,events=events,spans=spans,unfinished=active is not None)
    a,b=profile(base),profile(trial)
    if a==b:return None
    first,second=a['events'],b['events']
    offset=None
    if a['before']!=b['before']:status='history'
    elif [t[1] for t in first]!=[t[1] for t in second]:
        status='absent' if not second else 'extra' if not first else 'changed'
    else:
        offsets={v[0]-u[0] for u,v in zip(first,second)}
        if len(offsets)==1:
            offset=next(iter(offsets))
            status='shift'
        else:
            diffs={v[2]-u[2]for u,v in zip(a['spans'],b['spans'])}
            status=('shorter' if diffs and max(diffs)<=0 and min(diffs)<0 else
                    'longer' if diffs and min(diffs)>=0 and max(diffs)>0 else 'changed')
    return dict(status=status,offset=offset,base=a,trial=b)


def response(base, changed, source, at, incoming, model):
    """First observed divergence, with only temporally compatible parents.

    A fan-in with two differing histories is explicitly ambiguous. Even a
    single predecessor does not prove the behaviour of the actual apparatus.
    """
    first = {}
    events = []
    for case in (base, changed):
        point = defaultdict(dict)
        for tick in case['trace']:
            point[tick['t']].update(tick['delta'])
        events.append(point)
    a, b = {}, {}
    for t in sorted(events[0].keys() | events[1].keys()):
        l, r = (e.get(t, {}) for e in events)
        a.update(l)
        b.update(r)
        for k in sorted((l.keys() | r.keys()) - first.keys()):
            if a.get(k, 0) != b.get(k, 0):
                first[k] = (t, int(a.get(k, 0)), int(b.get(k, 0)))
    if (source not in first or first[source][0] != at or
            any(x[0] < at for x in first.values()) or
            set(model['inputs']).intersection(first) != {source}):
        return dict(valid=False, reason='stimulus', steps=[], commands=[])
    commands = [{(e['t'], e['signal'], e['target'], e['command']) for e in run['events']}
                for run in (base, changed)]
    recorded = commands[0] ^ commands[1]
    matched = {(t, k, v) for t, k, _, v in recorded}
    result = {}
    for k in [source] + model['order']:
        if k not in first:
            continue
        at_ms, old, new = first[k]
        parents = sorted(u for u in incoming.get(k, ()) if u in result and first[u][0] <= at_ms)
        connected = k == source or any(result[u]['linked'] for u in parents)
        unique = k == source or (len(parents) == 1 and result[parents[0]]['single'])
        target = model['logic'].get(k, {}).get('target')
        event = bool(target and ((at_ms, k, old) in matched or (at_ms, k, new) in matched))
        result[k] = dict(signal=k, ms=at_ms, base=old, trial=new, parents=parents,
                         linked=connected, single=unique, target=target, event=event)
        if target:
            result[k]['wave']=command_shape(base,changed,k,target,at)
    return dict(valid=True, steps=list(result.values()),
                commands=[dict(ms=t, signal=k, target=port, value=v,
                               run='base' if (t,k,port,v) in commands[0] else 'trial')
                          for t,k,port,v in sorted(recorded)])


def coverage(model, data, summary):
    """Only the incoming dependencies count toward the selected result.

    A separate consumer may still be unproved. No assumptions are added for
    combined conditions, multi-source cases, or test coverage of hardware.
    """
    graph = nx.DiGraph()
    graph.add_nodes_from(model['order'])
    graph.add_edges_from(model['arcs'])
    items = {x['signal']: x for x in data['functions']}
    missing = defaultdict(list)
    uses = defaultdict(list)
    for point in data.get('inline_terms',[]):
        uses[point['signal']].append(point)
    for i, item in enumerate(data.get('joins', [])):
        if not item['demonstrated']:
            missing[item['sink']].append(i)
    probes = defaultdict(list)
    for i, item in enumerate(data.get('interventions', [])):
        proof = item.get('response') or {}
        if not proof.get('valid'):
            continue
        for r in proof['steps']:
            if r['linked'] and r['signal'] in items:
                probes[r['signal']].append(i)
    issues = {}
    for k, item in items.items():
        gaps = set(item['reasons']).difference(item['execution_open'], {'interface'})
        if missing[k]:
            gaps.add('interface')
        if any(c['use']=='condition' for c in item['counterexamples']):
            gaps.add('condition')
        issues[k] = sorted(gaps)
    for k,item in items.items():
        predecessors=nx.ancestors(graph,k).intersection(items)
        keys=predecessors|{k}
        # A matched occurrence remains visible while its basis is in review.
        # Only the actual paths, never missing conditions, can be absorbed.
        absorbed=[]
        embedded_paths=[]
        for n in sorted(predecessors):
            if 'logical_only' not in issues[n]:continue
            instances=[r for r in uses[n] if r['output'] in keys]
            if instances and all(r['matched'] for r in instances):
                embedded_paths.append(n)
                if issues[n]==['logical_only']:absorbed.append(n)
        pending = sorted(s for s in keys if issues[s] and s not in absorbed)
        unknown = sorted(s for s in keys if items[s]['execution_open'])
        negative = sorted(s for s in keys if items[s]['counterexamples'])
        basis=sorted(s for s in keys if 'basis' in issues[s])
        numerical=sorted(s for s in keys if set(issues[s])-{'basis'}-({'logical_only'} if s in embedded_paths else set()))
        item['chain'] = dict(count=len(keys), own=issues[k], gaps=pending,embedded=absorbed,
                             mapped=embedded_paths,calculation_gaps=numerical,basis=basis,calculated=not numerical,
                             incoming=missing[k], execution=unknown, probes=probes[k],
                             diagnostic=negative, complete=not pending,
                             ready_for_review=not (pending or unknown or negative), approved=False)
    counts = summary['function_progress']
    counts.update(chain_calculated=sum(x['chain']['calculated'] for x in items.values()),
                  chain_no_execution_gaps=sum(not x['chain']['execution'] for x in items.values()),
                  chain_review_ready=sum(x['chain']['ready_for_review'] for x in items.values()),
                  joint_required=sum(x['chain']['count']>1 for x in items.values()),
                  independent_calculated=sum(x['chain']['calculated'] and x['chain']['count']==1 for x in items.values()),
                  joint_calculated=sum(x['chain']['calculated'] and x['chain']['count']>1 for x in items.values()),
                  critical_calculated=sum(x['chain']['calculated'] and x['critical'] for x in items.values()),
                  critical_review_ready=sum(x['chain']['ready_for_review'] and x['critical'] for x in items.values()),
                  critical_total=sum(x['critical'] for x in items.values()),
                  chain_complete=sum(x['chain']['complete'] for x in items.values()),
                  chain_upstream=sum(not x['chain']['complete'] and not x['chain']['own'] for x in items.values()),
                  sensitivity=sum(bool(x['chain']['probes']) for x in items.values()),
                  chain_with_exception=sum(bool(x['chain']['diagnostic']) for x in items.values()))
    reasons = Counter(r for x in items.values() for r in x['chain']['own'])
    counts['chain_issues'] = dict(sorted(reasons.items()))
    counts['chain_scope'] = ('Проверены по отдельности функции до выбранного результата и входящие '
                             'межмодульные связи. Совместное действие требует сквозного опыта. Диагностика, реакция '
                             'на сдвиг одного входа и исполнение аппаратами показаны отдельно.')
