// Read-only views over the project inputs and recorded calculations embedded in this HTML.
// No requests to a server, no edits to the candidate graph, no re-simulation in the browser.
const Engineering=(()=>{
 const T=txt,fg=dark,lo=muted,ok='var(--good)',warn='var(--amber)',bad=danger,edge='var(--line)';
 const ground='var(--canvas)',paper='var(--plate)',cold='var(--lit)',hot='var(--cream)',risk='var(--danger)',valid='var(--mint)';
 const col=s=>s==='passed'?ok:s==='failed'||s==='rejected'?bad:s==='open'?warn:lo;
 const word=s=>({passed:'Прошёл',failed:'Отказ',rejected:'Отклонён',skipped:'Пропуск',open:'Открыто'})[s]||names[s]||'Нет проверки';
 const faces={passed:'✓',failed:'×',open:'?',skipped:'—',rejected:'×'};
 const roleLabel={feed:'Питание',drive:'Управление',shared:'Общее реле'};
 const item=(key,value,body,title)=>'<g tabindex="0" role="button" data-cmd="'+key+'" data-value="'+H(value)+'" aria-label="'+H(title)+'"><title>'+H(title)+'</title>'+body+'</g>';
 const cap=(x,y,s,anchor='start')=>T(x,y,s,11.6,lo,anchor,550);
 const mono=(x,y,s,c=fg,a='start',size=13)=>T(x,y,s,size,c,a,570,true);
 const tile=(x,y,w,h,fill=paper,stroke=edge)=>rect(x,y,w,h,0,fill,stroke,'frame');
 const rule=(x,y,X,Y,c=edge,w=1)=>line(x,y,X,Y,c,w);
 const chip=(label,value,c='')=>'<span class="chip '+c+'">'+H(label)+'<b>'+H(value)+'</b></span>';
 const act=(id,s,val='')=>'<button type="button" data-cmd="'+id+'" data-value="'+H(val)+'">'+H(s)+'</button>';
 const options=(id,list,pick,label)=>'<select class="compact-select" data-control="'+id+'" aria-label="'+H(label)+'">'+list.map(([k,s])=>'<option value="'+H(k)+'" '+(k==pick?'selected':'')+'>'+H(s)+'</option>').join('')+'</select>';
 const jump=(key,title)=>button('go',key,title||areaNames[key],'link');
 const title=s=>'<h2>'+H(s)+'</h2>';
 const txtReq=ref=>{const r=D.history[ref];return !r?'':pad(title(ref)+'<p>'+H(r.text)+'</p>'+kv('Источник',r.source)+kv('Редакция',r.edition)+kv('Место',r.address)+button('req',ref,'К основанию →','link'))};
 const gap='<i class="division"></i>';
 const nmax=a=>a.reduce((m,x)=>Math.max(m,x),-Infinity);
 const nmin=a=>a.reduce((m,x)=>Math.min(m,x),Infinity);
 const can=k=>{
   switch(k){
    case 'terminals':case 'contacts':return !!net?.contacts?.length;
    case 'links':return !!net&&!!stageFacts()?.connections?.length;
    case 'windows':return !!d.matrix?.modes?.some(m=>m.labels?.length&&m.matrix?.length);
    case 'scope':return !!d.waves?.cases?.length&&!!F.rows.length;
    case 'pulse':return !!d.transfers?.switching?.curves?.length;
    case 'channels':return !!d.dc?.readings?.length&&!!d.dc?.matrix?.length;
    case 'margins':return !!d.dc?.readings?.length&&!!D.supply;
    case 'replacement':return C.filter(n=>n.stages&&R[n.pack]?.net).length>1;
    case 'trade':return C.some(c=>Number.isFinite(c.metrics?.width));
    case 'reasons':return C.some(c=>c.decision?.action);
    case 'outcomes':return C.some(c=>c.proof&&R[c.proof])&&!!D.active.length;
    case 'impact':return F.rows.length>1&&D.inputs.length>0&&D.order.length>0;
    case 'coverage':return !!D.active.length&&!!D.order.length;
    default:return true;
   }
 };
 const qSignal=(name,val)=>kv(name,val==null?'Нет результата':Number(val));
 function terminalMap(){
   const pos=d.continuity.normal[row].positions,read=d.dc.readings[row],dev=net.devices;
   const groupBy=groupMode==='device';
   const ids=groupBy?Object.keys(dev):D.order;
   const groups=ids.map(id=>[id,net.contacts.filter(c=>(groupBy?c.relay:c.owner)===id)]).filter(([,a])=>a.length);
   let art='',y=0;
   for(const [x,s] of [[8,groupBy?'КАТУШКА':'ВЫХОД'],[189,'ЛЕВАЯ СЕТЬ'],[378,'ВЫВОДЫ'],[575,'ПРАВАЯ СЕТЬ'],[738,groupBy?'КОНТАКТ':'РЕЛЕ'],[926,'ТОК · мА']])art+=cap(x,-15,s);
   for(const [key,rows] of groups){
     const h=rows.length*39,cy=y+h/2;
     const on=groupBy?pos[key]:d.continuity.normal[row].outputs[key];
     const sub=groupBy?dev[key].pins:D.logic[key]?.title;
     art+=clickable('el',groupBy?key:'Y.'+key,tile(0,y,166,h-2,on?cold:paper,edge)+mono(12,cy-2,crop(key,18),on?live:lo)+T(12,cy+12,crop(sub||'',20),11.3,lo,'start'),key+' · '+sub);
     for(const c of rows){
       const Y=y+19,val=read?.['poles.'+c.id],active=Math.abs(val)>1e-5,cx=active?live:wire;
       const closed=pos[c.relay]===(c.kind==='no'),h0=c.id+' · '+c.relay+' · '+c.pins.join('–')+' · '+(closed?'Замкнут':'Разомкнут');
       let a=tile(178,y,840,37,active?'var(--module)':paper,'none')+mono(190,Y+4,crop(c.left,17),fg)+mono(570,Y+4,crop(c.right,17),fg);
       a+=line(340,Y,429,Y,cx,active?2.3:1.3)+UGO.contact(c.kind,447,Y,3,cx,closed,active?2.3:1.5)+line(465,Y,552,Y,cx,active?2.3:1.3);
       a+=mono(409,Y-5,c.pins[0],cx,'end',11.7)+mono(485,Y-5,c.pins[1],cx,'start',11.7)+mono(404,Y+14,c.kind==='no'?'НО':'НЗ',lo,'middle',11);
       a+=mono(738,Y+4,crop(groupBy?c.id:c.relay,20),fg)+mono(1002,Y+4,fmt(val),active?live:lo,'end');
       art+=clickable('el',c.id,a,h0+' · '+c.left+' → '+c.right);y+=39
     }
     y+=5
   }
   return {id:'term-'+v+groupMode,art,title:'Сети и выводы',tools:act('order',groupBy?'По выходам':'По реле')+gap+stateChoice()+chip('Групп',net.contacts.length),
    note:klegend([live,'Есть ток'],[wire,'Без тока']),command:k=>{if(k==='order'){groupMode=groupBy?'output':'device';display()}},
    details:()=>pad(title('Подключение контактов')+kv('Режим','№ '+row)+kv('Физических контактов',net.contacts.length)+kv(groupBy?'Аппаратов':'Выходов',ids.length))+
    pad('<p>Нажмите контакт, чтобы перейти к его положению в цепи. Цвет показывает ненулевой расчётный ток. Положение контакта определяется отдельно.</p>'+jump('contacts'))}
 }
 let groupMode='device',linkId=0,unitID='',unitMode=false,unitRest=false;
 function focusUnit(id){
   if(!net?.devices?.[id])return;
   unitID=id;unitMode=true;unitRest=false;tab='contacts'
 }
 function component(dev,heads){
   const card=D.cards[dev.code],active=!unitRest&&d.continuity.normal[row].positions[dev.id],s=4.35;
   const cx=338,coilY=56,ink=active?live:wire,m=currentsForUnit(),rt=unitRest;
   const left=161,right=500;
   const familyLabel={pcb:'Реле на плате',guided:'Реле с направляемыми контактами',auxiliary:'Контакторное реле',interface:'Интерфейсное реле'};
   const strand=(x,y,X,C)=>line(x,y,X,y,C,C===live?2.15:1.45);
   const post=(x,y,c)=>'<circle cx="'+x+'" cy="'+y+'" r="2.85" stroke="'+c+'" stroke-width="1.45" fill="var(--canvas)"/>';
   let art=mono(0,-25,dev.id,fg,'start',17.5)+T(165,-25,card.designation,14,lo,'start')+T(796,-25,familyLabel[card.family]||'Электромагнитное реле',13,lo,'end')+rule(0,-9,802,-9);
   const cw=4.5,cc=dev.pins.split(/\s+/);
   art+=clickable('el',dev.id,mono(0,coilY+4,dev.coil[0],fg)+strand(left,coilY,cx-cw*10,ink)+
     UGO.make('coil',cx,coilY,cw,ink,{on:active})+strand(cx+cw*10,coilY,right,ink)+post(left,coilY,ink)+post(right,coilY,ink)+
     mono(left+9,coilY-10,cc[0],lo)+mono(right-9,coilY-10,cc[1]||'',lo,'end')+mono(right+28,coilY+4,dev.coil[1],fg)+
     mono(800,coilY+4,rt?'Исходно':fmt(m['coils.'+dev.id]/1000,4)+' В',ink,'end'),dev.id+' · '+dev.pins);
   let prev=coilY+6*cw;
   const assigned=net.contacts.filter(p=>p.relay===dev.id);
   const arm=(a,b)=>line(cx,a,cx,b,lo,1.15,'stroke-dasharray="7 4" data-link="mechanical"');
   const lead=(a,b,color)=>strand(a,b,right,color)+post(right,b,color);
   for(const [index,pins] of card.groups.entries()){
     const c=assigned.find(p=>p.group===index),closed=c&&!rt&&active===(c.kind==='no');
     const val=c?m['poles.'+c.id]:null,on=closed&&Number.isFinite(val)&&Math.abs(val)>1e-5;
     const k=pins[1]&&pins[2]?'co':pins[1]?'nc':'no',common=on?live:wire,y=153+index*93;
     const x0=cx-(k==='co'?9:6)*s,dy=k==='co'?5*s:0;
     const blade=k==='co'?(active?0:1.44337565):k==='nc'?(active?-1.44337565:1.44337565):active?0:-1.44337565;
     const yArm=y+blade*s;
     let a=arm(prev,yArm);
     prev=yArm;
     a+=mono(0,y+4,c?crop(c.left,19):'Свободно',c?fg:lo)+strand(left,y,x0,common)+post(left,y,common)+mono(left+9,y-10,pins[0],lo);
     if(k==='co')a+=UGO.make('co',cx,y,s,wire,{on:active,hot:on?c.kind:null});
     else a+=UGO.contact(k,cx,y,s,common,rt?null:(k==='no'?active:!active));
     for(const [n,kind] of [[2,'no'],[1,'nc']]){
       if(!pins[n])continue;
       const target=kind==='nc'?y+dy:y,used=c?.kind===kind,color=used&&on?live:wire;
       const start=cx+(k==='co'?9:6)*s;
       const targetY=k==='co'?(kind==='nc'?y+34:y-12):y;
       let route=target===targetY?lead(start,target,color):
          strand(start,target,411,color)+line(411,target,411,targetY,color,color===live?2.15:1.45)+lead(411,targetY,color);
       a+=route+mono(right-9,targetY-9,pins[n],color,'end')+
           mono(right+28,targetY+4,used?crop(c.right,19):'Свободно',used?fg:lo)+
           mono(right-66,targetY-9,kind==='no'?'НО':'НЗ',lo,'end',11);
       if(used)a+=mono(800,targetY+4,rt?c.id:fmt(val,4)+' мА',on?live:lo,'end');
     }
     art+='<g data-part="'+H(dev.id)+'" data-pole="'+index+'" data-common="'+H(pins[0])+'" data-engaged="'+H(c?.id||'')+'">'+
       (c?clickable('el',c.id,a,c.id+' · '+c.pins.join('–')+' · '+c.left+' → '+c.right):a)+'</g>';
   }
   const viewtools=act('all','← Все группы')+options('unit',heads.map(t=>[t.id,t.id+' · '+t.code]),dev.id,'Аппарат')+act('normal',rt?'Вернуть режим':'Исходные УГО')+
     (rt?'':stateChoice())+button('book',dev.code,'Карточка →');
   return {id:'part-'+v+'-'+dev.id,art,title:'Аппарат · '+dev.id,tools:viewtools,
     details:()=>pad(title(dev.id)+kv('Вид',familyLabel[card.family])+kv('Катушка',dev.pins)+kv('Занято групп',assigned.length+' / '+card.groups.length)+
       kv('Обмотка',rt?'Исходное положение':active?'Под напряжением':'Без напряжения')+'<p>Штриховая линия связывает подвижные части с общей катушкой. Свободный вывод переключающей группы не образует ещё один независимый контакт.</p>'+
       button('el',dev.id,'На схеме →','link')+' '+button('book',dev.code,'Карточка →','link')),
     note:rt?'Исходное положение':klegend([live,'Есть ток'],[wire,'Без тока'],[lo,'┄ Механика']),
     command:(id,x)=>{if(id==='all')unitMode=false;else if(id==='unit')unitID=x;else if(id==='normal')unitRest=!unitRest;else return;display()}}
   function currentsForUnit(){return d.dc?.readings?.[row]||{}}
 }
 function contactMap(){
   let art='',total=0,busy=0;
   const devices=Object.values(net.devices);
   if(unitMode&&devices.length)return component(net.devices[unitID]||devices[0],devices);
   const max=nmax(devices.map(r=>D.cards[r.code].groups.length)),cw=Math.min(205,750/Math.max(3,max)),rh=65;
   art+=cap(0,-20,'РЕЛЕ')+cap(160,-20,'ТИП');
   for(let i=0;i<max;i++)art+=cap(240+cw*(i+.5),-20,'ГРУППА '+(i+1),'middle');
   devices.forEach((dev,i)=>{
     const y=i*rh,card=D.cards[dev.code],pins=card.groups;
     art+=clickable('deviceUnit',dev.id,tile(-8,y,149,55,paper,edge)+mono(0,y+23,crop(dev.id,16),live)+cap(0,y+41,crop(dev.coil[0],17)),dev.id);
     art+=clickable('book',dev.code,tile(150,y,78,55,paper,edge)+mono(189,y+31,crop(dev.code,8),fg,'middle'),card.designation);
     pins.forEach((g,j)=>{
       total++;const x=240+j*cw,arr=net.contacts.filter(c=>c.relay===dev.id&&c.group===j),c=arr[0];
       if(arr.length)busy++;
       const full=g.filter(k=>k!=null).join(' · '),dup=arr.length>1;
       const a=tile(x,y,cw-8,55,dup?risk:c?cold:paper,dup?bad:c?live:edge)+
         mono(x+(cw-8)/2,y+22,c?crop(c.id,Math.floor((cw-15)/7)):'—',dup?bad:c?live:lo,'middle',12.6)+
         T(x+(cw-8)/2,y+42,c?(c.kind==='no'?'НО  ':'НЗ  ')+c.pins.join('–'):full,11.5,lo,'middle',500,true);
       art+=clickable(c?'el':'book',c?c.id:dev.code,a,dev.id+' · '+full+' · '+(arr.map(z=>z.id).join(', ')||'Не назначена'))
     })
   });
   return {art,id:'contacts-'+v,title:'Контактные группы',tools:button('deviceUnit',net.devices[unitID]?.id||devices[0]?.id,'Раскрыть аппарат →')+chip('Аппараты',devices.length)+chip('Занято',busy+' / '+total)+chip('Не назначено',total-busy),
    note:klegend([live,'Назначена'],[lo,'Не назначена']),details:()=>pad(title('Физические группы')+kv('Всего групп',total)+kv('Задействовано',busy)+kv('Не назначено',total-busy)+'<p>Переключающая группа считается один раз. Свободную позицию ещё нужно проверить по типу, току и назначению.</p>'+jump('terminals'))}
 }
 function links(){
   const list=stageFacts().connections;
   linkId=Math.min(linkId,list.length-1);
   const labels={drive:'Катушка → выход',feed:'Питание от выхода',shared:'Общее реле'};
   let art='',y=0;
   for(const kind of [...new Set(list.map(r=>r.kind))]){
     const sub=list.map((c,i)=>[c,i]).filter(([c])=>c.kind===kind);
     art+=cap(0,y,labels[kind]||kind)+cap(900,y,sub.filter(([c])=>c.ok).length+' / '+sub.length,'end');y+=13;
     for(const [c,i]of sub){
       const cc=!c.ok?bad:kind==='feed'?live:kind==='shared'?'var(--blue)':ok,yy=y+15;
       let body=tile(0,y,900,30,i===linkId?cold:paper,i===linkId?live:'none')+
         mono(15,yy+4,crop(c.source,19),fg)+mono(691,yy+4,crop(c.target,18),fg)+mono(877,yy+4,c.ok?'✓':'×',cc,'end');
       const seg=c.kind==='feed'?'':'stroke-dasharray="4 3"';
       body+=line(183,yy,280,yy,cc,kind==='feed'?2:1.5,seg)+line(580,yy,674,yy,cc,kind==='feed'?2:1.5,seg);
       if(kind==='shared')body+=dot(183,yy,3,cc)+dot(674,yy,3,cc);
       else body+='<path d="M674 '+yy+'l-8 -4v8Z" fill="'+cc+'"/>';
       const names=c.relay||c.groups?.join(' · ')||roleLabel[c.kind]||c.kind;
       body+=mono(430,yy+4,crop(names,35),cc,'middle',12.6);
       art+=item('link',i,body,c.source+' · '+names+' · '+c.target);y+=33
     }
     y+=22
   }
   const a=list[linkId];
   return {art,id:'links-'+v,title:a.source+' · '+a.target,tools:chip('Связи',list.length)+chip('Подтверждено',list.filter(c=>c.ok).length),
    note:klegend([live,'Питание'],[ok,'Управление'],['var(--blue)','Общее реле']),
    command:(key,x)=>{if(key==='link'){linkId=+x;Studio.inspect()}},
    details:()=>pad(title(roleLabel[a.kind]||a.kind)+kv('Источник',a.source)+kv('Получатель',a.target)+kv('Связь прослежена',a.trace===true?'Да':a.trace===false?'Нет':'—')+verdict(a.ok?'passed':'failed')+
    '<div class="pills">'+(a.groups||[]).map(k=>button('el',k,k,'link')).join('')+'</div>'+button('el','Y.'+a.target,'К выходу →','link'))+pad(formulaLinks(a.target))}
 }

 let chartKey='',sample=0,peerId='',compared='',scopeKey='',cursor=0,seekMs=null;
 function sourceWave(){
   const s=d.transfers?.switching;
   let sel=powerCell?.variant===v?powerCell:null;
   if(!sel&&pair)sel={start:pair[0],end:pair[1],corner};
   const curves=s?.curves||[],first=s?.issues?.[0]||s?.peak||curves[0],want=sel||first;
   if(!want||!curves.length)return null;
   return curves.find(e=>e.start===want.start&&e.end===want.end&&e.corner===(want.corner||0))||curves[0]
 }
 function setCurve(a,b,k=0){
   powerCell={variant:v,start:a,end:b,corner:k};powerMode='switch';corner=k;pair=a===b?null:[a,b];
   shot=a===b?d.waves.cases.findIndex(x=>x.row===a&&x.corner===k):null
 }
 const starters=(c)=>c.case<0?'Пуск № '+c.start:'№ '+c.start+' → № '+c.end;
 function curveOptions(c){
   const list=F.rows.map((_,i)=>[i,'№ '+i]),levels=[...new Set(d.transfers.switching.curves.map(t=>t.corner))];
   return options('from',list,c.start,'Из состояния')+' → '+options('to',list,c.end,'В состояние')+
     (levels.length>1?options('corner',levels.map(j=>[j,'Границы '+(j+1)]),c.corner,'Границы'):'')+
     (c.start===c.end?chip('Пуск',''):'')
 }
 function updateCurve(k,val,c){
   if(!['from','to','corner'].includes(k))return false;
   const curves=d.transfers.switching.curves,args=[c.start,c.end,c.corner];args[['from','to','corner'].indexOf(k)]=+val;
   const r=curves.find(t=>t.start===args[0]&&t.end===args[1]&&t.corner===args[2]);
   if(r){setCurve(r.start,r.end,r.corner);chartKey='';scopeKey='';display()}
   else {const e=document.querySelector('[data-control="'+k+'"]');if(e)e.value=String(c[{from:'start',to:'end',corner:'corner'}[k]]);
     Studio.inspect();document.querySelector('#details .c-detail').insertAdjacentHTML('afterbegin',flag('Для этой пары и набора задержек нет сохранённой кривой. Текущий график оставлен без изменения.','warn'))}
   return true
 }
 function frameLink(c,ms,origin,device=''){
   setCurve(c.start,c.end,c.corner);
   const i=c.case<0?d.waves.cases.findIndex(z=>z.row===c.start&&z.corner===c.corner):'transfer';
   if(i===-1)return;
   runUI('moment',i+'@'+ms+'@');
   if(motion){motion.origin=origin;motion.powerTrace=c.points;motion.times=[...new Set([...motion.times,...c.points.map(z=>z[0]/1000)])].sort((a,b)=>a-b);if(device)runUI('el',device);else display()}
 }
 function scope(){
   const c=sourceWave();
   const a=c?.start??row,b=c?.end??row,k=c?.corner??0;
   const index=d.waves.cases.findIndex(r=>r.row===a&&r.corner===k);
   const p=a!==b?eventProfile(a,b,k):startProfile(index>=0?index:0);
   const tools=c?curveOptions(c):stateChoice();
   if(!p)return {art:T(0,0,'Для этой пары нет записи положений',16,lo),tools,command:(key,x)=>updateCurve(key,x,c),details:()=>pad(jump('transfer'))};
   const key=[v,a,b,k].join(':'),stamps=[...new Set([0,...p.records.map(e=>e[0])])].sort((x,y)=>x-y);
   if(scopeKey!==key||cursor>=stamps.length){cursor=stamps.length-1;scopeKey=key}
   if(seekMs!=null){cursor=Math.max(0,stamps.findLastIndex(t=>t<=seekMs));seekMs=null}
   const current=stamps[cursor],state=captured(p,current),limit=Math.max(1,stamps.at(-1))*1.04;
   const toX=t=>154+t*820/limit,channels=['24V',...Object.keys(net.devices),...D.order.map(n=>'Y.'+n)];
   const height=channels.length*30;
   let art=cap(0,-41,p.transition?'ПЕРЕКЛЮЧЕНИЕ':'ПОДАЧА ПИТАНИЯ')+cap(974,-41,'ВРЕМЯ · мс','end');
   for(let i=0;i<=8;i++){let time=limit*i/8;art+=rule(toX(time),-1,toX(time),height)+mono(toX(time),height+21,fmt(time,2),lo,'middle',11.5)}
   let markers='';
   channels.forEach((name,i)=>{
     const y=i*30+23,out=name.startsWith('Y.'),nameOut=name.slice(2),isRail=name==='24V';
     let on=!!(isRail?p.live:out?p.initial.outputs[nameOut]:p.initial.positions[name]),at=0;
     const value=isRail?state.powered:out?state.outputs[nameOut]:state.positions[name],cc=out?ok:live;
     const label=mono(0,y-3,crop(name,14),value?cc:lo)+mono(131,y-3,Number(value),value?cc:lo,'end');
     art+=(isRail?label:item('scopePart',name,label,name))+rule(154,y,974,y);
     function seg(end){
       if(on)art+=rect(toX(at),y-14,toX(end)-toX(at),14,0,out?valid:cold,'none');
       art+=line(toX(at),on?y-14:y,toX(end),on?y-14:y,on?cc:wire,on?2.15:1.25);at=end
     }
     for(const [ms,id,bit] of p.records){
       if(id!==name)continue;seg(ms);
       if(on!==!!bit)art+=line(toX(ms),y,toX(ms),y-14,cc,1.6);
       on=!!bit;
       markers+=item('cursor',stamps.indexOf(ms),dot(toX(ms),on?y-14:y,3.2,cc)+dot(toX(ms),on?y-14:y,8,'transparent'),name+' · '+fmt(ms)+' мс → '+Number(bit))
     }
     seg(limit)
   });
   const xx=toX(current);
   art+=line(xx,-9,xx,height,warn,1.3,'stroke-dasharray="5 3"')+mono(xx,-16,fmt(current)+' мс',warn,'middle')+markers;
   return {art,id:'scope-'+key,tools:tools+gap+act('prev','‹')+options('cursor',stamps.map((t,i)=>[i,fmt(t)+' мс']),cursor,'Момент')+act('next','›')+act('frame','На схему →')+(c?act('ui','I и U'):''),
    title:p.title+' · '+fmt(current)+' мс',note:klegend([live,'Якорь / питание'],[ok,'Выход'],[warn,'Курсор']),
    details:()=>pad(title(p.title)+kv('Событий',p.records.length)+kv('Момент',fmt(current)+' мс')+kv('Шина',state.powered?'Есть питание':'Снято')+kv('Расхождения по выходам',state.errors.length)+
     p.records.filter(r=>r[0]===current).map(e=>qSignal(e[1],e[2])).join('')+act('frame','Положение контактов →'))+pad(title('Выходы')+D.order.map(n=>qSignal(n,state.outputs[n])).join('')+'<p>Показана модель по журналу переключений. Положение якоря может отставать от питания катушки.</p>'),
    command:(key,x)=>{
      if(c&&updateCurve(key,x,c))return;
      if(key==='frame'||key==='scopePart'){const id=key==='scopePart'?x:'';if(c)frameLink(c,current,'scope',id);else runUI('moment',(index<0?0:index)+'@'+current+'@'+id);return}
      if(key==='ui'){setCurve(a,b,k);chartKey=[v,a,b,k].join(':');sample=Math.max(0,c.points.findLastIndex(r=>r[0]<=Math.round(current*1000)));runUI('go','pulse');return}
      if(key==='cursor')cursor=+x;else if(key==='prev'||key==='next')cursor=Math.max(0,Math.min(stamps.length-1,cursor+(key==='next'?1:-1)));else return;
      display()
    }}
 }
 function windows(){
   const menus={normal:'Пуск'};if(d.matrix.modes.length>1)menus.gap='Пауза';if(d.transfers?.matrix)menus.transfer='Переключение';
   if(!menus[show])show='normal';
   const m=activeTime(),a=Math.min(m.labels.length-1,Math.max(0,heat[0])),list=m.matrix[a].map((r,i)=>[r,i]).filter(([r])=>r?.predicted&&r?.observed);
   const tools=tabs('show',menus,show)+gap+options('anchor',m.labels.map((name,i)=>[i,name]),a,'Опорное событие');
   const action=(k,x)=>{if(k==='anchor'){heat=[+x,-1];display()}else if(k==='interval'){heat=[a,+x];Studio.inspect()}else if(k==='matrix'){tableMode='matrix';runUI('go','time')}};
   if(!list.length)return {art:T(0,0,'Нет совместных событий для выбранной точки',17,lo),tools,command:action,details:()=>pad(H(m.scope))};
   let b=list.find(([r,i])=>i===heat[1])||list.find(([r])=>!r.ok)||list.at(-1);
   const limits=list.flatMap(([r])=>r.predicted.concat(r.observed)),low=Math.min(0,nmin(limits)),high=Math.max(low+1,0,nmax(limits)),X=x=>222+(x-low)*490/(high-low);
   const height=list.length*31;
   let art=cap(0,-34,'СОБЫТИЕ')+cap(222,-34,'Δ ОТ '+crop(m.labels[a],21)+' · мс')+cap(853,-34,'РАСЧЁТ','end')+cap(986,-34,'МОДЕЛЬ','end');
   for(let k=0;k<=5;k++){
     const v=low+(high-low)*k/5;art+=line(X(v),-4,X(v),height,edge,1)+mono(X(v),-10,fmt(v,2),lo,'middle',11)
   }
   art+=line(X(0),0,X(0),height,wire,1);
   for(const [n,[r,i]] of list.entries()){
     const y=31*n+14;
     const band=([l,h],dy,c)=>line(X(l),y+dy,X(h),y+dy,c,3)+dot(X(l),y+dy,3.1,c)+dot(X(h),y+dy,3.1,c);
     const body=tile(-8,y-14,1006,29,i===b[1]?'var(--module)':'transparent',i===b[1]?warn:'none')+
       mono(0,y+4,crop(m.labels[i],23),r.ok?fg:bad)+band(r.predicted,-4,live)+band(r.observed,4,r.ok?ok:bad)+
       mono(853,y+4,span(r.predicted),live,'end',11.9)+mono(986,y+4,span(r.observed),r.ok?ok:bad,'end',11.9);
     art+=item('interval',i,body,pairText(m,a,i))
   }
   const r=b[0];
   return {id:'windows-'+v+'-'+show+'-'+a,art,tools:tools+chip('События',list.length)+act('matrix','К матрице →'),title:'Δt · '+m.labels[a]+' → '+m.labels[b[1]],
    note:klegend([live,'Расчёт'],[ok,'Симуляция'],[bad,'Расхождение']),command:action,
    details:()=>pad(title(m.labels[a]+' → '+m.labels[b[1]])+kv('Расчёт',span(r.predicted)+' мс')+kv('Симуляция',span(r.observed)+' мс')+
       kv('Δ нижней границы',fmt(r.observed[0]-r.predicted[0],6)+' мс')+kv('Δ верхней границы',fmt(r.observed[1]-r.predicted[1],6)+' мс')+kv('Совместных случаев',r.count)+
       verdict(r.ok?'passed':'failed')+'<p>'+H(m.scope||'')+'</p>'+act('matrix','Открыть ячейку матрицы'))}
 }
 function pulse(){
   const c=sourceWave(),pts=c.points,limit=D.supply.limit_ma,tag=[v,c.start,c.end,c.corner].join(':');
   const hi=nmax(pts.map(r=>r[1])),badCount=pts.filter(r=>r[3]).length;
   if(tag!==chartKey||!pts[sample]){chartKey=tag;sample=pts.findIndex(r=>r[1]===hi)}
   const cur=pts[sample];
   const compatible=C.filter(n=>n.id!==v&&R[n.stages?.transfers]?.switching?.curves?.length);
   const lookup=n=>R[n?.stages?.transfers]?.switching?.curves?.find(l=>l.start===c.start&&l.end===c.end&&l.corner===c.corner);
   if(compared!==v){peerId=v===S.leader?compatible.find(x=>R[x.stages.transfers].switching.issues.length)?.id||'':S.leader||'';compared=v}
   const peer=compatible.find(n=>n.id===peerId),alt=lookup(peer),p2=alt?.points||[];
   const all=pts.concat(p2),last=Math.max(1000,nmax(all.map(r=>r[0]))),step=10**Math.floor(Math.log10(last/8));
   const tick=[1,2,2.5,5,10].find(x=>8*step*x>=last)||10,end=tick*step*8,X=t=>90+840*t/end;
   let art='',cross='';
   for(let i=0;i<=8;i++){
     const ms=end*i/8;art+=rule(X(ms),20,X(ms),450)+mono(X(ms),480,fmt(ms/1000,3),lo,'middle',12)
   }
   art+=cap(932,509,'ВРЕМЯ · мс','end');
   for(const col of [1,2]){
     const base=col===1?202:450,vals=all.map(p=>p[col]),min=col===1?0:Math.floor(nmin(vals)/25)*25-25;
     const max=col===1?Math.max(limit,nmax(vals))*1.12:Math.ceil(nmax(vals)/25)*25+25;
     const Y=value=>base-179*(value-min)/(max-min);
     art+=cap(0,base-197,col===1?'ТОК ИСТОЧНИКА · мА':'НАПРЯЖЕНИЕ ШИНЫ · В');
     for(let i=0;i<=4;i++){
       const vv=min+i*(max-min)/4,yy=Y(vv);
       art+=rule(90,yy,930,yy)+mono(75,yy+4,fmt(vv/(col===2?1000:1),col===2?4:2),lo,'end',12)
     }
     if(col===1)art+=line(90,Y(limit),930,Y(limit),bad,1.3,'stroke-dasharray="6 4"')+mono(940,Y(limit)+4,fmt(limit),bad);
     for(const [arr,color,main]of [[p2,'var(--blue)',false],[pts,live,true]]){
       arr.forEach((p,i)=>{
         const t=X(p[0]),next=X(arr[i+1]?.[0]??p[0]),y=Y(p[col]);
         const cc=main&&col===1&&p[1]>limit?bad:color;
         if(i>0)art+=line(t,Y(arr[i-1][col]),t,y,color,main?1.7:1.35,main?'':'stroke-dasharray="4 3"');
         if(i+1<arr.length)art+=line(t,y,next,y,cc,main?2.35:1.6,main?'':'stroke-dasharray="6 4"');
         if(main)cross+=item('frameAt',i,dot(t,y,i===sample?5.2:3.8,cc)+dot(t,y,10,'transparent'),fmt(p[0]/1000)+' мс · '+fmt(p[1],5)+' мА · '+fmt(p[2]/1000,5)+' В');
         else art+=rect(t-3,y-3,6,6,0,ground,color)
       })
     }
     art+=mono(930,base-197,fmt(cur[col]/(col===2?1000:1),col===2?5:3)+(col===1?' мА':' В'),col===1&&cur[1]>limit?bad:live,'end',14)
   }
   for(const t of [20,268])art+=line(X(cur[0]),t,X(cur[0]),t+182,warn,1.3,'stroke-dasharray="5 3"');art+=cross;
   const lineName=starters(c),peak2=p2.length?nmax(p2.map(x=>x[1])):null;
   art+=mono(306,5,'Пик '+short(v)+'  '+fmt(hi)+' мА',hi>limit?bad:live);
   if(alt)art+=mono(550,5,short(peer.id)+'  '+fmt(peak2)+' мА','var(--blue)');
   return {art,id:'electric-'+tag,title:lineName+' · '+fmt(cur[0]/1000)+' мс',tools:curveOptions(c)+gap+
     (compatible.length?options('peer',[['','Без сравнения'],...compatible.map(n=>[n.id,'С '+short(n.id)])],peerId,'Сравнить с вариантом'):'')+
     options('stampAt',pts.map(([t])=>[t,fmt(t/1000)+' мс']),cur[0],'Снимок')+
     act('frame','На схему →')+act('events','События')+act('peak','Пик')+(d.transfers.switching.issues.length?act('issue','Нарушение'):''),
     note:klegend([live,short(v)],...(alt?[['var(--blue)',short(peer.id)+' · штрих']]:[]),[bad,'Предел'])+(peer&&!alt?chip('Нет пары',short(peerId)):''),
     command:(k,x)=>{
       if(updateCurve(k,x,c))return;
       if(k==='peer'){peerId=x;display()}
       if(k==='frameAt'||k==='stampAt'){sample=k==='frameAt'?+x:pts.findIndex(p=>p[0]===+x);Studio.inspect()}
       if(k==='frame')frameLink(c,cur[0]/1000,'pulse');
       if(k==='events'){setCurve(c.start,c.end,c.corner);scopeKey='';seekMs=cur[0]/1000;runUI('go','scope')}
       if(k==='issue'||k==='peak'){const s=d.transfers.switching,u=k==='issue'?s.issues[0]:s.peak;setCurve(u.start,u.end,u.corner);chartKey='';display()}
     },
     details:()=>pad(title(lineName)+kv('Ток',fmt(cur[1],6)+' мА')+kv('Шина',fmt(cur[2]/1000,6)+' В')+kv('Запас по току',fmt(limit-cur[1],5)+' мА')+
       kv('Кадров с нарушением',badCount+' / '+pts.length)+act('frame','Положение контактов →'))+
       pad(title('Пики в этом режиме')+kv(short(v),fmt(hi,6)+' мА')+(peer?kv(short(peer.id),alt?fmt(peak2,6)+' мА':'Нет сравнимой записи'):'')+
       (alt?kv(short(v)+' − '+short(peer.id),fmt(hi-peak2,6)+' мА'):'')+'<p>Одинаковые входные состояния и индекс набора задержек. Времена переключения аппаратов у вариантов могут отличаться. Отрезки показаны между записанными событиями.</p>')+txtReq(D.supply.ref)}
 }

 let units='мА',limPick='',measure='feed';
 function channels(){
   const rows=d.dc.readings,all=d.dc.matrix,n=rows.length,types=[...new Set(all.map(p=>p.units))];
   if(!types.includes(units))units=types[0];
   const selected=all.filter(p=>p.units===units);
   const pos=selected.find(z=>z.key===measure)||selected[0];
   const used=rows[row],w=Math.max(7,Math.min(52,870/n)),h=Math.max(18,Math.min(44,520/selected.length));
   const W=w*n,margin=225,high=Math.max(1,nmax(selected.map(m=>m.observed?.[1]??0)));
   let art=cap(0,-24,'ТОЧКА · '+units)+cap(margin,-24,'НОМЕР СОСТОЯНИЯ')+cap(margin+W+132,-24,'№ '+row,'end');
   const bads=new Set(d.dc.issues.map(x=>x.key+'@'+x.row));
   for(let j=0;j<n;j++){
     if(j%Math.ceil(29/w)===0)art+=mono(margin+w*(j+.5),-5,j,j===row?warn:lo,'middle',11.4)
   }
   selected.forEach((m,i)=>{
     const cy=i*h+h/2,values=rows.map(p=>p[m.key]),active=pos.key===m.key;
     art+=item('point',i,mono(0,cy+4,crop(dcName(m.key),26),active?live:fg),dcName(m.key));
     values.forEach((val,j)=>{
       const x=margin+j*w,y=i*h,failed=bads.has(m.key+'@'+j);
       const tone=failed?bad:val==null?'var(--module)':Math.abs(val)<.00001?'var(--empty)':live;
       const op=failed||!val?1:.14+.84*Math.min(1,Math.abs(val/high));
       art+='<rect x="'+x+'" y="'+y+'" width="'+(w-1)+'" height="'+(h-2)+'" fill="'+tone+'" fill-opacity="'+op+'"/>';
       if(failed)art+=mono(x+w/2,cy+4,'!','var(--solid-ink)','middle',11)
     });
     art+=mono(margin+W+132,cy+4,fmt(used[m.key],3),active?live:lo,'end');
     if(active)art+=tile(-4,cy-h/2-1,margin+W+142,h,'none',live)
   });
   art+=rect(margin+row*w-1,-2,w+1,selected.length*h+1,0,'none',warn)+
     rect(margin,0,W,selected.length*h,0,'transparent','none','dc-hit');
   const coord=e=>{
     if(!e.target.classList.contains('dc-hit'))return [-1,-1];const rt=e.target.getBoundingClientRect();
     return [Math.floor((e.clientY-rt.y)*selected.length/rt.height),Math.floor((e.clientX-rt.x)*n/rt.width)]
   };
   const value=used[pos.key],id=pos.key.replace(/^coils\.|^poles\./,'').replace(/^outputs\./,'Y.');
   const annotate=(j,i)=>'№ '+j+' · '+dcName(selected[i].key)+' · '+fmt(rows[j][selected[i].key],6)+' '+units;
   return {art,id:'channels-'+v+units,title:dcName(pos.key),tools:options('unit',types.map(t=>[t,t==='мА'?'Токи · мА':'Напряжения · '+t]),units,'Единицы')+
       options('point',selected.map((t,i)=>[i,dcName(t.key)]),selected.indexOf(pos),'Точка')+options('dcRow',rows.map((r,i)=>[i,'№ '+i]),row,'Режим')+
       chip('Значение',fmt(value,5)+' '+units)+act('dcScheme','На схему →'),
     note:chip('Шкала','0 … '+fmt(high,3)+' '+units)+klegend([live,'Уровень'],[warn,'Режим'],[bad,'Нарушение']),
     pick:e=>{const [i,j]=coord(e);if(selected[i]&&rows[j]){row=j;measure=selected[i].key;Studio.inspect();return true}},
     hover:e=>{const [i,j]=coord(e);if(selected[i]&&rows[j])tooltip(e,annotate(j,i));else resetTip()},
     command:(k,x)=>{
       if(k==='unit'){units=x;display()}
       if(k==='point'){measure=selected[+x].key;Studio.inspect()}
       if(k==='dcRow'){row=+x;display()}
       if(k==='dcScheme'){if(id==='rail'||id==='feed')runUI('rowDiagram',row);else runUI('el',id)}
       if(k==='individual'){dcKey=pos.key;powerMode='steady';runUI('go','power')}
     },
     details:()=>pad(title(dcName(pos.key))+kv('Режим № '+row,fmt(value,6)+' '+units)+kv('Расчёт',span(pos.calculated)+' '+units)+kv('Модель',span(pos.observed)+' '+units)+
       kv('Нарушений',pos.issues)+kv('Максимум','№ '+pos.worst_row)+act('individual','График по режимам')+act('dcScheme','На схему →'))+txtReq(D.supply.ref)}
 }
 function margins(){
   const dc=d.dc.matrix.find(m=>m.key==='feed'),p=d.transfers?.switching?.peak,b=d.separation?.supply,s=D.supply;
   const list=[],add=(id,name,val,lim,unit,kind,desc)=>{
     if(Number.isFinite(val)&&Number.isFinite(lim)&&lim>0)list.push({id,name,val,lim,unit,kind,desc})
   };
   add('steady','Установившийся ток',dc?.observed?.[1],s.limit_ma,'мА','Модель','Наибольший ток при постоянных состояниях входов.');
   add('peak','Переключение',p?.ma,s.limit_ma,'мА','Модель','Пик при смене входов и подаче питания. Только для рассчитанных случаев.');
   add('probe','Разброс времени',b?.probe_peak_ma,b?.limit_ma,'мА','Опыты','Наибольший ток в выборке опытов с разбросом момента изменения входов.');
   add('bound','Верхняя граница',b?.upper_ma,b?.limit_ma,'мА','Оценка','Консервативная оценка. Превышение оценки само по себе не подтверждает перегрузку.');
   add('width','Ширина аппаратов',q?.metrics?.width,s.width_mm,'мм','Размер','Сумма ширин аппаратов выбранного варианта в расчётной модели.');
   if(!list.length)return {art:T(0,0,'Нет заданных пределов'),details:()=>txtReq(s.ref)};
   const current=list.find(r=>r.id===limPick)||list.find(r=>r.val>r.lim&&r.id!=='bound')||list.find(r=>r.id==='bound')||list[0];
   const scale=Math.max(1.1,nmax(list.map(z=>z.val/z.lim))*1.05),W=450/scale;
   let art=cap(0,-30,'ВЕЛИЧИНА')+cap(245,-30,'ДОЛЯ ПРЕДЕЛА')+cap(814,-30,'ЗНАЧЕНИЕ','end')+cap(922,-30,'ПРЕДЕЛ','end')+cap(1065,-30,'ЗАПАС','end');
   list.forEach((r,i)=>{
     const y=i*84,use=r.val/r.lim,delta=r.lim-r.val;
     const color=delta<0?(r.id==='bound'?warn:bad):use>.95?warn:live;
     let a=tile(-12,y-6,1092,72,r===current?'var(--module)':paper,r===current?live:edge);
     a+=T(0,y+21,r.name,14,fg,'start',580)+cap(0,y+42,r.kind+' · '+r.unit);
     a+=rect(245,y+18,450,16,0,ground,'none')+rect(245,y+18,W*use,16,0,color,'none')+
         line(245+W,y+10,245+W,y+44,fg,1.5)+mono(245,y+52,fmt(100*use,2)+' %',color,'start',12);
     a+=mono(814,y+31,fmt(r.val,3),fg,'end',15)+mono(922,y+31,fmt(r.lim,3),lo,'end',15)+
         mono(1065,y+31,(delta>0?'+':'')+fmt(delta,4),color,'end',15);
     art+=item('limit',r.id,a,r.desc)
   });
   return {art,id:'limits-'+v,title:current.name,tools:chip('Источник',fmt(s.mv/1000)+' В')+chip('Предел',fmt(s.limit_ma)+' мА')+
     button('req',s.ref,s.ref)+gap+act('locate','Открыть точку →'),
     note:klegend([live,'До 95 %'],[warn,'Близко / оценка'],[bad,'Превышение']),
     command:(k,x)=>{
       if(k==='limit'){limPick=x;Studio.inspect()}
       if(k!=='locate')return;
       if(current.id==='peak'){setCurve(p.start,p.end,p.corner);chartKey='';runUI('go','pulse')}
       else if(current.id==='steady'){units=dc.units;measure=dc.key;row=dc.worst_row;runUI('go','channels')}
       else if(current.id==='width'){view='rack';runUI('go','circuit')}
       else {limPick=current.id;Studio.inspect()}
     },
     details:()=>pad(title(current.name)+kv('Результат',fmt(current.val,6)+' '+current.unit)+kv('Предел',fmt(current.lim)+' '+current.unit)+kv('Разность',fmt(current.lim-current.val,6)+' '+current.unit)+
       '<p>'+H(current.desc)+'</p>'+(current.id==='peak'?kv('Переход',starters(p))+kv('Момент',fmt(p.at_us/1000)+' мс'):'')+
       (!['probe','bound'].includes(current.id)?act('locate','Открыть точку →'):''))+
       (['bound','probe'].includes(current.id)?boundPanel(b):'')+txtReq(s.ref)}
 }

 const decisions={timing:'Задержки',hardware:'Комплект',replace_principle:'Другой принцип',reuse:'Повторное использование',stop:'Повтор запрещён',identical:'Та же схема',retry:'Повтор',first:'Первый расчёт'};
 const shownName=(a)=>decisions[a]||a||'—';
 const stagesFor=(c,key)=>R[c?.stages?.[key]];
 function focusCase(id){
   if(id!==v)useVariant(id);
   element='';motion=null;Studio.inspect()
 }
 const goCase=(id,target='search')=>{if(id!==v)useVariant(id);runUI('go',target)};
 const caseNotes=(c)=>c?pad(title(short(c.id)+' · '+word(c.state))+kv('Способ',textMethod(c))+kv('Реле',c.metrics?.housings)+kv('Контакты',c.metrics?.contacts)+
   kv('Ширина, мм',fmt(c.metrics?.width))+kv('Катушки, мА',fmt(c.metrics?.coil_ma))+kv('Пик, мА',fmt(stagesFor(c,'transfers')?.switching?.peak?.ma))+
   (c.issues||[]).slice(0,4).map(x=>'<p>'+H(cause(x))+'</p>').join('')+
   '<div class="pills">'+button('jump',c.id,'Дерево','link')+(c.stages?button('diagram',c.id,'Схема','link'):'')+'</div>'):'';
 let axis='coil_ma',tradeFilter='tested',reasonIndex=0,markReq='';
 function trade(){
   const axes={coil_ma:'Катушки · мА',peak:'Пик тока · мА',contacts:'Контакты',housings:'Реле'};
   const value=c=>axis==='peak'?stagesFor(c,'transfers')?.switching?.peak?.ma:c.metrics?.[axis];
   const all=C.filter(c=>Number.isFinite(c.metrics?.width)&&Number.isFinite(value(c)));
   const list=all.filter(c=>tradeFilter==='all'||c.stages);
   const tools=options('axis',Object.entries(axes),axis,'Вертикальная ось')+options('tradeFilter',[['tested','С расчётом'],['all','Включая пропуски']],tradeFilter,'Испытания')+
      chip('Варианты',list.length+' / '+C.length)+(q?chip('Выбран',short(q.id)):'');
   const action=(k,x)=>{
     if(k==='axis'){axis=x;display()}
     if(k==='tradeFilter'){tradeFilter=x;display()}
     if(k==='case')focusCase(x)
   };
   if(!list.length)return {art:T(0,0,'Нет сохранённых значений в выборке',15,lo),tools,command:action,details:()=>caseNotes(q)||pad('Нет сравнимых данных')};
   const objs=list.map(c=>({c,x:c.metrics.width,y:value(c)}));
   const limitX=D.supply?.width_mm,limitY=axis==='peak'?D.supply?.limit_ma:null;
   const range=(list,bound)=>{
     const a=nmin(list),b=nmax(list),w=Math.max(1,b-a);
     const include=Number.isFinite(bound)&&bound>a-w*.2&&bound<b+w*.42;
     const min=Math.max(0,a-w*.16),max=(include?Math.max(bound,b):b)+w*.14;
     return {min,max,include}
   };
   const a=range(objs.map(e=>e.x),limitX),b=range(objs.map(e=>e.y),limitY);
   const X=x=>74+(x-a.min)*819/(a.max-a.min),Y=y=>481-(y-b.min)*447/(b.max-b.min);
   let art=cap(74,9,axes[axis].toUpperCase())+cap(893,533,'ШИРИНА · мм','end'),overlay='';
   for(let i=0;i<=5;i++){
     const xx=a.min+(a.max-a.min)*i/5,yy=b.min+(b.max-b.min)*i/5;
     art+=rule(X(xx),34,X(xx),481)+rule(74,Y(yy),893,Y(yy))+mono(X(xx),504,fmt(xx,1),lo,'middle',11.7)+mono(60,Y(yy)+4,fmt(yy,1),lo,'end',11.7)
   }
   if(a.include)art+=line(X(limitX),32,X(limitX),483,bad,1.3,'stroke-dasharray="5 4"')+mono(X(limitX),18,fmt(limitX)+' мм',bad,'middle',12);
   if(b.include)art+=line(74,Y(limitY),893,Y(limitY),bad,1.3,'stroke-dasharray="5 4"')+mono(903,Y(limitY)+4,fmt(limitY),bad);
   const buckets=new Map();
   for(const t of objs){const label=t.x+'/'+t.y;const matches=buckets.get(label)||[];matches.push(t.c);buckets.set(label,matches)}
   const seen=[];
   const chosen=objs.find(t=>t.c.id===v);
   if(chosen)art+=rule(74,Y(chosen.y),X(chosen.x),Y(chosen.y),live)+rule(X(chosen.x),Y(chosen.y),X(chosen.x),481,live);
   const points=[...buckets.values()].map(group=>({group,x:X(group[0].metrics.width),y:Y(value(group[0]))}));
   for(const {group,x,y} of points){
     const i=group.findIndex(c=>c.id===v),here=i>=0,cur=group[Math.max(0,i)],next=group[(i+1)%group.length];
     const cc=col(cur.state),text=short(cur.id)+(group.length>1?' +'+(group.length-1):'');
     const desc=group.map(t=>short(t.id)+' · '+word(t.state)).join(' / ')+' · '+fmt(cur.metrics.width)+' мм · '+fmt(value(cur));
     const glyph=cur.state==='passed'?'<path d="M'+x+' '+(y-8)+'l8 8 -8 8 -8 -8Z" fill="'+cc+'"/>':cur.state==='skipped'?rect(x-5,y-5,10,10,0,ground,cc):cur.state==='rejected'?line(x-4,y-4,x+4,y+4,cc,2.3)+line(x+4,y-4,x-4,y+4,cc,2.3):dot(x,y,5.7,cc);
     let g=glyph+dot(x,y,11,'transparent')+(here?'<circle cx="'+x+'" cy="'+y+'" r="12" fill="none" stroke="'+live+'" stroke-width="1.8"/>':'');
     let lx,ly;const width=text.length*7.7+4;
     for(const [dx,dy]of [[15,-8],[15,16],[-width-15,-8],[-width-15,16],[12,-29],[-width-12,35],[12,35],[15,-51],[-width-15,-51]]){
       const X0=x+dx,Y0=y+dy;if(X0<66||X0+width>934||Y0<26||Y0>484)continue;
       if(seen.some(([l,t,w])=>Math.abs(t-Y0)<17&&X0<l+w+4&&X0+width>l-4))continue;
       if(points.some(p=>p.x>=X0-10&&p.x<=X0+width+10&&Math.abs(p.y-Y0+4)<15))continue;
       lx=X0;ly=Y0;seen.push([lx,ly,width]);break
     }
     if(lx!=null)g+=(Math.abs(y-ly)>18?rule(x,y,lx<x?lx+width:lx,ly-5,wire):'')+mono(lx,ly,text,here?live:fg,'start',12.6);
     overlay+=item('case',next.id,g,desc)
   }
   return {art:art+overlay,id:'trade-'+axis+tradeFilter,title:'Подбор · '+short(v),tools,
     note:klegend([ok,'Прошёл'],[bad,'Отклонён'],[warn,'Открыто'],[lo,'Пропуск']),command:action,
     details:()=>caseNotes(q)+pad(title('Совпадающие точки')+'<p>Нажмите точку повторно для следующего варианта с теми же координатами.</p>'+
       (chosen?buckets.get(chosen.x+'/'+chosen.y).map(c=>act('case',short(c.id),c.id)).join(' '):'Выбранный вариант вне выборки')+
       '<p>Число после плюса показывает, сколько ещё вариантов находится в этой точке. Пропуск не является проверкой.</p>')}
 }
 function reasons(){
   const list=C.filter(z=>z.decision?.action),c=list.find(z=>z.id===v)||list[0],r=c.decision,checks=r.checks||[];
   if(!checks[reasonIndex])reasonIndex=0;
   const detailed=checks[reasonIndex]||r,h=38;
   let art=cap(0,-22,'ВАРИАНТЫ · ПОРЯДОК ПОИСКА');
   const cols=Math.min(6,Math.max(1,Math.ceil(Math.sqrt(list.length))));
   list.forEach((n,i)=>{
     const x=58*(i%cols),y=52*Math.floor(i/cols);
     const cc=n.state==='skipped'?lo:col(n.state);
     art+=item('target',n.id,tile(x,y,51,42,n.id===c.id?cold:paper,n.id===c.id?live:edge)+mono(x+25,y+19,short(n.id),cc,'middle')+
       T(x+25,y+34,({stop:'стоп',retry:'повтор',identical:'копия',first:'старт'})[n.decision.action]||'·',10.6,lo),short(n.id)+' · '+word(n.state))
   });
   art+=mono(390,-22,short(c.id)+'   '+shownName(r.action),live)+cap(508,10,'ПРИЧИНА')+cap(799,10,'ИЗМЕНЕНИЕ');
   const rows=checks.length?checks:[r];
   for(const [i,e] of rows.entries()){
     const y=23+i*h,cc=e.action==='stop'?warn:e.action==='first'?lo:live;
     const key=e.previous?short(e.previous):'—',txt=e.label?causeName(e.label):e.action==='first'?'Начальная ветвь':word(c.state);
     const msg=e.reason?why[e.reason]||e.reason:shownName(e.action);
     art+=item('reason',i,tile(385,y,657,h-3,i===reasonIndex?'var(--module)':paper,i===reasonIndex?cc:edge)+
       mono(400,y+22,crop(key,10),lo)+line(458,y+17,487,y+17,cc)+dot(487,y+17,3,cc)+
       T(508,y+22,crop(txt,37),12.4,fg,'start')+T(797,y+22,crop(msg,33),12.4,cc,'start'),key+' · '+txt+' · '+msg)
   }
   if(!checks.length&&r.attempts?.length){
     let start=391;for(const prior of r.attempts){art+=clickable('jump',prior,tile(start,98,100,42,paper,wire)+mono(start+50,124,short(prior),fg,'middle'),prior);start+=122}
     art+=mono(390,82,'Предыдущие попытки',lo);
   }
   return {art,id:'reason-'+c.id,title:short(c.id)+' · '+shownName(detailed.action),tools:chip('Поиск',list.length)+
     chip('Остановлено',list.filter(n=>n.decision.action==='stop').length)+chip('Сверок у '+short(c.id),checks.length)+button('jump',c.id,'К ветви →'),
     note:'Нажмите вариант и причину',command:(k,x)=>{if(k==='target'){reasonIndex=0;focusCase(x)}if(k==='reason'){reasonIndex=+x;Studio.inspect()}},
     details:()=>pad(title(short(c.id)+' · '+shownName(detailed.action))+(detailed.label?kv('Причина',causeName(detailed.label)):'')+
        (detailed.previous?jumpPrior(detailed.previous,detailed.previous_key):'')+
        (detailed.effect?changedBasis(detailed):'')+attemptNote(c))+caseNotes(c)}
 }
 const codeOf=(c,id)=>R[c.proof]?.[id]?.state;
 const symbolFor=(state,x,y,w,h,on=false)=>{
   const fill=state==='passed'?valid:state==='failed'||state==='rejected'?risk:state==='open'?hot:paper;
   return tile(x,y,w,h,fill,on?live:edge)+mono(x+w/2,y+h/2+4.4,faces[state]||'·',col(state),'middle',14)
 };
 function outcomes(){
   const refs=D.active,W=Math.max(27,Math.min(49,815/refs.length)),h=Math.max(19,Math.min(34,620/C.length));
   if(!refs.includes(markReq))markReq=refs.find(id=>proof[id]?.state==='failed')||D.supply?.ref||refs[0];
   if(!refs.includes(markReq))markReq=refs[0];
   let art=cap(0,-18,'ВАРИАНТ')+cap(108+refs.length*W,-18,'ИТОГ');
   refs.forEach((id,i)=>{
     const x=92+(i+.5)*W;
     art+=clickable('req',id,'<g transform="translate('+x+' -7) rotate(-54)">'+mono(0,0,crop(id,16),id===markReq?live:lo,'start',11.2)+'</g>',D.history[id]?.text)
   });
   C.forEach((c,j)=>{
     const y=h*j,sel=c.id===v;
     art+=item('target',c.id,tile(0,y,82,h-2,sel?cold:paper,sel?live:edge)+mono(41,y+h/2+3,short(c.id),sel?live:fg,'middle',12),word(c.state));
     for(const [i,id] of refs.entries()){
       const state=codeOf(c,id);
       art+=item('cell',j+','+i,symbolFor(state,92+W*i,y,W-2,h-2,sel&&markReq===id),short(c.id)+' · '+id+' · '+word(state))
     }
     art+=T(108+W*refs.length,y+h/2+3,word(c.state),12,col(c.state),'start')
   });
   const s=proof[markReq]?.state,obs=stagesFor(q,'transfers')?.switching?.issues?.find(i=>i.ref===markReq);
   return {art,id:'outcomes',title:short(v)+' · '+markReq,tools:chip('Варианты',C.length)+chip('Требования',refs.length)+chip('Без протокола',C.filter(c=>!R[c.proof]).length)+
     gap+button('req',markReq,markReq)+(obs?act('offence','Нарушение →'):''),
     note:klegend([ok,'Прошло'],[bad,'Нарушение'],[warn,'Открыто'],[lo,'Нет проверки']),
     command:(k,x)=>{if(k==='target')focusCase(x);
       if(k==='cell'){const [j,i]=x.split(',').map(Number);markReq=refs[i];focusCase(C[j].id)}
       if(k==='offence'&&obs){setCurve(obs.start,obs.end,obs.corner);chartKey='';runUI('go','pulse')}},
     details:()=>pad(title(markReq+' · '+word(s))+
      (obs?kv('Переход',starters(obs))+kv('Момент',fmt(obs.at_us/1000)+' мс')+act('offence','К измерению →'):'')+
      (q?.state==='skipped'?attemptNote(q):'')+kv('Функции',(D.bindings[markReq]||[]).join(', ')))+txtReq(markReq)+caseNotes(q)}
 }

 let coverOut='',sourceMode='logic',impactKey='',impactOut='',example=0;
 function coverage(){
   const targets=D.order,refs=D.active,W=Math.min(136,Math.max(54,660/targets.length)),h=37;
   const match=(r,k)=>(D.bindings[r]||[]).includes(k);
   const chosen=refs.includes(markReq)?markReq:refs.includes(req)?req:refs.find(r=>proof[r]?.state==='failed')||refs[0];
   if(!match(chosen,coverOut))coverOut=targets.find(k=>match(chosen,k))||'';
   let art=cap(0,-15,'ТРЕБОВАНИЕ')+cap(133,-15,'КРИТЕРИЙ')+cap(341+targets.length*W,-15,'ПРОВЕРКА');
   const totals=targets.map(()=>0);
   targets.forEach((k,j)=>{art+=clickable('func',k,mono(320+(j+.5)*W,-15,crop(k,Math.floor((W-10)/7.5)),k===coverOut?live:fg,'middle'),D.logic[k]?.title||k)});
   refs.forEach((id,i)=>{
     const rec=D.history[id]||{},state=proof[id]?.state,y=h*i,kind=recordsNames[rec.check?.kind]||rec.check?.kind||'—';
     const on=chosen===id;
     art+=clickable('req',id,tile(-8,y,320,h-3,on?cold:paper,on?live:edge)+mono(4,y+21,crop(id,14),on?live:fg)+T(132,y+21,crop(kind,21),12.5,lo,'start'),rec.text||id);
     targets.forEach((k,j)=>{
       const x=320+j*W,yes=match(id,k),direct=(D.logic[k]?.refs||[]).includes(id);
       if(yes)totals[j]++;
       const small=tile(x,y,W-3,h-3,yes?cold:paper,on&&k===coverOut?warn:edge);
       const mark=direct?dot(x+W/2-2,y+17,5.6,live):yes?'<circle cx="'+(x+W/2-2)+'" cy="'+(y+17)+'" r="5" fill="none" stroke="'+live+'" stroke-width="1.8"/>':'';
       art+=yes||direct?item('binding',i+','+j,small+mark,id+' → '+k+(direct?' · Ссылка формулы':' · Затрагивает функцию')):small
     });
     art+=T(341+targets.length*W,y+21,word(state),12.5,col(state),'start')
   });
   targets.forEach((k,i)=>{art+=mono(320+(i+.5)*W,h*refs.length+18,totals[i],lo,'middle')});
   const ref=D.history[chosen]||{},bound=D.bindings[chosen]||[],cells=net?.contacts?.filter(c=>c.owner===coverOut)||[];
   return {art,id:'bindings',title:chosen+(coverOut?' → '+coverOut:''),tools:chip('Действуют',refs.length)+chip('Функции',targets.length)+chip('Привязки',totals.reduce((a,b)=>a+b,0))+
       gap+button('req',chosen,'Основание')+(coverOut?button('func',coverOut,'Формула'):'')+(net&&coverOut?button('el','Y.'+coverOut,'На схему →'):''),
     note:'● Ссылка формулы　 ○ Затрагивает функцию　 Итог по требованию',
     command:(k,x)=>{if(k==='binding'){const [i,j]=x.split(',').map(Number);markReq=refs[i];coverOut=targets[j];Studio.inspect()}},
     details:()=>txtReq(chosen)+pad(title('Проверка требования')+kv('Итог',word(proof[chosen]?.state))+kv('Затронуто',bound.join(', ')||'Нет привязки')+
      (coverOut?formulaLinks(coverOut):'')+'<div class="pills">'+cells.map(c=>button('el',c.id,c.id,'link')).join('')+'</div>')+
      (ref.check?.expr?pad(title('Критерий')+'<div class="code">'+H(ref.check.expr)+'</div>'):'')}
 }
 // Match only recorded feasible rows. An exclusive selector is one change even if two bits flip.
 const inputComparisons=(()=>{
   let saved;
   return ()=>{
     if(saved)return saved;
     const groups=[],used=new Set();
     for(const s of D.selectors||[]){
       const keys=s.signals.filter(k=>D.inputs.includes(k));
       if(keys.length>1){groups.push({keys,ref:s.ref});keys.forEach(k=>used.add(k))}
     }
     for(const k of D.inputs)if(!used.has(k))groups.push({keys:[k]});
     for(const g of groups){
       const other=D.inputs.filter(t=>!g.keys.includes(t)),buckets=new Map();
       F.rows.forEach((z,i)=>{
         const key=other.map(k=>Number(z.inputs[k])).join(',');
         if(!buckets.has(key))buckets.set(key,[]);
         buckets.get(key).push(i)
       });
       g.list=[];
       for(const list of buckets.values())for(let i=0;i<list.length;i++)for(let j=i+1;j<list.length;j++){
          const a=list[i],b=list[j];if(g.keys.some(k=>F.rows[a].inputs[k]!==F.rows[b].inputs[k]))g.list.push([a,b])
       }
       g.id=g.keys.join(' / ')
     }
     saved=groups;return saved
   }
 })();
 function impact(){
   if(!net)sourceMode='logic';
   const groups=inputComparisons(),outs=D.order,w=Math.min(144,Math.max(79,740/outs.length)),h=62;
   const rows=sourceMode==='logic'?F.rows.map(r=>r.actual):d.continuity.normal.map(z=>z.outputs);
   const sel=groups.find(g=>g.id===impactKey)||groups.find(z=>z.keys.includes('STOP'))||groups[0];
   const target=outs.includes(impactOut)?impactOut:outs.includes('RUN')?'RUN':outs[0];
   let art=cap(0,-20,'ИЗМЕНЁННЫЙ ВХОД')+cap(222+w*outs.length,-20,'ПАР');
   outs.forEach((s,j)=>art+=mono(202+(j+.5)*w,-20,crop(s,Math.floor((w-10)/8)),s===target?live:fg,'middle'));
   const matches=(g,k)=>g.list.filter(([a,b])=>rows[a]?.[k]!=null&&rows[b]?.[k]!=null&&rows[a][k]!==rows[b][k]);
   groups.forEach((g,i)=>{
     const y=i*h,n=g.list.length;
     const heading=mono(0,y+33,crop(g.id,23),g===sel?live:fg);
     art+=g.ref?clickable('req',g.ref,heading,D.history[g.ref]?.text):heading;
     art+=mono(222+w*outs.length,y+33,n,lo);
     outs.forEach((k,j)=>{
       const x=202+j*w,val=matches(g,k).length;
       const selected=g===sel&&k===target;
       const body=tile(x,y,w-5,h-5,val?cold:paper,selected?warn:edge)+mono(x+(w-5)/2,y+30,n?val:'—',val?live:lo,'middle',16)+
          (n&&val?rect(x+7,y+h-14,(w-19)*val/n,3,0,live,'none'):'');
       art+=item('effect',i+','+j,body,g.id+' → '+k+' · '+val+' / '+n)
     })
   });
   const changes=matches(sel,target),cases=changes.length?changes:sel.list;
   if(!cases[example])example=0;
   const ex=cases[example],height=h*groups.length;
   if(ex){
     const [a,b]=ex,signals=sel.keys.concat(outs),space=Math.max(73,Math.min(124,(w*outs.length+95)/signals.length));
     art+=cap(0,height+37,changes.length?'ПРИМЕР ИЗМЕНЕНИЯ':'ПРИМЕР БЕЗ СМЕНЫ');
     signals.forEach((k,j)=>{
       const x=202+j*space;
       art+=mono(x+space/2,height+37,crop(k,Math.floor((space-6)/8)),k===target?live:lo,'middle',12);
       for(const [index,n]of [a,b].entries()){
         const y=height+49+index*36;
         const val=j<sel.keys.length?F.rows[n].inputs[k]:rows[n][k];
         art+=tile(x,y,space-4,32,val?cold:paper,k===target?warn:edge)+mono(x+space/2,y+21,val==null?'—':Number(val),val?live:lo,'middle')
       }
     });
     [a,b].forEach((n,i)=>{const yy=height+49+i*36;
       const tag=mono(0,yy+20,'№ '+n+(net?'  →':''),net?live:lo);
       art+=net?clickable('rowDiagram',n,tag,'Состояние '+n):tag})
   }
   return {art,id:'impact-'+sourceMode,title:sel.id+' → '+target,tools:(net?options('src',[['logic','Формулы'],['net','Цепи']],sourceMode,'Источники'):'')+
       chip('Изменение',changes.length+' / '+sel.list.length)+(ex?options('example',cases.map(([a,b],i)=>[i,'№ '+a+' → '+b]),example,'Пара состояний'):'')+
       (ex&&d.transfers?.index?.length?act('transition','Переход →'):''),
     note:'Пары допустимых состояний с изменением одного входа или положения переключателя',
     command:(k,x)=>{
       if(k==='src'){sourceMode=x;example=0;display()}
       if(k==='example'){example=+x;display()}
       if(k==='effect'){const [i,j]=x.split(',').map(Number);impactKey=groups[i].id;impactOut=outs[j];example=0;display()}
       if(k==='transition'&&ex){corner=0;runUI('pair',ex.join(','))}
     },
     details:()=>pad(title('Чувствительность выхода')+kv('Вход',sel.id)+kv('Выход',target)+kv('Различий',changes.length)+kv('Допустимых пар',sel.list.length)+
       '<p>Остальные входы в паре совпадают. Прочерк означает отсутствие допустимой пары. Анализ относится к установившимся состояниям.</p>'+formulaLinks(target)+
       (net&&ex?ex.map(n=>button('rowDiagram',n,'№ '+n+' на схеме','link')).join(' '):''))+(sel.ref?txtReq(sel.ref):'')}
 }
 let oldId='',newId='',onlyChanges=true,deviceId='';
 function replacement(){
   const list=C.filter(n=>n.stages&&R[n.pack]?.net);
   if(!list.some(n=>n.id===newId))newId=list.some(n=>n.id===v)?v:list[0].id;
   if(!list.some(n=>n.id===oldId))oldId=(list.find(n=>n.id!==newId&&stagesFor(n,'transfers')?.switching?.issues?.length)||list.find(n=>n.id!==newId))?.id||list[0].id;
   const leftCase=list.find(n=>n.id===oldId),rightCase=list.find(n=>n.id===newId);
   const a=R[leftCase.pack].net,b=R[rightCase.pack].net;
   const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
   const layout=(g,id)=>{const device=g.devices[id];if(!device)return null;
     return {code:device.code,drive:device.drive,coil:device.coil,pins:device.pins,contacts:g.contacts.filter(c=>c.relay===id).map(c=>[c.group,c.kind,c.pins,c.owner,c.left,c.right]).sort((x,y)=>x[0]-y[0])}
   };
   const diffs=[...new Set([...Object.keys(a.devices),...Object.keys(b.devices)])].sort().map(id=>{
     const u=layout(a,id),t=layout(b,id);
     const kind=!u?'Добавлено':!t?'Убрано':u.code!==t.code?'Другой тип':!same(u,t)?'Подключение':'Совпадает';
     return {id,u,t,kind}
   });
   const relevant=diffs.filter(x=>x.kind!=='Совпадает');
   const lines=onlyChanges?relevant:diffs,chosen=lines.find(x=>x.id===deviceId)||lines[0];
   const heading=(x,n)=>mono(x,-22,short(n.id)+'   '+fmt(n.metrics.width)+' мм   '+fmt(n.metrics.coil_ma)+' мА',live);
   let art=cap(0,-22,'ПОЗИЦИЯ')+heading(160,leftCase)+heading(565,rightCase);
   lines.forEach((r,i)=>{
     const y=i*40;
     const cells=(x,z)=>{
       if(!z)return mono(x,y+22,'—',lo);
       return mono(x,y+22,crop(z.code,10),fg)+mono(x+80,y+22,crop(z.contacts.map(c=>c[3]).join(' · '),23),lo,'start',12)
     };
     const base=tile(-7,y,851,36,chosen===r?cold:paper,chosen===r?live:edge)+mono(0,y+22,crop(r.id,16),fg)+cells(160,r.u)+cells(565,r.t)+
       T(488,y+22,r.kind,12,r.kind==='Совпадает'?lo:r.kind==='Добавлено'?ok:r.kind==='Убрано'?warn:live,'middle',570);
     art+=item('device',r.id,base,r.id+' · '+r.kind)
   });
   if(!lines.length)art+=T(420,50,'Назначения реле совпадают',17,lo);
   const opts=list.map(c=>[c.id,short(c.id)]);
   const about=(z,c)=>z?pad(title(short(c.id)+' · '+z.code)+kv('Катушка',z.coil.join(' → '))+kv('Выводы',z.pins)+
     z.contacts.map(([j,k,h,o,l,r])=>kv(o+' · '+(k==='no'?'НО':'НЗ')+' '+h.join('–'),l+' → '+r)).join('')+
     act('visit','На схему '+short(c.id),c.id)):'';
   return {art,id:'replace-'+oldId+newId+onlyChanges,title:chosen?.id||'Сравнение групп',
     tools:options('old',opts,oldId,'Исходный вариант')+' → '+options('new',opts,newId,'Второй вариант')+act('filter',onlyChanges?'Все реле':'Различия')+chip('Различаются',relevant.length+' / '+diffs.length),
     note:'Сопоставление по позиции, типу, катушке и выводам',
     command:(k,x)=>{
       if(k==='device'){deviceId=x;Studio.inspect();return}
       if(k==='visit'){useVariant(x);view='line';element='';runUI('el',chosen.id);return}
       if(k==='old')oldId=x;else if(k==='new')newId=x;else if(k==='filter')onlyChanges=!onlyChanges;else return;display()
     },
     details:()=>pad(title('Сравнение двух вариантов')+kv('Изменено позиций',relevant.length)+'<p>Сопоставлены обозначения внутри двух вариантов. Сравнение не устанавливает последовательность замен.</p>')+
       (chosen?about(chosen.u,leftCase)+about(chosen.t,rightCase):'')}
 }
 const views={terminals:terminalMap,contacts:contactMap,links,scope,windows,pulse,channels,margins,trade,reasons,outcomes,coverage,impact,replacement};
 function showStartup(address){
   const found=d.waves?.cases?.findIndex(w=>w.row===address)??-1;
   if(found<0){runUI('go','scope');return}
   const idx=d.waves.cases[found].corner;
   const c=d.transfers?.switching?.curves?.find(t=>t.start===address&&t.end===address&&t.corner===idx);
   if(c){frameLink(c,0,'scope');scopeKey='';seekMs=0}
   else runUI('moment',found+'@0@')
 }
 function resumeAt(origin,ms){
   if(origin==='scope'){scopeKey='';seekMs=ms}
   if(origin==='pulse'){
     const c=sourceWave();
     if(c){chartKey=[v,c.start,c.end,c.corner].join(':');sample=Math.max(0,c.points.findLastIndex(r=>r[0]<=Math.round(ms*1000)))}
   }
 }
 return {can,views,showStartup,resumeAt,focusUnit};
})();
