/* Coordinates, labels and filters only. Read the selected build's rated data. */
const serviceBoard=(()=>{
 const views=()=>[
  ...(M.view_sizes?.service_response?[['ratedReceiver','Время реакции']]:[]),
  ...(M.view_sizes?.electric_peaks?[['ratedLoad','Токи по линиям'],['ratedGrid','Матрица нагрузок']]:[]),
  ...(M.view_sizes?.service_startup?[['ratedStartup','Индикация при пуске']]:[]),
  ...(M.summary?.service_ports?.ports?[['ratedBoundary','Сигналы на границе']]:[]),
  ...(M.summary?.service_ct?.series?[['ratedCT','Трансформаторы тока']]:[]),
  ...(M.view_sizes?.service_metering?[['ratedMeter','Измерительные цепи']]:[]),
  ...(M.view_sizes?.service_load?[['ratedDemand','Обычный заряд']]:[]),
  ...(M.view_sizes?.service_readings?[['ratedReadings','Приборы и сигнализация']]:[]),
  ...(M.view_sizes?.service_messages?[['ratedMessages','Передача состояний']]:[]),
  ...(M.view_sizes?.data_coupling?[['ratedDigital','Выходы обмена'],['ratedDataInputs','Данные и регистры']]:[]),
  ...(M.view_sizes?.service_trace?[['ratedTrace','Уровни сигналов']]:[]),
  ...(M.view_sizes?.service_delta?[['ratedDelta','Сдвиг по функциям'],['ratedEdges','Фронты сигналов']]:[]),
  ...(M.view_sizes?.service_effects?[['ratedEffects','Сигнал и получатель']]:[]),
  ...(M.summary?.service_trace?.motions?[['ratedMoves','Действия аппаратов']]:[]),
  ...(M.view_sizes?.service_motion?[['ratedTiming','Логика и задержки'],['ratedKeys','Допуск кнопок'],['ratedPorts','Выходы приводов']]:[]),
  ...(M.summary?.service_motion?.linked?[['ratedJoined','Пуск и останов']]:[]),
  ...(M.summary?.service_motion?.orders?[['ratedOrders','Прохождение команды']]:[]),
  ...(M.view_sizes?.scenarios?[['ratedRun','Штатные команды']]:[]),
  ...(M.view_sizes?.service_implications?[['ratedWindows','Задержки условий']]:[]),
  ...(M.view_sizes?.service_conditions?[['ratedConditions','Условия по событиям']]:[]),
  ...(M.view_sizes?.service_energy?[['ratedEnergy','Контур катушки']]:[]),
  ...(M.view_sizes?.service_currents?[['ratedCurrents','Питание управления'],['ratedCurrentSteps','Токи по времени'],['ratedConsumers','Нагрузки и выводы']]:[]),
  ...(M.view_sizes?.service_groups?[['ratedGroups','Контакты путей']]:[]),
  ...(M.view_sizes?.service_pairs?[['ratedExternal','Сухие выходы']]:[]),
  ...(M.view_sizes?.service_actuators?[['ratedDrives','Катушки аппаратов']]:[]),
  ...(M.view_sizes?.dial_check?[['ratedDials','Уставки']]:[]),
  ...(M.view_sizes?.transfer_proof?[['ratedPaths','Реализация функций']]:[]),
  ...(M.summary?.service_domain?.affected?[['ratedDomain','Передача и питание']]:[]),
  ...(M.view_sizes?.service_register?[['ratedRegister','Основания расчёта']]:[]),
  ['ratedSelection','Граница расчёта']
 ];
 const clamp=x=>Math.max(0,Math.min(1,x));
 function bar(a,lim,unit='А'){
  if(!Number.isFinite(a)||!Number.isFinite(lim)||lim<=0)return mono('—');
  const ratio=a/lim;
  return '<span class="ratedBar'+(ratio>1?' over':'')+'" aria-label="'+esc(num(a)+' '+unit+' из '+num(lim)+' '+unit)+'"><svg viewBox="0 0 111 14" preserveAspectRatio="none" aria-hidden="true"><path class="back" d="M0 2H100V12H0Z"/><path class="load" d="M0 2H'+(110*clamp(ratio/1.1)).toFixed(2)+'V12H0Z"/><path d="M25 4v6M50 4v6M75 4v6M100 0v14" stroke="currentColor" fill="none"/></svg>'+mono(num(100*ratio,1)+' %')+'</span>'
 }
 function summary(){
  const p=D.rated_power,z=D.electric_meta;
  const line=(q)=>{const i=z.refs.indexOf(q.branch),ln=z.neutral?.[i]??q.limit;
   return tr([mono(q.branch),str(q.label),mono(q.phase),val(q.current),val(q.limit),bar(q.current,q.limit),val(q.neutral),bar(q.neutral,ln),mono(q.profile),mono(q.mode),val(q.charge)],'ratedLine',i)};
  const head=table(['Цепь','Участок','Фаза','I, А','Предел, А','Загрузка фазы','N, А','Загрузка N','Режим','Климат','ЗУ, А/гр.'],D.electric_peaks.filter(matchRow).map(line));
  const labels=['panel','climate'].map(k=>Object.values(modeIndex()).filter(x=>x.category===k).map(x=>tr([mono(x.values.CODE),str(x.title)])).join(''));
  return sheet('<div class="ratedRows">'+head+'<div class="ratedSplit">'+labels.map((v,i)=>table(['Код',i?'Климат':'Щит'],[v])).join('')+'</div></div>',
    num(p.line_v)+' / '+num(p.voltage_v)+' В  ·  '+num(p.frequency_hz)+' Гц  ·  '+p.points+' сочетаний  ·  Максимумы фаз и N независимы. Строка открывает сочетания линии.')
 }
 function modeIndex(){
   const all=new Set(M.operating.modes);
   return dict(M.modules.flatMap(m=>m.modes||[]).filter(x=>all.has(x.id)))
 }
 function matchRow(x){return match(x)}
 function matrix(){
   const z=D.electric_meta,i=+opts.ratedLine||0,lim=z.limits[i],nl=z.neutral[i];
   let runs=D.electrical.filter(x=>x.phases[i]&&matchRow(x));
   const line=(x,j)=>{const amps=x.phases[i],rs=[...amps];
    return tr([mono(x.profile),mono(x.mode),str(x.family),val(x.unit),...rs.map((a,n)=>bar(a,n===3?nl:lim)+val(a)),test(x.passed,'В норме','За пределом')])};
   return sheet(page(runs,['Щит','Климат','Состав','А/гр.','L1, А','L2, А','L3, А','N, А','Все линии'],line,60),
    z.refs[i]+'  ·  фазы '+num(lim)+' А  ·  N '+num(nl)+' А  ·  Последний столбец учитывает все линии режима')
 }
 function details(){
  const s=M.operating,p=M.scope_source;
  const end=s.final_scope;
  const audit=end?.checked_after_selection&&end.selection===s.selection?
     table(['Проверка после подбора','Штатные опыты','Проверки','Дополнительные опыты','Внесено отказов'],
       [tr([pill('Состав совпал'),mono(end.observations),mono(end.contracts),mono(end.extra_stages),mono(end.forced_events)])],'ratedScopeSeal'):
     pill('После подбора состав не проверяли','alert');
  const seq=Object.entries(s.origin).map(([id,x])=>tr([mono(id),chip(x.id,'plot',x.id),
    x.through==null?str('Весь опыт'):str('0–'+num(x.through,0)+' мс'),str(events[x.id]?.title)]));
  const mods=Object.values(modeIndex()).filter(matchRow);
  const rows=mods.map(x=>tr([mono(x.id),str(x.title),references(x.refs)]));
  return sheet(audit+table(['Источник','Опыт','Интервал','Назначение'],seq)+
   table(['Условие','Основание'],[tr([chip(s.criterion,'basis',s.criterion),str(p.criterion.text)])])+
   table(['Режим','Название','Основания'],rows),
   'Вне расчёта  ·  режимы '+s.outside_modes.length+'  ·  опыты '+s.outside_sequences.length+'  ·  проверки '+s.outside_contracts.length)
 }
 function pulses(){
  const cases=dict(D.scenarios);
  const rows=D.states.filter(matchRow).map(x=>tr([
    chip(cases[x.scenario]?.title||x.scenario,'plot',x.scenario),val(x.t,0),
    mono(x.expr),linksFor(Object.keys(x.state||{})),test(x.passed,'Совпало','Расхождение')]));
  return sheet(table(['Опыт','Время, мс','Ожидание','Сигналы','Результат'],rows),'Выберите опыт для перехода к диаграмме')
 }
 function dials(){
  const x=D.dial_check;
  const rows=[...x.settings,...(x.retained||[])].sort((a,b)=>a.label.localeCompare(b.label,'ru',{numeric:true}));
  return sheet(table(['Аппарат','In, А','Ir, А','IrN, А','tr, с','Isd, А','tsd, с','Ii, А','В схеме'],rows.filter(matchRow).map(q=>{
   const choice=k=>mono(q.before?.[k]===q.actual?.[k]?num(q.actual?.[k]):num(q.before?.[k])+' → '+num(q.actual?.[k]));
   return tr([chip(q.label,'device',q.id),...['rated_amps','trip_a','neutral_a','tr_s','isd_a','tsd_s','ii_a'].map(choice),test(q.emitted,'Совпало','Расхождение')])
  })),'Сверка аппаратов с выбранными уставками. Селективность в этот расчёт не входит.')
 }
 function edgeBar(){
   return combo('edgeMode',[['levels','Норма и уровни'],['observed','Наблюдаемые сигналы'],
      ...(D.service_ports.summary.quantities?[['analog','Расчётные величины']]:[]),
      ['profiles','Данные соединения'],['external','Только у смежников']],opts.edgeMode||'levels','Граница')
 }
 function serviceEdge(){
   const d=D.service_ports,s=d.summary,key=opts.edgeMode||'levels';
   const totals=stats([['Профилей',s.tests],['Сигналов',s.points],['Есть запись',s.observed],
                ['С уровнем нормы',s.specified],['Совпало',s.constant],['Только у смежников',s.outside_panel]]);
   const filter=d.rows.filter(x=>match([x.signal,x.interface,x.title,x.origin,x.sink,x.address,x.ref,x.consumers,x.test,x.missing]));
   const title={plant:'Пуск',linked:'С командой',load:'С нагрузкой'};
   const address=x=>x.address?mono(x.address):sub('—');
   const meaning={input:'Вход',output:'Выход',passive:'Транзит',analog:'Величина',unresolved:'Не назначено'};
   const missing={address:'Адрес',register:'Регистр',watchdog_ms:'Время ответа',numeric_transmission:'Передача числа',conversion:'Преобразование',
     value:'Значение',quality:'Качество',origin:'Отправитель',source:'Источник',normal:'Норма',mapping:'Привязка',multiple_profiles:'Выбор профиля',
     unknown_interface:'Назначение',mapping_review:'Проверка канала',on_stale:'Нет новых данных'};
   const label=x=>x.kind==='output'?chip(x.signal,'showFn',x.signal):mono(x.signal);
   const links=x=>x.consumers.map(r=>chip(r,'showFn',r)).join(' ')||sub('—');
   const schema=['Сигнал','Назначение','Откуда','Куда'];
   const cells=x=>[label(x),str(x.title),str(x.origin),str(x.sink)];
   if(key==='analog'){
      const items=filter.filter(x=>x.estimate);
      const span=q=>q.low_a===q.high_a?val(q.high_a,3):val(q.low_a,3)+' – '+val(q.high_a,3);
      const row=x=>{
         const a=x.estimate;
         const line=a.mode==='line_current'?chip(a.entry,'ctSeries',a.entry):mono(a.entry||a.line||x.interface);
         const base=a.mode==='nominal_voltage'?val(a.line_v,1)+' / '+val(a.phase_v,1)+' В':
            a.mode==='load_points'?a.rates_a.map(v=>val(v,1)).join(' · ')+' А':
            a.mode==='line_current'?val(a.phases[0].points,0)+' точек':
            a.mode==='energy_no_series'?sub('Нет ряда мощности во времени'):sub('Нет расчёта');
         const phases=a.mode==='line_current'?a.phases.map(span):[sub('—'),sub('—'),sub('—')];
         return tr([label(x),str(x.title),line,base,...phases,
                   str(x.missing.map(t=>missing[t]||t).join(' · ')||'—'),
                   x.ref?chip(x.ref,'basis',x.ref):sub('—')])
      };
      return sheet(div(page(items,['Сигнал','Величина','Цепь','Основание','L1, А','L2, А','L3, А','Нужны данные','Источник'],row,28),
         'ratedRows ratedAnalogs'),'Диапазоны тока и номинал напряжения рассчитаны. Показания прибора и передачу задания проверьте отдельно.')
   }
   if(key==='external'){
      const items=d.external_only.filter(x=>match([x.id,x.title,x.owner,x.refs,x.basis]));
      return sheet(div(totals+page(items,['Код','Функция','Между системами','Условие','Основания'],x=>tr([
        mono(x.id),str(x.title),str(x.owner||'—'),str(x.basis||'—'),x.refs.slice(0,3).map(n=>chip(n,'basis',n)).join(' ')]),25),'ratedRows fieldBoundary'),
        'Эти команды проходят вне изделия.')
   }
   if(key==='profiles'){
      const issues=x=>x.missing.length?str(x.missing.map(t=>missing[t]||t).join(' · ')):sub('—');
      return sheet(div(totals+page(filter,[...schema,'Вид','Адрес','Нужны данные','Основание'],x=>tr([
        ...cells(x),str(meaning[x.kind]),address(x),issues(x),x.ref?chip(x.ref,'basis',x.ref):sub('—')]),40),'ratedRows fieldBoundary'),
        'Показан состав для штатной работы. Адрес на границе не подтверждает клеммы самого прибора.')
   }
   const rows=filter.filter(x=>key==='levels'?x.expected!=null:x.seen.length>0);
   const labels=[...new Map(d.rows.flatMap(x=>x.seen.map(y=>[y.period,title[y.kind]||y.period]))).entries()];
   const state=(x,id)=>{
     const v=x.seen.find(z=>z.period===id);
     if(!v)return sub('—');
     if(v.changes)return mono(v.initial+' → '+v.final)+sep+sub(v.changes+' пер.');
     return v.constant_normal===false?pill(String(v.final),'alert'):mono(String(v.final))
   };
   return sheet(div(totals+page(rows,[...schema,'Адрес','Норма',...labels.map(p=>p[1]),'Влияет на'],x=>tr([
     ...cells(x),address(x),x.expected==null?sub('—'):mono(String(x.expected)),
     ...labels.map(p=>state(x,p[0])),links(x)]),32),'ratedRows fieldBoundary'),
     '0 и 1 относятся к одному сигналу. Стрелка показывает начало и конец записи. Прочерк означает отсутствие данных.')
 }
 function currentLoopBar(){
   const names=[...new Set(D.ct_circuits.map(r=>r.service))];
   return combo('ctMode',[['burden','Нагрузка петли'],['amps','Ток по фазам'],['address','Путь фазы']],opts.ctMode||'burden','Величина')+
     combo('ctEntry',[['all','Все вводы'],...names.map(n=>[n,D.ct_circuits.find(r=>r.service===n)?.primary_source?.tag||n])],
       names.includes(opts.ctEntry)?opts.ctEntry:'all','Ввод')
 }
 function currentLoops(){
    const selected=opts.ctEntry||'all';
    const rows=D.ct_circuits.filter(q=>(selected==='all'||selected===q.service)&&match([q.service,q.device,q.arc,
                         q.phase,q.label,q.refs,q.primary_source?.tag,q.source,q.high?.mode]));
    const heads=['Линия','Комплект','Фаза','ТТ'];
    const first=q=>[q.primary_source?.tag?mono(q.primary_source.tag):mono(q.service),
              chip(q.device,'device',q.device),mono(q.phase),str(q.ratio||'—')];
    const meaning=q=>q.passed==null?pill('Нужны данные','alert'):
       q.passed?pill(q.bound_positive?'В пределах':'Верхний предел','info'):pill('Расхождение','bad');
    const left=q=>q.loop_ohm!=null?val(q.loop_ohm*1000,3):mono('—');
    const details=opts.ctMode||'burden';
    const items=details==='amps'?[
       ['I₁ макс., А','I₂ расч., А','Режим','Профиль','Точек','Точность прибора'],
       q=>[val(q.high?.primary_a,4),val(q.high?.secondary_a,5),str(q.high?.mode||'—'),str(q.high?.profile||'—'),
           val(q.points,0),sub('Не проверялась')],
       'Для наибольшего расчётного тока фазы I₂ = I₁ × I₂ном / I₁ном. Показания приборов не снимались.']:
     details==='address'?[
       ['Цепь через ТТ','Вторичная цепь','Основание'],
       q=>[q.primary_source?mono(q.primary_source.route.join(' → ')):sub('Ток не привязан'),
           str(q.label||q.test||'—'),q.refs.slice(0,4).map(n=>chip(n,'basis',n)).join(' ')],
       'Ток взят с участка без ответвлений между выключателем и трансформатором. Вторичный монтаж требует проверки.']:[
       ['R петли, мОм','Петля, В·А','Прибор, В·А','Сумма, В·А','Предел, В·А','Запас, В·А','Оценка'],
       q=>[left(q),val(q.line_va,4),val(q.instrument_va,3),val(q.line_va!=null?q.line_va+q.instrument_va:null,4),
           val(q.rated_va,3),val(q.reserve_va,4),meaning(q)],
       'S = I₂ном² × R петли + S прибора. Класс точности не проверен.'];
    return sheet(div(page(rows,[...heads,...items[0]],q=>tr([...first(q),...items[1](q)]),32),'ratedRows ctLoops'),items[2])
 }
 function formulaScope(){
   const study=D.service_domain,summary=study.summary,top=stats([
    ['Без доп. условий',summary.unconditional],['Зависят от стыка',summary.affected],
    ['При штатном питании',summary.under_power??'—'],['Нет уровня 1',summary.inactive],
    ['За границей',summary.outside],['Нужна сверка',summary.open]]);
   const fw=k=>chip(k,'showFn',k);
   const matches=study.rows.filter(r=>match([r.signal,D.logic?.[r.signal]?.title,r.origins,r.sensors.map(s=>[s.signal,s.supply])]));
   const ids=new Set(matches.flatMap(r=>r.sensors.map(k=>k.signal)));
   const guard=g=>mono(g.signal)+' ⇒ '+mono(g.supply);
   const kind={inactive:'Вход не включался',outside:'Условие нарушено',conditional:'При условии',open:'Нет доказательства'};
   const phases={plant:'Пуск',inputs:'Заданные входы',linked:'С командой',load:'С нагрузкой'};
   const states=p=>mono(p.levels.join(' · ')||'—');
   const reference=study.conditions.filter(d=>ids.has(d.signal));
   const steps=reference.flatMap(d=>d.periods.map(p=>({d,p})));
   const source=steps.length?page(steps,['Сигнал ⇒ питание','Наблюдение','Сочетания¹ · логика','С контактами¹','Вход = 1','Нарушение, мс'],({d,p})=>{
    const a=p.reference,b=p.contact;
    const seq=[a.first,b.first].filter(x=>x!=null);
    return tr([guard(d),str(phases[p.kind])+sep+mono(p.period),states(a),states(b),
     a.observed&&b.observed?str('Да'):pill(a.observed||b.observed?'Разные':'Нет','alert'),
     !a.records||!b.records?sub('Нет записи'):seq.length?pill(num(Math.min(...seq),1),'bad'):mono('—')])
   },12):'';
   const grid=page(matches,['Функция','Назначение','Проверить у','Уровни функции','Условие передачи','Расчёт при питании','Событие в модели'],r=>
      tr([fw(r.signal),str(D.logic?.[r.signal]?.title||''),r.origins.map(fw).join(' '),mono(r.levels.join(' · ')||'—'),
        r.sensors.map(guard).join('<br>')||'—',r.power_bound?.normal_sources?
        pill(r.power_bound.rails.join(' + ')+' · вход 0 и 1','info'):mono('—'),pill(kind[r.state],r.state==='conditional'?'info':r.state==='outside'?'bad':'alert')]),36);
   return sheet(div(top+source+grid,'ratedRows ratedGroupList domainGrid'),
      '¹ Сигнал и питание повторителя. При поданном питании формулы сравниваются для 0 и 1. Отдельно показаны уровни, встречавшиеся в записи.')
 }
 function paths(){
  const q=D.transfer_proof,rows=(q.rows||q.signals||[]).filter(v=>match([v.signal,D.logic?.[v.signal]?.title]));
  const kinds={instrument:'Прибор контроля',poles:'Контакты',self_hold:'Удержание',program:'Обмен',powered_predicate:'Условие с питанием',cell:'По времени',inline:'В цепи потребителя',missing:'Без пути'};
  return sheet(page(rows,['Выход','Назначение','Реализация','Сравнение','Потребители'],x=>tr([
   chip(x.signal,'showFn',x.signal),str(D.logic?.[x.signal]?.title),str(kinds[x.kind]||x.kind),
   x.kind==='inline'?test(x.uses_proved,'В цепях','Проверить'):test(x.closed&&(x.kind!=='powered_predicate'||x.uses_proved),'Совпало','Проверить'),
   linksFor(x.consumers||[])])), 'Один логический шаг при одинаковой памяти. Задержки аппаратуры здесь не проверяются.')
 }
 function strip(rec,line){
   if(!rec.bits||!line?.frame_map?.length||line.duration<=0)return mono('—');
   const at=i=>Math.round(line.frame_map[i].t*206/line.duration)+2;
   const y=i=>rec.bits[i]==='1'?4:16;
   let d='M'+at(0)+' '+y(0),edges=[];
   rec.bits.split('').forEach((v,i)=>{
     if(i&&v!==rec.bits[i-1]){d+='H'+at(i)+'V'+y(i);edges.push(line.frame_map[i].t+' мс → '+v)}
   });
   const hint='0 мс → '+rec.bits[0]+(edges.length?' · '+edges.join(' · '):'');
   return '<svg class="ratedTrace" viewBox="0 0 210 20" preserveAspectRatio="none" role="img" aria-label="'+esc(hint)+'"><title>'+esc(hint)+'</title><path class="base" d="M2 16H208 M2 4H208"/><path class="plot" d="'+d+'H208"/></svg>';
 }
 function activationBar(){
   const points=D.service_load.groups.map(g=>[String(g.unit),num(g.unit)+' А на группу']);
   return combo('demandRate',points,opts.demandRate??points.at(-1)?.[0],'Ток заряда')
 }
 function activation(){
   const p=D.service_load,s=p.summary;
   const option=+(opts.demandRate??p.groups.at(-1)?.unit);
   const group=p.groups.find(g=>g.unit===option)||p.groups.at(-1);
   const basis=p.config.refs.map(z=>chip(z,'basis',z)).join('');
   const command=q=>chip(q,'showFn',q);
   const explanation=div(mono(p.config.source+' · '+num(p.config.at,0)+' мс')+sep+chip(p.config.run,'plot',p.config.run)+sep+basis,'motionInline demandRefs');
   const rows=p.branches.filter(q=>q.unit===group.unit&&match([q.branch,q.climate,q.profile])).map(q=>tr([
     mono(q.branch),val(q.idle),val(q.peak),q.affected?mono((q.delta>0?'+':'')+num(q.delta)):sub('0'),
     mono(q.affected?q.pole:'—'),q.affected?mono(q.profile+' · '+q.climate):sub('—'),
     !q.complete?pill('Неполная группа','alert'):mono(q.count)],'ratedLine',D.electric_meta.refs.indexOf(q.branch)));
   const feed=table(['Линия','Без заряда, А','Максимум, А','Δ в одном режиме, А','Полюс','Щит · климат','Сочетаний'],rows,'ratedDemand');
   const ref=group.worst;
   const marker=div(mono('Мин. запас щита')+sep+mono(ref.branch+' · '+ref.pole)+sep+
      mono(num(ref.margin)+' А')+sep+bar(ref.amps,ref.limit)+sep+mono(group.available+' / '+group.count),'motionInline');
   const timing=x=>x?.length?mono(x.map(a=>(a.level?'↑ ':'↓ ')+num(a.ms,1)).join(' · ')):mono('—');
   const permitted=group.active&&s.rates?.includes(group.unit);
   const head=permitted?table(['Команда','Получатель','Логика, мс','С контактами, мс','В конце','Расчёт','Приём'],p.levels.ideal.map((x,i)=>{
      const z=p.levels.timed[i];
      return tr([command(x.signal),mono(p.config.outlets[x.signal]),timing(x.edges),timing(z.edges),
           mono(+x.end+' / '+ +z.end),test(x.single&&z.single,'По одному фронту','Проверить'),pill('Нет проверки','alert')]);
   }),'ratedPermits'):note(!group.active?'0 А · исходная нагрузка без команды заряда':'Нет подтверждённого запаса во всех сочетаниях. Команда не рассчитывалась.');
   const operands=permitted?table(['Условие','Основание','Логика'],[
     tr([command(p.config.margin),mono(group.available+' из '+group.count),str('Расчёт токов фаз и N')]),
     tr([command(p.config.enable),mono(p.config.source),str('Запрос обычного заряда')]),
     tr([p.assumptions.map(command).join(''),str('Задано в опыте'),str('Нужны данные от смежников')])],'ratedInputSet'):'';
   const checks=permitted&&p.checks.length?table(['Проверка','Если','Требуется','Через, мс','Логика'],p.checks.filter(matchRow).map(q=>
       tr([mono(q.id),mono(q.given),mono(q.must),val(q.at,1),test(q.met,'Да','Нет')])),'ratedDemandChecks'):'';
   return sheet(div(explanation+feed+marker+head+operands+checks,'ratedRows ratedGroupList'),
      'Ток указан на одну группу. Время от команды. Общая проверка для одинаковых входов · '+(s.eligible||0)+' сочетаний с зарядом. Передача уставки не подтверждена.')
 }
 function readingsBar(){
   return combo('readSet',[['live','Входы и сигналы'],['all','Вся сигнализация'],['on','Остались активны']],opts.readSet||'live','Показать')
 }
 function readings(){
   const run=D.service_readings, n=run.summary, mode=opts.readSet||'live';
   const head=stats([['Каналов',n.count],['С питанием и отсчётом',n.consistent],['Сигналов до',n.before],
         ['Остались',n.after],['Различий',n.differences],['Ещё переключаются',n.pending]]);
   const point=k=>chip(k,'showFn',k);
   const bit=k=>k==null?sub('—'):mono(Number(k));
   const refs=x=>x.refs.slice(0,2).map(k=>chip(k,'basis',k)).join(' ');
   const taps=mode==='live'?table(['Признак','Сеть','Питание','Исправность','Модельное R','Порог R <','Уровень','Запись','t, мс','Основания'],
     run.rows.filter(matchRow).map(x=>tr([point(x.signal),mono(x.supply),bit(x.contacts.powered),point(x.health)+' '+bit(x.contacts.ok),
       val(x.reading.value,0)+' '+str(x.reading.unit),val(x.reading.threshold,0)+' '+str(x.reading.unit),bit(x.contacts.low),
       mono(x.source),val(x.at,0),refs(x)])),'ratedReadings'):'';
   const signals=run.outputs.filter(x=>matchRow(x)&&(mode==='all'||x.contacts.after||
        mode!=='on'&&(x.contacts.before||x.different||x.contacts.last_ms!=null)));
   const dt=x=>x.last_ms==null?sub('—'):val(x.last_ms,1);
   const stamp=v=>v==null?sub('—'):val(v,1);
   const data=signals.length?page(signals,['Сигнал','Назначение','Питание','До','Вкл., мс','Снят, мс','Δ логики, мс','Δ контакта, мс','Итог','Сравнение','Основания'],x=>
      tr([point(x.signal),str(x.title),x.supply?mono(x.supply)+' '+bit(x.contacts.powered):sub('—'),bit(x.contacts.before),
          stamp(x.contacts.from_ms),stamp(x.contacts.until_ms),dt(x.logic),dt(x.contacts),bit(x.contacts.after),
          test(!x.different,'Совпало','Расхождение'),refs(x)]),24):
         note(!n.after&&mode==='on'?'В конце наблюдения активных сигналов нет.':'Нет строк по фильтру.');
   return sheet(div(head+taps+data,'ratedRows ratedAlarmList'),'Вкл. и снят · от начала записи. Отсчёт приборов · '+num(run.started_at,0)+' мс. Δ · до последнего изменения после отсчёта. Окно · '+num(run.duration-run.started_at,0)+' мс.')
 }
 function messages(){
   const q=D.service_messages, c=q.config, s=q.summary;
   const bit=n=>n==null?mono('—'):mono(Number(n));
   const attr={closed:'Включён',open:'Отключён',tripped:'Сработала защита',full_gap:'Разомкнут'};
   const items=q.rows.filter(matchRow).sort((a,b)=>String(a.device).localeCompare(String(b.device),'ru',{numeric:true})||
      String(a.observe).localeCompare(String(b.observe)));
   const channel=table(['Аппарат','Состояние','Контроль','Аппарат в модели','Логика','С контактами','Сравнение','Сообщение','Регистр','Принято'],
     items.map(z=>tr([mono(z.device||'—'),str(attr[z.observe]||'—'),z.sensor?chip(z.sensor,'showFn',z.sensor):mono('—'),
       bit(z.measured),bit(z.logical),bit(z.computed),test(z.matched==null||z.logical_match==null?null:z.matched&&z.logical_match&&z.same,'Совпало','Различие'),
       chip(z.signal,'showFn',z.signal),z.register==null?pill('Открыт','alert'):mono(z.register),bit(z.received)])),'msgStates');
   const v=q.levels, mark=(x,n)=>x.events.filter(a=>a.signal===n).map(a=>(a.value?'↑ ':'↓ ')+num(a.ms,1)).join(' · ')||'—';
   const history=table(['Сигнал','До обмена','Логика, мс','С контактами, мс','Уровень','Основание'],
     Object.keys(v.logic.after).sort((a,b)=>(b===c.signal)-(a===c.signal)||a.localeCompare(b)).map(k=>tr([
       chip(k,'showFn',k),bit(v.contacts.before?.[k]),mono(mark(v.logic,k)),mono(mark(v.contacts,k)),bit(v.contacts.after[k]),
       k===c.signal?pill('Вход задан','alert'):str(names[k]?.title||'По формуле')])),'msgLevels');
   const head=div(mono(c.source+' · '+num(c.at,0)+' мс')+sep+chip(c.run,'plot',c.run)+sep+
        mono(num(q.started_at,0)+' мс')+sep+c.refs.map(k=>chip(k,'basis',k)).join(''),'motionInline demandRefs');
   const channels=table(['Выход','Протокол','Получатель','Основания'],items.map(z=>tr([mono(z.port),mono(z.protocol==='modbus_rtu'?'Modbus RTU':z.protocol),
     str(z.owner),z.refs.map(k=>chip(k,'basis',k)).join('')])),'msgChannels');
   const seen=new Set(items.map(y=>y.signal));
   const power=Object.values(D.service_currents?.roster||{}).filter(z=>z.kind==='communication'&&z.plate?.signals?.some(k=>seen.has(k)))
     .map(z=>z.plate).sort((a,b)=>String(a.label).localeCompare(String(b.label),'ru',{numeric:true}));
   const rails=power.length?table(['Аппарат','Исполнение','Питание связи','Источник','Сеть','Сообщения','По каталогу','Работа, мА'],power.map(y=>
     tr([chip(y.label,'duty',y.duty),mono(y.article),chip(y.supply,'ratedSupply',y.supply),mono(y.source),mono(y.domain),
       y.signals.map(k=>chip(k,'showFn',k)).join(' '),
       y.rating?'<span title="'+esc(y.rating.table)+'">'+num(y.rating.watts,2)+' Вт / '+num(y.rating.volts,1)+' В</span>':'—',
       y.operating_ma==null?pill('Ток не указан','alert'):val(y.operating_ma,1)])),'msgPower'):'';
   return sheet(div(head+channel+rails+history+channels,'ratedRows ratedGroupList'),
     'Совпало с положением в модели · '+s.matched+' / '+s.outputs+'   ·   Без регистра · '+s.unmapped+'   ·   Подтверждено на приёмнике · '+s.delivered+'   ·   Прочерк не означает ноль.')
 }
 function ingressBar(){
   const p=D.data_coupling;
   return combo('commOption',p.options.map(x=>[x.model,x.model+(x.disqualified?' · есть ограничения':'')]),
     opts.commOption||p.selected||p.options[0]?.model,'Модуль вывода')
 }
 function dataPorts(){
   const p=D.data_coupling,chosen=p.options.find(x=>x.model===(opts.commOption||p.selected))||p.options[0];
   if(!chosen)return sheet(note('Нет подходящего модуля'));
   const legend={unknown:'Стык не задан',multiple:'Несколько источников',interface:'Канал задан',local:'Вычисляется'};
   if(sel.rated==='ratedDataInputs'){
     const src=p.sources.filter(matchRow);
     const line=x=>tr([chip(x.signal,'showFn',x.signal),str(x.source),mono(x.ingress.join(' · ')||'—'),
       mono(x.address??'—'),x.status==='unknown'||x.status==='multiple'?pill(legend[x.status],'alert'):str(legend[x.status]),
       val(x.legs.length,0),val(x.physical_left.length,0),x.refs.slice(0,3).map(k=>chip(k,'basis',k)).join('')]);
     return sheet(div(table(['Условие','Происхождение','Канал','Регистр','Источник','Ветвей','Вне замены','Основания'],src.map(line),'ratedIngressInputs'),'ratedRows'),
       'Номер канала не задаёт регистр. Значение расчётного входа поступает из модели нагрузки.')
   }
   const programs=dict(p.programs);
   const subject=p.activation||p.tests;
   const names={over_current:'Ток выше допуска',under_current:'Ток ниже допуска',load_voltage:'Напряжение',requires_polarity_and_low_side:'Полярность',
     insufficient_pickup:'Пуск',missing_output_interface:'Нет сопряжения'};
   const line=x=>{
      const z=programs[x.id],sel=subject.observed?.[x.id]||[];
      const circuits=[...new Set(z.connections.map(k=>k.load))];
      return tr([mono(x.module+' · '+x.channel),mono(x.pins.join(' – ')),mono(z.expression),
        circuits.map(s=>chip(s,'showFn',s)).join(''),mono(z.method==='series'?'Напрямую':z.kit?.article||'—'),
        x.ma==null?mono('—'):val(x.ma),sel.length===2?mono('0 и 1'):pill(sel.length?'Только '+sel[0]:'—','alert'),
        x.issues.length?test(false,'',x.issues.map(t=>names[t]||t).join(' · ')):pill('Кандидат')]);
   };
   const tape=table(['Блок · выход','Выводы','Условие канала','Получатель','Сопряжение','Ток, мА','Уровни','Подбор'],
     chosen.outputs.filter(x=>match([programs[x.id],x])).map(line),'ratedIngress');
   const board=table(['Нагрузка','Задано логикой','Контактов после','Цифровых выходов','Проводимость'],p.circuits.filter(matchRow).map(x=>
      tr([chip(x.id,'showFn',x.id),mono(x.original??'—'),mono(x.electrical?.length??'—'),mono(x.contacts?.length??'—'),test(x.proof==='unsat','Равна','Проверить')])),'ratedIngressCircuit');
   const rows=subject.transitions?.flatMap(c=>c.trace.map(q=>tr([mono(c.id),val(q.ms,1),mono(q.word.split('').join('  ')),
      Object.entries(q.levels).filter(([,v])=>v).map(([n])=>chip(n,'showFn',n)).join('')||mono('—')])))||[];
   const timeline=rows.length?table(['Источник','Время, мс','Биты по каналам','Сигналы с уровнем 1'],rows,'ratedIngressTimeline'):'';
   return sheet(div(tape+board+timeline,'ratedRows ratedGroupList'),
      'Вариант замены · '+p.replaced+' условных контактов · '+p.programs.length+' каналов · Модель '+chosen.model+' · Изделие и регистры требуют подтверждения.')
 }
 function registerGroups(){
   const d=D.service_register;
   const test=r=>r.passed.length+r.failed.length+r.pending.length;
   const ids=new Set((D.basis_queue||[]).map(q=>q.ref));
   return [
    ['all','Все пункты',()=>true],['used','Задают функции',r=>!!r.signals.length],
    ['checked','Именные проверки',r=>test(r)>0],['unresolved','Нужны данные',r=>!!r.pending.length],
    ['failed','Расхождения',r=>!!r.failed.length],['change','Сверить применимость',r=>ids.has(r.ref)],
    ['selected','Определяют расчёт',r=>r.basis==='operating'||r.selected_modes.length||r.observed.length||r.excerpts.length],
    ['outside','Проверки за границей',r=>r.excluded_checks>0],['past','Сняты',r=>!r.applies]
   ].map(([id,label,choose])=>[id,label+' · '+d.rows.filter(choose).length,choose])
 }
 const clauseStatus={different:'Расхождения',pending:'Нужны данные',revision:'Сверить изменения',
   unseen:'Без включения',deferred:'Осталось вне режима',matched:'Совпало',retired:'Снято'};
 function registerBar(){
   const src=D.service_register;
   const mode=src.checks?.length?combo('registerList',[['src','Основания · '+src.rows.length],
    ['tests','Проверки · '+src.checks.length]],opts.registerList||'src','Состав таблицы'):'';
   if(mode&&opts.registerList==='tests'){
     const counts=src.summary.outcomes;
     const groups=[['active','Требуют сверки · '+src.checks.filter(x=>!x.retired&&x.passed!==true&&x.disposition!=='deferred').length],
       ...Object.entries(clauseStatus).filter(([k])=>counts[k]).map(([k,v])=>[k,v+' · '+counts[k]]),['all','Все · '+src.checks.length]];
     return mode+combo('clauseView',groups,groups.some(([k])=>k===opts.clauseView)?opts.clauseView:'all','Результат проверки')
   }
   const opt=registerGroups();
   return mode+combo('registerSet',opt.map(([k,t])=>[k,t]),opt.some(a=>a[0]===opts.registerSet)?opts.registerSet:'all','Основания')+
     combo('registerSource',[['all','Все источники'],['owner','Автор'],['table',M.source.edition||'Книга']],opts.registerSource||'all','Источник')
 }
 function clauseRows(data){
   const ids=Object.keys(clauseStatus),key=opts.clauseView;
   const selected=key==='active'?r=>!r.retired&&r.passed!==true&&r.disposition!=='deferred':
      data.summary.outcomes[key]?r=>r.disposition===key:()=>true;
   const ordered=data.checks.filter(x=>selected(x)&&matchRow(x)).sort((a,b)=>ids.indexOf(a.disposition)-ids.indexOf(b.disposition));
   const names={different:'Расхождение',pending:'Нет данных',revision:'Изменения',deferred:'Только вне режима'};
   const rows=page(ordered,['Основание','Проверка','Результат','Что проверить','Вне режима','Назначение'],r=>{
      const style=({different:'bad',matched:'good',deferred:'info',retired:'plain'})[r.disposition]||'alert';
      return tr([chip(r.ref,'basis',r.ref),str(r.title||r.id),pill(names[r.disposition]||clauseStatus[r.disposition],style),
       str(r.reason||'—'),str(r.outside_label||'—'),str(r.use==='condition'?'Обязательная':'Диагностика')],'named',r.id)
   },55);
   return sheet(div(rows,'ratedRows ratedClauses'),
     'Строка открывает проверку. Уровень в норме не подтверждает другие режимы.')
 }
 function registerBoard(){
   if(D.service_register?.checks?.length&&opts.registerList==='tests')return clauseRows(D.service_register);
   const data=D.service_register,src=new Map([...M.records,...M.criteria].map(r=>[r.id,r]));
   const groups=registerGroups(),select=groups.find(q=>q[0]===opts.registerSet)||groups[0];
   const needs=new Map((D.basis_queue||[]).map(q=>[q.ref,q]));
   const wanted=data.rows.filter(r=>{
     if(opts.registerSource==='table'&&r.source_row==null||opts.registerSource==='owner'&&r.source_row!=null)return false;
     return select[2](r)&&match([r.ref,src.get(r.ref)?.text,r.signals,r.failed,r.passed,r.pending,r.selected_modes])
   });
   const list=(v,style)=>v.length?btn(String(v.length),'named',v[0],'recordLink '+style,v.join(' · ')):'—';
   const rows=page(wanted,['Пункт','Условие','Функции','Меняли уровень','Итог совпал','Проверки ✓','Открыты','Расхождения','За рамками','Применимость'],x=>{
     const ref=src.get(x.ref),current=M.proof?.[x.ref],pending=needs.get(x.ref);
     const basis=chip(x.ref,'basis',x.ref)+(x.source_row==null?'':'<br>'+sub('строка '+x.source_row));
     const definition=current?.amendment?.text||ref?.text||'';
     const status=!x.applies?sub('Снято'):x.basis==='operating'?pill('Граница','info'):
       pending?chip('Сверить · '+pending.direct.length,'basisCase',x.ref):str(current?.stage||'—');
     return tr([basis,str(clipped(definition.replace(/\\\./g,'.').replace(/\\\s*$/,'').replace(/\s+/g,' '),106)),
       x.signals.length?mono(x.signals.length):'—',x.signals.length?mono(x.changed):'—',x.signals.length?mono(x.steady):'—',
       list(x.passed,'good'),list(x.pending,'alert'),list(x.failed,'bad'),x.excluded_checks?mono(x.excluded_checks):'—',status],'basis',x.ref)
   },65);
   return sheet(div(rows,'ratedRows serviceRegister'),'Функции · только прямые ссылки на пункт. Совпадение итогового уровня не подтверждает исполнение. Кнопка проверки открывает первый результат.')
 }
 function startSource(){
   const list=D.service_startup.rows,periods=[...new Set(list.flatMap(r=>r.stimuli.map(t=>t.period)))];
   const labels=Object.fromEntries((D.service_effects?.periods||[]).map(r=>[r.id,r.title]));
   return periods.map((k,i)=>[k,labels[k]||({'supply.0':'Работа с нагрузкой','link.0':'Пуск и останов'})[k]||k])
 }
 function startBar(){
   const periods=startSource();
   return combo('startPeriod',periods,periods.some(p=>p[0]===opts.startPeriod)?opts.startPeriod:periods[0][0],'Последовательность')
 }
 function startBoard(){
   const rows=D.service_startup.rows,periods=startSource();
   const id=periods.find(q=>q[0]===opts.startPeriod)?.[0]||periods[0][0];
   const source=k=>chip(k,'showFn',k);
   const duration=a=>a.reduce((sum,p)=>sum+p.stop-p.start,0);
   const show=a=>a.length?a.map(t=>t.shown.map(source).join(' + ')||str('Нет сигнала')).join('<br>'):pill('Совпало');
   const waves=(pre,post,window)=>{
     const dx=t=>+(1+Math.max(0,Math.min(1,(t-window[0])/(window[1]-window[0])))*220).toFixed(3);
     function path(a,level){
       let s='M1 '+level;
       for(const t of a)s+='H'+dx(t.start)+'V'+(level-8)+'H'+dx(t.stop)+'V'+level;
       return s+'H221'
     }
     const help=esc('Расхождение до подбора · '+num(duration(pre),2)+' мс. После · '+num(duration(post),2)+' мс.');
     return '<svg role="img" class="deltaPlot" viewBox="0 0 222 30" preserveAspectRatio="none" aria-label="'+help+'"><title>'+help+
             '</title><path class="grid" d="M1 12H221 M1 28H221 M111 0V30"/><path class="unpaired" d="'+path(pre,11)+
             '"/><path class="meas" d="'+path(post,27)+'"/></svg>'
   };
   const visible=rows.filter(x=>match([x.service,DUTY[x.service]?.tag,x.previous,x.source,x.outputs]));
   const change=table(['Линия','Подано питание, мс','Требуется','Было','мс','Расхождение до и после','Стало','мс'],visible.flatMap(x=>
     x.stimuli.filter(s=>s.period===id).map(p=>{
       const within=a=>a.filter(t=>t.period===id&&t.start>=p.start&&t.start<p.stop);
       const pre=within(x.baseline),post=within(x.observed);
       const high=Math.max(1,...pre.concat(post).map(t=>t.stop-p.start));
       const win=[p.start,Math.min(p.stop,p.start+high*2)];
       const ref=chip(DUTY[x.service]?.tag||x.service,'duty',x.service);
       return tr([ref,mono(num(p.start,2)),source(p.expected),show(pre),val(duration(pre)),
          waves(pre,post,win)+mono(num(win[0],2)+' … '+num(win[1],2)+' мс'),
          !x.same_inputs?pill('Питание изменилось','alert'):!x.assigned?pill('Сверить выводы','alert'):show(post),
          x.same_inputs?val(duration(post)):mono('—')])
     })),'ratedDelta startupDelta');
   const config=table(['Линия','Питание','Порядок до','Порядок после','Повторитель','Строки логики'],visible.map(q=>
     tr([chip(DUTY[q.service]?.tag||q.service,'duty',q.service),source(q.source),q.previous.map(mono).join(' → '),
      q.selected.map(mono).join(' → '),mono(q.previous_driver)+' → '+mono(q.driver),
      q.equivalent?mono(q.proof_rows+' / '+q.proof_rows):pill('Различие','bad')])),'startupOrder');
   return sheet(div(change+config,'ratedRows'),'Верхняя линия показывает время расхождения до подбора. Нижняя — после. Расчёт по модели при штатной подаче питания.')
 }
 function meterBar(){
   const d=D.service_metering,s=d.summary;
   return combo('meterMode',[['ports','Точки измерения · '+s.branches],['paths','Проводники · '+s.paths],
      ['open','Без получателя · '+s.unbound],['sink','До прибора · '+s.at_device]],opts.meterMode||'ports','Состав')+
      combo('meterNode',[['*','Все отводы'],...d.rows.map(r=>[r.duty,(r.tag||r.duty)+' · '+r.title])],
        d.rows.some(q=>q.duty===opts.meterNode)?opts.meterNode:'*','Отвод')
 }
 function meterBoard(){
   const d=D.service_metering,s=d.summary,mode=opts.meterMode||'ports';
   const tag=x=>chip(x,'showFn',x),duty=x=>x?chip(DUTY[x]?.tag||x,'duty',x):mono('—');
   const nav=(r)=>duty(r.duty)+sep+str(r.title);
   const focus=d.rows.filter(q=>!opts.meterNode||opts.meterNode==='*'||opts.meterNode===q.duty||!d.rows.some(z=>z.duty===opts.meterNode));
   const missing=pill('Не указан','alert');
   const endpoint=r=>r.receivers.map(p=>p.pin?
      mono(p.device)+sep+mono(p.pin)+(p.article&&p.article!==p.device?sep+str(p.article):''):p.signals.map(tag).join(sep)).join('<br>')||missing;
   const points=table(['Ввод','Отвод','Точка','Сигналы','Дошли до порта','Есть получатель','Указан вывод','Без получателя'],
      focus.filter(r=>match([r.entry,r.title,r.duty,r.tag,r.signals,r.conductors])).map(r=>{
         const lines=r.conductors,all=lines.length;
         const ratio=f=>mono(lines.filter(f).length+' / '+all);
         return tr([duty(r.entry),nav(r),str(r.before?'До автомата':'От секции'),
           r.signals.map(tag).join(sep)||mono('—'),r.matched?ratio(a=>a.matched):pill('Проверить','bad'),
           ratio(a=>a.receivers.length),ratio(a=>a.receivers.some(g=>g.pin)),r.unused.length?pill(r.unused.join(' · '),'alert'):mono('—')])
      }),'ratedMeterPorts');
   if(mode==='ports')return sheet(points,'До порта · '+s.matched+' из '+s.paths+'. До вывода прибора · '+
        s.at_device+'. Индикация не подтверждает измерение.')
   const labels={origin:'Источник',side:'Сторона ввода',protection:'Защита',parallel:'Параллельные пути',phase:'Фаза',sensor:'Канал',ports:'Проводники',source:'Ввод'};
   const routes=table(['Ввод','Отвод','Фаза','Начало','Через аппараты','Конец','Прибор · вывод · артикул','Путь до порта'],focus.flatMap(r=>
     r.conductors.filter(k=>match([r.entry,r.title,r.duty,r.tag,r.signals,k])&&
       (mode==='open'?!k.receivers.length:mode==='sink'?k.receivers.some(a=>a.pin):true)).map(k=>{
        const errors=[...r.errors,...k.errors],trail=k.path.map(a=>mono(a.arc)).join(' → ');
        return tr([duty(r.entry),duty(r.duty),mono(k.phase),mono(k.feed||'—'),trail||mono('—'),
             mono(k.node),endpoint(k),errors.length?pill(errors.map(t=>labels[t]||t).join(' · '),'bad'):pill('Прослежен')])
     })),'ratedMeterPaths');
   return sheet(routes,'Путь построен при штатных положениях аппаратов. Назначение контактов и точность измерения проверяются отдельно.')
 }
 function effectCase(){
   const periods=D.service_effects.periods;
   return periods.find(r=>r.id===opts.effectCase)||periods.find(r=>r.kind==='plant')||periods[0]
 }
 function effectBar(){
   const d=D.service_effects,cur=effectCase();
   const names={plant:'Пуск',path:'С командой',load:'С нагрузкой',inputs:'Только входы'};
   const filter=opts.effectSet||'review';
   const choose=combo('effectCase',d.periods.map(c=>[c.id,names[c.kind]+' · '+c.title]),cur.id,'Режим')+
     combo('effectSet',[['review','Фронты без пары · '+cur.unpaired.length],['outputs','Выходы · '+d.summary.with_destination],
        ['all','Все функции · '+d.summary.authored],['active','Меняли уровень'],['quiet','Постоянный уровень'],
        ['extra','Добавил компилятор · '+d.summary.generated]],filter,'Что показать');
   return choose+(cur.unpaired.length&&filter==='review'?
     combo('effectSource',[['all','Все сигналы'],...cur.unpaired.map(k=>[k,k])],
       cur.unpaired.includes(opts.effectSource)?opts.effectSource:'all','Источник расхождения'):'')
 }
 function effects(){
   const d=D.service_effects,summary=d.summary,cur=effectCase(),type=opts.effectSet||'review';
   const p=cur.id,active=cur.unpaired.includes(opts.effectSource)?opts.effectSource:'all';
   const name=x=>chip(x,'showFn',x), ms=x=>x==null?mono('—'):val(x,2);
   const state=x=>x.status==='different'?test(false,'','Без пары'):x.status==='end'?test(false,'','Итог разный'):
        x.status==='lag'?pill('Сдвиг','alert'):x.status==='equal'?test(true,'Совпали',''):sub('Постоянный');
   const detail=d.details.filter(q=>q.example===p&&(active==='all'||active===q.signal));
   const info=Object.fromEntries(detail.map(z=>[z.signal,z]));
   const cases=d.rows.map(r=>[r,r.states.find(q=>q.comparison===p)]).filter(([r,q])=>{
     if(!match([r.signal,names[r.signal]?.title,r.targets,r.module,r.refs,...(info[r.signal]?.targets||[]).map(t=>t.path)]))return false;
     if(type==='extra')return r.generated;
     if(r.generated)return false;
     return type==='review'?!!info[r.signal]:type==='outputs'?r.targets.length:type==='active'?q.edges:type==='quiet'?q.status==='quiet':true
   });
   const tag=cur.kind==='inputs'?'Исходный набор входов · без отклика механики':
     cur.kind==='load'?'Работа под нагрузкой · разрешения заданы в модели':'Режим с моделью аппаратов';
   const selected=cases.filter(([r])=>r.targets.length);
   const marker=type==='review'?sep+sub('Сигналов без пары')+sep+mono(cases.length):
         selected.length?sep+sub('Меняли уровень на выходе')+sep+mono(selected.filter(([,q])=>q.edges).length+' / '+selected.length):'';
   const label=div(mono(tag)+sep+mono(num(cur.duration,1)+' мс')+marker,'motionInline');
   const grade=q=>mono(q.reference+' / '+q.final);
   if(type!=='review'){
     const grid=page(cases,['Сигнал','Назначение','Получатель','Итог ¹','Переходы','Δ min, мс','Δ max, мс','Катушки','Основания'],([r,q])=>
        tr([name(r.signal),str(names[r.signal]?.title),mono(r.targets.join(', ')||'—'),grade(q),state(q),ms(q.low),ms(q.high),
          mono(r.coils.length),r.pending.length?chip('Сверить · '+r.pending.length,'basis',r.pending[0]):str(r.basis_current?'В силе':'—')]),60);
     return sheet(div(label+grid,'ratedRows effectBoard'),
       '¹ Логика / с контактами · В режимах с питанием совпал итог '+summary.settled+' из '+summary.authored+
       ' · Сопоставлены переходы '+summary.paired+' из '+summary.authored+' · Передача на оборудование отдельно.')
   }
   const relevant=cases.map(([r])=>info[r.signal]);
   const moves=cases.some(([r])=>info[r.signal]?.response);
   function response(d){
     if(!d)return [mono('—'),mono('—')];
     const names={untracked:'Нет модели',boundary:'На границе',commuted:'Сработал',rest:'Без движения',
        load:'Нагрузка',interface:'Стык',unassigned:'Нет привязки'};
     const text=d.bodies.flatMap(r=>r.spans.map(s=>num(s.start,2)+' – '+(s.pending?'…':num(s.end,2))));
     const cls=['boundary','untracked','unassigned'].includes(d.state)?'alert':'plain';
     return [pill(names[d.state],cls),text.length?text.map(mono).join('<br>'):mono('—')]
   }
   const sources=table(['Сигнал','Начало, мс','Всего, мс','Итог ¹','Катушка','Питание, мс',
       ...(moves?['Якорь','Притянут, мс']:[]),'Выходы','Без пары'],
      cases.map(([r,q])=>{
        const a=info[r.signal];
        return tr([name(r.signal),ms(q.first),ms(q.duration),grade(q),
          a.coils.length?mono(a.coils.join(' · ')):a.loads.length?sub('Без катушки'):sub('Без местной нагрузки'),
          a.energy.length?mono(a.energy.map(v=>num(v.width,1)+(v.pending?'…':'')).join(' · ')):mono('—'),
          ...(moves?response(a.response):[]),val(a.targets.length,0),a.targets.length?mono(a.conflicting):mono('—')])
      }),'effectSource');
   const paths=relevant.flatMap(z=>z.targets.map(t=>({z,t})));
   const links=paths.length?page(paths,['Откуда','Зависимость по формуле','Получатель','На выходе','Δ max, мс','Итог'],({z,t})=>
     tr([name(z.signal),t.path.length===1?sub('Прямой выход'):t.path.slice(1).map(name).join(' → '),
         mono(t.targets.join(', ')),state(t),ms(t.high),test(t.final_equal,'Совпал','Разный')]),36):'';
   return sheet(div(label+sources+links,'ratedRows effectBoard ratedGroupList'),
       '¹ Логика / с контактами. На границе · питание меняется в момент срабатывания. Связь по формуле не доказывает причину изменения.')
 }
 function deltaBar(){
   const scopes=D.service_delta.series.map(q=>[q.id,q.title]);
   return combo('deltaCase',scopes,opts.deltaCase||scopes[0]?.[0],'Последовательность')+
     combo('deltaKind',[['all','Заданные функции'],['review','Разная последовательность'],['end','Итог разный'],
       ['lag','Только сдвиг'],['equal','Фронты совпали'],['quiet','Постоянный уровень'],['extra','Добавил компилятор']],
       opts.deltaKind||'all','Вид изменения');
 }
 function compareWave(row,ms,captions=['Логика','С контактами']){
   const dx=t=>+(2+Math.min(1,t/Math.max(1,ms))*218).toFixed(3);
   const path=(a,y)=>{
     let s='M2 '+y;
     a.forEach((t,i)=>{s+='H'+dx(t)+'V'+(i%2?y:y-8)});
     return s+'H220';
   };
   const marker=t=>'<path class="unpaired" d="M'+dx(t)+' 1v28"/>';
   const describe=seq=>seq.length?seq.map((t,i)=>(i%2?'↓':'↑')+num(t,2)).join(' '):'0';
   const help=esc(captions[0]+', мс · '+describe(row.ideal)+' / '+captions[1]+', мс · '+describe(row.delayed));
   return '<svg class="deltaPlot" viewBox="0 0 222 30" role="img" aria-label="'+help+'" preserveAspectRatio="none"><title>'+help+'</title>'+
     '<path class="grid" d="M2 11H220 M2 27H220 M56 0V30 M111 0V30 M165 0V30"/>'+
     '<path class="ref" d="'+path(row.ideal,11)+'"/><path class="meas" d="'+path(row.delayed,27)+'"/>'+
     row.lost.concat(row.extra).map(marker).join('')+'</svg>';
 }
 function deltas(){
   const s=D.service_delta,subtype=opts.deltaKind||'all';
   const time=s.series.find(x=>x.id===opts.deltaCase)||s.series[0];
   if(!time)return sheet(note('Нет парных записей'));
   const rank={end:0,different:1,lag:2,equal:3,quiet:4};
   const rows=time.rows.filter(r=>{
     if(!match([r.signal,D.logic?.[r.signal]?.title]))return false;
     if(subtype==='extra')return r.generated;
     if(r.generated)return false;
     return subtype==='all'||subtype===r.status||subtype==='review'&&rank[r.status]<=1
   }).sort((a,b)=>rank[a.status]-rank[b.status]||b.unequal_ms-a.unequal_ms||a.signal.localeCompare(b.signal));
   const ms=t=>t==null?mono('—'):val(t,2);
   const id=x=>chip(x,'showFn',x);
   const tags={end:()=>test(false,'','Итог разный'),different:()=>test(false,'','Без пары'),lag:()=>pill('Сдвиг','alert'),
     equal:()=>test(true,'Совпали',''),quiet:()=>sub('Постоянный')};
   const label=(a,b)=>a+' / '+b;
   const band=sel.rated==='ratedDelta';
   const details=[];
   if(!band)rows.forEach(q=>{
     q.deltas.forEach(p=>details.push({q,ref:p.t,got:p.got,level:p.level,ms:p.initial?null:p.ms,state:p.initial?'initial':'paired'}));
     q.lost.forEach(t=>details.push({q,ref:t,got:null,level:+(q.ideal.indexOf(t)%2===0),state:'missing'}));
     q.extra.forEach(t=>details.push({q,ref:null,got:t,level:+(q.delayed.indexOf(t)%2===0),state:'extra'}));
   });
   details.sort((a,b)=>(a.ref??a.got)-(b.ref??b.got)||a.q.signal.localeCompare(b.q.signal));
   const stamp=({state,ms:m})=>state==='initial'?sub('Начальный уровень'):state==='paired'?m?pill('Сдвиг','alert'):test(true,'Совпал',''):
        test(false,'',state==='extra'?'Только с контактами':'Только в логике');
   const list=band?page(rows,['Сигнал','Назначение','Логика / с контактами','Старт','Итог','Δ min, мс','Δ max, мс','Различие, мс','События'],q=>
     tr([id(q.signal),str(D.logic?.[q.signal]?.title),compareWave(q,time.end),mono(label(...q.start)),
       mono(label(q.ideal.length%2,q.delayed.length%2)),ms(q.low),ms(q.high),ms(q.unequal_ms),tags[q.status]()]),48):
     page(details,['Сигнал','Назначение','Уровень','Логика, мс','С контактами, мс','Δ, мс','Событие'],p=>
       tr([id(p.q.signal),str(D.logic?.[p.q.signal]?.title),mono(p.level?'↑ 1':'↓ 0'),ms(p.ref),ms(p.got),ms(p.ms),stamp(p)]),60);
   return sheet(div(list,'ratedRows ratedDelta'),band?
     'Сверху логика, снизу модель контактов · 0 – '+num(time.end,1)+' мс · Δ по парным фронтам без начального уровня · Красная метка — нет пары':
     'Время от пуска. Смена входа или новая команда завершает поиск пары. Место сигнала на выводе привода показано отдельно.')
 }
 function proofBoard(){
   const src=D.service_trace,info=src.summary;
   const track=src.timeline.find(q=>q.case===opts.ratedCase)||src.timeline[0];
   if(!track)return sheet(note('Нет штатных наблюдений'));
   const query=opts.ratedState||'all';
   const list=src.functions.map(q=>({...q,point:q.records.find(m=>m.case===track.case)})).filter(q=>{
     if(!q.point||!match([q.signal,D.logic?.[q.signal]?.title,q.via]))return false;
     if(query==='extra')return q.generated;
     if(q.generated)return false;
     if(query==='change')return q.point.changed.length>0;
     if(query==='direct')return q.point.mentioned>0;
     if(query==='inline')return q.kind==='inline';
     if(query==='low'||query==='high')return q.point.seen.join('')===(query==='low'?'0':'1');
     return true;
   });
   const line=q=>{
     const v=q.point,ok=q.kind==='inline'?q.via_checked:q.direct;
     return tr([chip(q.signal,'showFn',q.signal),str(D.logic?.[q.signal]?.title),
       mono(v.bits?v.bits[0]+' → '+v.bits.slice(-1):'—'),strip(v,track),val(v.changed.length,0),val(v.on_ms,0),
       val(v.mentioned,0),q.transfer?mono('✓'):mono('—'),
       ok===true?mono(q.kind==='inline'?'Потребители':q.kind==='program'?'Обмен':q.kind==='instrument'?'Прибор':'Цепь'):mono('—')]);
   };
   return sheet(page(list,['Сигнал','Назначение','Изм.','0 – '+num(track.duration,0)+' мс','Фронтов','1, мс','Условий','Логика','Сверка'],line,60),
      num(info.functions,0)+' задано · '+num(info.generated,0)+' добавил компилятор · «Условий» — число прямых наблюдений. Постоянный уровень не доказывает переключение.');
 }
 function moves(){
   const s=D.service_trace,summary=s.summary;
   const rows=s.movements.filter(x=>match([x.duty,DUTY[x.duty]?.title,x.signal,x.role,x.card,x.same_time]));
   const render=m=>{
     const trigger=m.source==='manual'?str('Вручную'):m.signal?chip(m.signal,'showFn',m.signal):str('Условие модели');
     const observed=Object.entries(m.same_time||{}).map(([k,v])=>chip(k+' = '+Number(v),'showFn',k)).join('');
     const position=v=>v==null?'—':typeof v==='boolean'?num(+v,0):v;
     return tr([chip(m.duty,'duty',m.duty),trigger,val(m.begin,0),val(m.due,0),val(m.time,0),
        val(m.ms,0),mono(position(m.requested)+' → '+position(m.position)),test(m.passed,'Совпало','Расхождение'),
        observed||mono('—'),chip('↗','plot',m.case)]);
   };
   return sheet(table(['Узел','Начало','Старт, мс','Расчёт','Модель','Δt, мс','Задано → итог','Время и итог','Сигналы в тот же момент','Ход'],rows.map(render),'ratedMoves'),
     num(summary.aligned,0)+' из '+num(summary.motions,0)+' · Показаны события модели. Совпадение времени само по себе не устанавливает связь с отдельным датчиком.');
 }
 const states={mismatch:'Расхождение',unresolved:'Нужны данные',met:'Совпало',absent:'Условие не возникло',outside:'Вне выборки'};
 function selectedPickups(){
   const d=D.service_energy;
   const key=d.rows.find(z=>z.case===opts.feedCase)?.case||d.rows[0].case;
   const rows=d.coils.flatMap(c=>c.periods.filter(v=>v.case===key&&Array.isArray(v.feed)).map(v=>({c,v,k:c.id+'@'+v.start})));
   const selected=rows.find(x=>x.k===opts.feedPick)||rows[0];
   return {rows,selected}
 }
 function energyCanvas(){
   const s=selectedPickups().selected;
   if(!s)return sheet(note('В выбранной записи нет включений с указанным путём.'));
   const {c,v}=s;
   const item={via:'coil',owner:c.id,signal:c.signal,left:c.start,right:c.back};
   const segments=[...v.feed,item,...v.back];
   const longest=Math.max(...segments.map(p=>Math.max(p.owner?.length||0,p.signal?.length||0)));
   const gap=Math.max(187,10*longest+32);
   const bands=Math.ceil(segments.length/6),n=Math.ceil(segments.length/bands);
   const margin=Math.max(114,47+Math.max(...c.pair.map(s=>s.length))*8);
   const width=Math.max(665,n*gap+2*margin+18,200+9*(D.logic?.[c.signal]?.title||'').length),pitch=(width-2*margin)/n;
   const canvas=segments.map((p,i)=>{
     const row=Math.floor(i/n),rev=row%2===1,u=i%n;
     const x=margin+pitch*((rev?n-1-u:u)+.5),y=143+row*157;
     return {p,x,y,sign:rev?-1:1}
   });
   const hot='var(--safe)',lead=(a,b,x,y)=>ln(a,b,x,y,'wire live');
   let scene=txt(28,29,c.signal+'  ·  '+num(v.start,3)+' мс','title','start')+
     txt(28,54,D.logic?.[c.signal]?.title||names?.[c.signal]?.title||c.id,'caption','start')+
     txt(width-28,29,c.supply,'tech','end')+txt(width-28,54,v.start===0?'Питание в начале записи':'Появление питания','caption','end');
   const coilById=new Map(D.service_energy.coils.map(z=>[z.id,z]));
   const first=canvas[0],last=canvas.at(-1);
   scene+=lead(36,first.y,first.x-19,first.y)+dot(36,first.y,3,hot)+
     txt(36,first.y-12,c.pair[0],'small','start');
   for(let i=0;i<canvas.length;i++){
     const {p,x,y,sign}=canvas[i],next=canvas[i+1];
     const conditional=!!p.conditional,body=p.via==='coil',moving=coilById.get(p.owner);
     const validPins=p.pins?.length===2;
     const kind=p.kind==='nc'?'НЗ':'НО';
     let note=body?bodies[p.owner]?.coil||'Катушка':conditional?
         ({sink:'Управляемый выход',buffer:'Развязка',memory:'Состояние памяти'})[p.via]:
         kind+'   '+(validPins?p.pins.join(' → '):'Выводы ?');
     const lastSwitch=moving?.events.filter(q=>q.case===v.case&&q.t<=v.start).filter((q,j,a)=>q.moved!==(a[j-1]?.moved??false)).at(-1);
     const picked=moving?.periods.filter(w=>w.case===v.case&&w.start<=v.start&&w.end>=v.start&&w.feed);
     const previous=!body&&!conditional&&p.kind==='no'&&lastSwitch?.moved&&picked?.length&&picked.at(-1).start<v.start?picked.at(-1):null;
     const view=previous?'pickupView':bodies[p.owner]?'body':D.logic?.[p.signal]?'showFn':null;
     const key=previous?p.owner+'@'+previous.start:view==='showFn'?p.signal:p.owner;
     let art='';
     if(body){
       art=schemaInk.figure('coil',x,y,19/16,hot);
     }else if(conditional){
       art='<path class="wire" stroke-dasharray="4 4" d="M'+(x-19)+' '+y+'h38"/>'+schemaInk.figure(p.kind==='ton'?'onDelay':p.kind==='tof'?'offDelay':'memory',x,y-19,.75);
     }else{
       const signInk=schemaInk.contact({id:p.contact,drive:p.signal,owner:p.owner,kind:p.kind},0,0,19,true,true);
       art='<g transform="translate('+x+' '+y+') scale('+(p.reverse?-sign:sign)+' 1)">'+signInk+'</g>'
     }
     const stamp=!body&&!conditional&&lastSwitch?.moved===(p.kind==='no')?
       'Замкнут с '+num(lastSwitch.t,3)+' мс':previous?'Открыть питание':'';
     const content=rect(x-pitch/2+8,y-62,pitch-16,125,'hotzone',0)+art+
       txt(x,y-47,p.owner||p.contact||'','small')+txt(x,y-30,p.signal,'tech')+
       txt(x,y+28,note,body||conditional||!validPins&&!conditional?'small':'caption')+
       (stamp?txt(x,y+48,stamp,'caption'):'');
     scene+=group(view,content,key,p.left+' → '+p.right+(previous?' · Показать питание катушки':''));
     if(next){
       const bx=x+19*sign,ex=next.x-19*next.sign;
       if(y===next.y)scene+=lead(bx,y,ex,y);
       else{
         const corner=sign===1?width-35:35;
         scene+=lead(bx,y,corner,y)+lead(corner,y,corner,next.y)+lead(corner,next.y,ex,next.y);
       }
     }
   }
   const dest=last.sign===1?width-36:36;
   scene+=lead(last.x+19*last.sign,last.y,dest,last.y)+dot(dest,last.y,3,hot)+
     txt(dest,last.y-12,c.pair[1],'small',last.sign===1?'end':'start');
   draw(width,last.y+109,scene,'Замкнутый путь в начале интервала. НО и НЗ обозначают исходное положение. Пунктир показывает заданное состояние.')
 }
 function energyBar(){
   const names={plant:'Пуск',path:'С командой',load:'С нагрузкой'};
   const cases=new Map(D.service_effects.periods.map(q=>[q.id,names[q.kind]||q.title]));
   const rows=D.service_energy.rows;
   const list=selectedPickups();
   const menu=opts.feedFilter==='trace'&&list.rows.length?
      combo('feedPick',list.rows.map(x=>[x.k,x.c.id+'  ·  '+num(x.v.start,3)+' мс']),list.selected.k,'Фронт питания'):'';
   return combo('feedCase',rows.map(a=>[a.case,cases.get(a.case)||a.case]),rows.find(a=>a.case===opts.feedCase)?.case||rows[0].case,'Штатная запись')+
     combo('feedFilter',[['all','Все катушки'],['on','Получали питание'],['off','Без включения'],['bad','Расхождения'],['edges','События'],...(list.rows.length?[['trace','Путь при включении']]:[])],
        opts.feedFilter||'all','Цепь')+menu
 }
 function energyBoard(){
   const d=D.service_energy,k=opts.feedFilter||'all',r=d.rows.find(a=>a.case===opts.feedCase)||d.rows[0];
   if(k==='trace')return energyCanvas();
   const head=stats([['Катушек',r.tracked],['Получали питание',r.driven],['Моментов',r.frames],
     ['Без смены сигналов',r.moves_only],['Контактов с задержкой',r.timed_poles],['По входам',r.observed_poles],
     ['Несовпадений',r.disagree]]);
   const bad=new Set(d.windows.filter(v=>v.case===r.case).map(v=>v.id));
   const key=k=>D.logic?.[k]?chip(k,'showFn',k):mono(k);
   const events=[];
   const items=d.coils.filter(c=>match([c.id,c.signal,c.supply,c.start,c.back,c.pair,D.logic?.[c.signal]?.title])).map(c=>{
     const list=c.events.filter(x=>x.case===r.case),miss=bad.has(c.id);
     const fronts=n=>list.filter((x,i)=>x[n]!==(list[i-1]?.[n]??false)).map(x=>x.t);
     if(k==='edges')list.forEach(x=>events.push({c,x}));
     const ideal=fronts('conducting'),delayed=fronts('moved');
     return {c,miss,ideal,delayed,lost:[],extra:[],first:ideal[0],after:delayed[0]}
   }).filter(q=>k==='on'?q.ideal.length:k==='off'?!q.ideal.length:k==='bad'?q.miss:true)
     .sort((a,b)=>+b.miss-+a.miss||(a.first??Infinity)-(b.first??Infinity)||a.c.id.localeCompare(b.c.id));
   const link=c=>bodies[c.id]?chip(c.id,'body',c.id):mono(c.id);
   const stamp=v=>v==null?mono('—'):val(v,3);
   const when=(c,t)=>c.periods.find(x=>x.case===r.case&&x.start===t&&x.feed)?chip(num(t,3),'pickupView',c.id+'@'+t):stamp(t);
   const tableBody=k==='edges'?page(events.sort((a,b)=>a.x.t-b.x.t),
     ['Катушка','Функция','t, мс','Симулятор','Путь тока','Якорь','Сверка питания'],({c,x})=>
       tr([link(c),key(c.signal),when(c,x.t),mono(+x.reported),mono(+x.conducting),mono(+x.moved),test(x.reported===x.conducting,'Совпало','Различие')]),52):
     page(items,['Катушка','Функция','Питание','Начало','Возврат','Путь тока / якорь','Питание, мс','Якорь, мс','Сверка питания'],q=>
       tr([link(q.c),key(q.c.signal),mono(q.c.supply),mono(q.c.start),mono(q.c.back),compareWave(q,r.duration,['Путь тока','Якорь']),
           when(q.c,q.first),stamp(q.after),q.miss?pill('Сверить','bad'):q.ideal.length?test(true,'Совпало',''):sub('Без включения')]),42);
   return sheet(div(head+tableBody,'ratedRows ratedDelta'),k==='edges'?
     'Питание рассчитано по контактам и обратному пути. Внешние входы, шины и выходы памяти заданы моделью.':
     'Первые фронты от начала записи · 0 … '+num(r.duration,2)+' мс · Сверка с журналом симулятора. Работа без напряжения не подтверждает включение.')
 }
 function obligationBar(){
   const sheet=D.service_implications;
   return combo('observationMode',[['interval','Интервалы'],
        ...(sheet.summary.switching?.traced?[['contactTime','Путь задержки · '+sheet.summary.switching.traced]]:[]),
        ['logical','Условия с задержками'],
        ...(sheet.conflicts?[['opposite','Конфликт уровней · '+(sheet.summary.opposed+sheet.summary.ideal_opposed)]]:[])],
       opts.observationMode||'interval','Штатная работа')+
       (opts.observationMode==='logical'?combo('timedMatch',[['all','Все условия'],...Object.keys(states).map(k=>[k,states[k]+' · '+sheet.summary.actual[k]])],opts.timedMatch||'all','С контактами'):'')
 }
 function timedObligations(){
    const d=D.service_implications,s=d.summary;
    const header=stats([['Штатных записей',s.periods],['Условий',s.actual.total],['Расхождений в логике',s.reference.mismatch],
       ['С задержкой',s.actual.mismatch],['Разных интервалов',s.intervals],['Без конца',s.open]]);
    const names={plant:'Пуск',path:'С командой',load:'С нагрузкой'};
    const runs=new Map(D.service_effects.periods.map(q=>[q.id,names[q.kind]||q.title]));
    const icon=k=>k==='met'?pill(states[k],'info'):k==='mismatch'?pill(states[k],'bad'):sub(states[k]);
    if(opts.observationMode==='opposite'&&d.conflicts){
      const ops=Object.entries(d.conflicts).flatMap(([model,all])=>all.map(row=>({...row,model})));
      const spec=new Map(d.rows.map(q=>[q.id,q]));
      const list=ops.filter(q=>match([q.signal,q.period,q.zero,q.one,q.refs,Object.keys(q.trigger)]));
      const by=(ids,k)=>ids.map(id=>mono(spec.get(id)[k])).join('<br>');
      const level=(q,n,ids)=>tr([str(runs.get(q.period)||q.period),
        str(q.model==='actual'?'С контактами':'Логика'),
        D.logic?.[q.signal]?chip(q.signal,'showFn',q.signal):mono(q.signal),
        mono(ids.join(' · ')),by(ids,'given'),by(ids,'must'),mono(q.level),pill(String(n),n===q.level?'info':'bad')]);
      const rows=list.flatMap(q=>[level(q,1,q.one),level(q,0,q.zero)]);
      const details=list.map(q=>tr([mono(q.signal),val(q.start,2),q.pending?mono('…'):val(q.until,2),
        q.pending?mono('—'):val(q.duration,2),mono(Object.entries(q.trigger).map(([k,v])=>k+'='+v).join('   '))]));
      const ids=[...new Set(list.flatMap(q=>q.refs))];
      const basis=ids.length?table(['Основания выбранных условий'],Array.from({length:Math.ceil(ids.length/5)},(_,i)=>tr([references(ids.slice(i*5,i*5+5))])),'oppositeBasis'):'';
      return sheet(div(header+table(['Сигнал','С, мс','До, мс','Δt, мс','Уровни в начале'],details,'oppositeInputs')+
        table(['Запись','Модель','Сигнал','Условие','Когда','Требует','Есть','Нужно'],rows,'oppositeBits')+basis,'ratedRows'),
        'Сравнение одновременных требований к одному сигналу. Красный показывает несовпадение. Проверены только обязательные уровни.')
    }
    if(opts.observationMode==='logical'){
      const list=d.rows.filter(x=>(!opts.timedMatch||opts.timedMatch==='all'||opts.timedMatch===x.actual.status)
            &&match([x.id,x.title,x.refs,x.must,x.given,x.actual.spans.map(y=>y.unmet)]))
            .sort((a,b)=>Object.keys(states).indexOf(a.actual.status)-Object.keys(states).indexOf(b.actual.status));
      const item=x=>tr([mono(x.id),str(x.title),mono(x.given),mono(x.must),
        icon(x.reference.status),icon(x.actual.status),mono(x.actual.spans.map(y=>num(y.from_ms,2)).join(' · ')||'—'),
        x.refs.slice(0,3).map(k=>chip(k,'basis',k)).join(' ')]);
      return sheet(div(header+page(list,['Условие','Назначение','Когда','Ожидается','Логика','С контактами','Начало, мс','Основания'],item,40),'ratedRows timedExpect'),
        'Одни и те же штатные записи. Условие, которое ни разу не возникло, остаётся без подтверждения.')
    }
    const endings={met:'Выполнено позже',pending:'До конца записи',changed:'Изменился состав',released:'Условие снято'};
    const lines=d.intervals.filter(x=>match([x.period,runs.get(x.period),x.properties,Object.keys(x.levels),endings[x.end]]));
    const max=Math.max(1,...d.intervals.map(x=>x.duration??0));
    if(opts.observationMode==='contactTime'&&s.switching){
      const list=d.intervals.flatMap(x=>(x.switches||[]).map(z=>({x,z}))).filter(({x,z})=>
        match([x.properties,x.period,runs.get(x.period),z.signal,z.owner,z.contact,z.drive,z.pins,z.path]));
      const key=k=>D.logic?.[k]?chip(k,'showFn',k):mono(k);
      const track=z=>{
        const start=z.before_ms*220/max,duration=z.travel_ms*220/max;
        const help=esc('До катушки '+num(z.before_ms,3)+' мс · движение '+num(z.travel_ms,3)+' мс');
        return '<svg class="delayTime" viewBox="0 0 220 16" preserveAspectRatio="none" role="img" aria-label="'+help+'"><title>'+help+
          '</title><rect class="base" y="4" width="220" height="8"/><rect class="before" y="4" width="'+start+
          '" height="8"/><rect class="after" x="'+start+'" y="4" width="'+duration+'" height="8"/><path d="M'+start+' 1v14" stroke="currentColor"/></svg>'
      };
      const rows=({x,z})=>tr([str(runs.get(x.period)||x.period),key(z.signal)+mono(' → '+z.level),val(x.start,3),
        bodies[z.owner]?chip(z.owner,'body',z.owner):mono(z.owner),
        str(z.excited?'Питание подано':'Питание снято'),mono((z.pins.join('–')||'—')+' · '+(z.closed?'замк.':'разомк.')),
        val(z.before_ms,3),val(z.travel_ms,3),track(z),val(x.duration,3),val(x.until,3),
        z.agrees==null?mono('—'):test(z.agrees,num(z.catalog_ms,3),num(z.catalog_ms,3)),mono(x.properties.length)]);
      return sheet(div(header+page(list,['Запись','Сигнал','Начало, мс','Катушка','Событие','Контакт','До катушки, мс','Ход, мс',
        '0 … '+num(max,3)+' мс','Всего, мс','Конец, мс','Ход по модели, мс','Условий'],rows,36),'ratedRows contactTimes'),
        'Черта отмечает смену питания катушки. Справа от неё показано время до переключения контакта. Совпадение с моделью не задаёт допустимую задержку.')
    }
    const show=x=>Object.entries(x.levels).map(([k,v])=>(D.logic?.[k]?chip(k,'showFn',k):mono(k))+mono(' = '+v)).join(sep)||sub('Выражение');
    const ids=x=>mono(x.properties.slice(0,2).join(' · '))+(x.properties.length>2?sep+sub('ещё '+(x.properties.length-2)):'');
    const row=x=>tr([str(runs.get(x.period)||x.period),show(x),val(x.start,3),x.until==null?mono('—'):val(x.until,3),
           x.duration==null?pill('открыт','alert'):val(x.duration,3),bar(x.duration,max,'мс'),str(endings[x.end]),
           mono(x.properties.length),ids(x)]);
    return sheet(div(header+page(lines,['Запись','Уровень','С, мс','До, мс','Δt, мс','Доля от макс.','Завершение','Число','Условия'],row,35),'ratedRows timedSpans'),
      'Строка объединяет один и тот же сигнал и интервал. Длительность расхождения не задаёт допуск.')
 }
 function conditionBar(){
   const s=D.service_conditions.summary;
   return combo('ratedTest',[['all','Все условия · '+s.total],...Object.entries(states).map(([k,v])=>[k,v+' · '+s[k]])],opts.ratedTest||'all','Результат в опытах')
 }
 function conditions(){
   const d=D.service_conditions,s=d.summary,keys=Object.keys(states);
   const list=d.rows.filter(x=>(!opts.ratedTest||opts.ratedTest==='all'||x.status===opts.ratedTest)&&match([x.id,x.title,x.refs,x.given,x.must,states[x.status]]))
     .sort((a,b)=>keys.indexOf(a.status)-keys.indexOf(b.status));
   function cause(q){
     const v=Object.entries(q?.witness||{}).map(([k,f])=>mono(k+'='+f));
     return v.length?div(v.join(sep),'motionInline'):''
   }
   const rows=list.map(x=>{
     const main=x.events.find(z=>!z.met)||x.events[0];
     const at=main?chip(main.case+' · '+num(main.t,0)+' мс','plot',main.case)+cause(main):x.missing.length?mono(x.missing.join(', ')):mono('—');
     return tr([mono(x.id)+sep+str(x.title),mono(x.given),mono(x.must),
       x.status==='met'||x.status==='mismatch'?test(x.status==='met',states.met,states.mismatch):pill(states[x.status],x.status==='unresolved'?'alert':''),
       val(x.events.length,0),at,x.refs.map(k=>chip(k,'basis',k)).join(' ')])
   });
   return sheet(table(['Условие','Когда','Ожидается','Наблюдение','Точек','Первое расхождение или событие','Основания'],rows,'ratedConditions'),
     num(s.points,0)+' событий · '+num(s.evaluated,0)+' проверок · '+num(s.failures,0)+' расхождений. Результат относится только к показанным опытам.')
 }
 function groups(){
   const q=D.service_groups,info=q.summary;
   const tag=v=>chip(v,'showFn',v);
   const title=x=>x.role==='cold_separated'?'Пусковой путь':'Рабочий путь';
   const visible=q.plans.filter(x=>match([x.signal,title(x),x.members,x.legs,x.selected,x.card?.model,x.wiring]));
   const heading=table(['Контроль','Обратная связь','Кандидат','Групп','Контактов','Уровень','Наблюдение'],
     visible.map(x=>tr([str(title(x)),tag(x.signal),mono(x.card?.model||'—'),val(x.legs.length,0),val(x.poles,0),
          mono(x.coverage?.join(' · ')||'—'),!x.selected?pill('Нужен аппарат','alert'):!x.matched?test(false,'','Расхождение'):
          x.coverage.length===2?test(true,'Оба уровня',''):pill('Один уровень','alert')])),'ratedGroups');
   const plans=visible.filter(x=>x.selected);
   const pin=q=>mono(q.pins[0])+cadMarks.icon(q.actual==='nc'?'closed':'open',q.actual==='nc'?'Размыкающий':'Замыкающий')+mono(q.pins[1]);
   const ports=table(['Сигнал','Источник','Начало','Соединение','Контакты в аппаратах','Конец'],
     plans.flatMap(x=>x.wiring.map(z=>tr([tag(x.signal),tag(z.rail),mono(z.left),str(z.method==='series'?'Последовательно':'Параллельно'),
       z.wires.map(a=>'<span class="ratedPin">'+chip(a.device,'device',a.device)+pin(a)+'</span>').join(''),mono(z.right)]))),'ratedWires');
   const levels=table(['Последовательность','От пуска, мс','Сигнал','Главные контакты','Проводимость ветвей','Сверка'],
     plans.flatMap(x=>x.evidence.flatMap(k=>k.rows.map(z=>tr([
       chip(k.key,'plot',k.key)+(k.button?sep+tag(k.button):''),val(z.t,0),tag(x.signal)+mono(+z.indication),
       Object.entries(z.positions).map(([a,b])=>chip(a+' = '+Number(b),'device',a)).join(''),
       x.wiring.map((b,i)=>mono(b.rail+' '+Number(z.paths[i].actual))).join(sep),
       test(z.matched,'Совпало','Проверить')])))),'ratedLevels');
   const power=table(['Аппарат','Питание','Команда','Пара катушки','Пуск, Вт','Удержание, Вт','Силовые полюса','Парный аппарат'],
     plans.flatMap(q=>q.members.map(p=>{
       const lock=D.service_groups.locks.find(x=>x.work===p.id||x.cold===p.id);
       const other=lock&&(lock.work===p.id?lock.cold:lock.work);
       return tr([chip(p.id,'device',p.id),tag(p.source)+mono(p.coil_v+' В'),tag(p.command),mono(p.coil_pins.join(' – ')),
         val(q.card.begin_w,2),val(q.card.hold_w,2),mono(p.poles.map(z=>z.pins.join('–')).join(' · ')),other?chip(other,'device',other):mono('—')])
     })),'ratedPairs');
   return sheet(div(heading+ports+levels+power,'ratedRows ratedGroupList'),
     'Предложение по выводам · совпало '+info.matched+' из '+info.samples+' · Оба уровня у '+info.both_levels+' из '+info.proposals+' · Выдержки оставлены по модели. Замена не принята.')
 }
 function dryOutputs(){
   const q=D.service_pairs;
   const issues={endpoint:'Выход',powered:'Есть питание',unproved:'Проводимость',terminals:'Выводы',group:'Общая группа',shared:'Общий узел',route:'Путь'};
   const tag=n=>n?chip(n,'showFn',n):mono('—');
   const note=p=>p?.hypothesis?pill('Предложение','alert'):str(p?(p.derived?'Своя команда':'Общая команда'):'');
   const list=q.rows.filter(matchRow);
   const head=table(['Граница','Действие','Выход','Реализация','Выводы изделия','Смежник'],
     list.map(x=>tr([mono(x.id),x.transform?.hypothesis?str('Разрешение · 0 / 1'):str(x.title),tag(x.signal),
       x.transform?tag(x.transform.driver)+sep+note(x.transform):mono(x.supply||'—'),
       x.isolated?test(true,'Разделены',''):pill(x.issues.map(k=>issues[k]).join(' · '),'alert'),
       x.confirmed?str('По источнику'):pill('Нужно подтверждение','alert')])),'ratedExternal');
   const parts=table(['Выход','Сеть от','Команда','Аппарат','Группа','Контакт','Выводы','Сеть до'],list.flatMap(x=>x.contacts.map(w=>
      tr([mono(x.id),mono(w.left),tag(w.drive),bodies[w.owner]?chip(w.owner,'body',w.owner):devices[w.owner]?chip(w.owner,'device',w.owner):mono(w.owner),
        val(w.group,0),mono(({no:'НО',nc:'НЗ'})[w.kind]||w.kind),mono(w.pins.join(' – ')||'—'),mono(w.right)]))),'ratedExtWires');
   return sheet(div(head+parts,'ratedRows'),'Местные цепи · отделено '+q.summary.isolated+' из '+q.summary.outputs+
     (q.summary.proposed?.length?' · Опытных разрешений '+q.summary.proposed.length+' · Уставка тока по ним не передаётся.':'.')+' Параметры принимающей стороны требуют отдельной проверки.')
 }
 function acActuators(){
   const q=D.service_actuators,tag=n=>chip(n,'showFn',n);
   const duty=n=>chip(DUTY[n]?.tag||n,'duty',n);
   const labels={thermal_screen:'Ток AC-1',opening:'Отключение',closing:'Включение',voltage:'Напряжение',poles:'Полюса',existing_article:'Исполнение'};
   const lines=[];
   for(const z of q.drives){
     const a=z.members[0];
     const rows=z.options.filter(x=>match([z.duty,a.command,a.id,x.model,x.article])).map(x=>tr([
        duty(z.duty),tag(a.command),mono(x.article),str(x.model),
        mono(num(a.coil_v)+' В'),val(1000*x.hold_w/a.coil_v,1),val(1000*x.begin_w/a.coil_v,1),
        mono(num(x.make_ms)+' / '+num(a.make_ms)),mono(num(x.open_ms)+' / '+num(a.open_ms)),
        !x.matched?pill(x.blocks.map(b=>labels[b]||b).join(' · '),'alert'):x.article===z.selected?pill('В расчёте'):str('Вариант')]));
     if(rows.length)lines.push(table(['Цепь','Команда','Код','Контактор','Катушка','Удержание, мА','Пуск, мА','Вкл. / лимит, мс','Откл. / лимит, мс','Подбор'],rows,'ratedDrives'))
   }
   for(const z of q.shunts.filter(matchRow)){
     const p=z.profile;
     lines.push(table(['Цепь','Расцепитель','Команда','Цепь катушки','Напряжение','Пусковой диапазон, А','Не назначены выводы'],
       [tr([duty(z.duty),mono(z.article),tag(z.signal),mono(z.output.join(' – ')),mono(num(z.v)+' В'),
         mono(p.inrush_ma.map(a=>num(a/1000,2)).join('…')),mono(z.unmapped.join(', ')||'—')])],'ratedShunt'));
     if(z.events.length)lines.push(table(['Пуск','Начало, мс','Конец, мс','Команда, мс','Минимум, мс','Длительность команды'],
       z.events.map(e=>tr([chip(e.title,'plot',e.source),val(e.start,1),val(e.end,1),val(e.ms,1),val(p.min_ms,1),
         e.duration_ok==null?pill('Неполный интервал','alert'):test(e.duration_ok,'Достаточна','Короткая')])),'ratedShuntEvents'))
     if(z.cutoff&&z.events.some(e=>e.coil)){
       const u=z.cutoff;
       lines.push(table(['Катушка','Общий вывод','Положение автомата','Разомкнут, мс','Замкнут, мс','Нет данных, мс','Замыкание, мс','Запас до замыкания, мс'],
         z.events.filter(e=>e.coil).map(e=>{
           const b=e.coil;
           return tr([mono(u.coil.join(' – ')),mono(u.common.join(' / ')),Object.keys(u.feedback).map(tag).join(sep),
             val(b.isolated_ms,1),val(b.possible_ms,1),b.unobserved_ms?pill(num(b.unobserved_ms,1),'alert'):val(0,1),
             b.close_at==null?mono('—'):val(b.close_at,1),b.margin_ms==null?mono('—'):val(b.margin_ms,1)])
         }),'ratedShuntContact'))
     }
   }
   return sheet(div(lines.join(''),'ratedRows'),'Токи катушек рассчитаны для номинального напряжения. Длительность команды и время протекания тока могут различаться. Категория применения требует проверки.')
 }
 function powerRun(){
   const entries=D.service_currents.sequences;
   return entries[opts.ratedRunId]||entries[entries.length-1]
 }
 function powerSelect(key){
   const s=powerRun(),rows=s.feeds,entries=D.service_currents.sequences;
   const item=v=>v.load_case?v.key+' · '+v.title:v.button?v.key+' → '+v.button:v.title||v.key;
   return combo('ratedRunId',entries.map((v,i)=>[String(i),item(v)]),String(entries.indexOf(s)),'Последовательность')+
     (key==='ratedCurrentSteps'?combo('ratedSupply',rows.map(r=>[r.supply,r.supply+' · '+r.domain]),
       rows.find(r=>r.supply===opts.ratedSupply)?.supply||rows[0].supply,'Питание'):'')
 }
 function currents(){
   const q=D.service_currents,x=powerRun(),f=v=>v==null?mono('—'):val(v,2);
   const tag=k=>chip(k,'showFn',k);
   const stage=k=>chip(k,'ratedSupply',k);
   const range=v=>v&&v[1]?mono(num(v[0],2)+'…'+num(v[1],2)):mono('—');
   const lamps=v=>range(v?.lamps_ma);
   // A missing current never appears as a measured zero.
   const total=(v,k)=>!v||!v[k]&&v.without_operating.length?mono('—'):v.without_operating.length?mono(num(v[k],2)+' + ?'):f(v[k]);
   const partTag=z=>z?.kind==='communication'?chip(z.plate.label,'duty',z.plate.duty):z?.signal?tag(z.signal):'';
   const tags=k=>[...new Set(k.map(z=>partTag(q.roster[z])).filter(Boolean))].join('')||mono('—');
   const s=sel.rated;
   if(s==='ratedCurrents'){
      const view=x.feeds.filter(v=>match([v.supply,v.domain,v.observed,v.source,v.missing]));
      const rows=view.map(v=>{
        const a=v.estimate,e=v.pickup;
        return tr([stage(v.supply),mono(v.domain),val(v.total_active,0),f(a?.t),f(a?.coils_ma),f(a?.other_ma),f(a?.allowance_ma),
          lamps(a),a?.candidate_ma>a?.lamps_ma?.[1]?f(a.candidate_ma-a.lamps_ma[1]):mono('—'),
          total(a,'subtotal_ma'),total(e,'on_pickup_ma'),
          v.missing.length?pill('Нет данных · '+num(v.missing.length,0),'alert'):v.interrupted?.length?pill('Самоотключение','info'):a?mono('—'):sub('Нет питания')])
      });
      const ix=q.sequences.indexOf(x);
      const balances=(q.ratings||[]).filter(matchRow).map(z=>{
        const y=z.profile.find(a=>a.index===ix);
        if(!y)return '';
        const limit=y.remaining_ma<0?pill(num(y.remaining_ma,2),'bad'):f(y.remaining_ma);
        const pending=y.missing_at_peak.length;
        const condition=y.unknown.length?pill('Ток неизвестен · '+y.unknown.length,'alert'):y.assumed.length?
           str('Подбор · '+y.assumed.length):y.interrupted.length?str('Самоотключение'):str('По модели');
        const old=z.limiter_device===undefined;
        const converter=chip(z.converter_tag||z.device,'device',z.device);
        const limiter=old?(D.network.devices||[]).find(d=>d.kind==='limiter'&&d.service===z.duty):null;
        const lid=z.limiter_device||limiter?.id;
        const two=lid?chip(z.limiter_tag||limiter?.label||lid,'device',lid):mono('—');
        return tr([two,converter,stage(z.supply),mono(z.rating),mono(z.pair.join(' / ')),f(y.at),f(y.fixed_ma),
          f(y.reserve_ma+y.candidate_ma),pending?mono(num(y.total_ma,2)+' + ?'):f(y.total_ma),limit,condition])
      }).join('');
      const source=balances?table(['Ограничитель','Источник','Шина','По проекту','Выход','t, мс','Задано, мА','Оценка, мА','Вместе, мА','До In, мА','Основание'],[balances],'ratedLimits'):'';
      const series=table(['Питание','Сеть','В работе','t, мс','Катушки','Прочие','По пределу','Лампы','Контакторы','Сумма, мА','Включение, мА','Данные'],rows,'ratedCurrentTable');
      return sheet(div(source+series,'ratedRows ratedSupplyList'),source?
        'До In · номинал минус учтённый рабочий ток. При знаке ? остаток включает неизвестные нагрузки. Пуск отдельно.':
        'Рабочие токи на момент наибольшей суммы · мА. При включении ток втягивания заменяет ток удержания. Полный пик не определён.')
   }
   if(s==='ratedCurrentSteps'){
      const v=x.feeds.find(r=>r.supply===opts.ratedSupply)||x.feeds[0];
      const head=div(tag(v.supply)+sep+mono((v.pair||[]).join('  ·  '))+sep+mono(v.domain)+sep+
         mono('Задано '+v.configured+' · участвовало '+v.total_active),'motionInline');
      const rows=v.records.filter(r=>match([v.supply,r.t,r.switched,r.released,r.candidates,r.without_operating,r.interrupted||[]])).map(a=>
        tr([val(a.t,2),mono(+a.live),f(a.coils_ma),f(a.other_ma),f(a.allowance_ma),lamps(a),
          total(a,'subtotal_ma'),a.picked.length?total(a,'on_pickup_ma'):mono('—'),(a.replacements||[]).map(k=>mono((k.article||k.signal)+' · '+num(k.from_ma,2)+' → '+num(k.to_ma,2))).join(sep)||mono('—'),tags(a.switched),tags(a.released),tags(a.interrupted||[]),tags(a.without_operating)]));
      return sheet(div(head+table(['t, мс','U','Катушки','Прочие','По пределу','Лампы','Σ, мА','При включении','Удержание → пуск','Включились','Отключились','Самоотключение','Ток неизвестен'],rows,'ratedSteps'),'ratedRows'),
        'U · наличие питания. Токи в мА. Если длительность втягивания неизвестна, ток показан только в момент включения. Прочие нагрузки учтены по рабочим токам.')
   }
   const releases=(D.service_release||[]).map(r=>tr([chip(DUTY[r.duty]?.tag||r.duty,'duty',r.duty),tag(r.signal),mono(r.profile.map(o=>o.profile).join(' · ')||'—'),
      mono((r.required||[]).join(' · ')||'—'),mono(r.actual.join(' · ')),test(r.same_supply,'Совпало','Проверить')]));
   const rows=x.feeds.flatMap(v=>v.observed.filter(k=>q.options[k]||q.roster[k]?.reserve!=null||q.roster[k]?.ma==null||q.roster[k]?.initial!=null).map(k=>({k,v,part:q.roster[k],offer:q.options[k]})));
   rows.sort((a,b)=>Number(!!a.offer||a.part.reserve!=null)-Number(!!b.offer||b.part.reserve!=null));
   const details=rows.filter(r=>match([r.k,r.v.supply,r.offer,r.part.plate?.label,r.part.plate?.article,D.logic?.[r.part.signal]?.title])).map(({v,k,part,offer:a})=>{
      const lamps=a?.kind==='lamp',text=lamps?a.choices.map(w=>w.article).join(' · '):a?.model||part.plate?.article||'—';
      return tr([stage(v.supply),partTag(part),str(part.kind==='communication'?'Питание связи · '+part.plate.protocol:D.logic?.[part.signal]?.title||k),
         mono(text),lamps?range([a.low_ma,a.holding_ma]):f(a?.holding_ma??part.reserve??part.ma),f(a?.pickup_ma??part.initial),
         a?pill('Кандидат'):part.initial!=null?str(part.initial_ms!=null?num(part.initial_ms,2)+' мс':'Длительность не задана'):part.reserve!=null?mono('По пределу'):pill('Нужны данные','alert')])
   });
   const head=releases.length?table(['Автомат','Удержание','Кандидат','Собственная цепь','Цепь катушки','Источник'],releases,'ratedReleases'):'';
   return sheet(div(head+table(['Питание','Сигнал','Нагрузка','Исполнения','Работа, мА','Пуск, мА','Основание'],details,'ratedConsumers'),'ratedRows ratedGroupList'),
        'Показаны участвовавшие нагрузки с оценкой по каталогу или без значения тока. Уровень 0 и отсутствие данных различаются.')
 }
 function orderBoard(){
    const path=D.service_motion.paths[+opts.ratedJoint||0]||D.service_motion.paths[0];
    const items=(path.orders||[]).filter(matchRow);
    const n=v=>v==null?mono('—'):val(v,1);
    const tag=x=>chip(x,'showFn',x);
    const max=Math.max(1,path.source.width*1.1,...items.flatMap(x=>[x.release_ms??0,x.arrival_ms??0]));
    const track=(port,stop)=>{
      const W=380, scale=W/max,at=Math.max(0,stop)*scale;
      const bar=(a,b,cls)=>'<rect class="'+cls+'" x="'+Math.max(0,a*scale)+'" width="'+Math.max(.5,Math.min(W,b*scale)-Math.max(0,a*scale))+'" y="3" height="11"/>';
      return '<svg class="orderBand" viewBox="0 0 380 17" preserveAspectRatio="none"><rect class="track" width="380" height="17"/>'+
        port.open.map(z=>bar(z.start,z.end,'open')).join('')+port.close.map(z=>bar(z.start,z.end,'close')).join('')+
        '<path d="M'+at+' 0v17" stroke="currentColor"/></svg>';
    };
    const head=table(['Аппарат','Кнопка','Команда','Выход','Начало, мс','Длина, мс','Включение','Положение','Итог, мс'],
      items.map(x=>tr([chip(DUTY[x.duty]?.tag||x.duty,'duty',x.duty),mono(x.source),tag(x.signal),
        mono([x.common,x.open].filter(Boolean).map(v=>v.split('.').pop()).join('–')||'—'),
        n(x.arrival_ms),n(x.pulse_ms),x.flags.includes('routing')?pill('Нет адреса','alert'):test(x.clear,'Не подано','Есть команда'),
        x.status==='already'?pill('Уже открыто'):test(x.status==='arrived','Открылся','Проверить'),n(x.result_ms)])),'ratedOrderResult');
    const chart=table(['Команда','Участок','0 … '+num(max,1)+' мс','Начало, мс','Конец, мс','Длина, мс','Фронтов'],
       items.flatMap(x=>[['Кнопка',{open:[{start:0,end:x.width,width:x.width}],close:[]}],
         ['Логика',x.events.reference],['Катушка',x.events.command],['Выводы',x.events.output]].map(([k,q])=>{
           const a=q.open.length===1?q.open[0]:null;
           return tr([tag(x.signal),str(k),track(q,x.width),n(a?.start),n(a?.pending?null:a?.end),n(a?.pending?null:a?.width),val(q.open.length,0)])
         })),'ratedOrderChart');
    const guards=items.map(x=>x.release_comparison).filter(Boolean);
    const labels={overlap:'Есть наложение',coincident:'Одновременно',later:'Позже',no_return:'Нет возврата',unobserved:'Нет интервала'};
    const contrast=guards.length?table(['Удержание','Открытие','Снятие на выходе, мс','Возврат питания, мс','Вместе, мс','Порядок','Логическое условие'],
      guards.map(g=>tr([tag(g.permit),tag(g.command),n(g.off_ms),n(g.return_ms),n(g.simultaneous_ms),
        pill(labels[g.state],g.state==='later'?'info':'alert'),g.properties.length?mono(g.properties.join(' · ')):sub('Отдельного нет')])),'ratedHoldWindow'):'';
    return sheet(div(head+contrast+chart,'ratedRows'),guards.length?
      'Время от нажатия кнопки. Сравниваются питание расцепителя и выход открытия. Совпадение моментов не даёт запаса. Механическое время неизвестно.':
      'Время от нажатия кнопки. Черта обозначает отпускание. Синий — открытие, красный — встречное включение.')
 }
 function motionBoard(){
   const info=D.service_motion,fmt=v=>v==null?mono('—'):val(v,2);
   const R=info.cases,paths=info.paths||[];
   const name=k=>D.logic?.[k]?.title||D.signals?.[k]?.title||'';
   const f=k=>chip(k,'showFn',k);
   const view=sel.rated;
   if(view==='ratedTiming'){
     const p=info.summary;
     if(opts.timingSet==='missed'){
       const rows=[...R.map(x=>[x,x.field?'С аппаратами':'Только входы']),
             ...paths.map((x,i)=>[x,'Пуск и останов '+(paths.length>1?i+1:'')])].flatMap(([x,kind])=>
             (x.missed||[]).map(z=>({...z,label:kind,id:x.id||x.source?.button,title:x.title}))).filter(matchRow);
       const event=z=>z.same_frame===false?pill('Сверить кадр','alert'):
          z.next_true!=null?fmt(z.next_true):mono('—');
       const row=z=>tr([str(z.label),z.id&&events[z.id]?chip(z.id,'plot',z.id):mono(z.id||'—'),
          fmt(z.t),mono(z.expr),Array.isArray(z.unmet)&&z.unmet.length?z.unmet.map(k=>f(k)+mono(' = '+Number(z.state[k]))).join(sep):mono('—'),
          event(z),fmt(z.elapsed_ms),fmt(z.next_input)]);
       const header=stats([['Исходных отметок',p.points],['Совпало',p.same_instants],
          ['С учётом переключений',p.timed_checks],['Расхождений',p.failed_checks],['В связанной записи',p.linked_misses]]);
       return sheet(div(header+page(rows,['Запись','Опыт','t, мс','Условие','Не совпало','Совпало, мс','Δt, мс','Следующий вход, мс'],row,32),'ratedRows ratedSamples'),
         'Время от старта записи. Учитывается первое совпадение до смены входа. Исходная проверка остаётся невыполненной.')
     }
     const list=R.flatMap(r=>r.points.map(q=>({...q,case:r.id,title:r.title}))).filter(matchRow);
     return sheet(table(['Опыт','От пуска, мс','Ожидается','Логика','С задержками','Отличия','Далее выполнено, мс'],
       list.map(z=>tr([chip(z.title,'plot',z.case),fmt(z.t),mono(z.expr),test(z.logical,'Да','Нет'),test(z.with_poles,'Да','Нет'),
         z.different.map(f).join('')||mono('—'),fmt(z.next_true)])),'ratedPoints'),
       'В исходный момент '+p.same_instants+' из '+p.points+' · Учитываются задержки '+p.bodies+' из '+p.coils+' катушек · Позднее выполнение не меняет результат.')
   }
   if(view==='ratedKeys'){
     const list=R.flatMap(r=>r.commands.map(q=>({...q,case:r.id,title:r.title}))).filter(matchRow);
     return sheet(table(['Опыт','Кнопка','Действие','Фронт, мс','Допуск с','До','При нажатии','Следующий допуск'],
       list.map(z=>tr([chip(z.title,'plot',z.case),mono(z.button),f(z.rule)+sep+str(name(z.rule)),fmt(z.t),fmt(z.from_ms),
        z.available&&z.until_ms==null?str('До конца'):fmt(z.until_ms),test(z.available,'Разрешено','Нет допуска'),fmt(z.next_ms)])),'ratedKeys'),
       'Все отметки в мс от начала опыта. Допуск относится только к указанному нажатию.')
   }
   if(view==='ratedJoined'){
     const r=paths[+opts.ratedJoint||0]||paths[0];
     const base=r.source.at;
     const list=r.terminals.filter(matchRow);
     const high=base+r.source.width;
     const verdict={arrived:'Положение изменилось',already:'Уже в положении',open:'Нет подтверждения',other_path:'Другая причина'};
     const motion=r.results?.length?table(['Аппарат','Команда','Выход, мс','Ход, мс','Итог, мс','Обратная связь','Модель'],
       r.results.filter(matchRow).map(q=>tr([chip(DUTY[q.duty]?.tag||q.duty,'duty',q.duty),f(q.action),fmt(q.from_button),fmt(q.motion_ms),
         fmt(q.time==null?null:q.time-base),
         Object.entries(q.status==='already'?q.before:q.observed).map(([k,v])=>chip(k+' = '+Number(v),'showFn',k)).join('')||mono('—'),
         q.status==='already'?pill(verdict.already):test(q.status==='arrived',verdict.arrived,verdict[q.status])])),'ratedFeedback'):'';
     const observed=(r.moves||[]).filter(matchRow);
     const lines=table(['Аппарат','Событие','От нажатия, мс','В опыте, мс','Состояние'],
       observed.map(q=>tr([q.duty?chip(q.duty,'duty',q.duty):mono('—'),str(({motion:'Главные контакты',command:'Команда',cancel:'Смена пути',switch:'Положение',open:'Размыкание',position:'Положение',release:'Расцепитель',request:q.mechanism==='motor'?'Привод':'Минимальное напряжение',release_loss:'Снято питание расцепителя',suppressed:'Отмена включения'})[q.event]||q.event),
         fmt(q.t-base),fmt(q.t),mono(q.position!=null?+q.position:q.close!=null?+q.close:q.to!=null?+q.to:'—')])),'ratedEvents');
     const flags=table(['Окно, мс','Ожидание','С задержками','Сигналы'],
       r.checks.filter(matchRow).map(z=>tr([fmt(z.t-base),mono(z.expr),test(z.passed,'Да','Нет'),
         Object.keys(z.state).map(f).join('')])),'ratedPoints');
     const head=div(chip(events[r.source.run]?.title||r.source.run,'plot',r.source.run)+sep+mono(r.source.button)+sep+
       mono('↑ '+num(base,0)+' мс   ↓ '+num(high,0)+' мс')+sep+chip('Исходный останов','plot',r.source.command),'motionInline');
     return sheet(div(head+motion+terminalTable(list,base)+flags+lines,'ratedRows'),
       'Время от нажатия, мс. Ранее в опыте · расхождения '+r.inherited.length+' · После нажатия '+r.missed.length+' · Незавершённые движения '+(Object.keys(r.pending).length+Object.keys(r.contact_pending).length))
   }
   function terminalTable(rows,base){
     const stamp=t=>t==null?mono('—'):fmt(t-base);
     return table(['Сигнал','Уровень','В логике, мс','Катушка, мс','Выход, мс','Ход, мс','Аппарат'],rows.map(x=>
       tr([f(x.signal),mono(x.level?'↑ 1':'↓ 0'),x.reference.map(stamp).join(' ')||pill('Без пары','alert'),stamp(x.t),stamp(x.terminal),
           fmt(x.delay),mono(x.owner)])),'ratedTerminal')
   }
   return sheet(div(R.map(r=>div(chip(r.title,'plot',r.id),'motionInline')+terminalTable(r.terminals.filter(matchRow),0)).join(''),'ratedRows'),
     'Время в мс от старта. Команда на выходе привода и положение силовых контактов учитываются отдельно.')
 }
 function serviceBar(){
   const trace=D.service_trace;
   const cases=trace.timeline.map(x=>[x.case,(events[x.case]?.title||x.case)+(x.kind==='plant'?' · с аппаратами':' · по входам')]);
   return combo('ratedCase',cases,opts.ratedCase||cases[0]?.[0],'Опыт')+
     combo('ratedState',[['all','Заданные функции'],['change','Изменение уровня'],['low','Всегда 0'],['high','Всегда 1'],
       ['direct','Есть наблюдение'],['inline','В цепи потребителя'],['extra','Добавил компилятор']],opts.ratedState||'all','Уровни');
 }
 function receiverBoard(){
   const data=D.service_response,links=D.service_links?.rows||[],s=data.summary;
   const modes=[['commands','Открытие и возврат'],['edges','Смена уровня'],['points','Реакция получателя'],
     ...(links.length?[['poles','Контакт в цепи']]:[]),
     ...(D.service_endpoints?[['ends','Нагрузка и контакты'],['openEnds','Нет получателя']]:[]),
     ...(D.service_arrivals?[['atDevice','На аппарате'],['atChange','После задержки']]:[])];
   const filter=modes.find(([k])=>k===opts.ratedEvent)?.[0]||modes[0][0];
   setbar(modeBar()+combo('ratedEvent',modes,filter,'Ход команды')+spacer+
     chip(M.operating.criterion,'basis',M.operating.criterion)+inp('Команда, контакт, аппарат'));
   const name=k=>k&&D.logic?.[k]?chip(k,'showFn',k):mono(k||'—');
   const owner=k=>k&&bodies[k]?chip(k,'body',k):mono(k||'—');
   const time=n=>Number.isFinite(n)?val(n,3):mono('—');
   const status=(v,why)=>v==null?sub('Нет данных'):v?pill('Совпало','info'):pill('Проверить','bad')+(why?.length?' '+str(why.join(' · ')):'');
   const grid=(rows,cols,item,note,counts=[])=>sheet(div(stats([['Режим','Номинальный'],...counts])+
     page(rows,cols,item,40),'ratedRows ratedResponse'),note);
   if(filter==='ends'||filter==='openEnds'){
     const points=D.service_endpoints,q=points.summary;
     const rows=points.rows.filter(r=>(filter!=='openEnds'||r.issues.includes('recipient'))&&
       match([r.signal,r.supply,r.supply_node,r.end,r.loads,r.refs,r.issues]));
     const trace=r=>{
       const tracks=points.cases||[],max=Math.max(1,...tracks.map(t=>t.duration));
       return '<svg role="img" class="delayTime" viewBox="0 0 220 24" aria-label="Активные участки по опытам">'+
        tracks.map((a,i)=>{
          const y=i*24/tracks.length,h=Math.max(1,19/tracks.length);
          return '<rect class="base" y="'+y+'" width="'+(220*a.duration/max)+'" height="'+h+'"/>'+
             r.periods.filter(t=>t.period===a.period&&t.conducting).map(t=>'<rect class="before" y="'+y+'" height="'+h+
             '" x="'+(220*t.start/max)+'" width="'+Math.max(.9,220*(t.until-t.start)/max)+'"><title>'+
             str(t.period+' · '+t.start+'–'+t.until+' мс')+'</title></rect>').join('');
        }).join('')+'</svg>';
     };
     return grid(rows,['Функция','Источник','Выход','Возврат','Получатель','Активные интервалы','Уровни','Сверка'],
       r=>tr([name(r.signal),mono(r.supply_node||'—'),mono(r.end||'—'),r.type==='contact'?sub('Сухой контакт'):mono(r.back||'—'),
         r.loads.length?mono(r.loads.join(' · ')):pill('Нет получателя','warn'),trace(r),
         mono(!r.frames?'—':r.seen_both?'0 ↔ 1':r.on?'1':'0'),status(r.consistent)]),
       'Для нагрузки проверены питание и возврат. Для сухой пары проверена проводимость. Полосы показывают включённое состояние по каждому опыту.',
       [['Нагрузки',q.loads],['Сухие пары',q.dry],['Оба уровня',q.both],['Без подтверждения',q.missing],['Расхождения',q.failed]]);
   }
   if(filter==='atDevice'){
     const a=D.service_arrivals,stat=a.summary.orders;
     const rows=a.orders.filter(q=>match([q.trip,q.permit,q.duty,q.witness?.contact,q.witness?.interlock]));
     return grid(rows,['Привод','Команда','Контакт','Зажимы','Начало, мс','Конец, мс','Катушка','Возврат, мс','Зазор, мс','Сверка'],
       r=>{const w=r.witness;return tr([mono(r.duty),name(r.trip),mono(w?.contact||'—'),mono(w?w.ref+' → '+w.output:'—'),
         time(w?.start),time(w?.end),name(r.permit),time(w?.restore),time(w?.delta),status(r.matched)])},
       'Время от начала опыта. До снятия команды цепь катушки должна оставаться разомкнутой. Использованы расчётные времена.',
       [['Проверено',stat.total],['Совпало',stat.matched],['Нет данных',stat.unknown],['Расхождения',stat.failed]]);
   }
   if(filter==='atChange'){
     const a=D.service_arrivals,stat=a.summary.response;
     const rows=a.rows.filter(q=>match([q.properties,q.period,q.recipients,q.peers,q.windows.map(w=>w.signal)]));
     return grid(rows,['Условие','Опыт','Начало, мс','Реакция, мс','Задержка, мс','Выход','Получатель','Сверка'],
       r=>tr([mono(r.properties[0]+(r.properties.length>1?' +'+(r.properties.length-1):'')),mono(r.period),
         time(r.at),time(r.settled),time(r.settled==null?null:r.settled-r.at),r.windows.map(q=>name(q.signal)).join(' ')||mono('—'),
         mono(r.recipients.join(' · ')||'—'),status(r.matched)]),
       'Задержка от воздействия до смены уровня на выходе щита. Время реакции внешнего аппарата сюда не входит.',
       [['Группы',stat.total],['Совпало',stat.matched],['Нет данных',stat.unknown],['Расхождения',stat.failed]]);
   }
   if(filter==='poles'){
     const rows=links.flatMap(r=>(r.circuit.poles||[]).map(p=>({r,p}))).filter(({r,p})=>match([r.source,r.sink,p.owner,p.contact,p.pins,r.power,r.circuit.source_net,r.circuit.receiver_net]));
     return grid(rows,['Условие','Питание','Сеть','Аппарат','Выводы','Контакт','Сеть приёмника','Получатель','Время, мс','До, мс'],
       ({r,p})=>tr([name(r.source),mono(r.power),mono(r.circuit.source_net),owner(p.owner),mono(p.pins.join('–')),
         mono([p.before,p.after].map(v=>v?'Замкнут':'Разомкнут').join(' → ')),mono(r.circuit.receiver_net),name(r.sink),time(r.at),time(r.until)]),
       'Остальные входы и питание неизменны. Изменение контакта проверено по цепи с обратным проводником.',
       [['Связи',links.length],['Видно только с задержкой',D.service_links.summary.timed_only]]);
   }
   if(filter==='points'){
     const rows=(data.checkpoints?.events||[]).flatMap(e=>Object.keys(e.recipients).length?
       Object.entries(e.recipients).map(([k,r])=>({e,k,r})):[{e,k:'',r:{}}])
       .filter(({e,k,r})=>match([k,r.duty,r.button,r.rule,e.period,e.expr,e.properties]));
     return grid(rows,['Опыт','Сигнал','Условие, мс','Контакт, мс','Получатель','На входе, мс','Подтверждение, мс','Сверка'],
       ({e,k,r})=>tr([str(events[e.period]?.title||e.period),name(k),time(e.start),time(e.until),name(r.duty||r.button),
         time(r.at),r.result==='already'?sub('Уже открыт'):time(r.feedback??r.available),status(e.matched,e.errors)]),
       'Время от начала опыта. Для кнопки указана готовность до нажатия. Пробы только по входам учтены отдельно.',
       [['События',s.checkpoints?.events??0],['Только входы',s.checkpoints?.input_only??0]]);
   }
   if(filter==='edges'){
     const rows=data.spans.flatMap(x=>x.edges.length?x.edges.map(z=>({x,z})):[{x,z:{}}]).filter(({x,z})=>match([x.properties,z.signal,z.contact,z.pins,z.stages?.map(t=>t.owner)]));
     return grid(rows,['Условия','Сигнал','Аппараты по порядку','Пара','Начало, мс','Окончание, мс','Расчёт, мс','Модель, мс','Сверка'],
       ({x,z})=>tr([mono(x.properties.join(' · ')),name(z.signal),(z.stages||[]).map(t=>owner(t.owner)).join(' → '),
         mono(z.pins?.join('–')||'—'),time(x.trigger_ms),time(x.settled_ms),time(z.expected_ms),time(z.measured_ms),status(x.matched,x.reasons)]),
       'Сверка номинальных задержек. Допуск получателя проверяется отдельно.',
       [['Задержки',s.chains.total],['Совпало',s.chains.matched],['Нет данных',s.chains.unknown]]);
   }
   const trialLabel=r=>{
     const id=/^link\.(\d+)$/.exec(r.period||'');
     const path=id&&D.service_motion?.paths?.[Number(id[1])];
     if(!path)return r.period||'—';
     const at=path.source?.at;
     const phase=path.running_load?.full_request_before_command?'Под нагрузкой':
       path.running_load?'После замера':'После пуска';
     return phase+' · '+(Number.isFinite(at)?num(at,2)+' мс':r.period);
   };
   const rows=data.orders.filter(r=>match([r.period,trialLabel(r),r.duty,r.source,r.trip,r.permit,r.violations,r.missing]));
   const max=Math.max(1,...data.orders.map(q=>Math.max(q.end_ms||0,q.restore_ms||0)));
   const bar=r=>{
     if(![r.arrival_ms,r.end_ms,r.restore_ms].every(Number.isFinite))return mono('—');
     const start=220*r.arrival_ms/max,end=220*r.end_ms/max,back=220*r.restore_ms/max;
     return '<svg role="img" class="delayTime" viewBox="0 0 220 16" aria-label="Команда и возврат"><rect class="base" y="6" width="220" height="4"/>'+
       '<rect class="before" y="4" x="'+start+'" width="'+Math.max(0,end-start)+'" height="8"/>'+
       '<path d="M'+back+' 0v16" stroke="currentColor" stroke-width="1.7"/></svg>'
   };
   return grid(rows,['Опыт · нажатие','Источник','Привод','Команда','0 … '+num(max,2)+' мс','Начало, мс','Конец, мс','Допуск','Возврат, мс','Зазор, мс','Положение, мс','Порядок'],
     r=>tr([str(trialLabel(r)),name(r.source),mono(r.duty),name(r.trip),bar(r),time(r.arrival_ms),time(r.end_ms),name(r.permit),time(r.restore_ms),
       time(r.gap_ms),r.status==='already'?sub('Уже открыт'):time(r.result_ms),status(r.matched,r.violations)]),
     'Время от нажатия. Полоса — сигнал на приводе. Черта — возврат допуска.',
     [['Команды',s.orders.total],['Совпало',s.orders.matched],['Нет наблюдения',(s.unobserved||[]).join(' · ')||'—']]);
 }
 function paint(){
   const key=sel.rated;
   if(key==='ratedReceiver'&&D.service_response)return receiverBoard();
   const comboBox=key==='ratedReadings'?readingsBar():key==='ratedTiming'?combo('timingSet',[['all','Контрольные точки'],['missed','Пропущенные отметки']],opts.timingSet||'all','События'):key==='ratedEnergy'?energyBar():key==='ratedWindows'?obligationBar():key==='ratedBoundary'?edgeBar():key==='ratedCT'?currentLoopBar():key==='ratedRegister'?registerBar():key==='ratedStartup'?startBar():key==='ratedMeter'?meterBar():key==='ratedEffects'?effectBar():key==='ratedDemand'?activationBar():key==='ratedDigital'?ingressBar():['ratedDelta','ratedEdges'].includes(key)?deltaBar():key==='ratedConditions'?conditionBar():['ratedCurrents','ratedCurrentSteps','ratedConsumers'].includes(key)?powerSelect(key):['ratedJoined','ratedOrders'].includes(key)&&D.service_motion?.paths?.length>1?
     combo('ratedJoint',D.service_motion.paths.map((x,i)=>[i,x.title]),opts.ratedJoint||0,'Команды'):key==='ratedTrace'?serviceBar():key==='ratedGrid'?combo('ratedLine',D.electric_meta.refs.map((z,i)=>[i,z]),opts.ratedLine||0,'Линия'):'';
   setbar(modeBar()+comboBox+spacer+chip(M.operating.criterion,'basis',M.operating.criterion)+inp('Аппарат, режим, сигнал'));
   ({ratedEnergy:energyBoard,ratedWindows:timedObligations,ratedBoundary:serviceEdge,ratedCT:currentLoops,ratedDomain:formulaScope,ratedRegister:registerBoard,ratedStartup:startBoard,ratedMeter:meterBoard,ratedEffects:effects,ratedDemand:activation,ratedReadings:readings,ratedMessages:messages,ratedDigital:dataPorts,ratedDataInputs:dataPorts,ratedDelta:deltas,ratedEdges:deltas,ratedOrders:orderBoard,ratedDrives:acActuators,ratedExternal:dryOutputs,ratedConditions:conditions,ratedCurrents:currents,ratedCurrentSteps:currents,ratedConsumers:currents,ratedGroups:groups,ratedTiming:motionBoard,ratedKeys:motionBoard,ratedPorts:motionBoard,ratedJoined:motionBoard,ratedMoves:moves,ratedTrace:proofBoard,ratedLoad:summary,ratedGrid:matrix,ratedSelection:details,ratedRun:pulses,ratedDials:dials,ratedPaths:paths}[key]||details)();
 }
 return {views,draw:paint}
})();
