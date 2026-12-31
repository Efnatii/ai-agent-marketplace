"""Separate state justification, held output, reset and restoration of supply."""
from collections import Counter,defaultdict


def cycles(episode):
    """Use physical SET/RESET observations recorded by the independent coil replay."""
    out=[]
    active=None
    for t,frame,power,start,cancel,edge,expected,recorded,count,reason in episode['changes']:
        if active is not None and not recorded:
            active.update(end=t,reset_frame=frame,reason=reason,reset=bool(power and cancel),
                          duration_ms=t-active['start'])
            if active['removed'] is not None and not active['interrupted']:
                active['held_ms']=t-active['removed']
            active=None
        if recorded and active is None:
            active=dict(start=t,start_frame=frame,pickup=bool(start and power and not cancel),
                        removed=None,remove_frame=None,held_ms=None,reset=None,reset_frame=None,
                        duration_ms=None,end=None,reason=None,interrupted=False)
            out.append(active)
        if active is not None:
            if active['removed'] is not None and start:
                if not active['interrupted']:active['held_ms']=t-active['removed']
                active['interrupted']=True
            if (not start and not cancel and power and active['removed'] is None):
                active.update(removed=t,remove_frame=frame)
    return out


def evaluate_cycle(q,data):
    name=q['output']
    cases=set(q['cases'])
    measured=[]
    missing=set(cases)
    minimum=q.get('hold_ms',1)
    for episode in data.get('memory_episodes',[]):
        key=episode['case']
        if name!=episode['signal'] or key not in cases or episode['group']!='scenario':continue
        periods=cycles(episode)
        for r in periods:
            ok=None
            if episode['failed']:ok=False
            elif r['pickup'] and r['held_ms'] is not None and not r['interrupted']:
                ok=bool(r['held_ms']>=minimum and r['reset']) if r['reason'] not in ('loss',None) else None
            measured.append(dict(case=key,passed=ok,**r))
        if periods:missing.discard(key)
    uncertain=sorted(row['id'] for row in data.get('scenarios',[]) if row['id']in cases and
                     (row.get('uncertain') or not row.get('equivalents',True)))
    passed=False if any(r['passed'] is False for r in measured) else (
        None if missing or uncertain or not measured or any(r['passed'] is None for r in measured) else True)
    return passed,dict(output=name,minimum=minimum,missing=sorted(missing),uncertain=uncertain,cycles=measured,
            physical_approval=False,scope='Путь SET, снятие SET, удержание и RESET в одной истории. Вход не равен выходу.')


def power_events(episodes,recovery):
    """Distinguish a cold start from an interruption and retain a sample at restoration."""
    initial=Counter()
    outcomes=Counter()
    rows=[]
    for ep in episodes:
        prev=None
        point=None
        events=ep.get('changes',[])
        if events and events[0][0]==0:
            first=events[0]
            key='on' if first[2] else 'off'
            initial[key]+=1
            if first[7]:initial['high']+=1
        else:initial['unknown']+=1
        for change in events:
            t,frame,power,start,cancel,edge,expected,recorded,count,reason=change
            if prev is not None and prev[2] and not power:
                point=dict(case=ep['case'],off=t,was_on=bool(prev[7]),dropped=not bool(recorded),
                         returned_at=None,outcome='no_return',failure=bool(ep.get('failed')),
                         power_reset_known=False,observed_reset=None,ready_known=False)
                rows.append(point)
            elif point is not None and power:
                card=recovery.get((ep['case'],point['off'],t),{})
                outcome=('reappeared' if recorded and not start else 'started' if recorded else
                         'inhibited' if cancel else 'low')
                point.update(returned_at=t,interval_ms=t-point['off'],new_set=bool(start),
                         cancelled=bool(cancel),after=bool(recorded),edge=bool(edge),
                         outcome=outcome,reset_min_ms=card.get('reset_min_ms'),
                         reset_interval_ok=card.get('reset_interval_ok'),ready_interval_ok=card.get('ready_interval_ok'))
                point=None
            prev=change
    for p in rows:outcomes[p['outcome']]+=1
    return dict(initial=dict(initial),outcomes=dict(outcomes),returns=rows,physical_approval=False)


def observed_pairs(model,data):
    if not data.get('memory_evidence'):return {}
    from .panel_links import frames
    names,values=frames(model,data)
    col={k:i for i,k in enumerate(names)}
    by_seq={x['seq']:x for x in values}
    outputs=sorted(model['logic'])
    primary={col[k] for k in model['inputs']}
    states={x['signal'] for x in data['memory_evidence']}
    evidence={}
    for q in data['memory_evidence']:
        key=q['signal']
        ref=q.get('witness') or []
        if len(ref)!=2 or not all(i in by_seq for i in ref):continue
        samples=[by_seq[n] for n in ref]
        a,b=[bytes.fromhex(m['flags']) for m in samples]
        if a[col[key]]==b[col[key]] or any(a[n]!=b[n] for n in primary):continue
        different=[k for k in outputs if a[col[k]]!=b[col[k]]]
        evidence[key]=dict(first=dict(case=samples[0]['scenario'],t=samples[0]['t'],high=a[col[key]]),
             second=dict(case=samples[1]['scenario'],t=samples[1]['t'],high=b[col[key]]),
             comparing=len(primary),other=sorted((set(different)&states)-{key}),
             changed=[s for s in different if s not in states],required=False)
    return evidence


def analyse(model,data):
    sampled=observed_pairs(model,data)
    pairs={x['id']:x for x in data.get('history_groups',())}
    paths={x['signal']:x for x in data.get('memory_paths',())}
    columns={x['signal']:x for x in data.get('history_columns',())}
    events=defaultdict(list)
    for e in data.get('timer_port_events',()):
        if e['kind'] in ('power_reset','ready','rearm'):events[e['signal']].append(e)
    track=defaultdict(list)
    for x in data.get('memory_episodes',()):
        if x['group']!='scenario':continue
        track[x['signal']].append(x)
    recover=defaultdict(dict)
    for r in data.get('timer_recovery',()):
        recover[r['signal']][r['case'],r['off'],r['restored']]=r
    results=[]
    for row in data.get('memory_rationale',()):
        signal=row['signal']
        c=columns.get(signal,{})
        pair=pairs.get(c.get('first'))
        alone=bool(pair and pair['different']==[signal])
        downstream=sorted(set(pair.get('all_outputs',pair['outputs']))-{signal}) if alone else []
        local=c.get('affected',[])
        related=sorted({x['target'] for x in local})
        # A local witness is not a globally isolated cell if other stored bits differ.
        if local:pair=min(local,key=lambda p:(len(p['different']),p['target']))
        history=next((x for x in data.get('memory_demand',()) if x['signal']==signal),None)
        rule=model['logic'][signal]
        heard=events[signal]
        episodes=track[signal]
        examples={}
        count=Counter()
        for x in episodes:
            for cycle in cycles(x):
                mode=cycle['reason'] or 'open'
                count[mode]+=1
                examples.setdefault(mode,dict(case=x['case'],**cycle))
        energy=power_events(episodes,recover[signal])
        why=('external_contrast' if downstream else 'local_contrast' if local else 'self_contrast' if alone else
             'sole_dependency' if row['passed'] else 'multiple' if pair else 'missing')
        results.append(dict(signal=signal,kind=rule.get('behavior'),supply=rule.get('supply'),
            set=rule['expr'],guard=rule.get('required'),reset=rule.get('reset'),
            release_ms=rule.get('release_ms',rule.get('delay_ms')),reason=why,role=c.get('role'),
            unique=alone,consequences=sorted(set(downstream+related)),contrast=pair,equivalent_inputs=bool(pair),
            related=local,singleton_targets=downstream,storage_at_power=energy,
            observed_pair=sampled.get(signal),
            intrinsic_required=history.get('passed') if history else None,
            controls=row['possible_dependents'],exclusive_targets=row['only_state_for'],
            path_consistent=paths.get(signal,{}).get('passed'),episodes=len(episodes),
            outcomes=dict(count),examples=examples,initial='observed' if energy['initial'] else 'unknown',
            timer_events=[{k:x.get(k) for k in ('case','time','kind','minimum','observed','consequence','article')} for x in heard],
            power_pending=sorted({x['case'] for x in heard if x['kind']=='power_reset'}|
                                 {x['case'] for x in energy['returns']}),
            return_pending=sorted({x['case'] for x in heard if x['kind'] in ('ready','rearm')}),
            physical_approval=False,removal_proved=False))
    return results


def restorations(data):
    """A low supply interval, readiness at the next request, and the reset are distinct facts."""
    runs=defaultdict(list)
    for r in data.get('timer_inputs',()):
        runs[(r['signal'],r['case'])].append(r)
    devices={x['signal']:x.get('device') or {} for x in data.get('cell_plan',())}
    rails={x.get('supply') for x in data.get('cell_plan',()) if x.get('device')}
    output=[]
    for case in data.get('scenarios',()):
        byrail=defaultdict(list)
        lows={}
        for moment in case['trace']:
            t=moment['t']
            for rail,v in moment['delta'].items():
                if rail not in rails:continue
                if not v:lows[rail]=t
                elif rail in lows:byrail[rail].append((lows.pop(rail),t))
        for cell in data.get('cell_plan',()):
            key=cell['signal'];rail=cell.get('supply')
            if not rail or not devices[key]:continue
            profile=devices[key].get('interface') or {}
            minimum=profile.get('power_off_ms')
            ready_ms=profile.get('ready_ms')
            for a,t in byrail.get(rail,()):
                initial=a==0 and not any(m['t']<=a and m['delta'].get(rail) for m in case['trace'])
                loss=next((x['t']for x in case['trace'] if x['t']>t and x['delta'].get(rail)==0),None)
                attempt=next((x['begin']for x in runs[key,case['id']]if x['begin']>=t
                              and (loss is None or x['begin']<loss)),None)
                gap=t-a
                reset_interval_ok=gap>=minimum if minimum is not None and not initial else None
                ready=attempt-t if attempt is not None else None
                output.append(dict(signal=key,case=case['id'],off=a,restored=t,supply=rail,
                     observed_ms=gap,initial=initial,reset_min_ms=minimum,reset_interval_ok=reset_interval_ok,
                     profile_declared=bool(profile.get('declared')),actual_reset=None,
                     next_set=attempt,available_ms=ready,ready_ms=ready_ms,
                     ready_interval_ok=ready>=ready_ms if ready is not None and ready_ms is not None else None,
                     article=devices[key].get('article'),physical_approval=False,
                     uncertain=bool(case.get('uncertain') or not case.get('equivalents',True))))
    return output
