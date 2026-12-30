function stateChoice(indices){
  const ids=indices||F.rows.map((_,i)=>i);
  return choice('row',ids.map(i=>{
    const u=F.rows[i];
    return [i,'№ '+i+'   '+(Object.keys(u.inputs).filter(k=>u.inputs[k]).join(' · ')||'все 0')]
  }),row,'Входы')
}
function formulaLinks(out){
  const item=D.logic[out];if(!item)return '';
  return `<h2>${H(item.title)}</h2><div class="code">${H(out+' = '+item.expr)}</div><div class="pills" style="margin-top:8px">${item.refs.map(r=>button('req',r,r,'compact')).join('')}</div>`
}
function overviewPanel(){
  const metrics=q.metrics,tc=d.transfers,dc=d.dc.matrix.find(c=>c.key==='feed');
  let feed=Object.entries(net.feeds||{}).map(([k,v])=>v+' → '+k).join(', ');
  let w=tc?.state==='complete'?`${fmt(tc.count)} смен входов · ${fmt(tc.violations)} нарушений`:'Остановлен до полной проверки переходов';
  let lead=`<div class="between">${verdict(q.state)}${q.id===S.leader?badge('Выбран','blue'):''}</div>`+
    grid(stat('Реле',metrics.housings),stat('Группы',metrics.contacts),stat('Ширина',fmt(metrics.width)+' мм'),stat(tc.switching?'Пик при смене':'Пик без смены',fmt(tc.switching?.peak?.ma??dc?.observed?.[1],2)+' мА',tc.switching?.peak?.reserve_ma<0?'inkbad':''));
  if(feed)lead+=label('Общее питание')+`<div class="note mono">${H(feed)}</div>`;
  lead+=`<div class="keyline"><span>Входы / выходы</span><b>${D.inputs.length} / ${D.order.length}</b></div>`+
        kv('Состояния',d.continuity.normal.length)+kv('Одиночные отказы',fmt(d.continuity.tests))+
        `<p class="sub">${H(w)}</p>`;
  if(q.audit?.protected?.length)lead+=button('go','faults','Какие контакты разделены','link');
  if(q.issues.length)lead+=flag(cause(q.issues[0]),'danger');
  if(q.margin_us===0)lead+=flag('Граница 0 мс. Есть одновременные события. Нужна проверка разброса задержек.');
  if(q.warnings)lead+=button('go','transfer',fmt(q.warnings)+' предупреждений по времени','link');
  const devices=Object.values(net.devices).map(t=>tr([button('el',t.id,t.id,'link'),H(t.code),t.uses.length+' / '+D.cards[t.code].groups.length],'el',t.id)).join('');
  return pad(lead)+pad(button('go','search','Выбор варианта')+' '+button('go','ledger','Требования'))+
    `<div data-reading="Аппараты и группы">${table(['Аппарат','Тип','Группы'],devices)}</div>`
}
// A shortest path demonstrates continuity. The drawing needs every closed parallel arm.
// A complete arm is shown only when its upstream feed and its own load are connected.
function conductingPaths(frame){
 const contacts=new Map(net.contacts.map(c=>[c.id,c]));
 function fold(node){
   if(typeof node==='string'){
     const pin=contacts.get(node);
     return pin&&frame.positions[pin.relay]===(pin.kind==='no')?node:null
   }
   const children=node.slice(1).map(fold);
   if(node[0]==='&'&&children.some(t=>t===null))return null;
   const on=children.filter(t=>t!==null);
   return !on.length?null:on.length===1?on[0]:[node[0],...on]
 }
 const paths=Object.create(null),active=new Set(),issues=[];
 const visit=k=>{
   if(Object.hasOwn(paths,k))return paths[k];
   paths[k]=null;
   const feed=net.feeds?.[k],parent=feed?visit(feed):'24V',tail=fold(net.shapes[k]);
   if(frame.powered!==false&&parent&&tail)paths[k]=feed?['&',parent,tail]:tail;
   if(!!paths[k]!==!!frame.outputs[k])issues.push(k);
   return paths[k]
 };
 function add(node){
   if(typeof node==='string')active.add(node);
   else if(node)node.slice(1).forEach(add)
 }
 for(const k of D.order)if(frame.outputs[k])add(visit(k));else visit(k);
 return {paths,active,issues}
}
function branchLabels(path){
 if(!path)return 'Нет проводящего пути';
 if(typeof path==='string'){
    const t=net.contacts.find(c=>c.id===path);
    return button('el',path,t.relay+'  '+t.pins.join('–'),'link',t.left+' → '+t.right)
 }
 const parts=path.slice(1).map(branchLabels);
 if(path[0]==='|')return '<span class="parallel-set">'+parts.map(p=>'<span>'+p+'</span>').join('')+'</span>';
 return parts.join('<span>→</span>')
}
function partPanel(id){
  const term=net.contacts.find(x=>x.id===id),ref=term?.relay||id;
  const dev=net.devices[ref],rowState=visibleCircuit();
  if(dev){
    const part=D.cards[dev.code];
    return pad(`<div class="between">${label('Аппарат')}</div><h2 class="mono">${H(ref)}</h2><b>${H(part.designation)}</b>
      <p>${H(part.article)}</p>${kv('Катушка · '+dev.pins,dev.coil.join(' → '))}${kv('Якорь',rowState.positions[ref]?'Притянут':'Отпущен')+(motion?kv('Питание катушки',rowState.energized[ref]?'Есть':'Снято'):'')}${kv('Срабатывание',(part.time_basis==='upper'?'до ':'')+span(part.on_ms||[part.operate_typ_ms,part.operate_typ_ms])+' мс')}
      ${kv('Отпускание',(part.time_basis==='upper'?'до ':'')+span(part.off_ms||[part.release_typ_ms,part.release_typ_ms])+' мс')}${kv('Занято групп',dev.uses.length+' из '+part.groups.length)}
      <hr>${dev.uses.map(u=>{const p=net.contacts.find(x=>x.id===u);return `<p>${button('el',u,p.pins.join('–')+' · '+(p.kind==='no'?'НО':'НЗ'),u===id?'compact active':'compact')} ${button('el','Y.'+p.owner,p.owner,'link')}</p><div class="mono">${H(p.left)} → ${H(p.right)}</div>`}).join('')}
      <hr>${button('deviceUnit',dev.id,'Катушка и все группы →','primary')} ${button('book',dev.code,'Карточка и исполнение','link')}`)+
      (term?pad(formulaLinks(term.owner)):'')
  }
  const n=id.replace(/^Y\./,'');
  if(!D.logic[n])return overviewPanel();
  const path=conductingPaths(rowState).paths[n],val=d.dc.readings[row]['outputs.'+n];
  return pad(`<div class="between">${label('Выход '+n)}</div>${formulaLinks(n)}<hr>
      ${kv(motion?'После установления':'Требуется',F.rows[row].expected[n]?'Включено':'Отключено')}${kv(motion?'В '+fmt(rowState.ms)+' мс':'Получено',rowState.outputs[n]?'Включено':'Отключено')}
      ${motion?'':kv('Напряжение',fmt(val/1000,4)+' В')}${kv('Функция',role[D.functions[n].role])}
      <hr>${label(motion?'Проводящие ветви в '+fmt(rowState.ms)+' мс':'Путь тока · № '+row)}
      <div class="current-path">${path?'24 В <span>→</span>'+branchLabels(path)+'<span>→</span>'+H(id):'Нет проводящего пути'}</div>
      <div class="items">${Devices.apparatusLink(Devices.load(n))+' '+button('go','faults','Отказы контактов')} ${button('pickFunction',n,'Проверки функции')}</div>`)
}
// Electrical input groups. Coils that share a drive are parallel loads, never a series chain.
function driveBank(width,dots,highlight,compact,ref,pitch=0){
 const groups=Devices.inputs.map(u=>({u,signals:u.signals||[u.signal]}));
 const devices=Object.values(net.devices).sort((a,b)=>a.slot-b.slot);
 for(const output of D.order)if(devices.some(k=>k.coil[0]==='Y.'+output))groups.push({output,signals:[output]});
 const inputs=dots.actual||F.rows[row].inputs;
 const rows=groups.map(g=>({...g,items:g.signals.map(n=>({n,devs:devices.filter(k=>k.coil[0]===(g.output?'Y.':'IN.')+n)}))}));
 const maxlen=Math.max(...devices.map(q=>q.id.length),8);
 const cols=Math.max(1,Math.min(rows.length,Math.floor((width-22)/Math.max(rows.some(g=>g.items.length>2)?250:180,maxlen*7.2+119)))),cw=(width-22)/cols;
 let top=34,art='';
 const pw=!ref&&dots.powered!==false;
 const gcol=pw?live:wire;
 const h=pitch||(compact?46:63);
 const terminal=(x,y,c)=>'<circle cx="'+x+'" cy="'+y+'" r="2.6" stroke="'+c+'" stroke-width="1.35" fill="var(--canvas)"/>';
 const source=Devices.source;
 if(source)art+=clickable('instrument',Devices.key(source),UGO.make('source',27,14,1.85,gcol)+txt(55,18,'24 В DC',13.5,gcol,'start',680,true)+
    txt(143,18,'до '+fmt(source.limit_ma)+' мА',12,muted,'start',520,true),source.ref+' · '+source.limit_ma+' мА');
 art+=txt(width-15,18,ref?'ИСХОДНЫЕ ПОЛОЖЕНИЯ':'ВХОДЫ И КАТУШКИ',12,muted,'end',610,true)+line(13,29,width-13,29,'var(--line)',1);
 for(let j=0;j<rows.length;j+=cols){
   const rowset=rows.slice(j,j+cols),height=h*Math.max(...rowset.map(g=>g.items.reduce((s,p)=>s+Math.max(1,p.devs.length),0)))+28;
   for(const [ix,g] of rowset.entries()){
     const multi=g.items.length>2;
     const x=11+cw*ix,y=top+height/2,coilX=x+cw-58,right=x+cw-14,bx=x+(multi?116:79),ax=x+(multi?21:36);
     const total=g.items.reduce((s,z)=>s+Math.max(z.devs.length,1),0);
     let slot=y-(total-1)*h/2;
     const labels=g.items.map(t=>{const n=Math.max(t.devs.length,1),cy=slot+(n-1)*h/2;slot+=n*h;return {...t,cy}});
     if(ix)art+=line(x,top+3,x,top+height-5,'var(--line)',.9);
     const select=g.u?.kind==='selector',typ=select&&labels.length===2;
     const available=labels.map(({n})=>!ref&&!!(g.output?dots.outputs[n]:inputs[n])&&pw);
     if(typ){
       const cy=(labels[0].cy+labels[1].cy)/2-6.25;
       const c=available.some(Boolean)?live:wire;
       const choice=!!inputs[labels[0].n];
       const sym=UGO.make('selector',ax,cy,2.5,c,{on:!ref&&choice});
       art+=Devices.handleInput(g.u,sym+txt(ax-23,cy+15,'24 В',10.5,gcol,'middle',570,true),g.u.signals.join(' / '));
       for(const [i,z] of labels.entries()){
         const v=cy+i*12.5,l=available[i]?live:wire;
         art+=line(ax+22.5,v,ax+30,v,l)+line(ax+30,v,ax+30,z.cy,l)+line(ax+30,z.cy,bx,z.cy,l)
       }
     }else if(multi){
       const n=labels.length,m=(n-1)/2,s=3.1,sy=1.72*s;
       const mid=(labels[Math.floor(m)].cy+labels[Math.ceil(m)].cy)/2;
       const chosen=ref?0:Math.max(0,labels.findIndex(z=>inputs[z.n]));
       const color=available.some(Boolean)?live:wire;
       const first=mid-Math.max(4,m*1.72+1.6)*s;
       const rotor=UGO.make('rotary',ax,mid,s,color,{count:n,index:chosen,offColor:wire});
       const feed=txt(ax-1.8*s,first-6,'24 В',10.4,gcol,'middle',520,true);
       art+=Devices.handleInput(g.u,rotor+feed,g.u.signals.join(' / '));
       for(const [i,z] of labels.entries()){
         const y0=mid+(i-m)*sy,cc=available[i]?live:wire;
         const bend=ax+15+(m-Math.abs(i-m))*5;
         art+=line(ax+3*s,y0,bend,y0,cc);
         if(Math.abs(z.cy-y0)>.001)art+=line(bend,y0,bend,z.cy,cc);
         art+=line(bend,z.cy,bx,z.cy,cc)
       }
     }
     for(const [i,z] of labels.entries()){
       const k=z.n,y=z.cy,isOn=available[i],ink=isOn?live:wire;
       const title=(g.output?'Y.':'')+k;
       const buttonId=g.output?'Y.'+k:Devices.key(g.u);
       const key=g.output?'el':'instrument';
       let a='';
       if(!select){
         const kind=(g.output||select)?'terminal':g.u.kind;
         const operator=g.u?.model==='ideal_contact';
         const s=operator?2.6:2.1,point=operator?6:10;
         a+=UGO.make(kind,ax,y,s,ink,{closed:operator&&!ref?!!inputs[k]:null,on:isOn})+line(ax+s*point,y,bx,y,ink,isOn?2:1.3);
         if(operator)a+=txt(ax-16,y+16,'24 В',10.4,gcol,'middle',520,true);
       }
       const tx=multi?ax+62:typ?ax+7:ax+3,dy=multi?-10:typ?(i===0?-11:16):(g.u?.model==='ideal_contact'?16:-15);
       a+=monoBank(tx+(g.u?.model==='ideal_contact'?18:0),y+dy,crop(title,11),ink);
       art+=g.u?Devices.handleInput(g.u,rect(multi?ax+26:ax-22,y-22,66,44,0,'transparent','none')+a,title):clickable(key,buttonId,a,title);
       if(!z.devs.length){art+=terminal(bx,y,ink);continue}
       const dy0=h*(z.devs.length-1)/2;
       if(z.devs.length>1)art+=line(bx,y-dy0,bx,y+dy0,ink,isOn?2:1.3)+dot(bx,y,2.5,ink)+line(right,y-dy0,right,y+dy0,ink,1.4);
       for(const [k,dev] of z.devs.entries()){
         const y0=y-dy0+k*h,on=!ref&&!!(dots.energized||dots.positions)[dev.id],sel=dev.id===highlight;
         const c=on?live:wire,s=1.9,w=on?2:1.3;
         let a=rect(bx+3,y0-21,Math.max(5,right-bx-6),compact?42:55,0,sel?'var(--cream)':'transparent',sel?'var(--amber)':'transparent','frame');
         a+=line(bx,y0,coilX-10*s,y0,c,w)+UGO.make('coil',coilX,y0,s,c,{on,w})+line(coilX+10*s,y0,right,y0,c,w);
         a+=txt(coilX,y0-15,crop(dev.id,18),11.6,sel?'var(--amber)':on?live:dark,'middle',640,true);
         if(!compact)a+=txt(coilX,y0+24,dev.pins+'  '+dev.code,10.8,muted,'middle',540,true);
         const state=ref?'':on?'под напряжением':'без напряжения';
         art+=clickable('el',dev.id,a,dev.id+' · '+dev.coil.join(' → ')+' · '+state+' · '+D.cards[dev.code].designation);
       }
       art+=terminal(right,y,ink)+txt(right,y+14,'0 В',10,muted,'middle',510,true)
     }
   }
   top+=height;
 }
 function monoBank(x,y,s,c){return txt(x,y,s,11.6,c,'middle',590,true)}
 return {art,bottom:top};
}
let restSigns=false;
function drawCircuit(compact=false){
 const ref=!motion&&restSigns;
 const dots=visibleCircuit(),pins=Object.fromEntries(net.contacts.map(p=>[p.id,p])),lookup={},heads=[];
 const highlight=pins[element]?.relay||element;
 // A selection identifies one trace. It must not switch off other live branches.
 const complete=conductingPaths(dots);
 const chosenPath=new Set();
 const mark=t=>{if(Array.isArray(t))t.slice(1).forEach(mark);else if(t)chosenPath.add(t)};
 if(element.startsWith('Y.'))mark(complete.paths[element.substring(2)]);
 const active=ref?new Set():motion?complete.active:new Set(net.contacts.filter(p=>Math.abs(d.dc.readings[row]['poles.'+p.id])>1e-5).map(p=>p.id));
 const current=node=>typeof node==='string'?active.has(node):node.slice(1).some(current);
 const source=net.feeds||{},children=Object.fromEntries(D.order.map(n=>[n,[]]));
 for(const n of D.order){if(source[n])children[source[n]].push(n);else heads.push(n)}
 const track=(x,y,end,on=false)=>line(x,y,end,y,on?live:wire,on?2.1:1.25);
 const measure=node=>{
   if(typeof node==='string')return {w:Math.max(101,pins[node].relay.length*8.3+18),h:85};
   const a=node.slice(1).map(measure);
   return node[0]==='&'?{w:a.reduce((n,m)=>n+m.w,0),h:Math.max(...a.map(k=>k.h))}:
      {w:34+Math.max(...a.map(k=>k.w)),h:a.reduce((n,m)=>n+m.h,0)}
 };
 const size=n=>{
   let base=measure(net.shapes[n]),tail=children[n].map(size);
   const hx=Math.max(base.h,tail.reduce((x,y)=>x+y.h,0));
   return lookup[n]={w:base.w+191+(tail.length?45+Math.max(...tail.map(k=>k.w)):0),h:hx+17,base}
 };
 const objs=heads.map(size);
 const channels=Devices.inputs.length+new Set(Object.values(net.devices).filter(k=>k.coil[0].startsWith('Y.')).map(k=>k.drive)).size;
 // Share a row only for a true one-to-one association of a coil with its sole contact.
 const chooser=channels===1&&Devices.inputs[0]?.kind==='selector'?Devices.inputs[0]:null;
 const bySignal=new Map(heads.map(n=>[pins[net.shapes[n]]?.drive,n]));
 const paired=!!chooser&&heads.length===D.order.length&&heads.length===chooser.signals.length&&
   Object.keys(net.devices).length===heads.length&&chooser.signals.every(k=>{
     const n=bySignal.get(k),p=pins[net.shapes[n]];
     return !!p&&net.devices[p.relay]?.coil[0]==='IN.'+k&&net.devices[p.relay].uses.length===1
   });
 if(paired)heads.splice(0,heads.length,...chooser.signals.map(k=>bySignal.get(k)));
 const offset=paired?435:0,startX=offset+56;
 const W=Math.max(800,startX+Math.max(...objs.map(k=>k.w))+62,Math.min(7,channels)*198+28,paired?945:0);
 const bank=driveBank(offset||W,dots,highlight,compact,ref,paired?objs[0].h:0),rail=paired?32:bank.bottom+38;
 let total=rail+objs.reduce((s,v)=>s+v.h,0)+36;
 const feedColor=ref||dots.powered===false?wire:live;
 let art=bank.art+(paired?line(offset,0,offset,total-19,'var(--line)',1):line(13,rail-34,W-13,rail-34,'var(--line)',1))+
     txt(offset+31,rail-4,dots.powered===false?'0 В':'+24 В',13,feedColor,'middle',650,true)
    +txt(W-26,rail-4,'0 В',13,feedColor,'middle',650,true);
 const returns=[];
 const draw=(node,x,y)=>{
   const len=measure(node);
   if(typeof node==='string'){
     const pin=pins[node],sw=dots.positions[pin.relay]===(pin.kind==='no'),on=active.has(node),sel=pin.relay===highlight||element===node,marked=chosenPath.has(node);
     const ink=on?live:wire,cx=x+len.w/2,cy=y+len.h/2;
     let main=rect(x+2,cy-33,len.w-4,63,0,sel?'var(--cream)':'transparent',sel?'var(--amber)':'transparent','frame');
     main+=track(x,cy,cx-24,on)+track(cx+24,cy,x+len.w,on);
     main+=UGO.contact(pin.kind,cx,cy,4,ink,ref?null:sw,on?2.25:1.6);
     const desc=(pin.kind==='no'?'НО ':'НЗ ')+pin.pins.join('–');
     main+=txt(cx,cy-20,pin.relay,pin.relay.length>12?11.6:13,sel||marked?'var(--amber)':on?live:dark,'middle',570,true);
     main+=txt(cx,cy+29,compact&&!sel&&!marked?desc.slice(0,2):desc,11.3,muted,'middle',500,true);
     return clickable('el',node,main,`${pin.relay} · ${desc} · ${pin.id} · ${ref?'исходное положение':sw?'замкнут':'разомкнут'}`)
   }
   let g='',xp=x,yp=y;
   if(node[0]==='&'){
     for(const t of node.slice(1)){const s=measure(t);g+=draw(t,xp,y+(len.h-s.h)/2);xp+=s.w}
   }else{
     const middle=y+len.h/2;
     let a,b;const taps=[];
     for(const t of node.slice(1)){
       const s=measure(t),cy=yp+s.h/2,cx=x+(len.w-s.w)/2;if(a==null)a=cy;b=cy;
       g+=track(x+7,cy,cx,current(t))+draw(t,cx,yp)+track(cx+s.w,cy,x+len.w-7,current(t));
       taps.push(cy);
       yp+=s.h
     }
     for(const px of [x+7,x+len.w-7])g+=line(px,a,px,b,wire,1.35)+junctionYs(taps,middle).map(y=>dot(px,y,2.7,wire)).join('');
     if(current(node)){
       let yy=y;
       for(const part of node.slice(1)){
         const ph=measure(part).h;
         if(current(part))for(const px of [x+7,x+len.w-7])g+=line(px,middle,px,yy+ph/2,live,2.0);
         yy+=ph
       }
     }
     g+=track(x,middle,x+7,current(node))+track(x+len.w-7,middle,x+len.w,current(node))
   }
   return g
 };
 const branch=(n,x,y)=>{
   const s=lookup[n],mid=y+s.h/2,base=s.base,activeY=!ref&&dots.outputs[n],c=activeY?live:wire;
   const selected=element==='Y.'+n,bw=163,sign=Devices.load(n),tap=children[n].length>0;
   let result=draw(net.shapes[n],x,mid-base.h/2),u=x+base.w+12;
   if(!tap)u=Math.max(u,W-bw-26);
   result+=track(x+base.w,mid,u,activeY);
   const outline=selected?'var(--amber)':c,cy=mid+(tap?35:0),cx=u+89,gap=32;
   let terminal=rect(u+8,cy-32,bw-18,67,0,selected?'var(--cream)':'transparent',selected?'var(--amber)':'transparent','frame');
   if(tap){
      const through=children[n].some(k=>current(net.shapes[k]));
      result+=track(u,mid,u+bw,through)+dot(u,mid,3.1,c)+line(u,mid,u,cy,c,activeY?2.1:1.25);
   }
   terminal+=track(u,cy,cx-gap,activeY)+Devices.schematicSign(sign,cx,cy,3.2,activeY,c,ref)+track(cx+gap,cy,u+bw,activeY);
   if(tap)terminal+='<circle cx="'+(u+bw)+'" cy="'+cy+'" r="2.7" fill="var(--canvas)" stroke="'+c+'" stroke-width="1.45"/>'+
     txt(u+bw,cy+14,'0 В',10.5,muted,'middle',560,true);
   else returns.push([cy,activeY]);
   terminal+=txt(cx,cy-20,crop(n,16),13.6,selected?outline:activeY?live:dark,'middle',650,true)+
      txt(cx,cy+27,crop(D.logic[n].title,21),11.9,muted,'middle');
   if(!ref)terminal+=rect(u+17,cy-27,18,17,0,activeY?c:'var(--canvas)',c)+
       txt(u+26,cy-14,Number(activeY),12.6,activeY?'var(--solid-ink)':outline,'middle',640,true);
   result+=clickable('el','Y.'+n,'<g data-load="'+H(n)+'" data-return="0V" data-tap="'+Number(tap)+'">'+terminal+'</g>',n+' · '+D.logic[n].title+' · '+Devices.caption(sign)+' · '+sign.ma+' мА');
   const kids=children[n];if(kids.length){
     const x0=u+bw,tx=x0+17,len=kids.reduce((t,k)=>t+lookup[k].h,0);let py=mid-len/2;
     result+=track(x0,mid,tx,false);const ys=[mid];
     for(const k of kids){const center=py+lookup[k].h/2;ys.push(center);
       result+=track(tx,center,x0+45,current(net.shapes[k]))+branch(k,x0+45,py);py+=lookup[k].h}
     result+=line(tx,Math.min(...ys),tx,Math.max(...ys),wire,1.35);
     if(kids.some(k=>current(net.shapes[k])))result+=track(x0,mid,tx,true);
     for(const [i,k] of kids.entries())if(current(net.shapes[k]))result+=line(tx,mid,tx,ys[i+1],live,2);
     result+=junctionYs(ys.slice(1),mid).map(y=>dot(tx,y,3.1,c)).join('');
   }
   return result
 };
 let y=rail+16;
 art+=line(offset+31,rail+6,offset+31,total-19,feedColor,2.65);
 for(const n of heads){const mid=y+lookup[n].h/2;
    art+=dot(offset+31,mid,3.5,feedColor)+track(offset+31,mid,startX,!ref&&dots.outputs[n])+branch(n,startX,y);y+=lookup[n].h}
 art+=line(W-26,rail+6,W-26,total-19,wire,2.5);
 for(const [cy,on] of returns)art+=dot(W-26,cy,3.3,on?live:wire);
 return plot(W,total,art,'line')
}
function rack(){
  let x=22,a='',scale=8;
  const devs=Object.values(net.devices),w=q.metrics.width*scale+44;
  for(let y of [100,115,168,182])a+=line(7,y,w-7,y,'var(--lead)',3);
  for(const [idx,t]of devs.entries()){
    const card=D.cards[t.code],wd=card.mm*scale,c=t.id===element?'var(--cream)':idx%2?'var(--plate)':'var(--module)';
    let r=rect(x,36,wd,210,0,c,t.id===element?'var(--amber)':wire,'frame')+txt(x+wd/2,63,card.code,14,dark,'middle',700,true)
       +txt(x+wd/2,226,fmt(card.mm),12,muted,'middle',540);
    r+=`<g transform="translate(${x+wd/2+5} 140) rotate(-90)">${txt(0,0,t.id,15,dark,'middle',650,true)}</g>`;
    for(let yy of [83,199])r+=dot(x+wd/2,yy,5,wire)+line(x+wd/2-3,yy,x+wd/2+3,yy,'var(--canvas)',1.3);
    a+=clickable('el',t.id,r,t.id);x+=wd
  }
  a+=line(22,269,w-22,269,wire)+line(22,262,22,276,wire)+line(w-22,262,w-22,276,wire)+txt(w/2,291,fmt(q.metrics.width)+' мм',15,dark,'middle',650);
  return plot(w,310,a,'rack')
}
