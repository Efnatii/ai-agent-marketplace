"""Diagnostics for a particular predicate, text revision and sampled test.

These are document and model observations. A matching receipt cannot grant
permission to instantiate hardware. Do not infer semantic equivalence from a tag.
"""
from collections import Counter,defaultdict
from . import formula as F
from .common import ensure,integer,string,digest
from .panel_project import effective,rows
from .panel_trace import retired

ASPECTS={
    'specified':(), 'initial':('case',), 'wiring':(), 'trace':('case',),
    'mandatory':('case','at_ms'), 'revision':(),
    'deadline':('case','input','at_ms'), 'complete':(), 'alternatives':('receiver',),
}


def validate(q,records,overlay,model,*,binding=False):
    ensure(q.get('use','diagnostic')=='diagnostic','Сверка модели не является допуском изделия')
    topic=q['aspect']
    ensure(isinstance(topic,str) and topic in ASPECTS,'Неизвестный предмет сверки функции')
    for field in ('case','input','at_ms','receiver'):
        ensure((field in q)==(field in ASPECTS[topic]),'Проверьте параметр '+field+' для '+topic)
        if field in q:
            if field=='at_ms':integer(q[field],0,10**7)
            else:string(q[field],180)
    for field in ('origin','output'):string(q[field],180)
    ref=q['origin']
    ensure(ref in records,'Нет исходного пункта функции '+ref)
    if binding:
        ensure(not retired(records[ref],overlay.get(ref,{})),'Исходный пункт функции снят')
    if not model:return
    ensure(q['output']in model['logic'],'Нет функции '+q['output'])
    if 'case'in q:ensure(q['case']in model['scenarios'],'Сценарий отсутствует')
    if 'input'in q:ensure(q['input']in model['inputs'],'Нужен внешний вход запуска')
    if 'receiver'in q:ensure(q['receiver']in model['logic'] and q['receiver']!=q['output'],'Нет второго звена')


def stamp(ref,records,overlay):
    return digest([records[ref],overlay.get(ref,{}).get('amendments',[])])


def initial(m,d,signal,case):
    from .panel_events import prepare
    from .panel_loop import generated
    by_name=defaultdict(list)
    for a,b in m['arcs']:by_name[b].append(a)
    pending=[signal];seen=set()
    while pending:
        k=pending.pop()
        if k not in seen:
            seen.add(k)
            pending.extend(by_name[k])
    roots=sorted(seen & m['inputs'].keys())
    inputs,analog=prepare(m,case['steps'])
    explicit=inputs.get(0,{})
    dynamic=generated(m) if 'field'in case else set()
    unsure={q['signal'] for q in analog if not q['t'] and q['uncertain']}
    items=[]
    for key in roots:
        p=m['inputs'][key]
        source=('plant' if key in dynamic else 'step' if key in explicit else
                'default' if 'default'in p else 'unspecified')
        items.append(dict(signal=key,kind=source,level=explicit.get(key,p.get('default')) if key not in dynamic else None,
                          uncertain=key in unsure))
    missing=[i['signal']for i in items if i['kind'] in ('unspecified','plant') or i['uncertain']]
    return (True if items and not missing else None),dict(inputs=items,missing=missing,counts=dict(Counter(i['kind'] for i in items)),
        scope='Состояние первичных входов в начале опыта. Значения по умолчанию являются явными допущениями модели. Положение изделия ими не подтверждается.')


def wiring(m,d,s):
    circuit=next((x for x in d.get('circuits',[])if x['signal']==s),None)
    if not circuit:
        uses=[x for x in d.get('inline_terms',[])if x['signal']==s]
        if uses:
            return (False if any(x['status']=='mismatch'for x in uses)else None),dict(
                missing=['standalone_circuit'],consumers=[x['output']for x in uses],
                matched=sum(x['matched']for x in uses),
                scope='Условие раскрыто в ветвях получателей. Самостоятельная цепь отсутствует.')
        return None,dict(missing=['circuit'])
    contacts={x['id']:x for x in d.get('wire_contacts',())}
    local=[v for v in d.get('local',()) if v['name']==s]
    proof={x['branch']:x for x in d.get('wire_proof',())if x['name']==s}
    observations=next((x for x in d.get('conduct_counts',[]) if x['signal']==s),{})
    global_check=d.get('global_contacts',{})
    errors=[v for v in global_check.get('errors',()) if v['id']==s]
    wrong=[];unknown=[];groups=[]
    ends={'SET':circuit['request'],'RESET':circuit.get('reset'),'TRIGGER':circuit.get('trigger')}
    if ends['TRIGGER']==ends['SET']:ends['TRIGGER']=None
    for label,end in ends.items():
        if not end:continue
        ids=circuit['points'] if circuit.get('group') else circuit.get('branches',{}).get(label,[])
        test=proof.get(label)
        groups.append(dict(branch=label,contacts=len(ids),end=end,equivalent=test.get('passed')if test else None))
        if not test or not ids:unknown.append(label)
        elif test.get('passed')is False or test.get('points')!=len(ids):wrong.append(label)
        for key in ids:
            if key not in contacts:wrong.append(key)
            elif not contacts[key].get('pins'):unknown.append(key)
    if not local:unknown.append('local')
    if not observations or not observations.get('reached'):unknown.append('energized')
    if not global_check.get('paths_consistent',global_check.get('passed')):unknown.append('common_paths')
    failure=bool(wrong or errors or any(not x['passed'] for x in local) or circuit.get('proof')is False)
    if not circuit.get('closed_supply') or not circuit.get('proof'):unknown.append('supply_or_proof')
    return (False if failure else None if unknown else True),dict(
        source=circuit['source'],back=circuit['back'],points=len(circuit['points']),branches=groups,rows=sum(x['rows']for x in local),
        reached=observations.get('reached'),conditional_closures=observations.get('conditional_closures'),
        wrong=wrong,missing=unknown,errors=errors[:3],
        scope='Сопоставление электрических ветвей с исходной логикой и общим расчётом проводимости. Память и время контролируются отдельно.')


def trace(m,d,s,case):
    actual=next((x for x in d.get('scenarios',[]) if x['id']==case['id']),None)
    if not actual:return None,dict(missing=['execution'])
    probes=[x for x in case['expect'] if s in F.names(F.parse(x['expr']))]
    frames={x['t']:x['delta']for x in actual['trace']}
    state=dict.fromkeys((*m['inputs'],*m['logic']),False)
    indexed={(x['t'],x['expr']):x for x in actual['checks']}
    times=set(frames)
    for x in probes:times.update((x['t'],x.get('until',x['t'])))
    changes=[];wrong=[];absent=[];total=0
    for t in sorted(times):
        before=state[s]
        state.update(frames.get(t,{}))
        if before!=state[s]:changes.append(dict(t=t,level=bool(state[s])))
        for q in probes:
            if not q['t']<=t<=q.get('until',q['t']):continue
            total+=1
            check=indexed.get((t,q['expr']))
            if check is None or s not in check['state']:
                absent.append(t)
                continue
            now=F.ref(F.parse(q['expr']),state)
            if bool(state[s])!=check['state'][s] or now!=check['passed'] or not now:
                wrong.append(dict(t=t,level=bool(state[s]),expr=q['expr'],passed=bool(now)))
    target=m['logic'][s].get('target')
    dispatched=[(x['t'],bool(x['command']))for x in actual['events'] if x['signal']==s and x['target']==target]
    mismatch=bool(target and [(e['t'],e['level'])for e in changes]!=dispatched)
    bad=wrong or mismatch or not actual.get('equivalents')
    pending=not total or absent or actual['uncertain'] or (target and not dispatched)
    return (False if bad else None if pending else True),dict(target=target,edges=changes[:32],sent=len(dispatched),
        wrong=wrong[:4],checks=total,absent=absent[:12],mismatch=mismatch,agree=actual.get('equivalents'),
        scope='Изменения уровня и закрытые интервалы восстановлены по дельтам сценария. Команда на входе потребителя не подтверждает ход его механизма.')


def level(d,s,case,t):
    return next((row['forced'][s] for row in d.get('preflight',{}).get('history_points',())
        if row['case']==case and row['t']==t and s in row['forced']),None)


def deadline(q,m,d,case,tests):
    """A sampled upper bound is not, by itself, a requirement on response time."""
    from .panel_events import prepare
    t,s,trigger=q['at_ms'],q['output'],q['input']
    steps,analog=prepare(m,case['steps'])
    profile=[(when,row[trigger]) for when,row in sorted(steps.items()) if trigger in row and when<=t]
    prior=m['inputs'][trigger].get('default')
    switches=[]
    for when,value in profile:
        if prior is not None and prior!=value:switches.append((when,value))
        prior=value
    if not switches or any(x['signal']==trigger and x['t']<=t and x['uncertain'] for x in analog):
        return None,dict(missing=['known_input_edge'])
    when,val=switches[-1]
    bit=level(d,s,case['id'],t)
    trace=next((x for x in d.get('scenarios',()) if x['id']==case['id']),{})
    changes=[dict(t=x['t'],value=bool(x['delta'][s]))for x in trace.get('trace',[])if s in x['delta'] and x['t']>=when]
    edge=next((x['t'] for x in changes if x['value']==bit),None)
    matches=[]
    if bit is not None:
        # Exact atomic case only. More complex triggers require explicit review.
        for test in tests:
            if (test['kind']!='window' or test['ref']!=q['origin'] or test.get('use')!='condition'
                    or 'unless'in test or 'cases'in test and case['id']not in test['cases']):continue
            if (F.parse(test['given'])==(trigger if val else ('!',trigger)) and
                    F.parse(test['must'])==(s if bit else ('!',s))):
                matches.append(dict(id=test['id'],after=test.get('after_ms',0),within=test['within_ms']))
    exact=[x for x in matches if x['within']==t-when]
    ok=True if exact else None
    return ok,dict(trigger=trigger,input_level=val,start=when,t=t,available_ms=t-when,
        expected=bit,first_change=edge,required_windows=matches,aligned=[x['id'] for x in exact],
        scope='Сравнение момента стендовой проверки с явно заданным сроком реакции на этот вход. Последовательность событий не доказывает причинную связь. Отсутствие совпадения требует проверки основания.')


def alternatives(d,s,receiver):
    options=[r for r in d.get('timer_choices',())if r['signal'] in (s,receiver)]
    runs=next((r for r in d.get('time_fit',())if r['source']==s and r['sink']==receiver),{})
    attempted=[x for x in runs.get('alternatives',[])if not x.get('excluded')]
    types={r['device']:r.get('interface',{}).get('control') for r in options}
    modes=sorted({types.get(x['device'])for x in attempted if types.get(x['device'])not in (None,'unknown')})
    explored=[dict(x,control=types.get(x['device'])) for x in runs.get('alternatives',[])]
    tried=[x for x in attempted if x.get('status') in ('sat','unsat')]
    ok=True if len(tried)>=2 and len(modes)>=2 and len(tried)==len(attempted) else None
    return ok,dict(receiver=receiver,alternatives=explored,available=modes,sampled_bounds=runs.get('integer_setting'),
         guards=runs.get('tight',[]),selection=runs.get('current'),count=len(tried),
         scope='Проверена смена принципа запуска передатчика при фиксированном получателе. Видны исключения и результаты решения на допустимых уставках. Это проверка перебора. Пригодность пары проверяется отдельно.')


def complete(m,d,s,tests):
    local=[r for r in d.get('local',[]) if r['name']==s]
    actual=[v for v in d.get('scenarios',[]) if s in v.get('checked',[])]
    links=[r for r in d.get('joins',[]) if s in (r['source'],r['sink'])]
    open_links=[[r['source'],r['sink']]for r in links if not r['demonstrated']]
    forced=d.get('preflight',{}).get('forced',{}).get(s,{})
    outputs=[q['id'] for q in tests if not q.get('retired') and s in q.get('outputs',[]) and q['passed']is False]
    missing=[];failures=[]
    if not local:missing.append('local')
    if any(not x['passed'] for x in local):failures.append('local')
    if not actual:missing.append('direct_checks')
    if set(forced)!={'0','1'}:missing.append('both_expected_levels')
    if open_links:missing.append('interactions')
    if outputs:failures.append('failed_observation')
    if m['logic'][s].get('evidence'):missing.append('implementation')
    if m['logic'][s].get('target') and not any(any(t['signal']==s and t['command'] for t in x.get('events',[])) for x in actual):
        missing.append('delivery')
    if not any(s in x.get('switched',()) for x in actual):missing.append('transition')
    if any(c.get('uncertain') for c in actual):missing.append('uncertainty')
    if any(any(v.get('signal')==s for v in c.get('errors',[])) for c in actual):failures.append('comparison')
    if any(not v['passed'] and s in v['state'] for c in actual for v in c['checks']):missing.append('failed_joint_check')
    path,proof=wiring(m,d,s)
    if path is not True:(failures if path is False else missing).append('path')
    timed=next((r for r in d.get('cell_plan',[]) if r['signal']==s),None)
    if timed and not (timed.get('device')or{}).get('confirmed'):missing.append('timer_execution')
    if any(r.get('verified') is not True for r in d.get('timing_couplings',())if s in (r['source'],r['sink'])):
        missing.append('timing')
    return (False if failures else None if missing else True),dict(
        checks=len(actual),levels=sorted(forced),joins=len(links),open_links=open_links,missing=missing,failed=failures,
        counterexamples=outputs,scope='Совместное наличие модели, обязательных уровней, наблюдений, проводимости и проверенных стыков. Не разрешает эксплуатацию.')


def observe(q,it,m,d,regular,overlay):
    s=q['output'];topic=q['aspect'];rule=m['logic'][s];base=q['origin']
    active=overlay.get(base,{})
    source=rows(it)[base]
    case=m['scenarios'].get(q.get('case'))
    relation=dict(aspect=topic,signal=s,origin=base,locator=source.get('row'),actual_basis=active.get('amendments',[]),
        role=rule['role'],formula=rule['expr'],case=q.get('case'))
    if base not in rule['refs'] or (case and base not in case['refs']):
        return None,dict(relation,missing=['source_link'])
    if topic=='specified':
        hits=defaultdict(set)
        for row in d.get('preflight',{}).get('history_points',[]):
            if s in row['forced'] and base in m['scenarios'][row['case']]['refs']:
                hits[str(int(row['forced'][s]))].add(row['case'])
        terms={k:sorted(v)for k,v in hits.items()}
        status=True if len(terms)==2 else None
        result=dict(observations=terms,missing=sorted({'0','1'}-set(terms)),
            scope='Для каждого уровня выбранной функции указаны сценарии, в которых исходный пункт связан и с функцией, и с независимым ожиданием. Смысл цитаты проверяет автор.')
    elif topic=='revision':
        from .panel_source import source_status
        check=source_status(it)
        verified='text'in check.get('fields',[]) if 'row'in source else bool(check.get('criteria_matched'))
        pending=[r['id']for r in it.get('reviews',[]) if base in r.get('requirements',[]) or 'logic.'+s in r.get('dependent',[])+r.get('changed',[])]
        status=True if verified and not active.get('proposals') and not pending else None
        result=dict(receipt=check.get('receipt'),input_compared=verified,pending=pending,proposed=active.get('proposals',[]),
                    scope='Снимок на момент сверки. Для проверки более поздней поставки повторно откройте исходный документ.')
    elif topic=='mandatory':
        t=q['at_ms'];value=level(d,s,case['id'],t)
        expressions=[a['expr']for a in case['expect']if a['t']<=t<=a.get('until',a['t'])]
        status=True if value is not None else None
        result=dict(t=t,expected=value,expressions=expressions,
                    scope='Может ли другое значение этой функции удовлетворить всем одновременным ожиданиям при тех же входах. Учитываются только сохранённые доказательства.')
    elif topic=='initial':status,result=initial(m,d,s,case)
    elif topic=='trace':status,result=trace(m,d,s,case)
    elif topic=='wiring':status,result=wiring(m,d,s)
    elif topic=='deadline':
        ok={r['id'] for r in regular if not r.get('retired')}
        status,result=deadline(q,m,d,case,[c for c in it.get('contracts',[])if c['id']in ok])
    elif topic=='alternatives':status,result=alternatives(d,s,q['receiver'])
    else:status,result=complete(m,d,s,[x for x in regular if x['kind']!='function_trace'])
    return status,dict(relation,**result)


def reconcile(checks,functions):
    """The lifecycle summary can never outrank the actual per-signal evidence."""
    by_signal={q['signal']:q for q in functions}
    changed=False
    for probe in checks:
        result=probe.get('result',{})
        if probe['kind']!='function_trace' or probe['retired'] or result.get('aspect')!='complete':continue
        item=by_signal.get(result['signal'])
        if not item:continue
        result['function_state']=item['state']
        result['open_ports']=item['open_ports']
        result['uncertain_inputs']=item['uncertain_inputs']
        result['active_findings']=item['findings']
        result['remaining']=item['reasons']
        chain=item.get('chain') or {}
        result['upstream_gaps']=chain.get('gaps',[])
        result['physical_gaps']=chain.get('execution',[])
        result['other_findings']=chain.get('diagnostic',[])
        if probe['passed']is True and (not item['model_observed'] or item['execution_open'] or item['counterexamples']
                                      or any(result[label]for label in ('upstream_gaps','physical_gaps','other_findings'))):
            probe['passed']=None
            changed=True
    return changed
