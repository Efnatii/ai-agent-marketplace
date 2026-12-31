/* Power evidence is read from the selected compiler result. No inferred approvals. */
const gridReview=(()=>{
 const stages={families:'operating_families',relief:'dispatch_effects',exchange:'charge_interfaces',
   coordination:'protection_evidence',thermal:'thermal_paths',meters:'loop_evidence',
   bonds:'bond_evidence',voltages:'voltage_duties',survival:'reserve_sources',peaks:'simultaneous',
   energy:'energy_options',cycles:'resilience_tests'};
 const grade=b=>b==null?pill('Уточнить','alert'):test(b);
 const f=(v,n=3)=>v==null?'—':val(v,n);
 const list=x=>mono((x||[]).join(' · ')||'—');
 const nfail=v=>v==null?pill('Не проверено','alert'):v?pill(String(v),'alert'):val(0);
 const device=t=>readings.signed('breaker',mono(t.label||t.id||'—'));
 const profile=r=>supplyLabel[r]||r;
 const shortage=t=>t==null?'—':t<0?pill(num(t,4),'bad'):f(t,4);
 const pairs=v=>v==null?'—':v.map(item=>num(item,2)).join(' + ');
 const supports=k=>Object.hasOwn(stages,k);
 const requires=k=>[stages[k],...({families:['dispatch_effects'],relief:['operating_families','grid_response'],
   peaks:['contributors','power_envelope'],energy:['battery_selection'],cycles:['energy_options'],
   survival:['resilience_tests']}[k]||[])];
 const checkName={data:'Данные аппаратов',curves:'Кривые',fault_range:'Токи КЗ',manufacturer:'Таблица изготовителя',radial:'Встречное питание',article:'Артикул',
  paths:'Режимы',identity:'Исполнение',table:'Таблица',selectivity:'Селективность',no_path:'Путь',source:'Основание'};
 const effectName={startup_scope:'Пуск ключом',store_cycle:'Накопитель',external_hold:'Внешняя батарея',current_basis:'Потребитель'};
 const label=s=>str((s||[]).map(k=>checkName[k]||k).join(' · ')||'—');
 const short=t=>t==null?'—':num(t,4);
 function board(key){
   const all=D[stages[key]]||[],grid=D.grid_response||{};
   let bar=modeBar(),rows=all.map((r,i)=>({...r,_index:i})).filter(x=>match(x));
   if(key==='relief'){
     const offered=(D.operating_families||[]).map(r=>[r.family,r.family]);
     const pick=opts.phaseGroup&&offered.some(([v])=>v===opts.phaseGroup)?opts.phaseGroup:
        (D.operating_families||[]).find(q=>q.base)?.family||offered[0]?.[0];
     if(pick!=null){bar+=combo('phaseGroup',offered,pick,'Состав нагрузки');rows=rows.filter(q=>q.family===pick)}
   }
   if(key==='coordination'){
     const filter=opts.discrimination||'all';
     bar+=combo('discrimination',[['all','Все пары'],['gap','Без запаса'],['open','Нет подтверждения']],filter,'Проверка пары');
     if(filter!=='all')rows=rows.filter(q=>filter==='gap'?q.long_margin_a!=null&&q.long_margin_a<=0:q.confirmed==null)
   }
   if(key==='cycles'){
     const offered=[['all','Все проверки'],...uniq(all.map(x=>x.kind)).map(k=>[k,effectName[k]||k])];
     const pick=offered.some(x=>x[0]===opts.storageKind)?opts.storageKind:'all';
     bar+=combo('storageKind',offered,pick,'Граница условия');
     if(pick!=='all')rows=rows.filter(q=>q.kind===pick)
   }
   setbar(bar+spacer+inp('Режим, аппарат, основание'));
   const show=(r,cells)=>tr(cells,'gridTrace',key+'|'+r._index);
   if(key==='families')return sheet(page(rows,['Состав','Применение','Режимы','До отбора','Разрешён заряд','С ограничением','Без заряда','Нарушения после','Основание'],r=>
      show(r,[readings.signed('stack',str(r.family)),r.base?pill('Рабочий'):sub('Чувствительность'),f(r.operating),f(r.failures.all),
      f(r.failures.permitted),nfail(r.failures.regulated),nfail(r.failures.no_charge),nfail(r.actual_failures),list(r.input_ids)])),
      'Сравнивайте строки раздельно. Один режим может входить в несколько колонок.');
   if(key==='relief'){
      const active=rows.filter(r=>r.base).length>0;
      const link=opts.pendingRelief;delete opts.pendingRelief;
      const pos=link==null?-1:rows.findIndex(x=>x.index===link);
      if(pos>=0)pg=Math.floor(pos/90);
      const top=active?stats([['Рабочие команды',grid.working??'—'],['Ошибки задания',grid.invalid_commands??'—'],
         ['Точек до ограничения',grid.permitted??'—'],['Точек с превышением после',grid.after??'—',grid.after?'badtext':'']]):'';
      sheet(top+page(rows,['Индекс','Питание','Режим','Ток до, А','Задание, А','Команда','Пересчёт','Ток после, А','Запас, А','Осталось','Приём ЗУ'],r=>
          show(r,[mono(r.index),str(r.grid),str(r.mode)+sep+str(r.profile),
              readings.load(r.original?.current_a,r.original?.limit_a),mono(pairs(r.issued?.requested)),grade(r.issued?.command_ok),
              mono(r.actual?.index??'—'),r.actual?readings.load(r.actual.current_a,r.actual.limit_a):'—',shortage(r.actual?.delta),
              list(r.remaining),grade(r.issued?.physical_ack)])),'Строки с одинаковым номером в графе «Пересчёт» ведут к одной точке. Выберите строку для токов по фазам.')
      if(pos>=0){
        const id='relief|'+rows[pos]._index;
        const el=$s('#work tr[data-a="gridTrace"]').find(x=>x.dataset.k===id);
        if(el){el.setAttribute('aria-current','true');el.scrollIntoView({block:'center'});detail(id)}
      }
      return
   }
   if(key==='exchange')return sheet(page(rows,['Подтверждение','Опыт','Расчёт, мс','Ответ, мс','Команды','Потеря входа','Замечания','Принятие получателем'],r=>
      show(r,[readings.signal(r.feedback),mono(r.case),f(r.first_budget_ms),f(r.first_assertion_ms),
        list((r.outputs||[]).map(x=>x.signal)),f((r.samples||[]).filter(s=>s.suppressed).length),
        nfail(r.violations?.length),grade(r.proof_of_receipt===true?true:null)])),'Один момент для задания и ответа не доказывает независимый приём команды.');
   if(key==='coordination')return sheet(page(rows,['Сверху','Снизу','Номера изделий','Уставки, А','Запас, А','Пути','Расчёт','Селективность','Основание'],r=>
     show(r,[device(r.up),device(r.down),mono([r.up.article||'—',r.down.article||'—'].join(' / ')),
             mono(short(r.up.trip)+' / '+short(r.down.trip)),r.long_margin_a===0?pill('0','bad'):shortage(r.long_margin_a),
             val(r.paths.length),grade(r.model_ok),grade(r.confirmed),label(r.missing)])),'Разность уставок и селективность — отдельные проверки.');
   if(key==='thermal')return sheet(page(rows,['Участок','Аппарат','Сечение','Привязка','КЗ, кА','Предел, кА','Время, с','Допустимо, с','Отключение'],r=>
      show(r,[mono(r.tag),device(r.local),str(r.sizing),grade(r.bound||null),f(r.required_ka),f(r.thermal_ka),f(r.seconds),
          f(r.max_seconds,7),grade(r.verified_clearance||null)])),'Время получено при постоянном действующем токе. Для участка до автомата нужен интеграл вышестоящей защиты.');
   if(key==='meters')return sheet(page(rows,['Обмотка','Фаза','Прибор, В·А','Петля, В·А','Расчёт, Ом','Предел, Ом','Запас, В·А','Модель','Измерение'],r=>
     show(r,[readings.signed('current_sensor',mono(r.device)),mono(r.phase),f(r.instrument_va),f(r.line_va,5),f(r.loop_ohm,6),
         f(r.limit_ohm),f(r.reserve_va),grade(r.passed),grade(r.route_measured||null)])),'Для измерения нужен путь в обе стороны вместе с контактами.');
   if(key==='bonds')return sheet(page(rows,['Назначение','Точка PE','Проводники','Связь','Замеры','Сопротивление подтверждено'],r=>
     show(r,[str(r.title),readings.signed('protective',mono(r.endpoint)),list(r.path),grade(r.topology),
             val(r.readings.length),grade(r.property_approved||null)])),'Путь PE и результат измерения проверяются раздельно.');
   if(key==='voltages')return sheet(page(rows,['Исполнение','Артикул','Режим','Время, мс','Требуется, В','По каталогу, В','Окно','Подтверждено'],r=>
     show(r,[readings.signed('analog',mono(r.id)),mono(r.article||'—'),str(r.source),r.continuous?sub('Длительно'):f(r.ms),
        mono(short(r.lo)+' … '+short(r.hi)),mono(short(r.catalog_min)+' … '+short(r.catalog_max)),
        grade(r.passes_range),grade(r.approved||null)])),'Переходный диапазон относится только к указанной длительности.');
   if(key==='survival')return sheet(page(rows,['Режим','Пути с питанием','Отключения','Хранение энергии','Резервные цепи','Общие разрывы','Оценка N−1, с','Гарантия, с'],r=>
      show(r,[readings.signed('source',str(profile(r.profile))),f(r.energized.length),f(r.tested),r.stored?pill('Есть'):sub('Нет'),
        list(r.backup),nfail(r.common.length),f(r.ideal_limit_s),f(r.guaranteed_s)])),
        'Оценка N−1 относится к обрыву одного накопителя при целой общей цепи. Откройте строку для просмотра общих отказов.');
   if(key==='peaks'){
      const t=D.power_envelope||{},max=Math.max(1,...all.map(r=>r.known_ma||0));
      return sheet(stats([['Потребителей',t.components],['Без рабочего тока',t.unknown_steady],['Без пусковых данных',t.unknown_surge]])+
        page(rows,['Шина','Опыт','Момент, мс','Вместе','Известно, мА','Неизвестны','Нет пуска','Сумма сходится','Верхняя граница'],r=>
          show(r,[readings.supply(r.rail),mono(r.peak?.case||'—'),f(r.peak?.t),f(r.active),
          readings.current(r.known_ma,max,r.peak?.missing||r.peak?.missing_pickup),nfail(r.peak?.missing),nfail(r.peak?.missing_pickup),
          grade(r.reproduced),grade(r.fully_confirmed||null)])),'В каждой строке своя точка максимума. Известная часть тока может быть ниже полной нагрузки.')
   }
   if(key==='energy')return sheet(page(rows,['Исполнение','Число','Расчёт','Ёмкость, кДж','Вторая запись','Доступно','Нужно','Запас, кДж','Обрыв одного, с','Принято'],r=>
     show(r,[readings.signed('storedPower',str(r.label||r.article||r.id)),val(r.units),r.selected?pill('Выбрано'):grade(r.candidate),
         f(r.stored_j/1000),r.different?pill(num(r.published_j/1000,3),'alert'):f(r.published_j/1000),f(r.available_j/1000),f(r.needed_j/1000),
         shortage(r.margin_j/1000),f(r.single_loss_s),grade(r.owner_confirmed||null)])),
     'Если значения расходятся, для расчёта берётся меньшее. Решение о замене принимает владелец.');
   if(key==='cycles')return sheet(page(rows,['Условие','Исполнение','Обрывов','Запас на пуск, кДж','Первый цикл','Пауза, с','Второй цикл','Опыт','Основание'],r=>
      show(r,[str(r.title||M.contracts?.find(c=>c.id===r.id)?.title||effectName[r.kind]||r.id),mono(r.bank||r.owner||'—'),f(r.lost),
        f(r.initial_j==null?null:r.initial_j/1000),r.bank?grade(r.first):'—',f(r.recovery_s),r.bank?grade(r.second):'—',
        grade(r.passed),mono(r.ref)])),'Условия внешней АКБ, первого пуска и местного резерва учитываются отдельно.')
 }
 function detail(v){
   const [key,index]=v.split('|'),r=D[stages[key]]?.[+index];if(!r)return;
   let h='',title=r.title||r.tag||r.rail||r.id||r.case||r.family||r.profile;
   const by=(heads,rows,fn)=>table(heads,(rows||[]).map(x=>tr(fn(x))));
   const tb=(q,t)=>by(['№','Старт, с','кДж','Время, с','Хватит'],q,x=>
       [str(t+String(x.cycle)),f(x.t),f(x.begin_j/1000),f(x.served_s),grade(x.met)]);
   if(key==='relief'){
     title=r.mode+' · '+r.grid+' · '+r.index;
     h=split('Ток и предел, А',by(['Линия','До','После','Предел'],r.changes,x=>
        [mono(x.line),f(x.was_a,5),f(x.now_a,5),f(x.limit_a)]));
     for(const x of r.changes)h+=split(x.line,by(['Полюс','До, А','После, А'],['L1','L2','L3','N'],k=>{
       const i=['L1','L2','L3','N'].indexOf(k),b=i===3?x.neutral_a:x.limit_a;
       return [mono(k),readings.load(x.phases_before[i],b),readings.load(x.phases_after[i],b)]}));
     h+=split('Задания и приём',by(['К1 К2','ЗУ, А','Задано','Ток','Приём'],r.attempts,x=>
       [mono(x.permit.map(t=>t?'1':'0').join('  ')),mono(pairs(x.requested)),grade(x.command_ok),grade(x.power_ok),grade(x.physical_ack)]));
     for(const x of r.scope||[])h+=split(x.owner,mono(x.decision)+sep+grade(x.assigned||null)+note(x.scope));
     const ref=r.reference_after;
     if(ref)h+=split('Контрольный расчёт',format({'Полюс':ref.line+' '+ref.pole,'Ток, А':short(ref.estimate_a),
          'Напряжение, В':short(ref.voltage_v),'Δ, А':num(ref.delta_a,9)}));
     h+=split('Проверки',list(r.checks));
   }else if(key==='families'){
     const v=(D.dispatch_effects||[]).filter(t=>r.family===t.family&&t.applied_here&&t.remaining?.length);
     h=split('Расчётный состав',format(r.parameters))+split('Режимы с превышением',by(['Точка','Режим','Линия','А'],v,x=>
        [mono(x.index),str(x.mode),list(x.remaining),f(x.actual?.current_a,4)]))+split('Основания',list(r.source_refs))
   }else if(key==='exchange'){
     h=by(['Время, мс','Убран вход','Ответ','Результат'],r.samples,x=>
         [f(x.t),mono(x.suppressed||'—'),grade(x.ack_input),grade(x.model_ok)]);
     for(const t of r.outputs||[])h+=split(t.signal,mono(t.expression)+by(['Стык','Получатель','Подтверждён'],t.interfaces,z=>
       [mono(z.id),str(z.owner),grade(z.confirmed||null)]));
     if(r.concurrent_start)h+=note('Одинаковое время расчёта запаса и квитанции. Срок ответа получателя не установлен.',true)
   }else if(key==='coordination'){
     title=r.up.label+' → '+r.down.label;
     h=by(['Аппарат','In, А','Ir, А','N, А'],[r.up,r.down],x=>[device(x),f(x.nominal),f(x.trip),f(x.neutral)]);
     h+=split('Режимы',by(['Питание','Корень','Сопоставлено'],r.paths,x=>[mono(x.profile),mono(x.root),grade(x.compared||null)]));
     for(const t of r.paths)h+=split(t.profile,list(t.arcs));
     h+=split('Не хватает',label(r.missing))
   }else if(key==='thermal'){
     h=format({'Сечение линии':r.sizing||'—','Сечение расчёта':r.heat_section||'Не привязано',
       'Предел, А²·с':short(r.max_a2s),'При заданном токе, А²·с':short(r.design_a2s),
       'Допустимое время, с':num(r.max_seconds,7)})+note(r.criterion);
     h+=readings.ratio(r.design_a2s,r.max_a2s,'А²·с')
   }else if(key==='meters'){
     title=r.arc;h=format({'Преобразование':r.ratio,'Номинал, В·А':short(r.rated_va),'Прибор, В·А':short(r.instrument_va),
          'Проводники, В·А':short(r.line_va),'Предел петли, Ом':short(r.limit_ohm),'Замеров':r.readings.length})+note(r.reason)
   }else if(key==='bonds'){
     h=split('Путь PE',list(r.path))+format({'Точка':r.endpoint,'Измерений':r.readings.length})+note('Физическое сопротивление требует протокола измерений.')
   }else if(key==='voltages'){
     h=split('Условия питания',list(r.paths))+format({'Напряжение, В':short(r.lo)+' … '+short(r.hi),
         'Длительность':r.continuous?'Длительно':short(r.ms)+' мс','Исполнение':r.article||'—'})+note(r.basis||r.reference||'Нет данных')
   }else if(key==='survival'){
     title=profile(r.profile);h=split('С питанием',list(r.energized))+split('Потеряли питание',list(r.unavailable))+
       split('Общий разрыв',list(r.common))+split('Обрывы по аппаратам',by(['Аппарат','Отключились'],r.cause,x=>[mono(x.device),list(x.lost)]))
   }else if(key==='peaks'){
     const arr=(D.contributors||[]).filter(x=>x.supply===r.rail).sort((a,b)=>Number(b.steady_ma==null)-Number(a.steady_ma==null));
     h=split('Включены одновременно · '+arr.length,by(['Элемент','Сигнал','Ток, мА','Пуск, мА'],arr,x=>
        [mono(x.id),mono(x.signal),f(x.steady_ma),f(x.pickup_ma)]))
   }else if(key==='energy'){
     h=format({'Обозначение':r.id,'Источник':r.source,'Доступно, Дж':short(r.available_j),'Требуется, Дж':short(r.needed_j),
         'Запас, Дж':short(r.margin_j),'Обрыв одного, с':short(r.single_loss_s)})+readings.ratio(r.available_j,r.needed_j,'Дж','min');
     if(r.different)h+=note('Значения расходятся. В расчёте принято меньшее.',true);
     h+=split('Основания',list(r.refs));
   }else if(r.kind==='store_cycle'&&r.lower){
     h=format({'Банк':r.bank,'Нагрузка, Вт':short(r.load_w),'Общий путь':r.intact?'Цел':'Отключён','До второго цикла, с':short(r.recovery_s),
         'Мин. мощность заряда, Вт':short(r.required_recovery_w),'В расчёте, Вт':short(r.recovery_w)})+
         split(r.recovery_w==null?'Без пополнения':'Заданный режим',tb(r.lower,''));
     if(r.recovery_w==null&&r.recovery_s>0)h+=split('При полном заряде',tb(r.upper,''));
     h+=note(r.scope);
   }else if(r.kind==='startup_scope'&&r.observed){
     h=split('Ключ и рабочее питание',by(['Режим','Шина','Ожидается','Есть'],r.observed,x=>
          [str(profile(x.profile)),mono(x.rail),str(+x.expected),str(x.observed==null?'—':+x.observed)]))+
        split('Общие аппараты',by(['Режим','Цепи','Общий разрыв'],r.channels,x=>
          [str(profile(x.profile)),list([x.first,x.second]),list(x.shared)]));
   }else if(r.kind==='external_hold'){
     h=format({'Владелец':r.owner,'Напряжение, В':short(r.terminal_v),'Минимум, В':short(r.lower_v),
        'Дополнительная потеря, В':short(r.extra_drop_v),'Запас, В':short(r.margin_v)})+note(r.scope||r.reason||'')
   }else h=note(r.reason||'Требуются данные')
   const records=r.records||r.readings||[];
   if(records.length)h+=split('Показания',by(['Опыт','Источник','Расчёт'],records,x=>[mono(x.test||x.contract||'—'),str(x.source||'—'),grade(x.model_ok)]));
   side(title||effectName[r.kind]||r.id||'Проверка',h+raw(r,'Данные расчёта'))
 }
 return {board,detail,supports,requires}
})();
