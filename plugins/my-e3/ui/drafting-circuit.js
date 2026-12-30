/* Display the selected command in one measured frame. The power trace and
 * contact states come from the same reducer as the individual path view. */
const pathLabels={SET:'Включение',RESET:'Снятие',TRIGGER:'Взвод'};
function routeTerminal(q,key){
 return key==='SET'?q.request:key==='RESET'?q.reset:q.trigger
}
function draftTextWidth(value,face='600 13px',mono=true){
 const ctx=draftTextWidth.ctx??=document.createElement('canvas').getContext('2d');
 const family=getComputedStyle(document.documentElement).getPropertyValue(mono?'--mono':'--font');
 ctx.font=face+' '+family;
 return Math.ceil(ctx.measureText(value??'').width)
}
function draftCircuitSize(tree,pins){
 if(tree.type==='a'){
  const c=tree.wire;
  const w=Math.max(72,draftTextWidth(c.drive)+22,pins?contactWidth(c):0);
  return {...tree,w,h:(pins?76:49)+(schemaInk.operator(c)?24:0)}
 }
 const children=tree.children.map(x=>draftCircuitSize(x,pins)),series=tree.type==='s';
 const sum=k=>children.reduce((a,t)=>a+t[k],0);
 const max=k=>Math.max(0,...children.map(t=>t[k]));
 return {...tree,children,w:series?sum('w'):max('w')+48,h:series?Math.max(49,max('h')):sum('h')}
}
function pathWire(x,y,u,v,live){
 return ln(x,y,u,v,live?'wire live':'wire dead')
}
function displayPivot(x,y,on){
 return '<circle cx="'+x+'" cy="'+y+'" r="3.4" class="pivot '+(on?'closed':'')+'"/>'
}
function draftBranch(t,x,y,state,pins){
 if(t.type==='s'){
  let layer='';
  for(const piece of t.children){layer+=draftBranch(piece,x,y,state,pins);x+=piece.w}
  return layer
 }
 if(t.type==='p'){
  const a=x+10,b=x+t.w-10;
  let cursor=y-t.h/2,body='',high=y,low=y;
  const taps=[];
  for(const piece of t.children){
   const cy=cursor+piece.h/2,left=x+(t.w-piece.w)/2;
   taps.push(cy);
   cursor+=piece.h;
   if(piece.live){high=Math.min(high,cy);low=Math.max(low,cy)}
   body+=pathWire(a,cy,left,cy,piece.live)+draftBranch(piece,left,cy,state,pins)+pathWire(left+piece.w,cy,b,cy,piece.live)
  }
  const bus=u=>pathWire(u,taps[0],u,taps.at(-1),false)+(low>high?pathWire(u,high,u,low,true):'')+
    junctionYs(taps,y).map(yy=>dot(u,yy,3,t.live&&yy>=high&&yy<=low?'var(--safe)':'var(--ghost)')).join('');
  return body+pathWire(x,y,a,y,t.live)+bus(a)+bus(b)+pathWire(b,y,x+t.w,y,t.live)
 }
 const c=t.wire,mid=x+t.w/2,contactState=drawContact(c,state),closed=contactState.closed;
 const nc=(c.mechanical||c.kind)==='nc';
 const line=schemaInk.contact(c,mid,y,18,closed,t.live,sel.control!=='BUS'&&opts.normalSigns);
 const lift=schemaInk.operator(c)?32:15;
 const caption=txt(mid,y-lift,c.drive,'tech'+(t.live?' hotText':''));
 const pinText=pins?txt(mid,y+21,contactLabel(c),c.pins?.length===2?'small':'small warn')+txt(mid,y+37,c.owner,'small'):'';
 const under=pathWire(x,y,mid-18,y,t.live)+pathWire(mid+18,y,x+t.w,y,t.live);
 const exact=c.pins?.length===2?'':' · Выводы не назначены';
 const hint=[c.owner,c.drive,contactLabel(c),nc?'НЗ':'НО',closed?'В кадре замкнут':'В кадре разомкнут',c.left+' → '+c.right].join(' · ')+exact;
 return group('contact',rect(x+2,y-lift-14,t.w-4,lift+(pins?57:34),'hotzone',0)+under+line+caption+pinText,c.id,hint)
}
function bankLayout(ids,width){
 const columns=Math.max(1,Math.floor((width-40)/Math.max(132,...ids.map(id=>draftTextWidth(id,'12px')+68))));
 const count=Math.ceil(ids.length/columns);
 return {count,columns:count?Math.ceil(ids.length/count):1}
}
function draftCoils(ids,width,state,layout){
 let art='';
 for(let i=0;i<ids.length;i++){
  const id=ids[i],c=coil[id],index=i%layout.columns;
  const w=(width-40)/layout.columns,x=20+index*w,y=81+Math.floor(i/layout.columns)*36;
  const picked=!!state[c.supply]&&(!!state[c.driver]!==!!c.invert);
  const ink=picked?'var(--safe)':'var(--ghost)';
  const tag=txt(x+55,y+4,id,'small'+(picked?' coilOn':''),'start');
  const coilGlyph=glyph('coil',x+29,y,2.45,false,ink);
  const cue=picked?rect(x+22.875,y-12.25,12.25,24.5,'enabledCoil',0):'';
  const divider=index?ln(x,y-11,x,y+11,'thin'):'';
  art+=group('body',divider+rect(x+1,y-16,w-2,32,'hotzone',0)+cue+coilGlyph+tag,id,
   [id,c.driver,c.supply,picked?'Под напряжением':'Без напряжения'].join(' · '))
 }
 return art
}
function linkedRoutes(q,kind,state,source){
 const keys=kind==='ALL'?Object.keys(pathLabels).filter(k=>Object.hasOwn(q.branches||{SET:1},k)):[kind];
 const routes=[];
 for(const k of keys){
  const target=routeTerminal(q,k);
  const items=(q.group?q.points:q.branches?.[k]||[]).map(id=>contacts[id]);
  const all=routeTree(items,q.source,target);
  const active=conductingBranches(all.root,state,source);
  routes.push({key:k,target,all,active,shape:draftCircuitSize(all.root,opts.showPins)})
 }
 return routes
}
function draftCommand(q,routes,state,frame,v,source){
 const contactsInView=routes.flatMap(item=>item.all.arr);
 const drivers=uniq(contactsInView.map(c=>c.owner)).filter(k=>coil[k]);
 const single=routes.length===1,memory=mem[q.signal],rec=names[q.signal]||{};
 const withCoils=drivers.length&&syms?.coil;
 const labelOf=key=>single&&Object.keys(q.branches||{SET:1}).length===1?q.signal:pathLabels[key];
 const blockW=Math.max(178,...routes.map(r=>Math.max(draftTextWidth(labelOf(r.key))+98,draftTextWidth(r.target,'12px')+53)));
 const margin=Math.max(40,Math.ceil(draftTextWidth(q.source,'12px')/2)+18);
 const width=Math.max(1080,...routes.map(r=>r.shape.w+margin+blockW+139),draftTextWidth(q.signal)+draftTextWidth(v.title,'600 16px',false)+450);
 const bank=bankLayout(drivers,width);
 const top=withCoils?64+bank.count*36:65;
 const rowTop=top+49,output=width-blockW-28;
 const trail=memory?.ms!=null?(memory.kind==='hold'?'Удержание ':'Задержка ')+num(memory.ms)+' мс':'';
 const title=String(v.title||rec.title||q.signal);
 const serial=draftTextWidth(q.signal)+55;
 let s=group('function',schemaInk.figure(schemaInk.signal(q.signal),37,21,1.1,'var(--accent)')+
    txt(67,26,q.signal,'zone','start')+txt(serial+46,26,title,'title','start'),q.signal,title);
 const value=state[q.signal];
 s+=txt(width-20,26,'Выход = '+(value??'—'),'zone '+(value===1?'g':''),'end');
 const frameLabel=(opts.normalSigns?'Исходные УГО   ·   ':'')+'Кадр '+frame.seq+'  ·  '+frame.scenario+'  ·  '+num(frame.t)+' мс';
 s+=txt(21,47,frameLabel,'small','start');
 if(trail)s+=txt(width-20,47,trail,'small','end');
 s+=ln(20,58,width-20,58,'thin');
 if(withCoils)s+=draftCoils(drivers,width,state,bank)+ln(20,top+4,width-20,top+4,'thin');
 const srcLabel=q.supply_unassigned?'Источник не задан':q.supply==='DRY'?'Сухой контакт':q.supply;
 const suffix=q.supply_unassigned?'':q.source;
 s+=txt(24,top+33,srcLabel,q.supply_unassigned?'tech warn':'tech','start');
 if(suffix)s+=txt(24+draftTextWidth(srcLabel)+15,top+33,suffix,'small','start');
 if(q.back)s+=txt(width-28,top+33,'Возврат   '+q.back,'small','end');
 const gap=opts.showPins?22:17;
 let cursor=rowTop,axes=[];
 for(const row of routes){
   const {key,shape,target,active}=row,h=Math.max(opts.showPins?90:76,shape.h);
   const y=cursor+h/2;
   axes.push(y);
   const from=margin+(output-margin-shape.w)/2;
   const first=shape.w>0?from:margin,last=first+shape.w;
   s+=pathWire(margin,y,first,y,active)+draftBranch(shape,first,y,state,opts.showPins)+pathWire(last,y,output,y,active);
   const stateText=q.supply_unassigned?'?':active?'1':'0';
   const note=q.supply_unassigned?'Только логическое условие':!source?'Нет питания':active?'Путь замкнут':'Путь разомкнут';
   const sign=Object.keys(q.branches||{SET:1}).length===1?schemaInk.signal(q.signal):schemaInk.port(key);
   const inner=rect(output,y-25,blockW,55,'hotzone',0)+
      schemaInk.figure(sign,output+16,y,1,active?'var(--safe)':'var(--ink)')+
      txt(output+48,y-2,labelOf(key),'tech '+(active?'g':''),'start')+
      txt(width-32,y-2,stateText,'tech '+(active?'g':''),'end')+
      txt(output+48,y+17,target,'small','start');
   s+=group(single?'function':'switch',inner,single?q.signal:key,note+' · '+target+(single?'':' · Открыть ветвь'));
   cursor+=h+gap
 }
 const railTop=axes[0]-25,railBottom=axes.at(-1);
 if(!q.supply_unassigned&&q.supply!=='DRY'){
   s+=ln(margin,railTop,margin,railBottom,'wire bus '+(source?'':'dead'))+
      junctionYs(axes,null,[railTop]).map(y=>dot(margin,y,3.5,source?'var(--ink)':'var(--ghost)')).join('');
 }else{
   s+=axes.map(y=>displayPivot(margin,y,false)).join('');
 }
 const foot=cursor-gap+14;
 s+=ln(20,foot,width-20,foot,'thin');
 const m=memory?.implementation||rec.evidence||'';
 const physical=contactsInView.filter(c=>c.pins?.length!==2).length;
 const warn=physical?'Групп без номеров выводов   '+physical:'';
 const reserve=warn?draftTextWidth(warn,'12px')+40:0;
 const lower=m&&draftTextWidth(m,'12px',false)<width-reserve-60?m:'';
 s+=txt(22,foot+24,lower,'caption','start');
 if(warn)s+=txt(width-22,foot+24,warn,'small warn','end');
 const status='Контактов '+contactsInView.length+' · '+(q.supply_unassigned?'Питание не назначено.':memory?'У ветви — состояние пути. Вверху — выход с учётом времени и сброса.':q.signal+' = '+(value??'—'));
 draw(width,foot+40,s,status);
 linkSchematicParts();
 viewLegend([['energised','Путь замкнут'],['inactive','Вне пути'],...(q.supply_unassigned?[['incomplete','Нет источника']]:[])])
}
function linkSchematicParts(){
 const field=$('field');
 const groups=$s('g[data-a="contact"],g[data-a="body"]',field);
 const owner=node=>node.dataset.a==='body'?node.dataset.k:contacts[node.dataset.k]?.owner;
 const highlight=event=>{
   const node=event.target.closest('g[data-a="contact"],g[data-a="body"]');
   const pick=node&&owner(node);
   for(const g of groups)g.classList.toggle('together',!!pick&&owner(g)===pick)
 };
 field.addEventListener('pointerover',highlight);
 field.addEventListener('focusin',highlight);
 const clear=()=>groups.forEach(g=>g.classList.remove('together'));
 field.addEventListener('pointerleave',clear);
 field.addEventListener('focusout',clear)
}
