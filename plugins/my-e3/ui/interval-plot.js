/* Only observed levels and times from this build are rendered. Unknown
   prefixes and single samples cannot be continued across the diagram. */
function intervalPlot(menu){
 const all=D.sample_intervals.map((v,i)=>({...v,i}));
 const rank={miss:0,unknown:1,intermediate:2,other_failure:3,edge:4,stable:5,single:6};
 const ordered=all.slice().sort((a,b)=>(rank[a.status]??9)-(rank[b.status]??9)||a.i-b.i);
 const display=[['all','Все'],['edge','Переходы'],['intermediate','Между точками'],['stable','Без смены'],['single','Одна точка'],['miss','Расхождения'],['unknown','Нет значения'],['other_failure','Отказ в опыте']];
 const occurs=by(all,'status'),counts=new Map(occurs.map(([k,v])=>[k,v.length]));
 const filter=counts.has(opts.timeClass)?opts.timeClass:'all';
 const subset=filter==='all'?ordered:ordered.filter(v=>v.status===filter);
 const requested=opts.eventWindow;delete opts.eventWindow;
 if(requested&&requested.signal===opts.intervalSignal){
   const found=subset.find(r=>r.signal===requested.signal&&r.case===requested.case&&requested.time>=(r.start??r.end)&&requested.time<=r.end);
   if(found&&frameAt(found.case,requested.time)===requested.seq){
     opts.intervalIndex=found.i;opts.cursorFor=found.i;opts.cursorMs=requested.time
   }
 }
 const target=subset.find(v=>v.i===opts.intervalIndex&&(!opts.intervalSignal||v.signal===opts.intervalSignal))||
    subset.find(v=>v.signal===opts.intervalSignal)||subset[0];
 if(!target)return sheet(note('Данных по интервалам нет.'));
 const q=target,signal=q.signal;
 opts.intervalSignal=signal;opts.intervalIndex=q.i;
 const times=subset.filter(x=>x.signal===signal).sort((a,b)=>a.case.localeCompare(b.case)||a.end-b.end);
 const label=p=>p.case+' · '+(p.start==null?'':num(p.start)+'–')+num(p.end)+' мс';
 const select=combo('timeClass',display.filter(([k])=>k==='all'||counts.has(k)).map(([k,s])=>[k,s+' · '+(counts.get(k)||all.length)]),filter,'Наблюдения')+
  combo('timeSignal',uniq(subset.map(a=>a.signal)).sort().map(k=>[k,k+(names[k]?.title?' · '+names[k].title:'')]),signal,'Команда')+
  combo('sample',times.map(x=>[x.i,label(x)]),q.i,'Опыт и диапазон');
 setbar(menu+select+cadButton('Контрольные точки и входные события','boundDetail',q.i,'state')+
   (existsTab('trace')?cadButton('Весь опыт · '+q.case,'atTime',timeAnchor(q.case,q.signal,q.start??q.end,q.end),'trace'):'')+crossLinks(signal));
 const begin=q.start??q.end,end=q.end,one=begin===end,span=end-begin;
 const x0=294,x1=1140,at=t=>one?(x0+x1)/2:x0+(x1-x0)*(t-begin)/span;
 const inputs=(q.inputs||[]).filter(x=>begin<=x.t&&x.t<=end);
 const inGroups=by(inputs,'input');
 const marks=uniq([begin,...inputs.map(v=>v.t),...q.changes.map(x=>x[0]),end]).filter(t=>t>=begin&&t<=end).sort((a,b)=>a-b);
 const lanes=[{label:q.signal,initial:q.seen[0],changes:q.changes,output:true},
   ...inGroups.map(([k,a])=>({label:k,initial:null,changes:a.map(v=>[v.t,v.level])}))];
 const y0=206,step=88,last=y0+(lanes.length-1)*step,h=last+142,width=1288;
 const current=(opts.cursorFor===q.i&&opts.cursorMs!=null)?opts.cursorMs:(q.changes[0]?.[0]??end);
 const t=Math.min(end,Math.max(begin,current)),bad=['miss','other_failure'].includes(q.status);
 const name=names[signal]?.title||fn[signal]?.title;
 let s=txt(28,31,signal,'zone','start')+txt(28,56,clipped(name||q.case,72),'title','start')+
    txt(width-28,31,q.case,'tech','end')+txt(width-28,56,boundLabels[q.status]||q.status,bad?'r':q.status==='intermediate'?'warn':'caption','end')+
    ln(28,74,width-28,74,'thin');
 if(q.low!=null&&q.high!=null){
    const x=at(q.low),dx=at(q.high)-x;
    s+=rect(x-(dx<3?1.5:0),112,Math.max(dx,3),last-63,'cadWindow',0)+
     txt(28,98,'Окно по точкам','caption','start')+txt(28,120,fitInterval([q.low,q.high]),'tech cadBlue','start')+
     txt(28,141,'Шаг 1 мс','caption','start')
 }else s+=txt(28,103,'Контроль','caption','start')+txt(28,128,one?'Одна точка':'Уровень '+q.levels.join(' → '),'tech','start');
 s+=txt(x0-52,100,'мс','caption','end')+txt(x1+90,100,'Уровень','caption');
 const ticks=one?[begin]:Array.from({length:Math.min(6,span+1)},(_,i)=>begin+Math.round(span*i/Math.min(5,span)));
 for(const v of ticks){
   s+=txt(at(v),100,num(v),'small')+ln(at(v),110,at(v),last+40,'thin')
 }
 const p0=one?[end]:[begin,end];
 p0.forEach((v,i)=>{
   const ok=q.seen[i]===q.levels[i];
   s+=group('cadMoment',rect(at(v)-43,118,86,25,ok?'cadTestPass':'cadTestFail',0)+
      txt(at(v),135,'Нужно '+q.levels[i],ok?'tech g':'tech r'),v,'Получено '+(q.seen[i]??'?')+' · '+num(v)+' мс')
 });
 lanes.forEach((lane,j)=>{
   const y=y0+j*step,sy=v=>y+(v? -19:19);
   lane.y=y;lane.changes=lane.changes.filter(c=>c[0]>=begin&&c[0]<=end).slice().sort((a,b)=>a[0]-b[0]);
   s+=schemaInk.figure(schemaInk.signal(lane.label),44,y+2,1.16,j?'var(--ink)':'var(--accent)')+
     txt(78,y-4,clipped(lane.label,23),'tech','start')+txt(78,y+18,j?'Вход':'Выход',j?'caption cadViolet':'caption cadBlue','start');
   s+=txt(x0-17,y-14,'1','small')+txt(x0-17,y+23,'0','small')+
      ln(x0,sy(1),x1,sy(1),'thin')+ln(x0,sy(0),x1,sy(0),'thin');
   let before=lane.initial,prev=begin;
   const colour=j?'intervalIn':bad?'intervalFail':'intervalOut';
   for(const [ts,level] of lane.changes){
     if(before!=null){
       s+=ln(at(prev),sy(before),at(ts),sy(before),colour);
       if(before!==level)s+=ln(at(ts),sy(before),at(ts),sy(level),colour)
     }
     prev=ts;before=level
   }
   if(before!=null&&end>prev)s+=ln(at(prev),sy(before),at(end),sy(before),colour);
   if(!lane.output&&lane.changes.length&&at(lane.changes[0][0])-x0>145)s+=txt((x0+at(lane.changes[0][0]))/2,y+4,'Нет уровня','caption');
   const samples=[...lane.changes];
   if(lane.output)p0.forEach((t,k)=>{if(q.seen[k]!=null&&!samples.some(([u,v])=>u===t&&v===q.seen[k]))samples.push([t,q.seen[k]])});
   for(const [ts,v] of samples)s+=group('cadMoment',rect(at(ts)-6,sy(v)-6,12,12,colour+' observed',1),ts,lane.label+' = '+v+' · '+num(ts)+' мс');
   s+='<text id="cadLevel'+j+'" x="'+(x1+89)+'" y="'+(y+7)+'" text-anchor="middle" class="tech"></text>'
 });
 s+='<g id="cadPointer" pointer-events="none">'+ln(0,151,0,last+42,'intervalPointer')+
   rect(-53,last+43,106,26,'cadTimeTag',1)+'<text x="0" y="'+(last+61)+'" class="tech" text-anchor="middle" id="cadTimeLabel"></text></g>';
 s+=ln(28,last+86,width-28,last+86,'thin');
 const seen=q.changes.map(([t,v])=>num(t)+' мс → '+v);
 const fact=q.instant!=null?'Переход   '+num(q.instant)+' мс':seen.length?seen.slice(0,3).join('      '):one?'Зафиксирован уровень '+(q.seen[0]??'?'):'Изменений выхода нет';
 s+=txt(28,last+116,fact,'tech','start');
 const reserve=q.late_ms==null?null:'До верхней границы   '+num(q.late_ms)+' мс';
 const issue=q.status==='intermediate'&&q.changes.length===2?'Промежуточный уровень '+q.changes[0][1]+'     '+num(q.changes[1][0]-q.changes[0][0])+' мс':null;
 s+=txt(width-28,last+116,issue||reserve||'','tech '+(issue?'cadOrange':q.late_ms<0?'r':'cadBlue'),'end');
 draw(width,h,s,one?'Одна контрольная точка. Длительность неизвестна.':'Моменты отсчитаны от начала опыта. Границы заданы контрольными точками.');
 if(!one){
   $('zoom').insertAdjacentHTML('afterbegin','<div id="cadScrub">'+
    cadButton('Предыдущее событие','cadPrev','','prevEvent')+
    '<input id="cadClock" type="range" aria-label="Время опыта, мс" min="'+begin+'" max="'+end+'" step="1" value="'+t+'">'+
    cadButton('Следующее событие','cadNext','','nextEvent')+'</div>');
   $('cadClock').addEventListener('input',e=>setMoment(+e.target.value));
   $('canvas').addEventListener('click',e=>{
     if(suppress||e.target.closest('[data-a]'))return;
     const mat=$('field').getScreenCTM();if(!mat)return;
     const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(mat.inverse());
     if(p.x>=x0&&p.x<=x1&&p.y>=83&&p.y<=last+42)setMoment(Math.round(begin+(p.x-x0)*span/(x1-x0)))
   })
 }
 opts.clockPlot={at,begin,end,lanes,marks,index:q.i};
 setMoment(t);
 viewLegend([['selected','Выход'],['eventInput','Вход'],['incomplete','Курсор']])
}
function intervalAddress(){
 if(opts.intervalIndex==null)return '';
 return String(opts.intervalIndex)+(opts.cursorFor===opts.intervalIndex&&Number.isInteger(opts.cursorMs)?'~'+opts.cursorMs:'')
}
function setMoment(t){
 const g=opts.clockPlot;
 if(tab!=='schedule'||!g||!$('cadPointer')||g.index!==opts.intervalIndex)return;
 const v=Math.min(g.end,Math.max(g.begin,t));
 opts.cursorFor=g.index;opts.cursorMs=v;
 const address='#schedule/diagram/'+intervalAddress();
 if(location.hash!==address&&sel.schedule==='diagram')try{history.replaceState(null,'',address)}catch{}
 if($('cadClock'))$('cadClock').value=v;
 $('cadPointer').setAttribute('transform','translate('+g.at(v)+' 0)');
 $('cadTimeLabel').textContent=num(v)+' мс';
 g.lanes.forEach(({initial,changes},j)=>{
   const node=$('cadLevel'+j);let level=initial;
   for(const [time,next]of changes)if(time<=v)level=next;
   node.textContent=level??'—';node.setAttribute('class',level==null?'caption':'tech '+(level?'g':''))
 });
 for(const b of $s('[data-a=cadPrev],[data-a=cadNext]'))b.disabled=b.dataset.a==='cadNext'?v>=g.end:v<=g.begin
}
function stepMoment(direction){
 const g=opts.clockPlot;
 if(!g||tab!=='schedule')return;
 setMoment(direction>0?g.marks.find(t=>t>opts.cursorMs)??g.end:g.marks.findLast(t=>t<opts.cursorMs)??g.begin)
}
