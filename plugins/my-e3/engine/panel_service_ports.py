"""Normal service at declared ports. No circuit edits, no fault behaviours.

Only a signal present in the compiled trace alphabet can have the implicit low
of a sparse record. Declaration, trace and external confirmation are distinct.
"""
from collections import Counter

from .common import digest, ensure
from .panel_service_domain import traces
from .panel_service_delta import _columns


OUTSIDE = frozenset(('on_break', 'on_stale'))
LEVEL = {'high':1,'low':0}


def observation(parts, points, names):
    """Keep the inputs-only exercise separate, even if its states coincide."""
    watch=names & {r['signal'] for r in points if r['kind'] in ('input','output')}
    for key,kind,trace,end in parts:
        if kind=='inputs' or not trace:continue
        columns=_columns(trace,watch,end)
        for row in points:
            signal=row['signal']
            if signal not in columns or row['kind'] not in ('input','output'):continue
            times=columns[signal]
            initial=int(bool(times) and times[0]==0)
            count=len(times)-initial
            final=len(times)%2
            reference=row['expected']
            agree=None if reference is None else not count and final==reference
            row['seen'].append(dict(period=key,kind=kind,initial=initial,final=final,
                changes=count,first_change=times[initial] if count else None,constant_normal=agree))


def projection(d):
    ports={p['id']:p for p in d.get('external',())}
    tests=[c for c in d.get('contract_results',()) if c.get('kind')=='port_profile' and not c.get('retired')]
    if not ports and not tests:return
    count=Counter(c['result']['interface'] for c in tests)
    points=[]
    roles={q['id']:q for q in d.get('interface_roles',())}
    for check in tests:
        q=check['result']
        key=q['interface']
        ext=ports.get(key,{})
        for item in q['points']:
            missing=set(item['missing'])
            deferred=sorted(missing&OUTSIDE)
            required=missing-OUTSIDE
            if count[key]>1:required.add('multiple_profiles')
            if not ext:required.add('unknown_interface')
            signal=item['signal']
            # A passive path cannot borrow an unrelated internal signal with the same name.
            direction=ext.get('direction','')
            role=item['role']
            if role=='passive' or q['carrier'] in ('transit','outside') or direction in ('through','outside'):kind='passive'
            elif role in ('measurement','setpoint'):kind='analog'
            elif not item.get('mapped'):kind='unresolved'
            elif direction=='in':kind='input'
            elif direction=='out':kind='output'
            elif direction=='both':
                flags=roles.get(key,{})
                incoming=signal in flags.get('inputs',())
                outgoing=signal in flags.get('outputs',())
                kind=('input' if incoming else 'output') if incoming!=outgoing else 'unresolved'
            else:kind='unresolved'
            if kind=='unresolved':required.add('mapping')
            points.append(dict(test=check['id'],interface=key,signal=signal,ref=check.get('ref'),
                title=item['meaning'],role=role,kind=kind,carrier=q['carrier'],direction=direction,
                origin=q['origin'],sink=q['sink'],address=item.get('address') or q.get('address'),
                consumers=item.get('consumers',[]),mapped=bool(item.get('mapped')),
                confirmed=ext.get('confirmed') is True,approval=False,
                expected=LEVEL.get(item.get('normal')),declared=item.get('normal'),
                missing=sorted(required),outside=deferred,seen=[]))
            if kind=='analog' and count[key]==1 and ext:
                from .panel_service_analog import basis
                points[-1]['estimate']=basis(d,q,item)
    beyond={k for k,v in ports.items() if v.get('direction')=='outside'}
    absent=sorted(set(ports)-set(count)-beyond)
    exempt=[dict(id=k,title=ports[k].get('title'),owner=ports[k].get('owner'),
                 basis=ports[k].get('exclusion'),refs=ports[k].get('refs',[])) for k in sorted(beyond)]
    records={p['id']:p for p in d.get('service_effects',{}).get('periods',())}
    if records:
        def views():
            for k,role,_,trace in traces(d):
                ensure(k in records,'У наблюдения нет периода '+k)
                yield k,role,trace,records[k]['duration']
        observation(views(),points,set(d.get('frame_signals',())))
    for row in points:
        observed=row['seen']
        row['changes']=sum(x['changes'] for x in observed)
        row['constant_normal']=(all(x['constant_normal'] for x in observed)
                                if observed and row['expected'] is not None else None)
    groups={k:[x for x in points if x['test']==k] for k in {c['id'] for c in tests}}
    partial=[k for k,v in groups.items() if v and not any(r['missing'] for r in v)
             and any(r['outside'] for r in v)]
    clean=[k for k in partial if all(r['constant_normal'] is True for r in groups[k])]
    summary=dict(ports=len(ports),outside_panel=len(beyond),tests=len(tests),points=len(points),unprofiled=len(absent),
                 mapped=sum(x['mapped'] for x in points),observed=sum(bool(x['seen']) for x in points),
                 specified=sum(r['expected'] is not None for r in points),
                 constant=sum(r['constant_normal'] is True for r in points),
                 changed=sum(bool(x['changes'])for x in points),
                 unknown=sum(bool(x['missing'])for x in points),
                 only_outside=sorted(partial),normal_seen=sorted(clean),
                 approval=False,manufacturing=False)
    quantities=[q['estimate'] for q in points if 'estimate' in q]
    if quantities:
        summary['quantities']=dict(count=len(quantities),
             modes=dict(Counter(q['mode'] for q in quantities)),readings=0,transmission_verified=False)
    return dict(rows=points,external_only=exempt,unprofiled=[dict(id=k,title=ports[k].get('title'),
          direction=ports[k].get('direction')) for k in absent],summary=summary,
          receipt=digest([points,absent,exempt,summary]))
