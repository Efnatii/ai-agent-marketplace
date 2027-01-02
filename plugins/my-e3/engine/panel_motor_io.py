"""Assign an actuator's real command terminals as independent loads.

A drive with a shared control common is not a consumer of the command
relay's supply. P1/P2 feed the actuator. Only isolated contact throws can
reach its other terminals. One changeover gives OPEN priority over CLOSE
at steady state. Break-before-make, bounce and welding are separate risks.
"""
from collections import Counter,defaultdict
from itertools import product

from .common import digest,ensure
from .panel_technology import devices
from .panel_rules import VOLTAGES


def demand(m,pack):
    """Emit terminal demands *before* optimising coils, groups and rails."""
    from .panel_loop import drives
    ports=[]
    owners=[]
    for duty,unit in drives(m).items():
        card=m['resources'][unit['card']]
        profile=next((x for x in devices().get('motor_interfaces',())
                      if card.get('article') in x['articles'] and x['class']==card['category']
                      and unit['kind']==x['command']),None)
        if not profile:
            owners.append(dict(duty=duty,article=card.get('article'),mapped=False,reason='missing_profile'))
            continue
        feed=unit['feed']
        power=pack['supply_map'].get(feed,{})
        if (not power.get('found') or len(power.get('pair',[]))!=2 or
            not power.get('domain','').startswith('AC') or
            not profile['min_v']<=VOLTAGES[power['domain']]<=profile['max_v']):
            owners.append(dict(duty=duty,article=card['article'],mapped=False,reason='supply_unproved'))
            continue
        observed=defaultdict(list)
        for k,r in m.get('inputs',{}).items():
            if r.get('sensing')==duty and r.get('observe') in ('closed','open','full_gap'):
                observed[r['observe']].append(k)
        signals={k:v[0]for k,v in observed.items()if len(v)==1}
        commands=unit['commands']
        a,z=commands['close'],commands['open']
        ensure(a!=z and profile['coupling']=='isolated_shared_common',
               'Несовместимый принцип передачи команды')
        pins=profile['pins']
        key='PORT.'+duty+'.'
        common=key+pins['common']
        close=key+pins['close']
        opened=key+pins['open']
        ready=key+'PERMIT'
        root=key+'SELECT'
        ids=[]
        for role,drive,start,end,kind,arm in (
                ('open',z,common,opened,'no',root),
                ('permit',z,common,ready,'nc',root),
                ('close',a,ready,close,'no',None)):
            address=key+role
            ids.append(address)
            ports.append(dict(id=address,supply='DRY',left=start,right=end,drive=drive,
                output=a if role!='open' else z,branch='PORT',kind=kind,host=duty,terminal=role,
                **({'pair':arm}if arm else {})))
        owners.append(dict(duty=duty,article=card['article'],mapped=True,commands=dict(close=a,open=z),
            common=common,close=close,open=opened,ids=ids,feed=feed,release_feed=unit['release_feed'],
            feedback=signals,
            power=dict(zip(pins['power'],power['pair'])),pins=pins,refs=unit['refs'],
            minimum_ms=max(card['limits'].get('min_ms',0),profile['strict_min_ms']),
            source=profile['manual'],manual=profile['sha256'],verified=False,
            switches=dict(current_ma=profile['control_current_ma'],voltage_v=profile['control_voltage_v'])))
    if owners:
        pack['motor_demands']=owners
        pack['motor_contacts']=ports


def path(row,legs,close,opened,*,weld=None,broken=None,additional=None):
    """Reachability from the *actuator* common in the emitted arm graph."""
    signals={row['commands']['close']:close,row['commands']['open']:opened}
    if additional:
        ensure(not set(signals).intersection(additional),'Подмена сигнала исполнительной цепи')
        signals.update(additional)
    possible={row['common']}
    for _ in range(len(legs)):
        n=len(possible)
        for leg in legs:
            if leg['id']==broken:continue
            if (signals[leg['drive']]!=(leg['kind']=='no')) and leg['id']!=weld:continue
            if {leg['left'],leg['right']}&possible:possible.update((leg['left'],leg['right']))
        if len(possible)==n:break
    return row['close'] in possible,row['open'] in possible


def bind(pack,*,nominal=False):
    lookup={r['id']:r for r in pack['motor_contacts']}
    ensure(len(lookup)==len(pack['motor_contacts']) and
           not set(lookup).intersection(v.get('id')for v in pack['wire_contacts']),
           'Повтор адреса выходного контакта')
    bodies={r['id']:r for r in pack['bodies']}
    groups=set()
    used={(n['owner'],n['group_no']) for n in pack['wire_contacts']}
    outputs=[]
    for host in pack['motor_demands']:
        if not host['mapped']:
            outputs.append(dict(host,verified=False))
            continue
        legs=[lookup[k]for k in host['ids']]
        op,guard,go=legs
        ensure({q['host']for q in legs}=={host['duty']} and
               all(q['supply']=='DRY' and q['branch']=='PORT' for q in legs),
               'Смешение командной пары и питания')
        ensure(op['left']==guard['left']==host['common'] and op['right']==host['open'] and
               guard['right']==go['left'] and go['right']==host['close'] and
               op['owner']==guard['owner']!=go['owner'] and op['group_no']==guard['group_no'],
               'Общий контакт не принадлежит одной перекидной группе')
        ensure(not {a for q in legs for a in (q['left'],q['right'])}&set(host['power'].values()),
               'Подача напряжения питания на сухую пару')
        for q in (op,go):
            pole=(q['owner'],q['group_no'])
            ensure(pole not in used|groups,'Полюс занят')
            groups.add(pole)
        routed=all(len(q.get('pins',[]))==2 for q in legs)
        stages={}
        for q in legs:
            device=bodies[q['owner']]
            ensure(device['driver']==q['drive'] and q['mechanical']==q['kind'],
                   'Неверный привод или направление контакта')
            if routed:
                index=1 if q['kind']=='nc' else 2
                slot=device['groups'][q['group_no']-1]
                ensure(q['pins']==[slot[0],slot[index]] and slot[index],
                       'Назначенные выводы не совпадают с гнездом')
            stages[q['terminal']]=dict(arm=q['id'],owner=q['owner'],kind=q['kind'],
                poles=q['pins'],article=device['article'],make=device['make'],release=device['release'])
        matrix=[]
        for on,off in product((False,True),repeat=2):
            c,o=path(host,legs,on,off)
            ensure((c,o)==(on and not off,off),'Путь команды не соблюдает приоритет отключения')
            matrix.append(dict(close=on,open=off,to_close=c,to_open=o))
        abnormal=[]
        for failure in (() if nominal else ('weld','broken')):
            for q in legs:
                bad=[]
                for mode in matrix:
                    c,o=path(host,legs,mode['close'],mode['open'],**{failure:q['id']})
                    if (c,o)!=(mode['to_close'],mode['to_open']):
                        bad.append(dict(mode=mode,close=c,open=o,overlap=bool(c and o)))
                abnormal.append(dict(failure=failure,arm=q['id'],changes=bad,
                                     double=any(q['overlap'] for q in bad)))
        outputs.append(dict(host,routed=routed,contacts=stages,tests=matrix,faults=abnormal,
             proof=digest([legs,matrix]),approval=False,
             pending=['control_voltage','control_current','minimum_load','open_transition',
                      *([] if nominal else ['weld']),'interrupt_rating','supply_continuity','mechanical_result']))
    pack['motor_interfaces']=outputs
    return outputs


def movement(trace,signal,feed,device,horizon,first):
    """Relay motion follows excitation. Opening the coil cancels pickup."""
    from .panel_latch_trial import series
    level=power=False
    history=[]
    for evt in trace:
        ch=evt['delta']
        if feed not in ch and signal not in ch:continue
        level=ch.get(signal,level)
        power=ch.get(feed,power)
        history.append([evt['t'],0,power,level,not level,False])
    return series({},history,device['make'],device['release'],horizon,contact_first=first)


def observe(row,run,first,jam=None):
    """Project auxiliary motion onto command terminals, including dropout.

    This observer cannot feed an observed contact back into the plant.
    An open-ended event is censored at the end of the record.
    """
    steps=defaultdict(list)
    horizon=run['duration']
    keys=tuple(row['commands'].values())
    for item in run['trace']:
        critical={k:v for k,v in item['delta'].items()if k in keys+(row['feed'],)}
        if critical:steps[item['t']].append(critical)
    ties=0
    for role,rail in (('open',row['release_feed']),('close',row['feed'])):
        motion=movement(run['trace'],row['commands'][role],rail,row['contacts'][role],horizon,first)
        ties+=motion['ties']
        for t,level in motion['position']:
            if not jam or jam[0]!=role or t<jam[1]:steps[t].append({('arm',role):level})
        if jam and jam[0]==role:steps[jam[1]].append({('arm',role):jam[2]})
    flags=defaultdict(bool)
    state=defaultdict(bool)
    start={}
    live={}
    traces=[]
    blocked=[]
    for at in sorted(steps):
        for change in steps[at]:state.update(change)
        if state[row['commands']['open']] and 'close'in live:live['close'].setdefault('cancel_at',at)
        for kind in ('open','close'):
            flags[kind]=state[('arm',kind)]
            level=bool(flags[kind]) if kind=='open' else bool(flags[kind] and not flags['open'])
            effective=level and bool(state[row['feed']])
            if effective and kind not in start:
                wanted=state[row['commands'][kind]]
                if kind=='close' and (not wanted or state[row['commands']['open']]):
                    blocked.append(dict(t=at,command=bool(wanted),opening=bool(state[row['commands']['open']])))
                start[kind]=at
                live[kind]=dict(role=kind,begin=at)
            elif not effective and kind in start:
                width=at-start.pop(kind)
                obj=live.pop(kind)
                obj.update(end=at,ms=round(width,6),short=width<=row['minimum_ms'],
                           power=bool(state[row['feed']]),interrupt=bool(kind=='close' and ('cancel_at'in obj or state[row['commands']['open']])))
                traces.append(obj)
    for k,item in live.items():
        traces.append(dict(item,end=None,observed_ms=horizon-item['begin']))
    return dict(pulses=traces,unexpected=blocked,ties=ties)


def experiment(pack,case,at,part,scope,fault):
    """Jam a real output pole. Never inject an artificial logic event.

    The common pole has one position, including when requested by the
    address of just its NC throw. The upstream intent does not move.
    """
    if scope not in ('device','group'):return
    arm=next((x for x in pack['motor_contacts']
              if x['owner' if scope=='device' else 'id']==part),None)
    if not arm:return
    ensure(fault in ('hold','active','inactive') and (fault!='hold' or at>0),
           'Проверьте вид отказа и момент фиксации')
    host=next(r for r in pack['motor_interfaces']if r['duty']==arm['host'])
    key=arm['owner']
    pole=[x for x in pack['motor_contacts']if x['owner']==key and
          (scope=='device' or x['group_no']==arm['group_no'])]
    ensure(all(x['host']==host['duty']and x['drive']==arm['drive']for x in pole) and
           not any(x['owner']==key for x in pack['wire_contacts']),
           'Нужно совместное испытание командной и вспомогательной группы')
    run=next((c for c in pack['scenarios']if c['id']==case),None)
    ensure(run and 0<=at<=run['duration'],'Воздействие за пределами исходной трассы')
    role='close' if arm['terminal']=='close' else 'open'
    device=host['contacts'][role]
    ensure(all(x['make'] and x['release'] for x in host['contacts'].values()),
           'Не заданы времена движения контактов')
    history=movement(run['trace'],arm['drive'],host['feed' if role=='close'else'release_feed'],
                     device,run['duration'],True)
    level=next((bool(x)for t,x in reversed(history['position']) if t<at),False) if fault=='hold' else fault=='active'
    baseline=observe(host,run,True)
    altered=observe(host,run,True,(role,at,level))
    labels={k:host[k]for k in ('open','close')}
    def levels(test,t):
        return {labels[k]:int(any(x['role']==k and x['begin']<=t and
             (x['end'] is None or t<x['end']) for x in test['pulses']))for k in labels}
    times={t for test in (baseline,altered)for p in test['pulses']
             for t in (p['begin'],p['end'])if t is not None and t>=at}
    rows=[]
    different=set()
    for t in sorted(times|{at}):
        a,b=levels(baseline,t),levels(altered,t)
        delta={k:[a[k],b[k]]for k in a if a[k]!=b[k]}
        if not rows or rows[-1]['changes']!=delta:rows.append(dict(t=t,changes=delta))
        different.update(delta)
    return dict(case=case,at_ms=at,scope=scope,part=part,mechanism=key,fault=fault,
        affected_contacts=[p['id']for p in pole],follower_contacts=[],held_active=level,
        baseline=run['passed'],changed=sorted(different),first=next((r for r in rows if r['changes']),None),
        baseline_failed=sorted({x['expr'] for x in run.get('checks',()) if not x['passed']}),
        failed=[],failures=0,changed_expectations=0,matched_intent=None,samples=rows,observed_outputs=2,
        signals=list(labels.values()),diagnostic=True,approved=False,point='actuator_terminals',
        scope_note='Сравнение на командных выводах при штатном питании по трассе. '
                   'Реакция привода и механическая обратная связь здесь не моделируются.',
        refs=host['refs'])


def context(unit,case,at):
    """State at issue. A logical OPEN indication is not proof of four gaps."""
    signals=unit.get('feedback',{})
    state={}
    for entry in case['trace']:
        if entry['t']>at:break
        state.update(entry['delta'])
    levels={k:bool(state.get(v)) for k,v in signals.items()}
    active=levels.get('closed')
    off=levels.get('open')
    gap=levels.get('full_gap')
    if active and (off or gap):return 'contradiction'
    if active:return 'closed'
    if off and gap:return 'reported_open'
    if off:return 'gap_unknown'
    return 'unknown'


def match(row,case,expected,measured):
    """Use event identity instead of comparing totals.

    An unfinished action is an observation interval, not a failed pickup.
    Cancellation, loss of energy and a genuinely short pulse remain distinct.
    """
    pairs=[]
    for role,signal in row['commands'].items():
        wanted=expected[signal]
        actual=[p for p in measured['pulses'] if p['role']==role]
        pickup=row['contacts'][role]['make']
        seen=set()
        for start,end in wanted:
            candidates=[(idx,z) for idx,z in enumerate(actual)
                        if start<=z['begin'] and (end is None or z['begin']<=end)]
            sample=dict(case=case['id'],signal=signal,role=role,start=start,end=end,
                        count=len(candidates),expected=pickup,observations=[])
            if not candidates:
                if end is None and case['duration']-start<=pickup:result='horizon'
                elif end is not None and end-start<pickup:result='short_input'
                else:result='not_picked'
            elif len(candidates)>1:result='multiple'
            else:
                index,z=candidates[0]
                seen.add(index)
                sample['observations']=[z]
                if z['end'] is None:
                    result='held_at_end' if z['observed_ms']>row['minimum_ms'] else 'horizon'
                elif not z['power'] and z['short']:result='cut_by_supply'
                elif z['interrupt'] and z['short']:result='cancelled'
                elif z['short']:result='short_'+role
                else:result='sustained'
            if len(candidates)>1:
                seen.update(i for i,_ in candidates)
                sample['observations']=[z for _,z in candidates]
            sample.update(result=result,position=context(row,case,start))
            pairs.append(sample)
        for i,z in enumerate(actual):
            if i not in seen:
                pairs.append(dict(case=case['id'],signal=signal,role=role,start=None,end=None,
                                  count=1,expected=pickup,result='stray',observations=[z]))
    return pairs


def traces(data):
    from .panel_windows import _edges
    rows=[]
    for unit in data.get('motor_interfaces',()):
        outcome=dict(duty=unit['duty'],article=unit['article'],tested=0,unmapped=not unit['mapped'],
                     approval=False,judged=False,mismatches=[])
        rows.append(outcome)
        if not unit.get('routed') or not all(q.get('make')and q.get('release') for q in unit['contacts'].values()):
            continue
        counts=Counter()
        events=[]
        shortest={}
        for case in data['scenarios']:
            expected=_edges(case,set(unit['commands'].values()))
            if not any(expected.values()):continue
            outcome['tested']+=1
            r=observe(unit,case,True)
            events.extend(match(unit,case,expected,r))
            ambiguous=bool(r['ties'] and observe(unit,case,False)['pulses']!=r['pulses'])
            skipped=[]
            for role,signal in unit['commands'].items():
                n=sum(q['role']==role for q in r['pulses'])
                counts[role]+=n
                if n!=len(expected[signal]):skipped.append(dict(role=role,input=len(expected[signal]),terminal=n))
            for q in r['pulses']:
                if q.get('short') and q.get('interrupt'):counts['interrupted']+=1
                if q.get('short') and not q.get('interrupt'):counts['short']+=1
                if q.get('end') is None:counts['incomplete']+=1
                if q.get('ms') and not q['short'] and q['ms']<shortest.get(q['role'],{}).get('ms',float('inf')):
                    shortest[q['role']]=dict(q,case=case['id'])
            if ambiguous:counts['ambiguous']+=1
            counts['unexpected']+=len(r['unexpected'])
            if ambiguous or r['unexpected'] or skipped or any(q.get('short')for q in r['pulses']):
                outcome['mismatches'].append(dict(case=case['id'],different=skipped,ambiguous=ambiguous,
                                                  **r))
        outcome.update(totals=dict(counts),briefest=shortest,events=events,
                       short_open=dict(Counter(e['position']for e in events if e['result']=='short_open')),
                       classes=dict(Counter(e['result'] for e in events)))
    return rows
