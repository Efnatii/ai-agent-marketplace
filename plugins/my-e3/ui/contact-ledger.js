/* Project-specific proof stays in the .my_e3 file. These views only read compiler stages. */
const apparatusLedger=(()=>{
 const sign=v=>readings.signed(v==='nc'?'closed':v==='co'?'transferPair':'open',mono(({nc:'НЗ',no:'НО',co:'Перекл.'})[v]||'—'));
 const grade=b=>b==null?pill('Нет данных','alert'):b?pill('Да','good'):pill('Нет','bad');
 const measure=(v,n=2)=>v==null?'—':val(v,n);
 const list=x=>mono((x||[]).join(' · ')||'—');
 const pins=r=>mono((r.pins||[]).map(x=>x.join(' – ')||'…').join(' / '));
 const stage={feed:'contact_ledger',unbound:'contact_ledger',matched:'device_ledger',loads:'component_ledger',
     stockroom:'source_ledger',range:'selection_ledger',motion:'coil_motion',paired:'common_failures'};
 const tags={drive:'Состояние своей катушки',supply:'Раздельное питание',isolation:'Разделение цепей',unique:'Один допустимый вариант',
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
     bar+=combo('pickGroup',[['primary','Исходные группы'],['pickup','Питание повторителей'],['stage','За первой ступенью'],['all','Все группы']],choice,'Где включён контакт');
     if(choice!=='all')rows=rows.filter(q=>choice==='primary'?q.primary:q.mode===choice)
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
      page(rows,['Катушка','Сигнал','Исполнение','Питание','По напряжению','Занято','Свободно','Шаг, мм','Основание'],r=>
       show(r,[readings.signed('coil',mono(r.id)),readings.signal(r.signal),mono(r.article),mono(r.source),
         grade(r.within),measure(r.used),measure(r.spare),measure(r.pitch_mm),mono(r.socket||'—')])),
       'Катушки посчитаны однократно. Свободный контакт переключается вместе со своим аппаратом.')
   if(key==='range')return sheet(page(rows,['Сигнал','Вариантов до разбивки','Раздельных цепей','Составов после подбора','Без выбора','Выбрано'],
      r=>show(r,[readings.signal(r.signal),val(r.estimate_options),val(r.breakdown),val(r.options),val(r.missing),
        list(uniq(r.assigned.flatMap(x=>x.bodies)))])),
      'Число способов разложения и допустимые исполнения относятся к разным этапам подбора.')
   if(key==='stockroom')return sheet(page(rows,['Карточка','Артикул','Требуемые свойства','Пределы','Группы','Подтверждена'],
      r=>show(r,[extra.find(x=>x.id===r.id)?cadResources.mark(extra.find(x=>x.id===r.id)):mono(r.id),
         mono(r.article||'—'),val(Object.keys(r.requires||{}).length),val(Object.keys(r.fields||{}).length),val(r.contacts.length),
         r.verified?pill('Источник сверён','good'):pill('Требует сверки','alert')])),
      'Откройте карточку, чтобы увидеть исходные значения и область их применения.')
   if(key==='loads')return sheet(page(rows,['Функция','Исполнение','Шины','Прямой ток, мА','Ток катушек, мА','Расчётных строк','Без тока'],
     r=>show(r,[readings.signal(r.signal),desc([r.status]),list(r.rails),measure(r.load_ma,3),measure(r.coil_ma,3),
       val(r.ids.length),r.missing.length?pill(String(r.missing.length),'alert'):r.status==='unmapped'?pill('Не найдено','alert'):val(0)])),
       'Логическое условие может управлять несколькими потребителями. Суммы по разным шинам в баланс вместе не входят.')
   const miss=key==='unbound';
   const head=miss?[['По группам',counts.unnumbered],['Без выводов в цепях',counts.unassigned_arms],
     ['Питание повторителей',counts.unnumbered_pickups],['Неизвестна ёмкость входов',counts.unknown_capacity]]:
      [['Первичные группы',counts.pickup],['Питаемые катушки',counts.fed],['Открыта проверка нагрузки',counts.ratings?.open||0]];
   return sheet(stats(head)+page(rows,['Сигнал','Аппарат','Группа','Логика','Физически','Выводы','Шина',...(miss?['Место использования']:['Катушки','Ток, мА','Пуск, мА','По нагрузке'])],
      r=>show(r,[readings.signal(r.signal),mono(r.owner),val(r.group),sign(r.logic),r.sense||!r.primary?sign(r.mechanical):'—',pins(r),mono(r.source),
        ...(miss?[list(r.contacts)]:[r.feeds.length?val(r.feeds.length):'—',measure(r.load?.current_ma,3),measure(r.load?.peak_ma,3),r.load?grade(r.load.within):'—'])])),
       'Номера взяты из назначенных групп. Ток показан для одновременно питаемых катушек одной ступени. Прочерк не означает нулевой ток.')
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
   }else if(key==='stockroom'){
      h=format({'Исполнение':r.article||'—','Источник':r.origin,'Ссылка':r.url||'—'})+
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
      if(r.feeds.length)h+=split('Катушки',list(r.feeds));
      h+=split('Контакты',list(r.contacts))+split('Приёмники',linksFor(r.targets));
      if(r.ports.length)h+=split('На границе',list(r.ports));
   }
   side(title,h+raw(r,'Данные расчёта'))
 }
 return {board,detail}
})();
