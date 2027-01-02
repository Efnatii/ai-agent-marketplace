"""Address physical obligations by receiver, independently of the logic log.

The raw time sample and a separately authorised response window are different
observations. A missing trace never recovers a failed observation.
"""
from collections import defaultdict

from .common import digest


def transmission(data):
    """A stable witness for a single terminal obligation (independent of page or equipment tag)."""
    rows=data.get('transfer_proof',{}).get('rows',())
    proven={r['signal'] for r in rows if r.get('closed') is True and r.get('passed') is True}
    for row in rows:
        if row.get('kind')=='analog':continue
        n=row['signal']
        terms=(row.get('when') or {}).get('terms',())
        parents={v[k] for v in terms for k in ('input','supply')}
        env=row.get('counterexample') or {}
        witness=dict(true=sorted(k for k,v in env.items() if v),
                     false_rails=sorted(p['supply'] for p in terms if env.get(p['supply']) is False),
                     conditions=list(terms),status=row['status'])
        result=None if row['status']=='unknown' else row['passed']
        if row.get('kind')=='inline':
            # No standalone pole is expected for an expression substituted into
            # all its consumers. Proof is per retained endpoint, never by name.
            ends=sorted(set(row.get('consumers',())))
            witness['destinations']=ends
            result=(True if ends and n not in ends and row.get('uses_proved') is True
                    and all(q in proven for q in ends) else None)
        yield 'nominal.transfer.'+n,result,dict(first=witness,category='hardware',
            signals=[n]+sorted(parents-{n}),refs=data.get('logic',{}).get(n,{}).get('refs',[]),
            witness=digest([n,witness]),definition=digest(['local-transfer',n]),
            objective=[int(result is not True)])


def measurements(data):
    yield from transmission(data)
    from .panel_edge_seal import obligations as release_obligations
    yield from release_obligations(data)
    rules = data.get('service_implications', {})
    motion = data.get('service_motion', {})
    response=data.get('service_response',{})
    for row in response.get('orders',()):
        if not row['required']:continue
        key='nominal.order.'+row['period']+'.'+row['duty']
        yield key,row['matched'],dict(first=row,category='time',signals=[s for s in
              (row['trip'],row.get('permit')) if s],refs=[],witness=digest(row),
              definition=digest([key,row['source'],row['trip'],row.get('permit')]),
              objective=[len(row['violations']),len(row['missing']),max(0,-(row.get('gap_ms') or 0))])
    source = {q['id']: q.get('refs', []) for q in data.get('scenarios', ())}
    opposed = defaultdict(list)
    for side, rows in rules.get('conflicts', {}).items():
        for row in rows:
            for name in row['zero'] + row['one']:
                opposed[side, name].append(row)

    for r in rules.get('rows', ()):
        for side in ('reference', 'actual'):
            obs = r[side]
            collision = opposed[side, r['id']]
            status = obs['status']
            sample = obs.get('spans', [])
            first = next(iter(collision or sample), None)
            failed = status == 'mismatch' or bool(collision)
            signals = {q['signal'] for q in collision}
            signals.update(s for x in sample for s in x['unmet'])
            cause = 'conflict' if collision else ('logic' if side == 'reference' else 'time')
            yield ('nominal.' + side + '.' + r['id'],
                   False if failed else True if status == 'met' else None,
                   dict(first=first, witness=digest([r['given'], r['must'], obs, collision]),
                        category=cause, signals=sorted(signals), refs=r['refs'],
                        definition=digest([side, r['given'], r['must'], r['refs']]),
                        objective=[len(sample), sum(x['duration'] for x in sample)]))

    for section in ('cases', 'paths'):
        for r in motion.get(section, ()):
            if section == 'cases':
                name, ids = r['id'], [r['id']]
                origin = r.get('source_hash')
            else:
                link = r['source']
                ids = [link['run'], link['command']]
                name = '.'.join(ids) + '.' + digest(link)[:12]
                origin = digest(link)
            refs = sorted({x for i in ids for x in source.get(i, [])})
            misses = r['missed']
            signals = sorted({s for x in misses for s in x.get('unmet', ())})
            # Missing samples or no test are not grounds for a pass.
            checks = r.get('checks')
            status = False if misses else True if checks else None
            yield ('nominal.' + section + '.' + name, status,
                   dict(first=next(iter(misses), None), witness=digest([origin, misses]),
                        category='time', refs=refs, signals=signals, definition=origin,
                        objective=[len(misses), sum(x.get('elapsed_ms') is None for x in misses)]))


def attach(data, passed, failed, pending):
    for key, status, details in measurements(data):
        if status is True:
            passed.add(key)
        elif status is False:
            failed[key] = details
        else:
            pending.add(key)


def goals(it, data, totals):
    from .panel_compare import operation, measured
    from .panel_retries import plans
    from .panel_records import load_actions
    panel = dict(results=data)
    failures = operation(panel)[1]
    items = data['retry_options'] = plans(it, data, failures)
    load_actions(data)
    totals['measurements'] = measured(panel)
    totals['retry_options'] = dict(
        targets=len(items), fixed=sum(x['policy_can_affect'] is False for x in items),
        search=sum(x['policy_can_affect'] is True for x in items),
        nominal=sum(x['target'].startswith('nominal.') for x in items))
