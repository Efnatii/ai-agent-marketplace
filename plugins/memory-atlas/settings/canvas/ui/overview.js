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

// Список в status может быть усечён. Продолжение берём из того же снимка,
// сохраняя порядок и номера, по которым уже проставлены сноски в ответе.
window.AtlasResultSnapshot=function(d,graph=d.graph){
  const sources=d.sources||[];
  if(!(d.sourceCount>sources.length)||!graph?.nodes)return graph===d.graph?d:{...d,graph};
  const seen=new Set(sources.map(s=>s.card)),all=sources.slice();
  for(const n of graph.nodes){
    if(all.length>=d.sourceCount)break;
    if(n.card==null||seen.has(n.card)||!['hit','possible','related','web'].includes(n.role))continue;
    seen.add(n.card);
    all.push({...n,name:n.name||n.url||n.title,via:n.via||'по графу запроса'});
  }
  return {...d,graph,sources:all};
};

// Один снимок запроса для трёх оформлений. Номер источника сохраняется при
// фильтрации и совпадает с номером сноски. У веб-результата в смешанной
// выдаче может не быть карточки, а у двух разных ссылок бывает один домен.
window.AtlasResultData=function(d){
  const groups=d?.web||[],sources=d?.sources||[];
  const urlKey=x=>x.url||x.name;
  const webSource=x=>x.kind==='web'||x.role==='web';
  const entries=[],online=new Map(),graphByCard=new Map(),graphByUrl=new Map();
  const queue=(map,k,item)=>{if(!map.has(k))map.set(k,[]);map.get(k).push(item);};
  const byCard=new Map(),direct=new Map(),nodes=d?.graph?.nodes||[];
  const root=nodes.find(n=>n.role==='answer')?.id;
  if(root)for(const e of d.graph.edges||[])if(e.from===root)direct.set(e.to,e.kind);
  // Через узел вопроса или раздела проходит отдельный путь. Соседний
  // документ сам по себе не получает прямой связи с ответом.
  const mid=new Map(),via=new Map();
  for(const n of nodes)if(direct.has(n.id)&&(n.role==='part'||n.role==='section')){
    mid.set(n.id,{id:n.id,role:n.role,title:n.title,number:mid.size+1,edge:direct.get(n.id)});
  }
  if(mid.size)for(const e of d.graph.edges||[]){
    const step=mid.get(e.from);
    if(step)queue(via,e.to,{step,kind:e.kind});
  }
  for(const n of nodes){
    if(webSource(n))queue(graphByUrl,n.url,n);
    else if(n.card!=null)graphByCard.set(n.card,n);
  }
  const parts=new Map();
  for(const p of d?.leadParts||[])if(!parts.has(p.card))parts.set(p.card,p);
  const cited=new Set((d?.ai?.valid?d.ai.evidence||[]:[]).flatMap(unit=>(unit.refs||[]).map(r=>r.card)));
  if(d?.ai?.valid&&!d.ai.evidence?.length){
    for(const mark of String(d.ai.text||'').matchAll(/\[(\d+)\]/gu))cited.add(+mark[1]);
  }
  function add(src,i,group=null,row=null){
    const web=webSource(src),num=i+1,card=src.card;
    const url=web?urlKey(src):null,u=web?AtlasPrint.site(url):null;
    const graph=web?graphByUrl.get(url)?.shift():graphByCard.get(card);
    const title=String(row?.title||src.title||src.name||url||'Материал '+num);
    const raw=String(row?.snippet??src.excerpt??'').trim();
    const excerpt=raw===title||raw===url?'':raw;
    const entry={src,group,row,web,num,card,title,excerpt,part:card!=null?parts.get(card):null,cited:card!=null&&cited.has(card),
      href:u?.href,host:u?.hostname.replace(/^www\./,'')||'',target:graph?.id,via:via.get(graph?.id)||[],edge:direct.get(graph?.id)};
    entries.push(entry);
    if(card!=null)byCard.set(card,entry);
  }
  for(const [i,s] of sources.entries()){
    if(webSource(s))queue(online,urlKey(s),{src:s,i});
    else add(s,i);
  }
  let extra=sources.length;
  for(const g of groups)for(const row of g.rows||[]){
    const known=online.get(row.url)?.shift();
    add(known?.src||{...row,kind:'web',role:'web',name:row.url},known?.i??extra++,g,row);
  }
  for(const values of online.values())for(const {src,i} of values)add(src,i);
  const sites=new Set(entries.map(x=>x.host).filter(Boolean));
  const web=entries.filter(x=>x.web).length,local=entries.length-web;
  const only=!local&&(!!d?.webOnly||d?.summary?.mode==='интернет'||!!groups.length&&!d?.summary?.documents&&!d?.leadParts?.length&&!d?.lead);
  const summaries=groups.filter(g=>g.summary?.trim()&&!g.error);
  const warnings=[...new Set(groups.flatMap(g=>[g.error,g.warning]).filter(Boolean))];
  const plain=only&&web>0&&!d?.ai?.valid&&!summaries.length;
  return {entries,byCard,root,steps:[...mid.values()],groups,web,only,plain,summaries,warnings,sites:sites.size,local};
};

// Номера принадлежат снимку, а места на развороте — текущей странице.
// Координаты в долях рабочей области, без привязки к именам или типу запроса.
window.AtlasSourcePlaces=function(theme,n){
  if(theme===1||!n)return [];
  if(theme===0){
    // Концы лучей, подписи читаются от края к центру и обратно.
    const sparse=[[34,14],[69,81],[33,87]];
    const corners=[[35,15],[67,20],[31,80],[64,86]];
    const dense=[[37,12],[64,16],[27,45],[72,54],[34,81],[63,86]];
    return (n<=3?sparse:n===4?corners:dense).slice(0,n).map(([x,y])=>({x,y,west:x<50}));
  }
  // Центр, ширина, высота и поворот листа. Корешок закреплён у точки
  // соединения. При наведении лист поворачивается вокруг неё.
  const sheets=[
    [[47,50,56,59,-5]],
    [[26,28,40,37,-6],[74,72,38,39,5]],
    [[26,25,38,39,-7],[74,51,34,46,6],[24,76,34,33,4]],
    [[23,23,36,34,-6],[72,30,36,36,5],[29,72,37,34,4],[75,77,33,31,-5]],
    [[24,17,37,25,-5],[73,27,34,35,6],[29,51,36,26,4],[73,74,36,36,-4],[21,84,32,24,-4]],
    [[24,17,39,25,-5],[70,18,34,26,4],[28,50,34,24,4],[75,53,37,24,-4],[22,83,34,24,-4],[64,84,38,23,4]]
  ];
  return (sheets[n-1]||[]).map(([x,y,w,h,angle])=>({x,y,w,h,angle,west:x<50}));
};

// Цвет и литера берутся из имени сайта. Никаких запросов фавиконок,
// вымышленных снимков страниц или обращения к внешним загрузчикам.
window.AtlasSourceBadge=function(item){
  const {src,web,host,href}=item;
  const token=web?null:src.cover||src.sample?.cover;
  const site=host||'',seed=web?site.replace(/^(?:[a-z]{2}|m)\.(?=[^.]+\.)/iu,''):src.kind||src.ext||'';
  const hash=Array.from(seed).reduce((n,c)=>(Math.imul(31,n)+c.codePointAt(0))>>>0,0);
  const video=web&&/(^|\.)(youtube\.com|youtu\.be)$/iu.test(site)&&!!href;
  const initial=Array.from(seed)[0]?.toLocaleUpperCase('ru');
  const ext=web?'':AtlasPrint.format(src).slice(0,8).toLocaleUpperCase('ru');
  const tint=video?'film':seed==='wikipedia.org'?'slate':['ink','ochre','spruce','iris','clay','spruce'][(hash>>>10)%6];
  return {token,initial,video,ext,tint,label:web?site:ext||AtlasPrint.describe(src).label};
};

// Сначала пробуем одну дугу. Если на её пути лежит соседний лист,
// ищем свободный просвет выше или ниже него и огибаем края двумя кривыми.
window.AtlasSheetPath=function(ax,ay,bx,by,field,blocks){
  const dx=bx-ax,dy=by-ay;
  const start='M'+ax+' '+ay;
  const lift=Math.abs(dx)>field.w*.48?(by<field.y+.5*field.h?-1:1)*Math.min(field.h*.21,Math.abs(dx)*.33):0;
  const u=ax+dx*.36,v=ay+dy*.24+lift,w=bx-dx*.32,h=by+lift-Math.abs(dy)*.09;
  const direct=start+' C'+[u,v,w,h,bx,by].join(' ');
  if(bx>=ax-1||!blocks.length)return direct;
  const obstacles=blocks.filter(r=>r.x+r.w>bx+2&&r.x<ax);
  if(!obstacles.length)return direct;
  let blocked=false;
  for(let i=1;i<32&&!blocked;i++){
    const t=i/32,s=1-t;
    const x=s*s*s*ax+3*t*s*s*u+3*t*t*s*w+t*t*t*bx;
    const y=s*s*s*ay+3*t*s*s*v+3*t*t*s*h+t*t*t*by;
    blocked=obstacles.some(r=>x>=r.x-4&&x<=r.x+r.w+4&&y>=r.y-3&&y<=r.y+r.h+3);
  }
  if(!blocked)return direct;
  const top=field.y,bottom=top+field.h;
  const intervals=obstacles.map(r=>[r.y,r.y+r.h]).sort((a,b)=>a[0]-b[0]);
  const lanes=[];
  let end=top;
  for(const [a,b] of intervals){
    if(a-end>=5)lanes.push({y:(a+end)/2,r:(a-end)/2});
    end=Math.max(end,b);
  }
  if(bottom-end>=5)lanes.push({y:(end+bottom)/2,r:(bottom-end)/2});
  if(!lanes.length)return direct;
  const cost=({y,r})=>{
    // Верхние и нижние листы раскрываются наружу, чтобы соседние
    // связи не заняли одну прорезь между двумя рядами бумаги.
    const outward=Math.abs(by-top-field.h/2)>field.h*.21&&Math.abs(ay-by)>field.h*.18;
    const inward=outward&&Math.sign(y-by)!==Math.sign(by-ay);
    return Math.abs(by-y)+Math.abs(ay-y)*.12+(inward?field.h*.21:0)-Math.min(12,r);
  };
  const lane=lanes.reduce((best,y)=>cost(y)<cost(best)?y:best);
  const between=(a,b)=>obstacles.filter(o=>o.y+o.h>=Math.min(a,b)&&o.y<=Math.max(a,b));
  const left=between(by,lane.y),right=between(ay,lane.y);
  const near=Math.max(bx+4,Math.min(bx-dx*.29,...left.map(r=>r.x))-3);
  const far=Math.min(ax-4,Math.max(ax+dx*.3,...right.map(r=>r.x+r.w))+3);
  if(near>=far)return direct;
  const arch=Math.min(lane.r*.71,(far-near)*.11);
  const rise=Math.sign(ay-lane.y)||1,fall=Math.sign(by-lane.y)||1;
  const y1=lane.y+rise*arch,y2=lane.y+fall*arch;
  const r1=Math.min((ax-far)*.54,(far-near)*.22),r2=Math.min((near-bx)*.55,(far-near)*.23);
  return start+' C'+[ax-(ax-far)*.27,ay+(y1-ay)*.52,far+r1,y1+rise*arch*.89,far,y1].join(' ')+
    ' C'+[far-r1,y1-rise*arch*.89,near+r2,y2-fall*arch*.95,near,y2].join(' ')+
    ' C'+[near-r2,y2+fall*arch*.95,bx+(near-bx)*.69,by,bx,by].join(' ');
};


window.AtlasResultView=function({host,view,node,act,btn,spanIcon,fmt,kind,caption,provider,change,read,mode}){
  const shelf=host.querySelector('.sourceShelf'),flow=shelf.querySelector('.sourceFlow');
  const tools=shelf.querySelector('.sourceTools'),nothing=shelf.querySelector('.sourceEmpty');
  const wires=host.querySelector('.sourceWires'),hub=host.querySelector('.sourceHub');
  const orbit=host.querySelector('.sourceOrbit');
  let current=null,packet=null,request=null,rows=[],visible=[],active=null,scope='',alphabetic=false;
  let frame=0,animateNext=false,hover=null,focus=null,cited=null,paths=new Map();
  let pageStart=0,capacity=6,pageItems=[],layoutKey='',viewAnchor=null;
  const pager=node('div',null,'sourcePager'),position=node('span',null,'pageRange');
  const earlier=act('left','Предыдущие источники',()=>pageBy(-1)),later=act('forward','Следующие источники',()=>pageBy(1));
  pager.setAttribute('role','group');pager.setAttribute('aria-label','Страницы источников');
  position.setAttribute('aria-live','polite');pager.append(earlier,position,later);pager.hidden=true;
  shelf.append(pager);
  const field=node('input'),box=node('label',null,'sourceFilter'),counter=node('span',null,'sourceCount');
  field.type='search';field.placeholder='По источникам';field.autocomplete='off';field.setAttribute('aria-label','Найти среди результатов');
  counter.setAttribute('aria-live','polite');box.append(spanIcon('search'),field,counter);
  const order=act('sort','По названию',()=>{alphabetic=!alphabetic;filter();},'sourceSort');
  const tabs=node('div',null,'sourceScope');
  const branch=node('select',null,'sourcePart');
  branch.setAttribute('aria-label','Показывать источники по части запроса или разделу');
  branch.onchange=()=>{scope='';filter();};
  const pins=new Map();
  function chooseStep(step){
    branch.value=branch.value===step.id?'':step.id;scope='';filter();
  }
  function buildSteps(keep){
    const prior=keep&&branch.value;
    branch.replaceChildren();
    if(!current.steps.length)return;
    const role=current.steps[0].role==='part'?'Все части':'Все разделы';
    const option=(id,label)=>{const o=node('option',label);o.value=id;branch.append(o);};
    option('',role+' · '+current.steps.length);
    for(const s of current.steps)option(s.id,fmt(s.number)+' · '+s.title);
    if(prior&&current.steps.some(s=>s.id===prior))branch.value=prior;
  }
  const collator=new Intl.Collator('ru',{numeric:true,sensitivity:'base'});
  field.oninput=()=>filter();
  field.onkeydown=e=>{
    if(e.key==='Escape'&&field.value){e.preventDefault();e.stopPropagation();field.value='';filter();}
  };
  let restoreScroll=0;
  function pageBy(direction,keyboard=false){
    const next=pageStart+direction*capacity;
    if(next<0||next>=visible.length)return false;
    pageStart=next;viewAnchor=visible[next]?.item;hover=focus=cited=null;
    const keepFocus=pager.contains(document.activeElement);
    if(active)setActive(null);
    arrange(true);
    if(keyboard)pageItems[direction>0?0:pageItems.length-1]?.pick.focus({preventScroll:true});
    else if(keepFocus)(direction>0&&later.disabled?earlier:direction<0&&earlier.disabled?later:direction>0?later:earlier).focus({preventScroll:true});
    schedule(true);
    return true;
  }
  let wheelAt=-Infinity,pageAt=-Infinity,wheelDelta=0,touch=null;
  shelf.addEventListener('wheel',e=>{
    if(pager.hidden||e.ctrlKey||e.metaKey||view.clientWidth<761||e.target.closest('select,input'))return;
    const d=Math.abs(e.deltaX)>Math.abs(e.deltaY)?e.deltaX:e.deltaY;
    if(!d)return;
    const now=performance.now();
    if(now-wheelAt>180||Math.sign(wheelDelta)!==Math.sign(d))wheelDelta=0;
    wheelAt=now;
    if(now-pageAt<345){wheelDelta=0;return;}
    wheelDelta+=d*(e.deltaMode===2?shelf.clientHeight:e.deltaMode===1?30:1);
    if(Math.abs(wheelDelta)>38&&pageBy(Math.sign(wheelDelta))){
      pageAt=now;wheelDelta=0;e.preventDefault();
    }
  },{passive:false});
  flow.addEventListener('keydown',e=>{
    if((e.key==='PageDown'||e.key==='PageUp')&&!e.ctrlKey&&!e.altKey&&pageBy(e.key==='PageDown'?1:-1,true))e.preventDefault();
  });
  flow.addEventListener('touchcancel',()=>{touch=null;},{passive:true});
  flow.addEventListener('touchstart',e=>{touch=e.touches.length===1?e.touches[0]:null;},{passive:true});
  flow.addEventListener('touchend',e=>{
    if(touch&&!e.touches.length&&!pager.hidden){
      const dx=touch.clientX-e.changedTouches[0].clientX,dy=touch.clientY-e.changedTouches[0].clientY;
      if(Math.abs(dx)>Math.max(52,Math.abs(dy)*1.7))pageBy(Math.sign(dx));
    }
    touch=null;
  },{passive:true});
  function arrange(force=false){
    const theme=mode(),mobile=view.clientWidth<761;
    const h=mobile?500:shelf.clientHeight-(tools.hidden?0:tools.offsetHeight+15);
    const limit=mobile?6:h<254?2:h<378?4:6;
    const idx=viewAnchor?visible.findIndex(r=>r.item===viewAnchor):-1;
    if(idx>=0)pageStart=Math.floor(idx/limit)*limit;
    if(pageStart>=visible.length)pageStart=0;
    capacity=limit;
    const key=[theme,mobile,limit,pageStart,visible.length,h<390].join(':');
    if(!force&&layoutKey===key)return;
    layoutKey=key;
    const next=visible.slice(pageStart,pageStart+limit);
    for(const r of pageItems)r.el.hidden=true;
    pageItems=next;
    const n=next.length,places=AtlasSourcePlaces(theme,n);
    flow.dataset.count=n;
    flow.classList.toggle('crowded',n>4);
    flow.classList.toggle('sparse',n<4);
    shelf.classList.toggle('hasSteps',!!current?.steps.length);
    for(const [i,r] of next.entries()){
      const e=r.el,v=places[i];
      e.hidden=false;e.classList.toggle('west',!!v?.west);
      e.setAttribute('aria-posinset',String(pageStart+i+1));
      e.setAttribute('aria-setsize',String(visible.length));
      if(v){
        e.style.setProperty('--x',v.x+'%');e.style.setProperty('--y',v.y+'%');
        if(theme===2){
          e.style.setProperty('--w',v.w+'%');e.style.setProperty('--h',v.h+'%');
          e.style.setProperty('--tilt',v.angle+'deg');
        }
      }
      if(theme!==0&&r.badge.token&&!r.mini.dataset.cover)AtlasPrint.picture(r.mini,r.badge.token);
    }
    pager.hidden=visible.length<=capacity;
    earlier.disabled=!pageStart;later.disabled=pageStart+n>=visible.length;
    if(!pager.hidden)position.textContent=fmt(pageStart+1)+'–'+fmt(pageStart+n)+' / '+fmt(visible.length);
    shelf.classList.toggle('paged',!pager.hidden);
    flow.classList.toggle('smallScene',!mobile&&h<390);
  }
  function pin(e){
    if(!active&&view.clientWidth<761)restoreScroll=host.scrollTop;
    if(!active||active.num!==e.num)setActive(e);
    else setActive(null);
  }
  function setActive(e,notify=true){
    if(active===e)return;
    const prior=active;active=e;
    if(e)viewAnchor=e;
    for(const r of rows)if(r.item===prior||r.item===e){
      const on=r.item===e;
      r.pick.setAttribute('aria-pressed',String(on));
      r.el.classList.toggle('chosen',on);
    }
    light();
    if(notify){
      change(e);
      if(view.clientWidth<761){
        const position=e?0:restoreScroll;
        host.scrollTo({top:position,behavior:reduce.matches?'instant':'smooth'});
      }
    }
  }
  function makeRow(item){
    const {web,src,card,num,host:domain,href,title,part}=item;
    const el=node('div',null,'sourceEntry');el.setAttribute('role','listitem');
    el.dataset.rank=num;el.dataset.kind=web?'web':src.kind||'note';
    if(card!=null)el.dataset.card=card;
    if(item.edge||item.via.length)el.dataset.edge=item.edge||'через раздел';
    const pick=btn('',()=>pin(item),'sourcePick');
    pick.setAttribute('aria-pressed','false');pick.setAttribute('aria-controls','atlas-answer');
    const mark=node('span',null,'sourcePin'),serial=node('span',String(num).padStart(2,'0'),'sourceNumber');
    mark.setAttribute('aria-hidden','true');serial.setAttribute('aria-hidden','true');
    const displayTitle=web?title:title.replace(/\s+·\s+[a-f\d]{15,64}$/iu,'')||title;
    const head=node('span',null,'sourceLabel'),name=node('strong',displayTitle),meta=node('span',null,'sourceBy');
    const mini=node('span',null,'sourceMini'),badge=AtlasSourceBadge(item);
    mini.setAttribute('aria-hidden','true');el.dataset.tint=badge.tint;
    const seal=node('span',null,'sourceSeal');
    if(badge.video)seal.append(node('span',null,'playMark'));
    else if(web&&badge.initial)seal.textContent=badge.initial;
    else seal.append(spanIcon(web?'world':AtlasPrint.symbol(src)));
    const mast=node('span',null,'sourceMast');
    mast.append(seal,node('span',badge.label,'sourceBrand'));mini.append(mast);
    if(!web&&badge.ext)mini.append(node('span',badge.ext,'sourceFormat'));
    if(item.cited)el.dataset.cited='true';
    const byline=web?[domain||'Адрес недоступен',current.groups.length>1?provider(item.group):null]:
      [kind(src),part?.place?.label||caption(src)];
    if(item.via.length)byline.push((item.via[0].step.role==='part'?'§ ':'№ ')+item.via.map(v=>v.step.number).join(', '));
    if(item.cited)byline.push('В ответе');
    const label=byline.filter(Boolean).join(' · ');
    const brief=web?domain||'Адрес недоступен':byline.slice(0,2).filter(Boolean).join(' · ').replace(/(Ред\. \d+) · \d{4}-\d{2}-\d{2}/u,'$1');
    meta.append(node('span',brief,'sourceType'));
    if(badge.token)meta.append(node('span',displayTitle,'sourceCaption'));
    pick.setAttribute('aria-label','Просмотреть '+num+' · '+title+' · '+label);
    head.append(name,meta);
    const snippet=web?item.excerpt:AtlasPrint.excerpt(item.excerpt);
    if(snippet&&snippet!==AtlasPrint.compact(title))head.append(node('span',AtlasPrint.cut(snippet,176),'sourceQuote'));
    pick.append(mark,serial,mini,head);el.append(pick);
    if(web&&href){
      const link=node('a',null,'sourceJump');link.href=href;link.rel='noopener noreferrer';link.target='_blank';
      link.setAttribute('aria-label','Открыть сайт · '+title+' · '+domain);link.append(spanIcon('out'));el.append(link);
    }else if(!web&&card!=null){
      el.append(act('out','Читать · '+title,()=>read(item),'sourceJump'));
    }
    const match=[title,src.name,domain,href,label,snippet,src.object,item.group?.query,provider(item.group)].join(' ').toLocaleLowerCase('ru');
    rowsByElement.set(el,item);
    return {item,el,pick,mark,match,badge,mini};
  }
  function buildTabs(){
    tabs.replaceChildren();
    if(!current.web||!current.local)return;
    for(const [key,name,icon,total] of [['','Все','',rows.length],['memory','Память','document',current.local],['web','Интернет','world',current.web]]){
      const b=btn('',()=>{scope=key;branch.value='';filter()});
      b.dataset.scope=key;b.setAttribute('aria-label',name+' · '+total);b.dataset.hint=name+' · '+total;
      b.append(icon?spanIcon(icon):name,node('span',fmt(total)));tabs.append(b);
    }
  }
  function filter(reset=true){
    const query=field.value.trim().toLocaleLowerCase('ru');
    for(const el of tabs.children)el.setAttribute('aria-pressed',String(el.dataset.scope===scope));
    order.setAttribute('aria-pressed',String(alphabetic));
    order.dataset.hint=alphabetic?'В порядке выдачи':'По названию';order.setAttribute('aria-label',order.dataset.hint);
    visible=rows.filter(r=>(!branch.value||r.item.via.some(v=>v.step.id===branch.value))&&(!scope||(scope==='web')===r.item.web)&&(!query||r.match.includes(query)));
    if(alphabetic)visible.sort((a,b)=>collator.compare(a.item.title,b.item.title)||a.item.num-b.item.num);
    const n=visible.length;
    counter.textContent=(query||scope||branch.value?fmt(n)+' / ':'')+fmt(rows.length);
    nothing.hidden=!!n;
    if(!n)nothing.textContent='В этом списке совпадений нет';
    if(reset){pageStart=0;viewAnchor=visible.some(r=>r.item===active)?active:null;}
    hover=focus=cited=null;
    if(!reset)clearLinks();
    for(const r of visible)r.el.hidden=true;
    flow.replaceChildren(...visible.map(r=>r.el));
    if(active&&!visible.some(r=>r.item===active))setActive(null,reset);
    arrange(true);
    if(reset&&paths.size){cancelAnimationFrame(frame);draw();}else schedule();
  }
  function update(context,id){
    if(request===id&&packet===context)return current;
    const same=request===id,prev=same?active:null;
    if(!same){field.value='';scope='';alphabetic=false;restoreScroll=0;host.scrollTop=0;pageStart=0;}
    packet=context;request=id;active=null;hover=focus=cited=viewAnchor=null;
    current=AtlasResultData(context);
    rows=current.entries.map(makeRow);
    if(!current.web||!current.local)scope='';
    shelf.hidden=!rows.length;
    host.classList.toggle('hasSources',!!rows.length);
    host.classList.toggle('singleSource',rows.length===1);
    tools.hidden=rows.length<=6&&(!current.local||!current.web)&&!field.value&&!current.steps.length;
    buildTabs();buildSteps(same);
    tools.replaceChildren(...(tabs.childElementCount?[tabs]:[]),...(current.steps.length?[branch]:[]),box,order);
    filter(false);
    if(prev){
      setActive(visible.find(r=>prev.web?r.item.href===prev.href&&r.item.num===prev.num:r.item.card===prev.card)?.item||null,false);
      arrange();
    }
    schedule(true);
    return current;
  }
  let quoted=null,revealTimer=0;
  function light(){
    const hot=cited||hover||focus||active;
    const chosen=pageItems.find(r=>r.item===hot);
    const star=chosen&&mode()===0;
    biasX=star?(parseFloat(chosen.el.style.getPropertyValue('--x'))-50)*.022:0;
    biasY=star?(parseFloat(chosen.el.style.getPropertyValue('--y'))-50)*.014:0;
    for(const {path,items} of paths.values()){
      path.classList.toggle('isHot',items.includes(hot));
      path.classList.toggle('isDim',!!hot&&!items.includes(hot));
    }
    for(const [step,pin] of pins)pin.classList.toggle('isHot',!!hot?.via.some(v=>v.step===step));
    const next=cited&&rows.find(r=>r.item===cited)?.el;
    if(quoted!==next){
      clearTimeout(revealTimer);
      quoted?.classList.remove('quoted');quoted=next;quoted?.classList.add('quoted');
      if(next&&next.hidden)revealTimer=setTimeout(()=>{
        if(quoted!==next||!next.isConnected)return;
        viewAnchor=cited;arrange();schedule(true);
      },130);
    }
  }
  function point(e,over,keyboard){
    const target=over?e.target:e.relatedTarget;
    const entry=target?.closest?.('.sourceEntry');
    const item=entry&&rowsByElement.get(entry)||null;
    const cite=target?.closest?.('.answer [data-cite]');
    if(keyboard)focus=item;else hover=item;
    cited=cite?current?.byCard.get(+cite.dataset.cite):null;
    light();
  }
  const rowsByElement=new WeakMap();
  for(const event of ['pointerover','pointerout','focusin','focusout'])host.addEventListener(event,e=>point(e,event==='focusin'||event==='pointerover',event.startsWith('focus')));
  function schedule(play=false){
    animateNext||=play;
    if(!frame)frame=requestAnimationFrame(draw);
  }
  // Визуализируем только открытый ответ. При переходе на большое полотно
  // активностью занимается сам граф, при закрытии страницы работа прекращается.
  const context=orbit.getContext('2d');
  let biasX=0,biasY=0,orbitFrame=0,orbitSize=0,orbitLive=false,orbitVisible=false,orbitPower=.85,paintedAt=0;
  let time=0,angleX=0,angleY=0,aimX=0,aimY=0;
  function stopOrbit(){
    if(orbitFrame)cancelAnimationFrame(orbitFrame);
    orbitFrame=0;paintedAt=0;
  }
  function paint(t){
    orbitFrame=0;
    if(!orbitLive||!orbitVisible||orbit.hidden||document.hidden||host.inert||mode()!==0||!context)return;
    if(!paintedAt||t-paintedAt>=30||reduce.matches){
      const step=paintedAt?Math.min(65,t-paintedAt):0;
      time+=step*.00018;paintedAt=t;
      const ease=1-Math.exp(-step*.008);
      angleX+=(aimX*.62+biasX-angleX)*ease;angleY+=(aimY*.62+biasY-angleY)*ease;
      const half=orbitSize/2;
      context.clearRect(0,0,orbitSize,orbitSize);
      AtlasPrint.orbit(context,time,half,half,half*.79,orbitPower,
        reduce.matches?0:angleX,reduce.matches?0:angleY,orbitSize<360?.64:1);
    }
    if(!reduce.matches)orbitFrame=requestAnimationFrame(paint);
  }
  function showOrbit(x,y,w,h){
    const power=Number(getComputedStyle(host).getPropertyValue('--trace-power').trim()||.85);
    if(mode()!==0||!context||!(power>0)){
      orbit.hidden=true;stopOrbit();return;
    }
    const size=Math.max(10,Math.round(Math.min(w*.84,h*1.04,810)));
    const ratio=Math.min(2,window.devicePixelRatio||1);
    const px=Math.round(size*ratio);
    const repaint=orbitPower!==power||orbit.width!==px||orbit.hidden||size!==orbitSize;
    orbitPower=power;orbitSize=size;
    if(orbit.width!==px)orbit.width=orbit.height=px;
    context.setTransform(px/size,0,0,px/size,0,0);
    // Дробное смещение всего полотна размывает тонкие нити и звёзды.
    const bounds=host.getBoundingClientRect();
    const align=(v,base)=>Math.round((v+base-size/2)*ratio)/ratio-base;
    orbit.style.width=orbit.style.height=size+'px';
    orbit.style.left=align(x,bounds.left)+'px';orbit.style.top=align(y,bounds.top)+'px';orbit.hidden=false;
    if(repaint||!orbitFrame){stopOrbit();paint(performance.now());}
  }
  function display(live){
    orbitLive=live;
    if(!live||!orbitVisible||document.hidden||mode()!==0)stopOrbit();
    else schedule();
  }
  document.addEventListener('visibilitychange',()=>display(orbitLive));
  motionSystem.addEventListener('change',()=>display(orbitLive));
  const inSight=new IntersectionObserver(items=>{
    orbitVisible=items.some(i=>i.target===flow&&i.isIntersecting);
    display(orbitLive);
  });
  inSight.observe(flow);
  flow.addEventListener('pointermove',e=>{
    if(orbit.hidden||reduce.matches)return;
    const r=flow.getBoundingClientRect();
    aimX=(e.clientX-r.x)/r.width*2-1;aimY=(e.clientY-r.y)/r.height*2-1;
  },{passive:true});
  flow.addEventListener('pointerleave',()=>{aimX=aimY=0;});
  function clearLinks(){
    for(const {path} of paths.values())path.remove();
    for(const pin of pins.values())pin.remove();
    paths.clear();pins.clear();
    hub.hidden=orbit.hidden=true;stopOrbit();host.classList.remove('withHub');
  }
  function draw(){
    frame=0;
    const play=animateNext;animateNext=false;
    const theme=mode(),narrow=view.clientWidth<761;
    if(host.hidden||host.classList.contains('isOverview')||shelf.hidden){clearLinks();return;}
    arrange();
    const dots=[];
    for(const r of pageItems){
      if(!r.item.edge&&!r.item.via.length)continue;
      const box=r.mark.getBoundingClientRect();
      if(box.width)dots.push({item:r.item,x:box.x+box.width/2,y:box.y+box.height/2});
    }
    const screen=dots.length&&wires.getScreenCTM();
    if(!screen||!screen.a||!screen.d){clearLinks();return;}
    hub.hidden=false;host.classList.add('withHub');
    const local=screen.inverse(),at=(x,y)=>new DOMPoint(x,y).matrixTransform(local);
    const rect=el=>{
      const r=el.getBoundingClientRect(),a=at(r.left,r.top),b=at(r.right,r.bottom);
      return {x:a.x,y:a.y,w:b.x-a.x,h:b.y-a.y};
    };
    const f=rect(flow),answer=rect(host.querySelector('.result'));
    const blocks=theme===2?pageItems.map(r=>({...rect(r.el),item:r.item})):null;
    const centerX=theme===0?f.x+f.w*.5:theme===1?narrow?f.x+11:answer.x+answer.w+(f.x-answer.x-answer.w)*.15:narrow?Math.min(f.x+f.w+14,answer.x+answer.w-13):answer.x;
    const centerY=theme===0?f.y+f.h*.5:narrow?f.y:answer.y+answer.h*.5;
    hub.style.left=centerX+'px';hub.style.top=centerY+'px';
    const b=rect(hub),x=b.x+b.w/2,y=b.y+b.h/2;
    showOrbit(x,y,f.w,f.h);
    for(const dot of dots){
      const pt=at(dot.x,dot.y);dot.x=pt.x;dot.y=pt.y;
    }
    const steps=new Map(),segments=new Map();
    const routeOf=item=>item.via.filter(v=>!branch.value||v.step.id===branch.value);
    for(const d of dots)for(const v of routeOf(d.item)){
      if(!steps.has(v.step))steps.set(v.step,[]);
      steps.get(v.step).push(d);
    }
    const ordered=[...steps.keys()].sort((a,b)=>a.number-b.number);
    const toRight=theme===1||theme===0;
    const stepWidth=theme===1?(narrow?18:(f.x-x)*.58):theme===2?(narrow?16:(x-f.x-f.w)*.55):0;
    const gap=Math.min(69,(f.h-25)/Math.max(1,ordered.length));
    const compact=gap<30||narrow&&theme!==0||theme!==0&&stepWidth<23;
    function connect(key,from,to,kind,items,ax,ay,bx,by){
      segments.set(key,{from,to,kind,items,ax,ay,bx,by});
    }
    for(const [step,pin] of pins)if(!steps.has(step)){pin.remove();pins.delete(step);}
    for(const [i,step] of ordered.entries()){
      const targets=steps.get(step),offset=i-(ordered.length-1)/2;
      const a=-Math.PI/2+i*Math.PI*2/ordered.length;
      const stepX=theme===0?x+Math.cos(a)*Math.min(f.w*.105,72):narrow&&theme===2?f.x+f.w+10:x+(toRight?1:-1)*stepWidth;
      const sy=theme===0?y+Math.sin(a)*Math.min(f.h*.34,Math.max(f.h*.19,b.h*.5+18),86):f.y+f.h*.5+offset*gap;
      let pin=pins.get(step);
      if(!pin){
        pin=btn(String(step.number),()=>chooseStep(step),'sourceStep');
        pin.dataset.hint=step.title;
        pin.setAttribute('aria-label',(step.role==='part'?'Часть ':'Раздел ')+step.number+' · '+step.title);
        pin.dataset.step=step.id;host.append(pin);pins.set(step,pin);
      }
      pin.classList.toggle('dense',compact);
      pin.setAttribute('aria-pressed',String(branch.value===step.id));
      pin.style.left=stepX+'px';pin.style.top=sy+'px';
      connect(step, current.root,step.id,step.edge,targets.map(d=>d.item),x,y,stepX,sy);
      for(const target of targets){
        const item=target.item,link=item.via.find(v=>v.step===step);
        connect(link,step.id,item.target,link.kind,[item],stepX,sy,target.x,target.y);
      }
    }
    for(const d of dots)if(d.item.edge&&!branch.value){
      connect(d.item,current.root,d.item.target,d.item.edge,[d.item],x,y,d.x,d.y);
    }
    for(const [key,line] of paths)if(!segments.has(key)){line.path.remove();paths.delete(key);}
    for(const [key,segment] of segments){
      const {from,to,kind,items,ax,ay,bx,by}=segment;
      let path=paths.get(key)?.path;
      if(!path){
        path=document.createElementNS(NS,'path');
        path.dataset.origin=from;path.dataset.target=to;path.dataset.edge=kind;
        path.setAttribute('pathLength','1');wires.append(path);
      }
      paths.set(key,{path,items});
      const dx=bx-ax,dy=by-ay;
      let curve;
      if(theme===0){
        // Дуга выходит из звезды поперёк касательной, проходит внутри
        // свободного пространства между подписями и заканчивается в метке.
        const bend=Math.sign(dx||1)*Math.min(Math.abs(dx)*.48,Math.abs(dy)*.42);
        curve='M'+ax+' '+ay+' C'+(ax+dx*.46-bend)+' '+(ay+dy*.43)+' '+(bx-dx*.30)+' '+(by-dy*.08)+' '+bx+' '+by;
      }else if(theme===1){
        const cx=narrow?ax:ax+dx*.62;
        curve='M'+ax+' '+ay+' C'+cx+' '+ay+' '+(bx-dx*.56)+' '+by+' '+bx+' '+by;
      }else{
        const other=blocks.filter(r=>r.item.target!==to);
        curve=AtlasSheetPath(ax,ay,bx,by,f,other);
      }
      if(path.getAttribute('d')!==curve)path.setAttribute('d',curve);
      if(play&&!reduce.matches)path.animate([{strokeDasharray:'1',strokeDashoffset:'1'},{strokeDasharray:'1',strokeDashoffset:'0'}],{duration:550,easing:'cubic-bezier(.25,.72,.2,1)'});
    }
    light();
  }
  const resize=new ResizeObserver(()=>schedule());
  for(const el of [flow,host,shelf,host.querySelector('.result'),tools])resize.observe(el);
  return {update,schedule,display,clear:()=>setActive(null),get active(){return active;},get current(){return current;}};
};
