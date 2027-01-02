"""Track the response beyond the command coil, to the final receiving pole.

This is an observation on the recorded nominal trace. A dry contact without
a named load remains an open interface. Catalogue stage times alone do not
prove tolerance or a maximum response time.
"""
from collections import Counter
from .common import digest


def moved(signal,probe,devices,driven,period,from_ms,to_ms,expected,until):
    """Require *every* receiver, an actual change, and continuous residence."""
    rows=[]
    if (probe.get('kind')!='armature' or probe.get('status') is not True
        or not probe.get('points') or not probe.get('destinations') or not probe['owners']):
        return None,[]
    for owner,reverse in sorted(probe['owners'].items()):
        body=devices.get(owner,{})
        observed=driven.get(owner,{})
        if (body.get('driver')!=signal or observed.get('signal')!=signal
                or observed.get('disagree')!=0 or not body.get('article')):return None,rows
        final=bool(expected)!=reverse
        delay=body.get('make' if final else 'release')
        if not isinstance(delay,(int,float)) or delay<0:return None,rows
        events=[q for q in observed['events'] if q['case']==period and q['t']<until]
        baseline=[q for q in events if q['t']<=from_ms]
        if not baseline:return None,rows
        start=baseline[-1]
        records=[q for q in events if from_ms<q['t']<until]
        if not all(type(q.get(k)) is bool for k in ('reported','conducting','moved')
                   for q in (start,*records)):return None,rows
        at=next((q['t'] for q in records if q['moved'] is final),None)
        command=next((q['t'] for q in records if q['conducting'] is final),None)
        no_bounce=all((q['conducting'] is final)==(q['t']>=to_ms) and
                (q['moved'] is final)==(at is not None and q['t']>=at) and
                q['reported']==q['conducting'] for q in records)
        good=(start['conducting'] is not final and start['moved'] is not final
              and command==to_ms and at==to_ms+delay and no_bounce)
        rows.append(dict(owner=owner,article=body['article'],command=command,expected_ms=delay,
                         actual=at,stable_until=until,matched=good))
    return all(r['matched'] for r in rows),rows


def observe(d):
    arrival=d.get('service_arrivals',{})
    delivery=d.get('service_delivery',{})
    if not arrival.get('rows') or not delivery.get('rows'):return
    probes={p['signal']:p for p in delivery['subjects']}
    rules={r['id']:r for r in delivery['rows']}
    cases={(r['period'],r['start'],tuple(r['properties'])):r for r in
           d['service_implications']['intervals']}
    devices={r['id']:r for r in d.get('bodies',())}
    driven={r['id']:r for r in d.get('service_energy',{}).get('coils',())}
    items=[]
    for record in arrival['rows']:
        period=record['period']
        start=record['at']
        gate=record['settled']
        names=record['properties']
        span=cases.get((period,start,tuple(names)))
        issues=set(record['issues'])
        failed=set()
        if not span or not names or gate is None or span['until']!=gate:
            issues.add('unknown_window')
        requirements={}
        ends={}
        owners=[]
        missing=set()
        loads=set()
        other=set()
        for name in names:
            rule=rules.get(name,{})
            samples=[e for e in rule.get('episodes',()) if e['period']==period and e['start']==start]
            if len(samples)!=1 or not rule.get('requested') or rule['reference']!='met':
                issues.add('episode')
                continue
            ep=samples[0]
            if (len(ep['signals'])!=len(rule['requested']) or
                {v['signal']:v['desired'] for v in ep['signals']}!=rule['requested']):
                issues.add('incomplete_outputs')
            if ep['terminal'] is False or ep['held'] is False:failed.add('interrupted')
            if ep['terminal'] is not True:issues.add('terminal')
            if ep['held'] is None and not ep['open_recipients']:issues.add('missing_destination')
            missing.update(ep['open_recipients'])
            for q in ep['signals']:
                n=q['signal']
                value=q['desired']
                if n in requirements and requirements[n]!=value:failed.add('conflict')
                requirements[n]=value
                if q['first'] is None or q['first']>=ep['until'] or q['lost'] is not None:
                    issues.add('end_time')
                else:ends[n]=q['first']
                loads.update(probes.get(n,{}).get('destinations',()))
                if not probes.get(n,{}).get('destinations'):missing.add(n)
                if gate is None or not span or n not in span['levels']:continue
                if bool(span['levels'][n])==value:failed.add('polarity')
                if n in other:continue
                probe=probes.get(n,{})
                if probe.get('kind')=='armature':
                    verdict,witness=moved(n,probe,devices,driven,period,start,gate,value,ep['until'])
                    owners.extend(witness)
                    if verdict is False:failed.add('travel')
                    elif verdict is None:issues.add('travel_unknown')
                    elif max(r['actual'] for r in witness)!=q['first']:failed.add('residence')
                    else:other.add(n)
        if span:
            if not set(span['levels'])<=requirements.keys():issues.add('unmapped_signal')
            indirect={k for k in span['levels'] if not any(q['signal']==k for q in record['windows'])}
            if indirect and indirect==other:issues.discard('internal')
        if missing and span and missing.issubset(requirements):issues.discard('recipient')
        if not ends or ends.keys()!=requirements.keys():issues.add('coverage')
        if record['matched'] is False:failed.add('circuit')
        if record['matched'] is None and not record['issues']:issues.add('no_evidence')
        local=False if failed else None if issues else True
        receiver=None if local is True and missing else local
        items.append(dict(period=period,properties=names,start=start,gate=gate,
            terminal=max(ends.values()) if local else None,at=ends,armatures=owners,loads=sorted(loads),
            open_recipients=sorted(missing),issues=sorted(issues|failed),
            local=local,receiver=receiver,approval=False))
    def totals(name):
        c=Counter(r[name] for r in items)
        return dict(matched=c[True],failed=c[False],unknown=c[None],total=len(items))
    summary=dict(local=totals('local'),receiver=totals('receiver'),time_limit_proven=False,
                 raw_preserved=True,nominal_only=True,approval=False)
    return dict(summary=summary,rows=items,receipt=digest([summary,items]),
                scope='pole_motion_and_terminal_residence')
