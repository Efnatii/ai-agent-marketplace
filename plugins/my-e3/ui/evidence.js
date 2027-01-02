/* Evidence views only read solver output. No equations or circuit patches in the browser. */
const evidenceNames={
 placement:'Компоновка',rated:'Номинал',flow:'Действие',findings:'Проверки',branch:'Дерево',schedule:'Интервалы',memory:'Память',operation:'Режимы',balance:'Баланс фаз',
 catalogue:'Критерии',progress:'Функции',ownership:'Отказы',joins:'Взаимодействия',journal:'Изменения',
 availability:'Питание',inrush:'Пусковые токи',inputs:'Граница',protect:'Защиты',pickup:'Обратная связь'
};
const stageName={formula:'Выражение',conductors:'Контакты',time:'Выдержка',power:'Аппарат',topology:'Структура',hardware:'Исполнение',phase:'Фазы',supply:'Питание'};
const branchName={current:'Исходный',selected:'Выбрано',rejected:'Отклонено',missing:'Нет данных',candidate:'Кандидат'};
const titleReason=v=>String(v||'').replace(/\b(?:power|voltage|range|make_ms|count|duration|precision|isolation|delay|verified|cost|width|delay_ms|contacts|capacity|current)\b/g,
 k=>({power:'потребление',voltage:'напряжение',range:'диапазон',make_ms:'время срабатывания',count:'количество',duration:'длительность',precision:'точность',isolation:'разделение',delay:'задержка',verified:'подтверждение',cost:'цена',width:'ширина',delay_ms:'задержка',contacts:'контакты',capacity:'ёмкость',current:'ток'})[k]);
const regimeName={all:'Заданные режимы',permitted:'Допустимые команды',regulated:'С регулированием',no_charge:'Заряд отключён'};
const reasonName={paired:'Есть пара состояний',history_pair:'Совпали истории остальных входов',stimulated:'Изменён внешний вход',conditioned:'Общее условие в паре опытов',history:'Нужна история',candidate:'Нужен опыт',coupled:'Связанные входы',temporal:'Есть пара траекторий',controlled:'Влияние проверено',local_redundant:'Нет местного влияния',local_conflict:'Ошибка реализации',unexpected:'Непредвиденная зависимость',undecided:'Не установлено',blocked:'Нет подтверждения'};
const titles={branch:7,progress:2,ownership:10,joins:11,operation:6,findings:13,schedule:5,catalogue:12,journal:4};
const clipped=(v,n=35)=>String(v??'—').length>n?String(v).slice(0,n-1)+'…':String(v??'—');
const references=ids=>uniq(ids||[]).map(x=>chip(x,'basis',x)).join('');
const existsTab=k=>tabs.some(x=>x[0]===k);
const hasSection=k=>M.stages.includes(k);
const linksFor=xs=>uniq(xs||[]).map(k=>chip(k,D.logic?.[k]?'centerFn':DUTY[k]?'duty':'showFn',k)).join('');
function legacySections(view){
 const load={
 power:'actions ac_plan ac_poles ac_paths ac_review',control:'wire_contacts bodies coils circuits frames frame_signals cell_plan input_map',logic:'coverage joins properties cell_proof',
  trace:'bench scenarios timer_inputs timer_port_events',state:'bench scenarios frames frame_signals circuits',clock:'measured_windows pulse_boundary time_checks time_matrix timer_choices',
 current:'outlet_limits sized_cases sized_limits sized_meta sized_summary sized_electrical sized_recovery',
 decision:'allocation circuits sized_alternatives sized_phase_meta switches wire_choices wire_contacts frames frame_signals bodies coils',battery:'backup_traces battery battery_selection bench recharge reserve_options sized_dispatch_permit sized_dispatch_check',
  parts:'allocation bodies coil_power observed_power wire_contacts supply_map coils frames frame_signals apparatus_counts device_ledger selection_ledger source_ledger component_ledger power_components',physical:'ac_boundaries cables ct_budget earth grading insulated protections residual_test short_limit voltage_limits',
 inputs:'external',sources:'obligations audit_steps',alarms:'audit_steps battery_selection external grading known_hazards outlet_limits short_limit sized_cases sized_meta sized_recovery sized_summary voltage_limits'
 };
 const small=reduced?'sections sources paths feeders cuts local properties scenarios bench states wire_proof tree':'';
 const permit=view==='battery'&&sel.battery==='logic'?' circuits frames frame_signals':'';
 return uniq(((load[view]||'')+' '+small+permit+' input_map cell_plan actions').trim().split(' '));
}
function installEvidence(){
 const register=(id,f,required='',extra='')=>{
  if(required&&!hasSection(required))return;
  f.needs=uniq((required+' '+extra).split(' ').filter(Boolean));
  studioTabs.set(id,f);tabs.push([id,evidenceNames[id]]);
 };
 if(hasSection('installation')&&M.summary.installation?.variants?.length){
   register('placement',spaceBoard.show,'installation','logic signals');
   sel.placement='elevations'
 }
 if(M.operating){
   evidenceNames.ownership='Группы';
   register('rated',serviceBoard.draw,'operating_scope','electrical electric_peaks electric_meta rated_power scenarios states dial_check transfer_proof service_trace service_motion service_delta service_groups service_currents service_release service_conditions service_pairs service_actuators data_coupling service_load service_messages service_readings service_effects service_metering service_startup service_register basis_queue service_energy service_ports service_implications service_response service_links service_endpoints service_arrivals service_domain service_ct wire_contacts frames frame_signals bodies coils logic');
   titles.rated=6;
   sel.rated=serviceBoard.views()[0][0]
 }
 register('schedule',scheduleBoard,'command_limits','command_windows timing_couplings time_fit pulse_guards pulse_outputs timer_sets timer_inputs timer_limits timer_choices timer_port_events timer_screen contract_results interval_scope sample_intervals arbitration_cases actuation_links corner_disagreements timer_recovery command_rulings missed_snapshots drive_times');
 register('branch',branchBoard,'search_tree','decision_limits physical_measures');
 if(hasSection('memory_paths')){
   register('memory',memoryBoard,'memory_paths','memory_scope memory_lifecycle coil_motion');
   titles.memory=5;sel.memory='overview'
 }
 register('balance',acBoard,'ac_plan','ac_review ac_poles ac_trials ac_paths ac_loads');
 titles.balance=6;sel.balance='phase';
 if(D.operating_limits?.length)register('operation',operatingBoard,'operating_limits');
 register('progress',progressBoard,'functions','module_progress module_roles history_cost history_columns history_groups history_outputs history_clique interventions inline_terms circuits');
 register('joins',joinsBoard,'joins','signal_routes module_loops link_followup contrast_runs transfer_paths');
 register('ownership',failureBoard,'shared_owners','failure_cases failure_coverage input_demand control_summary operator_assemblies operator_parts mountings contact_ledger apparatus_counts common_failures');
 register('catalogue',criteriaBoard,'','basis_queue contract_results requirement_groups source_interfaces scope_tests port_points port_profiles port_conflicts');
 register('journal',journalBoard);
 if(hasSection('interface_roles')){
   const prev=tabs.findIndex(x=>x[0]==='inputs');
   if(prev>=0)tabs.splice(prev,1);
   register('inputs',boundariesBoard,'interface_roles','external boundary_status withdrawal withdrawal_pairs withdrawal_cases contract_results')
 }
 if(M.summary?.supply?.monitored!==0||hasSection('feed_review'))register('availability',availabilityBoard,hasSection('feed_review')?'feed_review':'source_states','source_states source_losses source_pairs supply_map source_analysis feed_review feed_options');
 if(M.summary?.demand?.rails!==0)register('inrush',inrushBoard,'load_envelope','power_components power_cases');
 const p=M.summary?.protection;
 if(p&&(p.pairs||p.ct||p.cases)||M.summary?.disconnect)
    register('protect',protectView,'','adjacent_protections time_bands ct_circuits pair_limits protection_scope feeder_cuts pe_routes isolated_outputs disconnect_scope inlet_paths');
 if(M.summary?.instruments?.assigned||M.summary?.coupled_cases||D.measurement_quality?.length||M.summary?.analog_uncertain>0||M.modules.some(b=>Object.values(b.inputs||{}).some(q=>q.kind==='analog')))
  register('pickup',pickupBoard,'measurement_quality','instrument_channels drive_models plant_events measurements');
 Object.assign(titles,{availability:0,inrush:6,inputs:11,protect:9,pickup:3});
 Object.assign(sel,{availability:'levels',inrush:'summary',inputs:'all',protect:p?.pairs?'ladder':p?.ct?'ct':p?.cases?'bands':M.operating?'pe':'cuts',
     pickup:M.summary?.coupled_cases?'motion':M.summary?.instruments?.assigned?'wiring':'values'});
 const order=['flow','power','control','branch','schedule','memory','availability','balance','operation','protect','pickup','progress','joins','ownership','findings','catalogue','inputs','placement','inrush','state','trace','clock','current','physical','battery','logic','parts','decision','sources','journal','alarms'];
 for(const x of tabs){
   if(x[0]==='logic')x[1]='Формулы';
   if(x[0]==='decision')x[1]='Подбор';
   if(x[0]==='inputs')x[1]='Внешние сигналы';
   if(x[0]==='physical')x[1]='Уставки';
   if(x[0]==='protect')x[1]='Проверка защит';
   if(x[0]==='findings')x[1]='Отклонения';
   if(x[0]==='clock')x[1]='Выдержки';
 }
 tabs.sort((a,b)=>order.indexOf(a[0])-order.indexOf(b[0]));
 Object.assign(sel,{schedule:'order',progress:'all',operation:'base',ownership:'common',joins:'all',catalogue:M.criteria.length&&hasSection('contract_results')?'matrix':M.criteria.length?'criteria':'basis',branch:'plot',journal:'decisions'});
 if(!D.timing_couplings?.length)sel.schedule='matrix';
 if(M.draft){const i=tabs.findIndex(t=>t[0]==='catalogue');tabs.unshift(...tabs.splice(i,1))}
}
function fnLinks(k){
 return (existsTab('branch')?btn('Выбор','searchFn',k):'')+(existsTab('joins')&&rowsByKey[k]?.joins.length?btn('Стыки','joinFn',k):'')+(existsTab('schedule')&&D.command_limits.some(q=>q.signal===k)?btn('Время','timeFn',k):'')+
   (existsTab('memory')&&D.memory_paths?.some(q=>q.signal===k)?btn('Память','memPath',k):'')
}
function riskLinks(q){
 if(q.section==='sized_dispatch'&&existsTab('current'))return btn('Выдача задания','jump','current|admission');
 if(existsTab('memory')&&q.section==='memory_paths')return btn('Память','jump','memory|overview');
 if(existsTab('schedule')&&q.section==='timer_port_events')return btn('Вход и сброс','jump','schedule|ports');
 if(existsTab('schedule')&&q.section==='timer_sets')return btn('Комплекты','jump','schedule|devices');
 if(existsTab('schedule')&&q.section==='timer_inputs')return btn('Пуск и пауза','jump','schedule|starts');
 if(existsTab('ownership')&&q.section==='operator_assemblies')return btn('Подбор','jump','ownership|controls');
 const where={operating_limits:'operation',timing_couplings:'schedule',failure_cases:'ownership',input_demand:'ownership',external:'inputs',interface_roles:'inputs',source_pairs:'availability',load_envelope:'inrush',contract_results:'catalogue',grading:'physical',short_limit:'physical',voltage_limits:'physical',sized_electrical:'operation',command_limits:'schedule',proof:'catalogue',resources:'parts'};
 Object.assign(where,{time_bands:'protect',adjacent_protections:'protect',ct_circuits:'protect',pair_limits:'protect',instrument_channels:'pickup',measurement_quality:'pickup',plant_events:'pickup'});
 const id=where[q.section];
 const target={time_bands:'bands',ct_circuits:'ct',pair_limits:'limits',adjacent_protections:'order',measurement_quality:'values',instrument_channels:'wiring',plant_events:'motion'}[q.section];
 if(target&&existsTab(id))return btn('Открыть раздел','jump',id+'|'+target);
 if(q.section==='contract_results')return btn('К критерию','named',String(q.example));
 if(id&&existsTab(id))return btn('Открыть раздел','jump',id+'|'+({input_demand:'inputs',command_limits:'matrix',timing_couplings:'order',failure_cases:'common'}[q.section]||''));
 return ''
}
function emphasis(text,words){
 let s=String(text??'');const hits=[];
 for(const word of uniq(words.filter(Boolean))){let p=0;while(p<s.length){p=s.indexOf(word,p);if(p<0)break;hits.push([p,p+word.length]);p+=word.length}}
 let b='',i=0;
 for(const [l,r]of hits.sort((a,b)=>a[0]-b[0]||b[1]-a[1])){if(l<i)continue;b+=esc(s.slice(i,l))+'<mark>'+esc(s.slice(l,r))+'</mark>';i=r}
 return (b+esc(s.slice(i))).replace(/^(\d+)\\\./,'$1.').replace(/\\(?=\r?\n|$)/g,'').replace(/^\\\* /gm,'• ')
}
const criterionUse={condition:'Требуется',diagnostic:'Диагностика'};
function rememberCriterion(mode,k){
 if(tab!=='catalogue')return;
 const path=mode==='criteria'&&sel.catalogue==='matrix'?
  '#catalogue/matrix/'+encodeURIComponent(opts.grade||'all')+'/'+encodeURIComponent(k):
  '#catalogue/'+mode+'/'+encodeURIComponent(k);
 const selected=[...$('work').querySelectorAll('tr[data-k],.resultCell[data-k]')].find(x=>x.dataset.k===k);
 if(selected){selected.setAttribute('aria-current','true');selected.scrollIntoView({block:'nearest',inline:'nearest'})}
 $('detail').dataset.criterion=path;
 if(location.hash!==path)try{history.replaceState(null,'',path)}catch{}
}
function openBasis(k){
 const q=src[k],p=M.proof?.[k]||{},tests=(D.contract_results||M.contracts||[]).filter(x=>x.ref===k);
 const related=(D.contract_results||[]).filter(x=>x.kind==='function_trace'&&x.ref!==k&&x.result?.origin===k&&!x.retired);
 const staged=uniq([...M.decisions,...M.reviews].filter(x=>x.target===k||x.refs?.includes(k)||x.requirements?.includes(k)));
 const form=(p.links?.logic||[]).filter(x=>D.logic?.[x]);
 const order=t=>t.retired?3:t.passed===false?0:t.passed==null?1:2;
 const td=[...tests].sort((a,b)=>order(a)-order(b)).map(x=>{
  const spec=M.contracts.find(c=>c.id===x.id);
  const detail=tests.some(t=>t.title===x.title&&t.id!==x.id)?(spec?.case||spec?.cases?.join(' · ')||x.id):'';
  const kind=x.use==='diagnostic'?'Диагностика':'Условие';
  return tr([btn(x.title,'named',x.id,'testTitle')+'<br>'+sub([kind,detail].filter(Boolean).join(' · ')),modelGrade(x.passed,x.retired)],'named',x.id)
 });
 const quotation=div(emphasis(q?.text||q?.title||k,tests.map(x=>x.quote)),'excerpt');
 const origin=sub([q?.source||M.source.edition,q?.row?'Строка '+q.row:null,q?.locator].filter(Boolean).join(' · '));
 side(k,quotation+statusNote(k)+firstCheck(tests)+
   (td.length?table(['Проверка','Итог'],td,'criterionEvidence'):'')+
   split('Источник',origin)+requirementMap.supplements(k)+(p.stage?div(sub('Связь с моделью · '+p.stage),'evrow'):'')+
   (p.source_checked?pill('Источник сверен при импорте','info'):pill('Запись проекта'))+
   (p.amendment?.text?split('Текущая редакция',div(emphasis(p.amendment.text,tests.map(x=>x.quote)),'excerpt')):'')+
   (p.amendment?.notes||[]).map(z=>split(z.scope,div(esc(z.text),'excerpt'))).join('')+
   (p.lead?split('Ведущее основание',chip(p.lead,'basis',p.lead)+sub('  Проверяется отдельно')):'')+
   (tests.length===1&&!tests[0].retired?explainMeasurement(tests[0]):'')+
   (related.length?split('Сверки функций',sub('Эти результаты не входят в итог по пункту.')+
     table(['Функция и наблюдение','Итог'],related.map(t=>tr([str(t.title),modelGrade(t.passed)],'named',t.id)))):'')+
   (staged.length?split('Решения и согласования',reviewWindow.sourceLinks(k,staged)):'')+
   (form.length?split('Формальные функции',linksFor(form)):'')+
   (p.direct?.length?inspectorList('Наблюдения · '+p.direct.length,table(['Наблюдение','Итог'],p.direct.map(z=>{
     const outside=M.operating&&!z.observed;
     const excerpt=outside&&z.section==='scenarios'?M.operating.origin?.[z.id]?.id:null;
     return tr([z.section==='scenarios'&&!outside?chip(z.id,'quickCase',z.id):mono(z.id),
          outside?(excerpt?str('До отсечки')+sep+chip(excerpt,'quickCase',excerpt):sub('Вне расчёта')):modelGrade(z.passed)])
   }))):'')+
   rows('Остаётся',p.remaining||[],x=>div(esc(x),'evrow'))+raw(q,'Запись источника')+raw(p,'Все привязки'))
 if(q)rememberCriterion(M.criteria.some(a=>a.id===k)?'criteria':'basis',k)
}
function showContract(k){
 const t=(D.contract_results||[]).find(x=>x.id===k),x=M.contracts.find(c=>c.id===k)||t;
 if(!x)return;
 rememberMeasurement(null);
 const q=src[x.ref];
 const result=t?.result||{};
 const problems=t?.kind==='loss'?[]:result.experiments||[];
 side(k,heading(x.title,3)+div(chip(x.ref,'basis',x.ref)+modelGrade(t?.passed,t?.retired),'measureCard')+
     (t&&!t.retired&&t.passed===false?div(esc(mismatchCaption(t)),'observed failReason'):'')+
     (t&&!t.retired?clauseMeasurement(t,x)+clauseSignals(x,t):'')+
     split('Основание',div(emphasis(q?.text||x.quote,[x.quote]),'excerpt'))+
     format({'Вид проверки':criterionUse[x.use]})+
     rows('Сценарии',problems,y=>div((y.observation?.case?chip(y.observation.case,'quickCase',y.observation.case):'')+mono(y.owner)+' '+modelGrade(y.passed)+raw(y,y.observation?.case||y.owner||'Условия сценария'),'evrow'))+
     (result.worst&&existsTab('operation')?btn('Открыть режимы','tab','operation'):'')+
     raw(x,'Условия проверки')+raw(t?.result,'Результат модели'))
 rememberCriterion('tests',k)
 $('detail').dataset.testId=k
}
function scopeBoard(){
 const r=M.source_receipt,b=r?.book,c=r?.criteria,mark=M.proof||{};
 const labels={model:'В модели',test_only:'Только проверка',context:'По группе',operating:'Граница расчёта',none:'Без привязки'};
 const data=[...M.records,...M.criteria],checked=data.filter(x=>mark[x.id]?.active);
 const gap=x=>!['model','operating'].includes(mark[x.id]?.assignment);
 const filters=[['gap','Вне модели',gap],['test','Только в тесте',x=>mark[x.id]?.assignment==='test_only'],
   ['model','В модели',x=>!gap(x)],['unseen','Без прямого наблюдения',x=>!mark[x.id]?.tested],['all','Все действующие',()=>true]];
 const pick=filters.find(x=>x[0]===opts.scopeFilter)||filters[0];
 const areaTitles={internal:'Внутри',interface:'Стык',external:'Смежник',construction:'Конструкция',document:'Документы',acceptance:'Приёмка',mixed:'Несколько областей',unspecified:'Без границы'};
 const areaMap=new Map();
 for(const mod of M.modules)for(const ob of (mod.obligations||[]))for(const id of ob.refs){
   const z=areaMap.get(id);
   areaMap.set(id,z&&z!==ob.area?'mixed':ob.area);
 }
 const area=x=>areaMap.get(x.id)||'unspecified',base=checked.filter(pick[2]);
 const areaChoices=[['all','Все области · '+base.length],...Object.entries(areaTitles).filter(([k])=>checked.some(x=>area(x)===k))
    .map(([k,v])=>[k,v+' · '+base.filter(x=>area(x)===k).length])];
 const zone=areaChoices.some(([k])=>k===opts.coverageArea)?opts.coverageArea:'all';
 const filtered=base.filter(x=>zone==='all'||zone===area(x));
 const summary=stats([['Строки книги',b?pctx(b.matched,b.source_rows):'Нет сверки'],
    ['Сверено полей',b?num(b.cells):'—'],['Цитаты автора',c?pctx(c.matched+(M.scope_source?.receipt?.matched||0),M.criteria.length):'Нет сверки'],
    ['Вне выборки',b?num(b.outside):'—']]);
 const details=b?raw(r,'Сверенные поля и отпечатки'):note('Проверьте исходники через panel_source. Для сохранения результата используйте panel_attest.');
 if(!checked.some(x=>mark[x.id]?.assignment))return sheet(summary+details+note('Эта редакция не содержит новой проверки привязок.'));
 const bar=div(combo('coverageArea',areaChoices,zone,'Область выбранных пунктов')+spacer+filters.map(([key,title,f])=>btn(title+' · '+checked.filter(f).length,'scopeFilter',key,key===pick[0]?'on':'')).join(' '),'pager');
 const parts=page(filtered.filter(x=>match(x)),['Источник','Область','Действующий пункт','Содержание','Ведущий ID','Назначение'],x=>{
   const p=mark[x.id],s=p.amendment?.text||x.text;
   return tr([x.row?sub(M.source.edition+' · '+x.row):sub('Автор'),str(areaTitles[area(x)]||x.scope||'Критерий'),mono(x.id),
      str(clipped(s,148)),p.lead?mono(p.lead):'—',pill(labels[p.assignment]||'Не указано',gap(x)?'alert':'info')+
      (p.contracts?.length||p.diagnostics?.length?'<br>'+sub(p.contracts?.length?'Условие':'Диагностика'):'')],'basis',x.id)
 },50);
 sheet(summary+details+bar+parts,'Вне модели — нет прямой привязки к элементам или режимам. В эту подборку могут входить требования к документам и испытаниям.')
}
const sourceCauses={retired:'Снято',amendment:'Правка',conflict:'Расхождение',observations:'Нет опыта',source:'Источник',calculation:'Зависимости',owner:'Применимость'};
function sourceBoard(){
 const items=D.basis_queue||[];
 const shown=items.filter(x=>match([x.ref,x.text,x.source,x.locator,x.direct,x.failed,x.missing,sourceCauses[x.reason]]));
 const meaning=x=>x.operating&&x.reason==='observations'?
     x.selected?.length?'Сверить наблюдения':x.excluded_checks?'Вне расчёта':'Нет проверки':sourceCauses[x.reason];
 const issues=by(shown.map(r=>({label:meaning(r)})),'label').map(([k,rs])=>[k,rs.length]);
 return sheet(stats(issues)+page(shown,['Основание','Исходный пункт','Функций','С зависимыми',M.operating?'Итог совпал':'Расчёт','Расхождений','Причина'],x=>
   tr([mono(x.ref)+(x.row?'<br>'+sub('№ '+x.row):''),str(clipped(x.text.replace(/\\/g,'').split('\n')[0],125)),
       num(x.direct.length),num(x.touched.length),num((x.powered||x.calculated).length),num(x.failed.length),
       pill(meaning(x),x.failed.length?'bad':'alert')],'basisCase',x.ref),55),
   'Одна строка на основание. Выберите строку для перехода к функциям или проверкам.')
}
function basisCase(k){
 const x=(D.basis_queue||[]).find(q=>q.ref===k);
 if(!x)return;
 const tests=ids=>ids.map(id=>(D.contract_results||[]).some(z=>z.id===id)?chip(id,'named',id):mono(id)).join(' ');
 const done=new Set(x.calculated),powered=new Set(x.powered||[]),switched=new Set(x.changing||[]);
 const checked=x.operating?(x.selected||[]).filter(id=>!x.failed.includes(id)&&!x.missing.includes(id)):[];
 return side(k,btn('Исходный пункт','basis',k)+note(x.text.replace(/\\/g,''))+
   (x.failed.length?split('Расхождения',tests(x.failed)):'')+
   ((x.missing||[]).some(id=>!x.outside_links?.includes(id))?split('Данные',tests(x.missing.filter(id=>!x.outside_links?.includes(id)))):'')+
   (checked.length?split('Совпало в номинале',tests(checked)):'')+
   (x.operating?sub('Вне расчёта · '+x.excluded_checks+' проверок, '+x.outside_links.length+' полных опытов и свойств'):'')+
   (x.proposal.length?split('Предложения',x.proposal.map(id=>mono(id)).join(' ')):'')+
   table(x.operating?['Функция','Итог уровня','Переходы']:['Функция','Расчёт с зависимостями'],
      x.direct.map(n=>tr([chip(n,'showFn',n),...(x.operating?[
       powered.has(n)?pill('Совпал','info'):pill('Сверить','alert'),str(switched.has(n)?'Есть':'Нет')]:
       [pill(done.has(n)?'Есть':'Не завершён',done.has(n)?'info':'alert')])])))+
   format({'Редакции':x.revisions.join(', '),'Запросов':x.requests.length,'Источник':x.source})+
   raw({ref:x.ref,receipt:x.receipt,requests:x.requests,footprint:x.footprint,applies:x.applies},'Данные для владельца'))
}
function criteriaBoard(){
 const mode=sel.catalogue,applied=D.contract_results||M.contracts||[];
 const criterionIDs=new Set(M.criteria.map(c=>c.id));
 const other=M.criteria.length?applied.filter(x=>!criterionIDs.has(x.ref)):[],tests=mode==='other'?other:applied;
 setbar(modeBar()+spacer+inp('Основание, цитата, ID'));
 if(mode==='scope')return scopeBoard();
 if(mode==='origins')return sourceBoard();
 if(mode==='routes')return requirementMap.routes();
 if(mode==='roles')return requirementMap.conditions();
 if(mode==='comparisons')return requirementMap.comparisons();
 if(mode==='sourcePorts')return requirementMap.sourcePorts();
 if(mode==='experiments')return requirementMap.experiments();
 if(mode==='matrix')return matrixBoard(applied);
 if(opts.criterionLink){
   const list=(mode==='tests'||mode==='other')?tests:mode==='criteria'?M.criteria:M.records;
   const position=list.findIndex(x=>x.id===opts.criterionLink.key);
   if(position>=0)pg=Math.floor(position/(mode==='tests'||mode==='other'?90:55))
 }
 if(mode==='tests'||mode==='other')return sheet(page(tests.filter(x=>match(x)),['Основание','Цитата','Проверка','Роль','Итог'],x=>tr([mono(x.ref),str(x.quote),btn(x.title,'named',x.id,'testTitle'),div(str(criterionUse[x.use]),'roleLabel'),modelGrade(x.passed,x.retired)],'named',x.id)),'Выберите проверку, чтобы увидеть результат и исходный текст.');
 const data=mode==='criteria'?M.criteria:M.records;
 const sourceRow=q=>M.proof?.[q.id]||{};
 const active=data.filter(x=>sourceRow(x).active!==false);
 const named=active.filter(x=>applied.some(t=>t.ref===x.id&&!t.retired));
 const seen=active.filter(x=>sourceRow(x).direct?.some(t=>t.observed));
 const summary=stats([['Всего',data.length],['Есть наблюдение',seen.length],['Есть проверка',named.length],['Отменено',data.length-active.length]]);
 sheet(summary+page(data.filter(x=>match(x)),['ID','Требование','Основание оценки','Функций','Критерии проверки'],x=>{
  const p=sourceRow(x),cl=applied.filter(t=>t.ref===x.id&&!t.retired);
  return tr([mono(x.id)+(x.row?'<br>'+sub('№ '+x.row):''),str(clipped(x.text.replace(/\\/g,'').split('\n')[0],150)),pill(p.stage||'Без расчёта',p.level==='contract'?'info':p.level==='linked'?'plain':'alert'),num(p.links?.logic?.length||0),cl.length?cl.map(t=>btn(t.id,'named',t.id,'recordLink '+(t.passed===true?'good':t.passed===false?'bad':'alert'),t.title)).join(' '):sub('Не задан')],'basis',x.id)
 },55),'Связь с опытом и проверка точной цитаты учитываются отдельно. Строка открывает полный текст.')
}
function modulesBoard(){
 const data=M.modules,progress=dict(D.module_progress,'module');
 const parents=M.parents||[];
 let content=heading('Модули · '+data.length);
 content+=page(data.filter(x=>match(x)),['Модуль','Назначение','Функций','Цепей','Оснований'],x=>tr([readings.moduleLabel(x.id),str(x.title),num(progress[x.id]?.total??Object.keys(x.logic||{}).length),num(x.duties?.length||0),num(x.applies?.length||0)],'modInfo',x.id));
 if(parents.length)content+=split('Подключённые редакции',table(['Проект','Редакция','Отпечаток'],parents.map(x=>tr([esc(x.name),str(x.revision),mono(x.fingerprint?.slice(0,22))],'parent',x.name))));
 sheet(content+raw(M.settings,'Параметры поиска')+raw(M.source,'Исходный документ')+(M.frozen?raw(M.frozen,'Происхождение снимка'):''))
}
function journalBoard(){
 const p=sel.journal;
 if(p!=='modules')return reviewWindow.board(p);
 setbar(modeBar()+spacer+inp('Поиск'));
 return modulesBoard()
}
function branchColour(status){
 return ({current:'blue',selected:'g',missing:'warn',candidate:'blue',rejected:'caption'})[status]||'caption'
}
function branchOutcome(x) {
 const base=branchName[x.status]||x.status;
 const selected=x.status==='selected';
 if(x.input_check==='conflict')return [selected?'Выбран · вход несовместим':'Вход несовместим','r','bad'];
 if(x.input_check==='unknown'&&x.status!=='rejected')return [base+' · вход не проверен','warn','alert'];
 return [base,branchColour(x.status),selected?'good':x.status==='missing'?'alert':'plain']
}
function branchBoard(){
 if(['equipment','admission','constraints','policies'].includes(sel.branch))return decisionEvidence.branch(sel.branch);
 const tree=D.search_tree||[];
 if(!tree.length){setbar('');return sheet(note('Для этой сборки нет перебора.'))}
 if(sel.branch==='list'){
  const types=uniq(tree.map(x=>x.stage));
  setbar(modeBar()+combo('stageFilter',[['*','Все проходы'],...types.map(k=>[k,stageName[k]||k])],opts.stageFilter||'*','Проход')+spacer+inp('Участок, артикул, причина'));
  const rows=tree.filter(x=>(!opts.stageFilter||opts.stageFilter==='*'||x.stage===opts.stageFilter)&&match(x));
  return sheet(page(rows,['Проход','Участок','Ветвей','Результат','Исключено','Нет данных'],q=>{
    const picked=q.branches.filter(v=>['selected','current'].includes(v.status));
    return tr([readings.signed(cadMarks.choice('stageFilter',q.stage),str(stageName[q.stage]||q.stage)),Object.hasOwn(names,q.key)?readings.signal(q.key):mono(q.key),num(q.branches.length),picked.length?picked.map(x=>pill(x.name+(x.input_check==='conflict'?' · вход несовместим':x.input_check==='unknown'?' · вход не проверен':''),branchOutcome(x)[2])).join(' '):sub(q.branches[0]?.reason||'Нет выбора'),num(q.branches.filter(b=>b.status==='rejected').length),num(q.missing)],'limb',q.id)
  }),'Каждая ветвь описывает вариант для одного участка. Выберите участок.')
 }
 const candidates=uniq(tree.flatMap(t=>t.targets));
 const pick=candidates.includes(opts.target)?opts.target:candidates.includes(opts.signal)?opts.signal:candidates.includes(chosen)?chosen:candidates[0]||'';
 opts.target=pick;
 const connected=tree.filter(x=>x.targets.includes(pick)||!x.targets.length&&x.id===opts.limb);
 const current=connected.find(v=>v.id===opts.limb)||connected.find(x=>x.stage==='time')||connected[0]||tree[0];
 opts.limb=current.id;
 const groupNames=uniq(connected.map(q=>q.stage));
 const peers=connected.filter(q=>q.stage===current.stage);
 const list=current.branches.map((v,i)=>({...v,i})).sort((a,b)=>['selected','current','candidate','missing','rejected'].indexOf(a.status)-['selected','current','candidate','missing','rejected'].indexOf(b.status));
 const pages=Math.max(1,Math.ceil(list.length/7));
 opts.twig=Math.min(opts.twig||0,pages-1);
 const shown=list.slice(7*opts.twig,7*opts.twig+7);
 setbar(modeBar()+combo('target',candidates.map(y=>[y,y+' · '+clipped(names[y]?.title||DUTY[y]?.title||'Подбор',37)]),pick,'Участок')+
    (peers.length>1?combo('limb',peers.map(q=>[q.id,q.key]),current.id,'Конкретное решение'):'')+spacer+
    (pages>1?btn('‹','twig',Math.max(0,opts.twig-1))+sub((opts.twig+1)+' / '+pages)+btn('›','twig',Math.min(pages-1,opts.twig+1)):'')+
    (D.logic[pick]?crossLinks(pick):DUTY[pick]&&existsTab('power')?cadButton('Ветвь · '+pick,'route',pick,'power'):''));
 const H=Math.max(460,shown.length*86+88,groupNames.length*96+98),cy=H/2+20;
 const rootX=24,bar=303,stepX=352,stepEnd=629,trunk=684,leaf=738,end=1250;
 let wires='',highlight='',views='';
 const trunkPath=(d,active)=>{
   wires+=path(d,'stream pale');
   if(active)highlight+=path(d,'stream picked')
 };
 let s=txt(rootX,31,D.logic[pick]?'ФУНКЦИЯ':'ОБЪЕКТ','zone','start')+txt(stepX,31,'ЭТАПЫ ВЫБОРА','zone','start')+
   txt(leaf,31,(stageName[current.stage]||current.stage).toUpperCase(),'zone','start')+
   txt(end,31,'Ветвей  '+list.length,'small','end')+ln(rootX,48,end,48,'thin');
 const stepAt=i=>cy+(i-(groupNames.length-1)/2)*96;
 const leafAt=j=>cy+(j-(shown.length-1)/2)*86;
 const tip=(x,y,hot)=>dot(x,y,hot?3.8:2.7,hot?'var(--accent)':'var(--snap)');
 groupNames.forEach((kind,i)=>{
   const y=stepAt(i);
   const related=connected.filter(x=>x.stage===kind),active=kind===current.stage;
   trunkPath('M255 '+cy+'H'+bar+'V'+y+'H'+stepX,active);
   const stage=active?current:related[0],selected=stage.branches.find(x=>['selected','current'].includes(x.status));
   const many=related.length>1&&!active,explain=many?related.length+' реш. · '+related.reduce((n,q)=>n+q.branches.length,0)+' ветв.':stage.key;
   const subtitle=many?'Выбрать решение':selected?selected.name:'Вариант не выбран';
   const timing=({hold:'pulse',ton:'onDelay',tof:'offDelay',edge:'trigger',latch:'memory',qualify:'memory'})[names[pick]?.behavior]||'pulse';
   const root=M.drawing_terms?.[pick]?.expr,op=Array.isArray(root)?({'&':'and','|':'or','!':'not'})[root[0]]:'signal';
   const stageSign=({formula:op,conductors:'open',time:timing,power:schemaInk.duty(pick),
     hardware:schemaInk.duty(pick)||schemaInk.branch(names[pick])||schemaInk.signal(pick),
     supply:schemaInk.domain(names[pick]?.domain),phase:'ac',topology:'signal'})[kind];
   const box=rect(stepX-3,y-36,stepEnd-stepX+6,72,'hotzone',0)+
     schemaInk.figure(stageSign||'signal',stepX+32,y,1.1,active?'var(--accent)':'var(--ink)')+
     (active?ln(stepEnd-2,y-30,stepEnd-2,y+30,'inkFocus'):'');
   views+=group('limb',box+tip(stepX,y,active)+txt(stepX+63,y-13,stageName[kind]||kind,active?'title blue':'title','start')+
    txt(stepX+63,y+7,clipped(explain,24),'tech','start')+txt(stepX+63,y+25,clipped(subtitle,30),'caption','start'),stage.id,stage.key+' · '+subtitle);
   if(!active)return;
   shown.forEach((item,j)=>{
     const sy=leafAt(j),yes=item.status==='selected'||item.status==='current';
     trunkPath('M'+stepEnd+' '+y+'H'+trunk+'V'+sy+'H'+leaf,yes);
     const descr=branchDetail(item),[status,colour]=branchOutcome(item);
     const title=clipped(item.name,Math.max(12,Math.floor((end-leaf-88-draftTextWidth(status,'13px',false))/8.3)));
     const second=descr||titleReason(item.reason),third=descr?titleReason(item.reason):stage.scope||'';
     const block=rect(leaf,sy-35,end-leaf+4,71,'hotzone',0)+tip(leaf,sy,yes)+
       schemaInk.figure(stageSign||'signal',leaf+31,sy,1,yes?'var(--accent)':'var(--muted)')+
       txt(leaf+60,sy-13,title,yes?'tech blue':'tech','start')+txt(end,sy-13,status,colour,'end')+
       txt(leaf+60,sy+7,clipped(second,56),yes?'blue':'caption','start')+
       txt(leaf+60,sy+25,clipped(third,57),item.input_check==='conflict'?'r':'caption','start')+
       (j+1<shown.length?ln(leaf+15,sy+40,end,sy+40,'thin'):'');
     views+=group('branchInfo',block,item.i,item.name+' · '+item.reason)
   })
 });
 const baseName=names[pick]?.title||DUTY[pick]?.title||M.name;
 const source=rect(rootX-2,cy-68,234,132,'hotzone',0)+schemaInk.figure(schemaInk.signal(pick),rootX+24,cy-37,1.32,'var(--accent)')+
   txt(rootX+55,cy-33,clipped(pick||current.key,19),'tech blue','start')+
   txt(rootX,cy+5,clipped(baseName,31),'caption','start')+
   txt(rootX,cy+28,'Решений  '+connected.length+'   ·   Ветвей  '+connected.reduce((a,b)=>a+b.branches.length,0),'small','start')+tip(255,cy,true);
 s+=wires+highlight+views+group(D.logic[pick]?'showFn':DUTY[pick]?'duty':'branchRoot',source,pick,baseName);
 draw(end+24,H,s,'Выберите этап. Затем выберите ветвь, чтобы увидеть причину решения.');
 viewLegend([['selected','Выбранный путь'],['inactive','Другие ветви']])
}
function branchDetail(x){
 if(x.formula)return word(x.formula);
 if(x.nominal!=null)return num(x.nominal,4)+' мс    ·    '+num(x.low,4)+' … '+num(x.high,4)+' мс';
 if(x.violations!=null)return 'Нарушений '+x.violations+'   ·   Δ '+num(x.max_excess,3)+' А';
 return [x.count!=null?x.count+' шт.':'',x.depth!=null?'Глубина '+x.depth:'',x.ma!=null?num(x.ma)+' мА':'',x.mm!=null?num(x.mm)+' мм':'',x.cost!=null?num(x.cost):''].filter(Boolean).join('    ·    ')
}
function branchInfo(index){
 const selected=D.search_tree.find(x=>x.id===opts.limb),q=selected.branches[index];
 const extra=q.formula?div(mono(word(q.formula)),'formula'):'';
 const [label,,tone]=branchOutcome(q);
 side(selected.key,heading(q.name,3)+pill(label,tone)+
   note(titleReason(q.reason),q.input_check==='conflict')+extra+(!extra&&branchDetail(q)?note(branchDetail(q)):'')+
   (q.input_check&&existsTab('schedule')?div(btn('Сравнить исполнения','compareInputs',selected.key)+
     (existsTab('catalogue')?(q.checks||[]).map(id=>chip(id,'openCriterion',id)).join(''):''),'evrow'):'')+
   (q.solver?format({'Поиск контрпримера':q.solver==='unsat'?'Противоречий нет в данной модели':q.solver==='sat'?'Есть контрпример':q.solver}):'')+
   (q.example&&Object.keys(q.example).length?raw(q.example,'Контрпример'):'')+split('Зависимые участки',linksFor(selected.targets))+
   (selected.detail?raw(selected.detail,'Задание'):'')+raw(q,'Ветвь')+raw(M.regions?.[opts.target]||M.settings,'Параметры'))
}
function windowStyle(q){return q.status==='inside'?'good':q.status==='cancelled'?'plain':q.status==='unresolved'?'alert':'bad'}
const windowName={inside:'В окне',cancelled:'Отмена',open:'Не завершено',unresolved:'Нет данных',early:'Раньше',late:'Позже',outside:'Вне окна'};
const timerName={ton:'Задержка',hold:'Импульс',tof:'Задержка возврата',pickup:'Включение',release:'Отключение'};
const ms=v=>v==null?'—':num(v,4)+' мс';
function scheduleBoard(){
 const links=D.timing_couplings||[],all=D.command_limits||[],items=D.command_windows||[];
 const switches=modeBar();
 const mode=sel.schedule;
 if(['ownership','deviations','replies','strokes','missed','restore','decisions'].includes(mode))return chronology.board(mode,switches);
 if(mode==='diagram'&&D.sample_intervals?.length)return intervalPlot(switches);
 if(mode==='bounds'&&D.interval_scope)return boundsBoard(switches);
 if(mode==='fit'&&D.time_fit?.length)return fitBoard(switches);
 if(mode==='devices'&&D.timer_sets?.length)return coupledBoard(switches);
 if(mode==='starts'&&D.timer_limits?.length)return timerStarts(switches);
 if(mode==='candidates'&&D.timer_screen?.length)return candidateBoard(switches);
 if(mode==='ports'&&D.timer_port_events?.length)return timerPortBoard(switches);
 if(mode==='guards'&&D.pulse_guards?.length)return anchorsBoard(switches);
 if(mode==='pulses'&&D.pulse_outputs?.length)return pulseBoard(switches);
 if(mode==='order'&&links.length){
  const key=Math.min(Number(opts.order)||0,links.length-1),x=links[key];
  setbar(switches+((D.corner_disagreements||[]).length?btn('Расхождения','jump','schedule|deviations'):'')+(links.length>1?combo('order',links.map((x,i)=>[i,x.source+' → '+x.sink]),key,'Связь'):'')+spacer+
     btn('Источник','centerFn',x.source)+btn('Получатель','centerFn',x.sink)+btn('Основания','delay',key));
  const runs=x.trials||[];
  const H=238+Math.max(2,runs.length)*151;
  const mx=1.08*Math.max(...runs.flatMap(q=>[q.producer_ms,q.receiver_ms]),1),pos=v=>302+v/mx*783;
  let s=txt(15,36,'ПЕРЕДАЧА КОМАНДЫ','zone','start')+txt(15,76,x.source,'title','start')+edge(268,71,336,71,'stream picked','var(--accent)')+txt(354,76,x.sink,'title','start')+
     txt(669,40,'Номинальный запас','caption','start')+txt(669,76,ms(x.nominal),'title','start')+
     txt(877,40,'Расчёт с разбросом','caption','start')+txt(877,76,x.minimum==null?'Нет данных':num(x.minimum,4)+' … '+ms(x.maximum),x.minimum==null?'title warn':x.minimum<=0?'title r':'title g','start');
  s+=ln(15,104,1201,104,'stream pale');
  const step=10**Math.floor(Math.log10(mx/5))*([1,2,5,10].find(z=>10**Math.floor(Math.log10(mx/5))*z>=mx/7)||10);
  for(let t=0;t<=mx+1e-8;t+=step){
    s+=ln(pos(t),152,pos(t),H-67,'stream pale')+txt(pos(t),139,num(t,4),'small');
  }
  s+=txt(1200,139,'Δt, мс','caption','end');
  runs.forEach((q,i)=>{
   const y=184+i*151,negative=q.reserve_ms<=0;
   const isSeparate=q.basis==='separate_edges';
   const contact=pos(q.producer_ms),receiver=pos(q.receiver_ms);
   let z=txt(15,y-4,({device_only:'Только аппараты',separate_edges:'Разброс двух фронтов'})[q.basis]||q.basis,'title','start')+
     txt(15,y+21,q.case||'Только расчёт','tech','start')+txt(15,y+43,!q.case?'Нет опыта':q.responded?'Отклик есть':'Отклика нет',!q.case?'warn':q.responded?'g':'r','start')+
     txt(15,y+66,!q.case?'':q.samples?'Нарушения    '+q.violations+' / '+q.samples.length:q.accepted?'Критерии выполнены':'Нарушено проверок   '+q.failed,q.accepted?'g':'r','start')+
     txt(278,y+2,'Импульс','caption','end')+txt(278,y+43,'Ожидание','caption','end')+
     rect(pos(0),y-16,Math.max(1,contact-pos(0)),25,'timebar',1)+rect(pos(0),y+25,Math.max(1,receiver-pos(0)),25,negative?'timebar missed':'timebar delay',1)+
     txt(Math.max(pos(0)+105,contact-8),y+2,ms(q.producer_ms),'tech','end')+txt(Math.max(pos(0)+105,Math.min(receiver,contact)-8),y+43,ms(q.receiver_ms),'tech','end')+
     ln(contact,y+9,contact,y+75,'stream')+ln(receiver,y+50,receiver,y+75,'stream')+ln(contact,y+68,receiver,y+68,negative?'stream missed':'stream picked')+
     txt(1200,y+2,'Запас','caption','end')+txt(1200,y+27,ms(q.reserve_ms),negative?'title r':'title g','end');
   s+=group('trial',z,key+'|'+i,q.first?.expr||q.case)
  });
  s+=txt(15,H-22,clipped(x.scope,141),'caption','start');
  return draw(1220,H,s,'Нажмите на расчётный случай для точного момента проверки и фактических фронтов.')
 }
 if(mode==='windows'){
  const selection=opts.timerFilter||'*';
  setbar(switches+combo('timerFilter',[['*','Все функции'],...uniq(items.map(q=>q.signal)).map(k=>[k,k])],selection,'Команда')+spacer+inp('Сценарий'));
  return sheet(page(items.map((x,i)=>({...x,i})).filter(x=>(selection==='*'||selection===x.signal)&&match(x)),['Сценарий','Команда','От, мс','До, мс','Мин','Допуск и факт','Факт','Макс','Запас, мс','Результат'],x=>tr([mono(x.case),readings.signal(x.signal),num(x.begin,4),num(x.end,4),num(x.low,4),readings.span(x.low,x.high,x.ms,x.ms,'мс',x.status!=='cancelled'),num(x.ms,4),num(x.high,4),val(x.margin,4),pill(windowName[x.status]||x.status,windowStyle(x))],'eventWindow',x.i)),'Миллисекунды. Отменённый импульс отличаем от выдержанного интервала.')
 }
 setbar(switches+spacer+inp('Команда, аппарат'));
 sheet(page(all.filter(x=>match(x)),['Функция','Поведение','Таймер','Мин, мс','Номинал','Макс, мс','Допуск и факт','Факт от','Факт до','Замеров','Отмен','Вне окна'],x=>{
  const failures=Object.entries(x.results).reduce((n,[t,v])=>n+(['inside','cancelled'].includes(t)?0:v),0);
  return tr([readings.signal(x.signal),str(timerName[x.kind]||x.kind),str(x.article),val(x.low,4),val(x.nominal,4),val(x.high,4),readings.span(x.low,x.high,x.minimum,x.maximum),val(x.minimum,4),val(x.maximum,4),num(x.complete),num(x.results.cancelled||0),failures?pill(failures,'bad'):x.complete?pill('0','good'):pill('Нет опыта','alert')],'timerInfo',x.signal)
 }),'Выберите функцию для просмотра принятых допусков и измерений. Значения в миллисекундах.')
}
function displayTrial(key){
 const [i,j]=key.split('|'),q=D.timing_couplings[i],run=q.trials?.[j];
 let body=heading(q.source+' → '+q.sink,3)+note(q.scope);
 if(D.corner_disagreements?.length)body+=chip('Нарушенные условия','jump','schedule|deviations');
 if(run?.samples)body+=split('Эпизоды при этом допущении',table(['Сценарий','Отклик','Нарушения'],run.samples.map(r=>tr([chip(r.case,'quickCase',r.case),test(r.responded),val(r.failed)]))));
 if(run?.case){
   body+=chip(run.case,'quickCase',run.case)+format({'Команда':ms(run.producer_ms),'До срабатывания':ms(run.receiver_ms),'Запас':ms(run.reserve_ms),'Отклик':run.responded?'Есть':'Отсутствует','Нарушено проверок':run.failed})+
   (run.first?split('Первое нарушение · '+ms(run.first.t),div(mono(word(run.first.expr)),'cond')+format(run.first.state||{})):'')+
   split('Фронты в модели, мс',table(['Функция','Начало','Конец'],[[q.source,run.producer_edges],[q.sink,run.receiver_edges]].flatMap(([name,a])=>a.map(z=>tr([mono(name),val(z[0],4),val(z[1],4)])))))+raw(run,'Крайний случай')
 }
 side('Интервал',body+split('Основания',references(q.refs))+raw(q,'Все случаи'))
}
function operatingBoard(){
 const p=sel.operation,all=D.operating_limits||[],list=all.map((v,i)=>({...v,i})).filter(v=>p==='all'||v.base);
 setbar(modeBar()+spacer+(existsTab('current')?btn('Расчёт токов','jump','current|admission'):''));
 if(!list.length)return sheet(note('Ограничения режимов в этой модели не рассчитывались.'));
 let body='';
 for(const [family,items]of by(list,'family')){
  const base=items[0].base;
  const summary=heading(family+(base?' · основной состав':' · чувствительность'),3);
  const data=items.map(x=>{
   const w=x.worst||{};
   return tr([str(regimeName[x.regime]||x.regime),mono(pctx(x.used,x.all_rows)),val(x.excluded),
      x.failed?pill(num(x.failed)+' из '+num(x.used),'bad'):x.passed===true?pill('0 из '+num(x.used),'good'):pill('Неполные данные','alert'),
      mono([w.area,w.mode,w.profile].filter(Boolean).join(' · ')),str([w.line,w.pole].filter(Boolean).join(' · ')),
      val(w.unit==null?null:w.unit*2),pill(num(w.delta,4),w.delta<0?'bad':w.delta==null?'alert':'good')],'scenarioPeak',x.i)
  });
  body+=summary+table(['Условие','Учтено / всего','Исключено','Нарушений','Худший режим','Участок','Заряд, А','Запас, А'],data)
 }
 const cur=list.filter(x=>x.base&&x.regime==='regulated')[0];
 if(p==='base'&&cur){
  body+=heading('Запас в худшем режиме',3);
  const mx=Math.max(...list.map(x=>Math.abs(x.worst?.delta||0)),1);
  body+=div(list.map(x=>{
   const v=x.worst?.delta;
   return '<button class="meter" '+a('scenarioPeak',x.i)+'><span>'+esc(regimeName[x.regime]||x.regime)+'</span><svg viewBox="0 0 680 31"><path d="M340 0V31" class="stream"/>'+
      (v==null?'':rect(v<0?340-325*-v/mx:340,7,325*Math.abs(v)/mx,17,v<0?'barbad':'barok',0))+'</svg><strong class="'+(v<0?'badtext':'')+'">'+esc(num(v,4))+' А</strong></button>'
  }).join(''),'bars');
 }
 sheet(body+note('Один режим может входить в несколько строк. Отрицательный запас означает перегрузку. При невозможности заряда сохраняется проверка при 0 А.'),'Выберите строку, чтобы увидеть токи по фазам и нейтрали в худшей точке.')
}
async function showPeak(i){
 const row=D.operating_limits[i],w=row.worst;
 await dataStage(row.basis,'sized_meta','electric_meta');
 const x=w?D[row.basis]?.find(z=>z.family===row.family&&Object.entries(w).every(([k,v])=>z[k]===v)):null;
 const info=row.basis==='sized_electrical'?D.sized_meta:D.electric_meta;
 const phases=x?.phases?.map((a,i)=>tr([str(info?.refs?.[i]??i+1),...a.map(n=>val(n,3))]))||[];
 side(row.family+' · '+(regimeName[row.regime]||row.regime),
  format({'Проверено':pctx(row.used,row.all_rows),'Нарушения':row.failed,'Не хватает режимов':row.missing_modes})+
   (w?split('Минимальный запас',format({'Режим':[w.area,w.mode,w.profile].join(' · '),'Участок':[w.line,w.pole].join(' · '),'Задание зарядных устройств':num(2*w.unit)+' А','ΔI':num(w.delta,4)+' А'})):'')+
   (phases.length?split('Расчёт RMS, А',table(['Линия','L1','L2','L3','N'],phases)):'')+
   (x?raw(x,'Расчётная точка'):'')+raw(row,'Выборка'))
}
function progressBoard(){
 const all=D.functions||[],summary=D.module_progress||[],p=sel.progress;
 const byModule=opts.focusModule||'*';
 const showMemory=['storage','pairs'].includes(p)&&D.history_columns?.length;
 const controls=modeBar();
 if(p==='support'&&all.some(x=>x.chain))return lineageView(controls,all);
 if(p==='response'&&D.interventions?.some(x=>x.response))return responseView(controls);
 if(p==='terms'&&D.inline_terms?.length)return embeddedView(controls);
 setbar(controls+
   (p==='modules'||showMemory?'':combo('focusModule',[['*','Все модули'],...summary.map(x=>[x.module,x.module])],byModule,'Модуль'))+spacer+inp('Функция, причина, ID'));
 if(showMemory)return memoryTable(p);
 const top=stats([['Всего функций',all.length],['Проверка выхода',all.filter(x=>Object.keys(x.checks).length).length],['Уровни 0 и 1',all.filter(x=>Object.keys(x.checks).length===2).length],['Расчёт совпал',all.filter(x=>x.calculated??x.model_observed).length],['Из них с актуальными основаниями',all.filter(x=>x.model_observed).length],['Исполнение открыто',all.filter(x=>x.execution_open?.length).length]]);
 if(p==='modules'&&functionalRoutes.modules(controls,summary,top))return;
 if(p==='modules')return sheet(top+page(summary.filter(x=>match(x)),['Модуль','Назначение','Всего','Проверка выхода','Уровни 0 и 1','Стыки¹','Действие и стыки'],x=>tr([readings.moduleLabel(x.module),str(x.title),num(x.total),readings.count(x.direct,x.total),readings.count(x.both,x.total),x.has_joins?mono(pctx(x.joins,x.has_joins)):sub('—'),pill(pctx(x.model_observed,x.total),x.total&&x.model_observed===x.total?'good':'plain')],'filterModule',x.module)),'¹ Показано, у скольких функций проверены все стыки. В знаменателе учтены только функции со стыками. Приёмка оборудования учитывается отдельно.');
 const list=all.filter(x=>(p==='all'||!x.model_observed||x.execution_open?.length||x.counterexamples?.length)&&(byModule==='*'||x.module===byModule)&&match([x.signal,x.title,x.module,D.logic?.[x.signal]?.expr,x.refs,uniq([...x.reasons,...x.execution_open]).map(n=>problemLabels[n]||n)]));
 if(opts.functionLink){
  const index=list.findIndex(x=>x.signal===opts.functionLink);
  if(index>=0)pg=Math.floor(index/90)
 }
 function functionStatusRow(x){
   const signal=readings.signal(x.signal,'<span class="mono fnName">'+esc(x.signal)+'</span><br>'+sub(x.module));
   const expr=D.logic?.[x.signal]?.expr;
   const rule=div(str(x.title)+(expr!=null?'<span class="fnExpr">'+esc(expr)+'</span>':''),'fnRule');
   const levels=['0','1'].map(n=>readings.proof(n,x.checks)).join(' ');
   const execution=uniq(x.execution_open);
   const pending=uniq(x.reasons).filter(n=>!execution.includes(n));
   const issues=readings.issues;
   const note=(x.calculated===true&&!x.model_observed?pill('Расчёт совпал','plain')+' ':'')+issues(pending,x.model_observed);
   return tr([signal,rule,levels,x.joins.length?pctx(x.demonstrated.length,x.joins.length):sub('—'),note,(execution.length?issues(execution):sub('Нет замечаний'))],'showFn',x.signal)
 }
 sheet(top+page(list,['Функция','Назначение и условие','Уровни','Стыки','В модели','Проверить исполнение'],functionStatusRow),'Строка открывает формулу, основания и протоколы. Совпадение расчёта не подтверждает исполнение.')
}
function joinsBoard(){
 if(Object.hasOwn(functionalRoutes.stages,sel.joins))return functionalRoutes.board(sel.joins,modeBar());
 const all=D.joins||[],current=opts.joinPick||'*';
 const options=workModes(tab);
 setbar(modeBar(options)+combo('joinPick',[['*','Весь проект'],...uniq(all.flatMap(x=>[x.source,x.sink])).sort().map(x=>[x,x])],current,'Функция')+spacer+inp('Функция, модуль'));
 const take=x=>sel.joins==='all'||(sel.joins==='internal'?x.internal:sel.joins==='crossing'?!x.internal:sel.joins==='paired'?x.demonstrated:sel.joins==='gaps'?!x.demonstrated:x.status===sel.joins);
 const filtered=all.map((q,i)=>({...q,i})).filter(x=>(current==='*'||current===x.source||current===x.sink)&&take(x)&&match([x.first,x.second,x.source,x.sink,...(x.isolation?.must_change||[])]));
 const summary=by(filtered,'status').map(([k,v])=>[reasonName[k]||k,v.length]);
 const row=x=>{
   const q=x.isolation,s=q?.must_change||[];
   const companion=x.demonstrated?sub('—'):s.length?mono(s.join(' или ')):q?.reason==='static_only'?sub('Нужна пара'):sub('—');
   return tr([sub(x.first),readings.signal(x.source),readings.signal(x.sink),sub(x.second),readings.channels(x.observed),num(x.observed.reduce((a,b)=>a+b,0)),companion,
        pill(reasonName[x.status]||x.status,x.demonstrated?'good':'alert')],'pair',x.i)
 };
 sheet(stats(summary)+page(filtered,['Откуда','Вход','Получатель','Куда','00 · 01 · 10 · 11','Состояний','Что ещё меняется','Результат'],row),'Для одиночной проверки остальные входы получателя должны совпасть. Выберите строку, чтобы сравнить состояния.')
}
async function isolationDetail(x){
 const q=x.isolation,m=q.observed,other=q.must_change;
 const notices={
   required:'Когда меняются вход и результат, вместе с ними обязательно меняется ещё один вход.',
   one_of:'При смене входа и результата обязательно меняется хотя бы один из указанных сигналов.',
   static_only:'Расчёт допускает такую пару. Получение этих состояний во времени ещё не подтверждено.',
   no_joint_change:'В статической модели эти два сигнала не могут оба изменить уровень.',
   model_conflict:'Наблюдаемые состояния противоречат статической модели.',
   unknown:'Причину пока выделить не удалось.'
 };
 let view=note(notices[q.reason],q.reason==='model_conflict');
 if(other.length)view+=linksFor(other);
 if(!m&&!q.target)return view;
 if(m){
   await dataStage('frames','frame_signals');
   const list=m.frames.map(i=>D.frames?.find(f=>f.seq===i)).filter(Boolean);
   view+=split('Ближайшие состояния',list.map(f=>chip('№ '+f.seq+' · '+f.scenario+' · '+ms(f.t),'frame',f.seq+'|'+x.sink)).join(' '));
 }
 const show=(states,k)=>{const t=states?.[k];return !t?sub('—'):t[0]===t[1]?mono(t[0]):pill(t.join(' → '),other.includes(k)?'alert':'plain')};
 view+=table(['Сигнал','В модели',...(q.target?['Цель опыта']:[])],[x.source,x.sink,...x.context].map(k=>
   tr([mono(k),show(m?.levels,k),...(q.target?[show(q.target,k)]:[])],'showFn',k)));
 if(m)view+=sub('Других изменившихся входов · '+m.count);
 return view
}
async function joinDetail(i){
 const x=D.joins[i],pair=Array.isArray(x.witness)?x.witness:[];
 let proof='';
 if(x.intervention){
   const z=x.intervention;
   proof=split('Две истории одного события',chip(z.case,'quickCase',z.case)+
     format({'Сдвинут вход':z.input,'Было':ms(z.at_ms),'Стало':ms(z.shifted_ms),'Изменился источник':ms(z.source_at),'Изменился получатель':ms(z.observed_at)})+
     table(['Сигнал','Исходный','Сдвиг'],Object.entries(z.state).map(([n,v])=>tr([mono(n),val(v[0]),val(v[1])])) )+
     note(z.scope)+(z.original_check?note('При сдвиге изменился ответ в '+ms(z.original_check.t)+' · '+z.original_check.expr,true):''))
 }else if(x.conditioned){
   const z=x.conditioned;
   proof=split('Два опыта с общим условием',chip(z.case,'quickCase',z.case)+
     format({'Условие в обоих опытах':z.guard+' = '+z.guard_value,'Изменён вход':z.input+' → '+z.value,
       'Момент изменения':ms(z.at_ms),'Отклик':ms(z.observed_at),'Задержка':ms(z.delay_ms)})+
     table(['Сигнал','Опыт А','Опыт Б'],Object.entries(z.state).map(([n,v])=>tr([mono(n),val(v[0]),val(v[1])])))+
     note('Сопоставлены обе истории до отклика. Данные изделия требуют отдельного подтверждения.')+
     (z.first_conflict_ms!=null?note('С '+ms(z.first_conflict_ms)+' показания противоречат друг другу.',true):''))
 }else if(x.stimulus){
   const z=x.stimulus;
   proof=split('Опыт с одним изменением',chip(z.case,'quickCase',z.case)+
     format({'Внешний вход':z.input,'Уровень':String(z.value),'Изменение':ms(z.at_ms),
          'Различие на входе узла':ms(z.source_at),'Различие на выходе':ms(z.observed_at)})+
     table(['Сигнал','Исходный','Опыт'],Object.entries(z.state).map(([n,v])=>tr([mono(n),val(v[0]),val(v[1])])))+
     note(z.scope)+(z.first_conflict_ms!=null?note('С '+ms(z.first_conflict_ms)+' показания противоречат друг другу. Этот участок исключён из пары.'): '')+
     (z.original_check?note('Исходное ожидание изменилось в '+ms(z.original_check.t)+' · '+z.original_check.expr,true):''))
 }else if(x.history_pair){
   const z=x.history_pair;
   const edges=a=>a.length?a.map(ms).join(' · '):'—';
   proof=split('Первое различие в '+ms(z.observed_at),
     table(['Опыт','Фронты '+x.source,'Фронты '+x.sink,'Выход'],[z.left,z.right].map(q=>
       tr([chip(q.case,'quickCase',q.case),edges(q.source_edges),edges(q.result_edges),val(q.value)])))+
     format({'Изменился источник':ms(z.source_at),'Задержка':ms(z.delay_ms)})+
     linksFor(z.equal_history)+note(z.scope))
 }else if(pair.length){
  await dataStage('frames','frame_signals');
  const f=pair.map(k=>D.frames.find(q=>q.seq===k)).filter(Boolean);
  if(f.length===pair.length){
   const bits=f.map(codeState);
   proof=split('Наблюдаемые кадры',f.map(r=>chip(r.scenario+' · '+ms(r.t),'quickCase',r.scenario)).join('')+
     table(['Функция',...f.map(q=>'№ '+q.seq)],[x.source,x.sink,...x.context].map(k=>tr([mono(k),...bits.map(b=>mono(b[k]))]))))
  }
 }
 if(!proof&&x.isolation)proof=await isolationDetail(x);
 side(x.source+' → '+x.sink,functionalRoutes.join(x)+note(reasonName[x.status]||x.status,!x.demonstrated)+linksFor([x.source,x.sink])+proof+
  split('Наблюдения по уровням',table(['Вход ∖ выход','0','1'],[tr(['0',num(x.observed[0]),num(x.observed[1])]),tr(['1',num(x.observed[2]),num(x.observed[3])])]))+
  (!proof?split('Остальные входы',linksFor(x.context)):'')+raw(x,'Условия и свидетельство'))
}
const inputTask={identify:'Установить источник',decoder:'Подтвердить декодер',capacity:'Сверить состав групп',
   add_groups:'Устранить дефицит',pins:'Назначить выводы',external:'Сверить с внешней системой',source:'Сверить исполнение'};
const sourceName=v=>[v.origin?.station,v.mechanism,v.origin?.sensing,v.origin?.article,v.origin?.feed,...(v.ports||[])].filter(Boolean).join(' · ')||'—';
const inputTypeName={feedback:'Обратная связь',external:'Внешний контакт',monitor:'Контроль',derived:'Расчёт',
 telemetry:'Данные',button:'Кнопка',selector:'Выбор',analog:'Измерение'};
function inputSourceBoard(inputs,bar){
 const traced=inputs.some(x=>x.source_groups.in_path!=null);
 const menu=[['all','Все входы'],...(traced?[['live','В цепях включения'],['gaps','В цепях без выводов']]:[]),
  ['missing','Без выводов источника'],['local','Есть группы только у повторителей'],
  ['preset','Условия команды нагрузки'],['trial','Предложено исполнение'],['named','Выводы указаны']];
 const types=[['all','Все источники'],...[...new Set(inputs.map(x=>x.type))].sort().map(x=>[x,inputTypeName[x]||x])];
 const filter=opts.originState||'all',family=opts.originType||'all';
 setbar(bar+combo('originState',menu,filter,'Связь с источником')+
  combo('originType',types,family,'Роль входа')+spacer+inp('Вход, аппарат, источник'));
 const chosen=inputs.filter(x=>{
  if(family!=='all'&&x.type!==family)return false;
  const q=x.source_groups;
  return match(x)&&(filter==='all'||filter==='live'&&q.in_path||filter==='gaps'&&q.in_path_missing||
    filter==='missing'&&q.missing||filter==='local'&&q.missing&&q.local&&q.local_numbered===q.local||
    filter==='preset'&&q.assumed||filter==='trial'&&(q.feedback_option||q.interface||q.from_device)||filter==='named'&&!q.missing)
 });
 const portion=(n,tot)=>!tot?mono('—'):n<tot?pill(n+' / '+tot,'alert'):mono(n+' / '+tot);
 const count=k=>chosen.reduce((n,v)=>n+v.source_groups[k],0);
 const dest=q=>q.matched?(q.feedback_option?str('Вариант · '+q.feedback_option):q.interface?
    str(q.interface==='local'?'Из расчёта':q.address!=null?'Регистр указан':q.interface==='interface'?'Нужен регистр':'Нужен канал'):
    !q.missing?str('Назначены'):pill('Нет выводов','alert')):pill('Сверить группу','bad');
 const cells=x=>{
   const q=x.source_groups;
   return tr([readings.signal(x.signal),str(x.title),str(inputTypeName[x.type]||x.type),
    mono(q.groups.find(t=>t.article)?.article||sourceName(x)),
    x.type==='telemetry'?readings.signed('link',str('Данные')):x.type==='derived'?str('Вычисление'):str(capText(x.physical_demand||x.demand)),
    portion(q.numbered,q.required),portion(q.local_numbered,q.local),
    ...(traced?[portion(q.in_path-q.in_path_missing,q.in_path)]:[]),dest(q)],'capacity',x.signal);
 };
 return sheet(stats([['Входы',chosen.length],['Группы источников',count('required')],['Без выводов',count('missing')],
  ['Местные группы',count('local')],...(traced?[['В цепях включения',count('in_path')],['В них без выводов',count('in_path_missing')]]:[])])+page(chosen,
    ['Сигнал','Назначение','Вид','Источник','Требуется','У источника','У повторителей',...(traced?['В цепях включения']:[]),'Выводы и каналы'],cells),
  traced?'Доля групп с номерами выводов. Один путь на начало каждого интервала питания. Прочерк · нет в выбранных путях.':
  'Указаны группы с назначенными выводами из общего числа групп. Нумерация в модели не подтверждает исполнение.')
}
function inputSourceDetails(v){
 const q=v.source_groups;
 if(!q)return '';
 const count=(n,t)=>n+' / '+t;
 const paths=new Map();
 for(const g of q.groups)for(const p of g.pickups||[]){
   const key=JSON.stringify([p.case,p.at,g.owner,g.group]);
   if(!paths.has(key))paths.set(key,{g,p,windings:[]});
   paths.get(key).windings.push(p.coil)
 }
 const windingsAt=({p,windings})=>{
   const a=windings[0],base=a.slice(0,a.lastIndexOf('.')+1);
   const short=windings.length>2&&base&&windings.every(k=>k.startsWith(base)&&/^\d+$/.test(k.slice(base.length)));
   return (short?mono(base)+'<br>':'')+windings.map(k=>btn(short?k.slice(base.length):k,'originPickup',
     JSON.stringify([p.case,k,p.at]),'chip',k+' · '+p.case+' · '+num(p.at,2)+' мс')).join(' ')
 };
 const starts=paths.size?table(['Группа','Запись','мс','Катушки под питанием'],[...paths.values()].map(x=>{
    const {g,p}=x;
    return tr([mono(g.source+' · '+contactType(g.kind)+' '+g.group),str(p.case==='supply.0'?'Нагрузка':p.case.startsWith('link.')?'Команда':p.case),
      p.at===0?str('Старт'):val(p.at,2),windingsAt(x)])
   }),'sourcePickups'):'';
 const choices=table(['Шина','Группа','Выводы','Катушки','мА'],
  q.groups.map(z=>tr([mono(z.source),mono(contactType(z.kind)+' '+z.group),
  z.matches?mono(z.pins.map(p=>p.join('–')).join(' · ')||'—'):pill('Сверить','bad'),
  mono(z.feeds||'—'),z.ma==null?mono('—'):val(z.ma,2)])));
 return split('Выводы источника',choices+format({'Группы источника':count(q.numbered,q.required),
  'Группы повторителей':q.local?count(q.local_numbered,q.local):'—','Корпуса повторителей':q.local_owners.length||'—'}))+starts+
  (q.groups.some(x=>x.ma!=null&&x.checked!==true)?note('Ток указан по катушкам. Проверьте допустимую нагрузку контакта.',true):'')+
  (q.assumed?note('Для команды нагрузки уровень задан в опыте.'):'')+
  (q.interface?chip('Данные и регистры','jump','rated|ratedDataInputs'):'')+
  (q.feedback_option?chip(q.feedback_option,'jump','rated|ratedGroups'):'')
}
function failureBoard(){
 const p=sel.ownership,report=D.failure_coverage||{},list=D.failure_cases||[],all=D.shared_owners||[],byPart=dict(list,'part');
 const bar=modeBar();
 if(portMap.supports(tab,p))return portMap.board(p);
 if(['feed','unbound','paired'].includes(p))return apparatusLedger.board(p);
 if(p==='cascade')return operatorCascade(bar);
 if(p==='mount')return mountingBoard(bar);
 if(['controls','components'].includes(p))return operatorBoard(p,bar);
 if(p==='inputs'&&D.input_demand?.length&&D.input_demand.every(z=>z.source_groups))return inputSourceBoard(D.input_demand,bar);
 setbar(bar+spacer+inp('Аппарат, цепь, сигнал'));
 if(p==='inputs'){
  const inputs=D.input_demand||[];
  return sheet(stats([['Входов',inputs.length],['Нужно более одной группы',inputs.filter(q=>q.groups>1).length],['Неизвестная ёмкость',inputs.filter(q=>q.fits==null).length]])+
   page(inputs.filter(x=>match(x)),['Вход','Назначение','Источник','Аппарат','По сигналу','Всего','Достаточно','Проверить'],x=>
      tr([readings.signal(x.signal),str(x.title),mono(sourceName(x)),x.transport==='protocol'?readings.signed('link',str('Данные')):str(capText(x.physical_demand||x.demand)),
        str(capText(x.demand)),val(x.groups),x.transport==='protocol'&&!x.verified?pill('Проверить','alert'):test(x.fits),
        sub(inputTask[x.needs_review?.[0]]||'—')],'capacity',x.signal)),
    'Контакт на аппарате показан в исходном положении. При единице на отпущенной кнопке нормально замкнутый контакт проводит.')
 }
 if(M.operating){
  const used=all.filter(x=>match([x.part,x.signal,x.outputs])).sort((a,b)=>String(a.signal).localeCompare(String(b.signal),'ru'));
  return sheet(page(used,['Аппарат','Управление','Ветвей','Назначение'],x=>tr([
    readings.signed(coil?.[x.part]?'coil':'inputPair',mono(x.part)),readings.signal(x.signal),val(x.outputs.length),str(x.outputs.join(' · '))])),
    'Группы одного аппарата показаны вместе. Ветви отсортированы по управлению.')
 }
 const items=all.filter(x=>(p==='common'||byPart[x.part]?.lost)&&match([x.part,x.outputs,x.signal,byPart[x.part]?.case]));
 sheet(stats([['Общих аппаратов',report.common],['Опытов',report.simulated],['С потерями',report.with_loss],['Без опыта',report.remaining],
   ...(report.unchanged!=null?[['Ответ с задержкой',report.attempted_by_reason?.delayed||0],['Без различий',report.unchanged]]:[])])+
  page(items,['Аппарат','Управление','Зависимые ветви','Опыт','Отказ, мс','Следствие'],x=>{
   const q=byPart[x.part];return tr([readings.signed(coil?.[x.part]?'coil':'inputPair',mono(x.part)),readings.signal(x.signal),str(x.outputs.join(' · ')),mono(q?.case),num(q?.at_ms),!q?pill('Нет опыта','alert'):q.lost?pill('Потеряно '+q.lost,'bad'):q.first?pill('Состояние изменилось','alert'):pill('Без различий')],'faultInfo',x.part)
  })+note(report.scope),'Один опыт на аппарат. Отсутствие различий в выбранном эпизоде не подтверждает устойчивость во всех режимах.')
}
function faultInfo(k){
 const x=D.shared_owners.find(v=>v.part===k),q=D.failure_cases.find(v=>v.part===k);
 const changes=Object.entries(q?.first?.changes||{});
 let s=heading(x.signal,3)+linksFor(x.outputs);
 if(q){
  if(q.selection){
   const a=q.selection;
   const cause={same_instant:'Одновременный переход',delayed:'Реакция позже команды',
      stable_checked:'Проверка удержания',movement_only:'Перемещение без наблюдаемого ответа'};
   s+=split('Выбор эпизода',format({'Основание':cause[a.reason]||a.reason,
     'Положение в исходном опыте':a.before+' → '+a.after,
     'Первый переход выхода':a.first_target_ms==null?'—':ms(a.first_target_ms),
     'Изменились в исходном опыте':a.observed.join(' · ')||'—','Есть критерий':a.checked.join(' · ')||'—'}));
  }
  s+=split('Удержание контактов',chip(q.case,'quickCase',q.case)+format({'С момента':ms(q.at_ms),'Первое изменение':ms(q.first?.t),'Потеряно условий':q.lost}));
  if(changes.length)s+=table(['Функция','Норма','Отказ'],changes.map(([n,v])=>tr([mono(n),val(v[0]),val(v[1])],'showFn',n)));
  s+=rows('Не выполнено',q.failed,y=>div(sub(ms(y.t))+div(mono(word(y.expr)),'cond'),'evrow'))+raw(q,'Сценарий отказа')
 }else s+=note('Для этого общего аппарата подтверждённого опыта ещё нет.',true);
 side(k,s+split('Основания',references(x.refs))+raw(x,'Принадлежность'))
}
function evidenceAction(t,k){
 if(t==='basisCase'){basisCase(k);return true}
 if(t==='portTrace'){portMap.detail(k);return true}
 if(t==='portJump'){const [view,id]=k.split('|');opts.portType=opts.portAction='*';opts.portSelection=id;hide();jump('inputs',view);return true}
 if(t==='gridTrace'){gridReview.detail(k);return true}
 if(t==='equipmentTrace'){apparatusLedger.detail(k);return true}
 if(t==='timeProof'){chronology.detail(k);return true}
 if(t==='routeModule'){functionalRoutes.moduleDetail(k);return true}
 if(t==='signalPath'){functionalRoutes.signal(k).catch(fault);return true}
 if(t==='effectFrom'){opts.effectFrom=k;opts.effectTo='*';hide();jump('joins','effects');return true}
 if(t==='routeDetail'){functionalRoutes.detail(k);return true}
 if(t==='scopeDetail'){requirementMap.detail(k);return true}
 if(t==='policyDetail'){requirementMap.policy(k);return true}
 if(t==='scopePort'){requirementMap.boundary(k);return true}
 if(t==='scopeCompare'){requirementMap.compare(k);return true}
 if(t==='clauseTime'){
  const c=restoreMeasurement(k);
  if(!c){$('status').textContent='Событие отсутствует в этом варианте.';return true}
  rememberMeasurement(c.row);plotEvent(JSON.stringify(c.cursor));return true
 }
 if(t==='memPoint'){memoryDetail(+k);return true}
 if(t==='memPath'){openMemory(k);return true}
 if(t==='memContact'){showOccurrence(k);return true}
 if(t==='memReturn'){backToOccurrence();return true}
 if(t==='cutDetail'){showCut(k);return true}
 if(t==='acDetail'){acDetail(k);return true}
 if(t==='acMode'){opts.acCase=k;hide();jump('balance','phase');return true}
 if(t==='showColumn'){showColumn(k);return true}
 if(t==='equalInputs'){showEqual(+k);return true}
 if(t==='scopeSpan'){opts.span=k;render();return true}
 if(t==='portEvent'){portEventInfo(+k);return true}
 if(t==='inspectTrigger'){openTrigger(k).catch(fault);return true}
 if(t==='compareInputs'){opts.candidateSignal=k;hide();jump('schedule','candidates');return true}
 if(t==='showCandidate'){receiverCard(+k);return true}
 if(t==='atTime'){plotEvent(k);return true}
 if(t==='timerSet'){timerSetInfo(+k);return true}
 if(t==='triggerInfo'){triggerInfo(k);return true}
 if(t==='edgeGuard'){edgeGuard(+k);return true}
 if(t==='fitDevices'){fitDevices(+k);return true}
 if(t==='sourcePolicy'){decisionEvidence.policy(Number(k));return true}
 if(t==='studyDetail'){trialDetail(k);return true}
 if(t==='studyTest'){studyTest(k);return true}
 if(t==='studyOpen'){switchTrial(k);return true}
 if(diagnosticsAction(t,k))return true;
 switch(t){
  case 'operatorDetail':operatorDetail(k);break;
  case 'mountPick':opts.mount=k;hide();jump('ownership','mount');break;
  case 'mountDetail':mountDetail(k);break;
  case 'chooseOperator':opts.op=k;hide();jump('ownership','controls');break;
  case 'chooseCascade':opts.op=k;hide();jump('ownership','cascade');break;
  case 'cascadeDetail':cascadeDetail(k);break;
  case 'focusGrade':opts.grade=k;hide();render();break;
  case 'scopeFilter':opts.scopeFilter=k;opts.coverageArea='all';pg=0;hide();render();break;
  case 'historyProof':openPast(k).catch(fault);break;
  case 'views':allBoards();break;
  case 'named':showContract(k);break;
  case 'openCriterion':opts.criterionLink={mode:'tests',key:k};hide();jump('catalogue','tests');break;
  case 'modInfo':{
    const m=M.modules.find(x=>x.id===k);side(k,heading(m.title,3)+
       (existsTab('progress')?btn('Все функции','filterModule',k):'')+split('Условия',references(m.applies))+raw(m,'Состав'));break}
  case 'searchFn':opts.target=k;opts.limb=null;opts.twig=0;hide();jump('branch','plot');break;
  case 'joinFn':opts.joinPick=k;hide();jump('joins','all');break;
  case 'timeFn':opts.timerFilter=k;hide();jump('schedule','windows');break;
  case 'filterModule':opts.focusModule=k;jump('progress','all');break;
  case 'limb':{
    const q=D.search_tree.find(x=>x.id===k);opts.limb=k;opts.twig=0;
    if(!q.targets.includes(opts.target))opts.target=q.targets[0]||'';
    hide();jump('branch','plot');break}
  case 'twig':opts.twig=+k;hide();render();break;
  case 'branchInfo':branchInfo(+k);break;
  case 'branchRoot':side(k,raw(M.settings,'Приоритеты'));break;
  case 'delay':case 'trial':displayTrial(k);break;
  case 'timerInfo':{
    const q=D.command_limits.find(z=>z.signal===k);
    side(k,heading(q.article||q.device,3)+format({'Мин.':ms(q.low),'Номинал':ms(q.nominal),'Макс.':ms(q.high),'Допуск':ms(q.tolerance),'Дополнительный разброс':ms(q.additional)})+btn('События','timeFn',k)+btn('Выбор','searchFn',k)+split('Основания',references(q.refs))+raw(q,'Исходные величины'));break}
  case 'eventWindow':{
    const q=D.command_windows[k];side(q.signal,chip(q.case,'quickCase',q.case)+note(windowName[q.status]||q.status)+format({'Начало':ms(q.begin),'Конец':ms(q.end),'Допустимо':ms(q.low)+' … '+ms(q.high),'Получено':ms(q.ms),'Запас':ms(q.margin)})+chronology.cutoff(q.cancel)+btn('К функции','centerFn',q.signal)+raw(q));break}
  case 'scenarioPeak':{const where=cycle;showPeak(k,where).catch(fault);break}
  case 'pair':joinDetail(k).catch(fault);break;
  case 'faultInfo':faultInfo(k);break;
  case 'capacity':{
   const v=D.input_demand.find(q=>q.signal===k);
    side(k,heading(v.title,3)+inputSourceDetails(v)+format({'За вход отвечает':(v.modules||[]).join(' · ')||'—','Источник':sourceName(v),
         'Действие при единице':v.signal_one==='released'?'Отпущен':v.signal_one==='actuated'?'Сработал':'—',
         'Нужно на аппарате':v.transport==='protocol'?'Канал данных':v.type==='derived'&&v.source_groups?'Расчётное условие':capText(v.physical_demand||v.demand),
         'Доступно на аппарате':capText(v.factory_capacity||v.available),'По сигналу':capText(v.demand),
         'Достаточность':v.fits==null?'Не проверена':v.fits?'Хватает в модели':'Не хватает',
         'Исполнение':v.verified?'Сверить основание':v.inferred?'Выбрано по роли · проверить':'Требует подтверждения',
         'Сверка':(v.needs_review||[]).map(t=>inputTask[t]).join(' · ')||'—'})+
        rows('Назначения',v.uses,q=>div(mono(q.owner)+' · '+esc(contactType(q.mechanical||q.kind))+' · '+
         esc(q.assigned?q.pins.map(p=>p.join('–')).join(' / '):'выводы не заданы')+
         (q.contacts?.length?'<br>'+q.contacts.map(c=>mono(c)).join(' · '):'')+
         '<br>'+linksFor(q.targets),'evrow'))+references(v.refs)+raw(v,'Все группы'));
    $s('#work tr[data-a=capacity]').forEach(row=>{if(row.dataset.k===k)row.setAttribute('aria-current','true');else row.removeAttribute('aria-current')});
    break}
  case 'function':if(!fn[k]||!D.circuits||!D.frames||!D.wire_contacts){showFunction(k);break}return false;
  default:return false
 }
 return true
}
async function openPast(k){
 await dataStage('preflight');
 const pair=D.preflight.memory.find(x=>x.signal===k);
 if(!pair)return;
 side(k,note(pair.scope)+table(['Сценарий','Момент','Требуется'],[pair.first,pair.second].map(s=>tr([mono(s.case),ms(s.t),mono(+s.required)],'quickCase',s.case)))+
       [pair.first,pair.second].map(s=>split(s.case+' · '+ms(s.t),div(mono(s.expected.join(' ∧ ')),'formula')+references(s.refs))).join('')+
       raw(pair.inputs_high,'Активные входы в обоих случаях')+btn('Назад к функции','showFn',k))
}
