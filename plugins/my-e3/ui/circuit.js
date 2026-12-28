function stateChoice(){
  return choice('row',F.rows.map((u,i)=>[i,'№ '+i+'   '+(Object.keys(u.inputs).filter(k=>u.inputs[k]).join(' · ')||'все 0')]),row,'Входы')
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
  return pad(lead)+pad(`<h2>Как читать</h2><p>Нажмите контакт, чтобы увидеть катушку, все её группы и назначение. Выберите выход для просмотра пути тока.</p>${button('go','search','Почему этот вариант') }`)
}
function partPanel(id){
  const term=net.contacts.find(x=>x.id===id),ref=term?.relay||id;
  const dev=net.devices[ref],rowState=visibleCircuit();
  if(dev){
    const part=D.cards[dev.code];
    return pad(`<div class="between">${label('Аппарат')}${button('el','','Закрыть','compact')}</div><h2 class="mono">${H(ref)}</h2><b>${H(part.designation)}</b>
      <p>${H(part.article)}</p>${kv('Катушка · '+dev.pins,dev.coil.join(' → '))}${kv('Якорь',rowState.positions[ref]?'Притянут':'Отпущен')+(motion?kv('Питание катушки',rowState.energized[ref]?'Есть':'Снято'):'')}${kv('Срабатывание',(part.time_basis==='upper'?'до ':'')+span(part.on_ms||[part.operate_typ_ms,part.operate_typ_ms])+' мс')}
      ${kv('Отпускание',(part.time_basis==='upper'?'до ':'')+span(part.off_ms||[part.release_typ_ms,part.release_typ_ms])+' мс')}${kv('Занято групп',dev.uses.length+' из '+part.groups.length)}
      <hr>${dev.uses.map(u=>{const p=net.contacts.find(x=>x.id===u);return `<p>${button('el',u,p.pins.join('–')+' · '+(p.kind==='no'?'НО':'НЗ'),u===id?'compact active':'compact')} ${button('el','Y.'+p.owner,p.owner,'link')}</p><div class="mono">${H(p.left)} → ${H(p.right)}</div>`}).join('')}
      <hr>${button('book',dev.code,'Карточка и исполнение','primary')}`)+
      (term?pad(formulaLinks(term.owner)):'')
  }
  const n=id.replace(/^Y\./,'');
  if(!D.logic[n])return overviewPanel();
  const path=rowState.paths[n],val=d.dc.readings[row]['outputs.'+n];
  return pad(`<div class="between">${label('Выход '+n)}${button('el','','Закрыть','compact')}</div>${formulaLinks(n)}<hr>
      ${kv(motion?'После установления':'Требуется',F.rows[row].expected[n]?'Включено':'Отключено')}${kv(motion?'В '+fmt(rowState.ms)+' мс':'Получено',rowState.outputs[n]?'Включено':'Отключено')}
      ${motion?'':kv('Напряжение',fmt(val/1000,4)+' В')}${kv('Функция',role[D.functions[n].role])}
      <hr>${label(motion?'Путь в '+fmt(rowState.ms)+' мс':'Путь тока · № '+row)}<div class="note">${path.length?['24 В',...path.map(k=>net.contacts.find(c=>c.id===k)).map(t=>t.relay+' '+t.pins.join('–')),id].map(H).join(' → '):'Нет проводящего пути'}</div>
      ${button('go','faults','Отказы контактов')}`)
}
function drawCircuit(){
 const dots=visibleCircuit(),pins=Object.fromEntries(net.contacts.map(p=>[p.id,p])),lookup={},heads=[];
 const highlight=pins[element]?.relay||element;
 const active=new Set(element.startsWith('Y.')?dots.paths[element.substring(2)]||[]:motion?Object.values(dots.paths).flat():net.contacts.filter(p=>d.dc.readings[row]['poles.'+p.id]>1e-5).map(p=>p.id));
 const current=node=>typeof node==='string'?active.has(node):node.slice(1).some(current);
 const source=net.feeds||{},children=Object.fromEntries(D.order.map(n=>[n,[]]));
 for(const n of D.order){if(source[n])children[source[n]].push(n);else heads.push(n)}
 const track=(x,y,end,on=false)=>line(x,y,end,y,on?live:wire,on?2.6:1.7);
 const measure=node=>{
   if(typeof node==='string')return {w:Math.max(98,pins[node].relay.length*8.3+18),h:80};
   const a=node.slice(1).map(measure);
   return node[0]==='&'?{w:a.reduce((n,m)=>n+m.w,0),h:Math.max(...a.map(k=>k.h))}:
      {w:34+Math.max(...a.map(k=>k.w)),h:a.reduce((n,m)=>n+m.h,0)}
 };
 const size=n=>{
   let base=measure(net.shapes[n]),tail=children[n].map(size);
   const hx=Math.max(base.h,tail.reduce((x,y)=>x+y.h,0));
   return lookup[n]={w:base.w+145+(tail.length?40+Math.max(...tail.map(k=>k.w)):0),h:hx+12,base}
 };
 const objs=heads.map(size);
 const startX=56,W=Math.max(750,startX+Math.max(...objs.map(k=>k.w))+32,
       Math.min(10,Object.keys(net.devices).length)*111+54);
 const inputs=Object.values(net.devices).sort((a,b)=>a.drive.localeCompare(b.drive)||a.slot-b.slot);
 const slot=Math.max(105,Math.max(...inputs.map(v=>v.id.length))*7.5+44);
 const canfit=Math.max(1,Math.floor((W-50)/slot)),maxper=Math.ceil(inputs.length/Math.ceil(inputs.length/canfit)),step=(W-50)/maxper;
 const rail=42+Math.ceil(inputs.length/maxper)*64+25;
 let total=rail+objs.reduce((s,v)=>s+v.h,0)+36;
 let art=txt(24,22,'КАТУШКИ  ·  24 В DC',12,muted,'start',670)+txt(W-24,22,'Обратный провод 0 В',12,muted,'end');
 inputs.forEach((dev,i)=>{
   const x=24+step*(i%maxper),y=55+Math.floor(i/maxper)*64,on=(dots.energized||dots.positions)[dev.id],sw=step-7;
   const sel=dev.id===highlight;
   let a=rect(x,y-18,sw,48,6,sel?'#fff2cf':on?'#ecf9f4':'#fff',sel?'#ba740c':on?'#9ecdbc':'#dce5e7','frame');
   a+=rect(x+10,y-6,20,13,0,'#fff',on?live:wire)+line(x+8,y,x+10,y,wire,1.5)+line(x+30,y,x+33,y,wire,1.5);
   a+=txt(x+40,y+5,dev.id,dev.id.length>9?11:13,on?live:dark,'start',680,true)+
      txt(x+10,y+21,crop(dev.coil[0],14),11,muted,'start',500,true)+txt(x+sw-8,y+21,dev.code,11,live,'end',640,true);
   art+=clickable('el',dev.id,a,dev.id+' · '+D.cards[dev.code].designation)
 });
 art+=line(22,rail-20,W-18,rail-20,'#d1dfe1',1)+txt(20,rail+4,dots.powered===false?'0 В':'+24 В',13,dots.powered===false?wire:live,'start',700);
 const draw=(node,x,y)=>{
   const len=measure(node);
   if(typeof node==='string'){
     const pin=pins[node],sw=dots.positions[pin.relay]===(pin.kind==='no'),on=active.has(node),sel=pin.relay===highlight||element===node;
     const ink=on?live:wire,cx=x+len.w/2,cy=y+len.h/2;
     let main=rect(x+2,cy-35,len.w-4,70,5,sel?'#fff2cb':'transparent',sel?'#e4b143':'transparent','frame');
     main+=track(x,cy,cx-16,on)+track(cx+16,cy,x+len.w,on);
     main+=dot(cx-16,cy,2.6,ink)+dot(cx+16,cy,2.6,ink)+line(cx-16,cy,cx+16,cy-(sw?0:11),ink,2.1);
     main+=txt(cx,cy-18,pin.relay,pin.relay.length>12?11:13,sel?'#8e4f00':ink,'middle',660,true)+
           txt(cx,cy+20,(pin.kind==='no'?'НО ':'НЗ ')+pin.pins.join('–'),12,muted,'middle',500,true);
     return clickable('el',node,main,`${pin.relay} · ${pin.id} · ${sw?'замкнут':'разомкнут'}`)
   }
   let g='',xp=x,yp=y;
   if(node[0]==='&'){
     for(const t of node.slice(1)){const s=measure(t);g+=draw(t,xp,y+(len.h-s.h)/2);xp+=s.w}
   }else{
     const middle=y+len.h/2;
     let a,b;
     for(const t of node.slice(1)){
       const s=measure(t),cy=yp+s.h/2,cx=x+(len.w-s.w)/2;if(a==null)a=cy;b=cy;
       g+=track(x+7,cy,cx,current(t))+draw(t,cx,yp)+track(cx+s.w,cy,x+len.w-7,current(t));
       if(cy!==middle)g+=dot(x+7,cy,2,wire)+dot(x+len.w-7,cy,2,wire);
       yp+=s.h
     }
     for(const px of [x+7,x+len.w-7])g+=line(px,a,px,b,wire,1.6)+dot(px,middle,2.7,wire);
     if(current(node)){
       let yy=y;
       for(const part of node.slice(1)){
         const ph=measure(part).h;
         if(current(part))for(const px of [x+7,x+len.w-7])g+=line(px,middle,px,yy+ph/2,live,2.6);
         yy+=ph
       }
     }
     g+=track(x,middle,x+7,current(node))+track(x+len.w-7,middle,x+len.w,current(node))
   }
   return g
 };
 const branch=(n,x,y)=>{
   const s=lookup[n],mid=y+s.h/2,base=s.base,activeY=dots.outputs[n],c=activeY?live:wire;
   let result=draw(net.shapes[n],x,mid-base.h/2),u=x+base.w+12,bw=118;
   result+=track(x+base.w,mid,u,activeY);
   result+=clickable('el','Y.'+n,rect(u,mid-26,bw,52,7,element==='Y.'+n?'#fff1cb':activeY?'#d7f4e8':'#fff',element==='Y.'+n?'#c0851a':c,'frame')+
     txt(u+10,mid-4,n,n.length>12?10:14,c,'start',700,true)+txt(u+bw-9,mid-4,Number(activeY),13,c,'end',670,true)+
     txt(u+10,mid+14,crop(D.logic[n].title,15),11,muted,'start'),D.logic[n].title);
   const kids=children[n];if(kids.length){
     const x0=u+bw,tx=x0+17,len=kids.reduce((t,k)=>t+lookup[k].h,0);let py=mid-len/2;
     result+=track(x0,mid,tx,false);const ys=[mid];
     for(const k of kids){const center=py+lookup[k].h/2;ys.push(center);
       result+=track(tx,center,x0+45,current(net.shapes[k]))+branch(k,x0+45,py);py+=lookup[k].h}
     result+=line(tx,Math.min(...ys),tx,Math.max(...ys),wire,1.7);
     if(kids.some(k=>current(net.shapes[k])))result+=track(x0,mid,tx,true);
     for(const [i,k] of kids.entries())if(current(net.shapes[k]))result+=line(tx,mid,tx,ys[i+1],live,2.6);
     if(kids.length>1)result+=dot(tx,mid,3.1,c)
   }
   return result
 };
 let y=rail+16;
 art+=line(31,y-5,31,total-19,dots.powered===false?wire:live,3);
 for(const n of heads){const mid=y+lookup[n].h/2;
    art+=dot(31,mid,3.8,dots.powered===false?wire:live)+track(31,mid,startX,dots.outputs[n])+branch(n,startX,y);y+=lookup[n].h}
 return plot(W,total,art,'line')
}
function rack(){
  let x=22,a='',scale=8;
  const devs=Object.values(net.devices),w=q.metrics.width*scale+44;
  for(let y of [100,115,168,182])a+=line(7,y,w-7,y,'#acbfc5',3);
  for(const [idx,t]of devs.entries()){
    const card=D.cards[t.code],wd=card.mm*scale,c=t.id===element?'#fbe0a9':idx%2?'#ebf4f2':'#e2f0f4';
    let r=rect(x,36,wd,210,3,c,wire,'frame')+txt(x+wd/2,63,card.code,14,dark,'middle',700,true)
       +txt(x+wd/2,226,fmt(card.mm),12,muted,'middle',540);
    r+=`<g transform="translate(${x+wd/2+5} 140) rotate(-90)">${txt(0,0,t.id,15,dark,'middle',650,true)}</g>`;
    for(let yy of [83,199])r+=dot(x+wd/2,yy,5,wire)+line(x+wd/2-3,yy,x+wd/2+3,yy,'white',1.3);
    a+=clickable('el',t.id,r,t.id);x+=wd
  }
  a+=line(22,269,w-22,269,wire)+line(22,262,22,276,wire)+line(w-22,262,w-22,276,wire)+txt(w/2,291,fmt(q.metrics.width)+' мм',15,dark,'middle',650);
  return plot(w,310,a,'rack')
}
function circuit(){
 title(motion?'Схема · '+fmt(motion.frame.ms)+' мс':'Схема в работе',motion?'Вверху питание катушек. Ниже фактические положения контактов с учётом задержек. Подсвечен один проводящий путь к выходу.':view==='line'?'Положение контактов в выбранном состоянии. НО и НЗ относятся к обесточенной катушке.':'Ширина по карточкам. Зазоры, каналы и монтажные принадлежности не учтены.',
       tabs('view',{line:'Цепи',rack:'Корпуса'},view));
 const panel=card(strip(`<div class="items">${label('Входы')}${motion?.record.changes?H(Object.keys(motion.frame.actual).filter(k=>motion.frame.actual[k]).join(' · ')||'Все сняты'):motion?'№ '+row:stateChoice()}</div>${view==='line'?klegend([live,'Путь тока'],[wire,'Без тока']):badge('Условный вид')}`)+
       (view==='line'?drawCircuit():rack())+strip(`<div class="pills">${D.order.map(k=>button('el','Y.'+k,k+' '+Number(visibleCircuit().outputs[k]),element==='Y.'+k?'active':visibleCircuit().outputs[k]?'high':'')).join('')}</div><small>Колесо для масштаба · тяните поле для перемещения</small>`));
 return (motion?motionBar():'')+split(panel,element?partPanel(element):overviewPanel())
}
