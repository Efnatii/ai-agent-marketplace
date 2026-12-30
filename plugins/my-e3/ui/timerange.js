/* Source, setting, tested interval and calculated envelope have distinct roles. */
const boundLabels={miss:'Расхождение',unknown:'Нет значения',intermediate:'Между точками',
  other_failure:'Есть отказ в опыте',edge:'Один переход',single:'Одна точка',stable:'Уровень сохранён'};
function boundsBoard(menu){
 const x=D.interval_scope,all=D.sample_intervals;
 const modes=[['all','Все наблюдения'],['edges','Смена уровня'],['tight','Один такт'],['review','Проверить'],
     ['intermediate','Между точками'],['stable','Уровень сохранён'],['single','Одна точка']];
 const select=modes.some(q=>q[0]===opts.boundsFilter)?opts.boundsFilter:'all';
 setbar(menu+combo('boundsFilter',modes,select,'Тип интервала')+spacer+inp('Функция или опыт'));
 const inRow=q=>select==='all'||(select==='edges'?q.low!=null:select==='tight'?q.low!=null&&q.low===q.high:
     select==='review'?['miss','unknown','intermediate','other_failure'].includes(q.status):q.status===select);
 const rank=Object.keys(boundLabels);
 const chosen=all.map((q,i)=>({...q,i})).filter(q=>inRow(q)&&match([q.case,q.signal,names[q.signal]?.title,q.refs]))
    .sort((a,b)=>rank.indexOf(a.status)-rank.indexOf(b.status)||a.i-b.i);
 const number=t=>t==null?sub('—'):val(t);
 return sheet(stats([['Функции с точками',x.anchored+' / '+x.outputs],['Контрольные точки',num(x.points)],['Смены уровня',x.edges],
    ['Один такт',x.one_tick],['Между точками',x.statuses.intermediate||0],['Расхождения',x.violations]])+
   page(chosen,['Опыт','Функция','Уровни','Мин, мс','Макс, мс','Факт, мс','До границы, мс','Проверка'],q=>
     tr([mono(q.case),mono(q.signal),mono(q.levels.join(' → ')),number(q.low),number(q.high),
         q.changes.length>1?chip('Фронтов · '+q.changes.length,'boundDetail',q.i):number(q.instant),number(q.late_ms),
         pill(boundLabels[q.status],q.status==='miss'?'bad':q.status==='edge'?'good':rank.indexOf(q.status)<4?'alert':'plain')],'boundDetail',q.i)),
   'Время от начала опыта. Мин и макс задают окно смены уровня с шагом 1 мс. Строка открывает фронты и входные события.')
}
function boundDetail(i){
 const q=D.sample_intervals[i],a=q.start??q.end;
 const inputs=q.inputs||[];
 const list=[...q.changes.map(([t,level])=>({t,level,input:q.signal,output:true})),...inputs]
    .sort((x,y)=>x.t-y.t||Number(!!x.output)-Number(!!y.output));
 const times=q.start==null?[q.end]:[q.start,q.end];
 let h=linksFor([q.signal])+note(boundLabels[q.status],['miss','other_failure'].includes(q.status))+
   table(['Время, мс','Требуется','Получено'],times.map((t,n)=>tr([val(t),mono(q.levels[n]),
      q.seen[n]==null?sub('—'):pill(q.seen[n],q.levels[n]===q.seen[n]?'good':'bad')])));
 if(q.low!=null)h+=format({'Окно':ms(q.low)+' … '+ms(q.high),'Переход':ms(q.instant),
     'От нижней границы':ms(q.early_ms),'До верхней границы':ms(q.late_ms)});
 if(list.length)h+=split('Изменения в интервале',table(['мс','Сигнал','Уровень'],list.map(r=>
   tr([val(r.t),r.output?pill(r.input,'alert'):mono(r.input),mono(r.level)],'atTime',timeAnchor(q.case,r.input,a,r.t)))));
 if(inputs.length)h+=sub('Приведены входные события той же ветви. Совпадение по времени не устанавливает причину.');
 h+=div(btn('Показать на диаграмме','atTime',timeAnchor(q.case,q.signal,a,q.end),'on'),'evrow');
 side(q.case+' · '+q.signal,h+note(D.interval_scope.scope)+references(q.refs))
}
const fitStatus=t=>({excluded:'Исключено',absent:'Нет интервала',unknown:'Не определено',unsat:'Нет решения',sat:'Возможно'}[t]||'—');
const fitInterval=range=>!range?'—':range[0]>range[1]?'Пусто':range[0]===range[1]?num(range[0])+' мс':num(range[0])+'…'+num(range[1])+' мс';
const fitBracket=range=>'('+num(range[0],4)+'…'+num(range[1],4)+']';
function fitDevices(key){
 const f=D.time_fit[key];
 const names={voltage:'Питание',mode:'Режим',permitted:'Политика'};
 let body=heading(f.source+' → '+f.sink,3)+format({'Получатель':f.receiver,'Верхняя оценка':ms(f.receiver_upper),'Добавка на один фронт':ms(f.additional),
    'Условие модели':f.basis||'Нет записи','Интервал сценариев':fitInterval(f.integer_setting)})+
    table(['Исполнение','Шаг','Минимум, мс','Со сценариями'],f.alternatives.map(v=>tr([
      mono(v.article)+(v.current?' ✓':''),val(v.step,4),v.status==='excluded'?sub(v.excluded.map(q=>names[q]||q).join(', ')):val(v.minimum_ms),
      str(fitStatus(v.sampled_fit))])))+note('Получатель и его выдержка сохранены. Итог проверяется по всем связанным условиям.');
 body+=rows('Основание режима',f.alternatives.filter(q=>!q.excluded.length),q=>div(mono(q.article)+
    ' '+pill(q.explicit?'Режим задан':'Принято по классу',q.explicit?'plain':'alert')+
    '<br>'+sub('С учётом разброса · '+fitStatus(q.including_spread)),'evrow'))+references(f.refs)+note(f.application)+raw(f,'Расчёт для пары');
 side('Подбор уставки',body)
}
function edgeGuard(i){
 const q=D.pulse_guards[i];
 let body=heading(q.signal,3)+chip(q.case,'quickCase',q.case)+format({'Включение в интервале':fitBracket(q.start_interval),
     'Отключение в интервале':fitBracket(q.end_interval),'Длительность в целых мс':fitInterval(q.ticks),
     'Проектная выдержка':ms(q.nominal),'Отмена':q.cancelled?'Да':'Не наблюдалась','Итог сигнала':q.observed?'Оба фронта в заданных интервалах':'Нужна проверка'});
 const expr=a=>a.map(v=>div(mono(word(v)),'formula')).join('');
 body+=split('Включено',expr(q.after_start))+split('Перед снятием',expr(q.before_end))+split('После снятия',expr(q.after_end))+
    note('Одно непрерывное включение. Время в точке проверки описывает опыт. Эквивалентность техническому требованию устанавливается отдельно.')+
    split('Основания сценария',references(q.refs))+raw(q,'Точки исходного опыта');
 side('Проверка перехода',body)
}
function anchorsBoard(switches){
 setbar(switches+spacer+inp('Сигнал или опыт'));
 const list=D.pulse_guards.map((q,i)=>({...q,i})).filter(q=>match(q));
 sheet(page(list,['Функция','Сценарий','Фронт, мс','Спад, мс','Один импульс','Номинал','Оценка'],
     q=>tr([mono(q.signal),mono(q.case),mono(fitBracket(q.start_interval)),mono(fitBracket(q.end_interval)),str(fitInterval(q.ticks)),
           str(ms(q.nominal)),q.cancelled?pill('Отменено'):test(q.aligned,'В интервале','Вне интервала')],'edgeGuard',q.i))+
     note('Круглая скобка исключает момент. Квадратная его включает. Учитываются только однозначно заданные уровни.'),
     'Выберите строку для просмотра исходных выражений и наблюдаемого сигнала.')
}
function pulseBoard(switches){
 const index=Math.min(Number(opts.pulseChoice)||0,D.pulse_outputs.length-1),p=D.pulse_outputs[index];
 const groupList=D.pulse_outputs.length>1?combo('pulseChoice',D.pulse_outputs.map((r,i)=>[i,r.signal]),index,'Команда'):'';
 setbar(switches+groupList+spacer+btn('Функция','centerFn',p.signal));
 const complete=new Set(p.cases);
 const segments=D.command_windows.filter(v=>v.signal===p.signal);
 const title={supply_loss:'Потеря питания',reset:'Отмена',width:'Завершён'};
 const ratio=n=>n==null?'—':ms(n);
 const intro=table(['Команда','Строго больше','Завершено','Отменено','Без вывода','Кратчайший','Нарушений','Наблюдения'],[
  tr([mono(p.signal),mono(ms(p.limit_ms)),val(p.complete),val(p.cancelled),val(p.unknown),mono(ratio(p.shortest_ms)),
     val(p.failed),test(p.passed,'Совпали','Нарушение')])]);
 const out=page(segments,['Сценарий','Фронт, мс','Спад, мс','Длительность','Причина окончания','Критерий'],q=>{
    const ready=q.end!=null&&q.ms!=null&&complete.has(q.case)&&q.kind==='width';
    const state=q.status==='cancelled'?pill('Отдельно','plain'):test(ready?q.ms>p.limit_ms:null,'Дольше порога','Короткий импульс');
    return tr([mono(q.case),val(q.begin),val(q.end),mono(ratio(q.ms)),str(q.status==='open'?'Не завершён':title[q.kind]||'Нет данных'),state],'quickCase',q.case);
 });
 sheet(intro+note((p.binding==='declared'?'Задано функцией':'Унаследовано по назначению')+' · '+p.basis+' · '+p.scope)+out,
       'Выберите эпизод, чтобы проследить команду с начала опыта.');
}
function fitBoard(switches){
 const which=Math.min(Number(opts.fitChoice)||0,D.time_fit.length-1),x=D.time_fit[which],current=x.current;
 const menu=D.time_fit.length>1?combo('fitChoice',D.time_fit.map((x,i)=>[i,x.source+' → '+x.sink]),which,'Тракт'):'';
 setbar(switches+menu+spacer+btn('Исполнения','fitDevices',which));
 const family=D.pulse_guards.map((q,i)=>({...q,i})).filter(q=>q.signal===x.source&&q.aligned!==null);
 const limiting=family.filter(q=>x.tight.includes(q.case));
 const all=(limiting.length?limiting:family).slice(0,6);
 const limit=current.minimum_ms;
 const end=Math.max(1,x.nominal,x.strict_min||0,limit||0,...all.map(q=>q.ticks[1]));
 const max=end*1.08;
 const p=v=>330+645*v/max;
 const n=all.length,h=350+60*n;
 let s=txt(18,30,'СОВМЕСТИМОСТЬ ВЫДЕРЖЕК   /   мс','zone','start')+txt(18,65,x.source+' → '+x.sink,'title','start')+
    txt(457,27,'Удержание','caption','start')+txt(457,63,ms(x.nominal),'title','start')+
    txt(655,27,'Подтверждение','caption','start')+txt(655,63,ms(x.wait_ms),'title','start')+
    txt(885,27,'Номинал и точки испытаний','caption','start')+
    txt(885,63,fitStatus(current.sampled_fit),current.sampled_fit==='unsat'?'title r':'title blue','start');
 s+=ln(18,90,1194,90,'stream pale');
 const step=10**Math.floor(Math.log10(max/5))*([1,2,5,10].find(z=>10**Math.floor(Math.log10(max/5))*z>=max/7)||10);
 for(let t=0;t<=max;t+=step)s+=ln(p(t),140,p(t),h-86,'stream pale')+txt(p(t),126,num(t),'small');
 const band=(y,lo,hi,c)=>rect(p(lo),y-4,Math.max(1,p(hi)-p(lo)),8,c,1);
 const label=(y,name,v,c='tech')=>txt(18,y+5,name,'tech','start')+txt(1186,y+5,v,c,'end');
 if(x.basis)s+=group('fitDevices',label(159,'Условие длительности','> '+ms(x.strict_min),'zone')+
      band(159,x.strict_min,max,'timebar')+dot(p(x.strict_min),159,4,'var(--accent)'),which);
 s+=group('fitDevices',label(210,'Минимум для пары',limit==null?fitStatus(current.status):ms(limit),'blue')+
      (limit!=null?band(210,limit,max,'trialPlus')+dot(p(limit),210,5,'var(--safe)'):''),which,x.sender+' → '+x.receiver);
 all.forEach((q,j)=>{
    const y=265+j*60;
    s+=group('edgeGuard',label(y,clipped(q.case,31),fitInterval(q.ticks))+band(y,q.ticks[0],q.ticks[1],'timebar delay')+
       dot(p(q.ticks[0]),y,4,'var(--violet)')+dot(p(q.ticks[1]),y,4,'var(--violet)'),q.i,q.case)
 });
 const totalY=265+n*60,range=x.integer_setting,clash=current.sampled_fit==='unsat';
 s+=label(totalY,'Общая область опытов',fitInterval(range),clash?'title r':'title');
 if(range&&range[0]<=range[1]){
   s+=band(totalY,range[0],range[1],clash?'trialMinus':'trialPlus')+dot(p(range[0]),totalY,5,clash?'var(--danger)':'var(--safe)');
   if(limit!=null&&range[1]<limit)s+=ln(p(range[1]),totalY,p(limit),totalY,'stream missed')+dot(p(limit),totalY,3,'var(--danger)');
 }
 s+=ln(18,h-56,1194,h-56,'stream pale')+txt(18,h-25,clipped(x.scope,151),'caption','start');
 draw(1210,h,s,'Условная оценка при неизменном получателе   ·   Нажмите строку опыта или откройте исполнения')
}

function coupledBoard(menu){
 const all=D.timer_sets||[];
 const lines=all.flatMap((g,i)=>(g.options?.length?g.options:[{source:g.source,sink:g.sinks?.join(' · ')}]).map(row=>({...row,i})));
 setbar(menu+spacer+inp('Сигнал или прибор'));
 sheet(stats([['Источники',all.length],['Пары исполнений',all.reduce((s,r)=>s+r.checked,0)],
    ['Совместимы со всеми получателями',all.filter(q=>q.compatible).length],
    ['Нет решения',all.filter(q=>q.compatible===false).length],['Недостаточно данных',all.filter(q=>q.compatible==null).length]])+
   page(lines.filter(x=>match(x)),['Цепь','Выдаёт','Принимает','Импульс от, мс','Ожидание до, мс','Вход от, мс','Запас, мс','Совместимость','Выбран'],x=>
    tr([mono(x.source+' → '+x.sink),mono(x.sender||'—'),mono(x.receiver||'—'),val(x.minimum_ms,6),val(x.maximum_ms,6),val(x.trigger_min_ms,6),
        div(val(x.margin_ms,6),x.fits?'curveUp':'curveDown'),test(x.fits),x.chosen?pill('✓','plain'):''],'timerSet',x.i)),
   'Уставки фиксированы. Проверяется один источник сразу для всех получателей. Нажмите на пару для просмотра ограничений.')
}
function timerSetInfo(i){
 const s=D.timer_sets[i];
 let h=heading(s.source,3)+linksFor([s.source,...s.sinks])+format({'Совместимое исполнение':s.compatible==null?'Недостаточно данных':s.compatible?'Есть':'Нет',
  'Подходящих источников':num(s.viable_senders),'Худший запас':ms(s.minimum_ms),'Паспортные режимы':s.documented?'Заданы':'Требуют подтверждения'})+
  note(s.scope);
 if(s.changed?.length)h+=split('Заменены при совместном выборе',table(['Функция','Было','Стало'],s.changed.map(q=>tr([mono(q.signal),mono(q.old),mono(q.new)]))));
 for(const k of [s.source,...s.sinks]){
  h+=split(k,btn('Пуск и пауза','triggerInfo',k)+table(['Аппарат','Режим','Причина'],(D.timer_choices||[]).filter(v=>v.signal===k).map(v=>{
    const bad=Object.keys(v.tests).filter(x=>!v.tests[x]).map(x=>({voltage:'питание',mode:'режим',permitted:'ограничение',precision:'шаг',duration:'длительность'}[x]||x));
    return tr([mono(v.article)+(v.chosen?' ✓':''),v.explicit?'Задан':'По типу',bad.length?str(bad.join(' · ')):v.chosen?'Выбран':'Допущен'])
  })))
 }
 side('Совместный выбор',h+references(s.refs)+raw(s,'Расчёт пары'))
}
function timerStarts(menu){
 const all=D.timer_limits||[];
 setbar(menu+spacer+inp('Сигнал или прибор'));
 const n=all.filter(q=>q.starts).length;
 sheet(stats([['Есть пуск',pctx(n,all.length)],['Повторный пуск',all.filter(q=>q.repeated).length],
     ['Нарушения',all.reduce((s,q)=>s+q.failed,0)],['Без привязки',all.filter(q=>!q.article).length]])+
  page(all.filter(x=>match(x)),['Функция','Исполнение','Пуски','Полные входы','Мин. вход, мс','Нужно, мс','Мин. пауза, мс','Нужно, мс','Результат'],x=>
    tr([mono(x.signal),mono(x.article||'—'),val(x.starts),val(x.complete),val(x.shortest,5),val(x.required,5),val(x.low,5),val(x.rearm,5),
         x.failed?pill('Отклонений '+x.failed,'bad'):!x.starts?pill('Нет пуска'):!x.repeated?pill('Нет повтора','alert'):
         x.status.partial||x.status.uncertain?pill('Частично','alert'):pill('В пределах','good')],'triggerInfo',x.signal)),
   'Учитывается эффективный вход на собранной цепи. Короткий импульс без срабатывания показан отдельно. Нажмите на строку для просмотра событий.')
}
function triggerInfo(k){
 const row=(D.timer_limits||[]).find(q=>q.signal===k);if(!row)return;
 const items=D.timer_inputs.filter(q=>q.signal===k).sort((a,b)=>(b.status==='violation')-(a.status==='violation'));
 const labels={violation:'Короткий',unobserved:'Нет пуска',partial:'Частично',inside:'В пределах',uncertain:'Неопределённо'};
 let h=linksFor([k])+format({'Исполнение':row.article||'Не выбрано','Минимальный вход':ms(row.required),'Минимальная пауза':ms(row.rearm),'Повторных пусков':row.repeated})+
  note('Пауза измеряется от снятия входного сигнала до следующей подачи. Неполный интервал даёт только нижнюю оценку длительности.');
 if(row.first)h+=split('Первое отклонение',format({'Сценарий':row.first.case,'Пуск':ms(row.first.begin),'Длительность':ms(row.first.ms),'Пауза':ms(row.first.low_ms)}));
  h+=table(['Опыт','Вход, мс','Пауза, мс','Наблюдение'],items.map(q=>tr([mono(q.case),str((q.end==null||q.begin===0?'≥ ':'')+num(q.ms,4)),
       q.power_cycle?pill('Питание '+num(q.power_gap,4),'alert'):val(q.low_ms,4),
       pill(labels[q.status]||'—',q.status==='violation'?'bad':'plain')],'atTime',timeAnchor(q.case,k,q.begin,q.end??q.begin))));
 side(k,h+references(row.refs)+raw(items,'Условия и время событий'))
}

const portLabels={power_reset:'Питание',rearm:'Повторный пуск',maintained:'Удержание',ready:'Готовность'};
const timeAnchor=(id,signal,begin,time,channel='')=>JSON.stringify({id,signal,begin,time,channel});
const eventRef=x=>[x.signal,x.case,x.time,x.kind].join('~');
const portAnchor=x=>JSON.stringify({id:x.case,signal:x.signal,time:x.time,begin:x.time-(x.observed||0),channel:x.channel,port:eventRef(x)});
function plotEvent(anchor){
  const c=JSON.parse(anchor);
  if(!c||!Number.isFinite(c.time))return;
  opts.ev=c.id;opts.cursor=c;opts.span='event';hide();jump('trace','local')
}
async function openTrigger(k){
  await dataStage('timer_limits','timer_inputs');
  triggerInfo(k);
}
function timingLinks(t){
 const x=t.result||{},rows=[...(x.failed||[]),...(x.pending||[]),...(x.conforms||[])];
 const visits=rows.map(q=>q.time!=null?
     chip(q.case+'  '+ms(q.time),'atTime',portAnchor({...q,signal:x.output})):
     chip(q.case+'  '+ms(q.at),'atTime',timeAnchor(q.case,x.output,x.aspect==='low'?q.at-q.ms:q.at,x.aspect==='low'?q.at:q.at+q.ms)));
 return split('Моменты в симуляции',visits.join('')+btn('Все пуски','inspectTrigger',x.output))
}
function timerPortBoard(menu){
 const all=D.timer_port_events||[];
 const seen=key=>all.filter(x=>x.kind===key).length;
 setbar(menu+spacer+inp('Сигнал, опыт, прибор'));
 const rows=all.map((x,i)=>({...x,i})).filter(x=>match([x,portLabels[x.kind]])).sort((a,b)=>(b.kind==='maintained')-(a.kind==='maintained')||a.case.localeCompare(b.case)||a.time-b.time);
 sheet(stats([['Функции',uniq(all.map(x=>x.signal)).length],['Удержание',seen('maintained')],['Питание',seen('power_reset')],['Готовность',seen('ready')],['Повторный пуск',seen('rearm')]])+
   page(rows,['Функция','Исполнение','Сценарий','Канал','Момент, мс','Воздействие','Интервал, мс','Предел, мс','Проверка'],x=>
    tr([mono(x.signal),mono(x.article),mono(x.case),str(x.channel),val(x.time,4),str(portLabels[x.kind]||x.kind),val(x.kind==='rearm'?null:x.observed,4),val(x.minimum,4),
      x.kind==='maintained'?pill('Режим расходится','bad'):x.kind==='rearm'?pill('Проверить запрет','alert'):pill('Не подтверждено','alert')],'portEvent',x.i)),
   'Условия для выбранных приборов. Строка открывает момент, проверку и основание. Исходы без измеренного подтверждения остаются открытыми.')
}
function portEventInfo(i){
 const x=D.timer_port_events?.[i];if(!x)return;
 const source=x.profile||{};
 const matches=(M.contracts||[]).filter(t=>t.kind==='timer_input'&&t.output===x.signal&&t.cases.includes(x.case));
 const known=matches.map(q=>chip(q.ref+' · '+q.id,'named',q.id)).join('');
 const times={'Сценарий':x.case,'Момент':ms(x.time),'Канал':x.channel};
 if(x.kind!=='rearm'){
   times['Начало']=ms(x.time-x.observed);
   times['Интервал']=ms(x.observed);
 }
 if(x.minimum!=null)times[source.recovery==='minimum'?'Требуется не менее':'Для гарантии']=ms(x.minimum);
 const sources=uniq([...matches.map(z=>z.ref),...(x.refs||[])]);
 side(x.signal,heading(portLabels[x.kind]||x.kind,3)+note(x.consequence,true)+format(times)+
   chip('Показать '+ms(x.time),'atTime',portAnchor(x))+chip('Все пуски','inspectTrigger',x.signal)+
   split('Исполнение',format({'Прибор':x.article,'Режим':source.function,'Источник данных':source.declared?'Задано в проекте':'Каталог'}))+linksFor([x.signal])+
   (known?split('Связанные проверки',known):'')+split('Основания',references(sources))+raw(x,'Характеристики и источник'))
}
