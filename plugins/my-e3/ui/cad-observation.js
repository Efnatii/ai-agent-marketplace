/* A level restricts the available observations of ONE signal. It is not a
   stimulus, global reset or inverse command. Frame IDs encode states, not
   unique events. The occurrence retains the case, timestamp and order. */
const cadObservation=(()=>{
 let cache;
 const own=(o,k)=>o&&Object.hasOwn(o,k)?o[k]:undefined;
 const val=x=>x==null?'?':String(x);
 function source(){
   if(cache?.frames===D.frames&&cache?.model===M)return cache;
   const bySeq=new Map(),index=new Map(),names=new Map(),runs=new Map();
   D.frame_signals.forEach((s,i)=>names.set(s,i));
   D.frames.forEach((f,i)=>{
     bySeq.set(f.seq,f);index.set(f.seq,i);
     if(!runs.has(f.scenario))runs.set(f.scenario,[]);
     runs.get(f.scenario).push(f)
   });
   for(const [id,rec]of Object.entries(M.sample_index||{})){
     const list=[];
     rec.steps.forEach(([at,n],pos)=>{
       const f=bySeq.get(n);
       if(f)list.push({...f,t:at,scenario:id,pos})
     });
     if(list.length)runs.set(id,list)
   }
   cache={frames:D.frames,model:M,bySeq,index,names,runs};return cache
 }
 const bit=(f,s)=>outputValue(f,source().names.get(s)??-1);
 function tracePoint(signal,seq,slug){
   const [key,id,num,...rest]=String(slug).split('~');
   if(key!=='run'||rest.length||!/^\d+$/.test(num))return null;
   const q=own(M.sample_index,id)?.steps?.[+num];
   return q&&q[1]===seq?{id:seq,caseID:id,signal,group:'run',at:q[0],index:+num,slug}:null
 }
 function run(frame){
   return source().runs.get(frame.scenario)||[]
 }
 function point(q){
   const cur=source().bySeq.get(opts.seq)||D.frames[0],a=opts.occurrence;
   return a&&a.id===cur.seq&&a.signal===q.signal?{...cur,t:a.at,scenario:a.caseID,...(a.group==='run'?{pos:a.index}:{})}:cur
 }
 function related(q){
   const v=own(D.logic,q.signal)||{},terms=own(M.frame_terms,q.signal)||{};
   const target=v.target||rowsByKey[q.signal]?.target;
   const drive=(D.drive_models||[]).find(d=>d.duty===target&&[d.commands?.open,d.commands?.close].includes(q.signal));
   const close=drive?.commands?.close===q.signal;
   const other=drive?.commands?.[close?'open':'close'];
   const feedback=drive?(D.instrument_channels||[]).filter(a=>a.duty===target&&['closed','open','tripped'].includes(a.role)):[];
   const unique=k=>{const ids=uniq(feedback.filter(x=>x.role===k).map(x=>x.signal));return ids.length===1?ids[0]:null};
   const on=unique('closed'),off=unique('open'),trip=unique('tripped');
   const monitored=feedback.length?new Set(feedback.map(x=>x.signal)):null;
   const deps=uniq([...(rowsByKey[q.signal]?.inputs||[]),...Object.values(terms).flatMap(k=>k.ids)]);
   const predicate=deps.filter(k=>monitored&&own(D.logic,k)?.role==='monitor'&&
      own(M.frame_terms,k)?.expr?.ids?.length&&M.frame_terms[k].expr.ids.every(v=>monitored.has(v)));
   return {id:q.signal,command:!!drive||['command','trip'].includes(v.role),logic:v,other,feedback,on,off,trip,close,terms,
     supply:q.supply_unassigned?null:q.supply,inputs:deps,predicate}
 }
 function read(frame,rel){
   const level=bit(frame,rel.id),i=source().index.get(frame.seq);
   const term=k=>{const v=rel.terms[k]?.levels?.[i];return v==='1'?1:v==='0'?0:null};
   const request=term('expr'),permit=term('required'),reset=term('reset');
   const supply=bit(frame,rel.supply),opposite=bit(frame,rel.other);
   const on=bit(frame,rel.on),off=bit(frame,rel.off),trip=bit(frame,rel.trip);
   const contradictory=on===1&&off===1;
   const closed=on===1&&off===0&&(!rel.trip||trip===0),opened=off===1&&on===0;
   const completed=!!rel.other&&(rel.close?closed:opened);
   const feedback=contradictory?'Несогласованное положение':trip===1?'Сработала защита':
      closed?'Включён':opened?'Отключён':rel.feedback.length?'Положение не подтверждено':'';
   const reason=level==null?'Нет отсчёта':level===1?(opposite===1?'Обе команды':rel.command?'Команда подана':'Активен'):
       opposite===1?'Встречная команда':supply===0?'Нет питания':completed?'Команда снята':
       reset===1?'Сброс':permit===0?'Нет допуска':request===0?'Нет запроса':
       request===1&&['hold','pulse','edge','ton','latch','qualify','tof'].includes(rel.logic.behavior)?'Ожидание или выдержка':
       rel.command?'Нет команды':'Неактивен';
   return {level,supply,opposite,on,off,trip,completed,request,permit,reset,feedback,reason}
 }
 function matches(filter,v){
   if(filter==='*')return true;
   if(filter==='0'||filter==='1')return v.level===Number(filter);
   if(filter==='opposite')return v.opposite===1;
   if(filter==='idle')return v.level===0&&v.opposite===0;
   if(filter==='both')return v.level===1&&v.opposite===1;
   if(filter==='done')return v.level===0&&v.completed;
   if(filter==='unpowered')return v.supply===0;
   if(filter==='blocked')return v.permit===0||v.reset===1;
   if(filter==='waiting')return v.level===0&&v.request===1&&v.supply!==0&&v.permit!==0&&v.reset!==1;
   return false
 }
 const equal=(a,b)=>a.seq===b.seq&&a.t===b.t&&a.scenario===b.scenario&&(a.pos==null||b.pos==null||a.pos===b.pos);
 const before=(a,b)=>a.t<b.t||a.t===b.t&&(a.pos??a.seq)<(b.pos??b.seq);
 function around(frame,rel,filter){
   const rows=run(frame).filter(f=>matches(filter,read(f,rel)));
   return {rows,previous:rows.findLast(f=>!equal(f,frame)&&before(f,frame)),next:rows.find(f=>!equal(f,frame)&&before(frame,f))}
 }
 function label(f){return '#'+f.seq+' · '+num(f.t)+' мс'}
 const key=f=>f.pos==null?String(f.seq):'r'+f.pos;
 const filterFor=q=>opts.observation?.signal===q.signal?opts.observation.filter:'*';
 function controls(q,frame){
   const rel=related(q),cur=read(frame,rel),filter=filterFor(q),runState=point(q);
   const {rows,previous,next}=around(runState,rel,filter);
   const filters=[['*','Все состояния'],['0',rel.command?'Нет команды':'Уровень 0'],['1',rel.command?'Команда подана':'Уровень 1']];
   if(rel.other)filters.push(['opposite','Встречная команда'],['idle','Обе сняты'],['both','Обе активны'],['done','Выполнено, команда снята']);
   if(source().names.has(rel.supply))filters.push(['unpowered','Нет питания']);
   if(rel.terms.required||rel.terms.reset)filters.push(['blocked','Запрет или сброс']);
   if(rel.terms.expr)filters.push(['waiting','Запрос без выхода']);
   const keyMenu=combo('level',filters.map(([k,t])=>[k,q.signal+' · '+t]),filter,'Фильтр · '+q.signal);
   const nearby=(f,dir)=>f?cadButton((dir<0?'До · ':'После · ')+label(f),'obsStep',String(dir),dir<0?'prevEvent':'nextEvent'):'';
   const options=rows.map(f=>[key(f),label(f)]);
   const match=rows.find(f=>equal(f,runState));
   if(!match)options.unshift(['here',label(frame)+(rows.length?' · здесь':' · нет совпадений')]);
   const choose=combo('seq',options,match?key(match):'here','Кадр в опыте · '+frame.scenario);
   const cases=combo('traceCase',Array.from(source().runs.keys(),v=>[v,v]),frame.scenario,'Сменить опыт');
   const info=[cur.feedback,cur.reason].filter(Boolean).join(' · ');
   const menu='<button type="button" class="signalStatus" '+a('obsExplain',q.signal)+' title="'+esc('Почему · '+q.signal)+'" data-observed="'+esc(val(cur.level))+'">'+esc(info)+'</button>';
   const peer=rel.other&&circuit[rel.other]?cadButton('Сравнить · '+rel.other,'obsPeer',rel.other,'link'):'';
   const back=filter!=='*'?cadButton('Вернуться к исходному кадру','obsReset','','prevEvent'):'';
   const warning=filter!=='*'&&!rows.length?'<span class="noLevel" role="status">Нет в этом опыте</span>':'';
   return keyMenu+nearby(previous,-1)+choose+nearby(next,1)+back+warning+menu+peer+cases
 }
 function move(q,f){
   if(!f)return;
   opts.seq=f.seq;
   const a=f.pos==null?null:tracePoint(q.signal,f.seq,'run~'+f.scenario+'~'+f.pos);
   if(a)opts.occurrence=a;else delete opts.occurrence
 }
 function restore(){
   const o=opts.observation;
   if(o?.signal===opts.signal&&o.saved){opts.seq=o.saved.seq;opts.occurrence=o.saved.occurrence}
   delete opts.observation
 }
 function choose(k,v){
   const q=circuit[opts.signal];if(!q)return false;
   if(k==='level'){
     if(v==='*')restore();
     else opts.observation={signal:q.signal,filter:v,saved:opts.observation?.signal===q.signal?opts.observation.saved:{seq:opts.seq,occurrence:opts.occurrence}}
   }else if(k==='seq'){
     if(v!=='here')move(q,run(point(q)).find(f=>key(f)===v))
   }else if(k==='traceCase'){
     const list=source().runs.get(v)||[],rel=related(q);
     const exact=list.find(f=>matches(filterFor(q),read(f,rel)));
     move(q,exact||list[0])
   }else return false;
   pg=0;hide();render();return true
 }
 function sameTime(original,signal){
   if(!original||original.id!==opts.seq)return;
   if(['moment','sample'].includes(original.group)){
     const k=D.sample_intervals?.[original.index]?.signal===signal?'sample':'moment';
     const item=sampleOccurrence(signal,opts.seq,k+'~'+original.index+'~'+original.at);
     if(item)return item
   }
   if(original.group==='run')return tracePoint(signal,original.id,original.slug)||undefined;
   // A saved memory action may share a frame with other cases. Keep its
   // source address and require re-validation against that original episode.
   const owner=original.owner||original.signal;
   return {...original,signal,owner,slug:'linked~'+owner+'~'+(original.base||original.slug),base:original.base||original.slug}
 }
 function explain(q){
   const rel=related(q),f=point(q),obs=read(f,rel);
   const b=opts.observation?.saved,prev=b&&b.seq!==f.seq?source().bySeq.get(b.seq):around(f,rel,'*').previous;
   const group=uniq([rel.supply,rel.other,...rel.predicate,...rel.feedback.map(z=>z.signal),...rel.inputs].filter(k=>source().names.has(k)));
   const rows=group.map(k=>[k,prev?bit(prev,k):null,bit(f,k)]);
   const lines=Object.entries(rel.terms).map(([k,term])=>{
     const title=({expr:'Запрос',reset:'Сброс',required:'Допуск',intent:'Цель'})[k];
     return tr([esc(title),mono(val(term.levels[source().index.get(f.seq)])),mono(word(rel.logic[k]))])
   });
   const from=prev?(b&&b.seq!==f.seq?b.occurrence?.caseID||prev.scenario:prev.scenario)+' #'+prev.seq:'До';
   const groupTable=table(['Условие',from,f.scenario+' #'+f.seq],rows.sort((a,b)=>Number(b[1]!==b[2])-Number(a[1]!==a[2])).map(([k,a,b])=>tr([readings.signal(k),mono(val(a)),a===b?mono(val(b)):pill(val(b),'info')],circuit[k]?'obsPeer':'function',k)));
   return side(q.signal+' · '+f.scenario,heading(label(f)+' · '+[obs.feedback,obs.reason].filter(Boolean).join(' · '),3)+
    format({'Выход':val(obs.level),'Источник':rel.supply,'Питание':val(obs.supply),'Встречная команда':rel.other?rel.other+' = '+val(obs.opposite):'—'})+
    (lines.length?div(table(['Роль','Кадр','Формула'],lines),'observedTerms'):'')+groupTable+note('Изменения даны для сохранённых состояний. Реакция аппарата подтверждается отдельно.'))
 }
 function embedded(signal){
   const entry=D.embedded?.find(t=>t.signal===signal);if(!entry)return;
   const terms=(D.inline_terms||[]).filter(t=>t.signal===signal);
   const parents=uniq([...(entry.parents||[]),...terms.map(t=>t.output)]);
   const via=parents.map(p=>tr([mono(p),esc(fn[p]?.title||names[p]?.title||''),mono(val(bit(point(circuit[opts.signal]),p)))],circuit[p]?'obsPeer':'showFn',p));
   return side(signal,heading('Встроенное условие',3)+mono(word(D.logic[signal]?.expr||''))+
     format({'В кадре':val(bit(point(circuit[opts.signal]),signal))})+table(['Потребитель','Назначение','Кадр'],via)+
     (terms.length?table(['Ветвь','Группы'],terms.map(t=>tr([mono(t.branch),t.contacts.map(c=>chip(c,'contact')).join(' ')]))):'')+chip('Функция','showFn',signal))
 }
 function step(dir){
   const q=circuit[opts.signal],a=around(point(q),related(q),filterFor(q));
   move(q,dir<0?a.previous:a.next);hide();render()
 }
 function coilDetail(id,frame){
   const c=coil[id];if(!c||!frame)return '';
   const x=bit(frame,c.driver),s=bit(frame,c.supply);
   const y=s===0?0:x==null||s==null?null:Number(Boolean(x)!==Boolean(c.invert));
   return format({'Сигнал':c.driver+' = '+val(x),'Действие':c.invert?'Обратное':'Прямое','Шина':c.supply+' = '+val(s),
      'Катушка в модели':y==null?'Нет данных':y?'Возбуждена':'Снята'})
 }
 return {source,tracePoint,related,read,point,around,controls,choose,step,restore,explain,sameTime,embedded,coilDetail,matches}
})();
