"""Local owner scope for a tested two-clock experiment.

Replace an explicitly identified negative point only. Initial conditions,
last positive assertions, drive model and every other clause are immutable.
A prior numeric point is still measured and reported on the resulting trace.
"""
from copy import deepcopy
from .common import digest,ensure,string,now


def choices(row):
    return [row['primary_setting'],row]


def scope(item,signals):
    table={n:q for group in item['modules'] for n,q in group.get('logic',{}).items()}
    ensure(len(signals)==len(set(signals))==2 and set(signals)<=table.keys(),
           'Нужны два определённых выхода времени')
    return digest([(k,table[k]) for k in signals])


def preserve(before,after,owner):
    prior=before.get('clock_log',[])
    rows=after.get('clock_log',[])
    ensure(rows[:len(prior)]==prior,'Утрачена история решений по выдержкам')
    if rows!=prior:
        ensure(owner and len(rows)==len(prior)+1,'Изменить опыт по выдержкам может только владелец')
        receipt=rows[-1]
        ensure(receipt['parent_digest']==digest(before) and receipt['approval'] is False,
               'Изменилась редакция опыта по выдержкам')
        ensure(receipt['result_digest']==digest({k:v for k,v in after.items() if k!='clock_log'}),
               'Опыт меняет дополнительные данные')
    seen=set()
    for entry in rows:
        ensure(not seen.intersection(entry['signals']),'Повторный выбор выдержек требует пересмотра')
        seen.update(entry['signals'])
        ensure(scope(after,entry['signals'])==entry['scope'],'Изменена утверждённая пара условий времени')


def binding(row,proposal,requested):
    """Derive a narrow rule using an explicit owner window, not the trace."""
    a,b=choices(row)
    expected=[a['nominal_ms'],b['nominal_ms'],proposal['lower_exclusive'],proposal['upper_inclusive']]
    ensure(expected==requested and 0<=requested[2]<min(requested[:2])<max(requested[:2])<=requested[3],
           'Уставки или границы команды не совпадают с выбором владельца')
    ensure(row['covered'] and row['indication'] and row['separation'] and row['deadline_met']
           and row['bench_passed'] and row['motion'] and row['fault_probes']
           and all(x['replay']['matched'] for x in row['motion']),
           'Нет полного сравнения команды и разрыва')
    result=row['comparison']
    ensure(result['sampled'] and not result['mismatches'] and all(z['valid'] for z in result['experiments']),
           'Есть расхождение независимых моделей')
    cases={}
    for r in a['conflicts']:
        ensure(r['clause']=='~'+a['signal'] and r['expected'] is False and r['case'] not in cases,
               'Изменять можно только одну отложенную отрицательную точку на опыт')
        start=r['start_ms']
        ensure(start+requested[2]<r['at_ms']<start+requested[3],
               'Точка вне выбранного интервала')
        cases[r['case']]=dict(start=start,previous=dict(t=r['at_ms'],expr=r['clause']))
    ensure(cases and not b.get('conflicts') and set(cases)==set(result['conflicting_cases']),
           'Влияние выходит за границы известных расхождений')
    for run in result['experiments']:
        for failure in run['conflicts']:
            point=cases[run['case']]['previous']
            ensure((failure['expr'],failure['t'])==(point['expr'],point['t']),
                   'Прочие контрольные условия не заменяются')
    for r in proposal['windows']:
        ensure(r['case'] not in cases and r['early']==r['start']+requested[2]
               and r['end']==r['start']+requested[3],'Разные окна физического воздействия')
        cases[r['case']]=dict(start=r['start'],test=r['id'])
    return cases


def bind(m,item):
    """Attach the owner's window to the formal copy only. Keep the P0 record."""
    seen=set()
    for receipt in item.get('clock_log',()):
        signals=receipt['signals']
        ensure(scope(item,signals)==receipt['scope'],'Изменены выдержки')
        for n,r in receipt['cases'].items():
            ensure(n in m['scenarios'] and n not in seen,'Нет отдельного сценария остановки '+n)
            seen.add(n)
            c=m['scenarios'][n]
            expect=list(c['expect'])
            old=r.get('previous')
            start=r['start']
            a=start+receipt['after_ms']
            b=start+receipt['by_ms']
            if old:
                ensure(expect.count(old)==1 and dict(t=b,expr=signals[0]) in expect,
                       'Не найдены исходные условия времени '+n)
                expect.remove(old)
            checks=[]
            for k in signals:
                checks.extend([dict(t=start,until=a,expr='~'+k),dict(t=a,expr='~'+k),dict(t=b,expr=k)])
            for q in checks:
                if q not in expect:expect.append(q)
            expect.sort(key=lambda t:t['t'])
            m['scenarios'][n]=dict(c,expect=expect,_clock_rule=dict(signals=signals,start=start,
                                   after=a,by=b,previous=old,decision=receipt['stamp']))


def observation(rule,trace):
    """Detect early pulses and dropout. Evaluate the former point separately."""
    rows=[]
    for k in rule['signals']:
        value=False
        early=False
        rises=[]
        falls=[]
        for step in trace:
            t=step['t']
            fresh=bool(step['delta'].get(k,value))
            if rule['start']<=t<=rule['by']:
                if value or fresh:
                    if t<=rule['after']:early=True
                if fresh!=value:(rises if fresh else falls).append(t)
            value=fresh
        good=not early and not falls and len(rises)==1 and rule['after']<rises[0]<=rule['by']
        rows.append(dict(signal=k,early=early,rise_ms=rises,elapsed_ms=[t-rule['start'] for t in rises],
                         dropout_ms=falls,passed=good))
    old=rule.get('previous')
    prior=None
    if old:
        # The previous point concerns only the primary indication.
        raw=False
        for r in trace:
            if r['t']<=old['t']:raw=bool(r['delta'].get(rule['signals'][0],raw))
        prior=dict(**old,actual=raw,passed=not raw,comparison_only=True)
    return dict(decision=rule['decision'],previous=prior,commands=rows,passed=all(q['passed'] for q in rows))


def select(name,parent,impact,build,stamp,requested,owner,evidence,note,*,authority=None):
    from .panel_authority import OWNER
    from .panel_project import base,write,record_impact,revise_logic
    from .panel_rules import join
    from .panel import compiled,engine_hash
    from .panel_reserve_corners import assess
    ensure(authority is OWNER,'Решение владельца принимается отдельно от MCP')
    for text in (owner,evidence,note):string(text,1000)
    old,tag,_=base(name,parent,note,impact)
    b=compiled(name,build_id=build)
    ensure(b['revision']==parent,'Сборка должна соответствовать текущей редакции')
    d=b['results']
    matched=[r for r in d['reserve_corners'] if r['kind']=='coordinated_study' and digest(r)==stamp]
    ensure(len(matched)==1,'Опыт с данным отпечатком не найден')
    row=matched[0]
    # A study from an earlier engine is admissible only as a hypothesis.
    # Replay every affected trace on the current code. The revised design
    # will need an entirely new compilation before it has any test result.
    if b['engine']!=engine_hash():
        ensure(stamp in {digest(r) for r in assess(join(old),d)},'Текущий движок не воспроизвёл опыт')
    ps=[r for r in d['timed_proposals'] if r['clock']==row['primary'] and
        (r.get('actual') or {}).get('signal')==row['signal']]
    ensure(len(ps)==1,'Не выделено независимое условие')
    cases=binding(row,ps[0],requested)
    draft=deepcopy(old)
    table=join(old)['logic']
    signals=[p['signal'] for p in choices(row)]
    replacements={k:dict(expr=table[k]['expr'],refs=table[k]['refs'],delay_ms=t)
                  for k,t in zip(signals,requested[:2])}
    revise_logic(old,draft,replacements)
    change=record_impact(old,draft,parent,note)
    ensure(set(change['changed'])=={'logic.'+k for k in signals} and
           all(set(v)=={'delay_ms'} for v in change['field_changes'].values()),'Изменены посторонние функции')
    draft.pop('study',None)
    entry=dict(parent=parent,parent_digest=digest(old),fingerprint=tag['fingerprint'],build=build,
               source_engine=b['engine'],engine=engine_hash(),stamp=stamp,owner=owner,evidence=evidence,note=note,
               signals=signals,receiver=ps[0]['receiver'],scope=scope(draft,signals),
               before=[table[n]['delay_ms'] for n in signals],settings=requested[:2],after_ms=requested[2],
               by_ms=requested[3],cases=cases,time=now(),approval=False,
               result_digest=digest({k:v for k,v in draft.items() if k!='clock_log'}))
    draft.setdefault('clock_log',[]).append(entry)
    join(draft)
    return write(name,parent,draft,note,authority=OWNER,clock_trial=entry,approval=False,
                 requires_build=True,manufacturing=False)


def recheck(it,totals,d):
    scenarios={r['id']:r for r in d.get('scenarios',())}
    tests=[]
    for rule in it.get('clock_log',()):
        commands=[]
        for k,r in rule['cases'].items():
            run=scenarios.get(k,{})
            record=run.get('clock_observation',{})
            # A different trip path is allowed to have already acted.
            first=next((x['t'] for x in run.get('trace',()) if x['t']>=r['start']
                        and x['delta'].get(rule['receiver'])),None)
            commands.append(dict(case=k,prior_trip=first is not None and first<=r['start']+rule['after_ms'],
                       receiver_rise_ms=first,reference_ms=r['start'],observation=record,
                       valid=bool(run.get('passed') and record.get('decision')==rule['stamp'] and record.get('passed'))))
        a,b=rule['signals']
        coupling=next((r for r in d.get('reserve_corners',()) if
                       r['kind']=='compiled' and r['primary']==a and r['signal']==b),{})
        motion=[dict(case=z['case'],interval=z['interval'],passed=z['passed'],break_detected=z['separated'],
                     replay=z['replay']['matched']) for z in coupling.get('motion',())]
        result=bool(commands and all(q['valid'] for q in commands) and motion and coupling.get('covered')
                    and coupling.get('deadline_met') and coupling['bench_passed'] and coupling['indication']
                    and coupling['separation'] and all(z['replay'] for z in motion))
        tests.append(dict(stamp=rule['stamp'],settings=rule['settings'],signals=rule['signals'],
                after_ms=rule['after_ms'],by_ms=rule['by_ms'],commands=commands,motion=motion,
                fault_deadline=coupling.get('fault_probes',[]),passed=result,approval=False))
    if not tests:return
    d['clock_acceptance']=tests
    good=all(x['passed'] for x in tests)
    totals['clock_acceptance']=dict(passed=good,cases=sum(len(x['commands']) for x in tests),
        motions=sum(len(x['motion']) for x in tests),approval=False)
    if not good:
        totals['passed']=False
        if 'release' in totals:totals['release'].update(model_tests_passed=False,decision='failed')
