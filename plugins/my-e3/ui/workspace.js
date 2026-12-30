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
 if(v!==null&&/^\d{1,3}$/.test(v)&&!['parts','glyphs'].includes(k))k='v.'+v+'.'+k;
 if(!requests.has(k)) requests.set(k,fetch('data/'+encodeURIComponent(k),{cache:'no-store'}).then(r=>{
    if(!r.ok)throw Error('Данные не получены. Откройте новую ссылку MY E3.');return r.json()
 }).catch(e=>{requests.delete(k);throw e}));
 return requests.get(k)
}
async function dataStage(...keys){
 const pending=keys.filter(k=>M.stages.includes(k)&&D[k]===undefined);
 if(pending.length)await Promise.all(pending.map(async k=>D[k]=await fetchPiece('stage.'+k)))
}
function verdict(){
 const status=M.draft?'Черновик':!M.current?'Архив':M.summary.release?.decision==='failed'||!M.summary.passed?'Есть расхождения':M.summary.release?.decision==='open'?'Есть ограничения':'Проверки модели';
 return btn(status,'tab','findings','pill '+(status==='Есть расхождения'?'bad':'alert'))
}
function linkTable(q){
 return rows('Прямые проверки',Object.values(q?.checks||{}),x=>div(mono(x.case)+' · '+num(x.t)+' мс '+chip('↦ '+x.value,'quickCase',x.case)+div(mono(x.check),'cond'),'evrow'))
}
const problemLabels={local:'Локальная проверка',basis:'Изменено основание',failed:'Расхождение',no_direct_check:'Нет различающего ожидания',single_state:'Проверен один уровень',no_edge:'Нет смены уровня',interface:'Нужен разбор стыка',state_cell:'Не проверена ячейка',timing:'Неизвестна выдержка',delivery:'Нет команды получателю',external:'Открыта граница',logical_only:'Только логическое представление',physical_path:'Путь питания',terminals_unknown:'Группы аппарата не подтверждены',input_capacity:'Входные группы не подтверждены',findings:'Есть замечание',evidence:'Условие исполнения'};
function showFunction(k){
 const r=rowsByKey[k],q=D.logic?.[k]||names[k];if(!q)return;
 let detail=split('Условие',div(mono(q.expr||q.title),'formula'));
 if(q.required)detail+=split('Разрешение',div(mono(q.required),'formula'));
 if(q.reset)detail+=split('Отмена',div(mono(q.reset),'formula'));
 if(q.supply)detail+=format({'Питание':q.supply});
 if(q.evidence)detail+=note(q.evidence,true);
  if(r?.counterexamples?.length)detail+=rows('Отклонения на этом выходе',r.counterexamples,
   x=>div(chip(x.ref,'openCriterion',x.id)+' '+esc(x.title),'evrow'));
 if(r?.chain)detail+=lineageLinks(r);
 if(r?.demanded)detail+=format({'Требуемые уровни':r.demanded.join(' и ')||'Не установлены'});
 if(r?.requires_history)detail+=btn('Почему нужна история','historyProof',k);
 if(r?.implicit_initial?.length)detail+=note('Недостающие начальные условия · '+r.implicit_initial.join(', '),true);
 if(r)detail+=linkTable(r)+rows('Что проверить',uniq([...r.reasons,...r.execution_open]),n=>div(esc(problemLabels[n]||n),'evrow'));
 side(k,heading(q.title,3)+detail+split('Основания',(q.refs||[]).map(x=>chip(x,'basis',x)).join(''))+
      (D.logic?.[k]?btn('По центру','centerFn',k,'on')+fnLinks(k):'')+raw(q,'Исходная запись'))
}
function workspaceAction(t,k){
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
 if(reduced&&!exists('ac_plan'))sel.power='part';
 if(!exists('bench'))sel.trace='local';
 names={...D.logic,...D.signals};src=dict([...M.records,...M.criteria]);
 rowsByKey=dict(D.functions,'signal');fn=dict(D.function_map,'signal');
 DUTY=dict(M.modules.flatMap(x=>x.duties||[]));extra=M.modules.flatMap(m=>m.resources||[]);
 for(const port of D.network.ports||[]){
   const d=DUTY[port.service];
   if(d?.phase==='AUTO'&&port.phase&&port.phase!=='AUTO')
     DUTY[port.service]={...d,phase:port.phase,policy:'AUTO'};
 }
 devices=dict(D.network.devices);events={};A=[];G=[];syms={};
 if(logic.length){
   studioTabs.set('flow',flowView);
   tabs.unshift(['flow','Действие']);
   chosen=D.timing_couplings?.find(x=>x.status!=='positive')?.source||D.functions?.find(q=>q.critical)?.signal||logic[0];
 }
 risksView.needs=['retry_options','electrical_observations'];
 sel.findings=D.findings?.some(isAdverse)?'failed':'all';
 studioTabs.set('findings',risksView);
 tabs.splice(logic.length?1:0,0,['findings','Проверки']);
 installEvidence();
 if(exists('study'))installTrials();
 Object.assign(problemLabels,{initial_assumption:'Уточнить начальные условия',ambiguous_expectation:'Не выделены оба обязательных уровня',
   timer_mode:'Уточнить паспортное исполнение реле времени'});
 tab=tabs[0][0];
 opts={center:chosen,duty:Object.keys(DUTY)[0],start:0,startK:0};
}
async function materials(view){
 const load=legacySections(view);
 const asset=k=>hosted?fetchPiece(k):unpack(k);
 await Promise.all([dataStage(...load),
   ...(!readiness&&['parts','power','control'].includes(view)?[asset('glyphs').then(v=>{G=v;readiness=true})]:[]),
   ...(view==='parts'&&!A.length?[asset('parts').then(v=>A=v)]:[])]);
 syms=dict(G);contacts=dict(D.wire_contacts);bodies=dict(D.bodies);coil=dict(D.coils);sign=dict(D.input_map,'signal');circuit=dict(D.circuits,'signal');events=dict([...(D.bench||[]),...(D.scenarios||[])]);mem=dict(D.cell_plan,'signal');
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
 const incoming=r?.inputs||edges.filter(y=>y[1]===chosen).map(y=>y[0]);
 const outgoing=r?.outputs||edges.filter(y=>y[0]===chosen).map(y=>y[1]);
 const own=M.modules.find(m=>m.id===r?.module||m.logic?.[chosen]);
 const targets=[...outgoing,...(q.target?[q.target]:[])];
 const head=Object.entries(D.logic).map(([n,v])=>[n,n+' · '+v.title]);
 setbar(combo('center',head,chosen,'Функция')+sub(own?.title||'')+spacer+fnLinks(chosen)+btn('Основания · '+q.refs.length,'showFn',chosen));
 const block=[['Команда',q.expr],['Разрешение',q.required],['Отмена',q.reset]].filter(z=>z[1]);
 const texts=block.map(([k,w])=>[k,splitLines(word(w),43)]);
 const h=126+texts.reduce((n,[k,v])=>n+37+18*v.length,0);
 const height=Math.max(480,h+108,Math.max(incoming.length,targets.length)*72+96),y=height/2,top=y-h/2;
 let s='';
 function column(items,left){
   if(!items.length)return;
   const x=left?12:896,core=left?365:815,pin=left?284:896,count=items.length;
   const middle=left?323:855;
   s+=txt(x,30,(left?'ВХОДЫ':'ПОЛУЧАТЕЛИ')+'   '+count,'zone','start');
   for(let i=0;i<count;i++){
     let item=items[i],cy=y+(i-(count-1)/2)*72;
     const ey=y+(i-(count-1)/2)*Math.min(72,(h-42)/Math.max(1,count-1));
     const shift=middle+(Math.min(i,count-1-i)-count/4)*Math.min(11,108/count)*(left?-1:1);
     const v=names[item]||DUTY[item]||M.modules.flatMap(x=>x.external||[]).find(z=>z.id===item);
     const owner=D.logic[item],lamp=(q.supply===item)?'power':'sig';
     s+=path('M'+pin+' '+cy+'H'+shift+'V'+ey+'H'+core,'stream '+lamp);
     s+=tri(left?core:pin,left?ey:cy,0,left?'var(--muted)':'var(--accent)');
     const lines=splitLines(v?.title||item,36);
     const name=lines.length>2?lines[1].slice(0,32)+'…':lines[1];
     let b=rect(x,cy-29,272,58,owner?'node act':'node',1)+txt(x+13,cy-9,item,'tech','start')+
       txt(x+13,cy+8,lines[0],'caption','start')+(name?txt(x+13,cy+22,name,'caption','start'):'');
     s+=group(owner?'centerFn':names[item]?'showFn':null,b,item,v?.title);
   }
 }
 column(incoming,true);column(targets,false);
 let center=rect(365,top,450,h,'unit focusbox',1)+rect(365,top,450,57,'topline',1);
 center+=txt(385,top+24,chosen,'zone','start')+txt(385,top+44,q.title.slice(0,51),'title','start');
 let y0=top+68;
 for(const [label,list]of texts){
   center+=txt(385,y0+16,label,label==='Отмена'?'warn':'caption','start');
   y0+=37;
   for(const line of list){center+=txt(385,y0,line,'tech','start');y0+=18}
 }
 const detail=[q.supply,q.delay_ms!=null?'Задержка '+num(q.delay_ms)+' мс':'',q.release_ms!=null?'Удержание '+num(q.release_ms)+' мс':''].filter(Boolean).join('    ·    ');
 center+=txt(385,top+h-19,detail,'blue','start');
 s+=group('showFn',center,chosen,q.title);
 let k=Object.values(r?.checks||{}),m=k.length;
 if(r)s+=txt(590,top+h+29,'Проверенные уровни   '+m+' / 2     ·     Стыки   '+r.demonstrated.length+' / '+r.joins.length,'caption');
 draw(1180,height,s,'Функциональные зависимости   ·   Выберите вход или получателя')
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
 const terms={expr:'Пуск или условие',required:'Допуск',supply:'Питание',reset:'Отмена',intent:'Цель'};
 let direct='';
 if(a.targets.length===1&&a.immediate?.[a.targets[0]]){
   const key=a.targets[0],spec=D.logic?.[key]||{};
   const values=Object.entries(a.immediate[key]).map(([k,list])=>[terms[k]||k,spec[k]||list.join(', ')]);
   if(values.length)direct=split('Прямые условия · '+key,format(Object.fromEntries(values)))
 }
 const worst=a.first?.line&&a.first?.pole?a.first:null;
 const cases=worst?format({'Режим': [worst.area,worst.mode,worst.profile].join(' · '),'Участок':worst.line+' · '+worst.pole,'Запас':num(worst.delta,4)+' А'}):'';
  return split('Следующее действие',note(a.action)+cases)+
    (profiles.length&&existsTab('schedule')?div(profiles.map(k=>btn('Исполнения · '+k,'compareInputs',k)).join(''),'evrow'):'')+
    direct+retryEvidence(a)+
    (a.time_fit&&existsTab('schedule')?btn('Сравнить ограничения','jump','schedule|fit'):'')+
    (a.targets.length?split('Выходы',linksFor(a.targets.slice(0,12))):'')+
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
 setbar(choices(filters.map(([k,t,f])=>[k,t+' · '+(k==='points'?points.length:data.filter(f).length)]))+spacer+inp(pick[0]==='points'?'Режим или аппарат':'Найти проверку'));
 if(pick[0]==='points')return pointsTable(points);
 sheet(page(data.filter(pick[2]).filter(x=>match(x)),['Тип','Наблюдение','Случаев','Причина','Раздел'],x=>tr([pill(heads[x.level]||x.level,['counterexample','constraint'].includes(x.level)?'bad':'alert'),esc(x.label),num(x.count),str(retryLabels[x.a?.category]),mono(x.section)],'openRisk',x.i))+
       (M.draft?note('Исходные условия. Сборка ещё не выполнена.'):note(M.summary.release?.scope||M.summary.scope)),'Области могут пересекаться. Нажмите на строку для проверки основания.')
}
async function render(){
 const mark=++cycle;
 try{
   drawNav();
   if(studioTabs.has(tab)){
     const f=studioTabs.get(tab);if(f.needs?.length)await dataStage(...f.needs);
     if(tab==='memory'&&sel.memory==='path')await dataStage('memory_episodes');
     if(tab==='ownership'&&sel.ownership==='cascade')await dataStage('group_usage','coils','bodies','wire_contacts');
     if(tab==='ownership'&&['controls','cascade'].includes(sel.ownership)&&!readiness){
       const v=await (hosted?fetchPiece('glyphs'):unpack('glyphs'));
       if(cycle!==mark)return;
       G=v;syms=dict(G);readiness=true;
     }
   if(cycle!==mark)return;await f()
   }else{
     $('status').textContent='Открываю подробные расчёты…';await materials(tab);
     if(cycle!==mark)return;
     if(tab==='control'&&opts.pathLink){
       const p=opts.pathLink;delete opts.pathLink;
       const circuit=D.circuits.find(x=>x.signal===p.signal);
       if(!circuit||!Object.hasOwn(circuit.branches||{SET:1},p.branch)||!D.frames.some(f=>f.seq===p.seq)){
         document.body.dataset.view=tab;
         setbar('');return sheet(note('Вариант не содержит указанную ветвь или кадр.',true))
       }
       delete opts.occurrence;
       if(p.source){
         if(hasSection('memory_episodes'))await dataStage('memory_episodes');
         if(cycle!==mark)return;
         const from=locateOccurrence(p.signal,p.seq,p.source);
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
   const mode=['ownership','schedule','memory','study','catalogue','findings','progress','balance','protect','inputs','availability','joins','current'].includes(tab)?sel[tab]:null;
    const zone=tab==='balance'&&$('sl_acCase')?.value&&opts.acCase!=='all'?opts.acCase:tab==='ownership'&&['cascade','controls'].includes(mode)?$('sl_op')?.value:
     tab==='memory'&&mode==='path'&&$('sl_memShot')?opts.memPath+'~'+opts.memShot:
     tab==='ownership'&&mode==='mount'?$('sl_mount')?.value:
     tab==='schedule'&&mode==='bounds'&&opts.boundsFilter!=='all'?$('sl_boundsFilter')?.value:
     tab==='schedule'&&mode==='candidates'&&opts.candidateSignal!=='*'?$('sl_candidateSignal')?.value:
     tab==='joins'&&opts.joinPick!=='*'?$('sl_joinPick')?.value:
     tab==='progress'&&mode==='response'?$('sl_probeCase')?.value:
     tab==='progress'&&mode==='terms'?$('sl_embeddedSignal')?.value:
     tab==='study'&&mode==='checks'&&opts.studyFilter!=='relevant'?opts.studyFilter:
     tab==='catalogue'&&mode==='scope'?opts.coverageArea:tab==='catalogue'&&mode==='matrix'&&opts.grade!=='all'?opts.grade:null;
   const atEvent=tab==='trace'&&sel.trace==='local'&&opts.span==='event'&&opts.ev===opts.cursor?.id;
   const target=atEvent&&opts.cursor?.port;
   const hash=atEvent&&opts.cursor?.measurement?'#trace/check/'+encodeURIComponent(opts.cursor.measurement):
     target?'#trace/port/'+encodeURIComponent(target):
     tab==='branch'&&sel.branch==='list'?'#branch/list':
     tab==='branch'&&opts.target?'#branch/plot/'+encodeURIComponent(opts.target)+(opts.limb?'/'+encodeURIComponent(opts.limb):''):
     tab==='flow'&&Object.hasOwn(D.logic||{},chosen)?'#flow/output/'+encodeURIComponent(chosen):
     tab==='control'&&$('sl_signal')&&$('sl_seq')?'#control/'+sel.control+'/'+encodeURIComponent(opts.signal+'~'+opts.seq+(opts.occurrence?'~'+opts.occurrence.slug:'')):
    '#'+tab+(mode?'/'+mode:'')+(zone?'/'+encodeURIComponent(zone):'');
   if(location.hash!==hash){try{history.replaceState(null,'',hash)}catch{}}
   if(tab==='findings'&&opts.issueLink){
     const id=opts.issueLink;delete opts.issueLink;
     const i=D.findings.findIndex(x=>x.id===id);
      if(sel.findings==='points'&&D.electrical_observations?.some(x=>pointKey(x)===id))openPoint(id);
      else if(i>=0)await openRisk(i);else $('status').textContent='Такого наблюдения нет в этой сборке.'
   }else if(tab==='study'&&opts.trialLink){
     const id=opts.trialLink;delete opts.trialLink;
     if(D.study?.choices.some(q=>q.id===id))trialDetail(id)
   }else if(tab==='catalogue'&&opts.criterionLink){
     const {mode:kind,key}=opts.criterionLink;delete opts.criterionLink;
     if(kind==='tests'&&M.contracts.some(x=>x.id===key))showContract(key);
     else if(kind!=='tests'&&Object.hasOwn(src,key))openBasis(key);
     else $('status').textContent='В этой сборке указанная запись отсутствует.'
   }else if(tab==='catalogue'&&$('detail').dataset.criterion){
     try{history.replaceState(null,'',$('detail').dataset.criterion)}catch{}
   }
 }catch(e){fault(e)}
}
init().catch(fault);
