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
 const longest=Math.max(1,...rows.map(r=>r.length)),w=Math.max(1150,longest*382+296),cx=w/2;
 const start=148,end=w-148;
 let s=group('duty',txt(31,33,powerDutyCaption(d)+'   ·   '+d.title,'title','start'),k,d.title)+
    txt(31,59,[d.domain,d.phase,d.amps!=null?'In '+d.amps+' А':null,d.trip!=null?'Ir '+d.trip+' А':null].filter(Boolean).join('    '),'tech cadBlue','start')+
    txt(w-31,59,arcs.length+' уч.   ·   '+effects.length+' воздействий','caption','end')+ln(30,75,w-30,75,'thin');
 let y=100;
 const linked=new Set(),seen=new Set();
 const effectTag=q=>'<g data-operation="'+esc(q.kind)+'" data-action-id="'+D.network.actions.indexOf(q)+'">';
 function port(x,y,id){
    const src=x===start,dst=x===end,dx=src?9:dst?-9:0;
    const L=x-110,R=x+110;
    return '<g data-net-id="'+esc(id)+'">'+group('junction',rect(L-2,y-25,224,38,'hotzone',0)+
      ln(L,y,R,y)+txt(x+dx,y-10,clipped(id,25),'netID')+
      (src?tri(L+8,y):dst?tri(R,y):''),id,id)+'</g>'
 }
 const poles=new Map();
 const remember=(k,m,y)=>{if(!poles.has(k))poles.set(k,[]);poles.get(k).push({m,y})};
 const actor=what=>what?.endsWith('.ACT')&&Object.values(D.logic||{}).some(v=>v.target===k&&
    ['close','open','select_I','select_II','select_Z'].includes(v.strategy));
 for(const [id,pairs]of by(paired,p=>p[0].device)){
   const linkedPair=effects.find(q=>q.kind==='mechanical'&&q.end===id&&q.count===pairs.length);
   if(linkedPair)linked.add(linkedPair);
   const scale=3.3,dx=7*scale,dy=3*scale;
   const centre=cx+2*scale;
   s+=txt(cx,y+8,id+'   ·   I–0–II','tech cadBlue')+txt(w-35,y+8,linkedPair?.text||'Переключение','caption','end');
   y+=73;
    if(linkedPair&&pairs.length>1){
      const motor=actor(linkedPair.start);
      s+=effectTag(linkedPair)+(motor?schemaInk.figure('motor',centre,y-36,.84):'')+
         ln(centre,y-(motor?25:0),centre,y+(pairs.length-1)*120,'cadMech')+'</g>'
    }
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
 const multi=new Set(effects.filter(q=>q.kind==='mechanical'&&q.count>1).map(q=>devices[q.end]?q.end:q.start));
 for(const row of rows){
   const aligned=row.some(q=>multi.has(q.device));
   const step=(end-start)/(aligned?longest:row.length);y+=56;
   s+=port(start,y,row[0].left);
   row.forEach((q,j)=>{
    seen.add(q.device);
    const a=start+step*j,z=j===row.length-1?end:a+step,m=a+step/2,dev=devices[q.device],lab=dev?.label||q.device;
    const cond=q.gate?q.gate+' = '+(q.when===true?'1':q.when===false?'0':String(q.when??'—')):dev?.ratio||deviceKind[q.kind]||q.kind;
    const sign=powerSymbol(dev,m,y),cut=sign?16:78;
    const pole=multi.has(q.device),first=!poles.has(q.device);
    remember(q.device,m,y);
    const offset=pole?19:0,align=pole?'start':'middle';
    const face=sign?sign+txt(m+offset,y-26,pole?(first?q.device+' · '+q.pole:String(q.pole)):q.device,'tech',align):
      rect(m-78,y-17,156,34,'unit',1)+txt(m,y+4,clipped(q.device,19),'tech');
    const detail=dev?.ohm!=null?num(dev.ohm)+' Ом':clipped(String(cond),28);
    s+='<g data-arc="'+esc(q.id)+'">'+ln(a+110,y,m-cut,y)+ln(m+cut,y,z-110,y)+
       group('device',rect(m-78,y-49,156,97,'hotzone')+face+
       (first||!pole?txt(m+offset,y-46,clipped(lab,29),'caption',align)+txt(m+offset,y+37,detail,'small',align):''),
       q.device,lab+' · '+q.left+' → '+q.right+' · '+cond)+'</g>'+port(z,y,q.right)
   });
   y+=60
 }
 for(const q of effects.filter(e=>!linked.has(e)&&e.kind==='mechanical'&&e.count>1)){
    const key=devices[q.end]?q.end:q.start;
    const pts=poles.get(key);
    if(!pts||pts.length!==q.count||pts.some(p=>p.m!==pts[0].m))continue;
    const x=pts[0].m,y0=pts[0].y;
    const drive=actor(q.start)?'motor':devices[key]?.kind==='contactor'?'coil':null;
    s+=effectTag(q)+'<title>'+esc(q.start+' · '+q.text+' · '+q.end)+'</title>'+
       (drive?schemaInk.figure(drive,x,y0-45,.94)+ln(x,y0-33,x,y0-4,'cadMech'):'')+
       pts.slice(1).map((pt,i)=>ln(x,pts[i].y-4,x,pt.y-4,'cadMech')).join('')+'</g>';
    linked.add(q);seen.add(q.start);seen.add(q.end)
 }
 const conversions=effects.filter(q=>['conversion','source'].includes(q.kind));
 if(conversions.length){
   s+=ln(30,y+4,w-30,y+4,'thin');
   for(const q of conversions){
     linked.add(q);seen.add(q.start);
     const dev=devices[q.start],sym=powerSymbol(dev,cx,y+52),input=(q.input||[]).join('   '),output=(q.output||[]).join('   ');
     const title=deviceKind[dev?.kind]||dev?.label||q.start;
     s+=effectTag(q)+group(dev?'device':null,
       rect(30,y+5,w-60,98,'hotzone')+txt(cx,y+28,(signedDC(q.start)?.converter_tag||q.start)+' · '+title,'tech cadBlue')+
       (sym||schemaInk.figure('out',cx,y+52))+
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
    const sign=devices[q.start]?.kind||(q.start.endsWith('.UV')?'minimum':q.start.endsWith('.SHUNT')?'release':actor(q.start)?'motor':null);
    const target=devices[q.end]?.kind||schemaInk.duty(q.end);
    const line=mech?ln(x+432,y+30,x+516,y+30,'cadMech'):edge(x+432,y+30,x+516,y+30,'inkLink','var(--accent)');
    s+=effectTag(q)+group(kind,rect(x,y+7,w-60,49,'hotzone',0)+
       txt(x,y+34,actionKind(q),'cadViolet','start')+txt(x+385,y+34,q.start,'tech','end')+
       schemaInk.figure(sign,x+410,y+30)+line+schemaInk.figure(target,x+537,y+30)+
       txt(x+565,y+34,q.end,'tech','start')+txt(w-35,y+34,clipped(q.text,52),'caption','end'),id,q.text)+'</g>';
    y+=53
 }
 const auxiliary=D.network.devices.filter(p=>p.service===k&&!seen.has(p.id));
 if(auxiliary.length)s+=ln(30,y+5,w-30,y+5,'thin');
 for(const p of auxiliary){
    s+=group('device',powerSymbol(p,52,y+29,false,true)+txt(87,y+36,p.id,'tech cadBlue','start')+txt(cx,y+36,p.label,'caption')+txt(w-38,y+36,'Нет связи в графе','warn','end'),p.id,p.id);
    y+=48
 }
 if(!arcs.length&&!effects.length)s+=txt(35,y+21,'Нет участков и воздействий в расчёте','warn','start');
 draw(w,y+46,s,'Полюса и связи · одинаковая марка обозначает одну сеть');
 viewLegend([['powerInk','Проводник'],...(effects.some(a=>a.kind!=='mechanical')?[['selected','Действие']]:[]),...(effects.some(a=>a.kind==='mechanical')?[['eventInput','Механика']]:[])])
}
