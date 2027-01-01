"""Compare first-command ownership against both computed timing corners.

Reuse the physical response trace already simulated for the pulse. Include
the rejection cases that must not produce any pulse, without weakening the
original point-in-time comparisons or writing an owner decision.
"""
from collections import Counter

from .common import digest
from .panel_arbitration import monitor


def evaluate_case(q,test):
    watched=monitor(q,test,device_clock=True)
    return dict(test=q['id'],decision=q.get('decision'),case=test['id'],result=watched,
                matched=test.get('clock_replay',{}).get('matched'),duration=test['duration'],
                nominal=test.get('equivalents'),trace=digest(test['trace']))


def conclude(contracts,observations,m,data,ctrl,actual):
    from .panel_sequence import simulate
    from .panel_wired import Compiled
    rows=list(observations)
    missing=set().union(*(set(q['cases'])for q in contracts))-{t['case'] for t in rows}
    if missing:
        runner={k:ctrl[k] for k in ('receivers','contacts','actions')}
        runner.update(_hardware_time=actual,_compiled=Compiled(m,data))
        for key in sorted(missing):
            if key not in m['scenarios']:continue
            replay=simulate(m,runner,m['scenarios'][key])
            rows.extend(evaluate_case(q,replay) for q in contracts if key in q['cases'])
    tests=[]
    for q in contracts:
        trace=[t for t in rows if t['test']==q['id']]
        counts=Counter()
        for item in trace:counts.update(item['result']['counts'])
        absent=sorted(set(q['cases'])-{t['case'] for t in trace})
        gaps=sorted(set(q.get('observe',()))-set(counts))
        flags=[t['result']['passed'] for t in trace]
        status=False if False in flags else None if absent or gaps or not flags or None in flags else True
        tests.append(dict(test=q['id'],decision=q.get('decision'),passed=status,events=dict(counts),
                          absent=absent,unobserved=gaps,situations=len(trace)))
    return dict(clock=actual,monitors=tests,observations=rows,extra_cases=sorted(missing),approval=False)


def report(trials):
    rows=[dict(source=q['source'],sink=q['sink'],profile=s['basis'],clock=s['ownership']['clock'],
               tests=s['ownership']['monitors'])for q in trials for s in q['trials'] if 'ownership' in s]
    if not rows:return
    tests=[t for row in rows for t in row['tests']]
    return dict(rows=rows,summary=dict(experiments=sum(t['situations']for t in tests),monitors=len(tests),
            passed=sum(t['passed'] is True for t in tests),failed=sum(t['passed'] is False for t in tests),
            incomplete=sum(t['passed'] is None for t in tests),approval=False,
            scope='Занятость привода по событиям при расчётной длительности импульса и задержке ответа. '
                  'Расхождения в исходных контрольных точках сохранены.'))
