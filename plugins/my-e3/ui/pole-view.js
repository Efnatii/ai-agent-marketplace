/* Trace conductors by terminal. The same physical transfer pole has two
   positions. Conversion, status and mechanical action are separate records. */
function orderedPoles(arcs){
 const selectors=new Map();
 for(const p of arcs.filter(a=>a.kind==='transfer')){
   const k=JSON.stringify([p.device,p.pole,p.left,p.gate]);
   if(!selectors.has(k))selectors.set(k,[]);
   selectors.get(k).push(p)
 }
 const paired=[...selectors.values()].filter(pair=>pair.length===2&&['I','II'].every(k=>pair.some(p=>p.when===k)));
 const parts=new Set(paired.flat());
 const remaining=arcs.filter(a=>!parts.has(a));
 const outgoing=new Map(by(remaining,'left')),incoming=new Map(by(remaining,'right'));
 const separator=new Set([...parts].flatMap(x=>[x.left,x.right]));
 const joint=n=>separator.has(n)||outgoing.get(n)?.length!==1||incoming.get(n)?.length!==1;
 const rows=[],seen=new Set();
 for(let t of [...remaining.filter(e=>joint(e.left)),...remaining]){
   if(seen.has(t.id))continue;
   const row=[];
   while(t&&!seen.has(t.id)){
     seen.add(t.id);row.push(t);t=joint(t.right)?null:outgoing.get(t.right)[0]
   }
   rows.push(row)
 }
 return {paired,rows}
}
function actionKind(q){
 return ({conversion:'Преобразование',source:'Источник',mechanical:'Механика',monitor:'Контроль',functional:'Команда',data:'Обмен',return:'Возврат'})[q.kind]||q.kind
}
function routeView(){
 const k=opts.duty,d=DUTY[k],arcs=D.network.arcs.filter(q=>q.service===k);
 const effects=(D.network.actions||[]).filter(q=>q.service===k);
 const {paired,rows}=orderedPoles(arcs);
 const longest=Math.max(1,...rows.map(r=>r.length)),w=Math.max(1192,longest*414+296),cx=w/2;
 const start=148,end=w-148;
 let s=group('duty',txt(31,33,(d.tag||k)+'   ·   '+d.title,'title','start'),k,d.title)+
    txt(31,59,[d.domain,d.phase,d.amps!=null?'In '+d.amps+' А':null,d.trip!=null?'Ir '+d.trip+' А':null].filter(Boolean).join('    '),'tech cadBlue','start')+
    txt(w-31,59,arcs.length+' уч.   ·   '+effects.length+' воздействий','caption','end')+ln(30,75,w-30,75,'thin');
 let y=100;
 const linked=new Set(),seen=new Set();
 const effectTag=q=>'<g data-operation="'+esc(q.kind)+'" data-action-id="'+D.network.actions.indexOf(q)+'">';
 function port(x,y,id){
    return group('junction',rect(x-110,y-16,220,32,'panel',0)+txt(x,y+4,clipped(id,25),'tech'),id,id)
 }
 for(const [id,pairs]of by(paired,p=>p[0].device)){
   const linkedPair=effects.find(q=>q.kind==='mechanical'&&q.end===id&&q.count===pairs.length);
   if(linkedPair)linked.add(linkedPair);
   const scale=3.3,dx=7*scale,dy=3*scale;
   const centre=cx+2*scale;
   s+=txt(cx,y+8,id+'   ·   I–0–II','tech cadBlue')+txt(w-35,y+8,linkedPair?.text||'Переключение','caption','end');
   y+=73;
   if(linkedPair&&pairs.length>1)s+=effectTag(linkedPair)+ln(centre,y,centre,y+(pairs.length-1)*120,'cadMech')+'</g>';
   for(const pair of pairs){
      const common=pair[0].left;
      const sym=syms.g755_co_neutral?.draw?.length?'<g transform="translate('+cx+' '+y+')scale(-1 1)">'+glyph('g755_co_neutral',0,0,scale)+'</g>':
        rect(cx-dx,y-21,dx*2,42,'unit')+txt(cx,y+4,'I·0·II','caption');
      s+=port(start,y,common)+ln(start+110,y,cx-dx,y)+group('device',sym,id,common+' · '+devices[id]?.label);
      for(const p of pair){
        seen.add(p.device);
        const dir=p.when==='I'?-1:1,arm=y+dir*dy,other=y+dir*25;
        s+='<g data-arc="'+esc(p.id)+'">'+path('M'+(cx+dx)+' '+arm+'H'+(cx+66)+'V'+other+'H'+(end-110))+
          txt(cx+83,other-7,p.when,'tech cadBlue','start')+port(end,other,p.right)+'</g>'
      }
      y+=120
   }
   y-=52
 }
 for(const row of rows){
   const step=(end-start)/row.length;y+=56;
   s+=port(start,y,row[0].left);
   row.forEach((q,j)=>{
    seen.add(q.device);
    const a=start+step*j,z=a+step,m=(a+z)/2,dev=devices[q.device],lab=dev?.label||q.device;
    const cond=q.gate?q.gate+' = '+(q.when===true?'1':q.when===false?'0':String(q.when??'—')):dev?.ratio||deviceKind[q.kind]||q.kind;
    const sign=powerSymbol(dev,m,y),cut=sign?16:78;
    const face=sign?sign+txt(m,y-22,q.device,'tech'):rect(m-78,y-17,156,34,'unit',1)+txt(m,y+4,clipped(q.device,19),'tech');
    const detail=dev?.ohm!=null?num(dev.ohm)+' Ом':clipped(String(cond),28);
    s+='<g data-arc="'+esc(q.id)+'">'+ln(a+110,y,m-cut,y)+ln(m+cut,y,z-110,y)+
       group('device',rect(m-92,y-43,184,86,'hotzone')+face+txt(m,y-41,clipped(lab,32),'caption')+txt(m,y+39,detail,'small'),q.device,lab+' · '+q.left+' → '+q.right+' · '+cond)+'</g>'+port(z,y,q.right)
   });
   y+=60
 }
 const conversions=effects.filter(q=>['conversion','source'].includes(q.kind));
 if(conversions.length){
   s+=ln(30,y+4,w-30,y+4,'thin');
   for(const q of conversions){
     linked.add(q);seen.add(q.start);
     const dev=devices[q.start],sym=powerSymbol(dev,cx,y+52),input=(q.input||[]).join('   '),output=(q.output||[]).join('   ');
     const title=deviceKind[dev?.kind]||dev?.label||q.start;
     s+=effectTag(q)+group(dev?'device':null,
       rect(30,y+5,w-60,98,'hotzone')+txt(cx,y+28,q.start+' · '+title,'tech cadBlue')+
       (sym||rect(cx-22,y+43,44,20,'unit',0)+txt(cx,y+57,'E','tech'))+
       txt(cx,y+87,dev?.rating||(dev?.capacity!=null?num(dev.capacity/1000,3)+' кДж':q.text),'caption')+
       (input?txt(cx-220,y+57,input,'tech','end')+edge(cx-198,y+53,cx-54,y+53,'stream sig','var(--accent)'):'')+
       txt(cx+220,y+57,output||q.end,'tech','start')+edge(cx+54,y+53,cx+198,y+53,'stream sig','var(--accent)'),q.start,q.text)+'</g>';
     y+=101
   }
 }
 const other=effects.filter(q=>!linked.has(q));
 if(other.length)s+=ln(30,y+5,w-30,y+5,'thin');
 for(const q of other){
    const mech=q.kind==='mechanical',x=32;
    const kind=devices[q.start]? 'device':Object.hasOwn(DUTY,q.end)?'route':'duty';
    const id=kind==='device'?q.start:kind==='route'?q.end:k;
    seen.add(q.start);seen.add(q.end);
    s+=effectTag(q)+group(kind,rect(x,y+8,w-60,39,'hotzone',0)+
       txt(x,y+34,actionKind(q),'cadViolet','start')+txt(x+184,y+34,q.start,'tech','start')+
       (mech?ln(x+420,y+29,x+497,y+29,'cadMech'):edge(x+420,y+29,x+497,y+29,'stream sig','var(--accent)'))+
       txt(x+520,y+34,q.end,'tech','start')+txt(w-35,y+34,clipped(q.text,49),'caption','end'),id,q.text)+'</g>';
    y+=42
 }
 const auxiliary=D.network.devices.filter(p=>p.service===k&&!seen.has(p.id));
 if(auxiliary.length)s+=ln(30,y+5,w-30,y+5,'thin');
 for(const p of auxiliary){
    s+=group('device',txt(36,y+36,p.id,'tech cadBlue','start')+txt(cx,y+36,p.label,'caption')+txt(w-38,y+36,'Нет связи в графе','warn','end'),p.id,p.id);
    y+=48
 }
 if(!arcs.length&&!effects.length)s+=txt(35,y+21,'Нет участков и воздействий в расчёте','warn','start');
 draw(w,y+46,s,'Полюса и связи · одинаковая марка обозначает одну сеть');
 viewLegend([['powerInk','Проводник'],...(effects.some(a=>a.kind!=='mechanical')?[['selected','Действие']]:[]),...(effects.some(a=>a.kind==='mechanical')?[['eventInput','Механика']]:[])])
}
