/* Direct drill-down from adjacent apparatus through the original path and observations. */
const deviceTag=id=>DUTY[devices[id]?.service]?.tag&&devices[id].role==='CB'?DUTY[devices[id].service].tag:devices[id]?.label||id;
const pathMode=k=>k==='normal'?'Штатный режим':k.startsWith('from_')?'От '+(DUTY[k.slice(5)]?.tag||k.slice(5)):
  k==='return'?'Возврат':k==='bypass'?'Обход':k.startsWith('secondary_')?'После '+k.slice(10):k;
const pairPaint=n=>n==null?'':n<=0?'bad':'';
const asNumber=(v,prec=3)=>v==null?sub('—'):val(v,prec);
const signUnits=(v,unit)=>v==null?'—':(v>0?'+':'')+num(v,4)+' '+unit;
function protectView(){
 const p=D.adjacent_protections||[],cases=D.time_bands||[],loops=D.ct_circuits||[];
 const menu=[['ladder','Пары защит',p.length],['order','Без запаса',p.length],['bands','Время и ток',cases.length],
     ['limits','Токи КЗ',D.pair_limits?.length],['ct','Цепи ТТ',loops.length],['inlets','Вводы и связь',D.inlet_paths?.length],
     ['cuts','Отключение',D.feeder_cuts?.length],['pe','Непрерывность PE',D.pe_routes?.length],
     ['secondary','Разделение',D.isolated_outputs?.length]].filter(x=>x[2]);
 if(!menu.length){setbar('');return sheet(note('Нет результатов по защитам.'))}
 if(!menu.some(x=>x[0]===sel.protect))sel.protect=menu[0][0];
 const mode=sel.protect;
 const open=p.filter(x=>x.band_ok==null),red=p.filter(x=>x.long_time_reserve===false);
 setbar(choices(menu)+spacer+inp('Аппарат или ветвь'));
 if(Object.hasOwn(cutKinds,mode))return cutTable(mode);
 if(mode==='limits'){
   const limits=D.pair_limits;
   return sheet(stats([['Сравнений',limits.length],['Есть запас',limits.filter(x=>x.passed===true).length],
     ['За пределом или нет пути',limits.filter(x=>x.passed===false).length],['Не хватает данных',limits.filter(x=>x.passed==null).length]])+
     page(limits.filter(x=>match(x)),['Пара','Режим','Источник','Макс. КЗ, А','Предел, А','Запас, А','Сравнение'],x=>tr([
       mono(deviceTag(x.first)+' → '+deviceTag(x.last)),str(x.profile?pathMode(x.profile):'—'),mono(x.root||'—'),
       asNumber(x.maximum_a),asNumber(x.limit_a),mono(signUnits(x.margin_a,'А')),
       pill(x.reason,x.passed===false?'bad':x.passed===true?'good':'alert')],'limitPair',limits.indexOf(x))),
       'Запас по строке изготовителя для выбранного пути. Полная селективность проверяется отдельно.')
 }
 if(mode==='ct'){
   const rows=loops.filter(x=>match(x)||match(DUTY[x.service]?.tag));
   return sheet(stats([['Измерительных цепей',loops.length],['Проверено',loops.filter(x=>x.passed!=null).length],['Перегрузка или несоответствие',loops.filter(x=>x.passed===false).length]])+
    page(rows,['Ввод','Комплект','Фаза','Коэффициент','Предел, Ом','Петля, Ом','Приборы, ВА','Провода, ВА','Запас, ВА','Проверка'],q=>tr([
     mono(DUTY[q.service]?.tag||q.service),mono(q.device),mono(q.phase),str(q.ratio||'—'),
     ...['limit_ohm','loop_ohm','instrument_va','line_va','reserve_va'].map(s=>asNumber(q[s],5)),
     q.passed==null?pill(q.reason,'alert'):test(q.passed)],'ctCheck',loops.indexOf(q))),
     'Нагрузка приборов и потери в обоих проводах при номинальном вторичном токе')
 }
 if(mode==='bands'){
  const rows=cases.filter(q=>match(q));
  if(!rows.length&&!cases.length)return sheet(stats([['Пар на путях',p.length],['Характеристик',D.protection_scope?.curves||0],['Диапазонов тока',0]])+
   note('Для сравнения нужны нижняя и верхняя границы времени обоих аппаратов и диапазон токов в месте повреждения.'),
   'Нет расчёта по огибающим');
  return sheet(page(rows,['Опыт','Верхний','Нижний','Интервал, А','Требуется, мс','Худшая точка, А','Запас, мс','Условие'],q=>tr([
   mono(q.id),mono(DUTY[q.source]?.tag||q.source),mono(DUTY[q.receiver]?.tag||q.receiver),mono(num(q.minimum)+' – '+num(q.maximum)),
   val(q.gap_ms,4),asNumber(q.worst?.a,4),asNumber(q.worst?.margin_ms,4),test(q.passed)],'bandPlot',cases.indexOf(q))),
   'Сравниваются огибающие в заданном диапазоне. Откройте строку для графика.')
 }
 const filtered=(mode==='order'?red:p).filter(x=>match(x)||match(DUTY[x.receiver]?.title));
 const ui=stats([['Пар на путях',p.length],['Нет запаса по уставке',red.length],['Нет сравнения кривых',open.length],
   ['Селективность подтверждена',p.filter(x=>x.accepted===true).length]]);
 const sort=(a,b)=>a.localeCompare(b,'ru',{numeric:true});
 const sortTag=(a,b)=>sort(deviceTag(a),deviceTag(b));
 const cols=uniq(filtered.map(x=>x.first)).sort(sortTag),targets=uniq(filtered.map(x=>x.last)).sort(sortTag);
 const lookup=new Map(filtered.map(x=>[x.first+'|'+x.last,x]));
 const tableRows=targets.map(z=>{
  const r=filtered.find(x=>x.last===z);
  return tr([mono(deviceTag(z)),str(DUTY[r.receiver]?.title||r.receiver),asNumber(r.i_down),...cols.map(s=>{
   const q=lookup.get(s+'|'+z);
   if(!q)return sub('·');
   const v=q.delta,tip=q.upstream+' → '+q.downstream+' · '+signUnits(v,'А');
   return btn(signUnits(v,'А'),'adjacent',p.indexOf(q),'cell pairCell '+pairPaint(v),tip)
  })])
 });
 sheet(ui+table(['Нижний аппарат','Назначение','Уставка, А',...cols.map(d=>deviceTag(d))],tableRows,'gradeMatrix'),
  'В столбцах верхние аппараты. В ячейках разность уставок. Выберите ячейку для проверки пути.')
}
function limitPairDetail(i){
 const q=D.pair_limits[i],p=D.adjacent_protections.findIndex(r=>r.first===q.first&&r.last===q.last);
 const source=(name,x)=>!x?note(name+' · не задано'):split(name,div(str(x.source),'cond')+references(x.refs)+raw(x.values,'Условия и значения'));
 const u=q.table?.values;
 side(deviceTag(q.first)+' → '+deviceTag(q.last),format({'Режим':q.profile?pathMode(q.profile):'—','Источник':q.root,
   'Максимум КЗ, А':q.maximum_a??'—','Предел, А':q.limit_a??'—','Запас':signUnits(q.margin_a,'А')})+
   note(q.reason,q.passed!==true)+(u?format({'Верхний':u.UP_MODEL+' · '+u.UP_SETUP,'Нижний':u.DOWN_MODEL+' · '+u.DOWN_SETUP,
   'Условия':u.CONTEXT,'Напряжение, В':u.U_V,'Частота, Гц':u.HZ}):'')+
   (p<0?'':btn('Показать путь','adjacent',p))+
   source('Таблица изготовителя',q.table)+source('Расчёт в месте КЗ',q.calculation)+
   note('Оценка по заданным данным. Ток КЗ и применимость строки требуют отдельного подтверждения.'))
}
function adjacentDetail(k){
 const row=D.adjacent_protections[k],map=dict(D.network.arcs);
 const shots=new Map();
 for(const path of row.paths){
    const parts=path.arcs.map(id=>map[id]?.device||id);
    const id=path.profile+'|'+parts.join('>');
    if(!shots.has(id))shots.set(id,{mode:pathMode(path.profile),pins:[],parts});
    shots.get(id).pins.push(path.root.split('.').pop())
 }
 const list=[...shots.values()].map(e=>div(sub(e.mode+' · '+e.pins.join(' '))+
     div(e.parts.map(q=>'<span class="'+([row.first,row.last].includes(q)?'chosen':'')+'" title="'+esc(q)+'">'+esc(deviceTag(q))+'</span>').join(' → '),'gradeRoute'),'measureCard')).join('');
 const data=stats([['Верхний, А',num(row.i_up)],['Нижний, А',num(row.i_down)],['Запас, А',num(row.delta)]]);
 const bands=row.tests.map(id=>chip(id,'bandPlot',D.time_bands.findIndex(x=>x.id===id))).join('');
 side(row.upstream+' → '+row.downstream,data+heading(DUTY[row.receiver]?.title||row.receiver,3)+list+
    (bands?split('Опыты',bands):note('Сравнение временных характеристик не задано.'))+
    (row.limits?.length?split('Запас по таблице',row.limits.map(i=>{
      const x=D.pair_limits[i];return chip(pathMode(x.profile)+' · '+x.root+' · '+signUnits(x.margin_a,'А'),'limitPair',i)
    }).join('')):'')+
    note('По разности уставок селективность не установлена.',row.delta==null||row.delta<=0)+split('Основания',references(row.refs))+raw(row))
}
function bandPlot(k){
 const q=D.time_bands[k];
 let drawing='';
 if(q?.points?.length){
  const p=q.points,w=366,h=251;
  const vals=p.flatMap(a=>[a.min_up_ms,a.max_down_ms]).map(Math.log);
  let high=Math.max(...vals),low=Math.min(...vals);
  const x=a=>46+(w-68)*Math.log(a.a/q.minimum)/Math.log(q.maximum/q.minimum);
  const y=t=>23+(h-58)*(high-Math.log(t))/(high-low||1);
  const line=(name,cls)=>path(p.map((a,i)=>(i?'L':'M')+x(a)+' '+y(a[name])).join(' '),'bandLine '+cls);
  const v=q.worst,location=x(v);
  let grid=ln(46,12,46,h-25)+ln(46,h-25,w-10,h-25);
  grid+=txt(46,h-9,num(q.minimum),'small','start',12)+txt(w-20,h-9,num(q.maximum)+' А','small','end',12)+txt(41,14,'мс','small','end',12);
  for(let a=Math.ceil(low/Math.LN10);a<=Math.floor(high/Math.LN10);a++){
   const t=Math.pow(10,a);grid+=ln(46,y(t),w-10,y(t),'guide')+txt(41,y(t)+4,t>=1e4||t<.01?'1e'+a:num(t,2),'small','end',11)
  }
  drawing='<svg class="curvePlot" viewBox="0 0 '+w+' '+h+'" aria-label="Время и ток в логарифмическом масштабе">'+
   grid+line('min_up_ms','up')+line('max_down_ms','down')+ln(location,y(v.min_up_ms),location,y(v.max_down_ms),'bandGap')+
   dot(location,y(v.min_up_ms),3,'var(--accent)')+dot(location,y(v.max_down_ms),3,'var(--hot)')+'</svg>'+
   div('<b class="curveUp">↑ '+esc(DUTY[q.source]?.tag||q.source)+'</b> '+ms(v.min_up_ms)+
       ' · <b class="curveDown">↓ '+esc(DUTY[q.receiver]?.tag||q.receiver)+'</b> '+ms(v.max_down_ms),'measureCard')+
   format({'Ток':num(v.a,5)+' А','Заданный зазор':ms(q.gap_ms),'Остаток':ms(v.margin_ms)})
 }
 side(q.id,heading(q.reason,3)+drawing+note(q.basis)+rows('Кривые',q.descriptions||[],r=>note(r.model+' · '+r.source))+references(q.refs)+raw(q))
}
function ctCheck(k){
 const q=D.ct_circuits[k];
 side(q.device+' · '+q.phase,heading(q.reason,3)+format({'Датчик':q.ratio||'—','Предел петли':signUnits(q.limit_ohm,'Ом'),
  'Сопротивление':signUnits(q.loop_ohm,'Ом'),'Приборы':signUnits(q.instrument_va,'ВА'),
  'Проводники':signUnits(q.line_va,'ВА'),'Остаток':signUnits(q.reserve_va,'ВА')})+
  (q.source?note(q.source):note('Сопротивление всей вторичной петли не задано.'))+references(q.refs)+raw(q))
}
const measureRole={terminal_voltage:'Напряжение на выходе',supply_quality:'Измерение до ввода',
 synchronism_feed:'Синхронизм',bus_voltage:'Питание секции',low_voltage:'Отсутствие напряжения',
 undervoltage_coil:'Питание расцепителя',closed:'Замкнут',open:'Разомкнут',fast_open:'Контактор отключён',
 fast_closed:'Контактор включён',full_gap:'Полный разрыв'};
const lacks={below:'ниже порога',above:'выше порога',at:'на пороге',transfer:'преобразование',invalid:'неисправность'};
const motionEvent={motion:'Срабатывание',suppressed:'Запрет повтора',request:'Запрос',jam:'Заклинивание',trip:'Защита',
 cancel:'Отмена',environment:'Условия',reading:'Показания'};
function pickupBoard(){
 const physical=D.instrument_channels||[],records=D.measurement_quality||[],events=D.plant_events||[],v=sel.pickup;
 const views=[['wiring','Место измерения',physical.length],['values','Пороги',records.length],['motion','Исполнение',events.length]].filter(x=>x[2]);
 const cases=uniq(events.map(x=>x.case));
 if(!cases.includes(opts.fieldCase))opts.fieldCase=cases[0];
 setbar(choices(views)+(v==='motion'?combo('fieldCase',cases.map(k=>[k,k]),opts.fieldCase,'Опыт'):'')+spacer+inp('Сигнал или источник'));
 if(v==='motion'){
   const list=events.filter(x=>x.case===opts.fieldCase&&match(x));
   return sheet(page(list,['мс','Действие','Аппарат','Подробности','Удержание, мс'],x=>tr([val(x.t),pill(motionEvent[x.event]||x.event,['cancel','suppressed','jam'].includes(x.event)?'alert':'info'),
    mono(x.duty||'—'),movement(x),asNumber(x.duration)],'fieldDetail',events.indexOf(x))),
    'Показания получены по цепи питания, положению и состоянию полюсов')
 }
 if(v==='values'){
   return sheet(page(records.filter(x=>match(x)),['Канал','Величина','Граница','Измерений','Двоичных','Недостоверных','Неопределённых','Не проверено'],x=>tr([
    mono(x.signal),str(names[x.signal]?.title),mono((x.threshold??(x.lower!=null?x.lower+' … '+x.upper:'—'))+' '+x.unit),
    val(x.samples),val(x.bits),val(x.invalid),val(x.uncertain),x.open.map(t=>pill(lacks[t]||t,'alert')).join(' ')||sub('—')],'senseData',x.signal)),
    'Двоичный сигнал проверяет реакцию автоматики. Для проверки порога нужна измеренная величина.')
 }
 sheet(page(physical.filter(x=>match(x)||match(names[x.signal]?.title)),['Вход','Назначение','Объект','Измерительный канал','Принцип','Основание'],x=>tr([
   mono(x.signal),str(names[x.signal]?.title),mono(DUTY[x.duty]?.tag||x.duty),mono(DUTY[x.service]?.tag||x.service),
   str(measureRole[x.role]||x.role),x.inferred?pill('Архивный шаблон','alert'):pill('Задано правилом','info')],'channel',x.signal)),
   'Откройте канал, чтобы увидеть точку контроля и функции, которые используют сигнал')
}
function movement(x){
 if(x.levels)return Object.entries(x.levels).map(([k,v])=>pill(k+' = '+(v?1:0),v?'info':'plain')).join(' ');
 if(x.event==='environment')return str((x.live.length?x.live.join(', '):'Нет вводов')+(x.welded?.length?' · сваривание '+x.welded.join(', '):''));
 if(x.event==='cancel')return str(({priority:'Приоритет останова',trip:'Защита',jam:'Заклинивание',withdrawn:'Снят запрос'})[x.reason]||x.reason);
 return x.close==null?mono(x.signal||'—'):str((x.close?'Включение':'Отключение')+(x.welded?' · сваривание':''))
}
function motionDetail(i){
 const x=D.plant_events[i],drive=D.drive_models.find(r=>r.duty===x.duty);
 side(motionEvent[x.event],heading(ms(x.t),3)+div(movement(x),'measureCard')+
   (drive?split(drive.card,linksFor(Object.values(drive.commands))+note(drive.source)+references(drive.refs)):'')+
   (x.levels?linksFor(Object.keys(x.levels)):'')+raw(x))
}
function channelInfo(k){
 const q=D.instrument_channels.find(x=>x.signal===k);
 const consumers=(D.dependencies||[]).filter(x=>x[0]===k).map(x=>x[1]);
 side(k,heading(names[k]?.title,3)+format({'Функция':measureRole[q.role],'Аппарат':q.device||q.service,
   'Система':q.domain||'Механизм'})+div(linksFor(uniq([q.duty,q.service])),'measureCard')+
   (q.inferred?note('Роль восстановлена по шаблону ранней модели. Требуется явная привязка.',true):'')+
   (consumers.length?split('Передача сигнала',linksFor(consumers)):'')+references(q.refs)+raw(q))
}
function senseData(k){
 const q=D.measurement_quality.find(x=>x.signal===k),pts=(D.measurements||[]).filter(x=>x.signal===k);
 side(k,heading(names[k]?.title,3)+format({'Единица':q.unit,'Зона возврата':q.hysteresis??'—','Погрешность':q.tolerance??'—'})+
   (q.calibration?note(q.calibration.source||''):'')+table(['мс','Вход','Отклик','Опыт'],pts.slice(0,80).map(x=>tr([
    val(x.t),x.value==null?sub(x.mode==='discrete'?'Бит':'Нет данных'):val(x.value,4),x.uncertain?pill('Граница','alert'):mono(Number(x.output)),chip(x.case,'quickCase',x.case)])))+
   references(q.refs)+raw(q))
}

const cutKinds={cuts:'feeder_cuts',inlets:'inlet_paths',pe:'pe_routes',secondary:'isolated_outputs'};
const cutMode=k=>k==='return'?'От ИБП':k?.startsWith('bypass_')?'Обход · '+(acName[k.slice(7)]||k.slice(7)):acName[k]||k;
function cutTable(mode){
 const dataset=D[cutKinds[mode]],items=dataset.map((x,i)=>({...x,i})).filter(x=>match(x)||match(DUTY[x.service]?.tag));
 const tag=x=>mono(x.tag||DUTY[x.service]?.tag||x.service);
 const states=x=>test(x.passed,'Да','Разрыв');
 const top=stats([['Назначений',uniq(dataset.map(x=>x.service)).length],['Случаев',dataset.length],
    ['Совпало',dataset.filter(x=>x.passed).length],['Нарушений',dataset.filter(x=>x.passed===false).length]]);
 if(mode==='pe')return sheet(top+page(items,['Аппарат','Назначение','Конец пути','Без коммутации','Проверено до PE'],x=>
   tr([tag(x),str(x.title),mono(x.endpoint),test(!x.switched),states(x)],'cutDetail','pe~'+x.i)),
   'Непрерывность по соединениям. Нет подтверждения сечения и измеренного сопротивления.');
 if(mode==='secondary')return sheet(top+page(items,['Источник','Режим','До преобразования','После','Посторонние связи','Разделено'],x=>
   tr([tag(x),str(acName[x.profile]||x.profile),mono(x.primary.join(' · ')),mono(x.secondary.join(' · ')),val(x.bridges.length),test(x.passed)],'cutDetail','secondary~'+x.i)),
   'Проводящие связи первичной, вторичной цепи и PE. Порог прибора контроля изоляции проверяют отдельно.');
 const closed=(x,key)=>x.poles.filter(z=>z[key].length).map(z=>z.pin).join(' · ')||'—';
 if(mode==='inlets')return sheet(top+page(items,['Аппарат','Направление','Полюса','Под питанием','После ВА','После КМ','Итог'],x=>
    tr([tag(x),mono((x.role==='entry'?'Ввод ':'Шины ')+x.from_section+' → '+x.section),val(x.poles.length),
      mono(closed(x,'live')),mono(closed(x,'after')),mono(x.role==='tie'?closed(x,'after_fast'):'—'),test(x.passed)],'cutDetail','inlets~'+x.i)),
    'Для секционной связи поочерёдно размыкаются автомат и контактор. В столбцах «После» показаны проводники, на которых остаётся источник.');
 return sheet(top+page(items,['Ветвь','Назначение','Режим','От секции','До размыкания','После','Совпало'],x=>
   tr([tag(x),str(x.title),str(cutMode(x.profile)),mono(x.from_section+' → '+x.section),mono(closed(x,'live')),mono(closed(x,'after')),test(x.passed)],'cutDetail','cuts~'+x.i)),
  'Размыкается только собственный аппарат ветви. Для резерва проверяется включённая ветвь. Прямая нейтраль может оставаться подключённой.')
}
function cutBody(row){
 if(row.poles)return row.poles.map(p=>split(p.pin+' · '+(p.breaks?'Отключается':'Прямой проводник'),
   test(p.passed,'Как задано','Не совпало')+format({'До':p.live.join(' · ')||'—','После':p.after.join(' · ')||'—','Выход':p.to_node})+
   (row.role==='tie'?format({'После разрыва контактором':p.after_fast.join(' · ')||'—'}):'')+
   sub('Исходный путь')+div(mono(p.path.join(' → ')||'—'),'cond')+
   p.remaining.map(r=>div(mono(r.source+' → '+r.path.join(' → ')),'cond')).join(''))).join('');
 if(row.secondary)return format({'Первичные концы':row.primary.join(' · '),'Вторичные концы':row.secondary.join(' · '),
    'Посторонних связей':row.bridges.length})+row.bridges.map(x=>note([x.source,...x.path,x.connected].join(' → '),true)).join('');
 return format({'Защитный проводник':['PE',...row.path,row.endpoint].join(' → '),'Коммутация':row.switched?'Есть':'Нет',
          'Общие точки с рабочими цепями':row.foreign.join(' · ')||'Нет'})
}
function showCut(k){
 const [mode,i]=k.split('~'),x=D[cutKinds[mode]][+i];
 side(x.tag||x.device||x.service,heading(x.title||DUTY[x.service]?.title||x.service,3)+test(x.passed,'Совпало','Есть отклонение')+
  (x.profile?sub(' · '+cutMode(x.profile)):'')+cutBody(x)+references(x.refs)+raw(x))
}
function protectionReading(t,r){
 const first=r.rows?.[0];if(!first)return note('Не найдено подходящих данных. '+(r.missing||[]).join(' · '),true);
 let h=r.missing?.length?note('Нет данных · '+r.missing.join(' · '),true):'';
 if(r.allowed_poles)h+=format({'Допустимо полюсов':r.allowed_poles.join(' или '),'Размыкаются':first.poles.filter(p=>p.breaks).length});
 if(t.kind==='supply_range')h+=r.rows.map(x=>split(x.source,test(x.passes_range,'В диапазоне','Вне диапазона')+
    format({'На входе, В':num(x.lo)+' … '+num(x.hi),'По карточке, В':num(x.catalog_min)+' … '+num(x.catalog_max)}))).join('');
 else if(t.kind==='transformer_burden')h+=format({'Канал':first.device+' · '+first.phase,'Нагрузка':first.ratio,
     'Предел, Ом':num(first.limit_ohm,5),'Петля, Ом':num(first.loop_ohm,5),'Остаток, ВА':num(first.reserve_va,4),'Результат':first.reason});
 else if(t.kind==='protection_pair')h+=r.rows.map(x=>split(x.upstream+' → '+x.downstream,format({'Вверх, А':x.i_up,
    'Вниз, А':x.i_down,'Разность, А':num(x.delta),'Различных путей':x.paths.length,'Диапазонов':x.tests.length})+
    x.paths.slice(0,3).map(v=>div(mono(v.arcs.join(' → ')),'cond')).join(''))).join('');
 else h+=(r.required?format(t.kind==='sections'?{'Нужно секций':r.required,'Найдено':r.sections.join(', '),'Вводы':r.ports.join(', ')}:
     {'Полюсов задано':r.required,'Найдено':first.poles.length}):'')+r.rows.map(x=>'<details><summary>'+esc([x.tag,cutMode(x.profile)||x.service].filter(Boolean).join(' · '))+' '+test(x.passed)+'</summary>'+cutBody(x)+'</details>').join('');
 return h+note(r.scope)
}
