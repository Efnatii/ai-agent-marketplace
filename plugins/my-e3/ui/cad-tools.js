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
function commandTools(q,frame){
 const i=D.frame_signals.indexOf(q.signal);
 const levels=uniq(D.frames.map(x=>outputValue(x,i)).filter(x=>x!=null)).sort();
 if(opts.levelSignal!==q.signal||opts.level!=null&&outputValue(frame,i)!==opts.level)opts.level=null;
 opts.levelSignal=q.signal;
 const rows=D.frames.filter(f=>opts.level==null||outputValue(f,i)===opts.level);
 const levelsMenu=levels.length?combo('level',[['*','Оба уровня'],...levels.map(x=>[x,'Выход '+x])].slice(levels.length===1?1:0),opts.level??'*','Уровень выхода'):'';
 const groups=lineGroups(),current=groups.find(x=>x.items.includes(q));
 const choices=sel.control==='BUS'&&current?current.items:D.circuits;
 const signalMenu=combo('signal',choices.map(x=>[x.signal,x.signal+' · '+(fn[x.signal]?.title||names[x.signal]?.title||'')]),q.signal,'Функция');
 const groupMenu=sel.control==='BUS'?combo('busKey',groups.map(g=>[g.key,g.label+' · '+g.items.length]),current?.key,'Общая линия'):'';
 const list=rows.map(item=>{
   const x=item.seq===frame.seq?frame:item;
   return [x.seq,'#'+x.seq+'   '+x.scenario+'   '+num(x.t)+' мс']
 });
 const pins=sel.control!=='BUS'&&sel.control!=='NETS'?cadButton(opts.showPins?'Скрыть выводы':'Показать выводы','pins','','parts',!!opts.showPins):'';
 const original=pins&&syms.g755_no&&syms.g755_nc?cadButton(opts.normalSigns?'Положение в выбранном кадре':'Исходные УГО контактов','cadPosition','','position',!!opts.normalSigns):'';
 return modeBar()+groupMenu+signalMenu+levelsMenu+combo('seq',list,frame.seq,'Кадр расчёта')+
  '<i class="rule"></i>'+pins+original+(fn[q.signal]||names[q.signal]?cadButton('Формула · '+q.signal,'function',q.signal,'logic'):'')+
  crossLinks(q.signal)+(opts.occurrence&&!['sample','moment'].includes(opts.occurrence.group)?cadButton('Вернуться к событию','memReturn','','memory'):'')+
  (q.supply_unassigned&&hasSection('feed_options')?cadButton('Допустимые источники','feedMatrix',q.signal,'availability'):'')
}
function changeCircuit(key,mode){
 if(!Object.hasOwn(M.branch_keys||{},key))return;
 if(key!==opts.signal){
    const o=opts.occurrence;
    delete opts.occurrence;delete opts.level;opts.pathAxis='';
    if(o&&['moment','sample'].includes(o.group)&&o.id===opts.seq){
      const kind=D.sample_intervals?.[o.index]?.signal===key?'sample':'moment';
      const next=sampleOccurrence(key,opts.seq,kind+'~'+o.index+'~'+o.at);
      if(next)opts.occurrence=next
    }
 }
 opts.signal=key;sel.control=mode;
 hide();jump('control',mode)
}
function cadSelection(el){
 const k=el.dataset.select,v=el.value;
 if(k==='level'){
   const i=D.frame_signals.indexOf(opts.signal);
   opts.level=v==='*'?null:Number(v);
   if(opts.level!=null){
      const f=D.frames.find(x=>x.seq===opts.seq);
      if(outputValue(f,i)!==opts.level){
        const candidate=D.frames.find(x=>x.scenario===f?.scenario&&outputValue(x,i)===opts.level)||D.frames.find(x=>outputValue(x,i)===opts.level);
        if(candidate){opts.seq=candidate.seq;delete opts.occurrence}
      }
   }
 }else if(k==='busKey'){
   const b=lineGroups().find(g=>g.key===v);if(b)changeCircuit(b.items[0].signal,'BUS');return true
 }else if(k==='signal'&&tab==='control'){changeCircuit(v,sel.control);return true}
 else if(k==='boardRoute'){if(v)fire('route',v);return true}
 else if(k==='netService'){opts.netService=v;opts.netClass=''}
 else if(k==='timeSignal'){opts.intervalSignal=v;delete opts.intervalIndex;delete opts.cursorMs}
 else if(k==='sample'){opts.intervalIndex=Number(v);delete opts.cursorMs}
 else if(k==='timeClass'){opts.timeClass=v;delete opts.intervalIndex;delete opts.intervalSignal;delete opts.cursorMs}
 else if(k==='studyPick'){opts.studyPick=v}
 else return false;
 pg=0;hide();render();return true
}
function cadAction(t,k){
 switch(t){
 case 'buildInfo':buildInfo();break;
 case 'boardBack':delete opts.boardPlane;opts.duty=k;hide();jump('power','main');break;
 case 'powerParts':opts.bodySource='network';opts.netService=k;opts.netClass='';hide();jump('parts','bodies');break;
 case 'cadCircuit':if(tab!=='schedule'||sel.schedule!=='diagram'||followSample(k))changeCircuit(k,'ALL');break;
 case 'cadLine':changeCircuit(k,'BUS');break;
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
 case 'trialCompare':opts.studyPick=k;hide();jump('study','comparison');break;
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
   const inner=rect(x-6,y-29,step-28,57,active?'cadSelect':'hotzone',0)+
    txt(x+7,y+4,g.label,g.common?'tech cadBlue':g.key==='open'?'tech cadOrange':'tech','start')+
    txt(x+171,y+4,val,hot===1?'tech g':'tech')+
    txt(x+198,y-3,g.common?v.source:'Отдельные цепи','tech','start')+
    txt(x+198,y+17,g.common?v.back:'Общей шины нет','caption','start')+
    txt(x+607,y-3,g.items.length+' цеп.','tech','end')+txt(x+607,y+17,'Выход 1   ·   '+high,'caption','end');
   s+='<g data-net="'+esc(g.key)+'">'+group('cadLine',inner,active?q.signal:v.signal,g.label+' · открыть цепи')+'</g>';
   s+=ln(x-6,y+29,x+step-34,y+29,'thin')
 });
 draw(w,n*64+82,s,D.circuits.length+' цепей · '+groups.filter(x=>x.common).length+' общих линий · кадр '+frame.seq);
 viewLegend([['selected','Источник'],['energised','Есть питание'],['incomplete','Нет назначения']])
}
function commonLine(q,state,frame){
 const g=lineGroups().find(g=>g.items.includes(q)),idx=g.items.indexOf(q);
 const pageLength=8,base=Math.floor(idx/pageLength)*pageLength,rows=g.items.slice(base,base+pageLength);
 const first=127,dy=74,w=1300,xx=78,xx2=w-73,ys=rows.map((v,i)=>first+dy*i),bottom=ys.at(-1)+48;
 const active=g.common&&state[q.supply]===1;
 const wireStyle='wire bus '+(active?'live':'dead');
 let s=txt(25,28,g.label,'zone cadBlue','start')+txt(w/2,28,frame.scenario+'   ·   '+num(frame.t)+' мс','tech')+
    txt(w-25,28,(base+1)+'–'+(base+rows.length)+' из '+g.items.length,'caption','end')+ln(24,45,w-24,45,'thin');
 if(g.common){
    s+=txt(xx-10,70,q.source,'tech cadBlue','start')+txt(xx2+10,70,q.back,'tech cadBlue','end');
    s+=ln(xx,83,xx,ys.at(-1),wireStyle)+ln(xx2,83,xx2,ys.at(-1),'wire bus cadReturn');
    for(const y of junctionYs(ys,null,[83]))s+=dot(xx,y,3.4,active?'var(--safe)':'var(--ghost)')+dot(xx2,y,3.4,'var(--muted)')
 }else s+=txt(30,71,'Независимые цепи','caption','start');
 s+=txt(464,70,'Ветви','caption')+txt(765,70,'Команда','caption')+txt(1060,70,'Выход','caption');
 rows.forEach((row,i)=>{
   const y=ys[i],selected=row===q,energised=!row.supply_unassigned&&(row.supply==='DRY'||state[row.supply]===1);
   let routes=null;
   try{routes=linkedRoutes(row,'ALL',state,energised)}catch{}
   const open=!routes||!routes.length||row.supply_unassigned||(!g.common&&g.key!=='dry');
   const pathOn=!open&&routes.some(x=>x.active);
   const line=pathOn?'wire live':'wire dead';
   const title=fn[row.signal]?.title||names[row.signal]?.title||row.signal;
   let branch=rect(xx+5,y-32,xx2-xx-10,64,'hotzone',0)+
     txt(xx+27,y-12,row.signal,selected?'tech cadBlue':'tech','start')+
     (g.common?ln(xx,y,293,y,line):displayPivot(293,y,false))+
     rect(293,y-22,338,44,'cadCell',1)+
     (g.common?ln(631,y,673,y,line):ln(631,y,673,y,'stream'))+
     rect(673,y-22,421,44,selected?'cadSelect':'cadCell',1)+
     txt(686,y+4,clipped(title,42),'cadLabel','start')+
     ln(1026,y-22,1026,y+22,'thin')+
     txt(1060,y+5,state[row.signal]??'?',state[row.signal]===1?'tech g':'tech')+
     (g.common?ln(1094,y,xx2,y,line):displayPivot(1094,y,false));
   if(open)branch+=txt(462,y+4,!routes?'Путь не прослежен':'Источник не задан','cadOrange');
   else routes.forEach(({key,active},j)=>{
     const dx=338/routes.length,cx=293+dx*(j+.5);
     if(j)branch+=ln(cx-dx/2,y-22,cx-dx/2,y+22,'thin');
     branch+=txt(cx,y+4,pathLabels[key]+'  '+Number(active),active?'cadOn':'caption')
   });
   s+='<g data-circuit="'+esc(row.signal)+'">'+group('cadCircuit',branch,row.signal,row.signal+' · '+title+' · открыть цепь')+'</g>';
 });
 draw(w,bottom,s,g.common?'Общая линия · '+q.supply+' · кадр '+frame.seq:'Отдельные цепи · кадр '+frame.seq);
 viewLegend([['energised','Путь замкнут'],['selected','Выбрано'],['incomplete','Не назначено']])
}
