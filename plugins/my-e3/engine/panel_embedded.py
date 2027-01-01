"""Account for every use of a passive predicate, with or without a search pass.

The expected consumers come from the dependency graph, not the list of
successful probes. The latter must cover every expected branch in both
directions. Missing rows, coupled cofactors and unknown pins remain visible.
"""
from collections import defaultdict, Counter
from functools import lru_cache

from . import formula as F
from .common import digest
from .panel_control import body,parse


def review(model, data):
    embedded={r['signal']:set(r['parents']) for r in data.get('embedded',())}
    active={r['signal']:r for r in data.get('circuits',())}
    outgoing=defaultdict(set)
    for u,v in model['arcs']:
        outgoing[u].add(v)
    by_name=defaultdict(list)
    for item in data.get('inline_terms',()):
        by_name[item['signal']].append(item)
    contacts={p['id']:p for p in data['wire_contacts']}
    predicates={n for n,c in active.items() if c.get('predicate')}

    @lru_cache(None)
    def allowed(out,leg):
        c=active.get(out,{})
        assigned=set(c.get('branches',{}).get(leg,()))
        for owner in sorted({contacts[p]['drive'] for p in assigned if p in contacts}&predicates):
            assigned.update(allowed(owner,'SET'))
        return frozenset(assigned)
    logic=model['logic']
    passive_sink={n for n,c in active.items() if c['supply']=='DRY' and n in logic and
                  not logic[n].get('supply') and logic[n].get('behavior','comb')=='comb'}

    @lru_cache(None)
    def boundaries(name):
        # The formal graph is a validated DAG. A materialized predicate is
        # itself a receiver. It must not be substituted by later consumers.
        ends=set()
        conflicts=set()
        if (name in embedded and (outgoing[name]!=embedded[name] or not outgoing[name])) or (
                name not in embedded and name not in passive_sink):
            conflicts.add(name)
        for consumer in outgoing[name]:
            if consumer in embedded:
                more,bad=boundaries(consumer)
                ends.update(more)
                conflicts.update(bad)
                continue
            if consumer not in active:
                conflicts.add(consumer)
                continue
            circuit=active[consumer]
            q=logic[consumer]
            terms={'SET':body(consumer,q)}
            if 'reset'in q:terms['RESET']=parse(q['reset'])
            if 'TRIGGER' in circuit.get('branches',{}):terms['TRIGGER']=parse(q['expr'])
            present={k for k,t in terms.items() if name in F.names(t)}
            if not present:
                conflicts.add(consumer)
            ends.update((consumer,k)for k in present)
            # A dry output exposes the request on its own poles. Its
            # internal consumers also instantiate the request independently.
            # Their paths must be checked without inventing returned feedback.
            if consumer in passive_sink:
                more,bad=boundaries(consumer)
                ends.update(more)
                conflicts.update(bad)
        return frozenset(ends),frozenset(conflicts)

    results={}
    for name in sorted(embedded):
        expected,broken=boundaries(name)
        records=by_name[name]
        found=Counter((q['output'],q['branch'])for q in records)
        missing=sorted(expected-set(found))
        repeated=sorted(k for k,v in found.items()if v!=1 or k not in expected)
        errors=[]
        points=set()
        for row in records:
            out,leg=row['output'],row['branch']
            c=active.get(out,{})
            ids=set(row.get('contacts',()))
            if not (c.get('proof') and c.get('closed_supply')):
                cause='path'
            elif not row.get('matched'):
                cause=row.get('status','unverified')
            elif (row.get('actual')!=row.get('expected') or sorted(row.get('actual',()))!=[0,1]):
                cause='response'
            elif not ids or not ids<=allowed(out,leg) or not all(contacts.get(i,{}).get('owner') for i in ids):
                cause='owner'
            else:
                points.update(ids)
                continue
            errors.append(dict(output=out,branch=leg,reason=cause))
        full=bool(expected and not (missing or repeated or errors or broken))
        results[name]=dict(kind='embedded',targets=sorted({n for n,_ in expected}),
                branches=len(expected),witnesses=len(records),complete=full,
                independent_terminal=False,contacts=sorted(points),
                open_pins=sorted(p for p in points if not contacts[p].get('pins')),
                missing=[list(q)for q in missing],unexpected=[list(q)for q in repeated],
                errors=errors,unresolved=sorted(broken),certificate=digest([sorted(expected),records]),
                scope='Условие проверено в цепях потребителей. Отдельный контакт для него не требуется.' if full
                      else 'Не все ветви подтверждают раздельное действие условия.')
    return results
