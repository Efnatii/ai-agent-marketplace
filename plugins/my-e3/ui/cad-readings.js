/* Small, data-bound marks for the same values as the calculation tables.
   A duration, its permissible bounds and missing observations are distinct. */
const readings=(()=>{
 const {icon}=cadMarks;
 const attributes=s=>' role="img" aria-label="'+esc(s)+'" title="'+esc(s)+'"';
 const finite=Number.isFinite;
 const n=(v,p=3)=>finite(v)?num(v,p):'—';
 const emp=label=>'<span class="noReading"'+attributes(label)+'>—</span>';
 // A row mark names the verification domain. It never identifies a physical instance.
 const audit={
   CLAIMS:'formula',LOCAL:'table',CHECKPOINTS:'crosshair',PATHS:'rail',PE_PATH:'protective',RETURNS:'coil',
   START_RIG:'trigger',START_BLOCK:'zero',MEMORY:'memory',FRESH_START:'reset',EPO_PATH:'missingPath',
   EPO_RIG:'button',POSITION:'feedback',TIE_GUARD:'pole',ATS_COMMAND:'switch',RETURN_DYN:'order',
   DRIVE_TIME:'motor',DUAL_IN:'inputPair',SENSING:'monitor',PROTECTION:'breaker',COORD:'order',
   DIFF_SCOPE:'rcd_sensor',INSULATION:'resistance',SUPPLY_RANGE:'volt',BACKUP_ENERGY:'storage',
   AGM_ENERGY:'storedPower',CHARGE:'dc',PHASE_SEARCH:'phases',LOAD_BANK:'watt',NO_TERMINALS:'terminal',
   NO_EXTRAS:'stack',CLIMATE_BOUND:'bounds',FIRE_SCOPE:'alarm',CHANNEL_BREAK:'missingPath',
   COM_PORTS:'link',UPS_PATH:'acdc',ESSENTIAL:'source',SPZ:'alarm',LIGHTING:'lamp'
 };
 const domains={
   contract_results:'proof',interface_roles:'signal',circuits:'rail',timer_port_events:'trigger',
   operating_limits:'bounds',measurement_quality:'monitor',withdrawal_pairs:'inputPair',adjacent_protections:'breaker',
   voltage_limits:'volt',sized_electrical:'phases',short_limit:'amp',timer_choices:'timer',timer_inputs:'in',
   timer_sets:'timer',timing_couplings:'width',failure_cases:'alarm',input_demand:'pole',load_envelope:'watt',
   instrument_channels:'monitor',external:'ext',resources:'panel',proof:'sheet',command_limits:'width'
 };
 function domain(id,h,title){
   const k=Object.hasOwn(audit,id)?audit[id]:Object.hasOwn(domains,id)?domains[id]:null;
   return k?signed(k,h,title):h
 }
 function condition(q){
   const marks={instant:['crosshair','В момент проверки'],steady:['one','После установления'],event:['trigger','Событие'],transition:['mixed','Переход']};
   return Object.hasOwn(marks,q.mode)?signed(marks[q.mode][0],mono(q.id),marks[q.mode][1]):mono(q.id)
 }
 function signed(k,h,label=''){
   const sign=icon(k);if(!sign)return h;
   return '<span class="namedMark"'+(label?' title="'+esc(label)+'"':'')+'>'+sign+'<span>'+h+'</span></span>'
 }
 function role(v){
   // In bench recordings these keys denote measured positions or sections.
   // Display the physical role and keep the observed state on the trace itself.
   const bench={Qa:'breaker',Qb:'breaker',Qc:'breaker',Qout:'breaker',K:'contactor',A:'ac',B:'ac',Main:'contactor',Reserve:'contactor',
      STILL_LIVE:'alarm',PAR:'interlock',CROSS:'alarm',LOAD:'monitor','@SET':'trigger'};
   if(Object.hasOwn(bench,v)&&!Object.hasOwn(names||{},v))return bench[v];
   return schemaInk.signal(v)
 }
 const signal=(v,h=mono(v))=>signed(role(v),h,names?.[v]?.title||v);
 const signals=list=>list.map(k=>signal(k)).join(' ');
 const lane=(id,x,y)=>schemaInk.figure(role(id),x,y,.68,'var(--accent)')||schemaInk.figure('signal',x,y,.68,'var(--accent)');
 const apparatus=(v,h=mono(v))=>signed(devices?.[v]?.kind||schemaInk.duty(v),h,devices?.[v]?.label||v);
 function supply(v,h=mono(v)){
   const q=D.supply_map?.[v]?.domain||names?.[v]?.domain;
   const type=schemaInk.domain(q);
   return signed(type==='signal'?'bus':type,h,q||v)
 }
 function timeMode(k){
   return {ton:'onDelay',tof:'offDelay',hold:'pulse',latch:'memory',pulse:'pulse',edge:'trigger',qualify:'memory'}[k]||'timer'
 }
 function resource(x){
   const k={drive:'motor',selector:'selector',time_unit:'timer',watchdog:'timer',button:'button',case:'panel',shunt:'release',
     buffer_bank:'charge',reserve_source:'dcBackup',reserve_regulator:'regulated',fast:'contactor',cut:'pole',ac_contact:'ac'};
   return signed(k[x.category]||'model',mono(x.id),x.title)
 }
 function bits(list){
   return '<span class="binaryStrip">'+list.map(q=>'<span class="stateBit '+(q==null?'unknown':q?'set':'resetBit')+'">'+(q==null?'?':Number(q))+'</span>').join(' ')+'</span>'
 }
 function proof(pos,checks){
   const q=checks[pos],where=q?[q.case,q.t==null?null:n(q.t)+' мс',q.check].filter(Boolean).join(' · '):'Нет наблюдения';
   return '<span class="stateBit '+(q?'found':'unknown')+'"'+attributes('Уровень '+pos+' · '+where)+'>'+esc(pos)+'</span>'
 }
 const reasons={local:'trial',basis:'edits',failed:'fail',no_direct_check:'gap',single_state:'mixed',no_edge:'trigger',interface:'link',
   state_cell:'memory',timing:'width',timer_mode:'timer',delivery:'in',external:'ext',logical_only:'formula',physical_path:'missingPath',terminals_unknown:'terminal',input_capacity:'open',findings:'flags',evidence:'sheet'};
 const short={local:'Локально',basis:'Основание',failed:'Расхождение',no_direct_check:'Нет опыта',single_state:'Один уровень',no_edge:'Нет фронта',interface:'Стык',
   state_cell:'Память',timing:'Выдержка',timer_mode:'Режим реле',delivery:'Нет команды',external:'Внешняя связь',logical_only:'Формула',physical_path:'Питание',terminals_unknown:'Группы',input_capacity:'Входы',findings:'Замечания',evidence:'Условия'};
 function issues(items,ok=false){
   const list=items.map(k=>{
     const tip=problemLabels[k]||k;
     if(!Object.hasOwn(reasons,k))return str(tip);
     const sev=k==='failed'?'inkBad':['logical_only','local'].includes(k)?'inkSoft':'inkAsk';
     return '<span class="cadReason '+sev+'"'+attributes(tip)+'>'+icon(reasons[k])+esc(short[k])+'</span>'
   });
   if(ok)list.unshift('<span class="cadReason inkOk"'+attributes('Проверено в модели')+'>'+icon('check')+'Проверено</span>');
   return list.length?'<span class="reasonStrip">'+list.join('')+'</span>':sub('—')
 }
 function meter(tip,body,kind=''){
   return '<span class="readMeter '+kind+'"'+attributes(tip)+'><svg aria-hidden="true" width="96" height="19" viewBox="0 0 96 19">'+body+'</svg></span>'
 }
 function line(a,b,y=10,h=3,ink='currentColor'){
   return '<rect x="'+a+'" y="'+(y-h/2)+'" height="'+h+'" width="'+Math.max(.4,b-a)+'" fill="'+ink+'"/>'
 }
 const pin=(x,ink='var(--muted)')=>line(x-.7,x+.7,9.5,16,ink);
 function span(lo,hi,actual,end=actual,unit='мс',graded=true,scale=null){
   const edges=[lo,hi].filter(finite),seen=[actual,end].filter(finite),all=[...edges,...seen];
   if(!all.length)return emp('Нет границ и наблюдений');
   let min=scale?.[0]??Math.min(...all),max=scale?.[1]??Math.max(...all);
   if(min===max){min-=1;max+=1}
   const at=v=>8+80*(v-min)/(max-min),first=finite(lo)?at(lo):3,last=finite(hi)?at(hi):93;
   const miss=seen.some(v=>finite(lo)&&v<lo||finite(hi)&&v>hi);
   const fact=seen.length===0?'нет наблюдений':n(seen[0],5)+(seen.length===2&&seen[0]!==seen[1]?'…'+n(seen[1],5):'')+' '+unit;
   const tip=(edges.length?'Границы '+n(lo,5)+' … '+n(hi,5)+' '+unit+' · ':'')+'Факт '+fact;
   let b=line(2,94,9.5,1.5,'var(--guide)');
   if(edges.length)b+=line(first,last,9.5,9,'var(--soft)')+edges.map(x=>pin(at(x))).join('');
   if(seen.length){
     const a=at(Math.min(...seen)),z=at(Math.max(...seen));
     if(z>a)b+=line(a,z,9.5,3);
     b+=[...new Set(seen)].map(v=>'<circle cx="'+at(v)+'" cy="9.5" r="3.6" fill="currentColor"/>').join('')
   }
   return meter(tip,b,!seen.length?'inkAsk':!edges.length||!graded?'inkSoft':miss?'inkBad':'inkOk')
 }
 // A common origin and threshold. Overflow is explicit and never a second scale.
 function ratio(v,bound,unit,direction='max',style=''){
   if(!finite(v)||!finite(bound)||bound<=0||v<0)return emp(!finite(v)?'Нет измерения':'Нет сопоставимого предела');
   const f=v/bound,end=Math.min(91,4+70*f),on=direction==='min'?v>=bound:direction==='strict'?v>bound:v<=bound;
   const text=n(v,5)+' '+unit+' · '+({max:'не более ',min:'не менее ',strict:'строго больше '})[direction]+n(bound,5)+' '+unit+' · '+n(f*100,2)+' %';
   return meter(text,line(4,92,9.5,2,'var(--guide)')+(v?line(4,end,9.5,6):'')+pin(74)+(f>1.24?'<path d="M90 4L96 9.5L90 15" fill="currentColor"/>':''),style||(on?'inkOk':'inkBad'))
 }
 function load(v,max){
   if(!finite(v)||!finite(max)||max<=0||v<0)return val(v);
   const ratio=v/max;
   const tone=v>max?'inkBad':v>.95*max?'inkAsk':v?'inkSoft':'';
   return '<span class="ampCell '+tone+'" title="'+esc(n(v,5)+' А из '+n(max,4)+' А · '+n(ratio*100,2)+' %')+'"><b>'+num(v)+'</b><svg width="60" height="7" viewBox="0 0 60 7" aria-hidden="true">'+
      line(0,60,3.5,1,'var(--guide)')+(ratio?line(0,Math.min(60,ratio*49),3.5,3):'')+line(48.4,49.6,3.5,7,'var(--muted)')+
      (ratio>1.22?'<path d="M56 0L60 3.5L56 7" fill="currentColor"/>':'')+'</svg></span>'
 }
 // The two maxima can occur at different times. Give each its own bar and
 // one stable scale per supply, including when a text filter is active.
 function current(v,top,missing){
   if(!finite(v)||v<0)return emp('Нет значения тока');
   const label=n(v,3)+' мА',text=missing?label+' · учтены только известные значения':label;
   const w=top>0?60*v/top:0;
   const track=line(0,60,3.5,1,'var(--guide)')+(w?line(0,w,3.5,3):'');
   return '<span class="ampCell '+(missing?'inkAsk':'inkSoft')+'"'+attributes(text)+
     '><b>'+(missing?'? ':'')+n(v,3)+'</b><svg width="60" height="7" viewBox="0 0 60 7" aria-hidden="true">'+track+'</svg></span>'
 }
 function channels(v){
   if(!Array.isArray(v)||v.length!==4)return '';
   const top=Math.max(...v,1);
   return meter(['00','01','10','11'].map((s,i)=>s+' · '+num(v[i])).join('  '),
    v.map((count,i)=>line(i*23+4,i*23+20,16-count/top*6,Math.max(1,count/top*12),count?'var(--blue)':'var(--snap)')).join(''))
 }
 function pulseTrain(seq,threshold){
   if(!Array.isArray(seq)||!seq.length||!seq.every(x=>finite(x)&&x>=0)||!finite(threshold))return emp('Нет импульса');
   const scale=(84-6*(seq.length-1))/Math.max(1,threshold,seq.reduce((s,v)=>s+v,0));
   if(scale<=0)return emp('Слишком много импульсов для миниатюры');
   let x=4;
   const d=seq.map(t=>{const x0=x,x1=x+t*scale;x=x1+6;return 'M'+(x0-3)+' 15H'+x0+'V4H'+x1+'V15h3'}).join('');
   return meter('Импульсы '+seq.map(v=>num(v)).join(' и ')+' мс. Интервалы между ними показаны условно.',
      '<path d="'+d+'" stroke="currentColor" stroke-width="1.7" fill="none"/>',Math.max(...seq)>threshold?'inkOk':'inkBad')
 }
 function agm(t){
   const need=t.current,limits=[t.discharge_15,t.discharge_30];
   const max=Math.max(need||0,...limits.filter(finite),1);
   return '<div class="batteryPlot">'+[15,30].map((m,i)=>{
     const z=limits[i],available=finite(z)&&z>=0&&finite(need)&&need>=0;
     const tip=m+' мин · '+n(z)+' А. Расчётный ток '+n(need)+' А.';
     return '<div class="batRow"'+attributes(tip)+'><span>'+icon('storedPower')+m+' мин</span>'+
      (available?'<svg viewBox="0 0 440 26" aria-hidden="true">'+line(4,436,13,2,'var(--guide)')+(z?line(4,4+428*z/max,13,9,need>z?'var(--danger)':'var(--blue)'):'')+line(3+428*need/max,5+428*need/max,13,25,'var(--ink)')+'</svg>':emp('Нет тока'))+
      '<b>'+n(z,2)+' А</b></div>'
   }).join('')+'<div class="batRef">'+icon('amp')+'Расчётный ток <b>'+n(need,2)+' А</b></div></div>'
 }
 function moduleLabel(id){
   const q=M.modules?.find(t=>t.id===id);
   return signed(cadMarks.choice('focusModule',id),mono(id),q?.title||id)
 }
 function byTag(tag){
   const duty=Object.values(DUTY||{}).find(t=>t.tag===tag);
   return duty?signed(schemaInk.duty(duty.id),mono(tag),duty.title):mono(tag)
 }
 function count(v,outOf){
   if(!finite(v)||!finite(outOf)||!outOf||v<0||v>outOf)return val(v);
   return '<span class="ampCell '+(v===outOf?'inkOk':'inkSoft')+'"'+attributes(num(v)+' из '+num(outOf))+'><b>'+num(v)+'</b>'+
     '<svg aria-hidden="true" width="60" height="7" viewBox="0 0 60 7">'+line(0,60,3.5,1,'var(--guide)')+(v?line(0,60*v/outOf,3.5,3):'')+'</svg></span>'
 }
 function headroom(v,maximum,precision=2){
   if(!finite(v)||!finite(maximum)||maximum<0)return emp('Нет расчёта запаса');
   const x=30+29*v/Math.max(maximum,Math.abs(v),.001),bar=v?line(Math.min(x,30),Math.max(x,30),3.5,4):'';
   return '<span class="ampCell '+(v<0?'inkBad':v===0?'inkAsk':'inkSoft')+'"'+attributes('Запас '+n(v,5)+' А · середина 0 А · шкала ±'+n(maximum,5)+' А')+
    '><b>'+n(v,precision)+'</b><svg width="60" height="7" viewBox="0 0 60 7" aria-hidden="true">'+line(0,60,3.5,1,'var(--guide)')+bar+line(29.4,30.6,3.5,7,'var(--muted)')+'</svg></span>'
 }
 const maxAbs=numbers=>numbers.reduce((m,v)=>finite(v)?Math.max(m,Math.abs(v)):m,0);
 return {signal,signals,lane,apparatus,supply,resource,proof,issues,timeMode,signed,bits,span,ratio,load,channels,pulseTrain,agm,moduleLabel,byTag,count,headroom,maxAbs,current,domain,condition}
})();
