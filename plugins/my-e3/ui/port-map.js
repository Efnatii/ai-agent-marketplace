/* Follow a boundary point to its local consumers and measured evidence. */
const portMap=(()=>{
 const stages={points:'port_points',terminals:'port_inputs',channels:'port_banks',returns:'port_answers',
      held:'failed_pairs',deferred:'fault_gaps',losses:'fault_conditions',unassigned:'open_contacts',outages:'trip_voltage'};
 const owner={points:'inputs',terminals:'inputs',channels:'inputs',returns:'inputs',held:'ownership',
      deferred:'ownership',losses:'ownership',unassigned:'ownership',outages:'alarms'};
 const supports=(t,k)=>Object.hasOwn(owner,k)&&owner[k]===t;
 const requires=k=>[stages[k],...({points:['port_profiles','port_counts','port_conflicts'],terminals:['port_counts','port_points'],
     channels:['port_counts'],returns:['port_counts'],held:['common_failures','safety_counts'],
     outages:['safety_counts'],losses:['safety_counts'],deferred:['safety_counts']}[k]||[])];
 const role={signal:'Сигнал',quality:'Достоверность',alarm:'Предупреждение',measurement:'Измерение',
   status:'Состояние',permission:'Разрешение',setpoint:'Задание',command:'Команда',receipt:'Подтверждение',
   protection:'Срабатывание защиты',trip:'Останов',passive:'Транзит'};
 const carriers={bus:'Данные',level:'Дискретный',measurement:'Измерение',loop:'Шлейф',transit:'Транзит',
   permit:'Допуск',outside:'Смежники',command:'Команда'};
 const flags={origin:'Источник',address:'Адрес',watchdog_ms:'Время ожидания',normal:'Норма',
   register:'Регистр',quality:'Достоверность',on_stale:'Потеря связи',on_break:'Обрыв',
   value:'Измеренное значение',numeric_transmission:'Передача числа',source:'Откуда поступает',
   register_conflict:'Повтор регистра',pair_conflict:'Повтор пары',multiple_profiles:'Несколько описаний',
   conversion:'Преобразователь',profile:'Нет описания',mapping_review:'Проверка преобразования'};
 const stateName={unknown:'Не определено',hold:'Последнее',zero:'Задание 0',high:'1',low:'0',invalid:'Недостоверно'};
 const fact=x=>stateName[x]||'—';
 const reason={timeout:'Нет ответа в срок',unanswered:'Ответа нет',returned:'Получен фронт',
   late:'Поздно',cancelled:'Команда снята',preexisting:'До команды',simultaneous:'Одновременно',
   not_requested:'Нет запроса',absent:'Нет опыта'};
 const sources={line:'Сеть',battery:'АКБ',static:'Статический',service:'Сервисный',repair:'Ремонтный'};
 const failures={none:'Штатно',weld_main:'Основной канал',weld_backup:'Резервный канал',weld_both:'Оба канала',
   shunt:'Расцепитель',all_stuck:'Три отказа'};
 const mark=(k,x)=>readings.signed(k,x);
 const signal=k=>readings.signal(k);
 const list=xs=>mono((xs||[]).join(' · ')||'—');
 const lab=a=>str((a||[]).map(k=>flags[k]||explainFlags[k]||k).join(' · ')||'—');
 const state=b=>b==null?sub('—'):mark(b?'one':'zero',val(+b));
 const level=(a,b)=>a===b?state(a):state(a)+sub(' → ')+state(b);
 const values=(x,k)=>Object.keys(x||{}).map(v=>tr([signal(v),state(x[v]),state(k?.[v]),x[v]===k?.[v]?sub('—'):pill('Δ','alert')]));
 const voltage=r=>r.deenergized===false?pill(r.still_live?'Есть U':r.returned_ms!=null?'Возврат U':'Снято позже','bad'):test(r.deenergized,'Снято');
 const select=(title,opts_,k)=>{
   const menu=[['*','Все'],...opts_];
   const pick=menu.find(x=>x[0]===opts[k])?.[0]||'*';
   return [combo(k,menu,pick,title),pick]
 };
 function board(k){
   if(opts.portSelection){query=opts.portSelection;delete opts.portSelection}
   const all=D[stages[k]]||[],summary=D.port_counts||{},fault=D.safety_counts||{};
   let bar=modeBar(),view=all.map((r,i)=>({...r,_index:i})).filter(x=>match(x));
   if(k==='points'){
      const [m,u]=select('Среда',uniq(all.map(x=>x.carrier)).map(v=>[v,carriers[v]||v]),'portType');
      bar+=m;if(u!=='*')view=view.filter(r=>r.carrier===u)
   }
   if(k==='terminals'){
      const [m,u]=select('Применение',[['local','Изменён вход'],['unknown','Нет порта'],['telemetry','Телеметрия']],'portAction');
      bar+=m;if(u!=='*')view=view.filter(r=>u==='local'?r.reactions.length:u==='unknown'?!r.inputs_mapped:r.kind===u)
   }
   if(k==='held'){
     const [m,u]=select('Общие аппараты',[['pair','Один на две ветви'],['impact','Потеря условия'],['return','С ответом']],'dualScope');
     bar+=m;if(u!=='*')view=view.filter(r=>u==='pair'?r.shared:u==='impact'?r.lost:r.replies?.length)
   }
   if(k==='outages'){
     const [m,u]=select('Питание',uniq(all.map(r=>r.mode)).map(v=>[v,sources[v]||v]),'stopMode');
     const [n,y]=select('Напряжение',[['live','Осталось'],['off','Снято'],['back','Вернулось']],'stopEffect');
     bar+=m+n;if(u!=='*')view=view.filter(r=>r.mode===u);
     if(y!=='*')view=view.filter(r=>y==='live'?r.still_live:y==='back'?r.returned_ms!=null:r.deenergized===true)
   }
   setbar(bar+spacer+inp('Сигнал, аппарат, опыт'));
   const show=(r,cells)=>tr(cells,'portTrace',k+'|'+r._index);
   if(k==='points')return sheet(stats([['Описано направлений',summary.declared],['Величин',summary.points],['Требуют уточнения',summary.unresolved],['Адрес и регистр',summary.bus_points!=null?summary.comparable_registers+' / '+summary.bus_points:'—'],
      ['Повторов регистра',summary.comparable_registers||summary.collisions?summary.collisions:'—'],
      ['Повторов пары',summary.shared_slots??'—']])+
     page(view,['Сигнал','Функция','Источник','Получатель','Величина','Адрес','Регистр','Не хватает'],r=>
       show(r,[mark(({bus:'link',measurement:'analog',transit:'through',loop:'open'})[r.carrier]||'out',mono(r.signal)),
         str(role[r.role]),str(r.sender),str(r.receiver),str(r.meaning)+(r.unit?' '+sub(r.unit):''),mono(r.endpoint),mono(r.register),lab(r.missing)])),
      'Выберите строку для проверки назначения, расчётной цепи и состояния при отказе.')
   if(k==='terminals')return sheet(stats([['Входные направления',summary.inputs],['Телеметрия',summary.buses],['Нет порта',summary.unlinked?.length]])+
     page(view,['Вход','Сигнал','Назначение','Связь','Группы','Преобразование','Получатели','Опыты'],r=>
       show(r,[list(r.sources),signal(r.signal),str(r.title),r.kind==='telemetry'?mark('link',str('Данные')):mark('input',str('Вход')),
         r.dry_requested==null?sub('—'):val(r.dry_requested),r.kind==='telemetry'?r.converted_by.length?list(r.converted_by):pill('Не задано','alert'):sub('—'),
         val(r.targets.length),val(r.reactions.length)])),
      'Число групп относится к модели. Входной бит требует отдельного преобразования.')
   if(k==='channels')return sheet(page(view,['Канал','Функций','Нужно пар','Есть по условию','Без номера','Повторы','Не хватает','Размещены'],r=>
     show(r,[mark('inputPair',mono(r.bundle)),val(r.items.length),val(r.needed),val(r.size),val(r.without_slot),val(Object.keys(r.conflicts).length),
       r.excess?pill(r.excess,'bad'):val(0),test(r.passed)])),'Нажмите на канал, чтобы увидеть участников каждой пары.')
   if(k==='returns')return sheet(page(view,['Команда','Приёмник','Вход ответа','Ответ после команды','Без ответа','Задержка, мс','Предел, мс','Проверка'],r=>{
     const received=r.events.filter(p=>p.status==='returned');
     return show(r,[signal(r.signal),mono(r.interface),signal(r.feedback),val(received.length),val(r.events.filter(e=>['unanswered','timeout'].includes(e.status)).length),
          list(uniq(received.map(x=>x.elapsed_ms))),val(r.limit_ms),test(r.passed)])
   }),'Изменение входа в сценарии не удостоверяет фактическую работу смежного аппарата.')
   if(k==='held')return sheet(page(view,['Аппарат','Вход','Воздействие','Проверка, мс','Общий','Условие','До','При отказе','Изменены'],r=>
     show(r,[mark('relay',mono(r.id)),signal(r.source),mono(r.case),val(r.read_ms),r.shared?pill('Да','alert'):sub('Нет'),
          str(r.intent==='condition'?'Обязательное':'Опыт'),test(r.reference_passed??D.common_failures?.find(v=>v.test===r.test)?.baseline),
          test(r.passed),list(r.affected_targets||r.targets.filter(v=>r.changed.includes(v)))])),'В строке показано воздействие на один механизм. Откройте обе ветви и ответы.')
   if(k==='deferred')return sheet(stats([['Общих',fault.exposure?.common],['Проверено',fault.exposure?.simulated],
       ['Без опыта',fault.remaining],['Бюджет',fault.exposure?.budget]])+
       (all.length?page(view,['Аппарат','Источник','Зависимые функции','Причина'],r=>show(r,[mono(r.part),signal(r.signal),list(r.outputs),
          str(r.reason==='budget'?'Лимит опытов':'Нет перехода')])):note('Для каждого общего аппарата выбран переход. Другие отказы требуют отдельных опытов.')),
       'Для сравнения нужен рабочий исходный сценарий с движением этой группы.')
   if(k==='losses')return sheet(stats([['Аппараты с потерями',fault.exposure?.with_loss],['Опыт и условие',fault.distinct_expectations],
      ['Опыт, момент и условие',fault.distinct_events],['Всего нарушений',fault.observations]])+
      page(view,['Механизм','Сигнал','Опыт','Отказ, мс','Нарушение, мс','Ожидалось'],r=>show(r,[mark('interlock',mono(r.part)),signal(r.signal),mono(r.case),
          val(r.at_ms),val(r.observed_ms),mono(word(r.expect))])),'Разные отказы могут нарушать одно условие.')
   if(k==='unassigned')return sheet(page(view,['Контакт','Условие','Функция','Линия','Группа','Подвод','Отвод','Питание','Снятий'],r=>show(r,[
      mark(r.form==='nc'?'closed':'open',mono(r.contact)),signal(r.signal),signal(r.output),mono(r.line),mono(r.owner+' · '+r.group),
      mono(r.origin),mono(r.destination),signal(r.supply),val(r.samples??r.on_loss.length)])),
      'Направление наблюдения и номера выводов аппарата проверяются отдельно.')
   if(k==='outages')return sheet(stats([['Остановов',fault.stops],['Снято в срок',fault.safe],['Есть U в конце',fault.retained,'badtext'],['Возврат U',fault.reenergized]])+
      page(view,['Питание','Отказ','Профиль','Разрыв, мс','Под U, мс','Опыт','U нагрузки','Контроль'],r=>
        show(r,[mark('source',str(sources[r.mode]||r.mode)),str(failures[r.fault]||r.fault),mono(r.profile),val(r.delay_ms),val(r.live_ms),
         test(r.test_passed,'Совпало','Расхождение'),voltage(r),r.detection_only?pill('Обнаружение','alert'):sub('Отключение')])),
      'Совпадение с ожидаемым отказом не означает, что нагрузка обесточена.')
 }
 function detail(key){
   const [k,i]=key.split('|'),r=D[stages[k]]?.[Number(i)];
   if(!r)return;
   let h='',title=r.id||r.signal||r.bundle||r.part||r.test;
   const tableOf=(heads,xs,fn)=>table(heads,xs.map(x=>tr(fn(x))));
   const pointNames=xs=>xs.map(v=>chip(v,'borderPoint',v)).join(' ');
   if(k==='points'){
     const addr=(D.port_conflicts||[]).filter(q=>q.keys.includes(r.interface+'.'+r.signal));
     h=pointNames([r.interface])+split('Передача',format({'Источник':r.sender,'Получатель':r.receiver,'Значение':r.meaning,'Единица':r.unit,
       'Канал':r.endpoint,'Регистр':r.register,'Достоверность':r.quality,'В норме':fact(r.normal),'Обрыв':fact(r.on_break),
       'Потеря данных':fact(r.on_stale),'Ожидание':ms(r.watchdog_ms)}));
     if(addr.length)h+=note('Один адрес используют несколько величин.',true)+list(addr.flatMap(x=>x.keys));
     if(r.expression)h+=split('Выражение',mono(word(r.expression)));
     h+=split('Связь с моделью',linksFor(r.consumers))+split('Линия',r.basis?mono(r.basis.id)+linksFor(r.basis.pickups)+list(r.basis.ct):'');
     h+=split('Нужно подтвердить',lab(r.missing))
   }else if(k==='terminals'){
     h=pointNames(r.sources)+split('Первичный сигнал',format({'Основание':r.designation,'Начальное значение':r.initial==null?'—':Number(r.initial),
          'Преобразователь':r.converted_by.join(', ')||'—','Логических мест':r.abstract_positions,'Запрос групп':r.dry_requested,
          'Полярность':r.declaration?.sense==='released'?'1 при отпускании':r.declaration?.sense==='actuated'?'1 при воздействии':'—'}));
     h+=split('Получатели',linksFor(r.targets));
     for(const z of r.reactions){
        h+=split('Изменение входа',chip(z.case,'quickCase',z.case)+chip(z.id,'named',z.id)+
          tableOf(['Выход','мс','Норма','Опыт','Итог'],z.points,p=>[signal(p.signal),val(p.t),state(p.observed[0]),state(p.observed[1]),test(p.passed)]))
     }
   }else if(k==='channels'){
     h=tableOf(['Пара','Назначение','Объединён с','Конфликт'],r.items,x=>[val(x.slot),pointNames([x.interface]),mono(x.same_as),x.duplicate?pill('Повтор','bad'):sub('—')])
   }else if(k==='returns'){
     h=pointNames([r.interface,r.ack])+split('Фронты',tableOf(['Опыт','Команда','Ответ или конец','Статус'],r.events,x=>[
        chip(x.case,'quickCase',x.case),val(x.begin),val(x.end),pill(reason[x.status]||x.status,x.passed===false?'bad':x.passed?'good':'alert')]))+note(r.scope)
   }else if(k==='held'){
     const x=D.common_failures?.find(v=>v.test===r.test);
     h=chip(r.case,'quickCase',r.case)+sub(' '+ms(r.read_ms))+split('Условие',mono(word(r.expected)));
     h+=split('Значения',table(['Сигнал','Сравнение','Отказ','Δ'],values(r.baseline,r.at_check)));
     if(r.replies.length)h+=split('Внешняя граница',tableOf(['Запрос','Уровень','Ответ','Уровень'],r.replies,z=>[signal(z.output),state(z.command),signal(z.signal),state(z.reply)]));
     for(const name of r.targets){
       const paths=x?.paths?.[name]||[];
       h+=split(name,paths.map(row=>div(row.map(z=>mono(z.owner+'.'+z.group)).join(' → '),'evrow')).join(''))
     }
   }else if(k==='unassigned'){
     title=r.contact;
     h=linksFor([r.signal,r.output])+format({'Орган':r.owner,'Группа':r.group,'Номера выводов':r.terminals?.join(' · ')||'Не назначены',
       'Цепь наблюдения':r.observation?.join(' · '),'Питание':r.supply});
     if(r.on_loss.length)h+=split(r.limited?'Первые снятия питания':'Потеря питания',tableOf(['Опыт','мс','Вход','Выход'],r.on_loss,x=>[
       chip(x.case,'quickCase',x.case),val(x.at_ms),level(...x.signal),level(...x.output)]));
     h+=r.tests.map(x=>chip(x,'named',x)).join('')
   }else if(k==='losses'||k==='deferred'){
      h=chip(r.part,'faultInfo',r.part)+(r.case?chip(r.case,'quickCase',r.case):'')+linksFor(r.outputs||[]);
      if(r.expect)h+=split('Ожидалось',mono(word(r.expect)))+tableOf(['Сигнал','Факт'],Object.entries(r.values),p=>[signal(p[0]),state(p[1])])
   }else if(k==='outages'){
     h=voltage(r)+' '+test(r.test_passed,'Опыт совпал','Ожидание нарушено');
     const pts=[['Останов',r.trip_ms],['Канал I',r.command1_ms],['Канал II',r.command2_ms],['Основной',r.main_ms],
       ['Резервный',r.reserve_ms],['Автомат',r.breaker_ms],['Нет U',r.first_off_ms],['Контроль',r.deadline_ms],['Возврат U',r.returned_ms]];
     h+=split('От команды останова',tableOf(['Действие','Время, мс','Δ, мс'],pts,([s,t])=>[str(s),val(t),val(t==null?null:t-r.trip_ms)]));
     h+=format({'Сигнал под напряжением':ms(r.warning_ms),'Конец опыта':ms(r.trip_ms+r.duration_ms),
              'Напряжение в конце':r.still_live?'Есть':'Нет'})+chip(r.id,'plot',r.id)
   }
   if(r.test)h+=chip(r.test,'named',r.test);
   side(title,h+raw(r,'Запись сборки'))
 }
 return {supports,requires,board,detail}
})();
