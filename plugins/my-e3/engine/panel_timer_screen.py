"""Screen receiver alternatives on the observed SET and supply histories.

This is a necessary-condition screen. No alternative replaces an installed
device or changes the measured trace. A surviving row still needs a full run.
"""
from collections import Counter, defaultdict
from .panel_timers import signal_limits
from .panel_timerports import compatibility, criterion, readiness

SCOPE=('Уровни питания, импульсы и требуемые выходы взяты из этой сборки. '
       'Совпадение входных условий допускает повторный расчёт. '
       'Замена аппарата и приёмка изделия не выполнялись.')


def recalculate(cell, candidate, measured, cases):
    """Test a receiver against unchanged demand, including incomplete pulses."""
    signal=cell['signal']
    rows=[]
    events=[]
    configured=dict(cell,device=candidate)
    for key,case in cases.items():
        batch=[]
        for x in measured.get((signal,key),()):
            state=signal_limits(candidate,x['begin'],x['end'],x['ms'],x['low_ms'],x['picked_up'],False)
            # Do not carry over the old thresholds or its power-cycle verdict.
            batch.append(dict(signal=signal,case=key,article=candidate['article'],
                              begin=x['begin'],end=x['end'],ms=x['ms'],low_ms=x['low_ms'],
                              picked_up=x['picked_up'],**state))
        events.extend(readiness(configured,case['trace'],key,batch))
        events.extend(compatibility(configured,case,batch))
        rows.extend(batch)
    return dict(timer_inputs=rows,timer_port_events=events)


def compare_choices(intent,data):
    cells={v['signal']:v for v in data.get('cell_plan',())}
    cases={c['id']:c for c in data.get('scenarios',())if not c.get('uncertain') and c.get('equivalents')}
    measured=defaultdict(list)
    for x in data.get('timer_inputs',()):
        if x.get('status')!='uncertain':measured[x['signal'],x['case']].append(x)
    active={r['id']for r in data.get('contract_results',())if r['kind']=='timer_input' and not r.get('retired')}
    requested=defaultdict(list)
    for q in intent.get('contracts',()):
        if q['kind']=='timer_input' and q['id'] in active:requested[q['output']].append(q)
    out=[]
    for card in data.get('timer_choices',()):
        key=card['signal']
        cell=cells[key]
        prohibited=not card['tests'].get('permitted',True)
        rejected=sorted(k for k,v in card['tests'].items() if not v and k!='permitted')
        port=card['interface']
        rec=dict(signal=key,device=card['device'],article=card['article'],chosen=card['chosen'],
                 control=port['control'],function=port.get('function'),minimum_ms=card['minimum'],
                 pause_ms=card['reset_min'],documentation=port.get('source') or card.get('origin'),
                 permitted=not prohibited,confirmed=card['confirmed'],excluded=rejected,
                 observations=0,limits={},risks={},checks={},status='excluded',physical_approval=False)
        out.append(rec)
        if rejected:continue
        if not cell.get('device') or not cases:
            rec['status']='unknown'
            continue
        sample=recalculate(cell,card,measured,cases)
        valid=[x for x in sample['timer_inputs']if x['picked_up']]
        highs=[x['ms']for x in valid if x['begin']>0 and x['end']is not None]
        lows=[x['low_ms']for x in valid if x['low_ms']is not None and not x.get('power_cycle')]
        risks=Counter(e['kind']for e in sample['timer_port_events'])
        for row in valid:
            if row['high']=='too_short':risks['high']+=1
            if row['low']=='too_short':risks['low']+=1
        unresolved=any(x['status']=='partial'for x in valid)
        rec.update(observations=len(valid),risks=dict(risks),
                   limits=dict(high_ms=min(highs,default=None),low_ms=min(lows,default=None)))
        for spec in requested[key]:
            passed,detail=criterion(spec,sample)
            examples=detail['failed']or detail['pending']or detail['conforms']
            rec['checks'][spec['id']]=dict(aspect=spec['aspect'],passed=passed,
                count=len(detail['failed']),pending=len(detail['pending']),missing=detail['missing'],
                first=examples[0] if examples else None)
        hard=any(risks[aspect]for aspect in ('high','low','maintained'))
        rec['status']=('conflict' if hard else 'unknown' if risks or unresolved or not valid
                       or not card['confirmed'] or not port.get('setting_known',True) or port['mismatch']
                       or port.get('control')=='unknown' else 'consider')
    return out


def retry_screen(contract,observation,data):
    """Only an observed impossibility for this check can stop policy retries."""
    if contract.get('kind')!='timer_input' or not observation.get('failed'):return None
    name=contract['output']
    rows=[r for r in data.get('timer_screen',())if r['signal']==name]
    if not rows:return None
    selected=[r for r in rows if r['chosen']]
    if len(selected)!=1:return None
    def outcome(r):return r['checks'].get(contract['id'],{}).get('passed')
    if outcome(selected[0])is not False:return None
    excluded=[r['device'] for r in rows if r['excluded']]
    fail=[r['device']for r in rows if not r['excluded']and outcome(r)is False]
    # Only an observed contradiction under the given card's assumptions
    # excludes it. A missing measurement or a policy ban alone never does.
    remaining=[r['device']for r in rows if not r['excluded']and outcome(r)is not False]
    locked=not remaining
    aspect=contract['aspect']
    detail=observation['failed'][0]
    action={'high':'Проверить длительность входа SET или выбрать исполнение с более коротким минимальным импульсом.',
            'low':'Проверить паузу между пусками или выбрать исполнение с меньшим временем повторного взвода.',
            'maintained':'Проверить удержание после снятия SET. Нужен другой режим входа либо изменение логики удержания.'}.get(aspect,'Проверить назначение входа и исполнение.')
    summary=(name+' · '+str(len(rows))+' исполн. Из них по исходным условиям исключено '+str(len(excluded))+
             ', по этому опыту отклонено '+str(len(fail))+'. ')
    if locked:summary+='При тех же сигналах и характеристиках карточек смена seed не поможет. '
    else:summary+='Остались для оценки · '+', '.join(remaining)+'. '
    return dict(output=name,aspect=aspect,checked=len(rows),excluded=excluded,conflict=fail,
                review=remaining,locked=locked,first=detail,action=summary+action)


def shared_refusal(key,contracts,observations,data):
    """Close only a diagnostic which exactly reuses blocked timer observations.

    Compare the measured event, type and value as well as the signal. Unrelated
    events on the same device must remain eligible for further investigation.
    """
    if key not in ('timer_trigger','timer_maintained') or not data.get('timer_screen'):
        return None
    held=key=='timer_maintained'
    events=set()
    if held:
        for x in data.get('timer_port_events',()):
            if x['kind']=='maintained':
                events.add((x['signal'],x['case'],'maintained',x['time'],x['observed'],x['article']))
    else:
        for x in data.get('timer_inputs',()):
            if x['status']!='violation' or not x['picked_up']:continue
            for k,col in (('high','ms'),('low','low_ms')):
                if x[k]=='too_short' and not (k=='low' and x.get('power_cycle')):
                    events.add((x['signal'],x['case'],k,x['begin'],x[col],x['article']))
    if not events:return None
    unaccounted=set(events)
    ids=[]
    for ident,spec in sorted(contracts.items()):
        if spec['kind']!='timer_input' or spec['aspect'] not in (
                ('maintained',) if held else ('high','low')):continue
        seen=observations.get(ident, {})
        result=retry_screen(spec,seen,data)
        if not result or not result['locked']:continue
        reproduced={(spec['output'],v['case'],spec['aspect'],v['time'] if held else v['at'],
                      v['observed'] if held else v['ms'],v['article']) for v in seen['failed']}
        if reproduced & events:
            unaccounted.difference_update(reproduced)
            ids.append('contract_results.'+ident)
    if unaccounted:return None
    return dict(causes=ids,matched_events=len(events),fixed_profiles=sorted({e[0]for e in events}))
