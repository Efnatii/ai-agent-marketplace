/* Toolbar actions follow the selected object. A cross-link is offered only
   when its destination contains this very signal in the selected build. */
function cadButton(caption,action,key,icon,checked=null){
 const disabled=checked==null?'':' aria-pressed="'+String(checked)+'"';
 const sign=action==='pins'?'xt2':action==='cadPosition'?'g755_no':'';
 const svg=sign&&syms?.[sign]?.draw?.length?'<svg width="23" height="21" viewBox="-12 -11 24 22" aria-hidden="true">'+
   (sign==='xt2'?glyph('xt2',-2,0,.51,true,'currentColor'):glyph(sign,0,0,1.48,false,'currentColor'))+'</svg>':viewIcon(icon);
 return '<button type="button" class="cadAction'+(checked?' on':'')+'" '+a(action,key)+disabled+' aria-label="'+esc(caption)+'" title="'+esc(caption)+'">'+svg+'</button>'
}
function dressTools(host){
 const keys={quickCase:'trace',withdrawalInfo:'inputs',plot:'trace',event:'catalogue',states:'state',
     centerFn:'flow',delay:'sources',fitDevices:'parts',showFn:'logic'};
 const steps={sigStep:['Предыдущие сигналы','Следующие сигналы'],roll:['Предыдущие кадры','Следующие кадры'],step:['Предыдущий опыт','Следующий опыт']};
 for(const b of host.querySelectorAll('button[data-a]:not(.cadAction)')){
   const {a:act,k}=b.dataset,back=k==='-1';
   const dir=Object.hasOwn(steps,act);
   const icon=dir?(back?'prevEvent':'nextEvent'):act==='jump'?k.split('|')[0]:keys[act];
   if(!icon)continue;
   const title=dir?steps[act][back?0:1]:b.title||b.textContent;
   b.setAttribute('aria-label',title);b.title=title;
   b.classList.add('cadAction');b.innerHTML=viewIcon(icon);
   if(act==='sigStep')b.firstElementChild.style.transform='rotate(90deg)'
 }
}
function viewSignal(){
 return tab==='control'?opts.signal:tab==='flow'?opts.center:tab==='branch'&&sel.branch!=='list'?opts.target:
  tab==='decision'&&sel.decision==='logic'?opts.tree:
  tab==='schedule'&&sel.schedule==='diagram'?opts.intervalSignal:tab==='memory'&&sel.memory==='path'?opts.memPath:null
}
function frameAt(name,t){
 const run=M.sample_index?.[name];
 if(!run||!Number.isFinite(t)||t<0||t>run.end)return null;
 return run.steps.findLast(row=>row[0]<=t)?.[1]??null
}
function sampleOccurrence(signal,seq,slug){
 const [type,id,at,...extra]=slug.split('~'),i=Number(id),t=Number(at),q=D.sample_intervals?.[i];
 if(!['sample','moment'].includes(type)||extra.length||!/^\d+$/.test(id)||!/^\d+$/.test(at)||!Number.isInteger(t)||!q||
   (type==='sample'?q.signal!==signal:!Object.hasOwn(M.branch_keys||{},signal))||
   t<(q.start??q.end)||t>q.end||frameAt(q.case,t)!==seq)return null;
 return {signal,id:seq,group:type,caseID:q.case,at:t,index:i,slug}
}
function followSample(id){
 const q=D.sample_intervals?.[opts.intervalIndex];
 if(!q||id!==q.signal)return false;
 const t=opts.cursorMs??q.end,seq=frameAt(q.case,t);
 if(seq==null){
    side(id,heading(q.case+' · '+num(t)+' мс',3)+note('Для этого момента нет подтверждённого кадра цепи.',true));
    return false
 }
 opts.pathLink={signal:id,seq,branch:'ALL',source:'sample~'+opts.intervalIndex+'~'+t};
 return true
}
function carryInterval(id){
 opts.intervalSignal=id;opts.timeClass='all';delete opts.intervalIndex;delete opts.cursorMs;
 if(tab!=='control'||id!==opts.signal)return;
 const f=D.frames?.find(x=>x.seq===opts.seq),o=opts.occurrence;
 if(o?.group==='sample'){
   opts.intervalIndex=o.index;opts.cursorMs=o.at;opts.cursorFor=o.index;
 }else if(f)opts.eventWindow={signal:id,case:o?.caseID||f.scenario,time:o?.at??f.t,seq:f.seq}
}
function appliesTo(k,id){
 return !!id&&M.destinations?.[k]?.includes(id)
}
function crossLinks(signal){
 const on=(page,allow,caption,action)=>page!==tab&&existsTab(page)&&allow?cadButton(caption+' · '+signal,action,signal,page):'';
 return on('control',Object.hasOwn(M.branch_keys||{},signal),'Открыть цепь','cadCircuit')+
  on('decision',!reduced&&Object.hasOwn(M.branch_keys||{},signal),'Подбор схемы','gotoTree')+
  on('flow',Object.hasOwn(D.logic||{},signal),'Связи','centerFn')+
  on('schedule',appliesTo('samples',signal),'Переходы во времени','cadInterval')+
  on('memory',appliesTo('memory',signal),'Память','memPath')+
  on('branch',appliesTo('choices',signal),'Рассмотренные варианты','searchFn')+
  on('joins',rowsByKey[signal]?.joins?.length,'Стыки','joinFn')
}
function outputValue(frame,offset){
 if(offset<0||!frame)return null;
 const byte=frame.flags?.slice(offset*2,offset*2+2);
 return byte==='00'?0:byte==='01'?1:null
}
// Two recorded experiments can have the same caption. Only name a pair
// when both IDs and the captions (including the profile) actually match.
function trialChoices(rows){
 const counts=new Map(),titles=new Map();
 for(const r of rows){
   const label=(r.title||r.id)+(r.profile?' · '+r.profile:'');
   titles.set(r.id,label);counts.set(label,(counts.get(label)||0)+1)
 }
 return rows.map(({id})=>{
   const label=titles.get(id);
   if(counts.get(label)===1)return [id,label];
   if(counts.get(label)===2&&/_[AB]$/.test(id)){
     const channel=id.slice(-1),other=id.slice(0,-1)+(channel==='A'?'B':'A');
     if(titles.get(other)===label)return [id,channel+' · '+label,other]
   }
   return [id,id+' · '+label]
 })
}
function trialSelect(rows,key){
 const options=trialChoices(rows),pair=options.find(([k])=>k===key)?.[2];
 const swap=pair?'<button type="button" class="cadAction" '+a('trialMate',pair)+' aria-label="'+esc('Сменить канал · '+pair)+'" title="'+esc('Сменить канал · '+pair)+'">'+cadMarks.icon('link')+'</button>':'';
 return [combo('ev',options,key,'Сценарий'),swap]
}
function selectTrial(id){
 opts.ev=id;opts.span='full';opts.cursor=null;pg=0;
 delete opts.measurementLink;delete opts.eventLink;delete opts.trialAddress;
 hide();render()
}
function commandTools(q,frame){
 const observation=cadObservation.controls(q,frame);
 const groups=lineGroups(),current=groups.find(x=>x.items.includes(q));
 const choices=sel.control==='BUS'&&current?current.items:D.circuits;
 const list=choices.map(x=>[x.signal,x.signal+' · '+(fn[x.signal]?.title||names[x.signal]?.title||'')]);
 if(sel.control!=='BUS')for(const e of D.embedded||[])if(!circuit[e.signal])list.push([e.signal,e.signal+' · Встроено · '+(names[e.signal]?.title||'')]);
 const signalMenu=combo('signal',list,q.signal,'Функция');
 const groupMenu=sel.control==='BUS'?combo('busKey',groups.map(g=>[g.key,g.label+' · '+g.items.length]),current?.key,'Общая линия'):'';
 const pins=sel.control!=='BUS'&&sel.control!=='NETS'?cadButton(opts.showPins?'Скрыть выводы':'Показать выводы','pins','','parts',!!opts.showPins):'';
 const original=pins&&syms.g755_no&&syms.g755_nc?cadButton(opts.normalSigns?'Положение в выбранном кадре':'Исходные УГО контактов','cadPosition','','position',!!opts.normalSigns):'';
 return modeBar()+groupMenu+signalMenu+(groupMenu?busTools(current,q):'')+observation+
  '<i class="rule"></i>'+pins+original+(fn[q.signal]||names[q.signal]?cadButton('Формула · '+q.signal,'function',q.signal,'logic'):'')+
  crossLinks(q.signal)+(opts.occurrence&&!['sample','moment','run'].includes(opts.occurrence.group)?cadButton('Вернуться к событию','memReturn','','memory'):'')+
  (q.supply_unassigned&&hasSection('feed_options')?cadButton('Допустимые источники','feedMatrix',q.signal,'availability'):'')
}
function changeCircuit(key,mode){
 if(!Object.hasOwn(M.branch_keys||{},key))return;
 if(key!==opts.signal){
    opts.occurrence=cadObservation.sameTime(opts.occurrence,key);
    delete opts.observation;opts.pathAxis='';
 }
 opts.signal=key;sel.control=mode;
 hide();jump('control',mode)
}
function cadSelection(el){
 if(el.dataset.compare!=null)return comparisonBoard.choose(el);
 const k=el.dataset.select,v=el.value;
 if(tab==='control'&&['seq','traceCase','level'].includes(k))return cadObservation.choose(k,v);
 if(k==='busKey'){
   const b=lineGroups().find(g=>g.key===v);if(b)changeCircuit(b.items[0].signal,'BUS');return true
 }else if(k==='seq'&&tab==='decision'){
   opts.seq=+v;delete opts.occurrence
 }else if(k==='ev'){
   selectTrial(v);return true
 }else if(k==='signal'&&tab==='control'){
    if(!circuit[v]){el.value=opts.signal;cadObservation.embedded(v);return true}
    changeCircuit(v,sel.control);return true
 }
 else if(k==='boardRoute'){if(v)fire('route',v);return true}
 else if(k==='netService'){opts.netService=v;opts.netClass=''}
 else if(k==='timeSignal'){opts.intervalSignal=v;delete opts.intervalIndex;delete opts.cursorMs}
 else if(k==='sample'){opts.intervalIndex=Number(v);delete opts.cursorMs}
 else if(k==='timeClass'){opts.timeClass=v;delete opts.intervalIndex;delete opts.intervalSignal;delete opts.cursorMs}
 else return false;
 pg=0;hide();render();return true
}
function cadAction(t,k){
 switch(t){
 case 'obsStep':cadObservation.step(+k);break;
 case 'obsPeer':changeCircuit(k,tab==='control'?sel.control:'ALL');break;
 case 'obsReset':cadObservation.restore();hide();render();break;
 case 'obsExplain':cadObservation.explain(circuit[k]);break;
 case 'trialMate':if(eventList().some(e=>e.id===k))selectTrial(k);break;
 case 'buildInfo':buildInfo();break;
 case 'boardBack':delete opts.boardPlane;opts.duty=k;hide();jump('power','main');break;
 case 'powerParts':opts.bodySource='network';opts.netService=k;opts.netClass='';hide();jump('parts','bodies');break;
 case 'cadCircuit':if(tab!=='schedule'||sel.schedule!=='diagram'||followSample(k))changeCircuit(k,'ALL');break;
 case 'cadLine':changeCircuit(k,'BUS');break;
 case 'railWide':opts.railWide=!opts.railWide;render();break;
 case 'cadInterval':
   carryInterval(k);
   hide();jump('schedule','diagram');break;
 case 'cadSample':
   opts.intervalIndex=Number(k);delete opts.intervalSignal;delete opts.cursorMs;opts.timeClass='all';
   hide();jump('schedule','diagram');break;
 case 'cadMoment':setMoment(+k);break;
 case 'cadPrev':stepMoment(-1);break;
 case 'cadNext':stepMoment(1);break;
 case 'cadPosition':opts.normalSigns=!opts.normalSigns;opts.pathAxis='';render();break;
 case 'trialCompare':comparisonBoard.read(k);hide();jump('study','comparison');break;
 default:return false
 }
 return true
}
function lineGroups(){
 const groups=new Map();
 for(const c of D.circuits||[]){
   const missing=c.supply_unassigned||!c.source||!c.supply||c.supply!=='DRY'&&!c.back;
   const dry=!missing&&c.supply==='DRY';
   const key=missing?'open':dry?'dry':JSON.stringify([c.supply,c.source,c.back]);
   if(!groups.has(key))groups.set(key,{key,label:missing?'Нет источника':dry?'Сухие контакты':c.supply,items:[],common:!missing&&!dry});
   groups.get(key).items.push(c)
 }
 return [...groups.values()].sort((a,b)=>Number(b.common)-Number(a.common)||a.label.localeCompare(b.label,'ru',{numeric:true}))
}
function lineIndex(q,state,frame){
 const groups=lineGroups(),columns=groups.length>7?2:1,n=Math.ceil(groups.length/columns),step=660;
 const w=step*columns+28;
 let s=txt(28,36,'Питание команд','title','start')+txt(w-27,36,frame.scenario+'   ·   '+num(frame.t)+' мс','tech','end');
 groups.forEach((g,i)=>{
   const x=28+Math.floor(i/n)*step,y=94+(i%n)*64;
   const v=g.items[0],hot=g.common?state[v.supply]:null,active=g.items.includes(q);
   const high=g.items.filter(c=>state[c.signal]===1).length;
   const val=g.common?(hot===1?'1':hot===0?'0':'?'):'—';
   const mark=g.common?schemaInk.domain(names[v.supply]?.domain):g.key==='dry'?'dry':'alarm';
   const inner=rect(x-6,y-29,step-28,57,'hotzone',0)+(active?ln(x-5,y-21,x-5,y+19,'inkFocus'):'')+
    schemaInk.figure(mark,x+21,y,.9,hot===1?'var(--safe)':g.key==='open'?'var(--hot)':'var(--ink)')+
    txt(x+45,y+4,g.label,g.common?'tech cadBlue':g.key==='open'?'tech cadOrange':'tech','start')+
    txt(x+195,y+4,val,hot===1?'tech g':'tech')+
    (g.common?ln(x+222,y-12,x+253,y-12,'wire bus '+(hot===1?'live':'dead'))+ln(x+222,y+11,x+253,y+11,'wire cadReturn'):'')+
    txt(x+271,y-7,g.common?v.source:'Отдельные цепи','tech','start')+
    txt(x+271,y+15,g.common?v.back:'Общей шины нет','caption','start')+
    txt(x+607,y-3,g.items.length+' цеп.','tech','end')+txt(x+607,y+17,'Выход 1   ·   '+high,'caption','end');
   s+='<g data-net="'+esc(g.key)+'">'+group('cadLine',inner,active?q.signal:v.signal,g.label+' · открыть цепи')+'</g>';
   s+=ln(x-6,y+29,x+step-34,y+29,'thin')
 });
 draw(w,n*64+82,s,D.circuits.length+' цепей · '+groups.filter(x=>x.common).length+' общих линий · кадр '+frame.seq);
 viewLegend([['selected','Источник'],['energised','Есть питание'],['incomplete','Нет назначения']])
}
