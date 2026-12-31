/* A decision, a command edge, a response and a physical measurement have different owners. */
const chronology=(()=>{
 const stages={missed:'missed_snapshots',strokes:'drive_times',ownership:'arbitration_cases',deviations:'corner_disagreements',replies:'actuation_links',
               restore:'timer_recovery',lifecycle:'memory_lifecycle',decisions:'command_rulings'};
 const status={claim:'Выбор',denied:'Отказ',started:'Команда',competitor:'Вторая заявка',stop:'STOP',
           cancel:'Отмена',draw:'Одновременно',held:'Занят',retry:'Повтор',feedback:'Исполнено'};
 const why={occupied:'Занят',ineligible:'Нет допуска',stop:'STOP',simultaneous:'Одновременно',
            stale:'Повтор без фронта',missing:'Не выдана',late:'Опоздание',active_at_stop:'Не снята при STOP',
            simultaneous_outputs:'Две команды',unrequested:'Самопуск',duplicate:'Повтор выдачи',
            feedback_without_command:'Отклик без команды'};
 const states={after_release:'После снятия',during:'Во время',preexisting:'До команды',same_instant:'Совпали',
               no_signal:'Нет входа',not_seen:'Нет отклика',unpowered:'Нет питания',wrong_direction:'Обратный фронт'};
 const grounds={local_contrast:'В области выхода',external_contrast:'Влияет на выход',self_contrast:'Различается сама',sole_dependency:'Одна зависимость',
                multiple:'Общая пара',missing:'Нет пары'};
 const key=(mode,i)=>mode+'|'+i;
 const sym=k=>k?schemaInk.swatch(schemaInk.signal(k))+mono(k):'—';
 const open=k=>k?chip(k,'quickCase',k):'';
 const signal=k=>Object.hasOwn(D.logic||{},k)||Object.hasOwn(names,k)?chip(k,'showFn',k):mono(k);
 const band=(a,b)=>a==null?'—':a===b?val(a,4):val(a,4)+' … '+val(b,4);
 const bit=v=>v==null?'—':v?pill('Да','plain'):pill('Нет','bad');
 const time=t=>t==null?'—':num(t,4);
 const arrow=(x,y)=>mono(x)+' → '+mono(y||'—');
 const lead=(x,s)=>x.profiles.map(p=>s(p)).join(' / ');
 const cutoff=c=>c?split('Снятие команды',mono(word(c.condition))+
   table(['Сигнал','Уровень','Фронт'],Object.entries(c.values||{}).map(([k,v])=>tr([mono(k),mono(Number(v)),c.affected?.includes(k)?mono(v?'↑':'↓'):''])))):'';
 const ranges=x=>x?.count?band(x.low,x.high):sub('—');
 const sourceName=t=>t==='computed'?'Модель аппарата':t==='external'?'Задан сценарием':'Источник не разделён';
 const rowspec={
  missed:[['Опыт','Точка, мс','Условие','Было истинно, мс','Прошло, мс','Следующий фронт, мс','Порядок событий'],
       q=>[mono(q.case),val(q.t),mono(word(q.expr)),q.before?mono('['+time(q.before.begin)+' … '+time(q.before.until)+')'):sub('—'),
           val(q.elapsed_after_end),val(q.after?.begin),num(q.additional.length)],
       'На момент проверки условие не выполнено. Соседние интервалы позволяют проверить причину.'],
  strokes:[['Команда','Опыт','Начало, мс','Длительность, мс','Требуется, мс','Импульс','Ход, мс','Связь с моделью'],
    q=>[sym(q.signal),mono(q.case),val(q.start),q.complete?val(q.span_ms):mono('≥ '+time(q.span_ms)),
       q.limit_exclusive_ms==null?sub('—'):mono('> '+time(q.limit_exclusive_ms)),
       q.qualification==null?sub('Открыто'):q.qualification?pill('Выдержан'):pill('Короткий',q.interrupted?'alert':'bad'),
       val(q.motion_ms),q.short_with_motion?pill('Ход до снятия','bad'):
       q.review_repeat?pill('Проверить паузу','alert'):str(sourceName(q.source))],
       'Числа относятся к модели. Короткий импульс сам по себе не исключает движения.'],
  ownership:[['Опыт','Первая команда','Повтор','Отклик','STOP','Запрос без выдачи','Итог'],
    q=>[mono(q.case),mono(q.requests[0]?.command||'—'),num(q.counts.retry||0),num(q.counts.feedback||0),
        num(q.counts.stop||0),q.shadow_claims.length?pill(q.shadow_claims.map(v=>v.signal).join(' · '),'alert'):num(0),modelGrade(q.passed)],
    'Проверен порядок выдачи. Положение привода контролируется отдельно.'],
  deviations:[['Опыт','Момент, мс','Условие','Окно опыта, мс','Отклик','Запас, мс','Расхождение'],
    q=>['<span style="white-space:nowrap">'+mono(q.case)+'</span>',val(q.t),mono(word(q.expr)),uniq(q.anchors.map(a=>'('+time(a.start_exclusive)+' … '+time(a.end_inclusive)+']')).join(' · ')||'—',
        lead(q,p=>bit(p.received)),lead(q,p=>time(p.reserve_ms)),pill('Условие','bad')],
    'Одна строка на несовпавшее условие. Откройте строку для сравнения допусков.'],
  replies:[['Команда','Фронт','Кому','Ответ','Отклики','Задано, мс','Модель, мс','Карточка, мс','Уже был'],
    q=>[sym(q.source),mono(q.command?'↑':'↓'),mono(q.target),q.sink?mono(q.sink)+' '+(q.expected?'↑':'↓'):sub('Нет привязки'),
        num(q.sample_count)+' / '+num(q.observations.length),ranges(q.bands?.external),ranges(q.bands?.computed),val(q.rating_ms),
        num(q.totals.preexisting||0)],
    'Время до смены входа модели. Паспортное время движения и срок из требования могут различаться.'],
  restore:[['Функция','Опыт','Питание','Перерыв, мс','Нужно, мс','Хватает','До SET, мс','Готовность, мс','Сброс у прибора'],
    q=>[sym(q.signal),mono(q.case),mono(q.supply),q.initial?sub('Первый пуск'):val(q.observed_ms),q.initial?'—':val(q.reset_min_ms),q.initial?'—':bit(q.reset_interval_ok),
        val(q.available_ms),val(q.ready_ms),q.actual_reset==null?sub('Нет измерения'):bit(q.actual_reset)],
    'Отсчёт начинается с восстановления питания. Интервал до SET измеряется до следующего перерыва.'],
  lifecycle:[['Функция','Питание','Установка','Сброс','При равных входах','Влияет на','После возврата'],
    q=>[sym(q.signal),mono(q.supply||'—'),mono(clipped(word(q.set),34)),mono(clipped(word(q.reset||'—'),35)),
        pill(grounds[q.reason]||'—',q.unique?'plain':'alert'),mono(q.consequences.join(' · ')||'—'),
        q.power_pending.length?pill(num(q.power_pending.length)+' проверить','alert'):sub('—')],
    'Сравниваются истории с одинаковыми входами. Изменяемость внутреннего бита сама по себе не доказывает его необходимость.'],
  decisions:[['Решение','Основание','Запись','Связанные проверки','Опыты','С допусками','Есть расхождения','Прежние гипотезы'],
    q=>[mono(q.id),mono(q.ref),pill(q.effective?'Подтверждено':q.state==='pending'?'Предложено':'Отклонено',q.effective?'plain':'alert'),
        num(q.formal_probes.length),num(q.scenarios.length),num(q.checked_corners.length),
        q.corner_mismatches.length?pill(num(q.corner_mismatches.length),'bad'):sub(q.checked_corners.length?'0':'—'),num(q.comparisons.length)],
    'Привязка по пункту и согласование решения учитываются отдельно.']
 };
 function board(mode,menu){
   const all=D[stages[mode]]||[],[cols,cells,hint]=rowspec[mode];
   const list=all.map((r,i)=>({r,i})).filter(x=>match(x.r));
   setbar(menu+spacer+inp('Команда, опыт, ID'));
   const total=mode==='deviations'?stats([['Условий',list.length],['Опытов',uniq(list.map(x=>x.r.case)).length],
        ['Режимов расчёта',uniq(list.flatMap(x=>x.r.profiles.map(v=>v.basis))).length]]):
        mode==='strokes'?stats([['Команд',list.length],['Показан ход',list.filter(x=>x.r.motion_ms!=null).length],
          ['Ход при короткой команде',list.filter(x=>x.r.short_with_motion).length],
          ['Проверить паузу',list.filter(x=>x.r.review_repeat).length]]):'';
   return sheet(total+page(list,cols,({r,i})=>tr(cells(r),'timeProof',key(mode,i)),65),hint)
 }
 function detail(k){
   const [mode,ix]=k.split('|');
   if(!Object.hasOwn(stages,mode))return;
   const q=D[stages[mode]]?.[+ix];if(!q)return;
   let h=q.case?div(open(q.case),'row'):'';
   const title=q.case||q.signal||q.id||q.source;
   if(mode==='missed'){
     h+=split('В '+time(q.t)+' мс',mono(word(q.expr))+note('Условие не выполнено.',true)+
       table(['Сигнал','Уровень'],Object.entries(q.observed).map(([k,v])=>tr([mono(k),mono(Number(v))]))));
     if(q.before)h+=split('До проверки, мс',format({'Начало':time(q.before.begin),'Конец, исключая границу':time(q.before.until),
          'До контрольной точки':time(q.elapsed_after_end)}));
     if(q.after)h+=split('После проверки, мс',format({'Начало':time(q.after.begin),'Через':time(q.wait_until_start)}));
     if(q.additional.length)h+=split('Порядок в этом опыте, мс',table(['Опыт','Пуск','Ответ','Разница'],
          q.additional.map(o=>tr([chip(o.id,'named',o.id),val(o.start),val(o.response),val(o.elapsed_ms)]))))+
          note('Порядок проверяется отдельно. Допустимое время не назначено.');
     h+=split('Основания',cites(q.refs))
   }else if(mode==='strokes'){
     h+=chip(q.signal,'showFn',q.signal)+format({'Привод':q.resource,'Узел':q.target,
       'Движение':q.role==='close'?'Включение':'Отключение','Источник':sourceName(q.source),
       'Начало, мс':time(q.start),'Конец, мс':time(q.end),'Длительность, мс':(q.complete?'':'≥ ')+time(q.span_ms),
       'Минимум для импульса, мс':q.limit_exclusive_ms==null?'—':'> '+time(q.limit_exclusive_ms),
       'Ход до окончания импульса':q.short_with_motion?'Да, короткая команда':'—',
       'Расчётная точка, мс':time(q.model_ms),'Предел хода, мс':q.upper_exclusive_ms==null?'—':'< '+time(q.upper_exclusive_ms),
       'Получен ход, мс':time(q.motion_ms),'Пауза между командами, мс':time(q.repeat_gap_ms),'Сброс, мс':time(q.reset_ms),
       'Напряжение модели, В':time(q.service_v),'Номинальное, В':time(q.rated_v)});
     if(q.review_repeat)h+=note('До повторной команды прошло меньше паспортного времени сброса. Проверьте готовность привода.',true);
     if(!q.nominal_applies)h+=note('Номинальные времена требуют отдельной проверки при напряжении модели.',true);
     h+=cutoff(q.cutoff)+split('Основание',div(esc(q.basis),'excerpt'))+note('Измерения на выводах привода отсутствуют.')
   }else if(mode==='ownership'){
     for(const z of q.channels||[]){
       h+=split(z.command,(z.forward.length?div(z.forward.map(signal).join(' → '),'row'):note('Прямой маршрут не установлен.',true))+
           format({'Условие':word(z.conditions),'Исполнение':word(z.response),'Питание':z.supply||'—','Получатель':z.target||'—'}));
       if(z.separate_claim)h+=div('Отдельный признак занятости '+mono(z.claim),'row')
     }
     if(q.segments?.length)h+=split('Владение приводом, мс',table(['Запрос','Выдача','До','Завершение'],q.segments.map(v=>tr([
        mono(v.command)+' '+val(v.start),val(v.issued),val(v.observed_until),str(status[v.released_by]||'Ждёт ответа')]))));
     h+=chip(q.test,'named',q.test)+split('Порядок команд',table(['мс','Событие','Команда','Условие'],
        q.events.map(e=>tr([val(e.t),str(status[e.event]),mono(e.command||'—'),str(why[e.reason]||e.holder||e.contenders?.join(' · ')||'—')]))));
     if(q.faults.length)h+=split('Нарушения',q.faults.map(v=>div(ms(v.t)+' · '+mono(v.command)+' '+str(why[v.event]),'evrow')).join(''));
     if(q.shadow_claims.length)h+=split('Внутренняя заявка',q.shadow_claims.map(v=>div(ms(v.t)+' '+chip(v.signal,'showFn',v.signal),'evrow')).join(''));
     if(q.awaiting_feedback)h+=note('К концу опыта нет подтверждения · '+q.awaiting_feedback,true)
   }else if(mode==='replies'){
     h+=chip(q.source,'showFn',q.source)+' '+mono(q.sink||'—')+format({'Аппарат':q.resource,'Питание контакта':q.supply,
         'Паспорт подтверждён':q.resource?(q.verified_card?'Да':'Нет'):'—','Расчётное время, мс':time(q.rating_ms),
         'Модель аппарата':q.bands?.computed?.count??'—','Заданный отклик':q.bands?.external?.count??'—',
         'Измерение на приводе':'Отсутствует'});
     h+=split('Фронты, мс',table(['Опыт','Команда','Ответ','Δt','Наблюдение'],q.observations.map(v=>tr([
        open(v.case),val(v.start),val(v.receipt),val(v.elapsed_ms),str(states[v.status])+' '+sub(sourceName(v.basis))]))))
   }else if(mode==='deviations'){
     h+=div(arrow(q.source,q.sink),'row')+split('Ожидалось',mono(word(q.expr))+' · '+ms(q.t));
     if(q.anchors.length)h+=split('Окна по сигналам, мс',q.anchors.map(a=>div(mono(a.signal)+' ('+time(a.start_exclusive)+' … '+time(a.end_inclusive)+']','evrow')).join(''));
     h+=q.profiles.map(v=>split(v.basis==='device_only'?'По аппаратам':'С разбросом фронтов',
        format({'Импульс, мс':v.producer_ms,'Ожидание, мс':v.receiver_ms,'Запас, мс':v.reserve_ms,
                'Получено':Object.entries(v.observed).map(([k,b])=>k+' = '+Number(b)).join(' · ')})+
        v.changes.map(e=>div(ms(e.t)+' '+mono(Object.entries(e.delta).map(([n,b])=>n+' '+(b?'↑':'↓')).join(' · ')),'evrow')).join(''))).join('');
     h+=split('Основания опыта',cites(q.scenario_refs))
   }else if(mode==='decisions'){
     h+=chip(q.ref,'basis',q.ref)+div(esc(q.text),'excerpt')+format({'Источник':q.locator,'Редакция':q.edition,'Область':q.scope});
     if(q.same_response?.length)h+=split('Тот же ответ',q.same_response.map(mono).join(' · '));
     if(q.comparisons.length)h+=split('Отдельная проверка прежнего условия',q.comparisons.map(t=>div(
         chip(t.id,'named',t.id)+' '+(t.impossible?pill('Не более '+time(t.gap)+' мс при требовании > '+time(t.strict_minimum)+' мс','bad'):
          t.failed_first.length?mono('Первой была '+t.failed_first.join(' · ')):modelGrade(t.passed)),'evrow')).join(''));
     h+=split('По пункту',q.formal_probes.map(t=>div(chip(t.id,'named',t.id)+' '+modelGrade(t.passed)+(t.explicit?' · привязано':'')+
         (t.cases.some(x=>q.corner_mismatches.includes(x))?' '+pill('Разброс','alert'):''),'evrow')).join(''))
   }else if(mode==='lifecycle'){
     h+=chip(q.signal,'showFn',q.signal)+' '+chip('По событиям','memPath',q.signal)+
       format({'Питание':q.supply,'Установка':word(q.set),'Допуск':q.guard?word(q.guard):null,'Сброс':q.reset?word(q.reset):null,
               'В начале с питанием':q.storage_at_power?.initial?.on??(q.storage_at_power?'0':'—'),
               'В начале без питания':q.storage_at_power?.initial?.off??(q.storage_at_power?'0':'—'),
               'Сценарии':q.episodes,'Пара по требованиям':q.contrast?'Есть':'Нет'});
     if(q.observed_pair){
       const obs=q.observed_pair;
       h+=split('Одинаковые входы модели · '+num(obs.comparing),[obs.first,obs.second].map(v=>div(open(v.case)+' '+
          ms(v.t)+' · '+mono(q.signal+' = '+v.high),'evrow')).join('')+
          (obs.other.length?note('Изменилась и другая память · '+obs.other.join(' · ')):'')+
          (!q.contrast?note('Разница видна в модели. Обязательное различие выходов по требованиям не установлено.',true):''))
     }
     if(q.contrast)h+=split('Различимые истории',[q.contrast.first,q.contrast.second].map(s=>div(open(s.case)+' '+ms(s.t),'evrow')).join('')+
       format({'Память':q.contrast.different.join(', '),'Выходы':q.contrast.outputs.join(', ')}));
     if(q.related?.length)h+=split('Независимые требования к выходам',table(['Выход','Уровни','Пар'],q.related.map(o=>tr([
          chip(o.target,'showFn',o.target),mono(Number(o.first_value)+' → '+Number(o.second_value)),num(o.occurrences)]))))+
          note('На входе указанной функции различался один сохранённый сигнал. Это не доказывает минимальность решения.');
     const samples=[...Object.values(q.examples)];
     if(samples.length)h+=split('Примеры, мс',table(['Опыт','SET','Снят','Удержание','Конец'],samples.map(v=>tr([open(v.case),
         val(v.start),val(v.removed),val(v.held_ms),val(v.end)]))))
     if(q.timer_events?.length){
       h+=split('Ограничения прибора, мс',table(['Опыт','Проверить','Модель','Нужно'],q.timer_events.map(r=>tr([
         open(r.case),str(({ready:'До SET',power_reset:'Пауза питания',rearm:'Повтор'})[r.kind]||r.kind),
         val(r.observed),val(r.minimum)]))))+note(q.timer_events[0].article+' · '+q.timer_events[0].consequence,true)
     }
     const interruptions=q.storage_at_power?.returns||[];
     if(interruptions.length)h+=split('Потеря и возврат питания, мс',table(['Опыт','Пропало','Вернулось','Выход'],interruptions.map(v=>tr([
         open(v.case),val(v.off),val(v.returned_at),mono(Number(v.was_on)+' → '+(v.after==null?'—':Number(v.after)))]))))+
         note('Показаны уровни модели до потери и сразу после восстановления питания. Сброс прибора требует проверки.')
   }else if(mode==='restore'){
     h+=chip(q.signal,'showFn',q.signal)+format({'Прибор':q.article,'Питание':q.initial?'Первый пуск':'Восстановлено','Отключение, мс':q.initial?null:q.off,'Подача, мс':q.restored,
          'Перерыв, мс':q.initial?null:q.observed_ms,'Минимум для сброса, мс':q.initial?null:q.reset_min_ms,'Следующий SET, мс':q.next_set,
          'До следующего SET, мс':q.available_ms,'Готовность через, мс':q.ready_ms,'Факт сброса':'Нет измерения'})
   }
   side(title,h+raw(q,'Наблюдения'))
 }
 return {board,detail,cutoff}
})();
