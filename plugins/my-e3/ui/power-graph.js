/* One-line projection of the selected network. Membership follows terminal names.
   An inferred short through a conversion or an unresolved port is never drawn. */
const deviceKind={
 breaker:'Автомат',fuse:'Предохранитель',current_sensor:'Измерение тока',
 neutral:'Нейтраль',protective:'Защитный проводник',contactor:'Контактор',limiter:'Ограничитель',
 shunt:'Шунт',acdc:'Преобразователь',diode:'Диод',return:'Возврат',switch:'Выключатель',
 rcd:'Дифзащита',isolation:'Развязка',stabilizer:'Стабилизатор',transfer:'Переключатель',
 storage:'Накопитель',regulated:'Регулятор',rcd_sensor:'Датчик утечки'
};
function signedDC(key){
 const verified=typeof M==='undefined'?[]:M.dc_names||[];
 return verified.find(x=>x.device===key||x.limiter_device===key||x.duty===key)
}
function powerName(d){
 const pair=signedDC(d.id);
 return pair?.device===d.id?pair.converter_tag:d.label||d.id
}
function powerDutyCaption(d){
 const pair=signedDC(d.id);
 return pair?.duty===d.id?[pair.limiter_tag,pair.converter_tag].filter(Boolean).join(' → '):d.tag||d.id
}
function powerModes(){
 const names={main:'Однолинейная',part:'Ветвь',all:'Все значения'};
 return (M.view_rules?.power_order||Object.keys(names)).filter(k=>k!=='main'||D.ac_plan||D.network?.arcs?.length||hasSection('ac_plan')).map(k=>[k,names[k]]);
}
function dutyList(){
 const r=M.view_rules||{},preferred=new Map((r.first||[]).map((k,i)=>[k,i]));
 const owner=new Map(M.modules.flatMap(m=>(m.duties||[]).map(d=>[d.id,m.id])));
 const key=d=>String((r.sort==='zone'?d.zone:r.sort==='module'?owner.get(d.id):'')||'')+' '+(d.tag||d.id);
 return Object.values(DUTY).sort((a,b)=>((preferred.get(a.id)??Infinity)-(preferred.get(b.id)??Infinity))||
   key(a).localeCompare(key(b),'ru',{numeric:true})||a.id.localeCompare(b.id))
}
function powerSymbol(d,x,y,flip=false,preview=false){
 const k=d?.role==='ISOLATOR'?'isolator':d?.kind;
 let item={breaker:['breaker',8],fuse:['fuse',8],contactor:['g755_contactor_no',7],switch:['g755_switch',7],isolator:['g755_isolator',7],
   diode:['g730_diode',8,true],acdc:['g737_convert_rectifier',12,true],isolation:['g723_fig1',17],
   current_sensor:['g723_ct_i',12],limiter:d?.ohm!=null?['resistor',8,true]:null,
   shunt:['g755_no',7],rcd_sensor:['g767_diff',5,true],regulated:['g737_convert_dc',12,true],
   transfer:preview?['g755_co_neutral',7]:null}[k];
 const [sign,span,flat]=item||[];
 let s='';
 if(sign&&(syms?.[sign]||M.stencils?.[sign])?.draw?.length)s=glyph(sign,0,0,16/span,flat,'var(--ink)');
 else if(preview&&k==='protective')s=schemaInk.figure('protective',0,0,.8);
 else if(['neutral','protective','return'].includes(k))s=ln(-16,0,16,0,k==='protective'?'wire earthLine':'wire');
 else if(['rcd','stabilizer','storage'].includes(k))s=schemaInk.figure(k,0,0);
 if(k==='breaker'||k==='contactor'||k==='rcd')schemaInk.validate(k,s);
 const probe=k==='rcd'?(D.network?.devices||[]).find(t=>t.kind==='rcd_sensor'&&!t.integrated&&t.source===d.id):null;
 const attrs=k==='rcd'?' data-rcd="'+esc(d.id)+'" data-sensor="'+esc(probe?.id||'')+'"':'';
 const pick=!preview&&d?.id&&s&&!['neutral','protective','return'].includes(k)
   ?a('device',d.id)+'tabindex="0" role="button" aria-label="'+esc(powerName(d))+'"':'';
 const hit=pick?'<title>'+esc(powerName(d))+'</title><rect x="-16" y="-10" width="32" height="20" fill="transparent" stroke="none"/>':'';
 return s?'<g '+pick+' data-sign="'+esc(sign||k)+'" data-device="'+esc(d.id||'')+'"'+attrs+' transform="translate('+x+' '+y+') scale('+(flip?-1:1)+' 1)">'+hit+s+'</g>':''
}
function powerRoutes(list=dutyList()){
 const map=new Map(by(D.network.arcs||[],'service'));
 const bus=n=>String(n).replace(/\.L[123]?$/,'');
 return list.map(d=>{
   const arcs=map.get(d.id)||[],active=arcs.filter(a=>!['protective','neutral','return'].includes(a.kind)&&!/\.(N|PE|0)$/.test(a.left));
   const edges=active.length?active:arcs;
   const out=new Set(edges.map(x=>x.right));
   const first=edges.find(x=>!out.has(x.left))||edges[0];
   let node=first?.left,route=[],seen=new Set();
   while(node!=null&&!seen.has(node)){
     seen.add(node);
     const p=edges.filter(e=>e.left===node);
     if(p.length!==1)break;
     route.push(p[0]);node=p[0].right;
   }
   const forks=first?edges.filter(a=>a.left===first.left):[];
   return {d,arcs,first,forks,route,root:first?bus(first.left):null,end:node==null?null:bus(node)}
 })
}
function power(){
 const list=dutyList();
 if(!list.length){setbar('');return sheet(note('Силовые назначения отсутствуют.'))}
 if(!Object.hasOwn(DUTY,opts.duty))opts.duty=list[0].id;
 if(sel.power==='main'&&D.ac_plan)return acDiagram();
 if(sel.power==='main'&&D.network.arcs?.length)return networkOverview(list);
 if(sel.power==='main')sel.power='all';
 setbar(modeBar()+(sel.power==='part'?combo('duty',list.map(x=>[x.id,powerDutyCaption(x)+' · '+x.title]),opts.duty,'Назначение')+
   (powerModes().some(([m])=>m==='main')?cadButton('Сети и ветви','boardBack',opts.duty,'power'):'')+
   (existsTab('parts')?cadButton('Аппараты ветви','powerParts',opts.duty,'parts'):''):inp('Марка, назначение, фаза')));
 if(sel.power==='part')return routeView();
 const count=new Map(by(D.network.arcs||[],'service').map(([k,rows])=>[k,rows.length]));
 return sheet(page(list.filter(x=>match([x,powerDutyCaption(x)])),['Марка','Назначение','Узел','Фаза','Напряжение','Полюса','In / Ir, А','Участки'],q=>
   tr([schemaInk.swatch(schemaInk.duty(q.id))+mono(powerDutyCaption(q)),str(q.title),str(q.zone),str(q.phase),str(q.domain),str(q.poles),str(q.amps)+(q.trip!=null?' / '+q.trip:''),val(count.get(q.id)||0,0)],'route',q.id)),list.length+' назначений · '+D.network.devices.length+' элементов · '+D.network.arcs.length+' участков')
}
function boardPlanes(rows){
 const entries=rows.filter(x=>x.d.class==='entry'&&x.end&&x.end!==x.root&&x.route.length);
 const groupable=rows.filter(x=>x.root&&!entries.includes(x));
 const sections=new Map(by(groupable,x=>x.root).map(([name,items])=>[name,{name,items,entry:entries.find(t=>t.end===name)}]));
 for(const e of entries)if(!sections.has(e.end))sections.set(e.end,{name:e.end,entry:e,items:[]});
 const used=new Set(),pages=[];
 for(const [name,l] of sections){
   const bridge=l.items.find(x=>x.d.class==='tie'&&x.end!==x.root&&sections.has(x.end)&&x.route.length&&!used.has(x.end));
   if(!bridge||used.has(name))continue;
   const r=sections.get(bridge.end);
   pages.push({left:{...l,items:l.items.filter(x=>x!==bridge)},right:r,bridge});
   used.add(name);used.add(r.name)
 }
 // Put the two upstream feeders together only if the actual ties bind their sections.
 for(const p of pages.slice()){
   const a=p.left.entry?.root,b=p.right.entry?.root;
   if(a&&b&&a!==b&&sections.has(a)&&sections.has(b)&&!used.has(a)&&!used.has(b)){
     pages.push({left:sections.get(a),right:sections.get(b)});
     used.add(a);used.add(b)
   }
 }
 for(const b of sections.values())if(!used.has(b.name))pages.push({left:b});
 const detached=rows.filter(x=>!x.root||x.d.class==='entry'&&entries.includes(x)&&sections.get(x.end)?.entry!==x);
 if(detached.length)pages.push({detached});
 for(const p of pages){
   const banks=[p.left,p.right].filter(Boolean);
   p.refs=p.detached||[...banks.flatMap(b=>[b.entry,...b.items]),p.bridge].filter(Boolean);
   p.key=p.refs.map(x=>x.d.id)[0];
   p.label=(p.detached?'Без собственного пути':banks.map(b=>b.name).join('   /   '))+'   ·   '+p.refs.length
 }
 return pages
}
function networkOverview(list){
 const pages=boardPlanes(powerRoutes(list));
 const target=pages.find(p=>p.key===opts.boardPlane)||pages.find(p=>p.refs.some(x=>x.d.id===opts.duty))||pages[0];
 if(!target)return sheet(note('В расчёте нет участков сети.'));
 opts.boardPlane=target.key;
 setbar(modeBar()+combo('boardPlane',pages.map(x=>[x.key,x.label]),target.key,'Линии и секции')+
   combo('boardRoute',[['','Перейти к ветви…'],...list.map(x=>[x.id,powerDutyCaption(x)+' · '+x.title])],'','Открыть ветвь')+
   (existsTab('parts')?cadButton('Силовые аппараты','powerParts','','parts'):''));
 if(target.detached)return sheet(table(['Назначение','Связанный узел','Основание'],target.detached.map(({d})=>
    tr([str(d.title),str(DUTY[d.service]?.title||d.service),str(d.reference)],'route',d.id))),'Отдельного пути между полюсами нет.');
 const {left,right,bridge}=target,two=!!right;
 const longest=Math.max(1,...target.refs.filter(x=>x!==bridge).map(x=>x.route.length));
 const mid=664+(two?70*Math.max(0,longest-2):35*Math.max(0,longest-6)),w=mid*2;
 const maxRows=Math.max(left.items.length,right?.items.length||0);
 function stage(row){
   const route=[],seen=new Set(),effects=(D.network.actions||[]).filter(e=>e.service===row.d.id&&e.kind==='conversion');
   let net=row.first?.left;
   while(net&&!seen.has(net)){
     seen.add(net);
     const edges=row.arcs.filter(e=>e.left===net);
     if(!edges.length||edges.length>2||edges.some(e=>e.right!==edges[0].right))break;
     net=edges[0].right;
     route.push(edges);
     const effect=effects.find(e=>e.input?.includes(net));
     if(effect&&devices[effect.start])return {effect,route}
   }
   return null
 }
 const conversions=new Map(two?[]:target.refs.map(row=>[row.d.id,stage(row)]).filter(([,v])=>v));
 const spans=Math.max(1,...[...conversions.values()].map(e=>e.route.length));
 const complex=target.refs.some(x=>x.forks.length>1)||conversions.size>0;
 const yTop=bridge||left.entry||right?.entry?142:76,dy=complex?105:64,yFirst=yTop+69,h=yFirst+Math.max(maxRows-1,0)*dy+(complex?74:48);
 let art='';
 const label=x=>powerDutyCaption(x.d)+' · '+x.d.title;
 const mark=(row,s)=>'<g data-service="'+esc(row.d.id)+'" data-root="'+esc(row.root)+'">'+
    group('route',s,row.d.id,label(row)+' · '+row.arcs.length+' уч.')+'</g>';
 function bank(b,side){
   const west=side===-1,x=two?mid+side*230:176,start=west?'end':'start',other=west?'start':'end';
   const ids=b.items.map((_,i)=>yFirst+i*dy),last=ids.at(-1)??yTop;
   const railStart=b.entry?yTop-25:bridge?yTop:yTop-13;
   const isPE=b.name==='PE',lineStyle='wire bus '+(isPE?'earthLine':'cadBus');
   art+=ln(x,railStart,x,last,lineStyle)+txt(x+side*20,yTop+7,b.name,'zone cadBlue',start);
   if(b.entry){
     const e=b.entry,d=e.d,first=devices[e.first.device],has=powerSymbol(first,0,0);
     const pos=yTop-65;
     const icon=has?'<g transform="translate('+x+' '+pos+')rotate(90)">'+has+'</g>':rect(x-15,pos-14,30,28,'unit',0);
     art+=mark(e,txt(x,24,e.root,'tech cadBlue')+ln(x,34,x,pos-16)+icon+ln(x,pos+16,x,railStart)+
       txt(x+side*24,pos-3,d.tag||d.id,'tech',start)+txt(x+side*24,pos+17,clipped(d.title,35),'caption',start)+
       txt(x-side*25,pos+5,[d.amps!=null?'In '+d.amps+' А':'',d.trip!=null?'Ir '+d.trip+' А':''].filter(Boolean).join(' · '),'caption',other))
   }
   const joints=new Set(junctionYs(ids,bridge?yTop:null,[railStart]));
   if(joints.has(yTop))art+=dot(x,yTop,3.4,'var(--accent)');
   b.items.forEach((row,i)=>{
     const y=ids[i],tip=x+side*(two?mid-267:w-399),cx=x+side*68,d=row.d;
     const startArc=row.route[0]||row.forks.find(e=>e.kind==='breaker')||row.first;
     const q=devices[startArc.device],symbol=powerSymbol(q,cx,y,west);
     const u=tip-side*10;
     const tag=d.tag||d.id;
     const rating=[d.phase,d.amps!=null?d.amps+' А':'',d.trip!=null&&d.trip!==d.amps?'Ir '+d.trip+' А':''].filter(Boolean).join('   ');
     const sensor=D.network.devices.find(t=>t.kind==='rcd_sensor'&&t.integrated&&t.source===q?.id);
     const block=symbol||rect(cx-23,y-12,46,24,'unit',1)+txt(cx,y+4,clipped(q?.role||q?.kind||tag,5),'caption');
     const series=row.route[0]===startArc?row.route.slice(1):[];
     const room=Math.max(9,Math.floor((Math.abs(tip-cx)-63-70*series.length)/8.5));
     const title=clipped(d.title,Math.min(room,two?32:82));
     const profile=deviceKind[q?.kind]||q?.kind||tag;
     if(conversions.has(d.id)){
       const {effect,route}=conversions.get(d.id),cv=devices[effect.start],m=cx+118*(spans-1)+166;
       let detail=txt(cx+118*(spans-1),y-32,tag,'tech'),tail=x;
       route.forEach((parallel,j)=>{
          const X=cx+118*(spans-route.length+j),a=X-34,z=X+34;
          detail+=ln(tail,y,a,y);
          if(parallel.length===2)detail+=ln(a,y-15,a,y+15)+ln(z,y-15,z,y+15)+dot(a,y,2.9)+dot(z,y,2.9);
          parallel.forEach((e,i)=>{
            const ey=y+(parallel.length===2?(i?15:-15):0),p=devices[e.device];
            detail+=ln(a,ey,X-16,ey)+(powerSymbol(p,X,ey)||rect(X-16,ey-7,32,14,'unit',0))+ln(X+16,ey,z,ey);
            if(p?.ohm!=null)detail+=txt(X+46,ey-4,num(p.ohm)+' Ом','caption','start');
            if(parallel.length===1&&p?.amps!=null)detail+=txt(X,ey+25,num(p.amps)+' А','caption')
          });
          tail=z
       });
       detail+=ln(tail,y,m-16,y)+(powerSymbol(cv,m,y)||rect(m-16,y-14,32,28,'unit',1))+
         txt(m,y-26,signedDC(cv.id)?.converter_tag||deviceKind[cv.kind]||cv.kind,'caption')+txt(m,y+32,cv.rating||'','caption')+
         ln(m+16,y,tip,y,'wire cadBus')+tri(tip,y,0,'var(--accent)')+txt(m+44,y-9,effect.end,'tech cadBlue','start');
       art+=mark(row,rect(x,y-47,tip-x,94,'hotzone')+detail+(joints.has(y)?dot(x,y,3.4,'var(--accent)'):'')+
             txt(u,y-9,title,'cadLabel',other)+txt(u,y+20,rating,'caption',other));
       return
     }
     const selector=row.forks.filter(e=>e.kind==='transfer');
     if(!two&&!i&&!b.entry&&selector.length===2&&selector[0].device===selector[1].device&&startArc.kind==='breaker'){
       const poles=orderedPoles(selector).paired[0],v=cx+138;
       const leg=row.arcs.filter(e=>e.pole===startArc.pole&&e.kind==='contactor');
       let route=[startArc],tail=startArc.right;
       for(const e of leg){if(e.left===tail){route.push(e);tail=e.right}}
       if(poles){
         const shift=72,top=128;
         let selArt=ln(x,y,cx-16,y)+block+txt(cx,y-18,tag,'tech');
         let markX=cx+16;
         route.slice(1).forEach((e,i)=>{
           const ux=v+138*i,dev=devices[e.device];
           selArt+=ln(markX,y,ux-16,y)+(powerSymbol(dev,ux,y)||rect(ux-16,y-10,32,20,'unit'))+txt(ux,y-21,dev.label,'caption');
           markX=ux+16
         });
         const ix=x+shift,iy=y-top;
         selArt+=ln(markX,y,tip,y)+tri(tip,y,0)+txt(u,y-9,title,'cadLabel',other)+txt(u,y+20,rating,'caption',other)+
            txt(markX+28,y+24,tail,'tech cadBlue','start');
         const sy=iy+27;
         selArt+=ln(x,railStart,x,sy)+ln(x,sy,ix-16,sy)+(powerSymbol(devices[poles[0].device],ix,sy,true,true)||rect(ix-16,sy-12,32,24,'unit'))+
           txt(ix,sy-22,'I–0–II','tech');
         for(const p of poles){
            const dir=p.when==='I'?-1:1,vY=sy+dir*3*16/7,endY=sy+dir*19;
            selArt+=path('M'+(ix+16)+' '+vY+'h32V'+endY+'H'+(ix+195))+txt(ix+63,endY-5,p.when,'tech cadBlue','start')+txt(ix+212,endY+4,p.right,'tech','start')
         }
         art+=mark(row,selArt);
         return
       }
     }
     let exit=cx+side*(symbol?16:23),chain='';
     for(const [j,edge]of series.entries()){
       const unit=devices[edge.device],xx=cx+side*(j+1)*70;
       const sign=powerSymbol(unit,xx,y,west);
       chain+=ln(exit,y,xx-side*16,y)+'<g><title>'+esc([unit.label,unit.rcd].filter(Boolean).join(' · '))+'</title>'+
        (sign||rect(xx-16,y-10,32,20,'unit'))+txt(xx,y-16,unit.rcd||({contactor:'КМ',switch:'ВН',fuse:'FU',current_sensor:'ТТ'}[unit.kind])||clipped(deviceKind[unit.kind]||unit.kind,8),'caption')+'</g>';
       exit=xx+side*16
     }
     art+=mark(row,rect(Math.min(x,tip),y-28,Math.abs(tip-x),56,'hotzone')+
       (joints.has(y)?dot(x,y,3.4,'var(--accent)'):'')+ln(x,y,cx-side*(symbol?16:23),y)+block+chain+ln(exit,y,tip,y)+
       tri(tip,y,west?180:0)+txt(cx,y-16,tag,'tech')+
       (sensor?'<g data-sensor="'+esc(sensor.id)+'"><title>'+esc(sensor.label+' · '+sensor.rcd)+'</title>'+
        ln(cx,y+1,cx,y+8,'cadMech')+schemaInk.figure('rcd_sensor',cx,y+16,.86)+'</g>':'')+
       txt(u,y-9,title,'cadLabel',other)+txt(u,y+19,rating,'caption',other)+
       (!symbol&&profile?txt(cx,y+24,profile,'small cadOrange'):''))
   })
 }
 bank(left,two?-1:1);if(right)bank(right,1);
 if(bridge){
   const z=bridge.route,l=mid-230,r=mid+230,step=(r-l)/(z.length+1),y=yTop;
   let s=txt(mid,y-43,bridge.d.title,'title'),previous=l;
   z.forEach((arc,i)=>{
     const x=l+(i+1)*step,d=devices[arc.device];
     s+=ln(previous,y,x-16,y)+(powerSymbol(d,x,y)||rect(x-16,y-10,32,20,'unit',0))+
       txt(x,y-16,d?.label||arc.device,'tech')+txt(x,y+24,deviceKind[d?.kind]||arc.kind,'caption');
     previous=x+16
   });
   art+=mark(bridge,s+ln(previous,y,r,y))
 }
 draw(w,h,art,'Назначения по сетям · '+target.refs.length+' из '+list.length+' · '+(D.network.arcs||[]).length+' участков в расчёте');
 viewLegend([['selected','Общая шина'],['powerInk','Ветвь'],...(conversions.size?[['selected','Выход преобразования']]:[])])
}
function networkDeviceFacts(d){
 const values={'Сеть':d.domain,'Выходная сеть':d.out_domain,'Полюсов':d.poles,'Защита':d.protection,
   'Номинал, А':d.amps,'Уставка, А':d.trip,'Нейтраль, А':d.neutral,'Кривая':d.curve,'Выдержка':d.delay,
   'Измерение':d.ratio,'Дифзащита':d.rcd,'Сопротивление, Ом':d.ohm,'Номинал':d.rating,
   'Энергия, Дж':d.capacity,'Вход':d.input,'Выход':d.output,'Встроен в':d.integrated?d.source:null,
   'Проводимость':d.directed?'Прямая':null,'Подбор':d.selection?.basis,'Документ':d.reference};
 return Object.fromEntries(Object.entries(values).filter(([,v])=>v!=null&&v!==''&&typeof v!=='object'))
}
function networkActions(d){
 return (D.network.actions||[]).filter(x=>x.start===d.id||x.end===d.id||x.end===d.id+'.poles')
}
function showNetworkDevice(k){
 const d=devices[k];if(!d)return;
 const target=DUTY[d.service],poles=D.network.arcs?.filter(q=>q.device===d.id)||[],roles=networkActions(d);
 const ports=roles.map(r=>tr([str(actionKind(r)),mono(r.input?.join(' · ')||r.start),mono(r.output?.join(' · ')||r.end)]));
 const info={'Тип':deviceKind[d.kind]||d.kind,'Позиция':d.id,'Назначение':target?.title||d.service,...networkDeviceFacts(d)};
 const pair=signedDC(k),rated=pair?.device===d.id?pair:null;
 if(rated?.converter_tag){
  info['Позиция']=rated.converter_tag;
  info['Узел']=d.id;
  info['Номинал']=rated.rating;
  info['Основание']=rated.tag_reference;
 }
 if(pair?.limiter_device===d.id){
  info['Позиция']=pair.limiter_tag||d.label||d.id;
  info['Узел']=d.id;
  info['Основание']=pair.tag_reference;
 }
 const article=d.candidate||d.selection?.article;
 if(article)info['Исполнение']=article;
 let h='<svg width="100%" height="62" viewBox="-54 -26 108 52" aria-hidden="true">'+powerSymbol(d,0,0,false,true)+'</svg>'+format(info);
 const graphicRules=(M.screening?.policies||[]).filter(r=>r.target==='symbol:*'||r.target==='symbol:'+d.kind);
 const usedSigns=uniq([...h.matchAll(/data-glyph="([a-z0-9_]+)"/gi)].map(v=>v[1])).filter(k=>syms?.[k]);
 if(graphicRules.length||usedSigns.length)h+=split('Условное обозначение',
   div(graphicRules.map(r=>chip(r.ref,'scopeDetail',r.ref)).join(''),'row')+
   div(usedSigns.map(k=>chip(syms[k].title||k,'glyph',k)).join(''),'row'));
 const sensor=d.kind==='rcd'?(D.network.devices||[]).find(x=>x.kind==='rcd_sensor'&&!x.integrated&&x.source===d.id):null;
 if(sensor)h+=split('Измерительный элемент',chip(sensor.label||sensor.id,'device',sensor.id));
 if(d.kind==='rcd_sensor'&&devices[d.source])h+=split('Аппарат',chip(devices[d.source].label||d.source,'device',d.source));
 if(pair){
  const other=rated?pair.limiter_device:pair.device;
  if(other&&devices[other])h+=split(rated?'Ограничитель на входе':'Преобразователь',chip(powerName(devices[other]),'device',other))
 }
 if(target)h+=div((existsTab('power')?cadButton('Открыть ветвь · '+target.title,'route',d.service,'power'):'')+chip(pair?'Ветвь · '+powerDutyCaption(target):target.tag||target.id,'duty',d.service),'row');
 if(poles.length)h+=split('Полюса',table(['Вход','Выход','Условие'],poles.map(p=>tr([
    mono(p.left),mono(p.right),str(p.gate?p.gate+' = '+(typeof p.when==='boolean'?+p.when:p.when):'—')]))));
 if(rated&&roles.length===1&&roles[0].input?.length&&roles[0].output?.length){
  const r=roles[0];
  h+=split(actionKind(r),format({'Вход':r.input.join(' · '),'Выход':r.output.join(' · ')}))
 }else if(ports.length)h+=split('Связи',table(['Роль','Откуда','Куда'],ports));
 if(!ports.length&&!poles.length)h+=note('Для этого элемента нет отдельных полюсов и воздействий.',true);
 if(d.refs?.length)h+=split('Основания',cites(d.refs));
 side(rated?.converter_tag||d.label||d.id,h+raw(d,'Свойства элемента'))
}
function networkParts(){
 const selected=Object.hasOwn(DUTY,opts.netService)?opts.netService:'';
 let items=D.network.devices.filter(d=>!selected||d.service===selected);
 const buckets=by(items,'kind').sort(([k],[j])=>(deviceKind[k]||k).localeCompare(deviceKind[j]||j,'ru'));
 let kind=buckets.some(([k])=>k===opts.netClass)?opts.netClass:'';
 setbar(combo('bodySource',[['network','Силовые аппараты'],['bodies','Релейные группы']],'network','Состав')+
   combo('netService',[['','Все назначения'],...dutyList().map(d=>[d.id,powerDutyCaption(d)+' · '+d.title])],selected,'Назначение')+
   combo('netClass',[['','Все типы · '+buckets.length],...buckets.map(([k,rows])=>[k,(deviceKind[k]||k)+' · '+rows.length])],kind,'Тип')+inp('Позиция, исполнение или тип'));
 const arcs=new Map(by(D.network.arcs||[],'device'));
 if(kind)items=items.filter(q=>q.kind===kind);
 const rows=items.filter(q=>match([q,powerName(q),deviceKind[q.kind],DUTY[q.service]?.title]));
 const body=page(rows,['Обозначение','Тип','Назначение','Исполнение','Данные модели','Путь'],d=>{
   const network=arcs.get(d.id)||[];
   const effects=networkActions(d);
   const params=[d.poles?d.poles+'P':'',d.amps!=null?d.amps+' А':'',d.trip!=null?'Ir '+d.trip+' А':'',d.domain,
     d.ratio,d.rating,d.ohm!=null?num(d.ohm)+' Ом':'',d.capacity!=null?num(d.capacity/1000,3)+' кДж':'',d.rcd,
     d.integrated?d.source:''].filter(Boolean).join(' · ');
   const s=powerSymbol(d,24,d.kind==='current_sensor'?10:18,false,true);
   return tr([(s?'<svg class="signSwatch" width="48" height="35" aria-hidden="true">'+s+'</svg>':'')+mono(powerName(d)),
     str(deviceKind[d.kind]||d.kind),str(DUTY[d.service]?.title||d.service),str(d.candidate||d.selection?.article),str(params||d.output||d.role),
     cadButton('Открыть ветвь · '+d.service,'route',d.service,'power')+sub([network.length?network.length+' уч.':'',
      ...uniq(effects.map(actionKind))].filter(Boolean).join(' · ')||'Нет связи')],'device',d.id)
 });
 return sheet(body,rows.length+' из '+D.network.devices.length+' элементов · '+buckets.length+' типов')
}
