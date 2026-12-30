/* Dependency view. Display the parsed terms without altering the expression.
 * No branch of this view is a new conductor in the compiled circuit. */
function logicField(id,q,r,incoming,targets){
 const terms=M.drawing_terms?.[id]||{},inUse=new Set();
 const parts=[['expr','Команда'],['required','Разрешение'],['reset','Сброс']];
 const captionOf=k=>names[k]?.title||DUTY[k]?.title||M.modules.flatMap(m=>m.external||[]).find(x=>x.id===k)?.title||'';
 const ref=k=>D.logic[k]?'centerFn':names[k]?'showFn':DUTY[k]?'duty':null;
 const read=t=>{
   if(typeof t==='string'){
     inUse.add(t);return {tag:t,depth:0,h:47}
   }
   const [op,...rest]=t;
   // Fold only adjacent associative gates. A negation stays on its own input.
   const strip=item=>Array.isArray(item)&&op!=='!'&&item[0]===op?item.slice(1).flatMap(strip):[item];
   const children=rest.flatMap(strip).map(item=>{
     if(op!=='!'&&Array.isArray(item)&&item[0]==='!')return {...read(item[1]),inverted:true};
     return read(item)
   });
   return {op,children,depth:1+Math.max(...children.map(c=>c.depth)),h:children.reduce((n,c)=>n+c.h,0)}
 };
 const sides=parts.filter(([k])=>terms[k]).map(([kind,title])=>({kind,title,node:read(terms[kind])}));
 if(q.supply&&!inUse.has(q.supply))sides.unshift({kind:'supply',title:'Питание',node:read(q.supply)});
 for(const k of uniq(incoming))if(!inUse.has(k))sides.push({kind:'ref',title:'Связь',node:read(k)});
 const consumes=targets.map(k=>({id:k,title:captionOf(k)}));
 const widest=(ids)=>Math.max(190,...ids.flatMap(k=>[draftTextWidth(k)+18,Math.min(262,draftTextWidth(captionOf(k),'12px',false)+16)]));
 const inputX=widest([...inUse])+56,depth=Math.max(0,...sides.map(t=>t.node.depth));
 const gateX=inputX+depth*91,join=gateX+160,result=join+68,exit=result+105;
 const width=exit+widest(targets)+119;
 const required=sides.reduce((n,t)=>n+t.node.h+19,0);
 const bodyH=Math.max(required,consumes.length*52,196),height=bodyH+137,mid=bodyH/2+85;
 const header=txt(24,32,id,'zone cadBlue','start')+txt(draftTextWidth(id)+66,32,clipped(q.title,65),'title','start')+
    ln(22,50,width-22,50,'thin');
 let ink=header+txt(26,71,'Входы','caption','start')+txt(width-27,71,'Получатели','caption','end');
 const link=(a,y,b,power=false)=>ln(a,y,b,y,power?'wire':'inkLink')+
    tri(b,y,0,power?'var(--ink)':'var(--muted)');
 function port(k,y,left){
   const x=left?inputX-31:exit+57,origin=x+(left?-26:25),anchor=left?'end':'start';
   const type=schemaInk.signal(k),title=captionOf(k),color=ref(k)?'var(--accent)':'var(--ink)';
   const box=left?rect(12,y-22,inputX-18,44,'hotzone',0):rect(exit+32,y-22,width-exit-39,44,'hotzone',0);
   const desc=title&&title!==k?clipped(title,33):'';
   return '<g data-logic-'+(left?'input':'output')+'="'+esc(k)+'">'+group(ref(k),box+
     schemaInk.figure(type,x,y,.9,color)+txt(origin,y+(desc?-2:4),k,ref(k)?'tech cadBlue':'tech',anchor)+
     (desc?txt(origin,y+14,desc,'caption',anchor):''),k,k+(title?' · '+title:''))+'</g>'
 }
 function emit(t,y0){
   if(t.tag){
     const y=y0+t.h/2;
     ink+=port(t.tag,y,true);
     return {x:inputX-14,y}
   }
   let next=y0;
   const points=t.children.map(c=>{const a=emit(c,next);next+=c.h;return {...a,inverted:c.inverted}});
   const first=points[0].y,last=points.at(-1).y,cy=(first+last)/2,cx=inputX+t.depth*91-30;
   const inv=t.op==='!',boxH=last-first+33,x0=cx-19;
   for(const pt of points)ink+=link(pt.x,pt.y,x0-(pt.inverted?8:0));
   const symbol=rect(x0,first-16.5,38,boxH,'inkOp',0)+
      txt(cx,cy+4,t.op==='&'?'&':inv?'1':'≥1','signText')+
      (inv?'<circle cx="'+(cx+23)+'" cy="'+cy+'" class="inkOp" r="4"/>':'');
   const name=inv?'НЕ':t.op==='&'?'И':'ИЛИ';
   const negative=points.filter(p=>p.inverted).map(p=>'<circle data-gate="!" cx="'+(x0-4)+'" cy="'+p.y+
     '" r="4" class="inkOp"><title>Инверсия</title></circle>').join('');
   ink+='<g data-gate="'+esc(t.op)+'"><title>'+name+'</title>'+symbol+negative+'</g>';
   return {x:cx+(inv?27:19),y:cy}
 }
 let cursor=mid-required/2;
 const pts=[];
 for(const {node,kind,title} of sides){
   const at=emit(node,cursor+9.5);
   const cls=kind==='reset'?'cadOrange':kind==='supply'?'netID':'caption';
   const isSource=kind==='supply';
   const source=isSource&&at.y<mid-25?
     path('M'+at.x+' '+at.y+'H'+result+'V'+(mid-18),'wire')+tri(result,mid-18,90):
     link(at.x,at.y,result-21,true);
   ink+='<g data-condition="'+kind+'">'+(isSource?source:link(at.x,at.y,join))+
       txt(join-11,at.y-8,title,cls,'end')+'</g>';
   if(!isSource)pts.push(at.y);
   cursor+=node.h+19
 }
 const lo=Math.min(...pts,mid),hi=Math.max(...pts,mid);
 const latency=[q.delay_ms!=null?'Задержка '+num(q.delay_ms)+' мс':'',q.release_ms!=null?'Удержание '+num(q.release_ms)+' мс':''].filter(Boolean);
 const functional=q.behavior==='hold'?'pulse':q.behavior==='ton'?'onDelay':q.behavior==='tof'?'offDelay':
   q.behavior==='edge'?'trigger':['latch','qualify'].includes(q.behavior)?'memory':null;
 const mark=schemaInk.signal(id);
 let gate=(pts.length?ln(join,lo-10,join,hi+10,'inkPort')+link(join,mid,result-21):'')+schemaInk.figure(mark,result,mid,1.2,'var(--accent)');
 if(functional&&functional!==mark)gate+=schemaInk.figure(functional,join+23,mid-20,.85,'var(--ink)');
 gate+=txt(result,mid+32,id,'netID')+latency.map((v,i)=>txt(result,mid+50+i*17,v,'caption')).join('');
 ink+=group('showFn',rect(join-2,mid-53,138,115,'hotzone',0)+gate,id,q.title+' · '+word(q.expr||''));
 if(consumes.length){
   const a=mid-(consumes.length-1)*26;
   ink+=ln(result+24,mid,exit,mid,'inkLink')+(consumes.length>1?ln(exit,a,exit,2*mid-a,'inkLink'):'');
   consumes.forEach(({id:k},i)=>{const y=a+i*52;ink+=link(exit,y,exit+36)+port(k,y,false)})
 }
 if(q.expr&&!terms.expr)ink+=txt(24,height-16,'Нет разбора формулы. Откройте исходное условие.','cadOrange','start');
 draw(width,height,ink,'Входов '+inUse.size+' · получателей '+targets.length+' · '+id);
 viewLegend([...(q.supply?[['solid','Питание']]:[]),['dashed','Зависимость'],['selected','Перейти к функции']])
}
