/* Availability, domain boundaries and measured envelopes share the solver's identifiers. */
const supplyLabel={normal:'Сеть',only_A:'Только I',only_B:'Только II',dark:'Нет сети',stored:'Накопитель',battery:'АКБ',return_off:'Нет возврата',backed:'С резервом',start_locked:'Без ключа',start_key:'С ключом'};
const supplyMode={line:'От сети',battery:'Независимый возврат',off:'Нет возврата'};
const explainFlags={protocol_mapping:'Проверить преобразование',unconfirmed:'Не подтверждено',read_channel_open:'Нет ресурса чтения',undeclared_read:'Не указан отбор',different_command:'Другой источник команды',input_without_receiver:'Нет получателя',role_only:'Только назначение'};
const typeLabel={entry:'Ввод',stored:'Накопитель',conversion:'Преобразование',external:'Внешняя граница'};
const deviceLabel=k=>devices[k]?.label||k;
const indexed=(a,b)=>a+':'+b;
const allPowers=()=>Object.keys(D.supply_map||{}).filter(k=>D.signals[k]?.kind==='supply').sort();
function matrixTag(v,role,key,ink,tip){
 return btn(v,role,key,'cell '+ink,tip)
}
const feedStatus={
 voltage:'Другая система питания',no_path:'Нет подтверждённого пути',off:'В обязательный момент питания нет',
 unconfirmed:'Нет явного задания на все обязательные моменты',gap:'Команда при снятом питании',
 implicit:'Ноль на шине без явного задания в кадре',no_command:'Нет активной команды',review:'Проверить назначение и нагрузку'
};
function feedMatrix(){
 const list=D.feed_options,summary=D.feed_review;
 const index=new Map(list.map((p,i)=>[p.rail+'|'+p.signal,i]));
 const rails=uniq(list.map(p=>p.rail)),targets=summary.outputs.slice();
 if(targets.includes(opts.feedSignal))targets.unshift(...targets.splice(targets.indexOf(opts.feedSignal),1));
 const group=rails.filter(k=>match(k)||match(names[k]?.title)||targets.some(t=>match(t)||match(names[t]?.title)));
 const cells=group.map(k=>{
    const source=D.supply_map?.[k]?.domain||list.find(t=>t.rail===k)?.rail_domain;
    const row=[mono(k)+' '+sub(names[k]?.title||''),schemaInk.supply(k,source)+mono(source)];
    for(const key of targets){
       const i=index.get(k+'|'+key),v=list[i];
       if(!v){row.push('—');continue}
       const label=v.status==='voltage'?'·':v.status==='review'?'0':v.status==='gap'?v.explicit_losses:v.status==='off'?'×':'?';
       const ink=v.status==='voltage'?'absent':v.status==='review'?'':v.status==='off'||v.status==='gap'?'alert':'warn';
       row.push(matrixTag(label,'feedRow',i,ink,key+' · '+k+' · '+feedStatus[v.status]))
    }
    return tr(row)
 });
 return sheet(stats([['Без источника',targets.length],['Входы питания',rails.length],['Обязательные точки',summary.required],
   ['Без видимых потерь',summary.statuses.review||0]])+
   table(['Источник','Система',...targets],cells,'availability'),
   'Число — состояния с явной потерей питания. 0 — требуется проверка назначения. × — нарушено требование. ? — неполные данные. · — другое напряжение.')
}
function feedDetail(i){
 const q=D.feed_options[i],f=q.first;
 const data=heading(names[q.signal]?.title||q.signal,3)+sub(q.title)+
   format({'Нужно':q.domain,'Есть':q.rail_domain,'Путь':q.resolved?q.source:'Не подтверждён',
     'Требуется включение':q.required,'Явно есть питание':q.present,
     'Состояний с командой':q.requested_states??'—','Команда без питания':q.missing_states??'—',
     'Из них снятие задано':q.explicit_losses??'—'});
 const tests=rows('Обязательные моменты',q.checks,x=>div(mono(x.case)+' '+num(x.t)+' мс '+
    (x.origin==='step'?test(x.present,'Есть','Нет'):pill(x.origin==='unknown'?'Нет данных':'По умолчанию','alert')),'evrow'));
 const first=f&&q.compatible?split(f.explicit?'Задано снятие':'Состояние не задано явно',
      btn(f.case+' · '+f.t+' мс · № '+f.frame,'feedFrame',i)):'';
 side(q.signal+' · '+q.rail,data+note(feedStatus[q.status],q.status!=='review')+tests+first+
  split('Основания',cites(uniq([...q.refs,...q.rail_refs])))+note(D.feed_review.scope))
}
function availabilityBoard(){
 if(gridReview.supports(sel.availability))return gridReview.board(sel.availability);
 const point=D.source_states||[],power=allPowers(),summary=D.source_analysis||{},selMode=sel.availability;
 const profiles=point.map(q=>[q.id,supplyLabel[q.id]||q.id]);
 if(!point.some(x=>x.id===opts.supplyProfile))opts.supplyProfile=point[0]?.id;
 const state=point.find(x=>x.id===opts.supplyProfile);
 const all=selMode==='levels';
 const modes=workModes(tab);
 if(D.feed_review){
   if(selMode==='feeds'){
     setbar(modeBar(modes)+spacer+inp('Источник или функция'));
     return feedMatrix()
   }
 }
 setbar(modeBar(modes)+
    (all?'':combo('supplyProfile',profiles,opts.supplyProfile,'Исходный режим'))+spacer+inp('Питание или аппарат'));
 if(!state)return sheet(note('В этой сборке нет наблюдаемых адресов питания.'));
 const powerLabel=s=>schemaInk.supply(s)+chip(s,'showFn',s)+' '+sub(clipped(names[s]?.title,32));
 const has=x=>!query||match(x)||match(names[x]?.title);
 if(all){
   const counters=[['Контрольные точки',power.length],['Режимы',point.length],['Аппараты',summary.devices]];
   if(summary.trials!=null)counters.push(['Разрывы',summary.trials],['Изменили питание',summary.recorded_changes]);
   const rows=power.flatMap((s,i)=>has(s)?[tr([powerLabel(s),...point.map((q,j)=>{
    const ok=q.state[s];
    const hint=names[s]?.title+' · '+(supplyLabel[q.id]||q.id)+' · '+(ok==null?'Нет данных':ok?'Есть питание':'Нет питания');
    return matrixTag(ok==null?'?':ok?'1':'0','railTrace',indexed(i,j),ok==null?'alert':ok?'good':'absent',hint)
   })])]:[]);
   return sheet(stats(counters)+table(['Цепь',...profiles.map(([id,label])=>label)],rows,'availability'),
    '1 — питание есть, 0 — отсутствует, ? — не определено. Нажмите на ячейку для просмотра пути.')
 }
 const focus=D.source_losses.filter(x=>x.profile===state.id);
 if(selMode==='lost'){
   const filtered=focus.filter(q=>match(q)||match(deviceLabel(q.device)));
   return sheet(stats([['Аппаратов с изменениями',focus.length],['Проверено отключений',state.tested??'—'],['Появлений питания',focus.filter(q=>q.unexpected.length).length]])+
    page(filtered,['Аппарат','Ветвь','Цепи без питания','Появилось питание'],q=>tr([schemaInk.unit(q.device)+mono(q.device),str(DUTY[q.duty]?.title||q.duty),
     q.lost.map(t=>pill(t,'alert')).join(' '),q.unexpected.map(t=>pill(t,'bad')).join(' ')],'lossDetail',D.source_losses.indexOf(q))),
    'Изменения относительно выбранного режима при отключении одного аппарата. Штатное групповое отключение тоже учитывается.')
 }
 const active=power.filter(s=>state.state[s]),pairs=D.source_pairs.filter(q=>q.profile===state.id);
 if(!pairs.length)return sheet(note(active.length<2?'В этом режиме одновременно запитано меньше двух цепей.':'В этой сборке нет опыта по парам для выбранного режима.'));
 const direct=new Map();
 for(const p of pairs){const i=D.source_pairs.indexOf(p);direct.set(indexed(p.first,p.second),i);direct.set(indexed(p.second,p.first),i)}
 const list=active.filter(has);
 const rows=list.map(a=>tr([chip(a,'showFn',a),...active.map(z=>{
   if(a===z)return '<span class="muted">·</span>';
   const ix=direct.get(indexed(a,z)),q=D.source_pairs[ix];
   if(!q||!q.tested)return pill('?');
   return matrixTag(q.common.length,'lossPair',ix,q.same_pair?'same':q.common.length?'alert':'good',
       a+' / '+z+' · '+(q.same_pair?'Одна пара проводников. ':'')+'Общих отключений '+q.common.length)
 })]));
 sheet(stats([['Питаний',active.length],['Пар',pairs.length],['С общим отказом',pairs.filter(x=>x.common.length).length]])+
  table(['Пара',...active],rows,'availability'),
  'Число аппаратов, каждый из которых снимает оба питания. Серые ячейки обозначают общую пару проводников. Нажмите для разбора.')
}
function lossAccess(l){
 return table(['Аппарат','Потеря питания'],l.map(q=>tr([mono(q.device),str(q.lost.join(', '))],'lossDetail',D.source_losses.indexOf(q))))
}
function pointTitle(q){
 return format({'Вводы':q.grid.join(', ')||'Отключены','Внешний канал':supplyMode[q.mode]||q.mode,'Запас энергии':q.stored?'Задан':'Без запаса','Одиночных отключений':q.tested??'Нет записи'})
}
function traceList(rail,profile){
 const info=D.supply_map?.[rail],evidence=D.source_routes?.find(z=>z.profile===profile)?.pins;
 if(!info?.found)return note('Нет привязки к обоим проводникам.',true);
 if(!evidence)return note('В этой редакции сохранена только точка контроля.')+div(mono(info.pair.join(' · ')),'formula');
 const arcs=dict(D.network.arcs),queue=[...info.pair],pins=new Set(queue);
 const groups=[];
 for(let i=0;i<queue.length;i++){
  const name=queue[i],routes=evidence[name]||[];
  let lines='';
  for(const leg of routes){
   const path=leg.arcs.map(k=>arcs[k]?.device||k);
   const title=typeLabel[leg.kind]||leg.kind;
   const next=leg.required.filter(x=>!pins.has(x));
   for(const k of next){pins.add(k);queue.push(k)}
   lines+=div('<b>'+esc(title)+'</b> '+mono(leg.device)+'<br>'+
      [leg.origin,...path,...(path.length?[name]:[])].map(mono).join(' <em>→</em> ')+
      (leg.required.length?'<br>'+sub('Зависит от '+leg.required.join(' · ')):'')+raw(leg,'Участки схемы'),'feedTrace')
  }
  groups.push(div(mono(name)+(lines||div(sub('Активный источник не прослеживается'),'feedTrace')),'track'))
 }
 return split('Проводники и источники',groups.join(''))+sub('Один путь от каждого активного источника. Зависимость через преобразователь показана отдельно.')
}
async function railTrace(k){
 const [i,j]=k.split(':').map(Number),s=allPowers()[i],q=D.source_states[j],ok=q.state[s],mark=cycle;
 const losses=D.source_losses.filter(x=>x.profile===q.id&&x.lost.includes(s));
 if(hasSection('source_routes'))await dataStage('source_routes');
 if(mark!==cycle||tab!=='availability')return;
 side(s+' · '+(supplyLabel[q.id]||q.id),heading(names[s]?.title||s,3)+
   (ok==null?pill('Неизвестно','alert'):ok?pill('1 · Есть питание','good'):pill('0 · Нет питания','plain'))+
   pointTitle(q)+btn('Общие отказы в этом режиме','showLossPairs',q.id)+traceList(s,q.id)+(losses.length?split('Отключают эту цепь',lossAccess(losses)):'')+
   (Object.keys(q.commands).length?raw(q.commands,'Состояние команд'):'')+references(names[s]?.refs))
}
function lossPair(i){
 const pair=D.source_pairs[i],list=D.source_losses.filter(x=>x.profile===pair.profile&&pair.common.includes(x.device));
 side(pair.first+' ↔ '+pair.second,heading(supplyLabel[pair.profile]||pair.profile,3)+
   format({'Отключено по одному':pair.tested,'Снимают оба питания':pair.common.length})+
   (pair.same_pair?note('Обе точки контролируют одну пару проводников.',true):'')+
   (list.length?lossAccess(list):note('Общих разрывов в указанном опыте не найдено.'))+
   sub(D.source_analysis.scope||''))
}
function lossDetail(i){
 const x=D.source_losses[i],part=devices[x.device];
 side(x.device,heading(part?.label||part?.title||x.duty,3)+pointTitle(D.source_states.find(q=>q.id===x.profile))+
    split('Потеря питания',linksFor(x.lost))+(x.unexpected.length?split('Появилось питание',linksFor(x.unexpected)):'')+
    split('Основания',references(x.refs))+raw(part,'Аппарат'))
}
function diagnosticsAction(t,k){
 switch(t){
  case 'adjacent':adjacentDetail(+k);break;
  case 'limitPair':limitPairDetail(+k);break;
  case 'bandPlot':bandPlot(+k);break;
  case 'ctCheck':ctCheck(+k);break;
  case 'channel':channelInfo(k);break;
  case 'senseData':senseData(k);break;
  case 'fieldDetail':motionDetail(+k);break;
  case 'railTrace':railTrace(k).catch(fault);break;
  case 'showLossPairs':opts.supplyProfile=k;jump('availability','pairs');break;
  case 'lossPair':lossPair(+k);break;
  case 'lossDetail':lossDetail(+k);break;
  case 'borderPoint':portDetail(k);break;
  case 'deviceDemand':deviceDemand(+k);break;
  case 'railDemand':railDemand(k);break;
  case 'focusRail':opts.rail=k;jump('inrush','members');break;
  case 'railCases':opts.rail=k;jump('inrush','cases');break;
  default:return false
 }
 return true
}
function portFlags(q){
 return q.flags.length?q.flags.map(t=>pill(explainFlags[t]||t,['different_command','undeclared_read'].includes(t)?'bad':'alert')).join(' '):pill(q.role==='outside'?'Граница':'Без замечаний модели',q.role==='outside'?'plain':'info')
}
function boundariesBoard(){
 const all=D.interface_roles||[],mode=sel.inputs;
 if(portMap.supports(tab,mode))return portMap.board(mode);
 const options=workModes(tab);
 if(D.withdrawal&&mode==='withdrawal')return withdrawalView(options);
 setbar(modeBar(options)+spacer+inp('Стык, имя, функция'));
 const show=x=>mode==='all'||mode==='unknown'&&!x.confirmed||mode==='flags'&&x.flags.length||x.role===mode||x.direction===mode;
 const list=all.filter(q=>show(q)&&match(q)).sort((x,y)=>+y.flags.includes('undeclared_read')-+x.flags.includes('undeclared_read'));
 const link=v=>v.length?mono(v.slice(0,2).join(', '))+(v.length>2?sub(' +'+(v.length-2)):''):sub('—');
 sheet(stats([['Стыки',all.length],['Транзит',all.filter(x=>x.direction==='through').length],['С местным чтением',all.filter(x=>x.role==='tap').length],
  ['Без местного отбора',all.filter(x=>x.role==='passive').length],['Не описано чтение',all.filter(x=>x.flags.includes('undeclared_read')).length,'badtext']])+
  page(list,['Сигнал','Смежник','Назначение','Участие','Вход или источник','Кто читает','Зависимые команды','Статус'],q=>tr([mono(q.id),str(q.owner),str(q.title),schemaInk.boundary(q),
    link(uniq([...q.inputs,...q.local,...q.senders])),link(q.targets),link(q.affected),portFlags(q)],'borderPoint',q.id)),
  'Откройте сигнал для перехода к логике шкафа. Зависимость по формуле отдельно от факта исполнения команды.')
}
function portDetail(id){
 const q=D.interface_roles.find(x=>x.id===id),v=D.external.find(x=>x.id===id);
 if(!q)return;
 const sel=q.role==='tap'?'Вход одновременно участвует в логике шкафа.':'';
 const box=(label,ids)=>ids?.length?split(label,div(linksFor(ids),'measureCard')):'';
 const out=uniq([...q.local,...q.senders]),affected=uniq([...(q.affected||[]),...out]);
 const target=uniq(affected.map(k=>D.logic?.[k]?.target).filter(Boolean));
 const addr=target.map(k=>D.interface_roles.some(x=>x.id===k)?chip(k,'borderPoint',k):mono(k)).join(' ');
 const tests=D.contract_results?.filter(t=>t.kind==='usage'&&t.result?.id===id&&!t.retired)||[];
 side(q.id,heading(q.title,3)+sub(q.owner)+div(schemaInk.boundary(q)+portFlags(q),'portStatus')+
  (sel?note(sel,q.flags.includes('undeclared_read')):'')+
  format({'Роль в модели':usageRole[q.role],'Среда':v?.medium||'—','Источник':q.source||'—','Назначение по исходнику':q.confirmed?'Подтверждено':'Нет подтверждения'})+
  (v?.purpose?note(v.purpose):'')+
  (hasSection('port_points')&&q.role!=='outside'?chip('Состав сигнала','portJump','points|'+q.id):'')+
  (hasSection('port_inputs')&&q.inputs?.length?chip('Действие','portJump','terminals|'+q.id):'')+
  rows('Если убрать чтение',(D.withdrawal_pairs||[]).map((x,i)=>({...x,i})).filter(x=>x.ports.includes(q.id)),
    p=>div(chip(p.case_a+' ↔ '+p.case_b,'borderPair',p.i)+' '+esc(ms(p.t)),'evrow'))+
  box('Что поступает',q.inputs)+box('Получатели в шкафу',q.targets)+box('Индикация',q.observed_indicators)+box('Зависимые команды',q.affected)+box('Формируют выход',out)+
  (target.length?split('Назначение команд',addr):'')+
  (q.read_basis?split('Основание отбора',references([q.read_basis])):'')+
  rows('Проверки',tests,x=>div(chip(x.ref,'named',x.id)+' '+test(x.passed),'evrow'))+
  rows('Наблюдения выхода',q.command_cases,x=>chip(x,'quickCase',x))+
  split('Требования',references(q.refs))+raw(v,'Объявленный стык')+raw(q,'Наблюдаемые связи'))
}
function withdrawalView(options){
 const x=D.withdrawal,items=D.withdrawal_pairs.map((p,i)=>({...p,i})),grid=!!x.axes&&x.axes.every(a=>a.length<=12);
 const useGrid=grid&&opts.hideView!=='list';
 setbar(modeBar(options)+spacer+(grid?combo('hideView',[['grid','Матрица'],['list','Пары опытов']],useGrid?'grid':'list','Вид'):'')+
     btn('Расчёт','withdrawalInfo',''));
 if(!useGrid){
    const top=stats([['Скрыто входов',Object.keys(x.hidden).length],['Проверены пары',x.compared],['Неразличимы',x.incompatible],
      ['Разных наборов',items.length],['Нижняя оценка',x.minimum??'—']]);
    return sheet(top+page(items,['Различает','Первый опыт','Второй опыт','Время','Команды','Пар'],p=>tr([
      readings.signals(p.inputs),mono(p.case_a),mono(p.case_b),str(ms(p.t)),readings.signals(Object.keys(p.demands)),num(p.count)
    ],'borderPair',p.i)),x.scope)
 }
 const [rows,cols]=x.axes,w=154,l=222,wide=l+cols.length*w+66,bottom=176+rows.length*76;
 let s=txt(38,34,'ЕСЛИ УБРАТЬ ЧТЕНИЕ    /    '+Object.keys(x.hidden).length+' входов','zone','start');
 s+=txt(38,64,'Одинаковая история      ·      разные команды','title','start')+
    txt(wide-35,34,'Неразличимы    '+x.incompatible+' пар','tech','end')+
    txt(wide-35,64,'Наборов входов    '+x.sets+(x.distinct!=null?'    ·    Ситуаций    '+x.distinct:''),'caption','end');
 const label=(v,a,b)=>schemaInk.figure(schemaInk.signal(v),a,b-22,.8,'var(--accent)')+
     txt(a,b+2,clipped(v,17),'tech')+txt(a,b+19,clipped(x.hidden[v].join(' · '),19),'caption');
 cols.forEach((v,j)=>s+=label(v,l+w*(j+.5),128));
 for(const [i,first] of rows.entries()){
    let y=157+i*76;
    s+=label(first,115,y+30);
    for(const [j,second]of cols.entries()){
      let p=items.find(e=>e.inputs.includes(first)&&e.inputs.includes(second)),left=l+w*j;
      if(!p){s+=txt(left+w/2,y+42,'—','caption');continue}
      let cell=rect(left+3,y+3,w-6,70,'node',1)+txt(left+w/2,y+33,p.count+' ×','r','middle',18)+
       txt(left+w/2,y+54,p.times?.length>1?'Моментов · '+p.times.length:ms(p.t),'caption');
      s+=group('borderPair',cell,p.i,p.case_a+' ↔ '+p.case_b)
    }
 }
 s+=txt(38,bottom+15,'Минимум для этих пар    '+(x.minimum??'—')+' сигналов','tech','start')+
  txt(38,bottom+40,'Число относится только к выбранным событиям и исходным сигналам. Для расчёта и ограничений нажмите «Расчёт».','caption','start');
 draw(Math.max(860,wide),bottom+78,s,'× — число неразличимых пар. Выберите ячейку для сравнения ожидаемых команд.')
}
function withdrawalInfo(){
 const x=D.withdrawal;
 side('Без чтения транзита',format({'Обязательных моментов':x.points,'Сравнено пар':x.compared,
   'Пар с разными требованиями':x.incompatible,'Разных ситуаций':x.distinct??'—','Повторные пары':x.repeated??'—',
   'Групп входов':x.sets,'Исключено точек':x.excluded,
   'Выборка ограничена':x.capped?'Да':'Нет','Минимум сигналов в выборке':x.minimum??'Не определён'})+
  (x.witness?split('Один минимальный набор',linksFor(x.witness)):'')+
  (x.essential?.length?split('Единственные различители',linksFor(x.essential)):'')+note(x.scope,true)+
  rows('Условно исключено',Object.keys(x.hidden),k=>div(mono(k)+' '+x.hidden[k].map(p=>chip(p,'borderPoint',p)).join(''),'evrow')))
}
function borderPair(i,n=0){
 const q=D.withdrawal_pairs[i],cases=(q.situations||[]).map(z=>D.withdrawal_cases?.[z]).filter(Boolean);
 let cursor=n,x=q,bar='';
 for(const c of cases){
   if(cursor<c.samples.length){
    const [case_a,case_b]=c.samples[cursor];x={...q,...c,case_a,case_b};break
   }
   cursor-=c.samples.length
 }
 if(cases.length&&q.count>1){
   bar=(n>0?btn('‹','withdrawalStep',i+'~'+(n-1)):'')+sub('  '+(n+1)+' из '+q.count+'  ')+
     (n+1<q.count?btn('›','withdrawalStep',i+'~'+(n+1)):'')+
     sub('   Ситуаций · '+cases.length)
 }
 const mark=(k,name)=>[name,chip(k,'quickCase',k)];
 const cols=['I','II'],keys=Object.keys(x.demands).sort();
 const status=(sequence,prior)=>sequence?.length?sequence.map(([t,v])=>ms(t)+' → '+v).join(' · '):'Без изменений · '+prior;
 let h=bar+heading(ms(x.t)+' · разные команды',3)+
   table(['Опыт','Сценарий'],[tr(mark(x.case_a,'I')),tr(mark(x.case_b,'II'))])+
   split('Ожидание в этот момент',table(['Выход',...cols],keys.map(k=>tr([chip(k,'showFn',k),...x.demands[k].map(t=>mono(t))]))))+
   split('Отличаются только эти входы',table(['Вход',...cols],x.inputs.map(k=>{
    const d=x.changes[k];return tr([mono(k),str(status(d.a,d.initial)),str(status(d.b,d.initial))])
   })))+split('Граница',x.ports.map(k=>chip(k,'borderPoint',k)).join(''))+
   format({'Совпало изменений на остальных входах':x.observations,'Пар с таким набором входов':x.count,'Опытов с общим прошлым':x.common_cases});
 if(x.levels_total)h+=split('Заданы вместе · '+keys.join(' / '),mono(x.levels.join(' · '))+' '+sub(x.levels.length+' из '+x.levels_total));
 side('Группа входов · '+(i+1),h+note('Остальные входы совпадают до этого момента включительно. Чтобы выбрать команду, нужен различающий сигнал.',true)+raw(x,'Основание сравнения'))
}
const niceMa=x=>x==null?'—':num(x,3)+' мА';
const loadType={timer:'Выдержка',coil:'Катушка',load:'Потребитель'};
function inrushBoard(){
 if(gridReview.supports(sel.inrush))return gridReview.board(sel.inrush);
 const rows=D.load_envelope,mode=sel.inrush,rails=rows.map(x=>[x.supply,x.supply+' · '+(names[x.supply]?.title||x.source)]);
 if(!rows.some(x=>x.supply===opts.rail))opts.rail=rows[0]?.supply;
 const filter=opts.rail;
 const menu=modeBar();
 setbar(menu+(mode==='summary'?'':combo('rail',rails,filter,'Цепь питания'))+spacer+inp('Поиск по расчёту'));
 if(!rows.length)return sheet(note('В сборке не заданы потребители с привязкой к питанию.'));
 if(mode==='members'){
  const items=D.power_components.filter(x=>x.supply===filter&&match(x));
  return sheet(page(items,['Обозначение','Узел','Сигнал','Рабочий, мА','Пуск, мА','Длительность, мс','Основание'],q=>tr([mono(q.id),readings.signed(q.kind==='coil'?'coil':q.kind==='timer'?'timer':'out',str(loadType[q.kind])),readings.signal(q.signal),val(q.ma,3),val(q.pickup_ma,3),val(q.pickup_ms,3),q.verified?pill('Карточка','info'):pill('Проверить','alert')],'deviceDemand',D.power_components.indexOf(q))),
    'Прочерк означает, что для данного параметра нет исходных данных.')
 }
 if(mode==='cases'){
  const mark=cycle;
  return dataStage('power_cases').then(()=>{
   if(mark!==cycle)return;
   const cases=D.power_cases.filter(x=>x.supply===filter),local=cases.filter(x=>match(x));
   const scale=readings.maxAbs(cases.flatMap(x=>[x.steady?.steady_ma,x.peak?.envelope_ma]));
   const calc=(row,x)=>row.first?pill('Превышение','bad'):row.missing||row.missing_pickup?pill('Неполные данные','alert'):x.maximum_ma==null?pill('Нет предела'):pill('В пределах','good');
   const q=rows.find(x=>x.supply===filter);
   sheet(page(local,['Сценарий','Рабочий, мА','С пуском, мА','Начало, мс','Конец, мс','Включено','Пик / Iдл','Свыше Iдл, мс','Результат'],v=>tr([mono(v.case),readings.current(v.steady?.steady_ma,scale,v.missing),
       readings.current(v.peak?.envelope_ma,scale,v.missing||v.missing_pickup),val(v.peak?.t,3),val(v.peak?.end,3),val(v.peak?.active),readings.ratio(v.peak?.envelope_ma,q.maximum_ma,'мА','max','inkSoft'),q.maximum_ma==null?'—':val(v.over_ms,3),calc(v,q)],'quickCase',v.case)),
    'Одна шкала для токов этой шины. Знак ? означает неполную сумму. Интервал относится к пику с учётом пуска.')
  })
 }
 const sum=n=>rows.reduce((a,b)=>a+b[n].length,0);
 const brief=[['Цепи',rows.length],['Потребители',D.power_components.length],['Нет рабочего тока',sum('no_ma')],['Нет пусковых данных',sum('no_peak')],['Не включались',sum('unseen')]];
 sheet(stats(brief)+table(['Питание','Напряжение, В','Участвовало','Рабочий, мА','С пуском, мА','Предел, мА','Пик / Iдл','Нет пуска','Максимум в сценарии','Статус'],
   rows.filter(x=>match(x)).map(q=>tr([readings.supply(q.supply),val(q.volts),pctx(q.seen,q.items),val(q.steady?.steady_ma,3),val(q.peak?.envelope_ma,3),val(q.maximum_ma),readings.ratio(q.peak?.envelope_ma,q.maximum_ma,'мА','max','inkSoft'),
     q.no_peak.length?pill(q.no_peak.length,'alert'):num(0),mono(q.peak?.case),q.first?pill('Превышение','bad'):q.passed?pill('В модели','good'):pill('Открыто','alert')],'railDemand',q.supply)),'availability'),
   'Суммы — только по известным параметрам. Отсутствующие пусковые данные оставляют результат открытым.')
}
function railDemand(k){
 const q=D.load_envelope.find(x=>x.supply===k);
 if(!q)return;
 const point=(name,v,value)=>v?split(name,div(chip(v.case,'quickCase',v.case)+' · '+ms(v.t)+' – '+ms(v.end)+' · '+mono(niceMa(v[value])),'measureCard')+
    sub('Включено '+v.active+' · без рабочего тока '+v.missing+' · без пусковых данных '+v.missing_pickup)):'';
 side(k,heading(names[k]?.title||q.source,3)+div(btn('Потребители','focusRail',k)+btn('Сценарии','railCases',k),'measureCard')+
  format({'Источник':q.source,'Рабочий предел':niceMa(q.maximum_ma),'Пусковой предел':niceMa(q.maximum_pickup_ma),'Без подтверждения':q.unverified})+
  point('Максимум рабочего тока',q.steady,'steady_ma')+point('Максимум с учётом пусков',q.peak,'envelope_ma')+
  (q.first?note('Превышение · '+q.first.case+' · '+ms(q.first.t),true):'')+
  (q.no_ma.length||q.no_peak.length?note('Результат частичный. Значения без исходных данных не входят в сумму.',true):'')+
  sub(q.scope)+raw(q,'Условия расчёта'))
}
function deviceDemand(i){
 const q=D.power_components[i];
 side(q.id,heading(loadType[q.kind],3)+linksFor([q.signal])+format({'Питание':q.supply,'Рабочий ток':niceMa(q.ma),'Пусковой ток':niceMa(q.pickup_ma),'Длительность пуска':ms(q.pickup_ms)})+
  (Array.isArray(q.basis)?references(q.basis):mono(q.basis))+raw(q,'Все параметры'))
}
