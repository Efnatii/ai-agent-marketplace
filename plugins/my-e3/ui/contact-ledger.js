/* Project-specific proof stays in the .my_e3 file. These views only read compiler stages. */
const apparatusLedger=(()=>{
 const sign=v=>readings.signed(v==='nc'?'closed':v==='co'?'transferPair':'open',mono(({nc:'НЗ',no:'НО',co:'Перекл.'})[v]||'—'));
 const grade=b=>b==null?pill('Нет данных','alert'):b?pill('Да','good'):pill('Нет','bad');
 const measure=(v,n=2)=>v==null?'—':val(v,n);
 const list=x=>mono((x||[]).join(' · ')||'—');
 const pins=r=>mono((r.pins||[]).map(x=>x.join(' – ')||'…').join(' / '));
 const stage={feed:'contact_ledger',unbound:'contact_ledger',matched:'device_ledger',loads:'component_ledger',
     stockroom:'source_ledger',range:'selection_ledger',motion:'coil_motion',paired:'common_failures'};
 const tags={observed:'Сверено',disproved:'Опровергнуто',inconclusive:'Нет вывода',outdated:'Изменено',unreviewed:'Нет сверки',conflict:'Противоречие',
   series:'Последовательно',envelope:'Возможные пути',port:'Вход управления',missing:'Нет пути',
   external_load:'Внешняя нагрузка',command_port:'Вход управления',unmapped_port:'Не задана нагрузка',
   different_return:'Разные цепи питания',missing_path:'Разрыв пути',network:'Не учтены все пути',source:'Питание',
   partition:'Разные ветви',target:'Разные цепи',binding:'Группа не назначена',timer:'Таймер',
   no_plan:'Нет сведений о группах',alone:'В этой цепи один аппарат',
   co:'Переключающих',no_or_co:'НО или переключающих',nc_or_co:'НЗ или переключающих',any:'Всего групп',
   drive:'Состояние своей катушки',supply:'Раздельное питание',isolation:'Разделение цепей',unique:'Один допустимый вариант',
   direct:'Контакт в цепи',pickup:'Первичная группа',stage:'Разветвление',unknown:'Ток не задан',unmapped:'Без назначения',
   contact:'Сухой контакт',load:'Приёмник',coil:'Катушки',predicate:'Условие',rating:'Пределы контакта',steady:'Рабочий ток',
   inrush:'Пусковые данные',continuous:'Рабочий предел',break:'Отключение',make:'Включение',watts:'Активная мощность',
   consumers:'Назначение нагрузки',domain:'Род тока',voltage:'Напряжение',minimum:'Минимальная нагрузка',
   minimum_w:'Минимальная мощность',peak_below_steady:'Пусковой ток ниже рабочего',
   reset:'Сброс',outage:'Потеря питания',dip:'Короткая просадка',declared:'По условию',
   range:'Диапазон',catalog:'Не разрешён',shape:'Форма группы',groups:'Нет групп',make_ms:'Срабатывание'};
 const desc=keys=>str((keys||[]).map(x=>tags[x]||x).join(' · ')||'—');
 function board(key){
   const all=D[stage[key]]||[],counts=D.apparatus_counts||{};
   let rows=all.map((r,i)=>({...r,_index:i})).filter(x=>match(x));
   let bar=modeBar();
   if(key==='unbound')rows=rows.filter(x=>!x.numbered);
   if(key==='feed'){
     const choice=opts.pickGroup||'primary';
     bar+=combo('pickGroup',[['primary','Исходные группы'],['pickup','Питание повторителей'],['stage','За первой ступенью'],['series','Последовательно'],['envelope','Возможные пути'],['port','Входы управления'],['all','Все группы']],choice,'Где включён контакт');
     if(choice!=='all')rows=rows.filter(q=>choice==='primary'?q.primary:['series','envelope','port'].includes(choice)?q.paths?.kind===choice:q.mode===choice)
   }
   if(key==='matched'&&counts.substitution){
     const choice=opts.fitBank||'all';
     bar+=combo('fitBank',[['all','Все катушки'],['free','Есть резерв'],['drop','Хватает без неё'],['short','Дефицит без неё'],['open','Нет данных']],choice,'Ёмкость без катушки');
     if(choice!=='all')rows=rows.filter(r=>choice==='free'?r.spare>0:choice==='open'?r.substitution?.repack==null:r.substitution?.repack===(choice==='drop'))
   }
   setbar(bar+spacer+inp('Функция, группа, артикул'));
   const show=(r,cells)=>tr(cells,'equipmentTrace',key+'|'+r._index);
   if(key==='motion')return sheet(page(rows,
     ['Функция','Катушка','Питание','Вкл., мс','Выкл., мс','Сработала или отпустила','Короткие изменения','Случаи на границе'],r=>
        show(r,[readings.signal(r.signal),mono(r.part),mono(r.supply),measure(r.make_ms),measure(r.release_ms),measure(r.switched),r.filtered?pill(''+r.filtered,'alert'):measure(r.filtered),measure(r.ties)])),
        'Входы взяты из схемы. Контакт перемещается с задержкой. Короткая команда может быть штатно отменена.')
   if(key==='paired')return sheet(page(rows,['Вход','Сценарий','Ветви','Общие аппараты','Без отказа','Опытов','Потери','Время, мс'],
       r=>show(r,[readings.signal(r.source),mono(r.case),list(r.targets),list(r.common),grade(r.baseline),measure(r.experiments?.length),
             r.lost?pill(String(r.lost),'bad'):measure(r.lost),measure(r.check_ms)])),
       'Каждый опыт изменяет состояние одного аппарата. Откройте строку для сравнения последствий.')
   if(key==='matched')return sheet(stats([['Оценка до подбора',counts.estimated],['Выбрано катушек',counts.distinct],
       ['Найдено карточек',counts.catalogue],['По напряжению',counts.voltage_ok],['Исполнение подтверждено',counts.confirmed]])+
      page(rows,['Катушка','Сигнал','Исполнение','Питание','По напряжению','Занято','Свободно','Запас у других¹','Шаг, мм','Основание'],r=>
       show(r,[readings.signed('coil',mono(r.id)),readings.signal(r.signal),mono(r.article),mono(r.source),
         grade(r.within),measure(r.used),measure(r.spare),measure(r.substitution?.free_here),measure(r.pitch_mm),mono(r.socket||'—')])),
       '¹ У соседних аппаратов с тем же сигналом в той же цепи. При замене нужны проверка вида групп и повторные испытания.')
   if(key==='range')return sheet(page(rows,['Сигнал','Вариантов до разбивки','Раздельных цепей','Составов после подбора','Без выбора','Выбрано'],
      r=>show(r,[readings.signal(r.signal),val(r.estimate_options),val(r.breakdown),val(r.options),val(r.missing),
        list(uniq(r.assigned.flatMap(x=>x.bodies)))])),
      'Число способов разложения и допустимые исполнения относятся к разным этапам подбора.')
   if(key==='stockroom')return sheet(page(rows,['Карточка','Артикул','Требуемые свойства','Пределы','Группы','Сверено полей','Исполнение'],
      r=>show(r,[extra.find(x=>x.id===r.id)?cadResources.mark(extra.find(x=>x.id===r.id)):mono(r.id),
         mono(r.article||'—'),val(Object.keys(r.requires||{}).length),val(Object.keys(r.fields||{}).length),val(r.contacts.length),
         r.properties?mono((r.field_counts.observed||0)+' / '+r.properties.length):'—',
         r.verified?pill('Источник сверён','good'):pill('Требует сверки','alert')])),
      'Откройте карточку, чтобы увидеть исходные значения и область их применения.')
   if(key==='loads')return sheet(page(rows,['Функция','Исполнение','Шины','Прямой ток, мА','Ток катушек, мА','Расчётных строк','Без тока'],
     r=>show(r,[readings.signal(r.signal),desc([r.status]),list(r.rails),measure(r.load_ma,3),measure(r.coil_ma,3),
       val(r.ids.length),r.missing.length?pill(String(r.missing.length),'alert'):r.status==='unmapped'?pill('Не найдено','alert'):val(0)])),
       'Логическое условие может управлять несколькими потребителями. Суммы по разным шинам в баланс вместе не входят.')
   const miss=key==='unbound';
   const head=miss?[['По группам',counts.unnumbered],['Без выводов в цепях',counts.unassigned_arms],
     ['Питание повторителей',counts.unnumbered_pickups],['Неизвестна ёмкость входов',counts.unknown_capacity]]:
      [['Первичные группы',counts.pickup],['Питаемые катушки',counts.fed],['Без итогового расчёта по всем группам',counts.missing_ratings??counts.ratings?.open??'—'],['Известен ток',counts.paths?.known_nominal??'—']];
   return sheet(stats(head)+page(rows,['Сигнал','Аппарат','Группа','Логика','Физически','Выводы','Шина',...(miss?['Место использования']:['Путь','Нагрузки','Ток, мА','Пуск, мА','По нагрузке'])],
      r=>show(r,[readings.signal(r.signal),mono(r.owner),val(r.group),sign(r.logic),r.sense||!r.primary?sign(r.mechanical):'—',pins(r),mono(r.source),
        ...(miss?[list(r.contacts)]:[desc([r.paths?.kind||r.mode]),val(r.paths?.consumers.length??r.feeds.length),measure(r.paths?.nominal_ma??(r.paths?null:r.load?.current_ma),3),measure(r.paths?.peak_ma??(r.paths?null:r.load?.peak_ma),3),r.load?grade(r.load.within):'—'])])),
       'Возможные пути дают верхнюю оценку по известным нагрузкам. Прочерк означает, что для расчёта не хватает данных. Токи разных групп не суммируйте.')
 }
 function chart(lines){
    const t=Math.max(1,...lines.flatMap(([,seq])=>seq.map(x=>+x[0]))),x=v=>80+260*v/t;
    const tracks=lines.map(([title,seq],i)=>{
      const y=25+34*i;
      let d='M80 '+y;
      for(const [stamp,level]of seq)d+='H'+x(stamp)+'V'+(y-14*level);
      return '<text x="0" y="'+(y-4)+'">'+esc(title)+'</text><path d="'+d+'H340" fill="none" stroke="currentColor" stroke-width="1.6"/>'
    });
    const h=lines.length*34+14;
    return '<svg viewBox="0 0 350 '+h+'" style="display:block;width:100%;font:11px system-ui;fill:currentColor" role="img" aria-label="События от нуля до '+t+' мс">'+tracks.join('')+
      '<text x="80" y="'+(h-1)+'">0</text><text x="340" text-anchor="end" y="'+(h-1)+'">'+t+' мс</text></svg>'
 }
 function detail(v){
   const [key,index]=v.split('|'),r=D[stage[key]]?.[+index];if(!r)return;
   let h='',title=r.signal||r.source;
   if(key==='motion'){
      h=split('Катушка '+r.part,format({'Источник':r.supply,'Включение, мс':r.make_ms,'Отпускание, мс':r.release_ms,'Перед ней':r.series||'—',
        'Сценариев с командой':r.active,'Проверено историй':r.episodes}));
      if(r.example){
        const e=r.example;
        h+=split('Пример · '+e.case,table(['Событие','Изменения, мс'],[['Команда',e.command],['На катушке',e.coil],['Положение',e.position]].map(([k,b])=>
          tr([str(k),mono(b.map(x=>x[0]+(x[1]?' ↑':' ↓')).join(' · ')||'нет переключения')]))))
      }
      h+=note('Ниже три отдельных опыта на одной ступени. Они используют времена модели. Исполнение на объекте требует проверки.');
      for(const p of r.bench){
        h+=split(tags[p.cause],chart([['Команда',p.drive],['Контакт',p.position]])+format({'Снять, мс':p.at_ms,'Возврат, мс':p.return_ms,
        'Отпустил, мс':p.release_ms??'не наблюдалось','Включился до новой команды, мс':p.before_new_request??'нет',
        'Новая команда, мс':p.request_ms,'Включился повторно, мс':p.rearmed_ms??'не наблюдалось'}))
      }
      if(r.latch_trial){
         const t=r.latch_trial,c=t.counts;
         const names={short_start:'Короткий пуск',short_reset:'Краткий сброс',short_outage:'Провал питания',
                      coincident:'На границе',long_outage:'Долгая потеря'};
         const effects={missing_pickup:'Не включился',retention:'Подхват остался',equal_time:'Зависит от порядка'};
         h+=split('Вариант с самоподхватом',note(t.scope)+format({'Свободные НО для подхвата':t.unassigned_no??'нет данных',
           'Опытов с командой':c.activated||0,'За пределом записи':c.unfinished||0,'Пропуск включения':c.missing_pickup||0,
           'Удержание':c.retention||0,'На границе':c.equal_time||0}));
         for(const e of Object.values(t.examples))h+=split(e.case+' · '+effects[e.reason],
           chart([['По логике',e.ideal],['Катушка',e.coil],['Подхват',e.physical]]));
         h+=split('Отдельные воздействия',table(['Опыт','мс','Отклик'],t.tests.map(q=>tr([str(names[q.test]),
            measure(q.width,3),q.reason?pill(effects[q.reason],'alert'):str('Совпал')]))));
      }
   }else if(key==='paired'){
      h=heading(r.case,3)+note(r.must||r.missing)+split('Одиночные отказы',table(['Узел','Ожидание','Изменения'],(r.experiments||[]).map(x=>
         tr([mono(x.id),grade(x.passed),list(x.changed)]))));
      for(const t of r.targets||[])for(const path of r.paths?.[t]||[]){
        h+=split(t,table(['Аппарат','Группа','Подключение'],path.map(x=>tr([mono(x.owner),val(x.group),pins(x)]))))
      }
      h+=note(r.scope);
   }else if(key==='matched'){
      title=r.id;h=format({'Сигнал':r.signal,'Исполнение':r.article,'Питание':r.source,'Цепь':r.target,
      'Подбор':r.key,'Резерв групп':r.spare,'Карточка':r.selected?'найдена':'не найдена',
      'Исполнение подтверждено':r.confirmed?'да':'нет'})+split('Ограничения повторного использования',desc(r.limit_reasons))+note(r.reference);
      const q=r.substitution;
      if(q){
        h+=split('Если снять аппарат',format({'Групп у соседей в этой цепи':q.free_here??'—','Запас в других цепях':q.free_elsewhere??'—',
          'Хватает остальных групп':q.repack==null?'нет данных':q.repack?'да, по количеству и типам':'нет'})+desc(q.blockers));
        const needed=Object.entries(q.shortage||{});
        if(needed.length)h+=split('Дефицит по каждому условию',table(['Условие','Не хватает'],needed.map(([k,a])=>tr([desc([k]),val(a)]))));
        if(q.excluded.length)h+=split('Проверены отдельно',table(['Аппарат','Запас','Причина'],q.excluded.map(z=>tr([mono(z.id),measure(z.spare),desc([z.reason])]))));
        if(q.repack)h+=note('Перед заменой повторите подбор и проверку общих отказов.');
      }
   }else if(key==='stockroom'){
      h=format({'Исполнение':r.article||'—','Источник':r.origin,'Ссылка':r.url||'—'})+
        (r.declared_verified?note('В старой карточке стоит общая отметка. Для отдельных полей она не действует.'):'')+
        (r.properties?split('Сверка с источником',table(['Поле','Значение','Итог'],r.properties.map(t=>
          tr([mono(t.field),mono(typeof t.value==='object'?JSON.stringify(t.value):String(t.value)),
            pill(tags[t.review]||'—',t.review==='observed'?'good':['disproved','conflict'].includes(t.review)?'bad':'plain')])))):'')+
        (r.properties||[]).filter(t=>t.evidence.length).map(t=>split(t.field,table(['Документ','Место','Итог'],t.evidence.map(e=>
          tr([str(e.evidence),str(e.locator),desc([e.outcome])]))))).join('')+
        split('Требуется',format(r.requires))+split('Введённые пределы',format(r.fields))+
        split('Выводы',table(['Общий','НЗ','НО'],r.contacts.map(g=>tr([mono(g.common),mono(g.nc||'—'),mono(g.no||'—')]))));
   }else if(key==='loads'){
      const records=D.power_components||[];
      h=table(['Потребитель','Шина','мА','Пуск, мА'],r.ids.map(key=>{const c=records.find(t=>t.id===key)||{};
        return tr([mono(key),mono(c.supply||'—'),measure(c.ma),measure(c.pickup_ma)])}));
      h+=note(r.status==='predicate'?'Логическое условие без отдельной нагрузки.':'Сумма по шине рассчитывается один раз по каждому ID.');
   }else if(key==='range'){
      for(const t of r.estimated)h+=split('До назначения · '+t.area,list(t.options));
      for(const t of r.assigned)h+=split(t.key,list(t.bodies)+table(['Допущены',''],t.accepted.map(x=>tr([mono(x),pill('Допуск')])))+
        table(['Отсев','Причина'],Object.entries(t.rejected).map(([k,x])=>tr([mono(k),desc(x)]))))
   }else{
      const k=r.load;
      h=readings.signal(r.signal)+sep+mono(r.owner)+sep+pins(r)+
        split('Устройство',format({'Исполнение':r.article||'—','Карточка':r.card||'—',
        'Единица':r.sense==='released'?'при отпускании':r.sense==='actuated'?'при срабатывании':'—',
        'Группа':r.group,'Питание':r.source}))+note(r.printed||'Источник не указан');
      if(k)h+=split('Коммутация',format({'Напряжение, В':k.volts,'Ток, мА':k.current_ma??'нет данных','Пуск, мА':k.peak_ma??'нет данных',
          'Предел, мА':k.rating?.continuous_ma??'нет данных','Источник':k.rating?.source||'—'})+
          desc([...k.issues,...k.missing]));
      if(r.paths){
        const q=r.paths;
        if(q.branches.length)h+=split('Путь к нагрузке',table(['Плечо','Приёмник','Участок'],q.branches.map(z=>tr([mono(z.contact),mono(z.signal),str(z.required?'Общий':'Ветвь')]))));
        if(q.consumers.length)h+=split('Нагрузки',list(q.consumers)+format({
          'Без рабочего тока':q.missing_current.length,'Без пуска':q.missing_peak.length}));
        if(q.unknown.length)h+=split('Что уточнить',desc(q.unknown));
      }else if(r.feeds.length)h+=split('Катушки',list(r.feeds));
      h+=split('Контакты',list(r.contacts))+split('Приёмники',linksFor(r.targets));
      if(r.ports.length)h+=split('На границе',list(r.ports));
   }
   side(title,h+raw(r,'Данные расчёта'))
 }
 return {board,detail}
})();
