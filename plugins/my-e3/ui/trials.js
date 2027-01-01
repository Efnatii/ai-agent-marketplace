/* Alternative assemblies. Data only comes from the signed build. */
const trialReason={duplicate:'Совпадение',unrelated:'Не влияет',stalled:'Повтор отказа',budget:'Вне бюджета',
  unknown_target:'Нет исходного отказа',infeasible:'Недостижимо',formal_conflict:'Отказ в логике'};
const trialBlock={supply_review:'Требуется проверить питание',interface_review:'Требуется подтвердить исполнение выхода',diagnostic_memory:'Проверка памяти без допуска к переносу',criteria:'Не выполнены условия',lost:'Потеря подтверждения',new_failure:'Новый отказ',
  target:'Нет подтверждения исправления',coverage:'Изменился охват испытаний',unobserved:'Нет повторного наблюдения'};
const trialKinds={local:'Проверки функций',qualified:'Функции в модели',chain:'Проверенные участки до выхода',links:'Стыки',both:'Оба уровня',requirements:'Основания',checks:'Записи проверок'};
function installTrials(){
  evidenceNames.study='Варианты';
  titles.study=7;
  sel.study='comparison';
  trialBoard.needs=['study','contract_results'].filter(hasSection);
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
  const key=tab==='study'&&sel.study==='comparison'?'study/comparison/'+encodeURIComponent(id):
     location.hash.startsWith('#'+tab+'/')?location.hash.slice(1):tab;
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
const mechanisms={storage:'Удержание',device:'Исполнение',source:'Питание',contact:'Контакты',time:'Время'};
function principleBoard(index){
  const items=index.choices.filter(q=>q.principle);
  sheet(page(items,['Вариант','Отличия по цели','Узлы','Другая реализация','Отказ снят','Новые отказы','Можно передать','Ограничение'],q=>{
    const f=q.principle,m=q.mechanism,k=m?.causal_candidates?.length;
    return tr([readings.signed('pivot',mono(q.id),q.title),str(f.observations.map(s=>mechanisms[s]).join(', ')||'—'),
      k?num(k):'—',test(f.attempted),test(f.recovered),q.state==='computed'?num(f.remaining):'—',test(f.can_review),
      str(f.reason||(q.blocked_by||[]).map(s=>trialBlock[s]||s).join(' · ')||'—')],'studyDetail',q.id);
  }),index.principles.target+' · Смена состава аппаратов и связей оценивается отдельно от устранения причины.')
}
function retentionBoard(rows){
  const tests=rows.filter(q=>q.screen?.memory);
  sheet(page(tests,['Вариант','Состояние','Сценарии','Переключения','Потери питания','Сбросы','Изменился выход','Потери проверок','Первое отличие у получателя'],q=>{
    const a=q.screen,m=a.memory,e=m.events,p=m.witnesses.find(w=>w.role==='receiver');
    const changed=m.divergent.receiver.length;
    return tr([readings.signed('memory',mono(q.id),q.title),mono(m.replaced.join(' · ')),
      num(a.checked)+' / '+num(a.checked+a.open),num(e.prior_edges||0)+' → '+num(e.candidate_edges||0),
      num(e.supply_loss||0),num(e.cancel_edges||0),changed?pill(String(changed),'bad'):num(0),
      a.lost?pill(String(a.lost),'bad'):num(0),p?mono(p.case+' · '+p.t+' мс · '+p.signals[0]):'—'],'studyDetail',q.id);
  }),'Переключения указаны для исходной модели и для опыта без удержания. Красным выделено число сценариев. Выберите строку для разбора.')
}
function retentionDetail(m){
  const e=m.events,ex={closed_loop:'С обратной связью привода',non_equivalent:'Расхождение сети и логики',
    undefined:'Не задан старт',uncertain:'Пограничное измерение',replay_differs:'Основа не воспроизвелась'};
  let h=split('Без удержания',linksFor(m.replaced)+format({'Моментов сравнения':e.instants||0,
     'Переключения в основе':e.prior_edges||0,'В опыте':e.candidate_edges||0,
     'Переключения при отмене':e.cancel_edges||0,'Потери питания':e.supply_loss||0,
     'Изменилось состояние':m.divergent.state.length,'Изменился получатель':m.divergent.receiver.length}));
  if(Object.keys(m.exclusions).length)h+=split('Вне предварительной оценки',
    format(Object.fromEntries(Object.entries(m.exclusions).map(([k,v])=>[ex[k]||k,v]))));
  const witnesses=m.witnesses.filter(x=>x.role==='receiver');
  for(const w of (witnesses.length?witnesses:m.witnesses).slice(0,3)){
    h+=split(w.case+' · '+num(w.t)+' мс',table(['Сигнал','Основа','Без удержания'],w.signals.map(k=>
       tr([mono(k),num(w.before[k]),num(w.after[k])]))))
  }
  return h+note(m.full_trial?'Аппараты рассчитаны. Эквивалентность требует отдельной проверки.':'Экономия аппаратуры не доказана.');
}
function trialDetail(id){
  const data=D.study;
  const row=data.choices.find(x=>x.id===id)||{id:'BASE',metrics:data.base,title:'Исходная редакция'};
  const selectable=row.state==='computed'||id==='BASE';
  const action=hosted&&selectable&&id!==M.variant?btn('Открыть этот вариант','studyOpen',id,'on'):'';
  let h=heading(row.title,3)+action;
  if(row.reason)h+=note(row.reason,true);
  if(row.principle?.target){
    const p=row.principle;
    h+=split('Изменение решения',mono(p.target)+table(['Сравнили','Отказ снят','К проверке'],
          [tr([test(p.attempted),test(p.recovered),test(p.can_review)])]));
    if(p.reason)h+=note(p.reason,true);
    for(const [type,signals] of Object.entries(row.mechanism?.affected||{})){
      h+=split(mechanisms[type]||type,linksFor(signals.slice(0,25))+(signals.length>25?sub('Всего '+signals.length):''));
    }
  }
  if(row.screen){
    const a=row.screen;
    h+=split('До подбора аппаратов',note(a.scope)+
      table(['Сценариев','Без оценки','Потеряно'],[tr([num(a.checked),num(a.open),num(a.lost)])]));
    if(a.memory)h+=retentionDetail(a.memory);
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
    h+=decisionEvidence.changes(row);
    if(z.timing?.length)h+=split('Связанные команды',table(['Связь','Мин, мс','Макс, мс','Отклик и условия'],z.timing.map(q=>
      tr([mono(q.source+' → '+q.sink),val(q.low,4),val(q.high,4),test(q.verified)]))));
    let e=z.experiments;
    if(e)h+=split('Именные условия',format({'Всего записей':e.records,'Снято':e.retired,'Итог по функции':e.derived,'Дополнительные привязки':e.shared,
       'Разные условия':e.distinct,'Из них совпало':e.matched,'Есть расхождение':e.failed,'Не хватает данных':e.open}));
    h+=split('Все записи модели и диагностики',format({'Совпало':z.confirmations,'Расхождения':z.failed,'Открытые вопросы':z.pending,
       'Функции модели':z.qualified,'Стыки':z.links,[z.records!=null?'Корпуса с катушкой':'Учётные записи']:num(z.bodies),'Известная ширина, мм':num(z.known_mm)}));
  }
  const section=(ids,caption)=>ids?.length?split(caption,ids.map(i=>div(mono(i),'evrow')).join('')):'';
  h+=section(row.recovered,'Подтверждено исправление')+section(row.new,'Новые расхождения')+
    section(row.changed_test,'Сменился набор опытов')+
    section(row.changed_observation,'Изменилось проявление')+section(row.unobserved,'Перестали наблюдаться');
  for(const [set,caption] of [[row.lost,'Потери'],[row.gained,'Новые подтверждения']]){
    if(!set)continue;
    for(const [k,v]of Object.entries(set))h+=split(caption+' · '+trialKinds[k],['local','qualified','both'].includes(k)?linksFor(v):div(mono(v.join(' · ')),'evrow'))
  }
  if(data.guidance)h+=split('Причина пересмотра',note(data.guidance.action)+references(data.guidance.refs))+retryEvidence(data.guidance);
  side(id,h);
  if(tab==='study'&&['table','skipped','retention','principles'].includes(sel.study)){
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
    const changed=states.some(x=>x!==states[0]);
    const observed=all.some(x=>x.labels[id]!==all[0].labels[id]);
    const diff=changed||observed;
    const measured=all.some(x=>x.labels[id]!=null);
    const adverse=states.includes('-');
    const pending=states.includes('?');
    const target=s.target==='contract_results.'+id;
    return {item,i,diff,changed,observed,states,adverse,pending,measured,target}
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
    const noStart=c==='+'&&/нет пуска|пуска нет/i.test(label||'');
    const name=(noStart?'○':icon)+' '+(label||caption);
    if(noStart)return !hosted&&q.id!==M.variant?pill(name,'alert'):
         btn(name,'studyTest',q.n+'~'+r.i,'study-cell pending',q.id+' · Команда не появилась. Длительность не установлена.');
    return !hosted&&q.id!==M.variant?pill(name,c==='+'?'good':c==='-'?'bad':'plain'):
        btn(name,'studyTest',q.n+'~'+r.i,'study-cell '+code,q.id+' · '+r.item.title+' · '+caption)
  };
  const skipped=s.choices.filter(q=>q.state!=='computed');
  let head=stats([['Изменился итог',rows.filter(x=>x.changed).length],['Только наблюдение',rows.filter(x=>!x.changed&&x.observed).length],['С расхождением',rows.filter(x=>x.adverse).length],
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
  if(sel.study==='comparison')return comparisonBoard.show();
  const s=D.study,control={id:'BASE',metrics:s.base,title:'Исходная редакция'};
  let rows=s.choices,skipped=rows.filter(r=>r.state!=='computed'),all=[control,...rows.filter(r=>r.state==='computed')];
  const mode=sel.study;
  const pageSize=7;
  const paged=['comparison','range','checks'].includes(mode)&&all.length>pageSize+1;
  const pages=Math.max(1,Math.ceil((all.length-1)/pageSize));
  const no=Math.min(pages-1,Math.max(0,Number(opts.studyBlock)||0));
  const ranges=uniq(all.flatMap(r=>(r.metrics.timing||[]).map(t=>t.source+' → '+t.sink)));
  setbar(modeBar()+
      (mode==='checks'?combo('studyFilter',[['relevant','Цель и изменения'],['delta','Изменился итог или наблюдение'],['negative','С расхождением'],['unknown','Нет данных'],['all','Все проверки']],opts.studyFilter||'relevant','Показывать'):'')+
      (mode==='range'&&ranges.length>1?combo('studyPair',ranges.map(r=>[r,r]),opts.studyPair||ranges[0],'Пара команд'):'')+
      spacer+(paged?combo('studyBlock',Array.from({length:pages},(_,i)=>[i,(i*pageSize+1)+'–'+Math.min((i+1)*pageSize,all.length-1)]),no,'Группа вариантов'):
      sub(s.target?clipped(trialSubject(s),45):'Условия приёмки сохранены')));
  const list=[control,...all.slice(1+no*pageSize,1+(no+1)*pageSize)];
  if(mode==='principles')return principleBoard(s);
  if(mode==='retention')return retentionBoard(rows);
  if(mode==='physical')return decisionEvidence.variants(all,s);
  if(mode==='checks'&&s.observations?.ids)return trialMatrix(s,no);
  if(mode==='range'&&ranges.length)return trialRange(list,opts.studyPair||ranges[0]);
  if(mode!=='comparison'){
    const visible=mode==='skipped'?skipped:rows;
    sheet(page(visible,['ID','Вариант','Результат','Записей с расхождением','Стыки','Корпуса','Подробности'],q=>{
      let [name,c]=trialBadge(q);
      const icon=q.id==='BASE'?'base':({duplicate:'stack',unrelated:'missingPath',stalled:'rotate',budget:'bounds',unknown_target:'gap',infeasible:'fail',formal_conflict:'formula'})[q.state]||'diff';
      return tr([readings.signed(icon,mono(q.id),name),str(q.title),pill(name,c==='g'?'good':c==='r'?'bad':'plain'),num(q.metrics?.failed),num(q.metrics?.links),num(q.metrics?.bodies),
       str(q.reason||(q.same_as?'Совпадение · '+q.same_as:q.blocked_by?.map(k=>trialBlock[k]).join(' · ')||'Открыть'))],'studyDetail',q.id)
    }),'Нажмите строку, чтобы увидеть основание решения.');return
  }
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
