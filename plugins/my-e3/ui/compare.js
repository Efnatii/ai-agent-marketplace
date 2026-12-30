/* A flat, selectable comparison. Column changes never switch the calculated
 * circuit behind other tabs. Only an explicit link opens another alternative. */
const comparisonBoard=(()=>{
 const {key,rows,scores,names}=variantFacts;
 const state={keys:[],zone:'results',filter:'delta',legacy:'',inspect:null};
 const words={delta:'Изменения',new:'Новые отказы',fixed:'Исправлено',repeat:'Повтор',witness:'Иное проявление',value:'Другое значение',
    lost:'Нет подтверждения',covered:'Получен результат',open:'Нет данных',other:'Вне зачёта',added:'Добавлено',absent:'Отсутствует',
    modified:'Изменено',history:'Смена статуса',retired:'Снято',rename:'Номера аппаратов',same:'Без изменений',all:'Все'};
 const marks={'+':'✓','-':'×','?':'?','x':'–'}, verdict={'+':'Пройдено','-':'Расхождение','?':'Нет данных','x':'Снято'};
 const tabs={results:'Испытания',functions:'Логика',links:'Связи',contacts:'Контакты',apparatus:'Аппараты',
    bodies:'Корпуса',coils:'Катушки',pickups:'Входы повторителей',paths:'Проводники',feeds:'Питание',timing:'Время',operating:'Режимы',limits:'Пределы'};
 const short={new:'Новый отказ',fixed:'Исправлено',witness:'Изменился отказ',repeat:'Повтор',other:'Вне зачёта',
    lost:'Утрачено',covered:'Проверено',absent:'Отсутствует',added:'Добавлено',rename:'Новый номер',value:'Иное значение',history:'Снято'};
 const labels={expr:'Команда',required:'Разрешение',reset:'Сброс',behavior:'Режим',ms:'Время, мс',strategy:'Способ',driver:'Управляет',
   supply:'Питание',start:'Начало',target:'Назначение',source:'Источник',role:'Роль',domain:'Сеть',sink:'Получатель',left:'От',right:'До',
   assigned:'Выводы назначены',capacity:'Доступно',pins:'Выводы',group_no:'Группа',group:'Группа',feeds:'На катушки',kind:'Тип',make:'Замыкание, мс',release:'Отпускание, мс',ma:'Ток, мА',
   mechanical:'Исполнение',branch:'Ветвь',drive:'Управление',owner:'Аппарат',targets:'Цепи',pair:'Переключение',back:'Обратно',
   verified:'Проверено',demonstrated:'Подтверждено',requires_history:'Память',status:'Статус',signal:'Сигнал',output:'Выход',
   id:'Обозначение',article:'Артикул',category:'Вид',mm:'Ширина, мм',rule:'Условие',unit:'Единица',goal:'Требуется',actual:'Получено',passed:'Пройдено',
   min_exclusive_ms:'Строго больше, мс',max_ms:'Не более, мс',case:'Сценарий',pole:'Полюс',device:'Аппарат',label:'Наименование',
   voltage:'Напряжение',nominal:'Номинал, мс',lower:'Мин., мс',upper:'Макс., мс',confirmed:'Подтверждено',mode:'Режим',minimum:'Мин.',maximum:'Макс.',
   violations:'Нарушений',observed:'Наблюдалось',count:'Сценариев',service:'Ветвь',line:'Линия',gate:'Управление',when:'Условие',
   delta:'Запас',area:'Участок',profile:'Профиль',failed:'Расхождений',missing_modes:'Нет режимов',used:'Выборок',base:'Базовый',
   amps:'Номинал, А',poles:'Полюсов',trip:'Уставка',ref:'Критерий',reading:'Измерение',use:'Назначение',title:'Название',witness:'След отказа',
   timed:'Выдержка',invert:'Инверсия',request:'Запрос',trigger:'Срабатывание',supply_unassigned:'Нет питания',candidate:'Исполнение',curve:'Характеристика'};
 let cache='',selected=[],data=[],statsBy=[],visible=[],byZone=new Map(),bands=[];
 function loadZone(z){if(!byZone.has(z))byZone.set(z,rows(selected,z));return byZone.get(z)}
 function read(v){
   const [keys,z,filter,idx,column,...item]=String(v||'').split('~');
   state.legacy=keys.includes('.')?'':keys;
   state.keys=keys.split(',').filter(k=>/^\d+\.\d+$/.test(k));
   state.zone=Object.hasOwn(names,z)?z:'results';
   state.filter=Object.hasOwn(words,filter)?filter:'delta';
   state.inspect=column&&item.length?{column,id:item.join('~')}:null;
   pg=Number.isSafeInteger(+idx)&&+idx>0?+idx:0
 }
 function baseAddress(){return [state.keys.join(','),state.zone,state.filter,...(pg?[pg]:[])].join('~')}
 function address(){return $('detail').dataset.compareZone||baseAddress()}
 function setup(){
   data=M.comparison?.columns||[];
   const own=data.filter(c=>c.live);
   const id=state.legacy||M.variant;
   const specific=own.find(c=>c.variant===id);
   const keys=new Set(data.map(key));
   let wanted=uniq(state.keys.filter(k=>keys.has(k)));
   if(!wanted.length&&data.length){
     const pref=specific&&specific!==own[0]?[own[0],specific]:own.slice(0,3);
     wanted=pref.map(key);
     if(wanted.length===1&&data.length>1)wanted.push(key(data.find(c=>!wanted.includes(key(c)))||data[1]))
   }
   state.keys=wanted;
   state.legacy='';
   const k=wanted.join(',');
   if(k===cache&&selected[0]&&selected[0]===data.find(c=>key(c)===wanted[0]))return;
   cache=k;byZone.clear();
   selected=wanted.map(k=>data.find(c=>key(c)===k));
   statsBy=selected.length?scores(selected,loadZone('results')):[]
 }
 function menu(role,ttl,values,v,style=''){
   return '<select class="cmpSelect '+style+'" aria-label="'+esc(ttl)+'" data-compare="'+esc(role)+'" title="'+esc(ttl)+'">'+
     values.map(([k,l])=>'<option value="'+esc(k)+'"'+(String(k)===String(v)?' selected':'')+'>'+esc(l)+'</option>').join('')+'</select>'
 }
 function control(which,caption,n){
   const line={add:'M4 10h12M10 4v12',remove:'M5 5l10 10M15 5L5 15',ref:'M16 10H4l5-5M4 10l5 5M2 3v14',
     all:'M3 4h14v12H3ZM8 4v12M12 4v12',info:'M4 4h12v12H4zM7 8h6M7 11h6',arrow:'M4 16L16 4M6 4h10v10'}[which];
   return '<button class="cmpTool" '+a('cmp:'+which,n)+' title="'+esc(caption)+'" aria-label="'+esc(caption)+'">'+
     '<svg viewBox="0 0 20 20" aria-hidden="true" height="17" width="17" stroke="currentColor" stroke-width="1.6" fill="none"><path d="'+line+'"/></svg></button>'
 }
 const name=c=>c.variant==='BASE'?'Основа':c.variant;
 const cap=c=>'Сб. '+c.build+' · '+name(c);
 const availability=c=>c.summary.passed&&c.eligible!==false?'':'Есть ограничения';
 function header(c,i){
   const st=statsBy[i],other=st.incompatible;
   let note=other||(!i?'База сравнения':[
      st.fixed?'✓ '+st.fixed+' исправлено':'',st.fresh?'× '+st.fresh+' новых':'',st.changed?'≈ '+st.changed+' иначе':'',
      st.lost?'? '+st.lost+' без итога':'',st.repeat?'Повтор · '+st.repeat:''
   ].filter(Boolean).join(' · ')||'Нет новых отказов');
   return '<div class="cmpHead" data-variant="'+esc(key(c))+'" role="columnheader"><div class="cmpLine">'+
     menu('col-'+i,'Вариант '+(i+1),data.map(q=>[key(q),cap(q)+(q.live?'':' · ред. '+q.revision)]),key(c),'cmpPicker')+
     (i?control('ref','Сделать базой сравнения',i):'')+control('info','Условия и версия расчёта',i)+
     (selected.length>2?control('remove','Убрать из сравнения',i):'')+'</div>'+
     '<span class="cmpCaption" title="'+esc(c.title)+'">'+esc(c.variant==='BASE'?'Исходная схема':c.title)+'</span>'+
     '<span class="cmpVerdict'+(other?' amber':'')+'">'+esc(note)+'</span></div>'
 }
 function filters(list){
   const counts={delta:list.delta.length,...Object.fromEntries(Object.entries(list.byType).map(([k,v])=>[k,v.length])),all:list.all.length};
   if(!Object.hasOwn(counts,state.filter)||(!counts[state.filter]&&state.filter==='delta'&&state.inspect==null))state.filter=counts.other?'other':'all';
   return div(Object.entries(words).filter(([k])=>counts[k]||k==='all').map(([k,v])=>
     '<button class="'+(k===state.filter?'on ':'')+({new:'wrong',fixed:'right',open:'open',lost:'wrong',witness:'open'}[k]||'')+
     '" data-type="'+k+'" aria-pressed="'+(k===state.filter)+'" '+a('cmp:filter',k)+'>'+esc(v)+' · '+num(counts[k])+'</button>').join(''),'gradeBar cmpFilters')
 }
 function metrics(){
   const field=(key,name,sign,read)=>({id:key,name,sign,values:selected.map(read)});
   bands=[field('errors','Расхождения','alarm',(_,i)=>statsBy[i].bad),
    field('pending','Нет данных','gap',(_,i)=>statsBy[i].missing),
    field('qual','Функции в модели','signal',c=>c.summary.qualified),
    field('bodies','Корпуса','panel',c=>c.scopes.bodies?c.summary.bodies:null),
    field('contacts','Группы в цепях','pole',c=>c.summary.physical_groups)];
   if(selected.some(c=>c.scopes.group_usage)){
     bands.push(field('usage','Все группы, включая входы','nets',c=>c.summary.group_total),
       field('pendingPins','Группы без выводов','terminal',c=>c.summary.group_open))
   }
   return bands.map((q,r)=>'<div role="row" class="cmpRow cmpMetric" data-metric="'+q.id+'"><div class="cmpMeta">'+symbol(q.sign)+esc(q.name)+'</div>'+
     q.values.map((v,i)=>{
       const d=i&&v!=null&&q.values[0]!=null?v-q.values[0]:0;
       return '<button class="cmpV cmpNumber" '+a('cmp:metric',r+','+i)+'>'+num(v)+(d?'<span class="'+
       (q.id==='errors'&&!statsBy[i].incompatible?(d>0?'red':'green'):'blue')+'">'+(d>0?'+':'')+num(d)+'</span>':'')+'</button>'
     }).join('')+'</div>').join('')
 }
 function valText(x){
   if(x==null)return '—';
   if(typeof x==='boolean')return x?'Да':'Нет';
   if(Array.isArray(x))return x.map(valText).join(' · ')||'—';
   if(typeof x==='object')return Object.entries(x).map(([k,v])=>(labels[k]||k)+' '+valText(v)).join(' · ')||'—';
   if(typeof x==='number')return num(x,6);
   return String(x)
 }
 function symbol(kind){
   if(!kind)return '<span class="cmpIcon"></span>';
   const path=schemaInk.figure(kind,22,16,.91,'currentColor');
   if(!path)return cadMarks.icon(kind,'','cmpIcon')||'<span class="cmpIcon"></span>';
   return '<svg viewBox="0 0 44 32" class="cmpIcon" aria-hidden="true">'+path+'</svg>'
 }
 function sign(row,q){
   if(!q)return null;
   switch(row.zone){
    case 'results':return q.mode==='pulse'||q.kind==='pulse_order'?'pulse':q.mode==='orders'?'trigger':q.mode==='hold'?'memory':q.status==='?'?'gap':'trial';
    case 'contacts':case 'pickups':return ({no:'open',nc:'closed'})[q.mechanical||q.kind];
    case 'coils':return 'coil';
    case 'functions':return schemaInk.branch(q)||(q.expr?.includes('&')?'and':q.expr?.includes('|')?'or':'formula');
    case 'apparatus':case 'paths':return q.kind;
    case 'feeds':return schemaInk.domain(q.domain);
    case 'links':return 'signal';
    case 'timing':return 'pulse';
    case 'bodies':return 'panel';
    case 'operating':return 'axis';
    case 'limits':return ({'А':'amp','В':'volt','Вт':'watt','мс':'width'})[q.unit]||'monitor'
   }
   return null
 }
 function reading(q){return q.reading==null?verdict[q.status]:valText(q.reading)+(q.unit?' '+q.unit:'')}
 function summary(row,q,s){
   if(!q)return '—';
   const f=s.fields?.find(k=>k!=='items'&&k!=='occupancy');
   if(row.zone==='results')return reading(q);
   if(row.zone==='contacts')return (q.owner||q.drive||'—')+'  '+(q.pins?.length?q.pins.join('–'):'')+'   '+q.left+' → '+q.right;
   if(row.zone==='pickups')return (q.drive||q.owner)+' → '+valText(q.feeds);
   if(row.zone==='functions')return row.field?valText(q[row.field]):valText(q.expr??q.role);
   if(row.zone==='bodies')return num(q.items.length)+' шт.  ·  '+q.items.reduce((p,r)=>p+(r.assigned||0),0)+' занято';
   if(row.zone==='coils')return num(q.items.length)+' шт.  ·  '+uniq(q.items.map(t=>t.supply).filter(Boolean)).join(' / ');
   if(row.zone==='timing')return q.signal?num(q.lower,4)+' … '+num(q.upper,4)+' мс':num(q.minimum,4)+' … '+num(q.maximum,4)+' мс'+(q.violations!=null?' · × '+num(q.violations):'');
   if(row.zone==='operating')return (q.worst?.line||'')+'  '+(q.worst?.pole||'')+' · '+num(q.worst?.delta,4);
   if(row.zone==='limits')return num(q.actual,5)+' '+(q.unit||'')+' · '+(q.passed?'✓':'×');
   if(row.zone==='paths')return q.left+' → '+q.right;
   if(row.zone==='links')return q.demonstrated?'Подтверждено':q.status==='candidate'?'Связь найдена':q.status;
   if(row.zone==='feeds')return [q.supply,q.source,q.back].filter(Boolean).join(' · ')||'—';
   return valText(q[row.field||f]??q.label??q.kind)
 }
 // Preserve the full equation and mark only the changed span of whole tokens.
 function formula(before,value){
   const mark=x=>x?'<mark>'+esc(x)+'</mark>':'';
   if(value==='—'||value===before)return esc(value);
   if(before==='—')return mark(value);
   const tokens=t=>t.match(/[\p{L}\p{N}_.]+|\s+|./gu)||[];
   const l=tokens(before),r=tokens(value);
   let a=0,b=0;
   while(a<Math.min(l.length,r.length)&&l[a]===r[a])a++;
   while(a+b<Math.min(l.length,r.length)&&l[l.length-1-b]===r[r.length-1-b])b++;
   const middle=r.slice(a,r.length-b).join(''),inside=value.indexOf(before);
   if(inside>=0&&before.length>3&&(inside===0||value[inside-1]==='(')&&(inside+before.length===value.length||/^[ )]/.test(value[inside+before.length])))
     return mark(value.slice(0,inside))+esc(before)+mark(value.slice(inside+before.length));
   return esc(r.slice(0,a).join(''))+mark(middle)+esc(b?r.slice(-b).join(''):'')
 }
 function cell(row,i,index){
   const q=row.values[i],s=row.state[i],k=s.type;
   const kind=row.zone==='results';
   const clr=q?.mode==='inhibited'||k==='other'?'amber':q?.status==='-'||k==='lost'?'red':q?.status==='+'?'green':
      q?.status==='?'?'amber':['modified','added','absent'].includes(k)?'blue':'';
   const txt=summary(row,q,s),pict=!q?'':q.mode==='inhibited'?'○':kind?marks[q.status]:k==='added'?'+':k==='absent'?'−':'';
   const tip=[cap(selected[i]),txt,s.why||short[k],q?.mode==='inhibited'?'Импульса не было. Его длительность не установлена.':''].filter(Boolean).join(' · ');
   const detail=s.why?'Вне зачёта':q?.mode==='inhibited'?'Без импульса':short[k]||'';
   const content=row.zone==='functions'?formula(summary(row,row.values[0],row.state[0]),txt):esc(txt);
   return '<button class="cmpV '+clr+'" data-result="'+esc(k)+'" '+a('cmp:detail',index+','+i)+' title="'+esc(tip)+'">'+
     (pict?'<b>'+esc(pict)+'</b>':'')+(row.zone==='contacts'?symbol(sign(row,q)):'')+
     '<span>'+content+'</span>'+meter(row,q)+(detail?'<small>'+esc(detail)+'</small>':'')+'</button>'
 }
 function line(r,i){
   const f=r.state.flatMap(t=>t.fields||[]).filter(k=>!['items','occupancy'].includes(k));
   r.field=f[0];
   const mark=r.ref.ref||'',label=r.label;
   const caption=r.zone==='functions'?r.id+' · '+(labels[r.field]||r.field||label):label;
   const desc=r.zone==='results'&&r.ref.mode==='pulse'&&r.ref.min_exclusive_ms!=null?' > '+num(r.ref.min_exclusive_ms)+' мс':'';
   return '<div class="cmpRow cmpLineItem" role="row" data-zone="'+r.zone+'" data-row="'+esc(r.id)+'"><button class="cmpMeta" title="'+esc(r.id+' · '+label)+
     '" '+a('cmp:detail',i+',0')+'>'+symbol(r.zone==='contacts'?'pole':sign(r,r.ref)||cadMarks.choice('zone',r.zone))+(mark?'<b>'+esc(mark)+'</b>':'')+
     '<span>'+esc(caption)+'</span>'+(desc?'<small>'+esc(desc)+'</small>':'')+'</button>'+selected.map((c,j)=>cell(r,j,i)).join('')+'</div>'
 }
 function skipped(){
   const skipped=(M.comparison.skipped||[]).filter(v=>selected.some(q=>q.build===v.build));
   if(!skipped.length)return '';
   return '<div class="cmpStop">'+skipped.map(q=>{
     const text=cadMarks.icon(q.same_as?'diff':'flags')+'<b>'+esc('Сб. '+q.build+' · '+q.id)+'</b><span>'+esc(trialReason[q.state]||q.state)+'</span><span>'+esc(q.reason||(q.same_as?'Совпадает с '+q.same_as:q.title))+'</span>';
     return q.live&&D.study?.choices.some(v=>v.id===q.id)?'<button '+a('studyDetail',q.id)+'>'+text+'</button>':'<div>'+text+'</div>'
   }).join('')+'</div>'
 }
 function show(){
   if($('detail').dataset.comparison)hide();
   setup();
   if(!selected.length){setbar(modeBar());return sheet(note('Нет рассчитанных вариантов'))}
   const zones=Object.entries(tabs).filter(([k])=>k==='results'||data.some(c=>Object.keys(c[k]||{}).length));
   if(!zones.some(([k])=>state.zone===k))state.zone='results';
   const list=loadZone(state.zone);
   const picks=filters(list);
   const found=(state.filter==='all'?list.all:state.filter==='delta'?list.delta:list.byType[state.filter]||[]).filter(r=>
     !query||match([r.id,r.label,r.values]));
   const per=90,pages=Math.max(1,Math.ceil(found.length/per));
   const requested=state.inspect;state.inspect=null;
   const index=requested?found.findIndex(x=>x.id===requested.id):-1;
   if(index>=0)pg=Math.floor(index/per);
   pg=Math.max(0,Math.min(pg,pages-1));visible=found.slice(pg*per,(pg+1)*per);
   const search=inp('Проверка, сигнал, аппарат или сеть');
   const pageNav=pages>1?'<span class="cmpPage">'+btn('‹','prev','')+mono((pg+1)+' / '+pages)+btn('›','next','')+'</span>':'';
   const add=data.some(c=>!state.keys.includes(key(c)))?control('add','Добавить вариант',''):'';
   const many=data.some(c=>c.live&&!state.keys.includes(key(c)))?control('all','Все варианты текущей сборки',''):'';
   setbar(modeBar()+menu('zone','Раздел сравнения',zones,state.zone)+add+many+pageNav+search);
   const top='<div class="cmpRow cmpTop" role="row"><div class="cmpHead cmpMeta" role="columnheader"><strong>'+esc(names[state.zone])+'</strong>'+
     '<span>'+esc('Сравнение с первым столбцом')+'</span>'+sub(num(found.length)+' из '+num(list.all.length))+'</div>'+selected.map(header).join('')+'</div>';
   const metricsView=state.zone==='results'&&pg===0&&!query?metrics():'';
   const noteOne=selected.length===1?note('Рассчитан один вариант. Для сравнения нужна ещё одна ветвь или сборка.'):'';
   const tableHtml='<div class="cmpScroll"><div class="cmpSheet size'+Math.min(selected.length,3)+'" role="table" aria-label="Сравнение вариантов">'+top+metricsView+
       visible.map(line).join('')+(!visible.length?note('Нет строк по выбранному условию'):'')+'</div></div>';
   const status=selected.length===1?'Один вариант':state.zone==='results'?'Одна строка на условие. Счётчики фильтров могут пересекаться.':'Обозначения и назначения взяты из сборок.';
   sheet('<section class="cmpRoot">'+noteOne+picks+tableHtml+skipped()+'</section>',status);
   const board=document.querySelector('.cmpSheet');
   board.style.setProperty('--cmp-count',selected.length);
   if(requested){
      const col=state.keys.indexOf(requested.column);
      if(index>=0&&col>=0){
        detail(index%per,col);
        document.querySelector('.cmpV[aria-current]')?.scrollIntoView({block:'nearest',inline:'nearest'})
      }else $('status').textContent='Записи или варианта по этой ссылке нет.'
   }
 }
 function choose(el){
   if(el.dataset.compare==='zone'){state.zone=el.value;state.filter='delta';query=''}
   else{
     const i=Number(el.dataset.compare.split('-')[1]),other=state.keys.indexOf(el.value);
     if(other>=0)state.keys[other]=state.keys[i];
     state.keys[i]=el.value
   }
   refresh();return true
 }
 function refresh(){state.inspect=null;hide();pg=0;render()}
 function action(t,k){
   const [i,j]=k.split(',').map(Number);
   if(t==='detail')return detail(i,j);
   if(t==='info')return info(i);
   if(t==='metric')return metric(i,j);
   if(t==='filter')state.filter=k;
   if(t==='ref'&&i>0)[state.keys[0],state.keys[i]]=[state.keys[i],state.keys[0]];
   if(t==='remove'&&state.keys.length>2)state.keys.splice(i,1);
   if(t==='add'){
     const next=data.map(key).find(id=>!state.keys.includes(id));
     if(next)state.keys.push(next)
   }
   if(t==='all')state.keys=data.filter(c=>c.live).map(key);
   if(t==='focus'){state.zone=k;state.filter='delta';query=''}
   refresh()
 }
 function info(i){
   const c=selected[i],v=statsBy[i];
   const origin={'Сборка':c.build,'Редакция':c.revision,'Расчёт':c.engine.slice(0,12),'Реестр':c.register.slice(0,12),
     'Вариант':c.variant,'Задача':c.goal||'—','Ограничения':c.blocked_by?.map(k=>trialBlock[k]||k).join(' · ')||availability(c)||'—'};
   const deltas=i?{'Повтор':v.repeat,'Иное проявление':v.changed,'Исправлено':v.fixed,'Новые отказы':v.fresh,'Утрачено':v.lost,'Вне зачёта':v.incomparable}:{};
   side(cap(c),heading(c.title,3)+links(c)+format(origin)+(v.incompatible?note(v.incompatible+'. Изменения результатов требуют отдельной оценки.',true):'')+
     format({'Расхождения':v.bad,'Нет данных':v.missing,'Проверки с подтверждением':c.summary.confirmations,...deltas}))
 }
 function metric(i,j){
   const m=bands[i],explain={errors:'Расхождения в испытаниях и диагностике. Одна строка на ключ проверки.',
    pending:'Пропущенные измерения и неустановленные результаты.',qual:'Функции, для которых проверена работа в составе модели.',
    bodies:'Корпуса с назначенными группами и катушками. Силовые аппараты показаны отдельно.',
    contacts:'Учитываются аппарат и номер группы в цепях. Два положения перекидного контакта учтены один раз.',
    usage:'К группам в цепях добавлены группы питания входных повторителей.',
    pendingPins:'Хотя бы у одного контакта группы отсутствует полная пара выводов.'};
   const z={contacts:'contacts',bodies:'bodies',qual:'functions'}[m.id]||'results';
   const groupView=['usage','pendingPins'].includes(m.id);
   side(m.name,note(explain[m.id])+table(['Вариант','Значение'],selected.map((c,k)=>tr([esc(cap(c)),num(m.values[k])])))+
    (groupView?btn('Контакты','cmp:focus','contacts')+btn('Входы повторителей','cmp:focus','pickups'):btn(names[z],'cmp:focus',z))+btn('Условия','cmp:info',String(j)))
 }
 function links(c,r,q){
   if(!c.live||!hosted&&c.variant!==M.variant)return '';
   const actions=[];
   function route(name,hash){
     const pre=c.variant===M.variant?'':'?v='+c.n;
     actions.push('<a href="'+esc(pre+'#'+hash)+'">'+esc(name)+' ↗</a>')
   }
   if(r?.zone==='results'&&r.id.startsWith('contract_results.'))route('Испытание','catalogue/tests/'+encodeURIComponent(r.id.slice(17)));
   const signal=r?.zone==='functions'||r?.zone==='feeds'?r.id:r?.zone==='links'?q?.sink:q?.output||q?.signal||q?.targets?.[0]||q?.items?.[0]?.driver;
   if(signal&&Object.hasOwn(c.functions,signal))route('Функция','flow/output/'+encodeURIComponent(signal));
   if(signal&&Object.hasOwn(c.feeds,signal)&&c.frame!=null&&r?.zone!=='results')route('Цепь · кадр '+c.frame,'control/ALL/'+encodeURIComponent(signal+'~'+c.frame));
   if(q?.interval!=null)route('Интервал','schedule/diagram/'+encodeURIComponent(q.interval));
   if(q?.service)route('Ветвь','power/part/'+encodeURIComponent(q.service));
   if(!actions.length&&hosted&&c.variant!==M.variant)actions.push(btn('Открыть вариант','studyOpen',c.variant));
   return actions.length?div(actions.join(''),'cmpLinks'):''
 }
 // All pulse widths in one row use the same time scale. No command is a
 // separate outcome, never a zero-width pulse.
 function meter(r,q){
   if(q?.mode!=='pulse'||q.kind!=='pulse_order'||!Number.isFinite(q.reading))return '';
   const bound=q.min_exclusive_ms;
   const peak=Math.max(1,...r.values.flatMap(v=>[v?.reading,v?.min_exclusive_ms]).filter(Number.isFinite));
   const end=2+80*q.reading/peak;
   const limit=bound==null?'':'<path d="M'+(2+80*bound/peak)+' 1V17" stroke="var(--muted)" stroke-width="1.4" stroke-dasharray="2 1"/>';
   return '<svg width="87" height="18" viewBox="0 0 87 18" class="cmpPulse" aria-hidden="true"><path d="M2 14H85" stroke="var(--ghost)"/>'+
     '<path d="M2 14V4H'+end+'V14" stroke="currentColor" stroke-width="1.8" fill="none"/>'+limit+'</svg>'
 }
 function orderTable(q){
   if(!q.orders?.length)return '';
   const pulse=q.kind==='pulse_order',lines=[];
   for(const t of q.orders){
     const start=mono(t.first||'Вместе'),ok=t.passed==null?'?':t.passed?'✓':'×';
     if(!pulse)lines.push(tr([start,t.t==null?'—':num(t.t),ok]));
     else if(!t.segments?.length)lines.push(tr([start,t.seen===false?'Нет пуска':'—','—',ok]));
     else for(const z of t.segments)lines.push(tr([start,num(z.start)+'–'+num(z.end),num(z.width_ms),z.passed===false?'×':ok]))
   }
   return table(pulse?['Раньше','Команда, мс','Длина, мс','Итог']:['Раньше','Отказ, мс','Итог'],lines)
 }
 function detail(i,j){
   const r=visible[i];if(!r)return;
   const fields=[...new Set(r.state.flatMap(s=>s.fields||[]))];
   const cols=j?[0,j]:selected.map((_,k)=>k);
   const description=r.zone==='results'?r.ref.label:r.ref.title||names[r.zone];
   let out=heading(description,3);
   for(const k of cols){
     const q=r.values[k],c=selected[k],s=r.state[k];
     out+=div(esc(cap(c))+links(c,r,q),'cmpDetailHead');
     if(s.why)out+=note(s.why,true);
     if(!q){out+=sub('Нет записи');continue}
     if(r.zone==='results'){
       out+=div(symbol(sign(r,q))+esc(verdict[q.status])+(q.reading!=null?' · '+esc(reading(q)):'')+
          (s.type==='witness'?' · Изменилось проявление':''),'cmpObservation');
       if(q.mode==='inhibited')out+=note('Команда не появилась. Измерить длительность импульса нельзя.',true);
       out+=orderTable(q);
       const keep=['ref','signal','case','min_exclusive_ms','max_ms'];
       out+=format(Object.fromEntries(keep.filter(t=>q[t]!=null).map(t=>[labels[t]||t,valText(q[t])])));
       if(q.example&&valText(q.example)!=='—')out+=split('Пример',mono(valText(q.example)));
       if(q.failures?.length)out+=split('Расхождения',mono(valText(q.failures)));
       if(q.related?.length)out+=split('Сигналы',mono(valText(q.related)))
     }else if(q.items){
       const coil=r.zone==='coils';
       out+=table(coil?['Катушка','Сеть','Начало','Обратно']:['Аппарат','Артикул','Занято','Всего'],
         q.items.map(x=>tr(coil?[mono(x.id),esc(x.supply),mono(x.start),mono(x.back)]:[mono(x.id),mono(x.article),num(x.assigned),num(x.capacity)])))
     }else{
       const order=Object.keys(q).filter(f=>f!=='title'&&f!=='occupancy').sort((a,b)=>+fields.includes(b)- +fields.includes(a));
       out+='<dl class="cmpProps">'+order.map(f=>'<dt>'+esc(labels[f]||f)+'</dt><dd class="'+(fields.includes(f)?'cmpChanged':'')+'">'+esc(valText(q[f]))+'</dd>').join('')+'</dl>'
     }
   }
   side(r.id,out);
   document.querySelector('.cmpLineItem [data-k="'+i+','+j+'"].cmpV')?.setAttribute('aria-current','true');
   const info=$('detail').dataset;
   const base='#study/comparison/';
   info.compareZone=[state.keys.join(','),state.zone,state.filter,pg,state.keys[j],r.id].join('~');
   info.comparisonReturn=base+encodeURIComponent(baseAddress());
   info.comparison=base+encodeURIComponent(info.compareZone);
   try{history.replaceState(null,'',info.comparison)}catch{}
 }
 return {show,read,address,choose,action}
})();
