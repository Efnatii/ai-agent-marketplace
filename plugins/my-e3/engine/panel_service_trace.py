"""Read-only certificates for actual operating traces, including zero and inverted inputs."""
from collections import Counter, defaultdict
from .common import digest,ensure
from . import formula as F
from .panel_control import body


def transitions(case):
    """Link a scheduled command only to its own movement. Simultaneous readings
    belong to the observed group, not necessarily to a single actuator.
    """
    records=case.get('plant_events',[])
    driven=case.get('events',[])
    response=defaultdict(list)
    feedback=defaultdict(dict)
    hands=defaultdict(set)
    issued=[]
    for item in records:
        t=item['t']
        category=item.get('event')
        if category=='switch':
            response[item['duty'],item['role'],t].append(item)
        elif category=='reading':
            feedback[t].update(item.get('levels',{}))
        elif category=='environment':
            for field in ('close_manual','open_manual'):
                hands[t].update(item.get(field,()))
        elif category=='command':
            issued.append(item)
    counts=Counter((x['duty'],x['role'],x['due']) for x in issued if 'due' in x)
    rows=[]
    for item in issued:
        t=item['t']
        duty=item['duty']
        role=item['role']
        due=item.get('due')
        key=duty,role,due
        manual=duty in hands.get(t,())
        orders=[q for q in driven if q['target']==duty and q['role']==role and q['t']==t]
        source='manual' if manual else 'signal' if len(orders)==1 else 'internal'
        signal=orders[0]['signal'] if source=='signal' else None
        matches=response[key]
        movement=matches[0] if counts[key]==1 and len(matches)==1 else None
        begin=item.get('start',t)
        elapsed=movement['t']-begin if movement else None
        valid=None
        if movement is not None and 'position'in movement and 'to'in item:
            valid=bool(movement['position']==item['to'] and elapsed>=0 and
                       movement.get('duration',elapsed)==elapsed)
        rows.append(dict(case=case['id'],duty=duty,role=role,card=item.get('card'),
                    source=source,signal=signal,at=t,begin=begin,due=due,
                    requested=item.get('to'),position=movement.get('position') if movement else None,
                    time=movement['t'] if movement else None,ms=elapsed,
                    same_time=feedback.get(due,{}) if movement else {},passed=valid,
                    hardware_verified=False))
    return rows


def analyse(original,m,d):
    logic=m['logic']
    active=set(logic)
    generated={q['signal'] for q in m.get('pooled_guards',()) if isinstance(q,dict) and q.get('signal')}
    authored={k for module in original.get('modules',()) for k in module.get('logic',{})}
    if authored:generated=active-authored
    ids=d.get('frame_signals',())
    frames=d.get('frames',())
    lookup={}
    for f in frames:
        flags=bytes.fromhex(f['flags'])
        ensure(len(flags)==len(ids) and max(flags,default=0)<=1 and flags not in lookup,
               'Кадры проводимости противоречат друг другу')
        lookup[flags]=f
    ensure(len(ids)==len(set(ids)),'Повтор сигнала в кадре')
    direct={q['signal']:q for q in d.get('observed_checks',())}
    links={q['signal']:q for q in d.get('transfer_proof',{}).get('rows',())}
    positions={k:[] for k in logic}
    instruments=d.get('instruments',{})
    protocols={x['signal']:x for x in d.get('protocol_checks',())}
    cells={x['signal']:x for x in d.get('cell_proof',())}
    formula={n:body(n,dict(q,expr=q.get('intent',q['expr']))) for n,q in logic.items()
             if 'expr'in q and q.get('behavior','comb')=='comb'}
    timeline=[]
    movement=[]
    checked=0
    mismatches=[]
    states_seen=set()
    control_points=0
    for case in d.get('scenarios',()):
        name=case['id']
        previous=None
        levels={n:False for n in ids}
        times=[]
        columns={n:[] for n in logic}
        encounters=set()
        manual={n:0 for n in logic}
        movement.extend(transitions(case))
        for stamp in case.get('checks',()):
            for n in stamp.get('state',{}):
                if n in manual:manual[n]+=1
        for row in case.get('trace',()):
            t=row['t']
            ensure((previous is None or t>previous) and 0<=t<=case['duration'],
                   'Нарушен порядок событий в опыте '+name)
            previous=t
            ensure(all(flag in (0,1)for flag in row['delta'].values()),'Неопределённое состояние в опыте '+name)
            levels.update({k:bool(v)for k,v in row['delta'].items()})
            mask=bytes(levels[n]for n in ids)
            frame=lookup.get(mask)
            if frame:states_seen.add(frame['seq'])
            point=dict(t=t,seq=frame and frame['seq'],issues=frame and len(frame['faults']))
            times.append(point)
            if frame and not frame['faults']:control_points+=1
            for n in logic:
                columns[n].append(int(levels[n]) if n in levels else None)
            for n,tree in formula.items():
                if n not in levels:continue
                checked+=1
                expected=bool(F.ref(tree,levels))
                if expected!=levels[n]:
                    mismatches.append(dict(case=name,t=t,signal=n,want=expected,got=levels[n]))
                    encounters.add(n)
        timeline.append(dict(case=name,duration=case['duration'],frame_map=times,
                         kind='plant' if 'plant_events'in case else 'inputs',
                         valid=bool(case['observed'] and case['equivalents'] and case['passed'])))
        for n,values in columns.items():
            known=bool(values) and None not in values
            if known:
                changes=[times[i]['t']for i in range(1,len(values)) if values[i]!=values[i-1]]
                seen=sorted(set(values))
                mark=''.join(map(str,values))
                ends=[q['t'] for q in times[1:]]+[case['duration']]
                on=sum((end-q['t'])*v for v,end,q in zip(values,ends,times))
            else:changes=[];seen=[];mark='';on=None
            positions[n].append(dict(case=name,bits=mark,seen=seen,changed=changes,on_ms=on,
                                mentioned=manual[n],consistent=n not in encounters if known and n in formula else None))
    missing=sorted(active-set(ids))
    outputs=[]
    for n,views in positions.items():
        proof=links.get(n,{})
        level=proof.get('kind')
        transfer=proof.get('closed') is True
        if level in ('inline','powered_predicate'):
            transfer=(transfer or level=='inline') and proof.get('uses_proved') is True
        samples=direct.get(n)
        observed=None
        if samples and frames:
            observed=bool(samples['checks']>=len(frames) and samples['failed']==0)
        if n in cells:observed=bool(observed and cells[n]['passed'])
        if n in protocols and frames:
            x=protocols[n]
            observed=bool(x['passed'] and x['frames']==len(frames))
        if n in instruments and frames:
            cfg=instruments[n]
            terms=cfg.get('inputs',())
            observed=bool(cfg.get('method')=='all' and terms and cfg.get('condition_proven') and
                          n in ids and set(terms)<=set(ids) and
                          all(bool(flags[ids.index(n)])==all(flags[ids.index(k)]for k in terms)
                              for flags in lookup))
        if level=='inline':
            observed=None
        observed_values=sorted({v for q in views for v in q['seen']})
        outputs.append(dict(signal=n,generated=n in generated,role=logic[n]['role'],kind=level,
            transfer=transfer,direct=observed,via=proof.get('consumers',[]),
            seen=observed_values,mentions=sum(v['mentioned']for v in views),
            changes=sum(len(u['changed'])for u in views),records=views))
    by={r['signal']:r for r in outputs}
    for row in outputs:
        row['via_checked']=bool(row['via'] and all(by.get(p,{}).get('direct') is True for p in row['via']))
    facts=[q for q in outputs if not q['generated']]
    points=sum(len(row['frame_map'])for row in timeline)
    brief=dict(functions=len(facts),generated=len(outputs)-len(facts),controls=points,
       located=control_points,states=len(frames),observed_states=len(states_seen),
       declared_mentions=sum(bool(x['mentions'])for x in facts),
       static=sum(v['transfer'] for v in facts),direct=sum(v['direct'] is True for v in facts),
       embedded=sum(v['kind']=='inline' and v['via_checked'] for v in facts),
       changed=sum(bool(v['changes']) for v in facts),
       only_zero=sum(v['seen']==[0]for v in facts),only_one=sum(v['seen']==[1] for v in facts),
       boolean_cells=checked,disagreements=len(mismatches),signals_missing=missing,
       motions=len(movement),aligned=sum(q['passed'] is True for q in movement),
       unmatched=sum(q['passed'] is None for q in movement),different=sum(q['passed'] is False for q in movement),
       inputs=sum(q['kind']=='inputs'for q in timeline),coupled=sum(q['kind']=='plant'for q in timeline),
       model_only=True,execution_verified=False)
    brief['trace_complete']=bool(points and not missing and points==control_points and
        all(q['valid']for q in timeline) and not mismatches and not brief['different'])
    return dict(summary=brief,timeline=timeline,functions=outputs,movements=movement,
                disagreements=mismatches[:30],receipt=digest([timeline,outputs,movement,mismatches]))
