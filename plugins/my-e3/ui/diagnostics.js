/* Read-only drilldown. A summary cell represents named observations, not certification. */
const usageRole={outside:'Вне шкафа',passive:'Транзит',read:'Чтение',send:'Команда',tap:'Транзит с чтением',duplex:'Обмен'};
function futureDetail(r){
 if(!r.base)return note(r.reason||'Нет результата опыта',true);
 const limit=r.at_ms+r.min_exclusive_ms;
 const text=r.fit==='unsat'?'Эти два условия одновременно невыполнимы.':
   r.fit==='sat'?'Для указанной длительности существует допустимый момент снятия.':'Вывод пока невозможен.';
 const label=x=>x==null?'—':x?'Вкл.':'Откл.';
 const stop=r.alternate.edges.find(x=>!x.value);
 return linksFor([r.output])+chip(r.case,'quickCase',r.case)+
  format({'Одинаковое прошлое':r.same_prefix?'Да':'Нет','Первый вход':r.input+' · '+ms(r.at_ms),
    'Второй вход':r.second+' · '+ms(r.end_ms),'Разница':ms(r.shift_ms)})+
  split('Два продолжения',table(['Входы','До пуска','В '+num(r.end_ms)+' мс'],[
   tr([mono(r.input),str(label(r.base.was)),str(label(r.base.at_competitor))]),
   tr([mono(r.input+' + '+r.second),str(label(r.alternate.was)),str(label(r.alternate.at_competitor))])]))+
  split('Когда можно снять команду',table(['Условие','Время снятия'],[
   tr([str('Минимум импульса'),mono('> '+ms(limit))]),
   tr([str('Немедленный запрет'),mono('≤ '+ms(r.end_ms))]),
   tr([str('В опыте'),str(stop?ms(stop.t):'К этому моменту не снята')])]))+
  note(r.reason||text,r.fit==='unsat')+sub(r.scope)
}
const missingCase={source_link:'Связь формулы и испытания с одним пунктом',circuit:'Рабочая электрическая ветвь',
  execution:'Выполненный опыт',known_input_edge:'Подтверждённое изменение входа',
  local:'Совпадение таблицы состояний',direct_checks:'Прямое испытание',both_expected_levels:'Два однозначных уровня',
  interactions:'Доказательство всех стыков',implementation:'Подтверждение исполнения',transition:'Изменение выхода',
  uncertainty:'Определённость измерения',failed_joint_check:'Разбор совместного отказа',delivery:'Доставка команды',
  path:'Проводимость и выбор аппаратуры',timer_execution:'Исполнение таймера',timing:'Запас по времени',
  common_paths:'Общие пути питания',energized:'Срабатывание',supply_or_proof:'Замкнутое питание'};
function caseEvidence(r){
 const item=src[r.origin],level=x=>x==null?'—':x?'1':'0';
 let h=linksFor([r.signal])+chip(r.origin,'basis',r.origin)+(r.case?chip(r.case,'quickCase',r.case):'');
 if(item)h+=split('Основание'+(item.row?' · строка '+item.row:''),div(esc(item.text),'excerpt'));
 h+=split('Формула',mono(r.formula));
 if(r.missing?.includes('source_link'))return h+note('У функции или у сценария нет прямой привязки к этому пункту.',true);
 if(r.aspect==='specified')h+=table(['Уровень','Сценарии'],['0','1'].map(v=>tr([mono(v),
     (r.observations?.[v]||[]).slice(0,6).map(x=>chip(x,'quickCase',x)).join('')||sub('Нет')])));
 if(r.aspect==='initial'&&r.inputs)h+=table(['Вход','Задание','t = 0'],r.inputs.map(x=>tr([mono(x.signal),
     str(({default:'Допущение',step:'Явно',plant:'Привод',unspecified:'Пропуск'})[x.kind]),mono(x.uncertain?'?':level(x.level))])));
 if(r.aspect==='wiring'&&r.branches)h+=format({'Питание':r.source,'Возврат':r.back,'Число групп':r.points,'Сочетаний':num(r.rows)})+
   table(['Ветвь','Группы','Логика'],r.branches.map(x=>tr([mono(x.branch),val(x.contacts),test(x.equivalent)])));
 if(r.aspect==='trace'&&r.edges)h+=format({'Выход':r.target||'Внутренний','Точек':r.checks,'Передано команд':r.sent})+
   table(['Момент, мс','Выход'],r.edges.map(x=>tr([val(x.t),mono(level(x.level))])));
 if(r.aspect==='mandatory')h+=format({'Момент':ms(r.t),'Ожидается':level(r.expected)})+
   (r.expressions||[]).map(x=>div(mono(x),'evrow')).join('');
 if(r.aspect==='revision')h+=format({'Сверка при импорте':r.input_compared?'Да':'Нет','Поправки':r.actual_basis?.join(' · ')||'—',
   'Ожидают решения':(r.pending||[]).length+(r.proposed||[]).length});
 if(r.aspect==='deadline'&&r.start!=null)h+=format({'Вход':r.trigger+' = '+level(r.input_level),'Фронт':ms(r.start),
   'Проверка':ms(r.t),'Времени на реакцию':ms(r.available_ms),'Выход изменился':r.first_change==null?'—':ms(r.first_change)})+
   (!r.aligned?.length?note('К этому моменту не привязан точный срок из именного условия.',true):linksFor(r.aligned));
 if(r.aspect==='complete')h+=format({'Сценариев':r.checks,'Требуемые уровни':r.levels?.join(', ')||'—','Проверено стыков':(r.joins-r.open_links.length)+' / '+r.joins})+
   (r.counterexamples||[]).map(k=>chip(k,'named',k)).join('')+
   (r.open_ports?.length?split('Открытые внешние стыки',mono(r.open_ports.join(' · '))):'')+
   (r.upstream_gaps?.length?split('Нет подтверждения участка',linksFor(r.upstream_gaps)):'')+
   (r.physical_gaps?.length?split('Исполнение по цепи',linksFor(r.physical_gaps)):'')+
   (r.other_findings?.length?split('Есть встречный пример',linksFor(r.other_findings)):'')+
   (r.uncertain_inputs?.length?split('Неподтверждённые входы',linksFor(r.uncertain_inputs)):'')+
   (r.active_findings?.length?split('Связанные замечания',mono(r.active_findings.join(' · '))):'');
 if(r.aspect==='alternatives')h+=table(['Прибор','Мин, мс','С учётом стенда'],r.alternatives.map(x=>tr([
   mono(x.article),val(x.minimum_ms),x.excluded?.length?sub(x.excluded.map(titleReason).join(', ')):
     test(x.sampled_fit==='absent'||x.sampled_fit==='unknown'?null:x.sampled_fit==='sat')])))+
   (r.sampled_bounds?format({'Стенд, мс':r.sampled_bounds.join(' … ')}):'')+
   (existsTab('schedule')?btn('Ограничения пары','jump','schedule|fit'):'');
 if(r.missing?.length)h+=split('Не подтверждено',r.missing.map(x=>div(esc(missingCase[x]||x),'evrow')).join(''));
 return h+(r.scope?sub(r.scope):'')
}
function explainMeasurement(t){
 const r=t.result;if(!r)return '';
 if(t.kind==='future_conflict')return futureDetail(r);
 if(t.kind==='function_trace')return caseEvidence(r);
  if(t.kind==='pulse_order'&&r.orders)return format({'Опыт':r.case,'Сигнал':r.output,'Опережение':ms(r.shift_ms),
     'Непрерывно дольше':ms(r.min_exclusive_ms),'Отмена':r.unless||'—'})+
     table(['Раньше','Команда, мс','Длина, мс','Итог'],r.orders.flatMap(o=>o.segments.length?
      o.segments.map(s=>tr([mono(o.first||'Вместе'),mono(s.start+' … '+(s.end??'…')),val(s.width_ms),s.cancelled&&s.passed?pill('Отмена'):test(s.passed)])):
      [tr([mono(o.first||'Вместе'),sub(o.passed?'Пуска нет':'Нет измерения'),sub('—'),test(o.passed)])]))+
      r.orders.filter(o=>o.violation?.reason==='live_during_cancel').map(o=>note('Выход активен при отмене · '+ms(o.violation.t),true)).join('')+note(r.scope);
  if(t.kind==='event_order'&&r.orders)return format({'Опыт':r.case,'Сигналы':r.signals.join(' · '),
    'Опережение':ms(r.shift_ms),'Контроль':ms(r.at_ms)+(r.at_ms===r.until_ms?'':' … '+ms(r.until_ms)),
    'Условие':r.must})+(r.sensitive?note('Итог зависит от порядка фронтов.',true):'')+
    (t.outputs?.length?split('Выход с отклонением',linksFor(t.outputs)):'')+
    table(['Раньше','Первое отклонение','Итог'],r.orders.map(v=>tr([mono(v.first||'Вместе'),str(v.reading.t==null?'—':ms(v.reading.t)),test(v.passed)])))+
    r.orders.filter(v=>v.contrast).map(v=>{
      const c=v.contrast;
      return split('Раньше '+v.first+' · '+ms(c.at_ms),sub(c.same_inputs?'К этому моменту все входы совпадают.':'Входы в этот момент различаются.')+
       table(['Функция','Вместе',String(c.before_ms),String(c.at_ms),'Сброс'],c.signals.map(x=>
         tr([mono(x.signal),val(x.base),val(x.early),val(x.now),x.reset==null?sub('—'):val(+x.reset)])))+
       sub('«Вместе» — при одновременных командах. Время в мс. Сброс рассчитан по формуле в момент отклонения.')+
       (c.total>c.signals.length?sub('Показано '+c.signals.length+' из '+c.total):''))
    }).join('')+
    rows('Изменения выходов',r.orders,v=>div(mono(v.first||'Вместе')+' '+(v.changes.map(x=>mono(x.t+' · '+x.signal+' = '+x.value)).join('<br>')||sub('Без переключений'))+
    (v.total>v.changes.length?sub('Первые '+v.changes.length+' из '+v.total):'')+(v.aligned===false?note('Расхождение с формулой',true):''),'evrow'))+note(r.scope);
 if(['supply_range','transformer_burden','protection_pair','open_feeder','pe_route','galvanic','inlet_breaker','sections'].includes(t.kind))return protectionReading(t,r);
 if(t.kind==='history_pair')return historyWitness(r);
 if(t.kind==='mount_span')return mountSummary(r)+(existsTab('ownership')?btn('Разобрать состав','mountPick',t.id):'');
 if(t.kind==='ac_reserve')return format({'Аппарат':r.service,'Запрошенный запас':num(r.required_a,3)+' А','Худший режим':r.worst?.case||'—','Полюс':r.worst?.pole||'—','Остаток, А':num(r.worst?.delta,4),'Нет расчёта':r.missing.join(', ')||'—'})+(r.worst?btn('Баланс фаз','acMode',r.worst.case):'')+note(r.scope);
 if(t.kind==='pulse'&&r.segments)return format({'Сигнал':r.output,'Строго дольше':ms(r.minimum_exclusive_ms),'Завершено':r.completed,
   'Самый короткий':r.shortest_ms==null?'—':ms(r.shortest_ms),'Самый длинный':r.longest_ms==null?'—':ms(r.longest_ms)})+
   table(['Сценарий','Пуск','Снятие','Δt, мс','Итог'],r.segments.map(v=>tr([mono(v.case),val(v.start),val(v.end),val(v.width_ms),
       v.cancelled&&v.passed?pill('Отменено'):test(v.passed)])))+
   (r.unknown.length?note('Нет завершённого опыта · '+r.unknown.join(', '),true):'')+note(r.scope);
 if(t.kind==='feed_origin')return format({'Ветвь':r.service,'Секция':r.expected,'Исходное питание':r.live?'Есть':'Нет'})+
    (r.reason?note(r.reason):'')+rows('Рабочие полюса',r.paths||[],p=>div(mono(p.origin+' → '+p.via+' → '+p.end)+' '+test(p.passed)+
      '<br>'+sub(p.edges.join(' → ')),'evrow'))+rows('После отключения',r.cuts||[],p=>div(mono(p.device)+' '+test(p.dead,'Обесточено','Потенциал остался'),'evrow'))+note(r.scope);
 if(t.kind==='local_residual')return format({'Ветви':r.feeders,'Общие УДТ':r.common.join(', ')||'Нет','Нет ветви':r.missing.join(', ')||'—'})+
    table(['Назначение','Ожидание','Действие','Итог'],r.branches.map(p=>tr([mono(p.service),str(p.expected==='local'?'Местное УДТ':'Без УДТ'),str(p.targets.join(', ')||'—'),test(p.passed)])))+note(r.scope);
 if(t.kind==='audit'){
  const pair=(D.timing_couplings||[]).find(v=>r.first_failed?.includes(v.source));
  const link=pair&&existsTab('schedule')?split(pair.source+' → '+pair.sink,
   table(['Действие, мс','Выдержка, мс','Запас, мс','Ответ'],pair.trials.map(v=>tr([val(v.producer_ms,4),val(v.receiver_ms,4),val(v.reserve_ms,4),test(v.responded)])))+btn('Показать интервалы','jump','schedule|order')):'';
  return (r.checked!=null?format({'Совпало':r.positive,'Расхождений':r.failed,'Нет данных':r.pending}):'')+
   (r.first_failed?.length?note(r.first_failed.join(', '),true):'')+(r.first_open?.length?note('Открыто · '+r.first_open.join(', ')):'')+
   link+(r.scope?sub(r.scope):'')
 }
 if(t.kind==='usage')return format({'Стык':r.id,'Ожидалось':usageRole[r.expected],'Модель':usageRole[r.role]})+
    (r.targets?.length?split('Кто читает',linksFor(r.targets)):'')+(r.affected?.length?split('На что влияет',linksFor(r.affected)):'')+div(sub(r.scope||''),'measureCard');
 if(t.kind==='current'&&r.worst)return format({'За пределом':r.failed+' / '+r.used,'Режим':[r.worst.area,r.worst.mode,r.worst.profile].join(' · '),'Цепь':r.worst.line+' · '+r.worst.pole,'Запас':num(r.worst.delta,3)+' А'});
 if(t.kind==='independent')return format({'Режим':r.profile,'Оба питания':r.first+' · '+r.second,'Разрывов':r.tested})+
  (r.common.length?split('Общие причины потери',r.common.map(k=>div(mono(k),'evrow')).join('')):'');
 if(t.kind==='pickup')return format({'Источник':r.source,'Нет рабочего тока':r.missing_current,'Нет пусковых данных':r.missing_peak});
 if(t.kind==='phase')return format({'Ветвь':r.service,'Задано':r.expected.join(', '),'В схеме':r.actual.join(', ')});
 if(t.kind==='supply_state')return format({'Вход':r.input,'Режим':r.profile,'Состояние':r.actual==null?'Не определено':r.actual?'Есть питание':'Нет питания'});
 return ''
}
// Every caption comes from the stored result, never from a criterion number.
// Keep the supplied quotation, the result of a check and the item status separate.
function modelGrade(v,history=false){
 return history?pill('История'):v===true?pill('✓ Совпало','good'):v===false?pill('× Расхождение','bad'):pill('? Нет данных','alert')
}
function mismatchCaption(t){
 const r=t.result||{};
 if(t.passed!==false)return '';
 const first=Array.isArray(r.failed)?r.failed[0]:null;
 if(t.kind==='timer_input'&&first){
   if(r.aspect==='maintained'&&first.channel)return 'Для удержания '+r.output+' нужен активный вход '+first.channel+'. Сценарий снимает сигнал с этого входа.';
   const n=first.ms??first.observed;
   const moment={high:'Длительность SET',low:'Пауза перед SET',power_reset:'Перерыв питания',ready:'Время до пуска'}[r.aspect];
   if(moment&&Number.isFinite(n)&&Number.isFinite(first.minimum))return moment+' у '+r.output+' составляет '+ms(n)+'. Минимум '+ms(first.minimum)+'.';
 }
 if(t.kind==='current'&&r.worst?.delta!=null&&r.worst.delta<0)
   return r.worst.line+' · '+r.worst.pole+'. Ток превышает предел на '+num(-r.worst.delta,3)+' А.';
 if(t.kind==='usage'&&r.expected&&r.role)
   return r.id+'. Требование — '+(usageRole[r.expected]||r.expected).toLowerCase()+'. В модели — '+(usageRole[r.role]||r.role).toLowerCase()+'.';
 if(t.kind==='independent'&&r.common?.length)
   return r.first+' и '+r.second+' зависят от общих элементов. Первый из них — '+r.common[0]+'.';
 if(t.kind==='event_order'&&r.orders){
   const item=r.orders.find(o=>o.passed===false);
   if(item)return r.case+'. '+(item.first?'Первым поступает сигнал '+item.first+'.':'Команды поступают одновременно.')+(item.reading?.t!=null?' Расхождение на '+ms(item.reading.t)+'.':'');
 }
 if(t.kind==='audit'&&r.first_failed?.length)return 'Проверка выявила расхождение в '+r.first_failed[0]+'.';
 if(t.kind==='supply_range'&&r.field==='passes_range'){
   const v=r.rows?.find(p=>p.passes_range===false);
   if(v&&[v.lo,v.hi,v.catalog_min,v.catalog_max].every(Number.isFinite))return v.id+'. В модели '+num(v.lo)+'…'+num(v.hi)+' В. По каталогу '+num(v.catalog_min)+'…'+num(v.catalog_max)+' В.';
 }
 if(t.kind==='protection_pair'&&r.field==='long_time_reserve'){
   const v=r.rows?.find(p=>p.long_time_reserve===false);
   if(v&&[v.i_up,v.i_down].every(Number.isFinite))return 'Нет запаса между уставками. '+v.upstream+' — '+num(v.i_up)+' А. '+v.downstream+' — '+num(v.i_down)+' А.';
 }
 if(t.kind==='loss'){
  const m=r.experiments?.find(v=>v.passed===false);
  if(m?.observation?.case)return 'Сценарий '+m.observation.case+'. Условие нарушено при потере '+m.owner+'.'
 }
 if(t.kind==='future_conflict'&&r.case&&r.output&&r.earliest_conflict!=null)
    return r.case+' · '+r.output+'. Первый конфликт на '+ms(r.earliest_conflict)+'.';
 if(t.kind==='function_trace'&&r.signal&&r.active_findings?.length)
    return 'Не все проверки функции '+r.signal+' прошли. Открытых замечаний по функции — '+r.active_findings.length+'.';
 return t.title||t.id
}
function firstCheck(rows){
 const active=rows.filter(x=>!x.retired);
 const t=active.find(v=>v.passed===false)||active.find(v=>v.passed==null);
 if(!t)return '';
 const r=t.result||{},failed=t.passed===false;
 let moments='';
 if(t.kind==='timer_input'&&Array.isArray(r.failed)&&hasSection('scenarios')){
   moments=orderedTimerChecks(r).slice(0,3).map(([entry,pass],index)=>{
     if(pass!==false)return '';
     const key=t.id+'~'+index,point=restoreMeasurement(key);
     if(!point)return '';
     return chip(entry.case+' · '+ms(point.cursor.time),'clauseTime',key)
   }).join('')
 }
 const label=failed?mismatchCaption(t):t.title;
  return div('<div class="reason">'+esc(label)+'</div>'+(moments?div(moments,'measureTimes'):''),failed?'observed failReason':'observed')
}
const statusKey={operating:['◎','Граница расчёта'],wrong:['×','Расхождение'],open:['?','Не хватает данных'],right:['✓','Совпало'],absent:['–','Нет проверки'],review:['↺','Пересмотр'],past:['·','История']};
function statusNote(k){
 if(M.operating?.criterion===k)return chip('Граница расчёта','jump','rated|ratedSelection');
 const r=M.assessment?.[k];if(!r)return '';
 const tone=r.status==='wrong'?'bad':r.status==='right'?'good':'alert';
 const more=[r.in_review&&r.status!=='review'?'На пересмотре':'',r.matched?.length?'Совпало '+r.matched.length:'',r.failed?.length?'Расхождений '+r.failed.length:'',r.open?.length?'Нет данных '+r.open.length:'',r.audit_only?'Только общая проверка':''].filter(Boolean);
 return div(pill(statusKey[r.status][1],tone)+' '+sub(more.join(' · ')),'evrow')
}
function matrixBoard(applied){
 const groups=new Map();
 for(const item of applied)if(!item.retired){
  if(!groups.has(item.ref))groups.set(item.ref,[]);
  groups.get(item.ref).push(item)
 }
 const rows=M.criteria.map(q=>{
  const list=groups.get(q.id)||[],failed=list.filter(v=>v.passed===false),pending=list.filter(v=>v.passed==null);
  const info=M.assessment?.[q.id]||{};
  const kind=M.operating?.criterion===q.id?'operating':info.status||(M.proof?.[q.id]?.active===false?'past':failed.length?'wrong':pending.length?'open':list.length?'right':'absent');
  const title=q.text.replace(/\\/g,'').split('\n')[0].replace(/^\s*\d+[.)]\s*/,'').trim();
  const names=uniq(list.map(t=>t.title).filter(Boolean));
  const label=kind==='operating'?'Только номинальный режим. Оборудование исправно.':q.title||(title.length>120&&names.length&&names.join(' · ').length<title.length
    ?(names.length>1?'Проверки · ':'Проверка · ')+names.join(' · '):title);
  return {q,kind,list,title,label,failed,pending,info}
 });
 const count=k=>rows.filter(r=>r.kind===k).length;
 const pick=opts.grade||'all',choose=(k,n)=>btn(n,'focusGrade',k,(pick===k?'on ':'')+k);
 const supplementary=[...(M.operating?[]:[['in_review','↺ В очереди']]),['concurrent','* Замечания диагностики'],['audit_only','○ Только общая проверка']];
 const controls=choose('all','Все · '+rows.length)+Object.entries(statusKey).filter(([k])=>count(k)).map(([k,v])=>choose(k,v.join(' ')+' · '+count(k))).join('')+
   supplementary.map(([key,label])=>{const n=rows.filter(o=>o.kind!=='past'&&o.info[key]).length;return n?choose(key,label+' · '+n):''}).join('');
 const active=rows.filter(r=>(pick==='all'||r.kind===pick||r.kind!=='past'&&supplementary.some(([k])=>pick===k&&r.info[k]))&&(!query||match(r.q)||match(r.list)));
 const counter=(n,cls)=>'<span class="score '+(n?cls:'empty')+'">'+(n||'·')+'</span>';
 const summary=(q,kind,title)=>q.id+' · '+title+' · '+statusKey[kind][1];
 const cells=active.map(({q,kind,list,title,label,failed,pending,info})=>{
   const ok=list.filter(t=>t.passed===true).length;
   const note=[info.in_review&&kind!=='review'?'Основание пересматривается':'',info.concurrent?'Есть отдельные замечания диагностики':info.audit_only?'Только общая проверка':''].filter(Boolean).join(' · ');
   const hint=summary(q,kind,title)+' · Совпали '+ok+' · Расхождений '+failed.length+' · Нет данных '+pending.length+(note?' · '+note:'');
   const marker='<span class="gradeMark">'+esc(statusKey[kind][0])+'</span>';
   const more=note?'<span class="extraGrade" title="'+esc(note)+'">'+(info.in_review&&kind!=='review'?'↺':info.concurrent?'*':'○')+'</span>':'';
   return '<button '+a('basis',q.id)+'class="resultCell '+kind+'" title="'+esc(hint)+'" aria-label="'+esc(hint)+'">'+
      mono(q.id)+marker+'<span class="criterionName">'+esc(label||q.id)+more+'</span>'+
      counter(ok,'hit')+counter(failed.length,'miss')+counter(pending.length,'need')+counter(list.length,'total')+'</button>'
 });
 const header='<div class="resultHeader"><span>ID</span><span></span><span>Критерий</span><span title="Совпали">✓</span><span title="Расхождение">×</span><span title="Нет данных">?</span><span title="Всего проверок">Σ</span></div>';
 const half=active.length>20?Math.ceil(active.length/2):active.length;
 const columns=[cells.slice(0,half),cells.slice(half)].filter(group=>group.length)
    .map(group=>div(header+group.join(''),'criterionColumn')).join('');
 const keys=active.flatMap(r=>r.kind==='past'?[]:r.list);
 const keyed=keys.filter(t=>t.experiment);
 const experiments=keys.length&&keyed.length===keys.length?'  ·  Опытов '+uniq(keyed.map(t=>t.experiment)).length:'';
 const total=active.length===rows.length?'Проверок по критериям ':'Проверок по выборке ';
 const footText=active.length===1&&active[0].kind==='operating'?chip('Состав расчёта','jump','rated|ratedSelection'):total+keys.length+'  ·  Совпали '+keys.filter(x=>x.passed===true).length+'  ·  Расхождения '+keys.filter(x=>x.passed===false).length+'  ·  Не хватает данных '+keys.filter(x=>x.passed==null).length;
 sheet(div(controls,'gradeBar')+(active.length?div(columns,'resultGrid'):note('Нет подходящих пунктов'))+
   div(active.length===1&&active[0].kind==='operating'?footText:sub(footText+experiments),'checkTotal'),'Знак у ID показывает итог по критерию. В числовых графах указано количество проверок.')
}
