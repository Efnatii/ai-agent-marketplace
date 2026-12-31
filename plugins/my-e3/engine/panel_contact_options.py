"""Test aggregate group capacity after removing one body from its exact partition."""
from collections import Counter, defaultdict
from .panel_choices import cover,capacity


def alternatives(data, rows):
    """Can another body assume the same request without crossing a boundary?

    A capacity test can disprove a substitution. It is not permission to move
    a contact. Only a separate compilation can qualify a repacked alternative.
    """
    by_key=defaultdict(list)
    by_signal=defaultdict(list)
    for row in rows:
        by_key[row['key']].append(row)
        by_signal[row['signal']].append(row)
    plans={r['key']:r for r in data.get('switches',())}
    kinds=('co','no_or_co','nc_or_co','any')
    results=Counter()
    for row in rows:
        source=row['id']
        same=[a for a in by_signal[row['signal']] if a['id']!=source]
        plan=plans.get(row['key'])
        diagnostic=dict(repack=None,same_drive=len(same),excluded=[],within=[],
                        blockers=[],shortage={},purchase_saving=None)
        row['substitution']=diagnostic
        if not plan:
            diagnostic['blockers'].append('timer' if row['basis_type']=='timer' else 'no_plan')
            results['unknown']+=1
            continue
        compatible=[]
        for other in same:
            reason=None
            if row['source']!=other['source']:reason='source'
            elif row['target']!=other['target']:reason='target'
            elif row['key']!=other['key']:reason='partition'
            elif not other['assignment_matches']:reason='binding'
            if reason:
                diagnostic['excluded'].append(dict(id=other['id'],reason=reason,
                    spare=other['spare'],target=other['target'],source=other['source']))
            else:
                compatible.append(other)
        diagnostic['within']=[a['id'] for a in compatible]
        diagnostic['free_elsewhere']=sum(q['spare'] or 0 for q in diagnostic['excluded'])
        diagnostic['free_here']=sum(a['spare'] or 0 for a in compatible)
        diagnostic['blockers']=sorted({q['reason'] for q in diagnostic['excluded']})
        if not same:diagnostic['blockers'].append('drive')
        elif not compatible:diagnostic['blockers'].append('alone')
        bank=by_key[row['key']]
        if any(not a.get('sockets_capacity') or not a['assignment_matches'] for a in bank):
            diagnostic['blockers'].append('no_plan')
            results['unknown']+=1
            continue
        load=plan['required']
        required=cover(*(load.get(x,0) for x in ('no','nc','co')))
        available=tuple(sum(a['sockets_capacity'][i] for a in compatible) for i in range(4))
        deficit={kind:need-have for kind,need,have in zip(kinds,required,available) if need>have}
        diagnostic['shortage']=deficit
        diagnostic['repack']=not deficit
        diagnostic['preserve_min']=min((o['count'] for o in plan['options']),default=None)
        diagnostic['installed_count']=len(bank)
        results['possible' if not deficit else 'impossible']+=1
    return dict(results)


def expand(data,rows):
    lookup={b['id']:b for b in data.get('bodies',())}
    for r in rows:
        body=lookup.get(r['id'],{})
        if body.get('groups'):
            r['sockets_capacity']=list(capacity(body))
    return alternatives(data,rows)
