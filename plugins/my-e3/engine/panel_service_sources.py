"""Account for the source group and the local fanout separately."""
from collections import Counter,defaultdict

from .common import ensure


def _key(row):
    return row['owner'],row['group']


def attach(d):
    """Use the real owner and group. A repeater can carry the original signal
    name, and an instrument can implement a logical function directly.
    A terminal number is never evidence of a physical approval.
    """
    rows=d.get('input_demand',())
    if not rows or not d.get('contact_ledger'):return
    channels={r['signal']:r for r in d.get('data_coupling',{}).get('sources',())}
    links={r['signal']:r for r in d.get('service_groups',{}).get('plans',()) if r.get('selected')}
    assumptions=set(d.get('service_load',{}).get('assumptions',()))
    by_signal=defaultdict(dict)
    for item in d['contact_ledger']:
        group=by_signal[item['signal']]
        ensure(_key(item) not in group,'Группа учтена дважды · '+item['signal'])
        group[_key(item)]=item
    totals=Counter()
    unnumbered=Counter()
    for src in rows:
        name=src['signal']
        expected={_key(item):item for item in src['uses']}
        ensure(len(expected)==len(src['uses'])==src['groups'],'Повтор группы на входе · '+name)
        assigned=by_signal[name]
        local=[v for key,v in assigned.items() if key not in expected]
        primary=[]
        bound=0
        for key,q in expected.items():
            v=assigned.get(key)
            match=bool(v and v['mechanical']==q['mechanical'] and
                set(v['contacts'])==set(q['contacts']) and v['pins']==q['pins'] and
                q['assigned']==v['numbered'] and v['source']==q['source'])
            if not match:totals['conflicts']+=1
            if match and v['numbered']:bound+=1
            load=(v.get('load') if match else None) or {}
            primary.append(dict(owner=key[0],group=key[1],kind=q['mechanical'],mode=q['assignment'],
                  contacts=q['contacts'],source=q['source'],pins=q['pins'] if match and v['numbered'] else [],
                  matches=match,feeds=len(q.get('feeds',())),ma=load.get('current_ma'),
                  checked=load.get('within'),article=v.get('article') if match else None))
        supply=channels.get(name,{})
        feedback=links.get(name,{})
        type_=src['type']
        item=dict(signal=name,type=type_,groups=primary,numbered=bound,required=len(primary),
                  local=len(local),local_numbered=sum(v['numbered'] for v in local),
                  local_owners=sorted({v['owner'] for v in local}),
                  pickup=sorted({coil for q in expected.values() for coil in q.get('feeds',())}),
                  missing=len(primary)-bound,assumed=name in assumptions,approval=False,
                  from_device=bool(d.get('instruments',{}).get(name)),
                  interface=supply.get('status'),address=supply.get('address'),
                  feedback_option=feedback.get('selected'),matched=all(x['matches'] for x in primary))
        src['source_groups']=item
        if item['missing']:unnumbered[type_]+=item['missing']
        for field in ('required','numbered','local','local_numbered','missing','assumed'):
            totals[field]+=item[field]
        totals['open']+=bool(item['missing'])
        totals['local_only']+=bool(item['missing'] and local and item['local_numbered']==len(local))
    return dict(totals,inputs=len(rows),by_type=dict(unnumbered),approval=False,conflicts=totals['conflicts'])


def trace_origins(data):
    """Attach primary groups to the actual recorded winding pickups.

    One path is stored per pickup, so no inference about the distribution
    of current between parallel branches is allowed. Absence is not proof
    of an unused contact. A missing pin is never filled from the group ID.
    """
    rows=data.get('input_demand',())
    observed=data.get('service_energy',{}).get('coils',())
    if not rows or not observed:return
    lookup={}
    for row in rows:
        item=row.get('source_groups')
        if not item:continue
        for group in item['groups']:
            key=_key(group)
            ensure(key not in lookup,'Неоднозначная входная группа')
            lookup[key]=(item,group)
            group['pickups']=[]
    if not lookup:return
    found=set()
    missing=set()
    arrived=set()
    ambiguous=[]
    channels=set()
    for c in observed:
        for period in c['periods']:
            checked=set()
            for path in ('feed','back'):
                for edge in period[path]:
                    if edge['conditional']:continue
                    key=(edge['owner'],edge['group'])
                    if key not in lookup:continue
                    x,g=lookup[key]
                    valid=(edge['signal']==x['signal'] and edge['kind']==g['kind']
                           and edge['contact'] in g['contacts'] and g['matches'])
                    pins=list(reversed(edge['pins'])) if edge['reverse'] else edge['pins']
                    if not valid or pins and pins not in g['pins'] or not pins and g['pins']:
                        ambiguous.append(dict(owner=key[0],group=key[1],contact=edge['contact'],coil=c['id'],
                                   case=period['case'],at=period['start']))
                        continue
                    if key in checked:continue
                    checked.add(key)
                    g['pickups'].append(dict(case=period['case'],at=period['start'],coil=c['id'],
                          contact=edge['contact'],side=path,assigned=bool(pins)))
                    found.add(key)
                    channels.add(x['signal'])
                    if not pins:
                        missing.add(key)
                        arrived.add((period['case'],period['start'],c['id']))
    for record in rows:
        item=record.get('source_groups')
        if not item:continue
        keys={_key(g) for g in item['groups']}
        item.update(in_path=len(keys&found),in_path_missing=len(keys&missing))
    return dict(groups_seen=len(found),signals_seen=len(channels),groups_pending=len(missing),
                pickups_pending=len(arrived),initial_pending=sum(a[1]==0 for a in arrived),
                later_pending=sum(a[1]>0 for a in arrived),conflicts=len(ambiguous),examples=ambiguous[:10],
                scope='one_path_at_pickup',approval=False)
