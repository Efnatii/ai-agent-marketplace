/* A resource can be a limit on another device. Its drawing is resolved by
   role and evidence, never by the first catalogue hit or by the tag prefix. */
const cadResources=(()=>{
 const own=(o,k)=>Object.hasOwn(o,k)?o[k]:undefined;
 const norm=k=>String(k??'').trim().toUpperCase().replace(/\s+/g,' ');
 const unique=a=>[...new Set(a)];
 const kinds={
  drive:['motor','Электропривод'],motor_drive:['motor','Электропривод'],
  fast:['contactor','Быстрый разрыв','CONTACTOR','g755_contactor_no'],
  selector:['selector','Переключатель'],time_unit:['timer','Выдержка'],watchdog:['timer','Ограничитель времени'],
  ac_contact:['coil','Повторитель','RELAY','g756_coil'],cut:['pole','Отключение'],
  button:['button','Кнопка'],case:['panel','Корпус'],shunt:['release','Расцепитель'],
  buffer_bank:['charge','Накопитель'],reserve_source:['acdc','Источник'],source_option:['acdc','Источник'],
  reserve_regulator:['regulated','Регулятор'],breaker_setting:['breaker','Уставка','BREAKER','breaker'],
  residual_switch:['rcd','Дифференциальная защита','', 'g767_q_diff'],
  shunt_option:['release','Расцепитель'],ac_conditioner:['stabilizer','Стабилизация'],
  contact_set:['minimum','Группа контроля'],output_pair:['contactor','Два отключения','CONTACTOR','g755_contactor_no'],
  feedback:['feedback','Обратная связь','AUX_CONTACT'],monitor:['monitor','Контроль'],
  switch_response:['width','Время реакции'],module:['model','Модуль']
 };
 const response={fast:'contactor',main:'contactor',reserve:'contactor',shunt:'release',transfer:'transfer',
                 normal:'pole',cold:'pole',allow:'pole'};
 const controls={phase_order:['phaseCheck','Чередование фаз'],voltage_window:['volt','Напряжение'],
                 frequency_window:['frequency','Частота']};
 const states={closed:'Включён',open:'Отключён',tripped:'Сработала защита',position_I:'Положение I',
               position_II:'Положение II',position_Z:'Положение 0',main_open:'Основной разомкнут',reserve_open:'Резервный разомкнут'};
 const shapes={co:'g755_co',no:'g755_no',nc:'g755_nc'};
 const normal={co:'Переключающий',no:'НО',nc:'НЗ'};
 function sourceChoice(x,data){
   const b=data.battery_selection;
   if(!b?.selected||!b.source_article)return null;
   const o=data.reserve_options?.find(z=>z.chosen);
   const v=x.limits||{},reasons=[];
   const check=(demand,max,unit)=>{if(Number.isFinite(demand)&&Number.isFinite(max)&&demand>max)reasons.push(demand+' > '+max+' '+unit)};
   if(o){
     check(o.ps_a,v.ampacity,'А');check(o.ps_w,v.watts,'Вт');
   }
   const selected=norm(b.source_article)===norm(x.article);
   return {selected,other:b.source_article,reason:selected?'Выбран в расчёте':reasons.length?reasons.join(' · '):'Выбран другой источник · '+b.source_article}
 }
 function spec(x,data,cards,symbols){
   const c=x.category,r=x.require||{},role=r.kind;
   let [mark,caption,kind,preferred]=own(kinds,c)||['gap','Роль не определена'];
   const q={marks:[],status:'',caption,role,duty:r.duty,verified:x.verified===true,group:[],candidates:[],unresolved:false};
   if(c==='monitor')[mark,q.caption]=own(controls,role)||[mark,caption];
   if(c==='switch_response'){
     mark=own(response,role)||mark;
     if(mark==='contactor'){kind='CONTACTOR';preferred='g755_contactor_no'}
     q.status=[['Вкл.',x.limits?.make_ms],['Откл.',x.limits?.open_ms]].filter(([,n])=>Number.isFinite(n)).map(([k,n])=>k+' '+n+' мс').join(' · ');
   }
   if(c==='contact_set'&&role!=='undervoltage')mark='feedback';
   if(c==='feedback'){
     q.caption=own(states,role)||caption;
     const used=(data.input_mechanisms||[]).filter(z=>z.card===x.id);
     q.group=used.flatMap(v=>(v.slots||[]).map(t=>({signal:v.signal,owner:v.owner,form:t.kind,pins:t.pins,index:t.number,inferred:v.inferred})));
     const forms=unique(q.group.map(z=>z.form));
     if(forms.length===1&&own(shapes,forms[0])&&!q.group.some(t=>t.inferred))preferred=shapes[forms[0]];
     q.status=q.group.length?unique(q.group.map(t=>(own(normal,t.form)||'?')+' · '+(t.pins?.join('–')||'?')+(t.inferred?' · расчёт':''))).join(', '):'Группа не назначена'
   }
   const article=norm(x.article);
   const peers=article?cards.filter(p=>norm(p.article)===article&&(!kind||p.kind===kind)&&
      (!x.maker||!p.maker||norm(x.maker)===norm(p.maker))):[];
   q.candidates=peers.map(p=>p.id);
   const available=id=>!!(id&&own(symbols,id)?.draw?.length&&symbols[id].box);
   // Multiple library variants are alternatives, never extra contact groups.
   const links=unique(peers.flatMap(p=>p.related||[]).filter(available));
   if(c==='feedback'&&!preferred&&!q.group.length){
     const groups=peers.filter(p=>p.groups?.length).map(p=>p.groups.map(([common,nc,no])=>
       common&&nc&&no?'co':common&&nc?'nc':common&&no?'no':'?'));
     const values=unique(groups.flat());
     if(values.length===1&&own(shapes,values[0])&&links.includes(shapes[values[0]])){
       preferred=shapes[values[0]];q.status=normal[values[0]]+' · по каталогу'
     }
   }
   if(c==='feedback'&&!preferred)q.unresolved=true;
   if(preferred&&available(preferred)&&links.includes(preferred)){
     q.origin='card';q.glyph=preferred;
     q.candidates=peers.filter(p=>p.related?.includes(preferred)).map(p=>p.id)
   }else if(c==='feedback'&&preferred&&available(preferred)){
     q.glyph=preferred;q.origin='group'
   }else q.origin=mark==='gap'?'missing':'role';
   if(c==='reserve_source'||c==='source_option'){
     q.pick=sourceChoice(x,data);
     if(q.pick)q.status=q.pick.reason
   }
   if(c==='buffer_bank'){
     const options=(data.reserve_options||[]).filter(o=>o.id===x.id);
     if(options.length)q.status=options.some(o=>o.chosen)?'Выбран в расчёте':options.some(o=>o.eligible)?'Допустимый вариант':'Вне пределов'
   }
   q.marks.push(mark);
   if(c==='output_pair')q.marks.push(mark);
   if(c==='switch_response'&&mark!=='width')q.marks.push('width');
   if(c==='residual_switch'&&q.glyph)q.marks.unshift('switch');
   return q
 }
 function describe(x){return spec(x,D,A||[],syms||{})}
 function symbols(x,q){
    const attrs=' data-resource="'+esc(x.id)+'" data-origin="'+q.origin+'" title="'+esc([q.caption,q.duty,x.title].filter(Boolean).join(' · '))+'"';
    return '<span class="resourceGlyph"'+attrs+'>'+q.marks.map((k,i)=>{
      const physical=x.category==='residual_switch'?i===1:x.category==='output_pair'||i===0;
      const isLibrary=q.glyph&&physical;
      const sign=isLibrary?glyphSample(q.glyph,44,34).replace('class="sample"','class="cadMark" data-mark="'+q.glyph+'"'):cadMarks.icon(k);
      return '<span data-path="'+(i+1)+'">'+(sign||cadMarks.icon('gap'))+'</span>'
    }).join('')+'</span>'
 }
 function mark(x,q=describe(x)){
   return '<span class="namedMark">'+symbols(x,q)+mono(x.id)+'</span>'
 }
 function meaning(q){
   return esc([q.caption,q.duty].filter(Boolean).join(' · '))+(q.status?'<br>'+sub(q.status):'')
 }
 function detail(x){
   const q=describe(x);
   const badge={card:'УГО карточки',role:'Знак функции',group:'По группе модели',missing:'Нет знака'};
   return mark(x,q)+'<h3>'+meaning(q)+'</h3>'+format({'Вид':badge[q.origin],'Назначение':q.duty,
     'Исполнение':x.article||'Артикул не задан','Подтверждение':q.verified?'Отмечено в исходных данных':'Проверить исполнение'})+
     (q.unresolved?note('Тип группы не определён. Состояние сигнала не задаёт нормальное положение контакта.',true):'')+
     (q.group.length?table(['Сигнал','Владелец','Группа','Выводы'],q.group.map(t=>tr([mono(t.signal),mono(t.owner),esc((own(normal,t.form)||'?')+' '+t.index),mono(t.pins?.join('–')||'?')]))):'')+
     (q.glyph?chip('УГО · '+q.glyph,'glyph',q.glyph):'')+q.candidates.map(id=>chip(id,'stock',id)).join('')
 }
 return {spec,describe,mark,meaning,detail}
})();
