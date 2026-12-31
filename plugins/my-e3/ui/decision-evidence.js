/* Search choices made on one set of requirements. */
const decisionEvidence=(()=>{
  const status=(q)=>q==='confirmed'?pill('Подтверждено','good'):q==='candidate'?pill('Кандидат','alert'):pill('Без выбора','bad');
  const icon=(k,s)=>readings.signed(k,str(s));
  const method={key:'По разрешению',never:'Пуск запрещён',always:'Автоподхват'};
  const level=v=>v==null?sub('Нет данных'):mono(v?'1':'0');
  function policy(i){
    const row=D.decision_limits.source_policies[i];if(!row)return;
    const desc=row.implemented?'Результат действующего режима':'Сравнение двух режимов. Другая проводка не строилась.';
    const pair=row.source_cases;
    const tableRows=[[pair[0],true,row.requested],[pair[1],false,row.without_permission]];
    const comparisons=tableRows.map(([name,expected,observed])=>tr([mono(name),level(expected),
        row.network_matches?level(observed):sub('—'),row.network_matches?test(expected===observed):sub('—')]));
    const work=Object.entries(row.operating).map(([name,value])=>tr([mono(name),level(value)]));
    side(row.rail,heading(method[row.method],3)+note(desc)+
      split('Разрешение пуска',table(['Режим','Нужно','Получено','Итог'],comparisons))+
      split('Рабочее питание',table(['Режим','Питание'],work))+
      split('Общий отказ',format({'При пуске':row.start_shared.join(', ')||'Не выявлен',
          'В работе':row.operating_shared.join(', ')||'Не выявлен'}))+
      split('Условие',mono(row.test)+note(row.quote||'')+references([row.ref]))+
      split('Проверено целиком',test(row.status))+linksFor([row.rail]));
  }
  function branch(mode){
    const c=D.decision_limits||{},p=D.physical_measures||{};
    setbar(modeBar()+spacer+inp('Узел, исполнение, ограничение'));
    if(mode==='policies'){
      const rows=(c.source_policies||[]).map((r,i)=>({...r,i}));
      return sheet(page(rows.filter(r=>match(r)||match(method[r.method])),
        ['Цепь','Способ пуска','Разрешён','Запрещён','Пуск','Общий отказ при пуске','В работе','Основание'],r=>
          tr([readings.signal(r.rail),str(method[r.method]),r.network_matches?level(r.requested):sub('—'),
              r.network_matches?level(r.without_permission):sub('—'),r.matches==null?pill('Уточнить'):
              r.matches?pill('Совпало','good'):pill('Конфликт','bad'),mono(r.start_shared.join(', ')||'—'),
              mono(r.operating_shared.join(', ')||'—'),mono(r.ref)],'sourcePolicy',String(r.i))),
        'Сравниваем питание при разрешении и запрете. Общие отказы относятся к исходной сети. Нажмите строку для разбора.')
    }
    if(mode==='equipment'){
      return sheet(page((c.equipment||[]).filter(x=>match(x)),
        ['Участок','Состояние','Исполнение','Неполных карточек','Проверить'],r=>
          tr([readings.signed(schemaInk.duty(r.id)||'device',mono(r.id)),status(r.state),mono(r.selected.join(', ')||'—'),
              num(r.missing),str(r.next||'—')],'limb','power.'+r.id)),
        'Откройте участок для просмотра остальных исполнений. У выбранной карточки могут оставаться непроверенные свойства.')
    }
    if(mode==='admission'){
      const opts=(c.feed_options||[]).flatMap(r=>r.candidates.map(c=>({...c,bus:r.bus,bank:r.id})));
      const fixed=c.declared_feeds||[];
      const rows=[...fixed.map(r=>({...r,fixed:true})),...opts];
      return sheet(page(rows.filter(x=>match(x)),['Питание','Источник','Вид','Основание или ограничение'],r=>r.fixed?
        tr([readings.signal(r.signal),mono(r.source||'—'),r.found?pill('Исходная цепь'):pill('Не найдено','alert'),str(r.reason)],'showFn',r.signal):
        tr([icon('storedPower',r.bus),mono(r.id),r.selected?pill('Выбрано'):r.denied.length?pill('Исключено','bad'):pill('Допустимо'),
            str([...r.denied,...r.pending].join(' · ')||'—')],'limb','power.'+r.bank)),
        'Сравниваются только варианты, заданные для этой цепи. Смена seed не добавляет источники.')
    }
    if(mode==='constraints'){
      const phases=c.phases||{},mem=c.memory||{};
      const rows=[];
      if(phases.total){
        for(const [condition,a,k] of [['Разрешены',phases.permitted_best,phases.allowed],['Все сочетания',phases.sensitivity_best,phases.total]]){
          rows.push(tr([icon('phases','Фазы · '+condition),num(k),a?mono('№ '+a.index):sub('—'),
            a?val(a.max_excess,3)+' А':sub('—'),a?num(a.violations):'—',!a?sub('Нет решения'):!a.permitted?pill('Запрещено','bad'):
            a.violations?pill('Превышение','bad'):pill('В пределах','good')],'jump','decision|phases'))
        }
      }
      for(const q of c.timing||[]){
        const lo=q.bounds?.[0],hi=q.bounds?.[1];
        rows.push(tr([icon('bounds',q.source+' → '+q.sink),num(q.guard.length),mono(q.article||'—'),
          lo==null||hi==null?'—':num(lo)+' < t < '+num(hi)+' мс',(q.configured??q.nominal)==null?'—':num(q.configured??q.nominal)+' мс',
          q.robust==='unsat'?pill('С допуском решения нет','bad'):q.confirmed&&q.configured_status==='sat'?pill('В пределах','good'):
            q.configured_status==='unsat'&&q.selected_robust!=null?pill('Возможна другая ступень · '+q.selected_robust+' мс','alert'):pill('Открыто','alert')],'jump','schedule|fit'))
      }
      if(mem.cells!=null)rows.push(tr([icon('memory','Память'),num(mem.cells),sub('Ячейки'),
          sub('По наблюдениям'),num(mem.observed_bits),pill(mem.complete?'Нужна проверка':'Неполная оценка','alert')],'jump','memory|lifecycle'));
      const prices=p.case_cost==null?pill('Нет сопоставимой суммы','alert'):num(p.case_cost,2)+' '+esc(p.currency);
      rows.push(tr([icon('relay','Управление'),num(p.cases),sub(p.case_basis==='coil_id'?'С катушкой':'Записи'),sub('С ценой'),num(p.known_prices),prices],'jump','decision|allocation'));
      if(p.source_records!=null)rows.push(tr([icon('relay','Учётная запись'),num(p.source_records),sub('Всего'),sub('Источники'),num(p.primary_records),sub('Отдельно от катушек')],'jump','parts|matched'));
      if(p.installed_groups!=null)rows.push(tr([icon('relay','Группы'),num(p.contact_groups+(p.buffer_groups||0)),sub('Включая выходы таймеров'),sub('На катушках'),num(p.installed_groups),sub('Плеч в схеме · '+num(p.installed_contacts))],'jump','ownership|feed'));
      const details=table(['Условие','Количество','Объект','Отклонение или граница','Значение','Вывод'],rows);
      setbar(modeBar()+spacer+sub('Разрешено и в пределах · '+num(phases.both)+' из '+num(phases.total)));
      return sheet(details+table(['Цепь','Домен','Катушек','Известно, мА','Неизвестны, шт.'],(p.nominal_coils_ma||[]).map(r=>
         tr([mono(r.supply||'—'),mono(r.domain||'—'),num(r.total),r.total>r.missing?num(r.known,3):'—',num(r.missing)]))),
         'Для фаз указано минимальное превышение, для времени — границы отсчётов. Токи катушек номинальные. Совпадение пусков проверяют отдельно.')
    }
  }
  function variants(rows,s){
    return sheet(page(rows,['Вариант','Аппараты','Вхождений снято','Плечи','Групп свободно',rows.some(v=>v.metrics?.physical?.case_basis!=='coil_id')?'Записи':'Корпуса','Общие отказы','Цель','Потери'],v=>{
      const p=v.metrics.physical;
      const loss=Object.values(v.lost||{}).reduce((a,r)=>a+r.length,0);
      return tr([readings.signed(v.id==='BASE'?'base':'diff',mono(v.id)),
        v.id==='BASE'?pill('Основа'):v.wiring_changed?pill('Схема изменена'):pill('Совпали'),
        num(p?.reduction),num(p?.installed_contacts),num(p?.spare),num(p?.cases),num(p?.observed_faults),
        !s.target||v.id==='BASE'?'—':v.recovered?.includes(s.target)?pill('Устранено','good'):pill('Не снята','bad'),
        loss?pill(String(loss),'bad'):num(loss)],'studyDetail',v.id)
    }),s.reason||'Сравнение с прямой формулой отдельно от сборки. Общие отказы — опыты. Потери — записи проверок по разным уровням.')
  }
  function changes(row){
    const p=row.metrics?.physical;if(!p)return '';
    const q=row.physical_delta||{};
    const delta=n=>n==null?'—':(n>0?'+':'')+String(n);
    return split('Отличия от основы',format({'Плечи':delta(q.installed_contacts),[p.case_basis==='coil_id'?'Корпуса':'Записи']:delta(q.cases),
           'Свободные группы':delta(q.spare),'Аппараты с несколькими выходами':delta(q.common_owners),
           'Опыты с общим отказом':delta(q.observed_faults),'Цена корпусов':p.case_cost==null?'Неполные данные':p.case_cost+' '+p.currency}))+
           split('Токи катушек',table(['Цепь','Сумма, мА','Не измерено, шт.'],p.nominal_coils_ma.map(t=>
             tr([mono(t.supply||'—'),t.total>t.missing?num(t.known,3):'—',num(t.missing)]))))
  }
  return {branch,variants,changes,policy}
})();
