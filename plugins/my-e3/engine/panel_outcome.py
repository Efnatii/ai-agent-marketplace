"""Acceptance boundaries shared by the batch, MCP reader and viewer.

A reproducible counterexample is a successful experiment, not a conforming
design. Negative controls, missing data and required conditions stay separate.
"""
from collections import Counter,defaultdict
from math import isclose
from .common import ensure


LIMITS={
    'U_LL_V':('VL','В',1,'eq'), 'U_V':('V','В',1,'eq'), 'HZ':('F','Гц',1,'eq'),
    'BUSBAR_A':('I_BUS','А',1,'min'), 'I_KA':('FAULT_KA','кА',1,'min'),
    'T_KA_MS':('FAULT_S','мс',1000,'min'), 'PE_SWITCHES':(None,'шт.',1,'max'),
    'MAX_BODIES':(None,'шт.',1,'max'), 'MAX_WIDTH_MM':(None,'мм',1,'max'),
    'MAX_GRID_A':('I_GRID','А',1,'max'), 'MAX_MAKE_MS':(None,'мс',1,'max'),
}


def evaluate_limits(model,data):
    line=model['measures'].get('AC_LINE',{})
    entries=line.get('values',{})
    arcs=data['network']['arcs']
    allocation=data.get('allocation',{})
    n=sum(x.get('gate') is not None and (x.get('kind')=='protective' or
          any(p.split('.')[-1]=='PE' for p in (x['left'],x['right'])))for x in arcs)
    # The limits below are selection limits on the control actuators.
    # A primary signal record is not a second purchased switching body.
    coil_ids={t['id'] for t in data.get('coils',()) if t.get('id')}
    bodies=[v for v in data.get('bodies',[]) if v.get('id') in coil_ids] if 'coils' in data else data.get('bodies',[])
    counts=dict(PE_SWITCHES=n if data['network']['devices']else None,
                MAX_BODIES=len(coil_ids) if 'coils' in data else allocation.get('bodies'))
    times=[x.get('make') for x in bodies] if len(bodies)==counts['MAX_BODIES'] else []
    if times and None not in times:counts['MAX_MAKE_MS']=max(times)
    if bodies and len(bodies)==counts['MAX_BODIES'] and all(t.get('mm') for t in bodies):
        counts['MAX_WIDTH_MM']=round(sum(x['mm']for x in bodies),6)
    rows=[]
    for key,goal in sorted(model['settings']['limits'].items()):
        attribute,unit,factor,how=LIMITS[key]
        val=entries.get(attribute) if attribute else counts.get(key)
        match=None
        if val is not None:
            ensure(type(val) in (int,float),'Задано нечисловое значение '+key)
            val=val*factor
            match=(val>=goal if how=='min' else val<=goal if how=='max' else isclose(val,goal,abs_tol=1e-7))
        rows.append(dict(id=key,unit=unit,rule=how,goal=goal,actual=val,passed=match,
                         source='AC_LINE.'+attribute if attribute else 'network' if key=='PE_SWITCHES'else 'bodies',
                         scope='Согласованность расчётных условий' if attribute else 'Путь PE' if key=='PE_SWITCHES' else 'Выбранные аппараты управления с катушкой. Без запаса под компоновку.',
                         refs=line.get('refs',[]) if attribute else []))
    return rows


def electrical(model,data):
    """Only rows of the main declared equipment family are used for operating limits."""
    from .panel_contracts import current
    prefix='sized_' if data.get('sized_electrical') else ''
    matrix=data.get(prefix+'electrical',[])
    families=data.get(prefix+'summary' if prefix else 'loading',[])
    views=[]
    for item in families:
        family=item['family']
        labels=sorted({x['profile'] for x in matrix if x['family']==family and not x.get('spare',False)})
        for regime in ('all','permitted','regulated','no_charge'):
            points=[]
            flag,row=current(dict(profiles=labels,family=family,regime=regime),data,
                             failed_indices=points,working_only=True)
            views.append(dict(family=family,base=item['base'],regime=regime,profiles=labels,
                              basis=prefix+'electrical',passed=flag,failed_indices=points,**row))
    return views


def issues(model,data,proof):
    out=[]
    def alert(key,label,level,place,n=1,signals=(),refs=(),example=None):
        if n:
            out.append(dict(id=key,label=label,level=level,section=place,count=n,
                            signals=sorted(set(signals)),refs=sorted(set(refs)),example=example))
    for r in data.get('source_ledger',()):
        conflicts=[t['field'] for t in r.get('properties',()) if t['review'] in ('conflict','disproved')]
        if conflicts:
            alert('rating.'+r['id'],'Характеристика не подтверждена источником','counterexample',
                  'source_ledger',len(conflicts),refs=r.get('references',()),example=conflicts[0])
    memory=data.get('memory_scope',{})
    if memory.get('errors'):
        alert('memory_trace','Восстановленная команда или питание катушки расходится с кадром',
              'counterexample','memory_paths',memory['errors'],signals=memory['failed'],example=memory['first'][0])
    absent=[r['signal']for r in data.get('memory_paths',())if r['passed'] is None]+memory.get('unknown',[])
    if absent:
        alert('memory_missing','Нет хронологического подтверждения цепи памяти','missing','memory_paths',
              len(set(absent)),signals=absent)
    withheld=data.get('withdrawal',{})
    if withheld.get('incompatible'):
        example=data['withdrawal_pairs'][0]
        alert('through_read','При исключении местного чтения совпадают входные истории разных команд',
              'conditional','withdrawal_pairs',withheld['incompatible'],
              signals=[s for x in data['withdrawal_pairs']for s in x['demands']],
              refs=[s for x in data['interface_roles'] if x['role']=='tap' for s in x['refs']],
              example=example)
    for link in data.get('joins',[]):
        if link.get('isolation',{}).get('reason')=='model_conflict':
            alert('isolation.'+link['source']+'.'+link['sink'],'Кадры расходятся с ограничениями модели',
                  'counterexample','joins',signals=[link['source'],link['sink']],
                  refs=model['logic'][link['sink']]['refs'],example=link['isolation'])
    for row in data.get('circuits',[]):
        if row.get('supply_unassigned'):
            k=row['signal']
            alert('no_rail.'+k,'Без источника питания · '+k,'missing','circuits',
                  signals=[k],refs=row['refs'],example=dict(domain=model['logic'][k]['domain'],
                  condition=model['logic'][k]['expr'],scope='Проверяется условие. Фактическая подача напряжения не установлена.'))
    for key,caption in (('ct_circuits','Вторичная цепь ТТ'),('time_bands','Запас времени между аппаратами')):
        for i,x in enumerate(data.get(key,[])):
            if x.get('passed')is not True and ('matched'in x or 'test'in x):
                alert(key+'.'+str(i),caption,'missing' if x['passed']is None else 'constraint',key,refs=x['refs'],example=x.get('test',x.get('id')))
    if 'AC_LINE'in model['measures'] and 'loading'not in data:
        alert('ac_not_ready','Неполный профиль нагрузки. Расчёт не выполнен','missing','measures')
    dispatch=data.get('sized_dispatch_check',data.get('dispatch_check',{})).get('power')
    if dispatch:
        section='sized_dispatch' if 'sized_dispatch_check' in data else 'dispatch'
        if dispatch['missing'] or not dispatch['working']:
            alert('request_unmatched','Не установлена нагрузка для выданного задания','missing',
                  section,dispatch['missing'] or 1,example=dispatch['unresolved'])
        # Explicitly guard a delivered request outside the normal envelope,
        # while keeping one observation when the same point is already reported.
        covered={i for v in data['operating_limits'] if v['base'] and v['regime']=='regulated'
                 for i in v.get('failed_indices',())}
        extra=sorted(set(dispatch['point_indices'])-covered)
        if extra:
            alert('request_outside','Выданное задание выходит за рабочие пределы','counterexample',
                  section,len(extra),example=extra[:10])
    for section,label in (('inlet_paths','Не доказан путь от ввода до шин'),('feeder_cuts','Не доказано отключение ветви'),
            ('pe_routes','Нарушена связь с PE'),('isolated_outputs','Разделение вторичной цепи')):
        for r in data.get(section,[]):
            if r['passed']is True:continue
            k=section+'.'+r['service']+'.'+r.get('profile','')
            alert(k,label+' · '+r['service'],'missing' if r['passed']is None else 'counterexample',
                  section,refs=r['refs'],example=r)
    ac=data.get('ac_review')
    if ac is not None:
        if ac['passed']is not True:
            alert('ac_cases','Открыты данные нагрузки или превышен предел по полюсу',
                  'missing' if ac['passed']is None else 'counterexample','ac_poles',example=ac.get('first')or ac['missing'][:1])
        if ac['limited']:alert('ac_scope','Испытана только часть разрешённых назначений фаз','conditional','ac_trials')
    for q in data['limit_checks']:
        if q['passed'] is not True:
            alert(q['id'],'Ограничение '+q['id'],'constraint' if q['passed'] is False else 'missing',
                  'limit_checks',refs=q['refs'],example=q)
    for q in data.get('contract_results',[]):
        if q['retired'] or q['passed'] is True:continue
        kind='diagnostic' if q['use']=='diagnostic' else 'constraint'
        alert('criterion.'+q['id'],q.get('title',q['id']),kind if q['passed'] is False else 'missing',
              'contract_results',refs=[q['ref']],signals=q.get('outputs',[]),example=q['id'])
    for t in data.get('audit_steps',[]):
        if t['assessment'] in ('failed','pending','ordering_only'):
            if (t['id']=='RETURNS' and t['assessment']=='pending' and t.get('partial_outputs')
                    and not t.get('partial_coils') and t['checked']
                    and all(any(r['id']=='no_rail.'+s for r in out)for s in t['partial_outputs'])):
                continue  # one actionable finding per unassigned output above
            quality='pending' if t['assessment']!='failed' else 'counterexample'
            alert('audit.'+t['id'],t['label'],quality,t['stage'],t['wrong'] or t.get('mixed') or t['unknown'] or len(t.get('open_pairs',[])) or 1,
                refs=[k for k,p in proof.items() if t['id']in p['check'] and p['active']],example=t['id'])
    for i,reading in enumerate(data.get('pair_limits',())):
        if reading['passed'] is True:continue
        quality='missing' if reading['passed'] is None else 'counterexample'
        alert('pair_limit.'+str(i),reading['first']+' → '+reading['last']+' · '+reading['reason'],
            quality,'pair_limits',refs=reading['refs'],example=i)
    for regime in data.get('operating_limits',[]):
        if not regime['base'] or regime['passed'] is True:continue
        if regime['regime'] not in ('regulated','no_charge'):continue
        alert('load.'+regime['family']+'.'+regime['regime'],
              'При отключённом заряде' if regime['regime']=='no_charge' else 'При ограничении по доступному току',
              'counterexample' if regime['failed'] else 'missing','operating_limits',
              regime['failed'] or regime['missing_modes'] or 1,example=regime['worst'])
    if data.get('short_limit',{}).get('limit_exceeded'):
        alert('let_through','Нужен фактический пропускаемый интеграл тока','conditional',
              'short_limit',example=data['short_limit'])
    hardware={item['signal']:item.get('device') for item in data.get('cell_plan',[]) if item.get('ms')}
    absent=sorted(set(model['settings'].get('timers',{}))-{k for k,v in hardware.items()if v})
    alert('timer_selection','Нет разрешённого исполнения реле времени','constraint','timer_choices',len(absent),signals=absent)
    assumed=sorted(k for k,v in hardware.items() if not v or not v.get('confirmed'))
    alert('timer_basis','Паспортный режим реле времени требует подтверждения','pending','timer_choices',len(assumed),signals=assumed)
    short=[q for q in data.get('timer_limits',[]) if q['failed']]
    alert('timer_trigger','Пуск или пауза короче заданного минимума реле','conditional','timer_inputs',
          sum(q['failed']for q in short),signals=[q['signal']for q in short],
          refs=[v for q in short for v in q['refs']],example=short[0]['first']if short else None)
    for key,caption in (('power_reset','Не доказан сброс при провале питания'),('maintained','При снятии входа возможно досрочное отключение'),
                        ('ready','Вход появился до гарантированной готовности'),('rearm','Проверить защиту от повторного пуска')):
        windows=[q for q in data.get('timer_port_events',[])if q['kind']==key]
        if windows:
            alert('timer_'+key,caption,'conditional','timer_port_events',len(windows),
                  signals=[q['signal']for q in windows],refs=[ref for q in windows for ref in q['refs']],example=windows[0])
    joint=[q for q in data.get('timer_sets',[])if q['compatible']is not True]
    alert('timer_sets','Не найден совместимый комплект при заданных выдержках','conditional','timer_sets',
          len(joint),signals=[k for q in joint for k in [q['source'],*q['sinks']]],refs=[k for q in joint for k in q['refs']])
    risks=[x for x in data.get('timing_couplings',[])if x['status']!='positive' or x.get('verified')is not True]
    for row in risks:
        pending=row.get('verified') is None and row['status']=='positive'
        alert('delay.'+row['source']+'.'+row['sink'],'Нет повторного опыта с разбросом' if pending else
              'Возможна потеря импульса' if row['status']!='positive' else 'При разбросе нарушено ожидание',
              'pending' if pending else 'conditional','timing_couplings',signals=[row['source'],row['sink']],refs=row['refs'],
              example=dict(status=row['status'],reserve=row.get('minimum'),first=next((x.get('first')for x in row['trials']if x.get('first')),None)))
    dropped=[s for s in data.get('failure_cases',[])if s['lost']]
    alert('common','Общий аппарат меняет результат при отказе','diagnostic','failure_cases',len(dropped),
          signals=[v for x in dropped for v in [x['signal'],*x['outputs']]],example=dropped[0]['part']if dropped else None)
    absent=[q['signal'] for q in data.get('input_demand',[]) if q['fits']is not False and not q['verified']]
    over=[q['signal'] for q in data.get('input_demand',[]) if q['fits'] is False]
    alert('overdrawn','Не хватает доступных контактных групп','counterexample','input_demand',len(over),signals=over)
    missed=sorted(set(model['settings'].get('controls',{}))-{x['signal']for x in data.get('operator_assemblies',[])if x['matched']})
    alert('controls','Нет подходящей комплектации органа управления','constraint','operator_assemblies',len(missed),signals=missed)
    alert('ports','Нет подтверждения числа входных групп','missing','input_demand',len(absent),signals=absent)
    for x in data.get('interface_roles',[]):
        for flag,title,quality in (
            ('undeclared_read','Местное использование транзита без отдельного основания','pending'),
            ('different_command','Получатель и фактическая команда расходятся','constraint'),
            ('input_without_receiver','Нет получателя входного сигнала','missing')):
            if flag in x['flags']:
                alert(flag+'.'+x['id'],title+' · '+x['id'],quality,'interface_roles',
                      signals=x['targets']+x['affected']+x['senders']+x['local'],refs=x['refs'],example=x['id'])
    missing=data.get('boundary_status',{}).get('unbound_inputs',[])
    alert('unbound_inputs','Вход не связан с границей изделия','missing','interface_roles',
          len(missing),signals=missing,example=missing[:10])
    supply=data.get('source_analysis',{})
    for x in data.get('measurement_quality',[]):
        if x['open']:
            alert('sensor.'+x['signal'],'Наблюдение порога неполное · '+x['signal'],'missing',
                  'measurement_quality',signals=[x['signal']],refs=x['refs'],example=x['open'])
    known_gaps=[q['supply']for q in data.get('load_envelope',[])if q['passed']is None]
    alert('control_load','Открыт ток нагрузки, пуск или предел источника','missing','load_envelope',
          len(known_gaps),signals=known_gaps,example=known_gaps)
    for load in data.get('load_envelope',[]):
        if load['passed']is False:
            alert('control_over.'+load['supply'],'Превышение на '+load['supply'],'counterexample','load_envelope',
                  signals=[load['supply']],example=load['first'])
    for bank in data['network'].get('banks',[]):
        alert('branch_protection.'+bank['id'],'Нужны аппараты защиты каналов и проверка переходного процесса',
              'conditional','bank_paths',refs=bank['refs'],example=bank['id'])
    unresolved=supply.get('unknown',[])
    inferred=[x['signal']for x in data.get('instrument_channels',[])if x['inferred']]
    alert('instrument_role','Функция измерения взята из архивного шаблона','conditional',
          'instrument_channels',len(inferred),signals=inferred,example=inferred)
    alert('unknown_supply','Не прослежен реальный источник питания','missing','source_states',
          len(unresolved),signals=unresolved,example=unresolved)
    alert('reverse','После снятия питания появился новый путь','counterexample','source_losses',
          supply.get('gains',0))
    conflict=[q['signal']for q in data.get('switches',[])if q.get('policy_conflict')]
    alert('objectives','Общий аппарат получил разные локальные приоритеты. Сохранена общая цель','pending','switches',len(conflict),signals=conflict)
    for row in data.get('service_pairs',{}).get('rows',()):
        if not row['isolated']:
            alert('service_pairs.'+row['id'],'Сухой выход · '+row['id'],'constraint','service_pairs',
                  refs=row['refs'],example=row['issues'])
    for row in data.get('service_conditions',{}).get('rows',()):
        if row['status'] in ('mismatch','unresolved'):
            witness=next((p for p in row['events'] if not p['met']),{})
            alert('service_conditions.'+row['id'],'Штатное условие · '+row['title'],
                  'counterexample' if witness else 'missing','service_conditions',
                  refs=row['refs'],example=witness or row['missing'])
    for key,title in (('properties','Условие'),('scenarios','Сценарий')):
        for row in data.get(key,[]):
            unknown=not row.get('observed',True) or row.get('feasible')in ('unknown','unsat')
            if unknown or not row['passed']:
                alert(key+'.'+row['id'],title+' · '+row['title'],'missing' if unknown else 'constraint',key,
                      refs=row.get('refs',[]),example=row['id'])
    if model['logic'] and not data.get('circuits'):
        alert('logic_only','Есть формальная логика без схемы физических соединений','missing','local')
    elif model['logic'] and not any(a['id']=='RETURNS'for a in data.get('audit_steps',[])):
        graph=data.get('global_contacts',{})
        errors=sum(graph.get('error_counts',{}).values()) or len(graph.get('errors',[]))
        if errors or graph.get('mixed'):
            alert('path_mismatch','Расхождение в общей цепи или объединение источников','counterexample',
                  'global_contacts',errors+sum(graph.get('mixed',{}).values()),
                  example=dict(first=graph.get('errors',[])[:1],sources=graph.get('mixed',{})))
        if not graph.get('tests'):
            alert('path_unobserved','Не проверено прохождение тока в сценарии','missing','global_contacts')
        if graph.get('unresolved'):
            alert('coil_path','Не подтверждена цепь катушки','missing','global_contacts',
                  len(graph['unresolved']),example=graph['unresolved'][:6])
    for group in ('external','resources'):
        attr='confirmed' if group=='external'else 'verified'
        ids=[k for k,v in model[group].items() if not v.get(attr)]
        alert(group,'Внешние условия' if group=='external'else 'Исполнение оборудования',
              'missing',group,len(ids),example=ids[:10])
    obligations=[r for r,p in proof.items() if p['active'] and p['level']in ('review','unlinked','pending','assigned','group')]
    alert('evidence','Не хватает прямого основания или результата','pending','proof',len(obligations),refs=obligations)
    gaps=[s for s in data.get('command_limits',[])if s['low'] is None or not s['complete']]
    alert('windows','Не подтверждены длительности или границы','missing','command_limits',len(gaps),signals=[x['signal']for x in gaps])
    return out


def outcome(m,data,summary,proof):
    data['limit_checks']=checks=evaluate_limits(m,data)
    data['operating_limits']=electrical(m,data)
    dispatch=data.get('sized_dispatch_check',data.get('dispatch_check',{})).get('power')
    if dispatch:
        summary['command_power']=dispatch
        if dispatch['failed_points']:summary['passed']=False
    data['findings']=risks=issues(m,data,proof)
    from .panel_operating_points import electrical_observations
    data['electrical_observations']=electrical_observations(data,risks)
    summary['limits']=dict(total=len(checks),failed=[q['id']for q in checks if q['passed']is False],
                           missing=[q['id']for q in checks if q['passed']is None])
    summary['passed']=bool(summary['passed'] and all(q['passed']is True for q in checks))
    mandatory=[x for x in risks if x['level']=='constraint']
    adverse=[x for x in risks if x['level']=='counterexample']
    open_items=[x for x in risks if x['level'] in ('conditional','pending','missing','diagnostic')]
    summary['release']=dict(model_tests_passed=summary['passed'],physical_approval=False,
        decision='failed' if mandatory or adverse or not summary['passed'] else 'open' if open_items else 'model_only',
        findings=dict(sorted(Counter(x['level']for x in risks).items())),
        scope='Оценка модели. Проверки условных отказов и паспортные данные показаны отдельно. Изготовление не разрешено.')
