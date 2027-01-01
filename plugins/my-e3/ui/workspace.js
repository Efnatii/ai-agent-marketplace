/* Pinned assembly explorer. The very same renderer runs in an offline export. */
const nativeTabs=new Map(tabs.map(([id],i)=>[id,i]));
const studioTabs=new Map();
const hosted=$('model').textContent.trim()==='served';
const requests=new Map();
let cycle=0, readiness=false, rowsByKey={},focusModule='',chosen='',selectedSource='',firstPart='';
const edgeIcon='<svg class="ico" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55"><path d="M2 6h7v12H2zM15 4h7v6h-7zM15 14h7v6h-7zM9 12h3V7h3m-3 5v5h3"/></svg>';
const word=(v)=>String(v??'').replaceAll('|',' ∨ ').replaceAll('&',' ∧ ').replaceAll('~','¬').replace(/\s+/g,' ').trim();
const splitLines=(s,n)=>{let a=[''];for(let t of String(s).split(' ')){let k=a.length-1;if(a[k]&&a[k].length+t.length+1>n){a.push('');k++}a[k]+=(a[k]?' ':'')+t}return a};
function fetchPiece(k){
 const v=new URLSearchParams(location.search).get('v');
 if(v!==null&&/^\d{1,3}$/.test(v)&&!['parts','glyphs','comparison'].includes(k))k='v.'+v+'.'+k;
 if(!requests.has(k)) requests.set(k,fetch('data/'+encodeURIComponent(k),{cache:'no-store'}).then(r=>{
    if(!r.ok)throw Error('Данные не получены. Откройте новую ссылку MY E3.');return r.json()
 }).catch(e=>{requests.delete(k);throw e}));
 return requests.get(k)
}
let projectedWires;
async function dataStage(...keys){
 const pending=keys.filter(k=>M.stages.includes(k)&&D[k]===undefined);
 if(pending.length)await Promise.all(pending.map(async k=>D[k]=await fetchPiece('stage.'+k)));
 if(D.wire_contacts&&D.wire_contacts!==projectedWires&&M.historic_release){
   D.wire_contacts=D.wire_contacts.map(w=>M.historic_release[w.owner]===w.drive&&w.mechanical==null?
      {...w,released_input:true,projected:true,mechanical:w.kind==='nc'?'no':'nc'}:w);
   projectedWires=D.wire_contacts
 }
}
function verdict(){
 if(M.operating){
   const key=M.operating.criterion;
   return btn(key+' · Номинал','jump','rated|ratedSelection','pill info',M.scope_source.criterion.text)+
    btn(!M.current?'Архив':M.cold_read===false?'Проверить чтение':M.summary.passed?'Есть ограничения':'Открытые вопросы',
       'tab','findings','pill alert')
 }
 const status=M.draft?'Черновик':M.cold_read===false?'Проверить чтение':!M.current?'Архив':M.summary.release?.decision==='failed'||!M.summary.passed?'Есть расхождения':M.summary.release?.decision==='open'?'Есть ограничения':'Проверки модели';
 return btn(status,'tab','findings','pill '+(status==='Есть расхождения'?'bad':'alert'))
}
function linkTable(q){
 return rows('Прямые проверки',Object.values(q?.checks||{}),x=>div(mono(x.case)+' · '+num(x.t)+' мс '+chip('↦ '+x.value,'quickCase',x.case)+div(mono(x.check),'cond'),'evrow'))
}
const problemLabels={timer_mode:'Не подтверждён режим реле времени',local:'Локальная проверка',basis:'Изменено основание',failed:'Расхождение',no_direct_check:'Нет проверки выхода',single_state:'Проверен один уровень',no_edge:'Нет смены уровня',interface:'Проверить стык',state_cell:'Не проверена ячейка',timing:'Неизвестна выдержка',delivery:'Нет команды получателю',external:'Проверить внешнюю связь',logical_only:'Задана только формула',physical_path:'Проверить путь питания',terminals_unknown:'Группы аппарата не подтверждены',input_capacity:'Проверить входные контакты',findings:'Есть замечание',evidence:'Уточнить условия исполнения'};
function showFunction(k){
 const r=rowsByKey[k],q=D.logic?.[k]||names[k];if(!q)return;
 let detail=(hasSection('signal_routes')?chip('Путь сигнала','signalPath',k):'')+
     split('Условие',div(mono(q.expr||q.title),'formula'));
 if(q.required)detail+=split('Разрешение',div(mono(q.required),'formula'));
 if(q.reset)detail+=split('Отмена',div(mono(q.reset),'formula'));
 if(q.supply)detail+=format({'Питание':q.supply});
 if(q.evidence)detail+=note(q.evidence,true);
  if(r?.counterexamples?.length)detail+=rows('Отклонения на этом выходе',r.counterexamples,
   x=>div(chip(x.ref,'openCriterion',x.id)+' '+esc(x.title),'evrow'));
 if(r?.chain)detail+=lineageLinks(r);
 if(r?.calculated!=null){
   detail+=format({'Проверки модели':r.calculated?'Совпали':'Открыты','Актуальные основания':r.current_refs.length+' / '+r.refs.length,
    'Исполнение':r.execution_open?.length?'Проверить '+r.execution_open.length:'Нет замечаний модели'});
   if(r.stale_refs?.length)detail+=split('Пересмотреть',r.stale_refs.map(n=>chip(n,'basis',n)).join(''));
   if(r.context_refs?.length)detail+=split('Общее упоминание',r.context_refs.map(n=>chip(n,'basis',n)).join(''));
 }
 const receipts=(M.witnesses||[]).filter(v=>v.signal===k);
 if(receipts.length)detail+=rows('Испытания владельца',receipts,v=>div(mono(v.evidence)+' '+sub('Сб. '+v.build+' · '+(v.design_matches?'тот же состав':'прежний состав'))+
     div(esc(({observed:'Наблюдалось',disproved:'Расхождение',inconclusive:'Недостаточно данных'})[v.outcome])+' · '+esc(v.note),'cond'),'evrow'));
 if(r?.demanded)detail+=format({'Требуемые уровни':r.demanded.join(' и ')||'Не установлены'});
 if(r?.requires_history)detail+=btn('Почему нужна история','historyProof',k);
 if(r?.implicit_initial?.length)detail+=note('Недостающие начальные условия · '+r.implicit_initial.join(', '),true);
 if(r)detail+=linkTable(r)+rows('Что проверить',uniq([...r.reasons,...r.execution_open]),n=>div(esc(problemLabels[n]||n),'evrow'));
 const ref=(q.refs||[]).map(x=>chip(x,'basis',x)).join('');
 const actions=D.logic?.[k]?(existsTab('flow')?btn('Связи','centerFn',k):'')+fnLinks(k):'';
 side(k,div(esc(q.title||r?.title||k),'objectName')+(actions?div(actions,'actionLinks'):'')+detail+split('Основания',ref)+raw(q,'Исходная запись'));
 if(tab==='progress'&&['all','gaps'].includes(sel.progress)){
  const hit=$s('#work tr[data-a=showFn]').find(n=>n.dataset.k===k);
  if(!hit)return;
  const dest='#progress/'+sel.progress+'/'+encodeURIComponent(k);
  $('detail').dataset.functionAddress=dest;
  hit.setAttribute('aria-current','true');hit.scrollIntoView({block:'nearest',inline:'nearest'});
  try{history.replaceState(null,'',dest)}catch{}
 }
}
function workspaceAction(t,k){
 if(checkpointBoard.action(t,k)||reviewWindow.action(t,k))return true;
 if(t==='boundDetail'){boundDetail(+k);return true}
 if(t==='feedMatrix'){opts.feedSignal=k;hide();jump('availability','feeds');return true}
 if(t==='feedRow'){feedDetail(+k);return true}
 if(t==='feedFrame'){
   const p=D.feed_options[+k];opts.signal=p.signal;opts.seq=p.first.frame;
   hide();jump('control','SET');return true
 }
 if(t==='borderPair'){borderPair(+k);return true}
 if(t==='withdrawalStep'){const [row,n]=k.split('~').map(Number);borderPair(row,n);return true}
 if(t==='withdrawalInfo'){withdrawalInfo();return true}
 if(t==='embeddedSignal'){opts.embeddedSignal=k;hide();jump('progress','terms');return true}
 if(t==='embeddedDetail'){embeddedDetail(+k);return true}
 if(t==='atProbe'){opts.probeCase=k;hide();jump('progress','response');return true}
 if(t==='chainDetail'){showDependencies(k);return true}
 if(t==='responsePoint'){responsePoint(k);return true}
 if(evidenceAction(t,k))return true;
 if(t==='showFn'){showFunction(k);return true}
 if(t==='centerFn'&&D.logic?.[k]){chosen=opts.center=k;hide();jump('flow');return true}
 if(t==='basis'||t==='source'){openBasis(k);return true}
 if(t==='quickCase'){openCase(k).catch(fault);return true}
 if(t==='openRisk'){openRisk(+k).catch(fault);return true}
 if(t==='openPoint'){openPoint(k);return true}
 return false
}
async function openRisk(i){
 const mark=cycle,q=D.findings[i];if(!q)return;
 await dataStage('retry_options','electrical_observations');
 if(mark!==cycle)return;
 if(tab==='findings'&&!document.querySelector('#work tr[data-a="openRisk"][data-k="'+i+'"]')){
   opts.issueLink=q.id;query='';sel.findings=isAdverse(q)?'failed':'all';hide();return render()
 }
 side(q.label,format({'Случаев':q.count,...(q.unknown_rows&&isAdverse(q)?{'Отдельно без данных':q.unknown_rows}:{})})+riskLinks(q)+pointLinks(q)+retryDetail(q)+
   rows('Функции',q.signals,x=>chip(x,D.logic?.[x]?'centerFn':'showFn',x))+
   rows('Основания',q.refs.slice(0,60),x=>chip(x,'basis',x))+raw(q,'Данные'));
 if(tab!=='findings')return;
 const hash='#findings/'+sel.findings+'/'+encodeURIComponent(q.id);
 $('detail').dataset.issue=hash;
 if(location.hash!==hash)try{history.replaceState(null,'',hash)}catch{}
 const row=document.querySelector('#work tr[data-a="openRisk"][data-k="'+i+'"]');
 if(row){row.setAttribute('aria-current','true');row.scrollIntoView({block:'center',inline:'nearest'})}
}
async function openCase(k){
 await dataStage('scenarios');
 let ev=D.scenarios?.find(x=>x.id===k);if(!ev)return;
 side(k,heading(ev.title,3)+table(['мс','Условие','Итог'],ev.checks.map(z=>tr([num(z.t),mono(z.expr),test(z.passed)])))+raw(ev,'События'))
}
async function workspace(){
 M=await(hosted?fetchPiece('model'):unpack('model'));
 D=M.data;
 if(hosted)Object.assign(D,await fetchPiece('core'));
 const exists=(...keys)=>keys.every(k=>M.stages.includes(k));
 const logic=Object.keys(D.logic||{});
 reduced=!(exists('bench','circuits','frames','function_map','sized_summary','coverage','cell_plan','sized_alternatives')&&D.function_map?.length);
 const allow=['power','trace','decision','sources','alarms'];
 if(logic.length)allow.push('logic');
 if(exists('circuits','frames','frame_signals','wire_contacts','bodies','coils'))allow.push('control');
 if(exists('frames','frame_signals'))allow.push('state');
 if(exists('allocation','bodies','coil_power','observed_power','wire_contacts','coils'))allow.push('parts');
 if(reduced)tabs.splice(0,tabs.length,...tabs.filter(([k])=>allow.includes(k)&&(!M.draft||k==='sources')&&(k!=='power'||D.network?.devices?.length)));
 if(reduced&&!D.network?.arcs?.length&&!exists('ac_plan'))sel.power='part';
 if(!exists('bench'))sel.trace='local';
 names={...D.logic,...D.signals};src=dict([...M.records,...M.criteria]);
 rowsByKey=dict(D.functions,'signal');fn=dict(D.function_map,'signal');
 DUTY=dict(M.modules.flatMap(x=>x.duties||[]));extra=M.modules.flatMap(m=>m.resources||[]);
 for(const port of D.network.ports||[]){
   const d=DUTY[port.service];
   if(d?.phase==='AUTO'&&port.phase&&port.phase!=='AUTO')
     DUTY[port.service]={...d,phase:port.phase,policy:'AUTO'};
 }
 devices=dict(D.network.devices);events={};A=[];G=[];syms=M.stencils||{};
 if(logic.length){
   flowView.needs=['circuits'];
   studioTabs.set('flow',flowView);
   tabs.unshift(['flow','Действие']);
   chosen=D.timing_couplings?.find(x=>x.status!=='positive')?.source||D.functions?.find(q=>q.critical)?.signal||logic[0];
 }
 risksView.needs=['retry_options','electrical_observations'];
 sel.findings=D.findings?.some(isAdverse)?'failed':'all';
 studioTabs.set('findings',risksView);
 tabs.splice(logic.length?1:0,0,['findings','Проверки']);
 installEvidence();
 if(exists('study')||M.can_compare)installTrials();
 if(!M.draft&&D.function_map?.length&&existsTab('control')&&exists('wire_contacts','frames','frame_signals')){
   const preferred=['control','power','flow','branch','state','trace','schedule','catalogue','progress'];
   const priority=x=>preferred.includes(x)?preferred.indexOf(x):preferred.length;
   tabs.sort((a,b)=>priority(a[0])-priority(b[0]));
   tabs.find(q=>q[0]==='control')[1]='Схема';
   if(existsTab('flow'))tabs.find(q=>q[0]==='flow')[1]='Связи';
   sel.control='ALL'
 }
 Object.assign(problemLabels,{initial_assumption:'Уточнить начальные условия',ambiguous_expectation:'Не выделены оба обязательных уровня',
   timer_mode:'Уточнить паспортное исполнение реле времени'});
 tab=M.operating&&existsTab('rated')?'rated':tabs[0][0];
 const r=M.view_rules||{};
 if(r.signal&&Object.hasOwn(M.branch_keys||{},r.signal))chosen=r.signal;
 if(r.control)sel.control=r.control;
 if(r.power_start)sel.power=r.power_start;
 if(exists('sample_intervals')&&M.view_sizes.sample_intervals)sel.schedule='diagram';
 opts={center:chosen,duty:r.duty||r.first?.[0]||dutyList()[0]?.id,start:0,startK:0};
}
function indexParts(){
 syms={...M.stencils,...dict(G)};contacts=dict(D.wire_contacts);bodies=dict(D.bodies);coil=dict(D.coils);sign=dict(D.input_map,'signal');circuit=dict(D.circuits,'signal');events=dict([...(D.bench||[]),...(D.scenarios||[])]);mem=dict(D.cell_plan,'signal');
}
async function materials(view){
 const load=[...legacySections(view)];
 if(view==='control')load.push('instrument_channels','drive_models','embedded','inline_terms');
 if(view==='parts')load.push('input_mechanisms','battery_selection','reserve_options','network');
 const asset=k=>hosted?fetchPiece(k):unpack(k);
 await Promise.all([dataStage(...load),
   ...(!readiness&&view==='parts'?[asset('glyphs').then(v=>{G=v;readiness=true})]:[]),
   ...(view==='parts'&&!A.length?[asset('parts').then(v=>A=v)]:[])]);
 indexParts();
 if(reduced&&D.frames?.length){
   for(const k of Object.keys(D.logic||{})){
     if(!fn[k])fn[k]={...D.logic[k],module:rowsByKey[k]?.module};
   }
 }
 if(D.circuits?.length){
   const initial=circuit[chosen]?chosen:D.circuits?.[0]?.signal;
   opts.signal??=initial;opts.tree??=initial;opts.ev??=D.bench?.[0]?.id;opts.seq??=fn[initial]?.witness?.on?.frame||D.frames?.[0]?.seq;
   opts.family??=D.sized_summary?.find(t=>t.base)?.family
 }
}
function flowView(){
 chosen=opts.center;
 const q=D.logic[chosen],r=rowsByKey[chosen],edges=D.dependencies||[];
 const incoming=r?.inputs||edges.filter(e=>e[1]===chosen).map(e=>e[0]);
 const outgoing=r?.outputs||edges.filter(e=>e[0]===chosen).map(e=>e[1]);
 const own=M.modules.find(m=>m.id===r?.module||m.logic?.[chosen]);
 const targets=uniq([...outgoing,...(q.target?[q.target]:[])]);
 const head=Object.entries(D.logic).map(([n,v])=>[n,n+' · '+v.title]);
 setbar(combo('center',head,chosen,'Функция')+crossLinks(chosen)+
   cadButton('Основания · '+q.refs.length,'showFn',chosen,'catalogue')+spacer+sub(own?.title||''));
 logicField(chosen,q,r,incoming,targets);
}
const retryLabels={logic:'Логика',supply:'Питание',protection:'Защита',load:'Нагрузка',boundary:'Стык',basis:'Основание',paths:'Группы',hardware:'Оборудование',time:'Время',conflict:'Несовместимость',trace:'Вся функция',unresolved:'Уточнить'};
function retryFor(q){
 const id=q.id.startsWith('criterion.')?'contract_results.'+q.id.slice(10):/^(properties|scenarios)\./.test(q.id)?q.id:'diagnosis.'+q.id;
 return D.retry_options?.find(x=>x.target===id)
}
function retryEvidence(a){
 const limits=a.bounds;
 let text=limits?split('Окно снятия команды',format({'Пуск':ms(limits.start),'По длительности':'строго позже '+ms(limits.after),
    'По запрету':'не позднее '+ms(limits.latest),'При шаге 1 мс':'с '+ms(limits.earliest_tick),'Исключение':limits.exception||'Нет'})+
    note('Пустое окно при данных условиях опыта. Проверка диагностическая.',true)):'';
 if(a.connections?.length)text+=split('Первое место проверки',table(['Аппарат','Группа','Канал','Выход'],
    a.connections.map(q=>tr([mono(q.owner),mono(q.pair?.join(' – ')||'—'),readings.signal(q.source),readings.signal(q.output)]))))+
    sub('Зависимых функций для повтора · '+num(a.regression_count));
 if(a.window){
    text+=split('Одна цепь',mono(a.clock.replace(/^diagnosis\.delay\./,''))+
        (a.first_corner?div(chip(a.first_corner.case,'quickCase',a.first_corner.case)+' · '+ms(a.first_corner.t)+' · '+mono(a.first_corner.expr)):'')+
        div(a.window.strict.map(n=>chip(n,'quickCase',n)).join(''))+references(a.window.refs))
 }
 if(a.causes?.length){
   const buttons=a.causes.map(c=>{
      const tag=c.replace(/^contract_results\./,'criterion.').replace(/^diagnosis\./,'');
      const i=D.findings?.findIndex(q=>q.id===tag)??-1;
      return div(i>=0?chip(D.findings[i].label,'openRisk',i):mono(tag),'evrow')
   });
   text+=split('От чего зависит',buttons.join(''))
 }
 if(a.unpowered?.length&&hasSection('feed_options'))
   text+=split('Выбор источника',a.unpowered.map(k=>chip(k,'feedMatrix',k)).join(''));
 return text
}
function retryDetail(q){
 const a=retryFor(q);if(!a)return '';
 const profiles=a.fixed_profiles||(a.timer_screen?[a.timer_screen.output]:[]);
 const terms={expr:'Пуск или условие',admit:'Допуск захвата',required:'Допуск',supply:'Питание',reset:'Отмена',intent:'Цель'};
 let direct='';
 const inspect=a.inspection||a.targets;
 if(inspect.length===1&&a.immediate?.[inspect[0]]){
   const key=inspect[0],spec=D.logic?.[key]||{};
   const values=Object.entries(a.immediate[key]).map(([k,list])=>[terms[k]||k,spec[k]||list.join(', ')]);
   if(values.length)direct=split('Прямые условия · '+key,format(Object.fromEntries(values)))
 }
 const worst=a.first?.line&&a.first?.pole?a.first:null;
 const cases=worst?format({'Режим': [worst.area,worst.mode,worst.profile].join(' · '),'Участок':worst.line+' · '+worst.pole,'Запас':num(worst.delta,4)+' А'}):'';
  return split('Следующее действие',note(a.action)+cases)+
    (profiles.length&&existsTab('schedule')?div(profiles.map(k=>btn('Исполнения · '+k,'compareInputs',k)).join(''),'evrow'):'')+
    (a.pickup||[]).map(r=>split('Общий вход · '+r.input,mono(r.owner+' · '+r.rail)+
       table(['Повторитель','Контакт','Выход'],(a.connections||[]).filter(p=>p.pickup===r.owner).map(p=>tr([
         mono(p.owner),mono(p.contact),linksFor([p.output])]))))).join('')+
    direct+retryEvidence(a)+
    (a.time_fit&&existsTab('schedule')?btn('Сравнить ограничения','jump','schedule|fit'):'')+
    (inspect.length?split('Выходы',linksFor(inspect)):'')+
    (a.shared.length?split('Общий аппарат',linksFor(a.shared.slice(0,12))):'')+
    raw(a,'Основание выбора и зависимости')
}
function isAdverse(x){return ['constraint','counterexample'].includes(x.level)}
const pointKey=x=>x.source+'~'+(x.index+1);
function pointLocation(x){
 const r=x.reading;
 if(x.kind==='load')return [r.line+' · '+r.pole,[r.family,r.area,r.mode,r.profile,num(2*r.unit)+' А'].join(' · ')];
 if(x.kind==='voltage')return [r.id,[r.source,r.ms==null?'':ms(r.ms)].filter(Boolean).join(' · ')];
 return [r.upstream+' → '+r.downstream,'Длительные уставки']
}
function pointMeasures(x){
 const r=x.reading;
 if(x.kind==='load')return [num(r.current_a,4)+' А',num(r.limit_a,4)+' А',r.delta,'А'];
 if(x.kind==='voltage'){
    const gap=r.catalog_min!=null&&r.catalog_max!=null&&r.lo!=null&&r.hi!=null?Math.min(r.lo-r.catalog_min,r.catalog_max-r.hi):null;
    return [num(r.lo)+'…'+num(r.hi)+' В',r.catalog_min==null&&r.catalog_max==null?'—':num(r.catalog_min)+'…'+num(r.catalog_max)+' В',gap,'В']
 }
 return [num(r.i_up)+' А',num(r.i_down)+' А',r.delta,'А']
}
function pointsTable(points){
 const items=points.map(x=>({...x,key:pointKey(x),where:pointLocation(x)})).filter(x=>match(x));
 if(opts.issueLink)pg=Math.max(0,Math.floor(items.findIndex(x=>x.key===opts.issueLink)/90));
 const fmt={load:'Нагрузка',voltage:'Питание',coordination:'Защита'};
 const body=page(items,['Строка','Проверка','Участок','Режим','Значение','Сравнение','Запас','Связи'],q=>{
   const [v,lim,g,u]=pointMeasures(q);
   return tr([mono(q.index+1),str(fmt[q.kind]),mono(q.where[0]),str(q.where[1]),str(v),str(lim),
     q.passed==null?pill('Нет данных','alert'):pill(num(g,4)+' '+u,'bad'),q.checks.length>1?pill('× '+q.checks.length):val(q.checks.length)],'openPoint',q.key)
 });
 sheet(body+note('Каждая строка матрицы учитывается один раз. Для защиты сравниваются уставки вышестоящего и нижестоящего аппаратов.'),
       'Перегрузка, питание и уставки. Выберите строку для перехода к связанным проверкам.')
}
function pointLinks(q){
 const list=(D.electrical_observations||[]).filter(x=>x.checks.includes(q.id));
 return rows('Расчётные точки',list,x=>{
    const [label,where]=pointLocation(x);
    const [v,lim,g,u]=pointMeasures(x);
    return div(chip('№ '+(x.index+1)+' · '+label,'openPoint',pointKey(x))+' '+
      (x.passed==null?pill('Нет данных','alert'):pill(num(g,4)+' '+u,'bad'))+div(esc(where),'cond'),'evrow')
 })
}
function openPoint(key){
 const q=D.electrical_observations?.find(x=>pointKey(x)===key);if(!q)return;
 const findRow=()=>Array.from(document.querySelectorAll('#work tr[data-a="openPoint"]')).find(x=>x.dataset.k===key);
 if(tab!=='findings'||sel.findings!=='points'||!findRow()){
    hide();opts.issueLink=key;jump('findings','points');return
 }
 const [label,where]=pointLocation(q),[v,lim,g,u]=pointMeasures(q),r=q.reading;
 const names=q.kind==='coordination'?['Выше','Ниже']:q.kind==='load'?['Ток','Предел']:['Питание','Допуск'];
 const header=format({'Условие':where,[names[0]]:v,[names[1]]:lim,'Запас':g==null?'Нет данных':num(g,5)+' '+u});
 const links=rows('Связанные проверки',q.checks,id=>{
    const i=D.findings.findIndex(x=>x.id===id);
    return i<0?'':div(chip(D.findings[i].label,'openRisk',i),'evrow')
 });
 const details=q.kind==='load'?rows('Линии с превышением',r.exceeded||[],s=>div(mono(s),'evrow')):
   q.kind==='voltage'?note(r.title):note('Проверено соотношение уставок. Отключение при КЗ требует отдельной проверки.');
 side('№ '+(q.index+1)+' · '+label,header+links+details+raw(q,'Измерение и адрес'));
 const hash='#findings/points/'+encodeURIComponent(key);
 $('detail').dataset.issue=hash;
 if(location.hash!==hash)try{history.replaceState(null,'',hash)}catch{}
 const el=findRow();if(el){el.setAttribute('aria-current','true');el.scrollIntoView({block:'center',inline:'nearest'})}
}
const findingSections={
 contract_results:'Проверки по требованиям',interface_roles:'Назначение сигналов',circuits:'Цепи',
 timer_port_events:'Входы реле времени',operating_limits:'Условия работы',measurement_quality:'Точность измерений',
 withdrawal_pairs:'Различимость команд',adjacent_protections:'Смежные защиты',voltage_limits:'Пределы напряжения',
 sized_electrical:'Рабочие режимы',short_limit:'Короткое замыкание',timer_choices:'Подбор реле времени',
 timer_inputs:'Подключение реле времени',timer_sets:'Наборы выдержек',timing_couplings:'Время между командами',
 failure_cases:'Отказы',input_demand:'Входные контакты',load_envelope:'Нагрузка',
 instrument_channels:'Измерительные каналы',external:'Внешние условия',resources:'Оборудование',
 proof:'Основания',command_limits:'Длительность команд'
};
function risksView(){
 let list=D.findings||[];
 const heads={counterexample:'Расхождение',conditional:'Допущение',diagnostic:'Диагностика',constraint:'Нарушение',missing:'Нет данных',pending:'Проверить'};
 const points=D.electrical_observations||[];
 const filters=[['all','Все',()=>true],['failed','Расхождения',isAdverse]];
 if(points.length)filters.push(['points','Расчётные точки',()=>false]);
 if(D.retry_options?.length)filters.push(['fixed','Исходные условия',x=>x.a?.policy_can_affect===false],
     ['retry','Возможен подбор',x=>x.a?.policy_can_affect===true]);
 filters.push(['missing','Нет данных',x=>['missing','pending'].includes(x.level)]);
 const data=list.map((x,i)=>({...x,i,a:retryFor(x)}));
 let pick=filters.find(t=>t[0]===sel.findings)||filters[0];
 if(opts.issueLink&&pick[0]!=='points'){
   const goal=data.find(x=>x.id===opts.issueLink);
   if(goal&&!pick[2](goal)){pick=filters[0];sel.findings='all'}
   if(goal)pg=Math.floor(data.filter(pick[2]).indexOf(goal)/90)
 }
 setbar(modeBar(filters.map(([k,t,f])=>[k,t+' · '+(k==='points'?points.length:data.filter(f).length)]))+spacer+inp(pick[0]==='points'?'Режим или аппарат':'Найти проверку'));
 if(pick[0]==='points')return pointsTable(points);
 sheet(page(data.filter(pick[2]).filter(x=>match(x)||match(findingSections[x.section])),['Тип','Наблюдение','Случаев','Причина','Раздел'],x=>tr([pill(heads[x.level]||x.level,['counterexample','constraint'].includes(x.level)?'bad':'alert'),esc(x.label),num(x.count),str(retryLabels[x.a?.category]),readings.domain(x.section,str(findingSections[x.section]||x.section),x.section)],'openRisk',x.i))+
       (M.draft?note('Исходные условия. Сборка ещё не выполнена.'):note(M.summary.release?.scope||M.summary.scope)),'Области могут пересекаться. Нажмите на строку для проверки основания.')
}
async function render(){
 const mark=++cycle;
 const focused=document.activeElement?.closest('#bar select, #work select');
 try{
   drawNav();
   if(portMap.supports(tab,sel[tab])){
     await dataStage(...portMap.requires(sel[tab]));
     if(cycle!==mark)return;
   }
   if(gridReview.supports(sel[tab])){
     await dataStage(...gridReview.requires(sel[tab]));
     if(cycle!==mark)return;
   }
   if(checkpointBoard.has(tab,sel[tab])){
     const key=sel[tab],parts=checkpointBoard.requires(key);
     if(parts.length)await dataStage(...parts);
     if(cycle!==mark)return;
     checkpointBoard.board(key)
   }else if(studioTabs.has(tab)){
     const f=studioTabs.get(tab);if(f.needs?.length)await dataStage(...f.needs);
    if(tab==='study'&&sel.study==='comparison'&&hosted&&!M.comparison){
      M.comparison=await fetchPiece('comparison')
    }
     if(tab==='memory'&&sel.memory==='path')await dataStage('memory_episodes');
     if(tab==='joins'&&sel.joins==='effects')await dataStage('effect_paths');
     if(tab==='ownership'&&sel.ownership==='cascade')await dataStage('group_usage','coils','bodies','wire_contacts');
     if(tab==='ownership'&&['controls','cascade'].includes(sel.ownership)&&!readiness){
       const v=await (hosted?fetchPiece('glyphs'):unpack('glyphs'));
       if(cycle!==mark)return;
       G=v;syms={...M.stencils,...dict(G)};readiness=true;
     }
   if(cycle!==mark)return;
   if(tab==='rated')indexParts();
   await f()
   }else{
     $('status').textContent='Открываю подробные расчёты…';await materials(tab);
     if(cycle!==mark)return;
     if(opts.trialAddress?.view===tab){
       const {mode,id}=opts.trialAddress;delete opts.trialAddress;
       const grid=tab==='state'&&mode==='matrix';
       const idx=grid?D.frames?.findIndex(f=>String(f.seq)===id):-1;
       const exists=grid?idx>=0:mode==='timeline'?Object.hasOwn(events,id):
          (mode==='bench'?D.bench:D.scenarios)?.some(e=>e.id===id);
       if(!exists){
         delete opts.linkedTrack;
         document.body.dataset.view=tab;setbar(modeBar());
         const caption=grid?'Кадра':'Опыта';
         sheet(note(caption+' '+id+' нет в этой сборке.',true)+btn('К списку','jump',tab+'|'+mode));
         cadControls.page();return
       }
       if(grid)opts.start=idx;
       else opts.ev=id
     }
     if(tab==='control'&&opts.pathLink){
       const p=opts.pathLink;delete opts.pathLink;
       const circuit=D.circuits.find(x=>x.signal===p.signal);
       if(!circuit||(!['ALL','BUS','NETS'].includes(p.branch)&&!Object.hasOwn(circuit.branches||{SET:1},p.branch))||!D.frames.some(f=>f.seq===p.seq)){
         document.body.dataset.view=tab;
         setbar('');return sheet(note('Вариант не содержит указанную ветвь или кадр.',true))
       }
       delete opts.occurrence;delete opts.observation;
       if(p.source){
         const sampled=/^(sample|moment)~/.test(p.source);
         if(sampled)await dataStage('sample_intervals');
         else if(hasSection('memory_episodes'))await dataStage('memory_episodes');
         if(cycle!==mark)return;
         let from;
         if(p.source.startsWith('linked~')){
           const [,owner,...parts]=p.source.split('~');
           const value=locateOccurrence(owner,p.seq,parts.join('~'));
           if(value)from={...value,owner,signal:p.signal,slug:p.source,base:value.slug}
         }else if(p.source.startsWith('run~'))from=cadObservation.tracePoint(p.signal,p.seq,p.source);
         else from=sampled?sampleOccurrence(p.signal,p.seq,p.source):locateOccurrence(p.signal,p.seq,p.source);
         if(!from){
           document.body.dataset.view=tab;setbar('');
           return sheet(note('В указанном опыте нет этого кадра в выбранный момент.',true))
         }
         opts.occurrence=from
       }
       opts.signal=p.signal;opts.seq=p.seq;sel.control=p.branch
     }
     originalView()
   }
  if(cycle!==mark)return;
  document.body.dataset.view=tab;
   cadControls.page();
   if(focused&&!focused.isConnected&&document.activeElement===document.body){
     const renewed=focused.id?$(focused.id):focused.dataset.compare?
       $s('#work select[data-compare]').find(x=>x.dataset.compare===focused.dataset.compare):null;
     if(renewed?.tagName==='SELECT'&&!renewed.disabled)renewed.focus({preventScroll:true})
   }
   const mode=workModes(tab).some(([k])=>k===sel[tab])?sel[tab]:null;
    const zone=tab==='balance'&&$('sl_acCase')?.value&&opts.acCase!=='all'?opts.acCase:tab==='ownership'&&['cascade','controls'].includes(mode)?$('sl_op')?.value:
     tab==='memory'&&mode==='path'&&$('sl_memShot')?opts.memPath+'~'+opts.memShot:
     tab==='decision'&&mode==='logic'&&$('sl_tree')?opts.tree+($('sl_seq')?'~'+opts.seq:''):
     tab==='ownership'&&mode==='mount'?$('sl_mount')?.value:
     tab==='power'&&mode==='part'?opts.duty:tab==='power'&&mode==='main'?opts.boardPlane:
     tab==='parts'&&mode==='bodies'&&$('sl_bodySource')?(opts.bodySource==='bodies'?'bodies':opts.netService||'network'):
     tab==='parts'&&mode==='stock'&&stockZone()!=='all'?stockZone():
     (tab==='trace'||tab==='state'&&mode==='timeline')&&$('sl_ev')?$('sl_ev').value:
     tab==='state'&&mode==='matrix'&&$('sl_start')?String(D.frames[+$('sl_start').value]?.seq??''):
     tab==='schedule'&&mode==='diagram'?intervalAddress():
     tab==='schedule'&&mode==='bounds'&&opts.boundsFilter!=='all'?$('sl_boundsFilter')?.value:
     tab==='schedule'&&mode==='candidates'&&opts.candidateSignal!=='*'?$('sl_candidateSignal')?.value:
     tab==='joins'&&opts.joinPick!=='*'?$('sl_joinPick')?.value:
     tab==='progress'&&mode==='response'?$('sl_probeCase')?.value:
     tab==='progress'&&mode==='terms'?$('sl_embeddedSignal')?.value:
     tab==='study'&&mode==='comparison'?comparisonBoard.address():
     tab==='study'&&mode==='checks'&&opts.studyFilter!=='relevant'?opts.studyFilter:
     tab==='catalogue'&&mode==='scope'?opts.coverageArea:tab==='catalogue'&&mode==='matrix'&&opts.grade!=='all'?opts.grade:null;
   const atEvent=tab==='trace'&&sel.trace==='local'&&opts.span==='event'&&opts.ev===opts.cursor?.id;
   const target=atEvent&&opts.cursor?.port;
   const track=tab==='trace'&&$('sl_trackWindow')&&opts.trackWindow!=='0'&&opts.firstLane;
   const hash=atEvent&&opts.cursor?.measurement?'#trace/check/'+encodeURIComponent(opts.cursor.measurement):
     target?'#trace/port/'+encodeURIComponent(target):
     tab==='branch'&&sel.branch==='list'?'#branch/list':
     tab==='branch'&&sel.branch==='plot'&&opts.target?'#branch/plot/'+encodeURIComponent(opts.target)+(opts.limb?'/'+encodeURIComponent(opts.limb):''):
     tab==='flow'&&Object.hasOwn(D.logic||{},chosen)?'#flow/output/'+encodeURIComponent(chosen):
     tab==='control'&&$('sl_signal')&&$('sl_seq')?'#control/'+sel.control+'/'+encodeURIComponent(opts.signal+'~'+opts.seq+(opts.occurrence?'~'+opts.occurrence.slug:'')):
    '#'+tab+(mode?'/'+mode:'')+(zone?'/'+encodeURIComponent(zone):'')+(track?'/'+encodeURIComponent(track):'');
   if(location.hash!==hash){try{history.replaceState(null,'',hash)}catch{}}
   if(tab==='parts'&&mode==='stock'&&opts.cardLink){
     const key=opts.cardLink;delete opts.cardLink;
     const item=A.find(q=>q.id===key);
     if(item&&$s('#work tr[data-a=stock]').some(el=>el.dataset.k===key))stockDetail(item);
     else $('status').textContent='Карточки нет в выбранной группе.'
   }else if(tab==='progress'&&opts.functionLink){
     const k=opts.functionLink;delete opts.functionLink;
     if($s('#work tr[data-a=showFn]').some(n=>n.dataset.k===k))showFunction(k);
     else $('status').textContent='Функции нет в этой выборке.'
   }else if(tab==='findings'&&opts.issueLink){
     const id=opts.issueLink;delete opts.issueLink;
     const i=D.findings.findIndex(x=>x.id===id);
      if(sel.findings==='points'&&D.electrical_observations?.some(x=>pointKey(x)===id))openPoint(id);
      else if(i>=0)await openRisk(i);else $('status').textContent='Такого наблюдения нет в этой сборке.'
   }else if(tab==='study'&&opts.trialLink){
     const id=opts.trialLink;delete opts.trialLink;
     if(D.study?.choices.some(q=>q.id===id))trialDetail(id)
   }else if(tab==='catalogue'&&opts.criterionLink){
     const {mode:kind,key}=opts.criterionLink;delete opts.criterionLink;
     if(kind==='tests'&&(M.contracts.some(x=>x.id===key)||D.contract_results?.some(x=>x.id===key)))showContract(key);
     else if(kind!=='tests'&&Object.hasOwn(src,key))openBasis(key);
     else $('status').textContent='В этой сборке указанная запись отсутствует.'
   }else if(tab==='catalogue'&&$('detail').dataset.criterion){
     try{history.replaceState(null,'',$('detail').dataset.criterion)}catch{}
   }
 }catch(e){fault(e)}
}
init().catch(fault);
