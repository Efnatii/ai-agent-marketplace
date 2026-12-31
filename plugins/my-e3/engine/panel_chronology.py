"""Trace external requests, outputs, coincidences and exposure to timer variation.

Time ratings name the selected candidate, not an accepted requirement.
A level already present at the command does not prove a response.
"""
from bisect import bisect_left,bisect_right
from collections import defaultdict, Counter
from . import formula as F
from .panel_windows import _edges

SENSE={
    'close':('closed',1,'make_ms'),'open':('open',1,'open_ms'),
    'fast':('fast_closed',1,'make_ms'),'shunt':('open',1,'open_ms'),
    'select_I':('position_I',1,'make_ms'),'select_II':('position_II',1,'make_ms'),
    'select_Z':('position_Z',1,'open_ms'),'main':('main_open',0,'make_ms'),
    'reserve':('reserve_open',0,'make_ms'),'normal':('work_separated',0,'make_ms'),
    'cold':('cold_separated',0,'make_ms'),
}
RELEASE={'fast':('fast_open',1,'open_ms'),'main':('main_open',1,'open_ms'),
         'reserve':('reserve_open',1,'open_ms'),'normal':('work_separated',1,'open_ms'),
         'cold':('cold_separated',1,'open_ms')}


def _sensors(model):
    lookup=defaultdict(list)
    for k,item in model.get('inputs',{}).items():
        if item.get('sensing') and item.get('observe'):
            lookup[item['sensing'],item['observe']].append(k)
    return lookup


def _pairs(model,actions):
    choices=_sensors(model)
    cards=model.get('resources',{})
    replies={}
    for code,d in cards.items():
        if d.get('category')=='switch_response':
            cfg=d.get('require',{})
            replies[cfg.get('duty'),cfg.get('kind')]=code
    for a in actions:
        sender,target,kind=a['sender'],a['receiver'],a['role']
        duty=model.get('duties',{}).get(target,{})
        card=duty.get('drive_resource') if kind in ('open','close') else replies.get(
             (target,'transfer' if kind in ('select_I','select_Z','select_II') else kind))
        device=cards.get(card,{})
        for command,sensor in ((1,SENSE),(0,RELEASE)):
            if not command and kind not in sensor:continue
            aspect,goal,parameter=sensor.get(kind,(None,None,None))
            inputs=sorted(choices.get((target,aspect),()))
            for signal in inputs or [None]:
                yield dict(source=sender,target=target,role=kind,command=command,
                           sink=signal,aspect=aspect,expected=goal,alternatives=len(inputs),
                           supply=model['inputs'][signal].get('feedback_supply') if signal else None,
                           resource=card,rating_ms=device.get('limits',{}).get(parameter),
                           upper_exclusive_ms=device.get('motion_basis',{}).get('make_lt_ms' if parameter=='make_ms' else 'open_lt_ms') if parameter else None,
                           verified_card=bool(device.get('verified')),observations=[])


def relationships(model,data):
    groups=list(_pairs(model,data.get('actions',())))
    byout=defaultdict(list)
    for g in groups:byout[g['source'],g['command']].append(g)
    watch={n for g in groups for n in (g['source'],g['sink'],g['supply']) if n}
    for case in data.get('scenarios',()):
        timeline=defaultdict(list)
        for t in case['trace']:
            for n in watch&t['delta'].keys():timeline[n].append((t['t'],int(t['delta'][n])))
        def value(key,t):
            seq=timeline[key]
            i=bisect_right(seq,(t,2))
            return seq[i-1][1] if i else 0
        for (src,wanted),entries in byout.items():
            commands=timeline[src]
            for i,(start,level) in enumerate(commands):
                if not start or level!=wanted:continue
                end=commands[i+1][0] if i+1<len(commands) else None
                following=commands[i+2][0] if i+2<len(commands) else None
                for out in entries:
                    sink=out['sink']
                    goal=out['expected']
                    receipt=None
                    valid=None
                    if not sink:status='no_signal'
                    elif value(sink,start)==goal:
                        exactly=(start,goal) in timeline[sink]
                        status='same_instant' if exactly else 'preexisting'
                    else:
                        events=timeline[sink]
                        j=bisect_right(events,(start,2))
                        if j>=len(events) or following is not None and events[j][0]>=following:
                            status='not_seen'
                        else:
                            receipt,actual=events[j]
                            valid=not out['supply'] or value(out['supply'],receipt)==1
                            status='unpowered' if not valid else (
                                'after_release' if end is not None and receipt>=end else 'during')
                            if actual!=goal:status='wrong_direction'
                    ms=receipt-start if receipt is not None else None
                    generated='plant_events' in case and bool(model.get('inputs',{}).get(sink,{}).get('observe'))
                    out['observations'].append(dict(case=case['id'],start=start,end=end,receipt=receipt,
                        basis='computed' if generated else 'external',
                        elapsed_ms=ms,status=status,feedback_power=valid,
                        difference_ms=round(ms-out['rating_ms'],6) if ms is not None and out['rating_ms'] is not None else None,
                        uncertain=bool(case.get('uncertain') or not case.get('equivalents',True))))
    for g in groups:
        rows=g['observations']
        observed=[r['elapsed_ms']for r in rows if r['status'] in ('during','after_release')and not r['uncertain']]
        g.update(low_ms=min(observed,default=None),high_ms=max(observed,default=None),
                 sample_count=len(observed),totals=dict(Counter(x['status']for x in rows)),physical_approval=False,
                 proof='separate_origins',deadline_ms=None,origins=dict(Counter(x['basis'] for x in rows)))
        g['bands']={}
        for key in ('computed','external'):
            values=[r['elapsed_ms']for r in rows if r['basis']==key and r['status'] in
                    ('during','after_release')and not r['uncertain']]
            g['bands'][key]=dict(count=len(values),low=min(values,default=None),high=max(values,default=None))
    return groups


def discrepancies(model,data):
    """Deduplicate by logical check and keep the two tested conditions and their full traces."""
    results={}
    commanded={(r['case'],r['signal']):[] for r in data.get('sample_intervals',())}
    for row in data.get('sample_intervals',()):
        commanded[row['case'],row['signal']].append(row)
    for link in data.get('timing_couplings',()):
        src,dest=link['source'],link['sink']
        for setting in link.get('trials',[]):
            for trial in setting.get('samples',()):
                for v in trial.get('missed',()):
                    t,expr,case=v['t'],v['expr'],trial['case']
                    key=(case,t,expr,src,dest)
                    if key not in results:
                        names=sorted(F.names(F.parse(expr)))
                        anchors=[]
                        for n in names:
                            for q in commanded.get((case,n),[]):
                                if q['kind'] in ('rise','fall') and t in (q['start'],q['end']):
                                    anchors.append(dict(signal=n,start_exclusive=q['start'],end_inclusive=q['end'],
                                                        single_tick=q['end']-q['start']==1))
                        results[key]=dict(case=case,t=t,expr=expr,signals=names,anchors=anchors,source=src,sink=dest,
                            scenario_refs=model.get('scenarios',{}).get(case,{}).get('refs',[]),
                            upstream_min_ms=link.get('minimum'),profiles=[],accepted=False,
                            scope='Контрольная точка опыта. Сама по себе не задаёт паспортный предел.')
                    z=results[key]
                    if any(w['basis']==setting['basis']for w in z['profiles']):continue
                    changes=[dict(t=r['t'],delta={k:value for k,value in r['delta'].items() if k in z['signals']})
                             for r in trial.get('transitions',()) if r['delta'].keys()&v['state'].keys()]
                    z['profiles'].append(dict(basis=setting['basis'],producer_ms=trial['producer_ms'],
                          receiver_ms=trial['receiver_ms'],reserve_ms=trial['reserve_ms'],received=trial['responded'],
                          observed=v['state'],changes=changes))
    return list(results.values())


def snapshots(data):
    """Preserve the failed point. A neighbouring interval is diagnostic only."""
    from .panel_events import evaluated
    ordered=defaultdict(list)
    for check in data.get('contract_results',()):
        if check.get('kind')!='relative_order' or check.get('retired'):continue
        for record in check['result'].get('rows',()):
            ordered[record['case']].append(dict(record,id=check['id'],ref=check['ref']))
    out=[]
    for run in data.get('scenarios',()):
        for item in run.get('checks',()):
            if item.get('passed') is not False:continue
            rule=F.parse(item['expr'])
            t=item['t']
            ticks,values=evaluated(run,[rule])
            valid=[dict(begin=stamp,until=ticks[i+1] if i+1<len(ticks) else None)
                   for i,stamp in enumerate(ticks) if values[i][0]]
            prev=next((x for x in reversed(valid) if x['until'] is not None and x['until']<=t),None)
            nxt=next((x for x in valid if x['begin']>t),None)
            out.append(dict(case=run['id'],t=t,expr=item['expr'],signals=sorted(F.names(rule)),
                 observed=item['state'],before=prev,after=nxt,elapsed_after_end=t-prev['until'] if prev else None,
                 wait_until_start=nxt['begin']-t if nxt else None,
                 refs=run.get('refs',[]),additional=ordered[run['id']],passed=False,accepted=False))
    return out


def adjudication(it,data):
    """Keep proposals apart from effective registry entries, regardless of simulations."""
    rows=data.get('contract_results',[])
    controls={x['id']:x for x in it.get('contracts',[])}
    active=defaultdict(list)
    contrasts=defaultdict(list)
    for v in rows:
        if v['retired']:continue
        k=v['ref']
        if v['use']=='condition' or v['kind']=='ownership' or controls.get(v['id'],{}).get('decision'):
            active[k].append(v)
        elif v['kind'] in ('event_order','future_conflict','pulse_order'):contrasts[k].append(v)
    output=[]
    deviated={q['case'] for q in data.get('corner_disagreements',())}
    exposed={t['case'] for q in data.get('timing_couplings',())for z in q.get('trials',())for t in z.get('samples',())}
    for item in it.get('decisions',()):
        ref=item['target']
        constraints=[q for q in active[ref] if controls.get(q['id'],{}).get('decision') in (None,item['id'])]
        contrasts0=contrasts[ref]
        tied=set()
        actual=[]
        for c in constraints:
            test=controls.get(c['id'],{})
            keys=sorted(set(test.get('cases',[]))|({test['case']}if test.get('case')else set()))
            tied.update(keys)
            actual.append(dict(id=c['id'],passed=c['passed'],use=c['use'],cases=keys,
                          decision=test.get('decision'),explicit=test.get('decision')==item['id']))
        comparisons=[]
        for t in contrasts0:
            obs=t['result']
            comparisons.append(dict(id=t['id'],kind=t['kind'],passed=t['passed'],fit=obs.get('fit'),
                 failed_first=[a['first'] for a in obs.get('orders',[]) if a.get('passed') is False and 'first'in a],
                 impossible=obs.get('fit')=='unsat',gap=obs.get('shift_ms'),strict_minimum=obs.get('min_exclusive_ms')))
        same=[x['id'] for x in it.get('decisions',()) if x.get('id')!=item['id'] and
              all(item.get(k) and item.get(k)==x.get(k) for k in ('text','edition','locator','scope'))]
        output.append(dict(id=item['id'],ref=ref,state=item['state'],text=item['text'],locator=item.get('locator'),
                    same_response=sorted(same),explicit_tests=[v['id'] for v in actual if v['explicit']],
                    order_and_spread=False if tied&deviated or any(q['passed'] is False for q in actual) else (
                       True if tied and tied<=exposed and all(q['passed'] is True for q in actual) else None),
                    edition=item.get('edition'),scope=item['scope'],effective=item['state']=='accepted',
                    formal_probes=actual,comparisons=comparisons,scenarios=sorted(tied),
                    checked_corners=sorted(tied&exposed),other_experiments=sorted(tied-exposed),
                    corner_mismatches=sorted(tied&deviated),physical_approval=False))
    return output


def enrich(it,model,data):
    from .panel_lifecycle import analyse,restorations
    data['missed_snapshots']=snapshots(data)
    data['actuation_links']=relationships(model,data)
    data['corner_disagreements']=discrepancies(model,data)
    data['command_rulings']=adjudication(it,data)
    data['timer_recovery']=restorations(data)
    data['memory_lifecycle']=analyse(model,data)
    data['arbitration_cases']=[dict(test=t['id'],ref=t['ref'],**r)
        for t in data.get('contract_results',[]) if t['kind']=='ownership' and not t.get('retired')
        for r in t['result'].get('rows',[])]
    from .panel_request_path import attach
    attach(it,model,data)
