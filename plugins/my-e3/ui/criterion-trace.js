// The inspector consumes the sealed results. It never evaluates an expression,
// supplies a missing mechanism, or promotes a scenario to hardware acceptance.
function clauseMeasurement(t,x){
 return explainMeasurement(t)||measuredClause(t,x);
}
function measuredClause(t,x) {
 const r=t.result;
 if(!r)return note('Нет наблюдения в выбранной сборке.',true);
 const clean=o=>format(Object.fromEntries(Object.entries(o).filter(([,v])=>v!=null&&v!=='')));
 const expr=(caption,value)=>value?split(caption,div(mono(value),'formula')):'';
 const labels=v=>Array.isArray(v)?v.join(' · '):v;
 const list=(caption,items)=>items?.length?split(caption,items.map(k=>D.logic?.[k]||names?.[k]?chip(k,'showFn',k):mono(k)).join(' ')):'';
 const scan=k=>k&&hasSection('scenarios')?chip(k,'quickCase',k):mono(k||'—');
 const state=s=>Object.keys(s||{}).length?table(['Сигнал','Уровень'],Object.entries(s).map(([k,v])=>
  tr([D.logic?.[k]||names?.[k]?chip(k,'showFn',k):mono(k),v==null?sub('—'):val(Number(v))]))):'';
 const incomplete=(msg='Нет наблюдения')=>note(r.reason||msg,true);
 const groups=g=>g==null?'Нет сведений':typeof g==='number'?g:
  Object.entries(g).map(([key,n])=>({no:'НО',nc:'НЗ',co:'Перекл.'}[key]||key)+' × '+n).join(' · ')||'0';
 const count=v=>Array.isArray(v)?v.length:Object.keys(v||{}).length;
 const detail=(title,z)=>z==null||!count(z)?'':split(title,div(esc((Array.isArray(z)?z:Object.keys(z)).map(item=>typeof item==='string'?item:item?.id||item?.name||item?.signal||item?.input).filter(Boolean).join(' · ')),'evrow'));
 switch(t.kind){
 case 'timer_input':return timerObservation(t);
 case 'priority':{
  const f=r.first,skipped=r.unseen||[];
  return expr('При условии',x.given)+expr('Обязательно',x.must)+
   clean({'Проверено опытов':r.tested,'Не наблюдалось':labels(skipped)})+
   split('Заданные опыты',(x.cases||[]).map(scan).join(' '))+
   (f?split('Первое расхождение',scan(f.case)+' '+str(ms(f.t))+state(f.state)):'');
 }
 case 'loss':{
  const fault={hold:'Зафиксировать прежнее состояние',active:'Удерживать включённым',inactive:'Удерживать отключённым'};
  return clean({'Общее воздействие':x.drive,'Выход':x.output,'Отказ':fault[x.fault||'hold'],'Введён':ms(x.at_ms),
   'Контроль':ms(x.at_check_ms)+(x.until_ms!=null?' … '+ms(x.until_ms):'')})+expr('Требуется после отказа',x.must)+
   (r.missing?note(r.missing,true):'')+
   rows('Что получилось',r.experiments||[],e=>{
    const f=e.observation||{};
    return div(mono(e.owner)+' '+test(e.passed)+
      clean({'Групп':e.groups,'Время':f.t!=null?ms(f.t):null,'Наблюдений':f.observations})+state(f.state),'evrow')
   })+(x.case?split('Исходный опыт',scan(x.case)):'');
 }
 case 'observation':
  return expr('Ожидаемое условие',x.expr)+
   split('Опыт',scan(x.case))+
   clean({'Начало':ms(x.at_ms),'Конец':ms(x.until_ms??x.at_ms),'Наблюдений':r.observations,
    'Отклонение':r.t!=null?ms(r.t):null})+state(r.state)+
   (r.missing||r.complete===false?incomplete('Опыт не покрывает весь заданный интервал.'):'');
 case 'no_passives':return clean({'В силовой модели':r.devices,'Управление':r.control,
  'Соединительных устройств':r.unwanted?.length})+detail('Лишние элементы',r.unwanted);
 case 'capacity':return clean({'Вход':r.signal||x.input,'Сигнал':r.title,'Нужно':groups(r.demand),
  'Доступно':groups(r.available),'Нужно групп':r.groups,'Исполнение':r.mechanism})+
  (r.missing?incomplete('Нет расчёта потребности в группах.'):
  r.fits===false?note('Групп выбранного исполнения недостаточно.',true):
  r.inferred||!r.verified?note('Для подтверждения требуется выбранное исполнение с проверенными выводами.',true):'');
 case 'contacts':
  return clean({'Вход':r.input||x.input,'Требуется':groups(r.expected),'Выбрано':groups(r.actual),
     'Исполнение':r.selected,'Занято групп':r.occupied,'Выводы':r.terminals==null?null:r.terminals?'Указаны':'Не все известны'})+
    (r.reason?note(r.reason,true):'');
 case 'property':{
  const word={sat:'Возможно',unsat:'Исключено',unknown:'Не определено'};
  return clean({'Свойство':r.title||r.id||x.property,'Исходное условие':word[r.feasible],
    'Нарушение':word[r.broken]})+state(r.counterexample)+
    (r.feasible!=='sat'?note('Достижимость исходного условия не подтверждена.',true):'');
 }
 case 'scenario':return clean({'Сценарий':r.title,'Расхождений':r.errors?.length})+
    split('Условия в опыте',scan(r.id||x.case))+
    rows('Первое расхождение',(r.errors||[]).slice(0,1),e=>typeof e==='string'?note(e,true):
     clean({'Момент':e.t!=null?ms(e.t):null,'Условие':e.expr,'Сигнал':e.signal,'Причина':e.reason}));
 case 'area':{
  const role={outside:'Между смежными системами',duplex:'В обе стороны',read:'Вход',send:'Выход',passive:'Транзит',tap:'Транзит с отбором'};
  return clean({'Связь':x.interface,'Кто отвечает':r.owner,'Задано':role[x.direction]||x.direction,'В модели':role[r.direction]||r.direction,
    'Ожидаемый владелец':x.owner})+(!r.confirmed?note('Согласование внешнего стыка не подтверждено.',true):'');
 }
 case 'boundary':
 case 'origin':return clean({'Вход':x.input,'Аппарат':x.resource,'Исполнение':r.article,
    'Основание':r.source||'Не указано'})+(t.passed===true?'':note('Нет подтверждения от источника.',true));
 case 'routes':return table(['Путь','Ветвей','Результат'],(x.paths||Object.keys(r.results||{})).map(k=>
    tr([mono(k),val(r.branches?.[k]),test(r.results?.[k])])));
 case 'window':return expr('Пуск',x.given)+expr('Отклик',x.must)+expr('Отмена',x.unless)+
    clean({'Начало окна':ms(r.after_ms),'Конец окна':ms(r.within_ms),'Событий':r.triggers,'Откликов':r.matched,
     'Отменено':r.cancelled,'Расхождений':r.failed,'Минимум':r.minimum!=null?ms(r.minimum):null,
     'Максимум':r.maximum!=null?ms(r.maximum):null})+
    (r.counterexample?.case?split('Контрпример',scan(r.counterexample.case)):'')+(r.scope?sub(r.scope):'');
 case 'sensor':return clean({'Вход':r.input,'Единица':r.unit,'Ожидается':r.expected,'Порог':r.threshold,
   'Снизу':r.lower,'Сверху':r.upper})+(r.missing?note('Не задано направление срабатывания.',true):'')+
   (r.points?.length?table(['Значение','Нужно','На выходе','Итог'],r.points.map(p=>tr([val(p.value,4),val(+p.expected),
     p.passed==null?sub('Не определено'):val(+p.actual),test(p.passed)]))):'')+(r.scope?sub(r.scope):'');
 case 'audit':
  if(r.method==='explicit_initial')return clean({'Нужно входов':r.required_inputs,'Без исходного уровня':r.implicit?.length})+list('Не определены',r.implicit);
  if(r.method==='independent_expectations')return clean({'Оба уровня':r.both,'Один уровень':r.one,'Нет явного ожидания':r.missing?.length})+list('Без ожидания',r.missing);
  if(r.method==='active_basis')return clean({'Использовано оснований':r.entries,'Ссылок на отменённые основания':count(r.retired_still_used)})+detail('Отменённые',r.retired_still_used);
  if(r.method==='current_revision')return clean({'Изменений':count(r.changes),'Устарело':count(r.stale),
   'Решений в ожидании':count(r.pending_decisions),'Требуют рассмотрения':count(r.pending_impact)})+
   detail('Устарели',r.stale)+detail('Решения',r.pending_decisions)+detail('Зависимые условия',r.pending_impact);
 }
 if(r.missing!=null)return incomplete('Не хватает данных · '+labels(r.missing));
 return r.reason?note(r.reason,true):r.scope?sub(r.scope):'';
}

function orderedTimerChecks(r){
 return [...(r.failed||[]).map(v=>[v,false]),...(r.pending||[]).map(v=>[v,null]),...(r.conforms||[]).map(v=>[v,true])];
}
function restoreMeasurement(key){
 // Only a recorded observation can place a cursor. Neither times nor signal
 // levels are accepted from the URL.
 const cut=key.lastIndexOf('~'),index=key.slice(cut+1);
 if(cut<1||!/^\d{1,6}$/.test(index))return null;
 const row=D.contract_results?.find(t=>t.id===key.slice(0,cut)&&!t.retired&&t.kind==='timer_input');
 if(!row?.result)return null;
 const r=row.result,[v,passed]=orderedTimerChecks(r)[+index]||[];
 if(!v?.case||!r.output)return null;
 const value=v.time!=null?portAnchor({...v,signal:r.output}):v.at!=null&&v.ms!=null?
   timeAnchor(v.case,r.output,r.aspect==='low'?v.at-v.ms:v.at,r.aspect==='low'?v.at:v.at+v.ms):null;
 if(!value)return null;
 const cursor=JSON.parse(value);
 if(!Number.isFinite(cursor.begin)||!Number.isFinite(cursor.time)||cursor.begin>cursor.time)return null;
 return {row,v,passed,cursor:{...cursor,measurement:key}}
}
function measurementCaption(m,changes){
 const {row,v,passed,cursor}=m;
 const kind=row.result.aspect,k=cursor.signal;
 const d=v.ms??v.observed,min=v.minimum;
 const key={high:'Длительность SET',low:'Пауза до SET',power_reset:'Перерыв питания',ready:'Время до пуска',
         maintained:'Удержание',rearm:'Повторный пуск'}[kind]||'Измерение';
 const n=k.length>22?k.slice(0,21)+'…':k;
 const topic=row.ref+' · '+n+' · '+key;
 const grade=passed==null?'warn':passed?'g':'r';
 const state=name=>{
   const samples=(changes[name]||[]).filter(p=>p[0]<=cursor.time);
   return samples.length?+samples.at(-1)[1]:null;
 };
 let msg;
 if(kind==='maintained'){
   const set=state('@SET'),out=state(k);
   msg=(set==null?'Нет данных SET':'SET = '+set)+(out==null?'':'   ·   По формуле '+n+' = '+out)+
       '   ·   Для удержания нужен активный вход';
 }else if(Number.isFinite(min)&&Number.isFinite(d)){
   const delta=d-min;
   msg=ms(d)+'   ·   минимум '+ms(min)+'   ·   Δ '+(delta>0?'+':'')+ms(delta)+(passed==null?'   ·   Требуется подтверждение':'');
 }else msg=v.consequence||'Наблюдение по заданной модели';
 return group('openCriterion',rect(18,62,1238,31,'hotzone')+txt(19,83,topic,'tech','start')+
    txt(466,83,msg.length>92?msg.slice(0,89)+'…':msg,grade,'start'),row.id,v.consequence||row.title)
}
function rememberMeasurement(row){
 const tag=$('fromCheck');
 if(!tag)return;
 tag.hidden=!row;
 tag.dataset.k=row?.id||'';
 tag.textContent=row?'← '+(row.ref||row.id):'';
 tag.title=row?'К проверке · '+(row.title||row.id):'';
}
function timerObservation(t) {
 const r=t.result;
 const name={high:'Непрерывный вход',low:'Пауза перед пуском',maintained:'Удержание после снятия входа',power_reset:'Сброс по питанию',ready:'Готовность после питания',rearm:'Повторный взвод'};
 const list=orderedTimerChecks(r);
 const numeric=['low','high','ready','power_reset'].includes(r.aspect);
 const bar=uniq(list.map(([v])=>v.article).filter(Boolean)).join(', ');
 const reasons=uniq(list.map(([v])=>v.consequence).filter(Boolean));
 let body=split(name[r.aspect]||'Вход аппарата',bar?sub('Исполнение в модели · '+bar):'');
 if(reasons.length&&!(t.passed===false&&r.aspect==='maintained'))body+=reasons.map(k=>note(k,true)).join('');
 if(list.length)body+=table(numeric?['Сценарий','В модели, мс','Мин., мс','Δ, мс']:['Сценарий','Вход','Момент, мс','Итог'],
  list.map(([v,status],index)=>{
   const valMs=v.ms??v.observed,canOpen=v.time!=null||v.at!=null&&v.ms!=null;
   const moment=canOpen&&hasSection('scenarios')?chip(v.case,'clauseTime',t.id+'~'+index):mono(v.case);
   const grade=status===true?'ok':status===false?'bad':'alert';
   const delta=valMs!=null&&v.minimum!=null?valMs-v.minimum:null;
   return tr(numeric?[moment,val(valMs,4),val(v.minimum,4),
     pill((status==null?'? ':status?'✓ ':'× ')+(delta==null?'—':(delta>0?'+':'')+num(delta,4)),grade)]:
     [moment,mono(v.channel||'—'),val(v.time,4),pill(status===false?'Расхождение':status==null?'Нет данных':'Совпало',grade)])
  }));
 if(r.missing?.length)body+=note('Событие не наблюдалось · '+r.missing.join(', '),true);
 if(numeric)body+=sub('Δ = время в модели − минимум. Выберите сценарий, чтобы открыть событие.');
 if(!list.length&&!r.missing?.length)body+=note('Нет наблюдений этого входа.',true);
 if(r.output&&existsTab('schedule')&&hasSection('timer_inputs')){
  const options=(D.timer_screen||[]).filter(x=>x.signal===r.output);
  body+=div(btn('Все пуски','inspectTrigger',r.output)+(options.length?btn('Исполнения · '+options.length,'compareInputs',r.output):''),'evrow');
 }
 return body
}

// Prefer an output identified by the check. A shared requirement is not a
// reason to connect unrelated signals, devices, trials or physical channels.
function clauseSignals(x,t) {
 const ids=uniq([x.output,t.result?.output,...(t.outputs||[])].filter(k=>typeof k==='string'&&Object.hasOwn(D.logic||{},k)));
 if(!ids.length)return '';
 const tags=ids.map(k=>chip(k,'showFn',k)).join(' ');
 if(ids.length>1)return split('Выходы опыта',tags);
 const k=ids[0],q=D.logic[k];
 const head=tags+' '+sub(q.title||'')+(existsTab('flow')?' '+btn('Связи','centerFn',k):'');
 const terms=[['Питание',q.supply],['Допуск',q.required],[q.behavior==='hold'?'Пуск':'Условие',q.expr],
   ['Отмена',q.reset],['Лимит, мс',q.release_ms==null?null:num(q.release_ms,4)]].filter(e=>e[1]!=null&&e[1]!=='');
 const others=(D.contract_results||[]).filter(a=>!a.retired&&a.id!==t.id&&
   (a.result?.output===k||a.outputs?.includes(k))).map(a=>chip(a.ref+' · '+a.id,'openCriterion',a.id));
 return split('Функция',div(head,'evrow')+(terms.length?format(Object.fromEntries(terms)):'')+fnLinks(k))+
   (others.length?'<details><summary>Другие проверки этого выхода · '+others.length+'</summary>'+others.join(' ')+'</details>':'');
}
