"""Match forced values of each output to its actual trace on a millisecond grid."""
from __future__ import annotations
from bisect import bisect_right
from collections import Counter,defaultdict
import networkx as nx


def bounds(model, data):
    # preflight obtains these bits independently from the expectation formula
    # and the specified inputs, without using the synthesized output values.
    samples=defaultdict(dict)
    for row in data.get('preflight',{}).get('history_points',()):
        for signal,v in row['forced'].items():
            samples[row['case'],signal][row['t']]=int(v)
    if not samples:return {}
    cases={s['id']:s for s in data.get('scenarios',())}
    changes=defaultdict(list)
    for case,r in cases.items():
        for frame in r['trace']:
            for signal,level in frame['delta'].items():
                if (case,signal) in samples:changes[case,signal].append([frame['t'],int(level)])
    facts=[]
    count=Counter()
    changed=set()
    for (case,signal),checkpoints in sorted(samples.items()):
        run=cases.get(case)
        steps=changes[case,signal]
        ticks=[p[0] for p in steps]
        usable=bool(run and run['trace'] and run['trace'][0]['t']==0 and
                    run.get('equivalents',True) and not run.get('uncertain'))
        def level(t):
            if not usable or t>run['duration']:return None
            idx=bisect_right(ticks,t)
            return steps[idx-1][1] if idx else 0
        prior=None
        for t,expected in sorted(checkpoints.items()):
            value=level(t)
            count['points']+=1
            if value is None:count['no_value']+=1
            elif value!=expected:count['violations']+=1
            if prior is not None:
                start,old,was=prior
                edge=old!=expected
                if edge:changed.add(signal)
                ia,ib=bisect_right(ticks,start),bisect_right(ticks,t)
                events=steps[ia:ib]
                # At the lower sample the previous value is still required.
                # The first admissible transition is one grid tick later.
                if value is None or was is None:status='unknown'
                elif value!=expected or was!=old:status='miss'
                elif not run['passed']:status='other_failure'
                elif len(events)>int(edge):status='intermediate'
                elif not edge:status='stable'
                elif not events:status='unknown'
                else:status='edge'
                instant=events[0][0] if edge and len(events)==1 and events[0][1]==expected and value==expected and was==old else None
                facts.append(dict(case=case,signal=signal,start=start,end=t,
                    kind=('rise' if expected else 'fall') if edge else 'same',
                    levels=[old,expected],seen=[was,value],status=status,changes=events,
                    low=start+1 if edge else None,high=t if edge else None,instant=instant,
                    early_ms=None if instant is None else instant-start-1,
                    late_ms=None if instant is None else t-instant,
                    refs=model['scenarios'][case]['refs']))
            elif len(checkpoints)==1:
                facts.append(dict(case=case,signal=signal,start=None,end=t,kind='single',
                     status='unknown' if value is None else 'miss' if value!=expected else
                            'other_failure' if not run['passed'] else 'single',
                     levels=[expected],seen=[value],changes=[],instant=None,
                     early_ms=None,late_ms=None,low=None,high=None,refs=model['scenarios'][case]['refs']))
            prior=(t,expected,value)
    # Input changes are contemporaneous observations, not causal evidence.
    graph=nx.DiGraph()
    graph.add_nodes_from(model['logic'])
    graph.add_edges_from(model.get('arcs',()))
    upstream={}
    for row in facts:
        signal=row['signal']
        if signal not in upstream:
            upstream[signal]=nx.ancestors(graph,signal).intersection(model['inputs'])
        row['inputs']=[]
        if row['start'] is None or not row['changes']:continue
        for s in sorted(upstream[signal]):
            for f in cases[row['case']]['trace']:
                if row['start']<f['t']<=row['end'] and s in f['delta']:
                    row['inputs'].append(dict(t=f['t'],input=s,level=int(f['delta'][s])))
        row['inputs'].sort(key=lambda q:(q['t'],q['input']))
    edges=[f for f in facts if f['kind'] in ('rise','fall')]
    statuses=Counter(item['status'] for item in facts)
    return dict(sample_intervals=facts,interval_scope=dict(outputs=len(model['logic']),
        anchored=len({k for _,k in samples}),changed=len(changed),points=count['points'],
        violations=count['violations'],unknown=count['no_value'],pairs=sum(len(q)-1 for q in samples.values()),
        edges=len(edges),one_tick=sum(item['low']==item['high'] for item in edges),
        statuses=dict(sorted(statuses.items())),
        scope='Соседние обязательные значения задают окно смены уровня с шагом 1 мс. '
              'Это границы контрольных точек. Они не устанавливают длительность команды или допуск аппарата. '
              'Промежуточные переключения требуют проверки по условию удержания.'))
