"""How an observed failure can change. No generated plan or wiring is modified."""
from collections import defaultdict
from .common import digest

# 'fixed' means fixed for the *current search policy*, not infeasible in general.
FORMAL={'trace_equivalence','scenario','property','observation','priority','window','sensor','event_order','history_pair'}
POWER={'feed_origin','local_residual','phase','routes','current','supply_range','open_feeder',
       'inlet_breaker','sections','galvanic','pe_route'}
INTERFACE={'area','usage','boundary','origin'}
STATIC={'formal_scope','active_basis','current_revision','independent_expectations',
        'memory_rationale','history_fulfilled','explicit_initial','unrelated_commands'}
CIRCUIT={'voltage','coordination','selectivity','time_margin','thresholds','burden','pe'}
PASSIVE=('workers','assumptions','currency','price_basis')
ACTIONS={
 'logic':('Пересмотреть формулу, заданный вход или момент команды. Сохранить независимое ожидаемое действие.',False),
 'supply':('Проверить класс источника, рабочую секцию и фактическое питание. Перебор контактов не меняет силовую ветвь.',False),
 'protection':('Изменить характеристику или класс аппарата с подтверждением основания. Повторить затронутую пару защит.',False),
 'load':('Проверить состав одновременной нагрузки, доступную мощность и ограничения по фазам. Не повышать предел для получения положительного результата.',False),
 'boundary':('Уточнить назначение сигнала или данные владельца стыка. Подбор корпуса не подтверждает источник.',False),
 'basis':('Нужна предметная привязка или независимый критерий. Ожидание нельзя выводить из полученного результата.',False),
 'paths':('Сменить состав или разделение групп. Сравнить единичный и общий отказ в одном режиме.',True),
 'hardware':('Проверить допустимые исполнения, распределение групп и ограничения оборудования.',True),
 'time':('Сопоставить минимальную длительность команды с максимальной задержкой тракта. Проверить другой класс или выдержку.',True),
 'conflict':('Сначала согласовать несовместимые условия одного опыта.',False),
 'trace':('Проверить конкретные причины по функции. Изменение контрольной точки не считается исправлением.',None),
 'unresolved':('Установить изменяемую причину до нового поиска. Одной смены номера варианта недостаточно.',None)}


def witness(item, section):
    """Keep a bounded first cause alongside a digest over the whole observation."""
    if section=='findings':
        details=dict(count=item['count'], example=item.get('example'), level=item['level'])
        if item.get('observed_key'):
            details['observed_key']=item['observed_key']
        return item.get('example'),digest(details)
    if section!='contract_results':
        errors=item.get('errors') or []
        first=errors[0] if errors else item.get('counterexample') or item.get('detail')
        bad=[o for o in item.get('observations',[]) if o.get('passed') is False]
        if first is None and bad:first=bad[0]
        return first,digest([first,errors,bad])
    result=item.get('result') or {}
    first=result.get('worst') or result.get('first_failed') or result.get('counterexample')
    if item.get('kind')=='contrast':
        first=next((r for r in result.get('points',[]) if not r['passed']),first)
    if item.get('kind')=='timer_input' and result.get('failed'):
        first=result['failed'][0]
    if item.get('kind')=='event_order':
        first=next(({k:v for k,v in r.items()if k in ('first','reading','changes','aligned')}
                    for r in result.get('orders',())if r['passed']is False),None)
    if not first:
        for k in ('experiments','paths','branches','failures','common','errors','first','observation','missing'):
            a=result.get(k)
            if not a:continue
            if isinstance(a,list):
                first=next((x for x in a if isinstance(x,dict) and x.get('passed') is False),a[0])
            else:first=a
            break
    if not first:
        first={k:v for k,v in result.items()if isinstance(v,(str,int,float,bool))}
    return first,digest([item.get('experiment'),item.get('basis'),result])


def category(section,contract=None):
    if section in ('properties','scenarios'):return 'logic'
    if section in ('operating_limits','sized_electrical','electrical','loading'):return 'load'
    if section in ('time_bands','short_limit','adjacent_protections','ct_circuits','voltage_limits','pair_limits'):return 'protection'
    if section in ('failure_cases','input_demand','wire_proof'):return 'paths'
    if section in ('timing_couplings','command_limits','measured_windows','timer_choices',
                   'timer_inputs','timer_port_events','timer_sets'):return 'time'
    if section in ('external','interface_roles','instrument_channels','withdrawal_pairs'):return 'boundary'
    if section in ('global_contacts','inline_terms','memory_paths'):return 'paths'
    if section in ('limit_checks','separation','allocation','load_envelope'):return 'hardware'
    if not contract:return 'unresolved'
    kind=contract['kind']
    method=contract.get('method')
    if kind in ('current','ac_reserve'):return 'load'
    if kind in ('protection_pair','transformer_burden'):return 'protection'
    if kind=='timer_input':return 'time'
    if kind=='function_trace':return 'trace'
    if kind in ('future_conflict','contrast','ownership'):return 'logic'
    if kind in FORMAL or method in ('event_response','state_reset'):return 'logic'
    if kind in POWER or kind=='supply_state':return 'supply'
    if kind in INTERFACE:return 'boundary'
    if method in STATIC:return 'basis'
    if method in CIRCUIT:return 'protection'
    if method in ('command_windows','pulse_duration'):return 'time'
    if kind in ('pulse','pulse_order'):return 'logic'
    if kind=='mount_span':return 'hardware'
    if kind in ('loss','capacity') or method in ('all_contacts','common_paths'):return 'paths'
    if kind=='independent':return 'supply'
    if kind=='pickup' or method in ('physical_status','alternatives'):return 'hardware'
    return 'unresolved'


def explain(topic,contract,observed,first,data):
    """Return a conditional diagnosis. Never rewrite the owner's criterion."""
    details={}
    kind=category(topic,contract)
    hint,eligible=ACTIONS[kind]
    if contract and contract['kind']=='mount_span':
        pack=observed.get('packing')or {}
        bound=pack.get('fixed_banks')or {}
        if bound.get('ruled_out'):
            details['fixed_banks']=dict(required_mm=bound['lower_mm'],available_mm=pack['available_mm'],
                                        deficit_mm=bound['deficit_mm'])
            hint=('При той же разбивке контактов нижняя граница '+str(bound['lower_mm'])+
                  ' мм. Доступно '+str(pack['available_mm'])+
                  ' мм. Одна замена реле не поможет. Проверьте другой способ реализации или размещение.')
            return kind,hint,None,details
    if contract and contract['kind']=='timer_input':
        from .panel_timer_screen import retry_screen
        screen=retry_screen(contract,observed,data)
        if screen:
            details['timer_screen']=screen
            return kind,screen['action'],not screen['locked'],details
    if contract and contract['kind']=='future_conflict' and observed.get('fit')=='unsat':
        from . import formula as F
        start,delay,minimum=(observed[k] for k in ('at_ms','shift_ms','min_exclusive_ms'))
        guards=sorted(F.names(F.parse(contract['unless']))) if contract.get('unless') else []
        # A guard computed in the design can change with the implementation.
        # Only the numerical contradiction under the stated guard is invariant.
        kind='conflict'
        eligible=False
        details['bounds']=dict(start=start,after=start+minimum,latest=start+delay,
            earliest_tick=start+int(minimum)+1,exception=contract.get('unless'),guards=guards)
        hint=('В опыте '+observed['case']+' при пуске '+observed['output']+' в '+str(start)+
              ' мс конец команды требуется позже '+str(start+minimum)+' мс и не позднее '+
              str(start+delay)+' мс. При тех же условиях подбор аппарата не поможет. '+
              'Разделите допустимые режимы или согласуйте момент пуска и правило отмены.')
    elif contract and contract['kind']=='function_trace':
        details['causes']=['contract_results.'+name for name in observed.get('counterexamples',[])
                           if name!=contract['id']]
        details['causes']+=['diagnosis.'+name for name in observed.get('active_findings',())
                            if not name.startswith('criterion.')]
        if details['causes']:
            hint='Сначала разберите причины по '+contract['output']+' и повторите контроль всей цепочки.'
    elif topic=='withdrawal_pairs':
        hint=('При исключении этих сигналов разные обязательные действия получают одинаковую предысторию. '+
              'Подтвердите доступный сигнал на границе или замену источника. Это опыт с исключением сигнала.')
    elif topic=='global_contacts':
        contacts=data.get('global_contacts',{})
        if contacts.get('unpowered') and contacts.get('paths_consistent') and not contacts.get('errors'):
            kind='supply'
            eligible=False
            details['unpowered']=sorted(contacts['unpowered'])
            hint=('У '+str(len(details['unpowered']))+' выходов отсутствует назначение питания. '+
                  'Проверьте источник и возврат в формальной модели. Совпадение напряжения не подтверждает подключение.')
    elif topic=='timer_inputs' and isinstance(first,dict):
        hint='Проверьте длительность входа и паузы по конкретному режиму таймера. Изменение выходной выдержки само по себе вход не удлиняет.'
    elif topic=='timer_sets':
        hint='Проверьте длительность совместно для отправителя и получателя с учётом допусков. Меняйте сочетание или класс приборов.'
    elif topic=='timer_port_events' and isinstance(first,dict):
        hint={'maintained':'Проверьте режим с удержанием после снятия сигнала или измените логику удержания.',
              'power_reset':'Сравните провал питания с требуемой паузой для сброса. Нужен доказанный способ сброса либо другое исполнение.',
              'rearm':'Проверьте повторный взвод по фронту и запрет самозапуска при сохранённом уровне.'}.get(first.get('kind'),hint)
    return kind,hint,eligible,details


def plans(it,data,failed):
    """Identify the actual predecessor cone, independent of display order."""
    from .panel_project import formal_index
    index,links,owners=formal_index(it)
    reverse=defaultdict(set)
    for src,destinations in links.items():
        for dst in destinations:reverse[dst].add(src)
    contracts={x['id']:x for x in it.get('contracts',[])}
    observations={x['id']:x.get('result') or {} for x in data.get('contract_results',[])}
    found={x['id']:x for x in data.get('findings',[])}
    automatic=set(data.get('logic',{}))
    from .panel_timer_screen import shared_refusal
    from . import formula as F
    immediate={}
    for mod in it.get('modules',()):
        for name,q in mod.get('logic',{}).items():
            group={kind:sorted(F.names(F.parse(q[kind]))) for kind in
                   ('expr','intent','required','admit','reset','given','must','expression','unless') if q.get(kind)}
            if q.get('supply'):group['supply']=[q['supply']]
            immediate[name]=group
    # Only common *hardware* can justify an indirect local retry. Two
    # independent relays responding to a common signal are not one failure.
    assigned=defaultdict(set)
    siblings=defaultdict(set)
    by_input=defaultdict(set)
    for contact in data.get('wire_contacts',[]):
        owner=contact.get('owner')
        signal=contact['output']
        if not owner or signal not in automatic:continue
        assigned[signal].add(owner)
        siblings[owner].add(signal)
        by_input[contact['drive']].add(signal)
    # A primary contact may only supply the coils of several repeaters.
    # Trace the actual pickup lead to their contacts instead of stopping at a
    # source with no row in wire_contacts.
    first_stage=defaultdict(list)
    for r in data.get('group_usage',()):
        if not r.get('feeds'):continue
        origin=r['owner']
        first_stage[origin].append(r)
        for coil in r['feeds']:
            for signal in list(siblings.get(coil,())):
                siblings[origin].add(signal)
                assigned[signal].add(origin)
    out=[]
    for target,v in sorted(failed.items()):
        family,_,key=target.partition('.')
        contract=contracts.get(key) if family=='contract_results' else None
        topic=found.get(key,{}).get('section',family) if family=='diagnosis' else family
        kind,hint,eligible,details=explain(topic,contract,observations.get(key,{}),v.get('first'),data)
        if family=='nominal':
            kind=v['category']
            hint,eligible=ACTIONS[kind]
            details.update(definition=v.get('definition'),objective=v.get('objective'))
            if key.startswith('transfer.'):
                hint='Сверьте питание обратной связи и цепи получателя. Проверьте отдельную группу аппарата без изменения условия команды.'
                details['transfer']=v.get('first')
            if kind=='time':
                hint='Проверьте путь до получателя, задержки аппаратов и границу следующего события. Сохраните исходную отметку.'
            elif kind=='conflict':
                hint='В один момент требуются противоположные уровни. Сверьте условия и приоритет команд. Перебор аппаратов не устранит противоречие.'
        if family=='diagnosis':
            related=shared_refusal(key,contracts,observations,data)
            if related:
                eligible=False
                details.update(related)
                hint=('Все наблюдаемые отклонения совпадают с именными проверками. '
                      'Варианты при тех же входах и характеристиках уже исключены. '
                      'Проверьте условия пуска либо другой класс исполнения.')
        observed=observations.get(key,{}) if contract else {}
        timing_event=bool(contract and contract.get('method')=='event_response')
        affected_sources=observed.get('first_failed',[]) if timing_event else ()
        fit=next((row for row in data.get('time_fit',[])if key=='delay.'+row['source']+'.'+row['sink']
                  or row['source'] in affected_sources),None)
        if fit:
            kind='time'
            details['clock']='diagnosis.delay.'+fit['source']+'.'+fit['sink']
            details['window']=dict(bounds=fit.get('sampled_bounds'),strict=fit.get('tight',[]),refs=fit.get('refs',[]))
            details['first_corner']=next((r for r in data.get('corner_disagreements',())
                if (r['source'],r['sink'])==(fit['source'],fit['sink'])),None)
            if fit['current'].get('including_spread')=='unsat':
                hint='С допуском уставки нет. Проверьте другой класс приёмника или обоснование границ. Seed не изменит допуск.'
                eligible=True
            elif timing_event:hint,eligible=ACTIONS['time']
        if fit and fit['current'].get('sampled_fit')=='unsat':
            lo,hi=fit['sampled_bounds']
            hint=('Для текущей пары минимальная расчётная уставка '+str(fit['current']['minimum_ms'])+
                  ' мс. В сценариях допустимо '+str(lo+1)+'…'+str(hi-1)+
                  ' мс. Сверьте источник ограничений и исполнение получателя. Изменение seed не расширяет интервал.')
            eligible=None
        # Compute from the failing receiver first. A shared quotation alone
        # never proves a dependency. Use source IDs as hints only if unresolved.
        seeds={'logic.'+s for s in v['signals'] if s in automatic}
        seeds.update('logic.'+s for s in details.get('unpowered',[]) if s in automatic)
        if fit:
            seeds.update('logic.'+k for k in (fit['source'],fit['sink']) if k in automatic)
        if contract:
            if contract.get('output') in automatic:seeds.add('logic.'+contract['output'])
            if contract['kind']=='contrast':
                unexpected=observed.get('unexpected') or [p['signal']for p in contract['observations']]
                seeds.update('logic.'+p for p in unexpected if p in automatic)
                details['intervention']=sorted({p['input']for p in contract['changes']})
            elif contract['kind']=='loss':
                seeds.add('logic.'+contract['output'])
                seeds.update('logic.'+n for n in by_input[contract['drive']])
            elif timing_event:
                seeds.update('logic.'+n for n in affected_sources if n in automatic)
            elif contract['kind']=='event_order' and found.get('criterion.'+key,{}).get('signals'):
                seeds.update('logic.'+signal for signal in found['criterion.'+key]['signals'])
            elif contract['kind']!='timer_input' or contract.get('output') not in automatic:
                # An input pulse belongs to its receiver. Other expectations
                # in the same scenario are not causal dependencies.
                seeds.add('contracts.'+key)
        if family in ('scenarios','properties'):seeds.add(target)
        if family=='nominal' and key.startswith(('reference.','actual.')):
            seeds.add('properties.'+key.partition('.')[2])
        if family=='nominal' and key.startswith('cases.'):
            seeds.add('scenarios.'+key.partition('.')[2])
        seen=set(seeds)
        stack=list(seeds)
        while stack:
            node=stack.pop()
            for src in reverse[node]:
                if src not in seen and src in index:
                    seen.add(src)
                    stack.append(src)
        focus={s[6:]for s in seen if s.startswith('logic.') and s[6:] in automatic}
        origin={k for r in v['refs'] for k in owners.get(r,[]) if k in index}
        hints=sorted({s[6:] for s in origin if s.startswith('logic.')} - focus)
        # Resource sharing can affect a failure outside the directed signal cone.
        inputs={s[7:]for s in seen if s.startswith('inputs.')}
        if contract:
            inputs.update(contract[k]for k in ('drive','input','second') if k in contract)
        groups={z for s in focus for z in assigned[s]}
        shared={n for z in groups for n in siblings[z]} - focus
        targets=sorted(s[6:] for s in seeds if s.startswith('logic.') and s[6:] in automatic)
        # The part of the circuit to inspect is deliberately smaller than the
        # replay set. A shared input alone does not identify a failed device.
        owners_lost=sorted({p.get('owner') for p in observed.get('experiments',[]) if isinstance(p,dict)
                            and p.get('owner') and p.get('passed') is False}) if contract and contract['kind']=='loss' else []
        if key=='common' and family=='diagnosis' and v.get('first') in siblings:
            owners_lost=[v['first']]
        if kind=='supply' and contract and 'second' in contract:
            # One familiar designation can hide different branches or profiles.
            # Match both endpoints and the exact start condition.
            pair={contract['input'],contract['second']} if 'input' in contract else set()
            policies=[p for p in (data.get('decision_limits') or {}).get('source_policies',())
                      if p['rail'] in pair and p['source_cases'][0]==contract.get('profile')
                      and v.get('first') in p['start_shared'] and p['network_matches'] and any(
                        {row['first'],row['second']}==pair and row['profile']==contract['profile']
                        and v['first'] in row['shared'] for row in observations.get(p['test'],{}).get('channels',()))]
            if policies:
                details['source_policies']=policies
                blocked=[p for p in policies if p['matches'] is False]
                if blocked:
                    details['excluded']=[dict(method=p['method'],ref=p['ref'],conditions=p['conflict']) for p in blocked]
                    excluded=', '.join(sorted({k for p in blocked for k in p['conflict']}))
                    hint=('Общий аппарат '+str(v['first'])+' при пуске. Исключённые способы нарушают '+excluded+
                          ' по '+policies[0]['ref']+'. Проверьте другой независимый путь с сохранением разрешения пуска.')
        if owners_lost:
            details['failed_owners']=owners_lost
            details['inspection']=sorted({x for owner in owners_lost for x in siblings[owner]})
            steps=[r for owner in owners_lost for r in first_stage.get(owner,())]
            feed={k:r['owner'] for r in steps for k in r['feeds']}
            if steps:
                details['pickup']=[dict(owner=p['owner'],input=p['drive'],rail=p.get('source'),group=p.get('group'),
                     leads=p.get('contacts',[]),coils=p['feeds'],assigned=p.get('assigned')) for p in steps]
            details['connections']=[dict(owner=p['owner'],source=p['drive'],output=p['output'],contact=p.get('id'),
                                         pair=p.get('pins'),**({'pickup':feed[p['owner']]} if p['owner'] in feed else {}))
                                   for p in data.get('wire_contacts',[]) if p.get('owner') in owners_lost or p.get('owner') in feed]
        else:
            details['inspection']=targets
        details['regression_count']=len(focus|shared)
        details['immediate']={s:immediate[s] for s in details['inspection'] if immediate.get(s)}
        out.append(dict(target=target,category=kind,policy_can_affect=eligible,action=hint,
                        refs=v['refs'],first=v.get('first'),witness=v.get('witness'),
                        time_fit=fit['current'] if fit else None,guards=fit['guards'] if fit else [],
                        targets=targets,direct=sorted(focus),shared=sorted(shared),related=hints,
                        sources=sorted(inputs),nodes=sorted(seen & set(index)),**details))
    return out


def different_options(before,after,signals):
    from .panel_search import LOCAL
    from .panel_rules import policy
    old,new=(policy(t['settings']) for t in (before,after))
    keys={k for k in set(old)|set(new) if old.get(k)!=new.get(k)}
    for name in signals:
        prev=before.get('regions',{}).get(name,{})
        next_=after.get('regions',{}).get(name,{})
        keys.update(k for k in LOCAL if prev.get(k,before['settings'].get(k))!=next_.get(k,after['settings'].get(k)))
    return sorted(keys)
