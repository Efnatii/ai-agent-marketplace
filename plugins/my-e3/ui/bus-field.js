/* A common feed is drawn only for a matching source AND return.
 * The main request is a real contact path. Trigger/reset are ports of
 * the command and never wired in parallel with that path. */
const railPages=new WeakMap();
function busPlan(g){
 const saved=railPages.get(g.items[0]);
 if(saved)return saved;
 const sets=new Map(),units=new Map();
 for(const row of g.items){
   const key=row.group?'tree:'+row.group:'one:'+row.signal;
   if(!sets.has(key))sets.set(key,[]);
   sets.get(key).push(row)
 }
 for(const [key,set] of sets){
   const f=names[set[0].signal];
   const link=f?.target&&['open','close','select_I','select_II','select_Z'].includes(f.strategy)?'drive:'+f.target:key;
   if(!units.has(link))units.set(link,[]);
   units.get(link).push(set)
 }
 const pages=[[]];let height=0;
 const measure=row=>{
   try{return Math.max(84,busShape(linkedRoutes(row,'SET',{},false)[0].all.root).h+20)}
   catch{return 84}
 };
 for(const unit of units.values()){
   const delta=unit.reduce((n,part)=>n+(part[0].group?part[0].points.length/2*48+64:part.reduce((t,row)=>t+measure(row),0)),0);
   if(height&&(height+delta>648||pages.at(-1).flat().length+unit.flat().length>8)){
     pages.push([]);height=0
   }
   pages.at(-1).push(...unit);height+=delta
 }
 railPages.set(g.items[0],pages);
 return pages
}
function busTools(g,q){
 const pages=busPlan(g),n=pages.findIndex(p=>p.flat().includes(q));
 if(pages.length===1)return '';
 const pad=amount=>pages[(n+pages.length+amount)%pages.length][0][0].signal;
 return (opts.railWide?'':cadButton('Предыдущие цепи','cadLine',pad(-1),'prevEvent'))+
   cadButton(opts.railWide?'По группам':'Вся линия','railWide','','power',!!opts.railWide)+
   (opts.railWide?'':cadButton('Следующие цепи','cadLine',pad(1),'nextEvent'))
}
function busFamily(items,state,supply){
 // A shared selector must use the same physical pole and the same common.
 const edges=uniq(items.flatMap(r=>r.points)).map(id=>contacts[id]);
 const targets=new Map(items.map(r=>[r.request,r])),used=new Set(),reached=new Set();
 const at=new Map();
 for(const c of edges){
   if(!c)return null;
   if(!at.has(c.left))at.set(c.left,[]);
   at.get(c.left).push(c)
 }
 const leaf=(key,live)=>{
   if(targets.has(key)){reached.add(key);return {row:targets.get(key),live,depth:0,count:1}}
   const pair=at.get(key)||[],nc=pair.find(c=>(c.mechanical||c.kind)==='nc'),no=pair.find(c=>(c.mechanical||c.kind)==='no');
   if(pair.length!==2||!nc||!no||!no.pair||used.has(no.pair)||!['owner','pair','group_no','drive'].every(k=>no[k]===nc[k]))return null;
   if(nc.pins?.length&&no.pins?.length&&nc.pins[0]!==no.pins[0])return null;
   used.add(no.pair);
   const selected=drawContact(no,state).closed;
   const left=leaf(nc.right,live&&!selected),right=leaf(no.right,live&&selected);
   if(!left||!right)return null;
   return {nc,no,live,selected,left,right,depth:1+Math.max(left.depth,right.depth),count:left.count+right.count}
 };
 const root=leaf(items[0].source,supply);
 if(!root||used.size*2!==edges.length||reached.size!==targets.size)return null;
 // Place leaves that feed the same lamp next to one another. Mirror the
 // symbol with its leads, never relabel the NC and NO contacts.
 const leaves=t=>t.row?[t.row.request]:[...leaves(t.left),...leaves(t.right)];
 const reorder=t=>{
   if(t.row)return;
   reorder(t.left);reorder(t.right);
   const same=leaves(t.left).find(k=>leaves(t.right).includes(k));
   if(!same)return;
   const flip=u=>{if(!u.row){[u.left,u.right]=[u.right,u.left];u.flip=!u.flip;flip(u.left);flip(u.right)}};
   if(leaves(t.left)[0]===same)flip(t.left);
   if(leaves(t.right).at(-1)===same)flip(t.right)
 };
 reorder(root);
 const unit=Math.max(122,...edges.map(c=>draftTextWidth(c.drive)+42));
 return {root,w:unit*root.depth,h:root.count*48+16,unit}
}
function busPairs(p,x,start,end,state,output){
 const leaves=new Map();
 function lay(t,depth,y0){
   if(t.row){
     const cy=y0+24;
     if(!leaves.has(t.row))leaves.set(t.row,[]);
     leaves.get(t.row).push({cy,live:t.live});
     return {y:cy,art:'',head:end-36}
   }
   const a=lay(t.left,depth+1,y0),b=lay(t.right,depth+1,y0+48*t.left.count);
   const cx=start+(depth+.5)*p.unit,cy=(a.y+b.y)/2;
   const sc=2.65,k=t.flip?-1:1,py=cy+3*sc*k;
   const gx=cx+7*sc,tx=gx+12,head=cx-7*sc;
   const lead=(out,node,hot)=>pathWire(gx,out,tx,out,hot)+pathWire(tx,out,tx,node.y,hot)+pathWire(tx,node.y,node.head,node.y,hot);
   const nc=t.flip?b:a,no=t.flip?a:b;
   const symbol='<g data-pair="'+esc(t.no.pair)+'" data-nc="'+esc(t.nc.id)+'" data-no="'+esc(t.no.id)+
     '" transform="translate('+cx+' '+py+') scale(1 '+k+')">'+schemaInk.changeover(0,0,sc,t.selected,false,t.live)+'</g>';
   const groupNo=t.no.group_no!=null?' · '+t.no.group_no:'';
   const caption=txt(cx+15,cy-19,t.no.drive+groupNo,'tech'+(t.live?' hotText':''),'end');
   const both=[t.nc,t.no].map(c=>c.id+' · '+contactLabel(c)+' · '+c.left+' → '+c.right).join('\n');
   return {head,y:py,art:lead(py-6*sc*k,nc,t.live&&!t.selected)+lead(py,no,t.live&&t.selected)+
      group('contact',symbol+caption,t.selected?t.no.id:t.nc.id,both)+a.art+b.art}
 }
 const root=lay(p.root,0,x+8);
 let art=root.art+pathWire(p.tap,root.y,root.head,root.y,p.root.live);
 for(const [row,pts] of leaves){
   const live=pts.some(t=>t.live),yy=(pts[0].cy+pts.at(-1).cy)/2;
   const xx=end-36;
   for(const pt of pts)art+=pathWire(xx,pt.cy,xx,yy,pt.live);
   if(pts.length>1)art+=junctionYs(pts.map(q=>q.cy),yy).map(y=>dot(xx,y,3,live?'var(--safe)':'var(--ghost)')).join('');
   art+=pathWire(xx,yy,end,yy,live)+output(row,yy,live,[])
 }
 return {art,y:root.y}
}
function commonLine(q,state,frame,onlyFamily=false){
 const g=lineGroups().find(g=>g.items.includes(q));
 // A shared-pole allocation is one circuit family. Never widen it to
 // neighbouring loads on this feed or count its outputs as candidates.
 const indexed=onlyFamily?[[g.items.filter(r=>r.group===q.group)]]:busPlan(g);
 const pages=opts.railWide?[indexed.flat()]:indexed,i=pages.findIndex(z=>z.flat().includes(q));
 const items=pages[i],feed=g.common&&state[q.supply]===1,enabled=feed||g.key==='dry';
 const plans=[];
 for(const set of items){
   const pair=set[0].group&&g.common?busFamily(set,state,feed):null;
   if(pair){plans.push(pair);continue}
   for(const row of set){
     try{
       const routes=linkedRoutes(row,'ALL',state,enabled),request=routes.find(r=>r.key==='SET');
       if(!request)throw Error('Нет входа включения');
       const shape=busShape(request.all.root);
       plans.push({row,shape,routes,w:shape.w,h:Math.max(84,shape.h+20)})
     }catch(e){plans.push({row,error:e.message,w:260,h:84})}
   }
 }
 const rows=items.flat(),left=46,end=Math.max(603,132+Math.max(0,...plans.map(p=>p.w)));
 const port=end+125,back=port+52,label=back+33;
 const motors=new Map();
 for(const row of rows){
   const p=names[row.signal];
   if(!g.common||schemaInk.signal(row.signal)!=='motor'||!p?.target)continue;
   const drives=(D.network.actions||[]).filter(a=>a.service===p.target&&a.kind==='mechanical'&&a.start?.endsWith('.ACT'));
   if(drives.length!==1)continue;
   const key=drives[0].start;
   if(!motors.has(key))motors.set(key,{target:p.target,ports:[]});
   motors.get(key).ports.push({row,action:p.strategy})
 }
 const w=label+Math.max(260,...rows.map(row=>draftTextWidth(row.signal)+68))+30;
 const h=104+plans.reduce((a,p)=>a+p.h,0),a=[],b=[];
 let s=schemaInk.figure(g.common?schemaInk.domain(names[q.supply]?.domain):g.key==='dry'?'dry':'alarm',43,26,.92,g.key==='open'?'var(--hot)':'var(--accent)')+
    txt(74,31,g.label,'zone cadBlue','start')+txt(w/2,31,frame.scenario+'   ·   '+num(frame.t)+' мс','tech')+
    txt(w-25,31,onlyFamily?'Общая группа · выходов '+rows.length:rows.length+' из '+g.items.length+(pages.length>1?'  ·  '+(i+1)+' / '+pages.length:''),'caption','end')+ln(24,48,w-24,48,'thin');
 if(g.common){
   s+=txt(left-9,72,q.source,'netID','start')+txt(back+8,72,q.back,'netID','end');
 }else s+=txt(30,72,'Независимые цепи','caption','start');
 s+=txt(label,72,'Выход','caption','start');
 function output(row,y,live,aux,error){
   const title=fn[row.signal]?.title||names[row.signal]?.title||row.signal;
   const status=state[row.signal],picked=row===q;
   const unassigned=g.key==='open',color=unassigned?'var(--hot)':status===1?'var(--safe)':'var(--ink)',type=schemaInk.signal(row.signal);
   const stem=[...motors.values()].flatMap(m=>m.ports).find(x=>x.row===row);
   const pieces=rect(end-6,y-24,w-end-12,48,'hotzone',0)+
     (picked?ln(label-12,y-17,label-12,y+17,'inkFocus'):'')+
     txt(label,y-1,row.signal,picked?'tech cadBlue':'tech','start')+
     txt(w-30,y-1,status??'?',status===1?'tech g':'tech','end')+
     txt(label,y+16,clipped(title,38),'caption','start');
   let ink='';
   if(!error){
     // Auxiliary port indications are functional only. They never join the feed.
     if(stem){
       // The controller has separate command ports for one mechanism.
       // Draw the resulting action as a signal. Do not tie the wires together.
       const mark=({select_I:'I',select_Z:'0',select_II:'II',close:'I',open:'0'})[stem.action];
       Object.assign(stem,{y,on:status===1});
       ink+=pathWire(end,y,port-66,y,live)+displayPivot(port-66,y,live)+txt(port-78,y-9,mark,'tech');
     }else if(unassigned){
       ink+=pathWire(end,y,port-35,y,false)+displayPivot(port-35,y,false)+
          schemaInk.figure(type,port,y,1,color)+displayPivot(port+35,y,false)+txt(port+36,y-11,'?','cadOrange')
     }else{
       ink+=pathWire(end,y,port-16,y,live)+schemaInk.figure(type,port,y,1,color);
       if(g.common){
         b.push(y);ink+=ln(port+16,y,back,y,'wire cadReturn')
       }else ink+=displayPivot(port+21,y,false)
     }
     aux.forEach(r=>{
       const yy=y+(r.key==='TRIGGER'?-21:21);
       ink+='<g data-input="'+esc(r.key)+'"><title>'+esc(pathLabels[r.key]+' · '+r.target)+'</title>'+
         schemaInk.figure(schemaInk.port(r.key),end+34,yy,.78,r.active?'var(--safe)':'var(--muted)')+
         txt(end+59,yy+4,Number(r.active),r.active?'copper':'inkTag')+'</g>'
     })
   }else ink=txt(end+8,y+5,'Нет пути','cadOrange','start');
   return '<g data-circuit="'+esc(row.signal)+'" data-source-state="'+(unassigned?'unassigned':g.common?'supply':'dry')+
     '" data-result="'+esc(status??'?')+'">'+group('cadCircuit',pieces+ink,row.signal,row.signal+' · '+title+' · '+(error||'Открыть цепь'))+'</g>'
 }
 let y=86;
 for(const p of plans){
   if(p.root){
     p.tap=left;
     const r=busPairs(p,y,left+(end-left-36-p.w)/2,end,state,output);
     s+=r.art;a.push(r.y)
   }else{
     const cy=y+p.h/2;
     if(p.error)s+=txt(left+30,cy+4,p.error,'cadOrange','start')+output(p.row,cy,false,[],p.error);
     else {
       const start=left+(end-left-p.w)/2;
       if(g.common)a.push(cy);else s+=displayPivot(left,cy,false);
       s+=pathWire(left,cy,start,cy,p.shape.live)+draftBranch(p.shape,start,cy,state,false)+
          pathWire(start+p.shape.w,cy,end,cy,p.shape.live)+output(p.row,cy,p.shape.live,p.routes.filter(r=>r.key!=='SET'))
     }
   }
   y+=p.h
 }
 for(const [key,motor] of motors){
   const anchors=motor.ports.filter(c=>c.y!=null);
   if(!anchors.length)continue;
   const mid=(anchors[0].y+anchors.at(-1).y)/2;
   const on=anchors.filter(t=>t.on).length;
   const pen=on>1?'var(--danger)':on?'var(--safe)':'var(--ink)';
   const aim=DUTY[motor.target],tag=aim?.tag||motor.target;
   let ink='';
   anchors.forEach((t,j)=>{
     const change=anchors.length===1?0:9*(2*j/(anchors.length-1)-1);
     const x=port-45,yy=mid+change;
     ink+='<g data-command="'+esc(t.row.signal)+'">'+
       path('M'+(port-62)+' '+t.y+'H'+x+'V'+yy+'H'+(port-21),t.on?'inkLink on':'inkLink')+
       tri(port-21,yy,0,t.on?pen:'var(--muted)')+'</g>'
   });
   b.push(mid);
   ink+=schemaInk.figure('motor',port,mid,1.26,pen)+txt(port,mid-26,tag,'netID')+
      ln(port+18,mid,back,mid,'wire cadReturn');
   s+='<g data-mechanism="'+esc(key)+'">'+group(aim?'duty':null,ink,motor.target,key+' · '+(aim?.title||tag))+'</g>'
 }
 const rail=(x,ys,cls,c)=>!ys.length?'':ln(x,84,x,Math.max(...ys),'wire bus '+cls)+
   junctionYs(ys,null,[84]).map(cy=>dot(x,cy,3.4,c)).join('');
 if(g.common)s+=rail(left,a,feed?'live':'dead',feed?'var(--safe)':'var(--ghost)')+rail(back,b,'cadReturn','var(--muted)');
 draw(w,h,s,(onlyFamily?'Общая группа · отдельного сравнения нет':g.common?'Общая линия · '+q.supply:'Отдельные цепи')+' · кадр '+frame.seq);
 if(typeof linkSchematicParts==='function')linkSchematicParts();
 viewLegend([['energised','Путь замкнут'],['selected','Выбрано'],...(motors.size?[['dashed','Команда приводу']]:[]),...(plans.some(p=>p.routes?.length>1)?[['eventInput','↑ Взвод   ↓ Сброс']]:[]),...(g.key==='open'?[['incomplete','Источник не задан']]:[])])
}
function busShape(t){
 if(t.type==='a'){
   return {...t,w:Math.max(69,draftTextWidth(t.wire.drive)+19),h:schemaInk.operator(t.wire)?58:36}
 }
 const kids=t.children.map(busShape),series=t.type==='s';
 const max=k=>Math.max(0,...kids.map(a=>a[k])),sum=k=>kids.reduce((s,a)=>s+a[k],0);
 return {...t,children:kids,w:series?sum('w'):max('w')+46,h:series?Math.max(36,max('h')):sum('h')}
}
