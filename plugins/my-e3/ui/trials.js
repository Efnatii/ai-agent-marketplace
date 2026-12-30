/* Alternative assemblies. Data only comes from the signed build. */
const trialReason={duplicate:'Совпадение',unrelated:'Не влияет',stalled:'Повтор отказа',budget:'Вне бюджета',
  unknown_target:'Нет исходного отказа',infeasible:'Недостижимо',formal_conflict:'Отказ в логике'};
const trialBlock={criteria:'Не выполнены условия',lost:'Потеря подтверждения',new_failure:'Новый отказ',
  target:'Нет подтверждения исправления',coverage:'Изменился охват испытаний',unobserved:'Нет повторного наблюдения'};
const trialKinds={local:'Проверки функций',qualified:'Функции в модели',chain:'Проверенные участки до выхода',links:'Стыки',both:'Оба уровня',requirements:'Основания',checks:'Записи проверок'};
function installTrials(){
  evidenceNames.study='Варианты';
  titles.study=7;
  sel.study='comparison';
  trialBoard.needs=['study'];
  studioTabs.set('study',trialBoard);
  tabs.splice(1,0,['study','Варианты']);
}
function variantSelector(){
  const choices=M.variants.map(r=>[r.id,r.id==='BASE'?'Основа':r.id+' · '+r.title]);
  const menu=document.createElement('select');
  menu.id='pickTrial';menu.setAttribute('aria-label','Вариант изделия');
  for(const [key,label] of choices)menu.add(new Option(label,key,key===M.variant,key===M.variant));
  menu.disabled=!hosted||choices.length<2;
  menu.title=hosted?'Изменить вариант просмотра':'Автономная выгрузка одной ветви';
  menu.onchange=()=>switchTrial(menu.value);
  $('valid').after(menu);
}
function switchTrial(id){
  const row=M.variants.find(v=>v.id===id);if(!row||!hosted)return;
  const key=location.hash.startsWith('#'+tab+'/')?location.hash.slice(1):tab;
  location.assign('?v='+row.n+'#'+key)
}
function trialBadge(x){
  if(x.id==='BASE')return ['Основа','zone'];
  if(x.state!=='computed')return [trialReason[x.state]||x.state,'caption'];
  if(x.eligible)return ['Для проверки','g'];
  if(x.lost&&Object.keys(x.lost).length)return ['Есть потери','r'];
  if(x.new?.length)return ['Новый отказ','r'];
  if(x.recovered?.length)return ['Частично','warn'];
  return [x.metrics?.passed?'Ограничения':'Расхождение','warn']
}
function computedWork(id){
  const effort=M.processing?.[id];
  if(!effort)return '';
  const rows=Object.entries(effort).map(([kind,v])=>tr([
    str(kind==='rig'?'Стенд':'Сценарии'),num(v.computed),num(v.reused),
    num((v.revalidated||0)+(v.unaffected_clocks||0))]));
  if(!rows.length)return '';
  return split('Расчёт варианта',table(['Опыт','Заново','Повторно','Из них со сверкой'],rows)+
    sub('Сверка охватывает изменённые входы или невостребованные выдержки. Число опытов не определяет готовность.'));
}
function trialDetail(id){
  const data=D.study;
  const row=data.choices.find(x=>x.id===id)||{id:'BASE',metrics:data.base,title:'Исходная редакция'};
  const selectable=row.state==='computed'||id==='BASE';
  const action=hosted&&selectable&&id!==M.variant?btn('Открыть этот вариант','studyOpen',id,'on'):'';
  let h=heading(row.title,3)+action;
  if(row.reason)h+=note(row.reason,true);
  if(row.screen){
    const a=row.screen;
    h+=split('До подбора аппаратов',note(a.scope)+
      table(['Сценариев','Без оценки','Потеряно'],[tr([num(a.checked),num(a.open),num(a.lost)])]));
    for(const r of a.examples){
      h+=split(r.case+' · '+num(r.t)+' мс',mono(r.expr)+
        table(['Сигнал','Было','Стало'],Object.keys(r.after).map(k=>tr([mono(k),num(+r.before[k]),num(+r.after[k])]))));
      if(r.events.length)h+=split('Изменения',table(['мс','Сигнал','Стало'],r.events.map(e=>tr([num(e.t),mono(e.name),num(+e.value)]))));
    }
  }
  if(row.same_as)h+=note('Совпадает с '+row.same_as);
  if(row.fields?.length)h+=split('Изменённые функции',linksFor(row.fields.map(q=>q.split('.').at(-1))));
  if(row.controls)h+=raw(row.controls,'Параметры варианта');
  if(row.blocked_by?.length)h+=note(row.blocked_by.map(q=>trialBlock[q]).join(' · '),true);
  if(row.metrics){
    let z=row.metrics;
    if(z.timing?.length)h+=split('Связанные команды',table(['Связь','Мин, мс','Макс, мс','Отклик и условия'],z.timing.map(q=>
      tr([mono(q.source+' → '+q.sink),val(q.low,4),val(q.high,4),test(q.verified)]))));
    let e=z.experiments;
    if(e)h+=split('Именные условия',format({'Всего записей':e.records,'Снято':e.retired,'Итог по функции':e.derived,'Дополнительные привязки':e.shared,
       'Разные условия':e.distinct,'Из них совпало':e.matched,'Есть расхождение':e.failed,'Не хватает данных':e.open}));
    h+=split('Все записи модели и диагностики',format({'Совпало':z.confirmations,'Расхождения':z.failed,'Открытые вопросы':z.pending,
       'Функции модели':z.qualified,'Стыки':z.links,'Корпуса реле':num(z.bodies),'Известная ширина, мм':num(z.known_mm)}));
  }
  const section=(ids,caption)=>ids?.length?split(caption,ids.map(i=>div(mono(i),'evrow')).join('')):'';
  h+=section(row.recovered,'Подтверждено исправление')+section(row.new,'Новые расхождения')+
    section(row.changed_test,'Сменился набор опытов')+
    section(row.changed_observation,'Изменилось проявление')+section(row.unobserved,'Перестали наблюдаться');
  for(const [set,caption] of [[row.lost,'Потери'],[row.gained,'Новые подтверждения']]){
    if(!set)continue;
    for(const [k,v]of Object.entries(set))h+=split(caption+' · '+trialKinds[k],['local','qualified','both'].includes(k)?linksFor(v):div(mono(v.join(' · ')),'evrow'))
  }
  h+=computedWork(id);
  if(row.stages)h+=note('Совпадают с исходной сборкой '+row.shared+' этапов из '+row.stages+'.');
  if(data.guidance)h+=split('Причина пересмотра',note(data.guidance.action)+references(data.guidance.refs))+retryEvidence(data.guidance);
  side(id,h);
  if(tab==='study'&&['table','skipped'].includes(sel.study)){
    const hash='#study/'+sel.study+'/'+encodeURIComponent(id);
    $('detail').dataset.trial=hash;
    if(location.hash!==hash)try{history.replaceState(null,'',hash)}catch{}
  }
}
function studyTest(key){
  const [branch,index]=key.split('~').map(Number);
  const grid=D.study.observations,id=grid?.ids[index];
  const ref=grid?.series.find(r=>r.n===branch);
  if(!ref||!id)return;
  if(ref.id===M.variant){opts.criterionLink={mode:'tests',key:id};hide();jump('catalogue','tests');return}
  if(hosted)location.assign('?v='+branch+'#catalogue/tests/'+encodeURIComponent(id))
}
function trialMatrix(s,block){
  const grid=s.observations,all=grid.series;
  const view=[all[0],...all.slice(1+block*7,8+block*7)];
  const named=new Map(M.contracts.map(x=>[x.id,x]));
  const rows=grid.ids.map((id,i)=>{
    const item=named.get(id)||{id,title:id};
    const states=all.map(a=>a.result[i]);
    const diff=states.some(x=>x!==states[0]);
    const measured=all.some(x=>x.labels[id]!=null);
    const adverse=states.includes('-');
    const pending=states.includes('?');
    const target=s.target==='contract_results.'+id;
    return {item,i,diff,states,adverse,pending,measured,target}
  });
  const sample=opts.studyFilter||'relevant';
  let visible=rows.filter(x=>match(x.item)&&({relevant:x.diff||x.measured||x.target,delta:x.diff,
      negative:x.adverse,unknown:x.pending,all:true}[sample]));
  visible.sort((a,b)=>Number(b.target)-Number(a.target)||Number(b.diff)-Number(a.diff)||Number(b.adverse)-Number(a.adverse)||a.i-b.i);
  const tag=(q,r)=>{
    const c=q.result[r.i],label=q.labels[r.item.id];
    const icon={'+':'✓','-':'×','?':'?',x:'—'}[c];
    const caption={'+':'Совпало','-':'Расхождение','?':'Нет данных',x:'История'}[c];
    const code={'+':'ok','-':'fail','?':'pending',x:'old'}[c];
    const name=icon+' '+(label||caption);
    return !hosted&&q.id!==M.variant?pill(name,c==='+'?'good':c==='-'?'bad':'plain'):
        btn(name,'studyTest',q.n+'~'+r.i,'study-cell '+code,q.id+' · '+r.item.title+' · '+caption)
  };
  const skipped=s.choices.filter(q=>q.state!=='computed');
  let head=stats([['С изменением',rows.filter(x=>x.diff).length],['С расхождением',rows.filter(x=>x.adverse).length],
      ['Ветвей с расчётом',all.length-1],['До расчёта исключено',skipped.length]]);
  if(skipped.length)head+=div(skipped.slice(0,12).map(q=>chip(q.id+' · '+trialReason[q.state],'studyDetail',q.id)).join(''),'trial-exits');
  const list=page(visible,['Пункт','Проверка',...view.map(r=>r.n?r.id:'Основа')],r=>tr([chip(r.item.ref,'basis',r.item.ref),
    str(r.item.title)+'<br>'+sub(r.item.id),...view.map(q=>tag(q,r))]));
  sheet(head+list,'Выберите ячейку для открытия этой проверки в нужном варианте. Длительность указана для самого короткого измеренного импульса.')
}
function trialSubject(s){
  const check=D.contract_results?.find(x=>'contract_results.'+x.id===s.target);
  return check?[check.ref,check.title||check.id].filter(Boolean).join(' · '):s.target
}
function trialBoard(){
  const s=D.study,control={id:'BASE',metrics:s.base,title:'Исходная редакция'};
  let rows=s.choices,skipped=rows.filter(r=>r.state!=='computed'),all=[control,...rows.filter(r=>r.state==='computed')];
  const mode=sel.study;
  const pageSize=7;
  const paged=['comparison','range','checks'].includes(mode)&&all.length>pageSize+1;
  const pages=Math.max(1,Math.ceil((all.length-1)/pageSize));
  const no=Math.min(pages-1,Math.max(0,Number(opts.studyBlock)||0));
  const ranges=uniq(all.flatMap(r=>(r.metrics.timing||[]).map(t=>t.source+' → '+t.sink)));
  setbar(choices([['comparison','Сравнение'],...(s.observations?.ids?[['checks','По условиям']]:[]),...(ranges.length?[['range','Запас времени']]:[]),['table','Все варианты · '+rows.length],['skipped','Без расчёта · '+skipped.length]])+
      (mode==='checks'?combo('studyFilter',[['relevant','Цель и изменения'],['delta','Изменился итог'],['negative','С расхождением'],['unknown','Нет данных'],['all','Все проверки']],opts.studyFilter||'relevant','Показывать'):'')+
      (mode==='range'&&ranges.length>1?combo('studyPair',ranges.map(r=>[r,r]),opts.studyPair||ranges[0],'Пара команд'):'')+
      spacer+(paged?combo('studyBlock',Array.from({length:pages},(_,i)=>[i,(i*pageSize+1)+'–'+Math.min((i+1)*pageSize,all.length-1)]),no,'Группа вариантов'):
      sub(s.target?clipped(trialSubject(s),45):'Условия приёмки сохранены')));
  const list=[control,...all.slice(1+no*pageSize,1+(no+1)*pageSize)];
  if(mode==='checks'&&s.observations?.ids)return trialMatrix(s,no);
  if(mode==='range'&&ranges.length)return trialRange(list,opts.studyPair||ranges[0]);
  if(mode!=='comparison'){
    const visible=mode==='skipped'?skipped:rows;
    sheet(page(visible,['ID','Вариант','Результат','Записей с расхождением','Стыки','Корпуса','Подробности'],q=>{
      let [name,c]=trialBadge(q);
      return tr([mono(q.id),str(q.title),pill(name,c==='g'?'good':c==='r'?'bad':'plain'),num(q.metrics?.failed),num(q.metrics?.links),num(q.metrics?.bodies),
       str(q.reason||(q.same_as?'Совпадение · '+q.same_as:q.blocked_by?.map(k=>trialBlock[k]).join(' · ')||'Открыть'))],'studyDetail',q.id)
    }),'Нажмите строку, чтобы увидеть основание решения.');return
  }
  const cols=[['Функции','qualified',1],...(s.base.chain!=null?[['До выхода','chain',1]]:[]),['Стыки','links',1],['Расхождения','failed',-1],['Открыто','pending',-1],['Корпуса','bodies',-1]];
  let body=txt(26,30,'СРАВНЕНИЕ     /     '+(M.build??'—'),'zone','start');
  body+=txt(26,57,clipped(trialSubject(s)||'Основной вариант сохранён',59),'tech','start');
  cols.forEach(([label],j)=>body+=txt(480+j*95,58,label,'caption'));
  body+=txt(1085,58,'Решение','caption');
  const bottom=112+(list.length-1)*75;
  if(list.length>1)body+=path('M25 112V'+bottom,'stream');
  for(const [i,row]of list.entries()){
    const y=112+75*i;
    if(list.length>1)body+=ln(25,y,49,y,'stream')+dot(25,y,2.8);
    const [label,c]=trialBadge(row),v=row.metrics;
    let tile=rect(49,y-30,1112,60,'node'+(M.variant===row.id?' chosen':''),1)+
        txt(67,y-6,clipped(row.id,35)+(M.variant===row.id?'   •':' '),'zone','start')+
        txt(67,y+15,clipped(row.title,46),'caption','start')+txt(1085,y+5,label,c);
    for(const [j,[,k,sign]]of cols.entries()){
      const base=s.base[k],value=v[k],dx=base==null||value==null?null:value-base;
      const cls=dx===null||dx===0||!i?'caption':dx*sign>0?'g':'r';
      const x=480+95*j;
      tile+=txt(x,y-(i?3:-5),num(value),'tech');
      if(i)tile+=txt(x,y+16,dx==null?'—':dx===0?'=':(dx>0?'+':'')+num(dx),cls,'middle',12)
    }
    body+=group('studyDetail',tile,row.id,row.title);
  }
  draw(1186,bottom+70,body,'Δ к основе   ·   До выхода — проверены предшествующие звенья   ·   × — записи с расхождением, включая повторные привязки')
}
function trialRange(list,pair){
  const rows=list.map(v=>[v,(v.metrics.timing||[]).find(q=>q.source+' → '+q.sink===pair)]);
  const bounds=rows.flatMap(([,t])=>t?[t.low,t.high].filter(Number.isFinite):[]);
  const low=Math.min(-1,...bounds),high=Math.max(1,...bounds),height=153+rows.length*94;
  const x=t=>360+510*(t-low)/(high-low);
  let s=txt(24,30,'ЗАПАС ВРЕМЕНИ    /    мс','zone','start')+txt(24,68,pair,'title','start')+
     txt(379,31,'Потеря команды','r','start')+txt(865,31,'Запас','g','end')+
     txt(987,69,'Сценарии','caption')+txt(1120,69,'Условия','caption');
  s+=ln(355,78,885,78,'stream pale')+txt(x(0),63,'0','tech')+ln(x(0),78,x(0),height-43,'control');
  for(const [i,[row,t]]of rows.entries()){
    const y=131+i*94;
    let tile=rect(16,y-36,306,72,'node'+(M.variant===row.id?' chosen':''),2)+
       txt(31,y-6,clipped(row.id,25),'zone','start')+txt(31,y+16,clipped(row.title,37),'caption','start');
    if(t&&Number.isFinite(t.low)&&Number.isFinite(t.high)){
      const a=x(t.low),b=x(t.high),clr=g=>g<=0?'var(--danger)':'var(--safe)';
      tile+=ln(350,y,884,y,'stream pale');
      if(t.low<0)tile+=rect(a,y-3,Math.min(b,x(0))-a,6,'trialMinus',0);
      if(t.high>0)tile+=rect(Math.max(a,x(0)),y-3,b-Math.max(a,x(0)),6,'trialPlus',0);
      tile+=dot(a,y,5,clr(t.low))+dot(b,y,5,clr(t.high))+
        txt(a,y-14,num(t.low,4),t.low<=0?'tech r':'tech g')+
        (t.high!==t.low?txt(b,y+25,num(t.high,4),t.high<=0?'tech r':'tech g'):'')+
        txt(987,y+4,num(t.cases),'tech')+txt(1120,y+4,t.verified==null?'Нет опыта':t.verified?'Выполнены':'Нарушены',t.verified==null?'warn':t.verified?'g':'r');
    }else tile+=txt(606,y+4,'Нет сопоставимых данных','caption');
    s+=group('studyDetail',tile,row.id,row.title)
  }
  draw(1198,height,s,'Разброс по двум допущениям   ·   Положительный запас сам по себе не подтверждает выполнение команды')
}
