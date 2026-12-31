"""Independent observations of line voltage, groups and common failures."""
from collections import Counter, defaultdict


def stop_result(traces,trip,deadline,mode,fault):
    """Observe the load at every edge including the left end of the deadline.

    A deliberate failure detection can pass its own expectation while the
    load remains live. "Eventually off" and "no re-energization" also differ.
    """
    def sample(t):
        return next((v for v in reversed(traces) if v['t']<=t),{})
    before=sample(trip-1)
    at=sample(trip)
    end=traces[-1]['t']
    after=[r for r in traces if r['t']>trip]
    rows=[dict(at,t=trip)]+after
    def transition(key,truth):
        return next((r['t']for r in rows if r.get(key)==truth),None)
    off=transition('LOAD',False)
    returned=next((v['t']for v in rows if off is not None and v['t']>off and v.get('LOAD')),None)
    ongoing=traces[-1].get('LOAD')
    observable=bool(before.get('LOAD') and end>=deadline and 'LOAD'in at)
    missed=bool(sample(deadline).get('LOAD') or any(r['t']>deadline and r.get('LOAD')for r in after))
    removed=(not missed and returned is None)if observable else None
    valid=[r for r in rows if r.get('LOAD') and r.get('STILL_LIVE')]
    durations=sum(y['t']-x['t']for x,y in zip(rows,rows[1:]) if x.get('LOAD'))
    return dict(mode=mode,fault=fault,detection_only=fault=='all_stuck',trip_ms=trip,deadline_ms=deadline,
        duration_ms=end-trip,source_live=before.get('LOAD'),live_at_deadline=sample(deadline).get('LOAD') if end>=deadline else None,
        first_off_ms=off,delay_ms=off-trip if off is not None else None,returned_ms=returned,
        live_ms=durations,still_live=ongoing,warning_ms=valid[0]['t'] if valid else None,
        alarm_at_end=traces[-1].get('STILL_LIVE'),command1_ms=transition('REPO_CH1',True),
        command2_ms=transition('REPO_CH2',True),breaker_ms=transition('Qout',False),
        main_ms=transition('Main',False),reserve_ms=transition('Reserve',False),
        deenergized=removed,physical_approval=False)


def case_evidence(data,checks):
    index={r['id']:r for r in data.get('wire_contacts',())}
    named={r['signal']:r for r in data.get('instrument_channels',()) if r.get('signal')}
    mapped={c:g for g in data.get('contact_ledger',())for c in g['contacts']}
    tests=defaultdict(list)
    for probe in checks:
        if probe.get('retired') or probe['kind']!='function_trace':continue
        row=probe['result']
        if row.get('aspect')!='wiring':continue
        for unknown in row.get('missing',()):
            if unknown in index:tests[unknown].append(probe['id'])
    requested=defaultdict(set)
    for label in tests:
        c=index[label]
        requested[c['supply']].add(label)
    frames=defaultdict(list)
    observed=Counter()
    # A missing contact is never filled in with a logical state. Frames
    # show what the model does at actual loss and return of that supply.
    for case in data.get('scenarios',()):
        state={}
        for ev in case['trace']:
            previous=state.copy()
            state.update(ev['delta'])
            for rail in sorted(ev['delta'].keys()&requested.keys()):
                if not ev['t'] or not previous.get(rail,False) or state[rail]:continue
                for label in sorted(requested[rail]):
                    c=index[label]
                    observed[label]+=1
                    if len(frames[label])>=12:continue
                    frames[label].append(dict(case=case['id'],at_ms=ev['t'],rail=rail,
                        signal=[bool(z.get(c['drive'],0)) for z in (previous,state)],
                        output=[bool(z.get(c['output'],0)) for z in (previous,state)]))
    rows=[]
    for label,tags in sorted(tests.items()):
        r=index[label]
        signal=r['drive']
        pickup=named.get(signal,{})
        ledger=mapped.get(label,{})
        rows.append(dict(contact=label,signal=signal,output=r['output'],origin=r['left'],destination=r['right'],
            owner=r['owner'],group=r['group_no'],terminals=r['pins'],form=r['kind'],physical_form=ledger.get('mechanical'),
            available=ledger.get('capacity_ok'),line=pickup.get('service'),role=pickup.get('role'),
            observation=pickup.get('pins'),supply=r['supply'],on_loss=frames[label],
            samples=observed[label],limited=observed[label]>len(frames[label]),
            tests=tags,numbered=bool(r['pins']),source=ledger.get('printed'),verified=False))
    return rows


def review(data,checks):
    exits=[dict(**r['stop_result'],id=r['id'],test_passed=r['passed'],case=r['case'],profile=r['profile'])
           for r in data.get('bench',()) if 'stop_result'in r]
    actual=case_evidence(data,checks)
    base=data.get('failure_coverage',{})
    common=data.get('shared_owners',())
    known={q['part']:q for q in data.get('failure_cases',())}
    gaps=[dict(part=r['part'],signal=r['signal'],outputs=r['outputs'],
               reason='no_witness'if r['part']in base.get('no_witness',())else 'budget')
          for r in common if r['part']not in known]
    events=[]
    for row in known.values():
        for failure in row.get('all_losses',[]):
            events.append(dict(part=row['part'],signal=row['signal'],case=row['case'],at_ms=row['at_ms'],
                               observed_ms=failure['t'],expect=failure['expr'],values=failure['state']))
    effects=[]
    for t in checks:
        if t.get('retired') or t['kind']!='common_source':continue
        x=t['result']
        for k in x.get('experiments',()):
            effects.append(dict(**k,test=t['id'],intent=t['use'],case=x['case'],at_ms=x['at_ms'],
                read_ms=x['check_ms'],baseline=x['original'],source=x['source'],targets=x['targets'],
                reference_passed=x['baseline'],affected_targets=[v for v in x['targets'] if v in k['changed']],
                ref=t['ref'],expected=x['must'],physical_approval=False))
    counts=dict(stops=len(exits),safe=sum(r['deenergized'] is True for r in exits),
        detected_only=sum(r['test_passed'] and r['deenergized'] is False for r in exits),
        retained=sum(r['still_live'] is True or r['still_live']==1 for r in exits),
        reenergized=sum(r['returned_ms']is not None for r in exits),
        by_source=dict(Counter(r['mode']for r in exits if r['deenergized']is False)),
        missing_terminals=len(actual),remaining=len(gaps),exposure=base,
        observations=len(events),distinct_expectations=len({(r['case'],r['expect'])for r in events}),
        distinct_events=len({(r['case'],r['observed_ms'],r['expect'])for r in events}),
        pairs=len(effects),targets_lost=sum(bool(x['lost_commands'])for x in effects))
    return dict(trip_voltage=exits,open_contacts=actual,fault_gaps=gaps,fault_conditions=events,
                failed_pairs=effects,safety_counts=counts)
