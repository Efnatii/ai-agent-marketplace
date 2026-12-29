// Read-only projection. A graphical reference never assigns hardware to a build.
const Devices=(()=>{
 const base=JSON.parse($('#equipment').content.textContent);
 const labelBy={lighting:'Светильник',indicator:'Сигнальная лампа',terminal:'Вход',receiver:'Вход приёмника',sensor:'Пороговый датчик',resistive:'Нагрузка',timer:'Выдержка',source:'Источник'};
 const names={logic_input:'Внешний сигнал',dc:'Шина постоянного тока',one_hot:'Одно положение',hysteresis:'Гистерезис',ideal_contact:'Идеальный контакт',dc_load:'Активное сопротивление',time_window:'Временнáя функция'};
 const symbol=(k,u)=>k==='selector'&&u?.signals.length>2?'rotary':({lighting:'lamp',indicator:'lamp',timer:'window'})[k]||k;
 const caption=u=>labelBy[u.kind]||UGO.title(u.kind);
 const key=u=>u.kind+'.'+(u.signal||u.output||u.ref);
 const match=s=>base.find(b=>key(b)===s);
 const load=n=>base.find(u=>u.model==='dc_load'&&u.output===n);
 const source=base.find(u=>u.kind==='source');
 const inputs=base.filter(u=>u.signal||u.signals);
 const outputs=base.filter(u=>u.model==='dc_load');
 const timers=base.filter(u=>u.kind==='timer');
 const currents=()=>d.dc?.readings?.[row]||{};
 const switches=u=>typeof u.signal==='string'?[u.signal]:u.signals||[];
 const reqButton=r=>button('req',r,'Условие '+r+' →','link');
 const str=u=>u.signal||u.signals?.join(' / ')||u.output||'24 В DC';
 const act=(cmd,k,s,on=false)=>'<button type="button" data-cmd="'+cmd+'" data-value="'+H(k)+'"'+(on?' class="active" aria-pressed="true"':'')+'>'+H(s)+'</button>';
 const tag=(s,n)=>'<span class="chip">'+H(s)+'<b>'+H(n)+'</b></span>';
 const mono=(x,y,z,sz=13,c=dark,a='start')=>txt(x,y,z,sz,c,a,590,true);
 const tile=(x,y,w,h,on=false)=>rect(x,y,w,h,0,on?'var(--cream)':'var(--plate)',on?'var(--amber)':'var(--line)','frame');
 const chip=(u,s)=>'<p>'+H(s)+'</p>'+reqButton(u.ref);
 const tval=u=>R['timer.'+u.output]?.selected?.d;
 const ugoLink=u=>button('symbol',symbol(u.kind,u),'Показать УГО →','link');
 const apparatusLink=u=>button('instrument',key(u),caption(u)+' →','link');
 const portsOf=u=>u.ports.join(' · ');
 const stateText=(u,on)=>u.model==='ideal_contact'?(on?'Замкнут':'Разомкнут'):on?'1':'0';
 const currentText=(u,vals)=>{
   if(!Number.isFinite(vals['outputs.'+u.output])||!D.supply)return '';
   return fmt(vals['outputs.'+u.output]*u.ma/D.supply.mv,3)+' мА'
 };
 let selected='',chosen='',family='',libraryMode='all';
 // Only navigate to an admissible row of the stored truth table. Nothing is solved or edited here.
 let testing=false,prior=null;
 function target(u,index){
   if(!net||!F.rows[index]||!u)return null;
   const list=switches(u);
   if(!list.length)return null;
   const f=F.rows[index].inputs,next={...f};
   if(u.kind==='selector'){
     const chosen=list.filter(k=>f[k]);
     if(chosen.length!==1)return null;
     const to=list[(list.indexOf(chosen[0])+1)%list.length];
     for(const k of list)next[k]=k===to
   }else next[u.signal]=!next[u.signal];
   const hit=F.rows.findIndex(r=>D.inputs.every(k=>r.inputs[k]===next[k]));
   if(hit<0||hit===index||!d.continuity?.normal?.[hit])return null;
   const high=!!next[u.signal];
   const pressed=high!==u.kind.endsWith('_nc');
   const description=u.kind==='selector'?'Выбрать '+list.find(k=>next[k]):
     u.kind.startsWith('push_')?(pressed?'Нажать ':'Отпустить ')+u.signal:
     u.kind.startsWith('switch_')?(pressed?'Включить ':'Выключить ')+u.signal:
     u.signal+' → '+Number(high);
   return {index,hit,description,variant:v}
 }
 function handleInput(u,body,msg){
   const dest=testing&&!restSigns&&!motion?target(u,row):null;
   return clickable(dest?'operate':'instrument',key(u),body,dest?dest.description+' · № '+dest.hit:msg)
 }
 function operate(x){
   const next=target(match(x),row);
   if(!next||motion||!net)return false;
   prior=next;row=next.hit;pos=row;element='';view='line';tab='circuit';testing=true;restSigns=false;return true;
 }
 function testMode(){
   testing=!testing;restSigns=false;prior=null;element='';
   if(testing)view='line'
 }
 function stopTest(){testing=false;prior=null}
 function testTools(){
   if(motion||restSigns||view!=='line'||F.rows.length<2||!inputs.length)return '';
   let ui=act('exercise','','Проверить входы',testing);
   if(!testing)return ui;
   if(!prior||prior.variant!==v||row!==prior.hit)return ui+tag('Выберите','знак входа');
   const a=prior.index,b=prior.hit;
   const switchable=d.transfers?.index?.[a*(F.rows.length-1)+b-Number(b>a)]!=null;
   ui+=tag('',prior.description);
   if(switchable)ui+=button('pair',a+','+b,'Переход '+a+' → '+b,'link');
   ui+=act('undoInput','','↶ Вернуть № '+a);
   return ui
 }
 function undo(){
   if(prior&&prior.variant===v&&prior.hit===row){row=pos=prior.index;prior=null;element=''}
 }
 function stateOfOperator(u,high){
   const operated=!!high!==u.kind.endsWith('_nc');
   return u.kind.startsWith('push_')?(operated?'Нажата':'Отпущена'):(operated?'Включён':'Выключен')
 }
 function info(u){
   if(!u)return '';
   const s=F.rows[row],dr=currents(),h=D.history[u.ref],r=s?.inputs||{};
   let detail=kv('Модель',names[u.model])+kv(u.kind==='timer'?'Событие':'Сети',portsOf(u));
   const links=[];
   const cmd=target(u,row);
   if(cmd)links.push(button('operate',key(u),cmd.description+' →','primary'));
   if(u.model==='ideal_contact'&&u.signal in r)detail+=kv('Привод',stateOfOperator(u,r[u.signal]));
   if(u.model==='dc'){
     detail+=kv('Номинал',fmt(u.mv/1000)+' В')+kv('Ограничение',fmt(u.limit_ma)+' мА')+kv('Общий путь',fmt(u.feed_mohm/1000)+' Ом');
     if(Number.isFinite(dr.rail))detail+=kv('На шине',fmt(dr.rail/1000,4)+' В')+kv('Ток от источника',fmt(dr.feed,4)+' мА');
     if(net)links.push(button('go','power','Пики тока →','link'))
   }
   if(u.kind==='selector')detail+=kv('Положения',u.signals.join(' · '));
   if(u.kind==='sensor'){
     const pick=R['sensor.'+u.signal]?.pick;
     detail+=kv('Границы по заданию',u.off_at+' / '+u.on_at+' '+u.units);
     if(pick)detail+=kv('Выбранные пороги',pick.low+' / '+pick.high+' '+u.units);
     detail+=kv('Шум','±'+fmt(u.noise)+' '+u.units)+kv('Допуск','±'+fmt(u.tolerance)+' '+u.units);
     if(R['sensor.'+u.signal])links.push(act('sensor',u.signal,'Пороги →'))
   }
   if(u.model==='dc_load'){
     const y=dr['outputs.'+u.output];
     detail+=kv('Нагрузка при 24 В',fmt(u.ma)+' мА');
     if(Number.isFinite(y))detail+=kv('Напряжение',fmt(y/1000,5)+' В')+kv('Ток нагрузки',currentText(u,dr));
     if(net)links.push(button('el','Y.'+u.output,'К цепи '+u.output+' →','link'));
     if(net?.feeds?.[u.output])detail+=kv('Узел питания','Y.'+net.feeds[u.output]);
     detail+='<p>Задана резистивная модель. Пусковой ток и конкретное исполнение не определены.</p>'
   }
   if(u.kind==='timer'){
     if(tval(u)!=null)detail+=kv('Уставка',fmt(tval(u))+' мс');
     detail+='<p>Условие по времени для выхода. Отдельный аппарат не назначен.</p>';
     if(net&&R['timer.'+u.output])links.push(act('timer',u.output,'Выдержка →'))
   }
   for(const n of switches(u)){
     const ds=Object.values(net?.devices||{}).filter(t=>t.coil[0]==='IN.'+n);
     if(n in r)detail+=kv(n,stateText(u,r[n]));
     if(ds.length)links.push(...ds.map(t=>button('el',t.id,t.id,'compact')));
   }
   return pad('<h2>'+H(caption(u))+'</h2>'+detail+'<div class="items">'+links.join('')+ugoLink(u)+'</div>')+
    pad(label(u.ref)+'<p>'+H(h?.text)+'</p>'+reqButton(u.ref))
 }
 const normLabel=u=>u.ref+(u.model==='dc_load'?' · '+fmt(u.ma)+' мА':'');
 function schematicSign(u,x,y,s,on,c,rest=false){
   if(u.kind==='selector'&&u.signals.length>2){
     const which=rest?0:u.signals.findIndex(k=>!!F.rows[row]?.inputs[k]);
     return UGO.make('rotary',x,y-14,2.65,c,{count:u.signals.length,index:Math.max(0,which)})
   }
   let closed=u.kind==='selector'?on:u.model==='ideal_contact'?on:null;
   return UGO.make(symbol(u.kind,u),x,y,s,c,{on:!rest&&on,closed:rest?null:closed})
 }
 function apparatusView(){
   const g=match(selected),st=F.rows[row],dr=currents(),pos=st?.inputs||{},outputsNow=d.continuity?.normal?.[row]?.outputs||{};
   const dir=Object.values(net?.devices||{}).sort((a,b)=>a.drive.localeCompare(b.drive)||a.slot-b.slot);

   let art='';
   const header=(x,s,n)=>txt(x,0,s,13,muted,'start',650)+mono(x+305,0,n,12.5,live,'end')+line(x,12,x+305,12,'var(--line)',1);
   art+=header(0,'ВХОДНЫЕ УЗЛЫ',inputs.length)+header(350,'РЕЛЕ',dir.length)+header(700,'ВЫХОДЫ И ВРЕМЯ',outputs.length+timers.length);
   if(source){
     const c=Number.isFinite(dr.feed)&&dr.feed>source.limit_ma?danger:live;
     art+=clickable('instrument',key(source),tile(0,-96,1005,64,g===source)+UGO.make('source',38,-64,3.45,c)+
      mono(95,-60,'24 В DC',17,c)+txt(247,-60,'Шина',13,muted,'end')+mono(261,-60,dr.rail==null?'—':fmt(dr.rail/1000)+' В',15,dark)+
      txt(493,-60,'Ток',13,muted,'end')+mono(507,-60,dr.feed==null?'—':fmt(dr.feed)+' мА',15,c)+
      txt(727,-60,'Предел',13,muted,'end')+mono(741,-60,fmt(source.limit_ma)+' мА',15,dark)+mono(981,-60,source.ref,13,muted,'end'),caption(source))
   }
   function card(u,x,y){
     const a=u.kind==='selector'?u.signals.findIndex(k=>!!pos[k]):null;
     const on=a!=null?a<0?null:a===0:u.signal?pos[u.signal]:outputsNow[u.output];
     const color=on==null?muted:(on||a!==null)?live:wire;
     let sub=u.kind==='selector'?u.signals[a]||'—':u.kind==='sensor'?(R['sensor.'+u.signal]?.pick?R['sensor.'+u.signal].pick.low+' / '+R['sensor.'+u.signal].pick.high+' '+u.units:u.units):u.kind==='timer'?(tval(u)==null?'—':fmt(tval(u))+' мс'):u.output?currentText(u,dr):on==null?'—':stateText(u,on);
     const name=u.kind==='selector'?'Переключатель':u.kind==='timer'?'Выдержка':caption(u);
     let body=tile(x,y,305,68,g===u)+schematicSign(u,x+40,y+38,2.85,on,color,on==null)+
       mono(x+82,y+26,crop(a!==null&&u.signals.length>2?u.signals.length+' полож.':str(u),sub.length>=9?12:16),14,dark)+txt(x+82,y+48,crop(name,24),12.3,muted,'start')+
       mono(x+291,y+27,crop(sub,12),12.2,color,'end')+mono(x+291,y+49,crop(u.ref,10),11.4,muted,'end');
     return clickable('instrument',key(u),body,caption(u)+' · '+str(u)+' · '+portsOf(u))
   }
   inputs.forEach((u,i)=>art+=card(u,0,27+i*81));
   outputs.concat(timers).forEach((u,i)=>art+=card(u,700,27+i*81));
   if(!dir.length)art+=txt(502,65,'Нет назначения',14,muted);
   dir.forEach((r,i)=>{
     const x=350+(i%2)*160,y=27+Math.floor(i/2)*81,on=d.continuity.normal[row].positions[r.id],c=on?live:wire;
     const linked=g&&g.ports.includes(r.coil[0])&&g.kind!=='timer';
     art+=clickable('el',r.id,tile(x,y,145,68,linked)+UGO.make('coil',x+24,y+34,2.05,c,{on})+
       mono(x+51,y+28,crop(r.id,12),12.6,c)+mono(x+51,y+48,crop(r.code,11),11.5,muted),r.id+' · '+D.cards[r.code].designation+' · '+r.coil.join(' → '))
   });
   const sel=g?info(g):pad('<h2>Состав варианта</h2>'+kv('Назначено аппаратов',dir.length)+kv('Входных сигналов',D.inputs.length)+kv('Нагрузок',outputs.length)+kv('Условий по времени',timers.length)+
       '<p>Выберите устройство. Входы покажут связанные катушки. У выхода можно открыть его цепь, у датчика — настройку порогов.</p>'+button('go','symbols','Библиотека УГО →','link'));
   return {art,id:'equipment-'+v,title:g?caption(g):'Оборудование',tools:(net&&st?stateChoice():'')+tag('Сигналы',D.inputs.length)+tag('Нагрузки',outputs.length)+Atlas.links('parts')+button('go','symbols','УГО →')+button('go','library','Подбор реле →'),
    note:klegend([live,'Активно'],[wire,'Отключено'],['var(--amber)','Выбор']),details:()=>sel,
    command:(k,x)=>{if(k==='sensor'){band=x;senseView='grid';focus='';runUI('go','sensor')}if(k==='timer'){timerOut=x;tableMode='timer';param='';runUI('go','time')}}}
 }
 function usage(k){
   const entries=base.filter(u=>symbol(u.kind,u)===k);
   const items=net?(k==='coil'?Object.values(net.devices):net.contacts.filter(p=>p.kind===k)):[];
   return {entries,items,count:entries.length+items.length}
 }
 function gallery(){
   const list=Object.entries(UGO.meta),groups=[...new Set(list.map(([,v])=>v[1]))];
   const allowed=list.filter(([k,o])=>(!family||o[1]===family)&&(libraryMode==='all'||usage(k).count));
   let art='';
   const cols=Math.min(7,Math.ceil(Math.sqrt(allowed.length*1.2))||1);
   for(const [i,[k,[t,area,ref,msg]]] of allowed.entries()){
     const x=(i%cols)*186,y=Math.floor(i/cols)*120,seen=usage(k),used=seen.count>0;
     const c=used?live:dark,active=k===chosen;
     const obj=tile(x,y,174,108,active)+txt(x+10,y+17,area,10.8,muted,'start',550)+
       mono(x+163,y+17,used?String(seen.count):'',11,live,'end')+
       UGO.make(k,x+87,y+(k==='rotary'?45:55),3.32,c)+txt(x+87,y+94,t,t.length>20?11.9:13.2,active?'var(--amber)':dark,'middle',580);
     art+=clickable('symbol',k,obj,t+' · '+(used?'В модели '+seen.count:'Справочный знак')+' · '+msg)
   }
   if(!allowed.length)art=txt(0,0,'В этой группе нет назначений',15,muted);
   const data=UGO.meta[chosen],zoom=4.5;
   const about=()=>{
     if(!data)return pad('<h2>Условные обозначения</h2>'+kv('Всего в библиотеке',list.length)+kv('В выбранной модели',list.filter(([k])=>usage(k).count).length)+
      '<p>Все знаки показаны в исходном положении. Число справа относится к этому варианту. Выберите знак для перехода к цепи или требованию.</p>');
     const [name,area,ref,msg]=data,e=usage(chosen);
     let s='<h2>'+H(name)+'</h2><svg aria-label="'+H(name)+'" viewBox="0 0 220 120" width="100%">'+UGO.make(chosen,110,chosen==='rotary'?45:64,zoom,live,{w:2})+'</svg><p>'+H(msg)+'</p>';
     if(ref)s+=kv('Ориентир','ГОСТ '+ref);
     else s+=kv('Тип','Функциональное обозначение');
     s+=kv('В варианте',e.count||'Нет');
     if(!e.count)s+='<p>Справочный знак. В этой модели аппарат не назначен.</p>';
     else{
       s+='<div class="pills">'+e.entries.map(u=>button('instrument',key(u),str(u),'compact')).join('')+e.items.map(u=>button('el',u.id,u.id,'compact')).join('')+'</div>';
       if(chosen==='window')s+='<p>Условие по времени показано по его функции. Аппаратное исполнение таймера не выбрано.</p>'
     }
     if(['no','nc','coil','fuse','breaker','converter'].includes(chosen))s+=kv('Геометрия','Векторный образец');
     return pad(s+Atlas.links("glyphs",chosen))
   };
   const tools=tabs('symMode',{all:'Все знаки',used:'В проекте'},libraryMode)+choice('symFamily',[['','Все группы'],...groups.map(s=>[s,s])],family,'Назначение')+tag('Показано',allowed.length+' / '+list.length)+Atlas.links('glyphs')+button('go','apparatus','К оборудованию →');
   return {art,id:'symbols-'+family+libraryMode,tools,title:'Библиотека УГО',note:klegend([live,'Есть в модели'],[dark,'Справочный знак']),details:about}
 }
 function choose(a,x){
   if(a==='symbol'){chosen=x;if(tab!=='symbols'){family='';libraryMode='all'}tab='symbols'}
   if(a==='instrument'){selected=x;tab='apparatus'}
   if(a==='symFamily'){family=x;chosen=''}
   if(a==='symMode'){libraryMode=x;chosen=''}
 }
 return {handleInput,operate,testMode,testTools,stopTest,undo,target,base,inputs,outputs,timers,load,key,str,source,caption,match,info,symbol,schematicSign,apparatusLink,view:apparatusView,gallery,choose,usage}
})();
