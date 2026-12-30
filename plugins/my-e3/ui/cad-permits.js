/* Show the recorded truth table and the actual configured port names.
   No dependency is inferred from the name of an input. */
const permitView=(()=>{
 const cells=()=>D.sized_dispatch_permit||D.dispatch_permit||[];
 function ports(){
   const records=(M.modules||[]).flatMap(m=>m.measures||[]).filter(m=>m.id==='BALANCER');
   const v=records.length===1?records[0].values||{}:{};
   const stop=D.sized_dispatch_check?.power?.start?.stop_ok||v.STOP_OK;
   return [[v.HEALTH,'Связь'],[stop,'Стоп',true],[v.SENSOR,'Запас'],[v.BLOCK,'Допуск I'],[v.BLOCK2,'Допуск II'],
     [v.PERMIT1,'Разрешение I'],[v.PERMIT2,'Разрешение II'],[v.CUT,'Общий запрет']]
 }
 function point(p,value,i){
   const [key,label,invert]=p;
   const known=typeof key==='string'&&Object.hasOwn(names,key);
   const text=known?names[key].title||key:label;
   const desc=known&&invert?'Стоп при '+key+' = 0':text;
   const mark=known?schemaInk.signal(key):i<5?'in':'out';
   const body='<span class="pKey">'+(cadMarks.icon(mark)||cadMarks.icon(i<5?'in':'out'))+
       '<b>'+esc(known?(invert?'¬':'')+key:label)+'</b>'+readings.bits([value])+'</span><span class="pName">'+esc(desc)+'</span>';
   return known?'<button '+a('function',key)+'title="'+esc(desc)+'">'+body+'</button>':'<div>'+body+'</div>'
 }
 function select(pos,focus=false){
   const record=cells()[pos],panel=$('permitPorts');if(!record||!panel)return;
   const picked=panel.parentElement.querySelector('tr[data-a="permitRow"][data-k="'+pos+'"]');
   if(!picked)return;
   const refresh=!focus&&opts.permitRow!==pos&&!$('detail').hidden?$('detail').querySelector('[data-permit-output]')?.dataset.permitOutput:null;
   opts.permitRow=pos;
   const old=panel.parentElement.querySelector('tr[data-a="permitRow"][aria-current]');
   if(old)old.removeAttribute('aria-current');
   picked.setAttribute('aria-current','true');
   const q=[record.comm,record.stop,record.headroom,record.first,record.second,...record.actual];
   const items=ports().map((v,i)=>point(v,q[i],i));
   panel.innerHTML='<div class="pInputs">'+items.slice(0,5).join('')+'</div><div class="pArrow">'+cadMarks.icon('right')+'</div><div class="pOutputs">'+items.slice(5).join('')+'</div>';
   if(refresh)profile('function',refresh);
   if(focus)requestAnimationFrame(()=>{
     if(picked.isConnected&&picked.hasAttribute('aria-current'))picked.scrollIntoView({block:'center',inline:'nearest'})
   });
 }
 // A truth-table row has no time stamp. Navigate only to a recorded
 // fault-free frame with the complete ordered input and output vector.
 function matchFrame(){
   const r=cells()[opts.permitRow];if(!r||r.actual?.length!==3)return;
   const slots=ports().map(([id])=>D.frame_signals?.indexOf(id)??-1);
   if(slots.includes(-1)||new Set(slots).size!==8)return;
   const v=[r.comm,r.stop,r.headroom,r.first,r.second,...r.actual];
   if(!v.every(b=>typeof b==='boolean'||b===0||b===1))return;
   v[1]=!v[1];
   return D.frames?.find(f=>Array.isArray(f.faults)&&!f.faults.length&&typeof f.flags==='string'&&
     slots.every((pos,i)=>f.flags.slice(2*pos,2*pos+2)===(v[i]?'01':'00')))
 }
 function pathButton(id){
   const f=matchFrame();
   const body=f?btn('Цепь · кадр '+f.seq,'permitPath',id,'','Совпали пять входов и три выхода · '+f.scenario+' · '+num(f.t)+' мс')+
     ' '+sub('5 входов и 3 выхода совпали'):sub('Нет кадра без отказов с теми же пятью входами и тремя выходами.');
   return '<span data-permit-output="'+esc(id)+'">'+body+'</span>'
 }
 function follow(id){
   const f=matchFrame();if(!f||!circuit[id])return;
   opts.pathLink={signal:id,seq:f.seq,branch:'ALL'};
   return jump('control','ALL')
 }
 function render(){
   const rows=cells(),first=rows.findIndex(r=>r.passed===false);
   const fallback=rows.findIndex(r=>r.actual[0]!==r.actual[1]);
   const pos=rows[opts.permitRow]?opts.permitRow:first>=0?first:Math.max(fallback,0);
   const column=ports().slice(0,5).map(p=>p[1]);
   sheet(heading('Разрешение заряда · две группы')+'<div id="permitPorts" aria-live="polite"></div>'+
      table(column.concat(['Ожидается','Результат','Тест']),rows.map((r,i)=>tr(
       [r.comm,r.stop,r.headroom,r.first,r.second].map(v=>readings.bits([v])).concat([
         readings.bits(r.expected),readings.bits(r.actual),test(r.passed)]),'permitRow',i)),'scroll'),
      'Строка меняет значения сверху. Выберите сигнал, чтобы открыть его условие. Проверена логика в модели.');
   if(rows.length)select(pos,true)
 }
 return {render,select,pathButton,follow}
})();
