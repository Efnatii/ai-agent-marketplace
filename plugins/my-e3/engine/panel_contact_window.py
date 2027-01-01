"""Follow the real switched current through a set of allocated coils.

A nominal current below a catalogue minimum is grounds to reject a choice.
A higher nominal value alone cannot prove pickup, break rating or endurance.
"""
from collections import Counter,defaultdict

from .panel_rules import VOLTAGES


def threshold(body,domain):
    v=VOLTAGES.get(domain)
    known=body.get('contact_min_ma')
    if domain and domain.startswith('DC') and v and body.get('contact_min_mw'):
        known=max(known or 0,body['contact_min_mw']/v)
    return known


def evaluate(model,pack):
    """Use the same load path resolver for screening and final replay."""
    from .panel_demand import components
    from .panel_contact_ledger import load_rows
    from .panel_contact_paths import inspect
    data={**pack,'power_components':list(components(model,pack))}
    rows=load_rows(model,data)
    inspect(data,rows)
    bodies={q['id']:q for q in pack['bodies']}
    loads={q['id']:q for q in data['power_components']}
    by_bank=defaultdict(set)
    for k,item in bodies.items():
        if item.get('allocation_key'):by_bank[item['allocation_key']].add(k)
    facts=[]
    constraints=set()
    counts=Counter()
    for r in rows:
        path=r['paths']
        owner=bodies.get(r['owner'],{})
        origin=owner.get('allocation_key') or (r['owner'] if owner.get('fixed_contact') else None)
        if not origin:continue
        family=r['domain']
        critical=threshold(owner,family)
        voltage=VOLTAGES.get(family)
        nominal=path['nominal_ma']
        consumers=path['consumers']
        reasons=[]
        if critical is not None and nominal is not None and nominal+1e-8<critical:
            reasons.append('below_minimum')
        if voltage and voltage<owner.get('contact_min_v',0):reasons.append('voltage')
        quality=('rejected' if reasons else 'insufficient_data' if nominal is None or critical is None
                 else 'aggregate_only' if path['kind']=='envelope' else 'nominal_only')
        counts[quality]+=1
        facts.append(dict(owner=r['owner'],bank=origin,group=r['group'],contacts=r['contacts'],
                          article=r['article'],loads=consumers,source=r['source'],domain=family,
                          current_ma=nominal,minimum_ma=critical,kind=path['kind'],
                          reasons=reasons,assessment=quality,approval=False))
        if not consumers or path['unknown'] or nominal is None or not voltage:continue
        targets={bodies.get(k,{}).get('allocation_key') for k in consumers}
        targets.discard(None)
        # Couple entire downstream banks only. Partial fanout has to be
        # reviewed again after assignment instead of counting other contacts.
        if any(not by_bank[k]<=set(consumers) for k in targets):continue
        fixed=sum(loads[k]['ma'] for k in consumers if not bodies.get(k,{}).get('allocation_key'))
        constraints.add((origin,family,tuple(sorted(targets)),round(fixed,6),
                         (critical or 0) if owner.get('fixed_contact') else 0))
    summary=dict(seen=len(facts),rejected=counts['rejected'],open=counts['insufficient_data'],
                 nominal_only=counts['nominal_only'],aggregate_only=counts['aggregate_only'],
                 rules=len(constraints),approval=False)
    return dict(contact_window=summary,contact_margins=facts,
                current_bounds=[dict(bank=a,domain=d,loads=list(items),fixed_ma=nom,
                                     **({'always_min_ma':minimum} if minimum else {}))
                                for a,d,items,nom,minimum in sorted(constraints)])


def relations(pack,columns,stock):
    """If bank A uses a particular switch, nominal load B must meet its lower bound.

    Mixed upstream groups are conservatively bounded by the most restrictive
    selected type. This is a sufficient test under unknown pole assignment.
    """
    from math import ceil
    by_bank=defaultdict(list)
    for i,c in enumerate(columns):by_bank[c['bank']].append(i)
    for q in pack.get('current_bounds',[]):
        source=q['bank']
        # At least one item in each non-empty downstream bank is mandatory.
        lower=sum(min(columns[i]['amp'] for i in by_bank[k]) for k in q['loads'])
        terms=[(i,columns[i]['amp']) for k in q['loads'] for i in by_bank[k]]
        if q.get('always_min_ma'):
            val=ceil((q['always_min_ma']-q['fixed_ma'])*1e5-.000001)
            if val>lower:yield terms,val,()
            continue
        tagged=defaultdict(list)
        for i in by_bank[source]:
            card=stock[columns[i]['code']]
            limit=threshold(card,q['domain'])
            if limit is None:continue
            val=ceil((limit-q['fixed_ma'])*1e5-.000001)
            if val>lower:tagged[val].append(i)
        for limit,mask in sorted(tagged.items()):
            yield terms,limit,mask
