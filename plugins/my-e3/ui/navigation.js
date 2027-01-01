/* The same route identifies a work tab, a direct destination and a deep link.
   A group owns no data. Changing it must not replace the project or the trial. */
const panelGroups=[
 ['Устройство','control power flow progress logic parts:bodies parts:terminals inputs placement'],
 ['Библиотека','parts:stock parts:symbols parts:resources'],
 ['Симуляция','rated state trace schedule clock memory joins ownership'],
 ['Электрика','current availability inrush operation protect physical pickup battery parts:power'],
 ['Оптимизация','study branch decision balance'],
 ['Проект','catalogue:matrix catalogue:basis catalogue:tests sources findings journal alarms']
];
const workTitles={
  study:'Сравнение вариантов',branch:'Дерево выбора',decision:'Подбор схемы',balance:'Распределение фаз',
 'parts:bodies':'Аппараты','parts:terminals':'Контакты','parts:stock':'Карточки',
 'parts:symbols':'УГО','parts:resources':'Оборудование проекта','parts:power':'Катушки',
 'catalogue:matrix':'Критерии','catalogue:basis':'Требования','catalogue:tests':'Проверки'
};
const latestView=new Map(),latestGroup=new Map();
const routeOwner=(id,m)=>{
 if(id==='catalogue')return id+':'+({criteria:'matrix',scope:'basis',origins:'basis',routes:'basis',comparisons:'basis',sourcePorts:'basis',roles:'matrix',experiments:'tests',other:'tests'}[m]||m||'matrix');
 return id==='parts'?id+':'+({matched:'bodies',range:'terminals',stockroom:'resources',loads:'power'}[m]||m||'bodies'):id
};
function groupRows(){
 return panelGroups.map(([title,list])=>[title,list.split(' ').filter(id=>existsTab(id.split(':')[0]))]).filter(([,ids])=>ids.length)
}
function workName(key){
 return workTitles[key]||tabs.find(([id])=>id===key)?.[1]||key
}
function workModes(id){
 const has=k=>Object.hasOwn(D,k)?Array.isArray(D[k])?D[k].length>0:!!D[k]:!!M.view_sizes?.[k];
 if(reduced&&(['logic','decision','sources','alarms'].includes(id)||id==='trace'&&!has('scenarios')&&!has('bench')))return [];
 switch(id){
 case 'placement':return spaceBoard.views();
 case 'rated':return serviceBoard.views();
 case 'control':{
  const q=circuit?.[opts.signal]||D.circuits?.find(x=>x.signal===(opts.signal||chosen))||D.circuits?.[0];
  const defaults=M.branch_keys?.[opts.signal||chosen]||Object.values(M.branch_keys||{})[0]||['SET'];
  const br=Object.keys(pathLabels).filter(k=>q?Object.hasOwn(q.branches||{SET:1},k):defaults.includes(k));
  return [['ALL','Вся команда'],['BUS','Общая линия'],['NETS','Шины и источники'],...(br.length>1?br.map(k=>[k,pathLabels[k]]):[])]
 }
 case 'power':return powerModes();
 case 'logic':return [['all','Функции'],['signals','Входы'],['cross','Зависимости'],['cells','Память и время'],['proof','Свойства']];
 case 'state':return [['matrix','Матрица'],['timeline','Изменения']];
 case 'trace':return [...[['bench','Общий стенд'],['local','Логика']].filter(([k])=>has(k==='bench'?'bench':'scenarios')),
   ...(has('trial_sources')?[['protocol','Что задано в опыте']]:[])];
 case 'clock':return [['matrix','Диапазоны'],['each','Все интервалы'],['catalog','Выбор выдержек'],['pulse','Граница импульса']];
 case 'current':return [['control','Контрольные режимы'],...(has('limit_membership')?[['overlap','Общие режимы']]:[]),...(has('operating_families')?[['families','Составы нагрузки']]:[]),...(has('dispatch_effects')?[['relief','До и после ограничения']]:[]),...(has('charge_interfaces')?[['exchange','Ответ на команду']]:[]),['warnings','Превышения'],['admission','Остаток'],...(has('outlet_limits')?[['outlets','Розетки']]:[]),['matrix','Все сочетания'],['charge','Разрешение ЗУ'],['limits','Предел ИБП']];
 case 'decision':return [['logic','Выражения'],['allocation','Реле'],['phases','Фазы'],['options','Источники']];
 case 'battery':return [['reserve','Останов · 24 В'],...(has('energy_options')?[['energy','Энергия и потери']]:[]),...(has('resilience_tests')?[['cycles','Повторный цикл']]:[]),['blackout','Потеря вводов'],['agm','АКБ ИБП'],['charge','Заряд'],['logic','Разрешения']];
 case 'parts':return [...['bodies','terminals','stock','symbols','resources','power'].map(k=>[k,workName('parts:'+k)]),
    ...(hasSection('device_ledger')?[['matched','Подобранные реле'],['range','Выбор групп'],['loads','Потребители'],['stockroom','Пределы']]:[])];
 case 'physical':return [['duties','Уставки'],['curves','Селективность'],['residual','Дифзащита'],['pe','PE и IT'],['feeders','Вводы и КЗ'],['ac','Напряжение']];
 case 'inputs':return hasSection('interface_roles')?
  [['all','Все'],...(has('port_points')?[['points','Величины']]:[]),...(has('port_inputs')?[['terminals','Реакция на вход']]:[]),
   ...(has('port_banks')?[['channels','Пары']]:[]),...(has('port_answers')?[['returns','Ответы']]:[]),['through','Транзит'],['tap','С отбором'],['in','Входы'],['out','Выходы'],['outside','Смежные'],['unknown','Без подтверждения'],['flags','Вопросы'],...(has('withdrawal')?[['withdrawal','Без чтения']]:[])]:
  [['all','Все'],['unknown','Не подтверждены'],['in','Входы'],['out','Выходы'],['rest','Другие']];
 case 'sources':return [['registry',M.source.edition||'Реестр'],['risks','Критерии · '+M.criteria.length],['tasks','Группы'],['evidence','Проверки'],['parents','Наследование']];
 case 'alarms':if(M.operating)return [['issues','Ограничения']];return [['issues','Ограничения'],...(has('trip_voltage')?[['outages','Останов и U']]:[]),['danger','Отказы разрыва'],['audit','Открытые условия']];
 case 'balance':return [['phase','По полюсам'],['paths','Пути питания'],['loads','Нагрузки'],['options','Перебор']];
 case 'catalogue':{
  const applied=D.contract_results||M.contracts||[],refs=new Set(M.criteria.map(c=>c.id));
  const n=refs.size?applied.filter(x=>!refs.has(x.ref)).length:0;
  return [...(refs.size&&hasSection('contract_results')?[['matrix','Результаты']]:[]),['criteria','Исходный текст · '+M.criteria.length],['basis',M.source.edition||'Основания'],['scope','Сверка'],
    ...(hasSection('basis_queue')&&M.summary?.basis_queue?.records?[['origins','Пересмотр · '+M.summary.basis_queue.records]]:[]),
    ...(M.screening?[['routes','Вся книга'],['roles','Роли требований']]:[]),
    ...(hasSection('scope_tests')?[['comparisons','Сопоставления']]:[]),
    ...(hasSection('source_interfaces')?[['sourcePorts','Стыки по пунктам']]:[]),
    ['tests','Все проверки · '+applied.length],...(hasSection('requirement_groups')?[['experiments','Без повторов']]:[]),...(n?[['other','По другим основаниям · '+n]]:[])]
 }
 case 'journal':return [['decisions','Решения · '+M.decisions.length],['reviews','Согласования'],
  ...(M.change_window?[['grounds','Основания'],['fields','Правки'],['paths','Зависимости']]:[]),
  ...(M.witnesses?.length?[['receipts','Испытания владельца']]:[]),['modules','Состав'],
  ...(has('test_origins')?[['objectives','Зачем проверять']]:[]),...(M.delivery?[['effort','Время сборки']]:[])];
 case 'branch':return [['plot','Дерево'],['list','Все решения'],...(hasSection('decision_limits')?
   [['constraints','Границы подбора'],['equipment','Исполнения'],['admission','Питание'],...(M.has_source_policy?[['policies','Пуск и резерв']]:[])]:[])];
 case 'schedule':return [['diagram','По времени','sample_intervals'],['bounds','Все наблюдения','interval_scope'],['order','Между аппаратами','timing_couplings'],['fit','Выбор выдержки','time_fit'],
  ['devices','Комплекты','timer_sets'],['starts','Пуск и пауза','timer_limits'],['candidates','Исполнения','timer_screen'],['ports','Вход и сброс','timer_port_events'],
  ['ownership','Приоритет команд','arbitration_cases'],['replies','Обратная связь','actuation_links'],['strokes','Ход привода','drive_times'],['missed','Пропущенные точки','missed_snapshots'],
  ['deviations','Разброс времени','corner_disagreements'],['restore','Возврат питания','timer_recovery'],['decisions','Условия решений','command_rulings'],
  ['guards','Точки испытаний','pulse_guards'],['pulses','Импульсы','pulse_outputs'],['matrix','Матрица Δt'],['windows','События']].filter(x=>!x[2]||has(x[2]));
 case 'operation':return [['base','Основной состав'],['all','Сравнить составы']];
 case 'progress':return [['all','Функции'],...(M.delivery?[['release','Готовность'],...(M.delivery.before?[['chainDelta','Изменения цепей']]:[])]:[]),
  ...(has('blocking_dependencies')?[['priority','Зависимые функции']]:[]),['modules','Модули'],['gaps','Неподтверждённые'],
  ...(D.functions?.some(x=>x.chain)?[['support','До выхода']]:[]),...((D.interventions?.some(x=>x.response)??M.responses)?[['response','Отклик']]:[]),
  ...(has('inline_terms')?[['terms','Условия в цепях']]:[]),...(has('history_columns')?[['storage','Память'],['pairs','Равные входы']]:[])];
 case 'joins':return [['all','Все'],...(has('signal_routes')?[['routes','Путь сигнала'],['crossing','Между модулями'],['internal','Внутри модуля']]:[]),
  ...(has('effect_paths')?[['effects','От входа до действия']]:[]),
  ...(has('transfer_paths')?[['transfer','Перенос и возврат']]:[]),...(has('contrast_runs')?[['contrast','Две истории']]:[]),
  ...(has('module_loops')?[['feedback','Взаимные зависимости']]:[]),...(has('link_followup')?[['followup','Что проверять']]:[]),
  ['gaps','Без отдельной пары'],['paired','Проверенные пары'],['coupled','Меняются вместе'],['candidate','Для проверки'],['history','Нужна история'],
  ...(has('stimulus_tests')?[['stimulated','Изменён вход']]:[]),
  ...(M.summary?.interfaces_tested?.conditioned?.attempts?[['conditioned','Общее условие']]:[]),
  ...(M.summary?.interfaces_tested?.history_pairs?[['history_pair','Пары историй']]:[])];
 case 'ownership':return [['common','Общие аппараты'],...(M.delivery?.before?[['groupDelta','Изменения групп']]:[]),...(M.operating?[]:[['loss','Потеря функций']]),...(hasSection('input_demand')?[['inputs','Контакты входов']]:[]),
  ...(has('failed_pairs')?[['held','До и после']]:[]),...(has('fault_conditions')?[['losses','Потерянные условия']]:[]),
  ...(hasSection('fault_gaps')?[['deferred','Охват']]:[]),...(has('open_contacts')?[['unassigned','Группы без выводов']]:[]),
  ...(has('common_failures')?[['paired','Отказ двух ветвей']]:[]),...(hasSection('contact_ledger')?[['feed','Нагрузка групп'],['unbound','Без выводов']]:[]),
  ...(hasSection('group_usage')?[['cascade','Повторители']]:[]),...(has('mountings')?[['mount','Место на рейке']]:[]),
  ...(has('operator_assemblies')?[['controls','Органы управления'],['components','Состав']]:[])];
 case 'memory':return [['overview','Узлы'],['path','По событиям'],...(has('memory_lifecycle')?[['lifecycle','Удержание и сброс']]:[]),...(has('coil_motion')?[['motion','Движение контактов']]:[])];
 case 'protect':return [['ladder','Пары защит','adjacent_protections'],['order','Без запаса','adjacent_protections'],['bands','Время и ток','time_bands'],
  ['limits','Токи КЗ','pair_limits'],['ct','Цепи ТТ','ct_circuits'],['inlets','Вводы и связь','inlet_paths'],
  ['coordination','Характеристики защит','protection_evidence'],['thermal','Тепловой предел','thermal_paths'],['meters','Петли ТТ','loop_evidence'],['bonds','Измерения PE','bond_evidence'],['voltages','Длительность и U','voltage_duties'],['cuts','Отключение','feeder_cuts'],['pe','Непрерывность PE','pe_routes'],['secondary','Разделение','isolated_outputs']].filter(x=>has(x[2]));
 case 'pickup':return [['wiring','Место измерения','instrument_channels'],['values','Пороги','measurement_quality'],['motion','Исполнение','plant_events']].filter(x=>has(x[2]));
 case 'availability':if(M.operating)return [['levels','Питание']];return [['levels','Наличие'],...(has('reserve_sources')?[['survival','Питание при отказе']]:[]),['pairs','Общие отказы'],['lost','По аппаратам'],...(has('feed_review')?[['feeds','Выбор питания']]:[])];
 case 'inrush':return [['summary','По питанию'],...(has('simultaneous')?[['peaks','Одновременный максимум']]:[]),['members','Потребители'],['cases','По сценариям']];
 case 'study':{
    if(!hasSection('study'))return [['comparison','Сравнение']];
  const s=D.study,checks=s?!!s.observations?.ids:M.study_views?.checks;
  const ranges=s?s.base?.timing?.length||s.choices.some(q=>q.state==='computed'&&q.metrics?.timing?.length):M.study_views?.ranges;
  return [['comparison','Сравнение'],...(s?.principles?.target||M.study_views?.principles?[['principles','Смена решения']]:[]),...(s?.choices.some(q=>q.screen?.memory)||M.study_views?.retention?[['retention','Без удержания']]:[]),...(s?.base?.physical||hasSection('physical_measures')?[['physical','Схема и затраты']]:[]),...(checks?[['checks','По условиям']]:[]),...(ranges?[['range','Запас времени']]:[]),
   ['table','Все варианты'+(s?' · '+s.choices.length:'')],['skipped','Без расчёта'+(s?' · '+s.choices.filter(q=>q.state!=='computed').length:'')]]
 }
 case 'findings':return [['all','Все'],['failed','Расхождения'],...(has('electrical_observations')?[['points','Расчётные точки']]:[]),
  ...(has('retry_options')?[['fixed','Исходные условия'],['retry','Возможен подбор']]:[]),['missing','Нет данных']];
 default:return []
 }
}
function modeBar(items=workModes(tab)){
 const now=routeOwner(tab,sel[tab]),rows=items.filter(([m])=>routeOwner(tab,m)===now);
 if(rows.length<2)return '';
 return '<select id="workMode" aria-label="'+esc(workName(now))+'. Вид" title="'+esc(viewOrigin(now,sel[tab]).text)+'">'+rows.map(([k,title])=>
   '<option value="'+esc(k)+'" title="'+esc(viewOrigin(now,k).text)+'"'+(sel[tab]===k?' selected':'')+'>'+esc(title)+'</option>').join('')+'</select>'
}

function viewOrigin(key,mode){
 return TabOrigin.panel(key,mode??destinationMode(key),{reduced,draft:M.draft,contractResults:hasSection('contract_results')})
}
function originAttrs(name,o){
 return ' data-origin="'+o.keys+'" title="'+esc(name+' · '+o.text)+'" aria-description="'+esc(o.text)+'"'
}
function drawNav(){
 const groups=groupRows(),current=routeOwner(tab,sel[tab]),active=groups.find(([,keys])=>keys.includes(current));
 if(!active)throw Error('Не найден раздел для '+tab);
 latestGroup.set(active[0],current);latestView.set(current,sel[tab]);
 const item=(action,k,html,selected)=>{
  const o=action==='workTab'?viewOrigin(k):null;
  return '<button '+a(action,k)+'class="'+(selected?'on':'')+'" aria-current="'+selected+'"'+
    (o?originAttrs(workName(k),o):'')+'>'+html+(o?o.mark:'')+'</button>'
 };
 const update=(n,html)=>{
  if(n.dataset.rendered===html)return;
  const pos=n.scrollLeft;
  n.innerHTML=html;n.dataset.rendered=html;n.scrollLeft=pos
 };
 update($('sections'),groups.map(([name,keys])=>item('section',name,esc(name)+'<small>'+keys.length+'</small>',name===active[0])).join(''));
 update($('nav'),active[1].map(key=>item('workTab',key,cadMarks.icon(cadMarks.key(key))+esc(workName(key)),key===current)).join(''));
 $('nav').setAttribute('aria-label',active[0]);
 revealView();revealSection()
}
function revealSection(){
 const box=$('sections'),item=box.querySelector('.on');if(!item)return;
 if(item.offsetLeft<box.scrollLeft)box.scrollLeft=item.offsetLeft;
 if(item.offsetLeft+item.offsetWidth>box.scrollLeft+box.clientWidth)box.scrollLeft=item.offsetLeft+item.offsetWidth-box.clientWidth
}
function workEntries(key){
 const id=key.split(':')[0];
 const entries=workModes(id).filter(([mode])=>routeOwner(id,mode)===key);
 return entries.length?entries:[['',workName(key)]]
}
function destinationMode(key,mode){
 const id=key.split(':')[0];
 const list=workEntries(key),last=mode??latestView.get(key)??sel[id];
 return (list.find(([k])=>k===last)||list[0])[0]
}
function visitWork(key,mode){
 const id=key.split(':')[0];
 if(!existsTab(id))return;
 const m=destinationMode(key,mode);
 leaveDirectory(false);
 if(id===tab&&(!m||m===sel[tab]))return;
 hide();
 if(m)sel[id]=m;
 fire('tab',id,m)
}
function visitSection(name){
 const part=groupRows().find(row=>row[0]===name);
 if(part)visitWork(latestGroup.get(name)||part[1][0])
}
function directoryRows(){
 const key=qstr($('locate').value.trim()),words=key.split(/\s+/),selected=routeOwner(tab,sel[tab]);
 const accepts=text=>!key||words.every(w=>qstr(text).includes(w));
 const groups=groupRows(),html=[];
 let count=0;
 for(const [title,keys] of groups){
  let rows='';
  for(const id of keys){
   const parent=workName(id),entries=workEntries(id);
   const alone=entries.length===1&&entries[0][1]===parent;
   const links=entries.filter(([m,label])=>accepts([title,parent,label,id,m].join(' '))).map(([m,label])=>{
    count++;
    const o=viewOrigin(id,m),active=id===selected&&(!m||m===sel[tab]);
    return '<button '+a('visit',id+'|'+m)+'class="'+(active?'on':'')+'"'+originAttrs(alone?parent:parent+' · '+label,o)+'>'+cadMarks.icon(cadMarks.key(id,m))+esc(label)+(alone?o.mark:'')+'</button>'
   }).join('');
   if(links){
    const o=viewOrigin(id);
    rows+=alone?'<div class="locLine single">'+links+'</div>':'<div class="locLine"><strong'+originAttrs(parent,o)+'>'+esc(parent)+o.mark+'</strong><div>'+links+'</div></div>'
   }
  }
  if(rows)html.push('<section>'+heading(title,2)+rows+'</section>')
 }
 $('matches').textContent='Видов · '+count;
 const results=[];
 if(key){
  const found=(kind,where,id,label)=>{
   if(accepts([kind,id,label].join(' ')))results.push({kind,where,id,label,rank:qstr(id)===key?0:qstr(id).startsWith(key)?1:2})
  };
  if(existsTab('flow'))for(const [id,q] of Object.entries(D.logic||{}))found('Функция','function',id,q.title);
  if(existsTab('catalogue')){
   for(const r of M.criteria)found('Критерий','criteria',r.id,r.text?.replace(/\\(?=\.|\r?\n|$)/g,''));
   for(const r of D.contract_results||M.contracts)found('Проверка','tests',r.id,r.title);
   for(const r of M.records)found('Требование','basis',r.id,r.text)
  }
  const records=results.sort((a,b)=>a.rank-b.rank).slice(0,50).map(({kind,where,id,label})=>
   '<button '+a('located',id)+'data-where="'+where+'" title="'+esc(label)+'"><span>'+esc(kind)+'</span>'+mono(id)+'<span>'+esc(label)+'</span></button>').join('');
  if(records){
   $('matches').textContent+='   Записей · '+results.length;
   const block='<section class="locRecords">'+heading(results.length>50?'Первые 50 записей. Уточните поиск.':'Записи',2)+records+'</section>';
   if(results[0].rank===0)html.unshift(block);else html.push(block)
  }
 }
 $('destinations').innerHTML=html.join('')||'<p>Совпадений нет. Измените запрос.</p>';
 $('destinations').scrollTop=0
}
function openLocated(where,key){
 leaveDirectory(false);hide();rememberMeasurement(null);
 if(where==='function'&&Object.hasOwn(D.logic||{},key)){
  if(existsTab('progress')&&Object.hasOwn(rowsByKey,key)){
   opts.functionLink=key;opts.focusModule='*';return jump('progress','all')
  }
  chosen=opts.center=key;return jump('flow')
 }
 opts.criterionLink={mode:where,key};
 if(where==='criteria'&&M.criteria.length&&hasSection('contract_results')){opts.grade='all';return jump('catalogue','matrix')}
 jump('catalogue',where)
}
function allBoards(){
 if(!$('directory').hidden)return leaveDirectory();
 $('locate').value='';$('directory').hidden=false;
 $('allviews').setAttribute('aria-expanded','true');
 document.querySelector('main').inert=true;$('bar').inert=true;
 directoryRows();$('locate').focus()
}
function leaveDirectory(focus=true){
 if($('directory').hidden)return;
 $('directory').hidden=true;$('allviews').setAttribute('aria-expanded','false');
 $('destinations').replaceChildren();
 document.querySelector('main').inert=false;$('bar').inert=false;
 if(focus)$('allviews').focus()
}

/* One inspector, one reading surface. Source data and long lists replace the
   visible text in place; they never stack dialogs or fold into each other. */
function raw(x,label='Данные расчёта'){
 if(x==null)return '';
 return '<button type="button" class="sourceRef">'+esc(label)+'</button>'+
        '<template class="rawSource" data-label="'+esc(label)+'"><pre>'+esc(json(x))+'</pre></template>'
}
function inspectorList(label,html){
 return '<template class="relatedRows" data-label="'+esc(label)+'">'+html+'</template>'
}
function side(name,html){
 clearCriterion();
 const pane=$('detail'),body=document.createElement('div');
 body.className='reading';body.innerHTML=html;
 const sheets=[],sources=[];
 for(const node of $s('template.rawSource,template.relatedRows',body)){
  const label=node.dataset.label;
  if(node.classList.contains('rawSource')){
   const ref=node.previousElementSibling;
   if(ref?.classList.contains('sourceRef'))ref.remove();
   sources.push(heading(label,3)+node.innerHTML)
  }else sheets.push([label,node.innerHTML]);
  node.remove()
 }
 for(const h of $s('h3',body)){
  if(!h.textContent.trim())h.remove()
 }
 if(body.textContent.trim()||body.querySelector('svg,canvas,img'))sheets.unshift(['Свойства',body.innerHTML]);
 if(sources.length)sheets.push(['Данные',sources.join('')]);
 if(!sheets.length)sheets.push(['Свойства','']);
 const menu=sheets.length>1?'<nav class="propertyTabs" aria-label="Сведения об объекте">'+sheets.map(([title],i)=>
  '<button type="button" data-pane="'+i+'">'+esc(title)+'</button>').join('')+'</nav>':'';
 pane.hidden=false;
 pane.innerHTML='<header><div class="propertyTitle">'+heading(name)+spacer+btn('×','close','','','Закрыть')+'</div>'+menu+'</header>';
 pane.append(body);
 function select(i){
  body.innerHTML=sheets[i][1];cadControls.finish(pane)
  $s('[data-pane]',pane).forEach(el=>el.setAttribute('aria-current',String(Number(el.dataset.pane)===i)));
  pane.scrollTop=0
 }
 $s('[data-pane]',pane).forEach(el=>el.onclick=()=>select(Number(el.dataset.pane)));
 select(0)
}
function navigationSetup(){
 $('allviews').insertAdjacentHTML('afterend',TabOrigin.legend());
 $('destinations').insertAdjacentHTML('beforebegin',TabOrigin.legend());
 scrollTools($('sections'));new ResizeObserver(revealSection).observe($('sections'));
 $('leaveDirectory').onclick=()=>leaveDirectory();
 $('locate').oninput=directoryRows;
 document.addEventListener('click',event=>{
  const x=event.target.closest('button');
  if(x?.classList.contains('sourceRef')){
   const data=x.nextElementSibling;
   if(data?.classList.contains('rawSource')){event.stopPropagation();side(data.dataset.label,data.innerHTML)}
   return
  }
  if(x?.dataset.a==='located')openLocated(x.dataset.where,x.dataset.k);
  else if(x&&x.id!=='allviews'&&!x.closest('#directory'))leaveDirectory(false)
 },true);
 document.addEventListener('keydown',e=>{
  const edit=e.target.matches('input,select,textarea,[contenteditable]');
  const lookup=(e.code==='Slash'&&!edit&&!e.altKey&&!e.shiftKey)||(!edit&&e.key==='/')||((e.ctrlKey||e.metaKey)&&e.code==='KeyK');
  if(lookup){e.preventDefault();e.stopPropagation();return allBoards()}
  if($('directory').hidden)return;
  if(e.key==='Escape'){e.preventDefault();e.stopPropagation();return leaveDirectory()}
  if(e.key==='Enter'&&e.target===$('locate')){
   e.preventDefault();return $('destinations').querySelector('button')?.click()
  }
  if(['ArrowDown','ArrowUp'].includes(e.key)){
   const buttons=$s('#destinations button'),idx=buttons.indexOf(document.activeElement);
   if(buttons.length){
    e.preventDefault();
    if(e.key==='ArrowUp'&&idx===0)$('locate').focus();
    else buttons[idx<0?0:Math.min(buttons.length-1,idx+(e.key==='ArrowUp'?-1:1))].focus()
   }
  }
  e.stopPropagation()
 },true)
}
