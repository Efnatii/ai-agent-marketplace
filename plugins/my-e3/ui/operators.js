// Parts of one operator, from the same contact schedule as the simulation.
const mountMM=x=>x==null?'—':num(x,3)+' мм';
function lengthBar(x,max){
 const scale=1000/Math.max(max,0.001);
 const left=scale*x.devices_mm,extra=scale*x.assemblies_mm,others=scale*(x.extras_mm||0);
 return '<svg role="img" aria-label="'+esc('Длина по известным размерам '+mountMM(x.required_lower_mm??x.minimum_mm))+'" class="mountLength" viewBox="0 0 1000 14" preserveAspectRatio="none">'+
  '<rect width="1000" height="14" fill="var(--head)"/><rect width="'+left+'" height="14" fill="var(--accent)"/>'+
  '<rect x="'+left+'" width="'+extra+'" height="14" fill="var(--violet)"/><rect x="'+(left+extra)+'" width="'+others+'" height="14" fill="var(--ink)"/></svg>'
}
function mountSummary(r){
 return format({'Реле с катушками':r.assigned,'Учтено ширин':r.known,'По аппаратам':mountMM(r.devices_mm),
    'С основаниями':mountMM(r.assemblies_mm),'Дополнительные аппараты':mountMM(r.extras_mm),'Сумма известных':mountMM(r.required_lower_mm??r.minimum_mm),
    'Без размера':r.unknown.length,'Группы на других аппаратах':r.without_body,'Условных исполнений':r.provisional})+
    (r.unused?.length?note('Нет такого исполнения · '+r.unused.join(' · '),true):'')+
    (r.packing?note(r.packing.reason,r.packing.fit!==true):'')+note(r.scope)
}
function railSelection(c){
 if(!c)return '';
 return heading('Замена реле при прежних связях',3)+
   stats([['Раздельных цепей',c.banks],['Нижняя граница, мм',num(c.lower_mm,3)],
     ['Дефицит от, мм',num(c.deficit_mm,3)],['Без размера',c.unknown_codes.length],
     ['Без подбора',c.uncovered.length]])+
   (c.ruled_out?note('Одной замены реле недостаточно. Проверьте другой способ реализации или размещение.',true):'')+
   table(['Питание','Цепей','Групп','От, мм'],c.by_supply.map(x=>tr([mono(x.supply),val(x.banks),val(x.groups),val(x.lower_mm,3)])))+
   note(c.scope);
}
function railBudget(p){
 if(!p?.rails?.length)return '';
 return stats([['Ряды, мм',num(p.gross_mm,3)],['Занято, мм',num(p.blocked_mm,3)],
     ['Доступно, мм',num(p.available_mm,3)],['Зазоры от, мм',num(p.gap_lower_mm,3)],
     ['Требуется от, мм',num(p.need_lower_mm,3)],['Дефицит от, мм',num(p.shortage_lower_mm,3)]])+
     table(['Ряд','Полная длина, мм','Занято, мм','Доступно, мм','Свободные участки, мм'],
        p.rails.map(a=>tr([readings.signed('mounting',mono(a.label),'Монтажный ряд'),
           val(a.gross_mm,3),val(a.blocked_mm,3),val(a.available_mm,3),
           mono(a.free.map(x=>num(x.from_mm,3)+' – '+num(x.to_mm,3)).join(' · ')||'—')])));
}
function mountingBoard(bar){
 const all=D.mountings||[],r=all.find(t=>t.id===opts.mount)||all[0];
 if(!r){setbar(bar);return sheet(note('Нет назначений аппаратов.'))}
 setbar(bar+spacer+combo('mount',all.map(t=>[t.id,t.title]),r.id,'Условия размещения'));
 const max=Math.max(...all.map(t=>t.required_lower_mm??t.minimum_mm));
 const comparison=all.map(z=>tr([str(z.title),mono(z.known+' / '+z.assigned),lengthBar(z,max),
        val(z.devices_mm,3),val(z.assemblies_mm,3),val(z.extras_mm,3),val(z.required_lower_mm??z.minimum_mm,3)],'mountPick',z.id));
 const tableRows=r.sets.map((v,i)=>tr([v.article?readings.signed('coil',mono(v.article),'Реле с катушкой'):mono('Нет исполнения'),
      v.socket?readings.signed('socketBase',mono(v.socket),'Основание'):mono('—'),
      val(v.count),val(v.pitch_mm,3),val(v.total_mm,3)],'mountDetail',String(i)));
 const assignment=r.packing?.rows||[];
 return sheet(stats([['Реле',r.assigned],['Без размера',r.unknown.length],['Группы на аппаратах',r.without_body],
    ['Условных исполнений',r.provisional],['Минимум, мм',num(r.required_lower_mm??r.minimum_mm,3)]])+
    table(['Расчёт','С размерами','Занятая длина','Аппараты, мм','С основанием, мм','Другие, мм','Сумма, мм'],comparison)+
    heading(r.title,3)+table(['Исполнение','Основание','Количество','Шаг, мм','Длина, мм'],tableRows)+
    (r.unused.length?note('В варианте нет исполнения · '+r.unused.join(' · '),true):'')+
    (r.hardware?.length?table(['Дополнительный аппарат','Шаг, мм','Количество','Основание'],r.hardware.map(x=>tr([mono(x.id),val(x.pitch_mm),val(x.count),str(x.source)]))):'')+
    (r.excluded_segments?.length?table(['Ряд','От, мм','До, мм','Занято','Основание'],r.excluded_segments.map(x=>tr([val(x.row),val(x.from_mm),val(x.to_mm),str(x.reason),str(x.source)]))):'')+
    (r.packing?note([r.packing.reason,r.packing.only_known?'Часть размеров отсутствует':'',
        r.packing.fit_scope==='example'?'Условные длины рядов':r.packing.source,r.gap_mm!=null?'Зазор '+mountMM(r.gap_mm):'Зазор не задан'].filter(Boolean).join(' · '),r.packing.fit!==true||!r.dimensions_complete||r.packing.fit_scope==='example'):'')+
    railSelection(r.packing?.fixed_banks)+railBudget(r.packing)+
    (assignment.length?table(['Ряд','Участок, мм','Доступно, мм','Занято, мм','Осталось, мм','Количество × ширина, мм'],
      assignment.map(a=>tr([readings.signed('mounting',mono(r.packing.rails?.[(a.rail??a.row)-1]?.label??(a.rail??a.row)),'Монтажный ряд'),mono(a.from_mm==null?'—':num(a.from_mm,3)+' – '+num(a.to_mm,3)),val(a.limit_mm,3),val(a.used_mm,3),val(a.free_mm,3),
        mono(a.pieces.map(x=>x.count+' × '+num(x.mm,3)).join(' · ')||'—')]))):'')+
    note(r.scope),'Нажмите на исполнение для сверки корпусов. Учтены только известные размеры.')
}
function mountDetail(i){
 const p=(D.mountings.find(x=>x.id===opts.mount)||D.mountings[0]).sets[+i];
 side(p.article||'Без артикула',format({'Основание':p.socket||'—','Ширина корпуса':mountMM(p.device_mm),
    'Шаг для расчёта':mountMM(p.pitch_mm),'Корпусов':p.count,'Длина':mountMM(p.total_mm)})+
    note(p.source||'Размер не подтверждён.')+split('Назначенные корпуса',p.members.map(mono).join(' ')))
}
const contactType=v=>v==='co'?'Перекидной':v==='no'?'НО':v==='nc'?'НЗ':'—';
const capText=x=>Object.entries(x||{}).filter(([k,n])=>n>0).map(([k,n])=>n+' '+contactType(k)).join(' · ')||'—';
function operatorBoard(kind,bar){
 const list=D.operator_assemblies||[],parts=D.operator_parts||[],info=D.control_summary||{};
 if(!list.length){
  setbar(bar);
  return sheet(note('Серия кнопок не задана. Для входов доступен фактический расход групп.'),'Задайте серию или перечень разрешённых исполнений в настройках поиска.')
 }
 if(kind==='components'){
  setbar(bar+spacer+inp('Артикул или вход'));
  return sheet(stats([['Устройств',pctx(info.matched,info.requested)],['Разных позиций',info.articles],['Деталей',info.pieces],['Физическая приёмка','Открыта']])+
    page(parts.filter(v=>match(v)),['Исполнение','Наименование','Шт.','Органы управления'],v=>
     tr([mono(v.article||v.card),str(v.title),val(v.quantity),v.signals.map(k=>chip(k,'chooseOperator',k)).join('')]))+
    (info.missing?.length?note('Без комплекта • '+info.missing.join(', '),true):''),
   'Полный состав выбранных кнопок. Перед заказом сверить с ранее учтёнными позициями.')
 }
 const x=list.find(x=>x.signal===opts.op)||list[0],kit=x.kit,slots=x.slots||[],sel=x.selection||{},id=x.signal;
 setbar(bar+spacer+combo('op',list.map(v=>[v.signal,v.signal+' · '+v.title]),id,'Орган управления')+cadButton('Подбор','operatorDetail',id,'decision'));
 if(!x.matched){
  return sheet(heading(x.title)+note(x.reason,true)+format({'Вход':id,'Нужно':capText(sel.need),'Проверено':num(sel.considered),'Подходит':num(sel.feasible)})+
    references(x.refs),'Состав не назначен. Нажмите «Подбор» для разбора причин.')
 }
 const first=x.family==='3SU1',head=kit.bom[0],count=slots.length,h=76,blockW=298,
   w=1114,y0=173,hh=y0+h*count+58,lim=(s,n=23)=>String(s||'').length<=n?s:String(s).slice(0,n-1)+'…';
 let body=txt(22,32,id,'zone','start')+txt(22,59,lim(x.title,36),'title','start')+
  txt(393,32,'НА УСТРОЙСТВЕ','caption','start')+txt(393,58,capText(x.physical_demand||x.demand),'tech','start')+
  txt(633,32,'ПОДОБРАНО','caption','start')+txt(633,58,capText(x.factory_capacity||x.available),'tech','start')+
  txt(w-22,32,'ОТБОР','caption','end')+txt(w-22,58,num(sel.feasible)+' из '+num(sel.considered),'title','end')+
  ln(21,82,w-21,82,'thin')+txt(22,116,first?'ГОЛОВКА И ДЕРЖАТЕЛЬ':'УСТРОЙСТВО','zone','start')+
  txt(327,116,first?'БЛОКИ':'ГРУППЫ','zone','start')+txt(641,116,'КОНТАКТ','zone','start')+
  txt(849,116,'НАЗНАЧЕНИЕ','zone','start');
 const bb=[],grp=kit.blocks.length?kit.blocks:slots.map(v=>({positions:[v.number],slot:v.number,article:head.article})),
       mid=y0+(count-1)*h/2;
 let y=y0;
 for(const g of grp){
  const center=y+(g.positions.length-1)*h/2;
  bb.push(center);
  body+=group('operatorDetail',rect(326,y-30,blockW,h*g.positions.length-14,'hotzone')+
    ln(326,y-24,326,y+h*g.positions.length-48,'inkPort')+
    txt(344,center-5,first?'Место '+g.slot+'   ·   '+(g.positions.length>1?'Две группы':g.positions[0]>3?'Второй ряд':'Первый ряд'):'Группа '+g.slot,'caption','start')+
    txt(344,center+16,lim(g.article||kit.code,30),'tech','start'),id,g.article);
  g.positions.forEach(num=>{
   const z=slots.find(v=>v.number===num),use=x.actual.find(v=>v.group===num),pickup=use?.assignment==='pickup',
      marks=(z.factory_pins||z.pins)?.filter(Boolean),kind=z.factory_kind||z.kind,type=contactType(kind),key='contact_'+kind,
      name=pickup?'Повторитель':use?.targets?.join(' · ')||'Свободен',
      secondary=pickup?(use.feeds?.length||0)+' кат.  ·  '+(use.source||''):use?.source||'',
      sign=kind==='co'?schemaInk.changeover(727,y+5,3.2,false,true,false):
        ['no','nc'].includes(kind)?glyph(kind==='no'?'g755_no':'g755_nc',727,y,3.2):syms[key]?glyph(key,727,y,2.75):'';
   const pins=marks?.join(' – ')||'Выводы уточнить';
   let s=rect(632,y-34,471,68,'hotzone')+txt(650,y+3,type,'tech','start')+sign+
    txt(719,y+25,pins,marks?'small':'small warn')+
    txt(852,y-3,lim(name,28),use?'tech':'caption','start')+txt(852,y+18,lim(secondary,30),'caption','start');
   if(use)s+=edge(761,y,837,y,'inkLink','var(--muted)');
   body+=group(pickup?'chooseCascade':'operatorDetail',s,id,[type,pins,name,secondary].join(' · '));y+=h
  })
 }
 body+=ln(257,mid,287,mid,'inkRelay')+ln(287,Math.min(mid,bb[0]),287,Math.max(mid,bb.at(-1)),'inkRelay');
 for(const c of bb)body+=ln(287,c,326,c,'inkRelay');
 let left=rect(21,mid-65,236,137,'hotzone')+schemaInk.figure(schemaInk.signal(id),139,mid-24,1.9,'var(--accent)')+
    txt(139,mid+15,lim(head.article||kit.code,26),'tech');
 if(first)left+=txt(139,mid+37,kit.bom[1]?.article,'small');
 else left+=caption(139,mid+42,lim(head.title,47),23);
 body+=group('operatorDetail',left,id,head.title)+ln(21,hh-53,w-21,hh-53,'thin')+
  txt(21,hh-21,x.terminals?'Номера по компоновке':'Номера требуют уточнения','warn','start')+
  txt(w-21,hh-21,'Исполнение и нагрузка контактов требуют проверки','caption','end');
 draw(w,hh,body,'Состав одного аппарата. Линии показывают принадлежность групп. Выберите блок для просмотра назначения.')
}
function operatorDetail(id){
 const x=D.operator_assemblies.find(v=>v.signal===id);
 if(!x)return;
 const kit=x.kit,p=x.selection||{},why={contact_type:'Не хватает групп нужного вида',fixed_capacity:'Другой состав групп'};
 const first=x.family==='3SU1',items=x.actual||[],pos=x.slots||[];
 let data=heading(x.title,3)+format({'Серия':first?'SIRIUS ACT 3SU1':'Карточки проекта',
   'Вариант':kit?.code||'—','Допустимо':pctx(p.feasible||0,p.considered||0),
   'Использование сигнала':capText(p.need),'На устройстве':capText(x.physical_demand||x.demand),'В комплекте':capText(x.factory_capacity||x.available),
   'Свободно':pos.length-items.length,'Сборка':x.matched?'Состав подобран':'Нет подходящего комплекта'})+
   note(kit?.scope||x.reason,true);
 if(items.some(u=>u.feeds?.length))data+=btn('Как распределён сигнал','chooseCascade',id);
 if(kit)data+=split('Назначение групп',table(['Гр.','Вид','Выводы','Нагрузка'],pos.map(z=>{
   const use=items.find(v=>v.group===z.number);
   return tr([num(z.number),str(contactType(z.kind)),mono(z.pins?.filter(Boolean).join(' / ')||'—'),
    !use?sub('Свободна'):use.assignment==='pickup'?str(use.feeds.join(' · ')):linksFor(use.targets||[])])
 })))+split('Состав',table(['Исполнение','Шт.'],kit.bom.map(z=>tr([mono(z.article||z.card),num(z.quantity)]))));
 const alt=p.best||[];
 if(alt.length)data+=split('Первые варианты',table(['Сборка','Повторитель','Своб.','Детали'],alt.map(a=>
   tr([mono(a.choice),a.pickup?'Да':'—',num(a.unused),num(a.parts)]))));
 if(Object.keys(p.rejected||{}).length)data+=split('Причины исключения',format(Object.fromEntries(Object.entries(p.rejected).map(([k,n])=>[why[k]||k,num(n)]))));
 data+=split('Основания',references(x.refs))+raw(x,'Все сведения и источники');
 side(id,data)
}
function operatorCascade(bar){
 const candidates=(D.input_demand||[]).filter(x=>x.uses.some(z=>z.feeds?.length));
 if(!candidates.length){setbar(bar);return sheet(note('Для входов не назначены повторители.'),'Контакты подключаются напрямую.')}
 const x=candidates.find(v=>v.signal===opts.op)||candidates[0],mechanism=D.operator_assemblies?.find(v=>v.signal===x.signal);
 const coilsBy=dict(D.coils),b=dict(D.bodies),targets=new Map();
 setbar(bar+spacer+combo('op',candidates.map(v=>[v.signal,v.signal+' · '+v.title]),x.signal,'Исходный сигнал')+
    (mechanism?cadButton('Орган управления','chooseOperator',x.signal,'ownership'):''));
 const uses=x.uses,feeds=uses.flatMap(v=>v.feeds||[]),direct=uses.filter(q=>!q.feeds?.length).length;
 for(const item of D.group_usage){
  if(!feeds.includes(item.owner))continue;
  if(!targets.has(item.owner))targets.set(item.owner,[]);
  targets.get(item.owner).push(item)
 }
 const short=(word,max=20)=>word?.length>max?word.slice(0,max-1)+'…':word;
 const w=1280,stride=44,border=18;let y=164;
 const line=(a,b,c,d)=>ln(a,b,c,d,'control');
 let s=txt(22,32,x.signal,'zone','start')+txt(22,60,short(x.title,38),'title','start')+
    txt(423,36,'ГРУППЫ ВХОДА','caption','start')+txt(423,58,capText(x.physical_demand||x.demand),'tech','start')+
    txt(653,36,'НАПРЯМУЮ','caption','start')+txt(653,58,direct+' гр.','tech','start')+
    txt(839,36,'ЧЕРЕЗ КАТУШКИ','caption','start')+txt(839,58,feeds.length+' кат. · '+[...targets.values()].flat().length+' гр.','tech','start')+
    txt(w-border,48,x.verified?'Вход подтверждён':'Проверить вход',x.verified?'g':'warn','end')+
    ln(border,83,w-border,83,'thin');
 for(const [x0,title]of [[23,'ПЕРВИЧНЫЙ КОНТАКТ'],[371,'ПОВТОРИТЕЛЬ'],[738,'ГРУППА'],[953,'ПОЛУЧАТЕЛЬ']])s+=txt(x0,112,title,'zone','start');
 const mark=(v,x,y)=>{
  const face=v.mechanical||v.kind,key='contact_'+face,marks=v.assigned?uniq(v.pins.flat().filter(Boolean)).join(' / '):'—';
  const ugo=face==='co'?schemaInk.changeover(x+64,y,2.5,false,true,false):
    ['no','nc'].includes(face)?glyph(face==='no'?'g755_no':'g755_nc',x+64,y-5,2.7):syms[key]?glyph(key,x+64,y-6,2.4):'';
  return txt(x,y-4,contactType(face),'tech','start')+ugo+
   txt(x+64,y+17,short(marks,21),'small')
 };
 const dest=(v,at)=>{
  const body=rect(929,at-26,338,52,'hotzone')+schemaInk.figure(v.targets.length===1?schemaInk.signal(v.targets[0]):'signal',954,at,.97)+
      txt(984,at-3,short(v.targets.join(' · '),32),'tech','start')+
      txt(984,at+16,short(v.source,33),'caption','start');
  return group(v.targets.length===1?'showFn':'cascadeDetail',body,v.targets.length===1?v.targets[0]:v.owner,v.targets.join(' · '))
 };
 for(const u of uses.slice().sort((a,b)=>Number(!!b.feeds)-Number(!!a.feeds)||a.group-b.group)){
   const locations=[];
   if(u.feeds?.length){
    for(const id of u.feeds){
     const c=coilsBy[id],g=targets.get(id)||[],center=y+(g.length-1)*stride/2;
     const box=rect(352,center-36,278,72,'hotzone')+glyph('g756_coil',393,center,2.6)+
       txt(431,center-11,short(id,25),'tech','start')+
       txt(431,center+19,short((c?.invert?'Инверсия · ':'')+(c?.supply||'')+' · '+pctx(g.length,b[id]?.capacity)+' гр.',31),'caption','start');
     s+=group('cascadeDetail',box,id,b[id]?.article||id);
     locations.push(center);
     s+=ln(414,center,689,center,'inkRelay')+ln(689,Math.min(center,y-8),689,Math.max(center,y+Math.max(g.length-1,0)*stride-8),'inkRelay');
     for(const row of g){
      s+=ln(689,y-8,735,y-8,'inkRelay')+
       group('cascadeDetail',rect(729,y-26,160,52,'hotzone')+mark(row,746,y),id,row.contacts.join(' · '))+
       edge(841,y-4,927,y-4,'inkLink','var(--muted)')+dest(row,y);y+=stride
     }
     y+=g.length<2?37:13
    }
    y+=21
   }else{
      locations.push(y);s+=edge(242,y,927,y)+dest(u,y);y+=stride+35
   }
   const focus=(locations[0]+locations.at(-1))/2;
   if(u.feeds?.length){
    s+=line(242,focus,295,focus)+line(295,locations[0],295,locations.at(-1));
    for(const c of locations)s+=line(295,c,352,c)+tri(352,c,0,'var(--violet)')
   }
   const head=rect(20,focus-32,222,64,'hotzone')+mark(u,36,focus)+txt(228,focus+2,short(u.source,9),'small','end');
   s+=group(mechanism?'operatorDetail':'capacity',head,x.signal,u.owner);
   s+=ln(border,y-39,w-border,y-39,'thin');
 }
 draw(w,y-14,'<g class="cascade">'+s+'</g>','Распределение сигнала. Пунктир показывает управление. Нажмите на повторитель или получателя.')
}
function cascadeDetail(id){
 const c=D.coils.find(t=>t.id===id),b=D.bodies.find(t=>t.id===id);
 const groups=D.group_usage.filter(q=>q.owner===id);
 let h=heading(b?.article||id,3)+format({'Сигнал':b?.driver||c?.driver,'Групп занято':pctx(groups.length,b?.capacity),
  'Источник':c?.supply||'—','Передача':c?(c.invert?'Инверсия':'Прямая'):'Контакт входа','Ток катушки':c?.ma==null?'—':num(c.ma)+' мА'});
 if(c)h+=split('Питание катушки',format({'От':c.start,'Возврат':c.back,'Система':c.domain}));
 h+=split('Физические контакты',table(['№','Контакт','Выводы','Назначение'],groups.filter(v=>!v.feeds).map(z=>tr([num(z.group),str(contactType(z.kind)),
   mono(z.assigned?uniq(z.pins.flat()).join(' / '):'—'),linksFor(z.targets)]))));
 if(b?.basis)h+=note(b.basis);
 if(D.failure_cases?.some(t=>t.part===id))h+=btn('Последствия отказа','faultInfo',id);
 side(id,h+references(b?.refs)+raw({groups,coil:c,body:b},'Первичные данные'))
}
