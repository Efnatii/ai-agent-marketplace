'use strict';
// Разворот одного снимка. Узлы берутся из сохранённого ответа, а не из сегодняшней библиотеки.
window.AtlasOverview=function({host,data,request,node,act,btn,spanIcon,plural,fmt,readGraph,read,locate,board,doc,record,mode,notice}){
  const palette=['#97bfff','#81dfcb','#c2acff','#ffba92','#86dafa','#efa9d9','#c1e4a1','#e4d5a1'];
  const tones={procedure:0,note:1,evidence:2,receipt:3,guide:4,object:5,collection:6,knowledge:7};
  const names={procedure:'Навыки',note:'Заметки',evidence:'Извлечения',guide:'Руководства',
    receipt:'Редакции',object:'Объекты и связи',knowledge:'Знания',collection:'Коллекции'};
  const sum=data.summary,expected=Number(sum.documents)||0,full=data.scope?.all;
  const root=node('section',null,'memoryOverview'),space=node('div',null,'ovSpace');
  const canvas=node('canvas',null,'ovLines'),ctx=canvas.getContext('2d');
  canvas.setAttribute('aria-hidden','true');
  root.setAttribute('aria-label','Обзор материалов запроса');
  host.classList.add('isOverview');host.append(root);
  const nav=node('nav',null,'ovTools'),pane=node('aside',null,'ovPanel'),items=node('div',null,'ovItems');
  const top=node('div',null,'ovPanelTitle'),heading=node('h2'),amount=node('span'),field=node('input');
  const note=node('span',null,'ovNote'),clock=node('time',null,'ovTime'),empty=node('div',null,'ovEmpty');
  const date=new Date(request.created);
  if(Number.isFinite(+date)){
    clock.dateTime=date.toISOString();
    clock.textContent=date.toLocaleDateString('ru-RU',{day:'numeric',month:'short',year:'numeric'});
    clock.title='Снимок от '+date.toLocaleString('ru-RU');
  }
  const area=(data.scope?.filters||[]).join(' · ');
  if(area){const label=node('span',AtlasPrint.cut(area,44),'ovArea');label.title=area;clock.prepend(label);}
  const reset=act('fit','Вписать обзор',()=>fit(true),'ovFit');
  const map=act('network','Связи на полотне проекта',board,'ovMap');
  const browse=act('search','Найти среди материалов',()=>select(centre,true),'ovFind');
  const memo=act('document','Открыть subAGENTS.md',doc);
  const dismiss=act('close','Закрыть список',()=>select(null),'ovDismiss');
  const filter=node('label',null,'ovFilter'),clear=act('close','Очистить фильтр',()=>{field.value='';list();field.focus()});
  const reverse=act('sort','По названию',()=>{alphabetic=!alphabetic;list()},'ovOrder');
  nav.setAttribute('aria-label','Действия с обзором');
  nav.append(clock,browse,memo,map,reset);reset.hidden=true;
  pane.hidden=true;pane.setAttribute('aria-label','Материалы раздела');
  map.hidden=!data.graphCount;memo.hidden=!data.files?.includes('answer');
  note.setAttribute('role','status');
  field.type='text';field.placeholder='Название или фрагмент';field.setAttribute('aria-label','Поиск в разделе');field.autocomplete='off';
  field.oninput=()=>list();clear.hidden=true;
  filter.append(spanIcon('search'),field,clear);
  top.append(heading,amount,reverse,dismiss);pane.append(top,filter,items);
  const preview=btn('',()=>hot&&read(hot.item),'ovPeek');
  preview.hidden=true;
  space.append(canvas,empty);root.append(space,nav,pane,note,preview);
  let groups=[],centre=null,active=null,hover=null,hot=null,neighbours=[],links=[],points=[];
  let current=mode(),dead=false,visible=true,drag=null,alphabetic=false,hoverPoint=null;
  let frame=0,transition=0,entering=0,ready=false,ticking=false;
  let width=0,height=0,dpr=1,stageWidth=0,unit=1,sc=1;
  let camera={x:0,y:0,z:1},from={...camera},target={...camera},timer=0;
  const description=n=>plural(n,['материал','материала','материалов']);
  const simplify=v=>String(v||'').toLocaleLowerCase('ru').replace(/ё/g,'е');
  const title=x=>AtlasPrint.compact(x.title||x.name)||'Материал '+x.card;
  const less=()=>reduce.matches||document.hidden;
  const tint=g=>current===1?'#ab462b':current===2?'#3565c4':g.color;
  function list(){
    if(!active)return;
    const query=simplify(field.value.trim());
    const sorted=active.items.filter(x=>!query||simplify([title(x),x.name,x.excerpt,names[x.kind]].join(' ')).includes(query));
    if(alphabetic)sorted.sort((a,b)=>title(a).localeCompare(title(b),'ru',{numeric:true}));
    reverse.setAttribute('aria-pressed',String(alphabetic));clear.hidden=!field.value;
    const label=alphabetic?'В порядке ответа':'По названию';
    reverse.dataset.hint=label;reverse.setAttribute('aria-label',label);
    amount.textContent=fmt(sorted.length);amount.setAttribute('aria-live','polite');
    items.replaceChildren();items.scrollTop=0;
    if(!sorted.length)items.append(node('p','В разделе нет совпадений.','ovNoMatch'));
    let start=0;
    const draw=()=>{
      more.remove();
      for(const x of sorted.slice(start,start+50)){
        const key=x.card,el=node('div',null,'ovItem');
        const open=btn('',()=>read(x),'ovRead');
        const glyph=node('span',null,'ovGlyph');glyph.append(spanIcon(AtlasPrint.symbol(x)));
        const label=node('span',null,'ovItemText');
        label.append(node('strong',title(x)));
        const extra=AtlasPrint.excerpt(x.excerpt);
        if(extra&&extra!==title(x))label.append(node('span',AtlasPrint.cut(extra,170)));
        else if(x.when&&Number.isFinite(Date.parse(x.when)))label.append(node('span',new Date(x.when).toLocaleDateString('ru-RU')));
        open.append(glyph,label);open.dataset.card=String(key);open.setAttribute('aria-label','Открыть · '+title(x));
        el.append(open,act('network','Показать на полотне · '+title(x),()=>locate(x),'ovLocate'));
        el.onpointerenter=()=>{hoverPoint=String(key);drawSoon()};
        el.onpointerleave=()=>{hoverPoint=null;drawSoon()};
        items.append(el);
      }
      start+=50;if(start<sorted.length)items.append(more);
    };
    const more=btn('Ещё',draw,'ovMore');draw();
  }
  function select(g,focus=false){
    const previous=active;
    active=g;hoverPoint=null;hideStar();hover=null;
    if(g){
      if(previous!==g)record('section',request.id);
      heading.textContent=g===centre?'Все материалы':g.name;
      field.value='';pane.hidden=false;
      pane.style.setProperty('--color',g.color);
      list();root.classList.add('withList');
      if(!less())AtlasPrint.animate(previous?items:pane,[{opacity:.05,translate:'19px 0'},{opacity:1,translate:'0 0'}],{duration:340});
      if(focus)field.focus({preventScroll:true});else if(root.clientWidth<840||document.activeElement===g.el&&g.el.matches(':focus-visible'))dismiss.focus({preventScroll:true});
    }else{
      pane.hidden=true;root.classList.remove('withList');
      if(previous)previous.el.focus({preventScroll:true});
    }
    for(const x of [centre,...groups])x?.el.setAttribute('aria-pressed',String(x===active));
    measure(true);fit(true);
  }
  function marker(g,main=false){
    const el=btn('',()=>select(g===active?null:g),'ovNode'+(main?' ovCentre':''));
    const label=node('span',g.name,'ovName'),num=node('span',fmt(g.items.length),'ovNumber');
    if(main){
      label.textContent=description(g.items.length);
      if(Number.isFinite(full)&&full>g.items.length&&sum.conditions)label.textContent+=' из '+fmt(full);
    }
    const seal=node('span',null,'ovSeal');
    seal.append(spanIcon(main?'catalog':AtlasPrint.symbol({kind:g.kind})));
    const content=node('span',null,'ovCard');
    content.append(seal,num,label);
    el.append(content);el.dataset.kind=g.kind;el.dataset.size=g.items.length;
    el.style.setProperty('--color',g.color);el.style.setProperty('--lean',(main?-.8:Math.sin(2+g.index*9.2)*5.4)+'deg');
    el.setAttribute('aria-label',main?'Все материалы · '+g.items.length:g.name+' · '+g.items.length);
    el.setAttribute('aria-pressed','false');
    const touch=()=>{if(!drag&&hover!==g){hideStar();hover=g;drawSoon()}};
    const leave=()=>{if(hover===g){hover=null;drawSoon()}};
    el.onpointerenter=touch;el.onpointerleave=leave;
    el.onfocus=()=>{if(el.matches(':focus-visible'))touch()};el.onblur=leave;
    space.append(el);g.el=el;
  }
  function project(graph){
    if(dead)return;
    const byKey=new Map(),byNode=new Map(),all=new Map(),titles=new Map(),records=graph?.nodes||[];
    for(const x of records)if(x.role==='section')titles.set(x.kind,String(x.title||'').replace(/\s*·\s*\d+$/,''));
    const ids=new Map((data.sources||[]).map(x=>[String(x.card),x]));
    const hits=records.filter(x=>x.role==='hit'&&x.card!=null);
    if(!hits.length)hits.push(...[...ids.values()].filter(x=>!x.role||x.role==='hit'));
    for(const n of hits){
      const key=String(n.card),x={...n,...ids.get(key)},kind=x.kind||'note';
      let g=byKey.get(kind);
      if(!g){
        g={kind,name:titles.get(kind)||Object.hasOwn(names,kind)&&names[kind]||kind,items:[],dots:[],color:palette[Object.hasOwn(tones,kind)?tones[kind]:byKey.size%palette.length]};
        byKey.set(kind,g);
      }
      if(!all.has(key)){all.set(key,x);g.items.push(x)}
      if(n.id)byNode.set(n.id,{key,g});
    }
    groups=[...byKey.values()].sort((a,b)=>b.items.length-a.items.length);
    centre={kind:'all',items:[...all.values()],name:'Все материалы',color:'#c7d5ff',index:-1};
    groups.forEach((g,i)=>{g.index=i;g.affinity=new Map()});
    const weights=new Map();
    for(const e of graph?.edges||[]){
      const a=byNode.get(e.from),b=byNode.get(e.to);
      if(!a||!b||a.key===b.key)continue;
      links.push([a.key,b.key]);
      if(a.g===b.g)continue;
      const k=[a.g.index,b.g.index].sort((i,j)=>i-j).join('-');
      if(!weights.has(k))weights.set(k,{a:a.g,b:b.g,count:0});
      const link=weights.get(k);link.count++;
      a.g.affinity.set(b.g,link.count);b.g.affinity.set(a.g,link.count);
    }
    neighbours=[...weights.values()];
    root.dataset.sources=all.size;root.dataset.connections=links.length;
    if(!all.size){
      empty.textContent=expected?'Не удалось прочитать материалы снимка.':'В этом срезе пока нет материалов.';
      browse.hidden=true;
    }else{
      empty.hidden=true;marker(centre,true);
      groups.forEach(g=>marker(g));
    }
    if(expected>all.size)note.textContent='Доступно '+fmt(all.size)+' из '+fmt(expected);
    ready=true;measure(false);reveal();
  }
  // Соседние по содержимому разделы тянутся друг к другу, но подписи остаются раздельными.
  function placement(w,h){
    const n=groups.length,small=w<580,vertical=w<h*.94;
    unit=clamp(Math.min(w/910,h/430),.7,1.18);
    root.classList.toggle('dense',w<675||h<389||n>9);
    const margin=small?12:24;
    const cx=w*.5,cy=h*.49;
    const labels=[centre,...groups];
    const needed=Math.max(1,Math.sqrt(n/10));
    const basis=small&&current!==0?19300:14500;
    sc=clamp(Math.min(1,Math.sqrt(w*h/(Math.max(n,3)*basis))/needed),.56,1);
    root.style.setProperty('--ovScale',sc);
    const rects=labels.map(g=>({g,w:g.el.offsetWidth*sc+margin,h:g.el.offsetHeight*sc+margin}));
    const bigW=Math.max(...rects.map(r=>r.w)),bigH=Math.max(...rects.map(r=>r.h));
    const rx=Math.min(w*.357,550,(w-bigW)*.5-5),ry=Math.min(h*.37,350,(h-bigH)*.5-6);
    const start=n===1?(vertical?-Math.PI/2:0):n===2?(vertical?-1.63:-.19):vertical?-1.83:-.48;
    const slots=groups.map((g,i)=>{
      const t=start+Math.PI*2*i/n+.035*Math.sin(i*4.16);
      const r=.935+.076*Math.cos(2.68*i+1);
      return {x:cx+Math.cos(t)*rx*r,y:cy+Math.sin(t)*ry*r};
    });
    const free=slots.slice(),taken=new Map();
    for(const g of groups){
      let best=Infinity,next=0;
      for(let i=0;i<free.length;i++){
        const a=free[i];let score=i*.001;
        for(const [other,b] of taken){
          const d=Math.hypot((a.x-b.x)/Math.max(.7,rx/ry),a.y-b.y);
          score+=Math.log1p(g.affinity.get(other)||0)*d+9500/(d+1);
          // Не сливать два самых больших облака даже при большом числе общих источников.
          const separation=Math.hypot(a.x-b.x,a.y-b.y);
          const extent=unit*(60+10*Math.sqrt(g.items.length)+10*Math.sqrt(other.items.length));
          if(separation<extent)score+=(extent-separation)*32;
        }
        if(score<best){best=score;next=i;}
      }
      taken.set(g,free.splice(next,1)[0]);
    }
    const shift=n===1?{x:(cx-slots[0].x)*.5,y:(cy-slots[0].y)*.5}:{x:0,y:0};
    for(const p of rects){
      const a=taken.get(p.g)||{x:cx,y:cy};
      p.x=p.desiredX=a.x+shift.x;p.y=p.desiredY=a.y+shift.y;
    }
    for(let iter=0;iter<64;iter++){
      const spring=iter<36?.045:0;
      for(let i=1;i<rects.length;i++){
        const a=rects[i];
        a.x+=spring*(a.desiredX-a.x);a.y+=spring*(a.desiredY-a.y);
        for(let j=0;j<i;j++){
          const b=rects[j],dx=a.x-b.x,dy=a.y-b.y;
          const px=(a.w+b.w)*.5-Math.abs(dx),py=(a.h+b.h)*.5-Math.abs(dy);
          if(px<=0||py<=0)continue;
          const k=j?.55:1;
          if(px<py*1.17){const t=Math.sign(dx||1)*px*k;a.x+=t;if(j)b.x-=t;}
          else {const t=Math.sign(dy||1)*py*k;a.y+=t;if(j)b.y-=t;}
        }
        a.x=clamp(a.x,a.w*.5,w-a.w*.5);a.y=clamp(a.y,a.h*.5,h-a.h*.5);
      }
    }
    for(const p of rects){
      const g=p.g;
      g.w=p.w;g.h=p.h;g.fx=g.mx??p.x;g.fy=g.my??p.y;g.tx=p.x;g.ty=p.y;
      g.rad=clamp(25+9*Math.sqrt(g.items.length),33,108)*unit;
    }
  }
  function measure(play=false){
    if(!visible||dead||!root.clientWidth||!root.clientHeight)return;
    width=root.clientWidth;height=root.clientHeight;
    const w=width-(active&&width>=840?pane.offsetWidth:0);
    const h=Math.max(110,height-42);
    dpr=Math.min(2,devicePixelRatio||1);
    if(canvas.width!==Math.round(width*dpr)||canvas.height!==Math.round(height*dpr)){
      canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);
    }
    stageWidth=w;
    if(centre?.el)placement(w,h);
    transition=play&&!less()?performance.now():0;
    drawSoon();
  }
  function reveal(){
    if(!ready||!visible)return;
    if(!less()){
      entering=performance.now();
      for(const [i,g] of [centre,...groups].entries()){
        if(!g?.el)continue;
        g.el.getAnimations().forEach(a=>a.cancel());
        AtlasPrint.animate(g.el,[{opacity:0,translate:'0 7px'},{opacity:1,translate:'0 0'}],
          {delay:Math.min(225,i*31),duration:340,fill:'backwards'});
      }
    }
    drawSoon();
  }
  function curve(a,b,bend,alpha,weight,color,dash=false,travel=0){
    const x=b.x-a.x,y=b.y-a.y,d=Math.hypot(x,y);
    if(d<1)return;
    const m=(a.x+b.x)*.5-y/d*bend,n=(a.y+b.y)*.5+x/d*bend;
    ctx.globalAlpha=alpha;ctx.lineWidth=weight;ctx.strokeStyle=color;
    if(dash)ctx.setLineDash([2.5,5]);
    ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.quadraticCurveTo(m,n,b.x,b.y);ctx.stroke();
    if(dash)ctx.setLineDash([]);
    if(travel){
      const t=travel%1,q=1-t;
      dot(q*q*a.x+2*t*q*m+t*t*b.x,q*q*a.y+2*t*q*n+t*t*b.y,1.7,color,.9*Math.sin(Math.PI*t));
    }
  }
  function dot(x,y,r,ink,opacity){
    ctx.globalAlpha=opacity;ctx.fillStyle=ink;ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill();
  }
  function light(x,y,r,rgb,alpha){
    const paint=ctx.createRadialGradient(x,y,0,x,y,r);
    paint.addColorStop(0,rgb);paint.addColorStop(1,rgb+'00');
    ctx.globalAlpha=alpha;ctx.fillStyle=paint;ctx.fillRect(x-r,y-r,2*r,2*r);
  }
  function draw(now){
    frame=0;
    if(dead||!visible||!centre?.el||!width||document.hidden)return;
    const zoom=timer?clamp((now-timer)/210,0,1):1,ease=1-(1-zoom)**3;
    for(const k in camera)camera[k]=from[k]+(target[k]-from[k])*ease;
    if(zoom>=1)timer=0;
    const u=transition?clamp((now-transition)/390,0,1):1;
    if(u>=1)transition=0;
    const easeMove=1-(1-u)**3,play=entering?clamp((now-entering)/600,0,1):1;
    if(play>=1)entering=0;
    const z=camera.z,t=less()?0:now*.001,focus=hover||active;
    const sky=current===0,print=current===1,detailed=z>1.48;
    const cards=[centre,...groups],factor=sc*clamp(Math.pow(z,.36),.8,1.28);
    const pivotX=stageWidth*.5,pivotY=(height-42)*.5;
    ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,width,height);
    points=[];const byCard=new Map();
    for(const g of cards){
      g.mx=g.fx+(g.tx-g.fx)*easeMove;g.my=g.fy+(g.ty-g.fy)*easeMove;
      g.x=pivotX+(g.mx-pivotX)*z+camera.x;g.y=pivotY+(g.my-pivotY)*z+camera.y;
      g.el.style.transform='translate('+g.x+'px,'+g.y+'px) translate(-50%,-50%) scale('+factor+')';
      const on=focus===g;g.el.classList.toggle('lit',on);
      if(g===centre)continue;
      const n=g.items.length,radius=g.rad*z,unitZ=clamp(z,.8,1.9);
      const step=n>900?Math.ceil(n/900):1;
      for(let i=0;i<n;i+=step){
        const a=i*2.399963+g.index*1.47+.14*Math.sin(i*227);
        const orbit=radius*(.54+.68*Math.sqrt((i+.5)/n));
        const dx=Math.cos(a),dy=Math.sin(a);
        const padding=Math.min((g.w*.5+1)*factor/sc/Math.max(.01,Math.abs(dx)),(g.h*.5+1)*factor/sc/Math.max(.01,Math.abs(dy)));
        const rad=Math.max(padding,orbit);
        const x=g.x+dx*rad,y=g.y+dy*rad*(.82+.18*Math.sin(a*2.31))+(Math.cos(a)*rad*.13);
        const key=String(g.items[i].card);
        const p={x,y,group:g,item:g.items[i],key,on:on||hoverPoint===key||hot?.key===key,i,unitZ};
        byCard.set(key,p);points.push(p);
      }
    }
    if(sky){
      ctx.fillStyle='#accbff';
      for(let i=1;i<Math.min(900,width*height/1800);i++){
        const s=.65+.5*Math.sin(218*i);
        ctx.globalAlpha=.065+.18*(.5+.5*Math.sin(i*58+t*.5));
        ctx.fillRect((i*.6180339%1)*width,((i*41.05918)%1)*height,s,s);
      }
      if(focus)AtlasPrint.orbit(ctx,t*.18,focus.x,focus.y,clamp(focus.rad||86,42,88)*factor,.64,0,0,.42);
    }
    if(sky)for(const g of cards){
      const r=g===centre?92*unit:g.rad;
      light(g.x,g.y,r*(focus===g?2.23:1.78),tint(g),.10+(focus===g?.083:0));
    }
    for(const link of neighbours){
      const {a,b,count}=link,sel=focus===a||focus===b;
      curve(a,b,Math.min(100,Math.hypot(b.x-a.x,b.y-a.y)*.14),sel?.52:sky?.155:.18,
        Math.min(1.8,.42+Math.log1p(count)*.25),tint(sel?focus:a),true);
    }
    for(const g of groups){
      const on=focus===g||focus===centre;
      curve(centre,g,clamp(Math.hypot(g.x-centre.x,g.y-centre.y)*.115,13,83),
        (focus&&!on?.23:sky?.55:.58)*play,on?1.55:1,tint(g),false,t&&sky?t*.103+g.index*.197:0);
    }
    if(sky||detailed)for(const [a,b] of links){
      const x=byCard.get(a),y=byCard.get(b);if(!x||!y)continue;
      const star=x.key===hot?.key||y.key===hot?.key||x.key===hoverPoint||y.key===hoverPoint;
      if(x.group!==y.group&&!detailed&&!star)continue;
      if(!detailed&&!star&&links.length>2200)continue;
      curve(x,y,Math.min(23,.05*Math.hypot(x.x-y.x,x.y-y.y)),(star?.8:detailed?.17:.089)*play,star?1.3:.68,tint(x.group));
    }
    for(const p of points){
      const {group:g,x,y,i,on,unitZ}=p;
      if(x<-10||x>width+10||y<-10||y>height+10)continue;
      const bright=hoverPoint===p.key||hot?.key===p.key,lit=focus===g;
      const a=play*(bright?1:focus&&!on?.46:.85+.12*Math.sin(i*2.1+t*.82));
      if(sky||detailed||lit)curve(g,p,(i%2?1:-1)*(sky?9:5),(bright?.8:lit?.32:sky?.16:.11)*play,.72,tint(g));
      if(sky){
        const r=unitZ*(bright?4:1.1+.93*(.5+.5*Math.sin(i*8+g.index+t*.6)));
        light(x,y,r*5.3,g.color,.29*a);
        dot(x,y,r,bright?'#fff':tint(g),a);
      }else if(detailed||lit){
        dot(x,y,bright?4.5:2.1,tint(g),a);
      }
    }
    for(const g of cards){
      if(sky){
        const r=(g===centre?60:35)*factor;
        light(g.x,g.y,r*1.75,'#0a0f20',.99);
        if(g===focus)light(g.x,g.y,r*2,g.color,.14);
      }
    }
    ctx.globalAlpha=1;
    if(transition||timer||entering||sky&&!less())drawSoon(!transition&&!timer&&!entering);
  }
  function drawSoon(slow=false){
    if(frame||!visible||dead||document.hidden)return;
    if(ticking){if(slow)return;clearTimeout(ticking);ticking=false;}
    if(slow){ticking=setTimeout(()=>{ticking=false;drawSoon()},32);return;}
    frame=requestAnimationFrame(draw);
  }
  function move(v,smooth=true){
    from={...camera};target=v;
    timer=smooth&&!less()?performance.now():0;
    if(!timer)camera={...v};
    reset.hidden=Math.abs(v.z-1)<.001&&Math.abs(v.x)<1&&Math.abs(v.y)<1;
    hideStar();drawSoon();
  }
  function fit(smooth){move({z:1,x:0,y:0},smooth)}
  function wheel(e){
    if(!centre?.el||e.ctrlKey||e.metaKey||e.deltaY===0)return;
    e.preventDefault();
    const rect=space.getBoundingClientRect(),x=e.clientX-rect.x-stageWidth*.5,y=e.clientY-rect.y-(height-42)*.5;
    const d=clamp(e.deltaY*(e.deltaMode===1?18:e.deltaMode===2?280:1),-275,275);
    const z=clamp(target.z*Math.exp(-d*.00175),1,4.6);
    if(z===1)return fit(true);
    move({z,x:x-(x-target.x)*z/target.z,y:y-(y-target.y)*z/target.z});
  }
  function hideStar(){
    if(!hot)return;
    hot=null;preview.hidden=true;drawSoon();
  }
  function hoverDot(e){
    if(timer||transition||e.pointerType==='touch'||e.target.closest('button')||current!==0&&camera.z<1.48)return;
    const r=space.getBoundingClientRect(),x=e.clientX-r.x,y=e.clientY-r.y;
    let dist=camera.z>1.55?12:8,best=null;
    for(const p of points){
      const d=Math.hypot(x-p.x,y-p.y);
      if(d<dist){dist=d;best=p;}
    }
    if(!best){hideStar();return;}
    if(hot?.key===best.key)return;
    hot=best;preview.hidden=false;
    const item=best.item,words=node('span');
    words.append(node('strong',title(item)));
    if(camera.z>1.45&&item.excerpt)words.append(node('small',AtlasPrint.cut(item.excerpt,144)));
    preview.replaceChildren(spanIcon(AtlasPrint.symbol(item)),words);
    const at=clamp(best.x-preview.offsetWidth*.5,8,stageWidth-preview.offsetWidth-8);
    preview.style.left=at+'px';preview.style.top=(best.y<preview.offsetHeight+24?best.y+12:best.y-preview.offsetHeight-12)+'px';
    drawSoon();
  }
  space.addEventListener('wheel',wheel,{passive:false});
  space.addEventListener('pointerdown',e=>{
    if(e.button!==0||e.target.closest('button'))return;
    drag={x:e.clientX,y:e.clientY,id:e.pointerId,at:{...camera},point:hot};space.setPointerCapture(e.pointerId);
  });
  space.addEventListener('pointermove',e=>{
    if(!drag)return hoverDot(e);
    if(drag.id!==e.pointerId)return;
    const x=e.clientX-drag.x,y=e.clientY-drag.y;
    if(!drag.moved&&Math.hypot(x,y)<4)return;
    drag.moved=true;space.classList.add('isMoving');
    move({x:drag.at.x+x,y:drag.at.y+y,z:drag.at.z},false);
  });
  space.addEventListener('pointerleave',()=>{if(!drag)hideStar()});
  for(const type of ['pointerup','pointercancel','lostpointercapture'])space.addEventListener(type,e=>{
    if(!drag||drag.id!==e.pointerId)return;
    const d=drag;drag=null;space.classList.remove('isMoving');
    if(!d.moved&&type==='pointerup'){
      if(d.point)preview.click();
      else if(active)select(null);
    }
  });
  space.addEventListener('dblclick',e=>{if(!e.target.closest('button'))fit(true)});
  const observer=new ResizeObserver(()=>measure(false));observer.observe(root);
  const visibility=()=>{if(!document.hidden)drawSoon()};
  document.addEventListener('visibilitychange',visibility);
  const pending=!data.graph&&data.graphCount>0;
  if(pending){
    empty.textContent='Читаю связи снимка…';browse.disabled=true;
    readGraph().then(project).catch(()=>{
      if(dead)return;
      project(null);notice('Полный граф недоступен. Показываю сохранённые источники.');
    }).finally(()=>browse.disabled=false);
  }else project(data.graph);
  return {
    request:request.id,version:request.revision,
    display(show){
      const restyle=current!==mode();current=mode();
      const resume=show&&!visible;visible=show;
      if(!visible){cancelAnimationFrame(frame);clearTimeout(ticking);ticking=frame=0;return;}
      if(resume||restyle)measure(restyle);
      if(restyle)reveal();drawSoon();
    },
    escape(){
      if(field.value){field.value='';list();return true;}
      if(active){select(null);return true;}
      if(!reset.hidden){fit(true);return true;}
      return false;
    },
    destroy(){
      dead=true;observer.disconnect();cancelAnimationFrame(frame);clearTimeout(ticking);
      document.removeEventListener('visibilitychange',visibility);root.remove();host.classList.remove('isOverview');
    }
  };
};
