'use strict';
// Один экземпляр Cytoscape на открытое полотно. Идентификаторы узлов стабильны между публикациями.
class AtlasBoard{
  constructor(view,model,select){
    this.view=view;this.select=select;this.model=model;
    this.el=view.querySelector('.viewport');
    this.motion=!matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.pulse=view.querySelector('.pulse');this.dust=view.querySelector('.dust');
    this.percentage=view.querySelector('[data-key="zoomReset"]');
    this.storageRoot='atlas-board-v3-'+model.project.id;
    this.styleName=this.currentStyle();
    this.storage=this.storageKey();
    this.edition=new AtlasEdition(this);
    this.readings=new Map();this.lastRead=new Map();
    this.captions=view.querySelector('.captions');this.captions.replaceChildren();
    this.labels=new Map();this.born=new Map();this.labelsDirty=true;
    this.grain=Array.from({length:2200},(_,i)=>(i*179424673%104729)/104729);
    this.onVisible=()=>{if(!document.hidden){this.labelsDirty=true;this.drawOnce();}};
    document.addEventListener('visibilitychange',this.onVisible);
    this.onMoveEnd=e=>{if(e.propertyName==='height'||e.propertyName==='top')this.onVisible();};
    this.view.addEventListener('transitionend',this.onMoveEnd);
    this.saved={};
    try{this.saved=JSON.parse(localStorage.getItem(this.storage))||{};}catch{}
    this.frame=0;this.last=0;this.scaleLevel=-1;this.hover=null;this.active=null;
    this.cy=cytoscape({container:this.el,styleEnabled:true,style:[],minZoom:.002,maxZoom:5,
      boxSelectionEnabled:false,userZoomingEnabled:false,layout:{name:'preset'},pixelRatio:Math.min(devicePixelRatio,2)});
    this.onWheel=e=>{
      if(e.altKey||!e.deltaY)return;
      e.preventDefault();
      const bounds=this.el.getBoundingClientRect();
      const d=Math.min(250,Math.max(-250,e.deltaY*(e.deltaMode===1?17:e.deltaMode===2?120:1)));
      const z=this.nextZoom||this.cy.zoom();
      this.zoom(z*Math.exp(-d*.0023),{x:e.clientX-bounds.x,y:e.clientY-bounds.y});
    };
    this.el.addEventListener('wheel',this.onWheel,{passive:false});
    this.el.addEventListener('pointerdown',this.cancelMove=()=>{cancelAnimationFrame(this.camera);this.nextZoom=null;});
    this.captions.addEventListener('wheel',this.onWheel,{passive:false});
    this.cy.on('tap','node',e=>{this.choose(e.target.id());});
    this.cy.on('tap',e=>{if(e.target===this.cy)this.clear();});
    this.cy.on('mouseover','node',e=>{this.hover=e.target.id();this.highlight();this.el.style.cursor='pointer';});
    this.cy.on('mouseout','node',()=>{this.hover=null;this.highlight();this.el.style.cursor='grab';});
    this.cy.on('zoom',()=>this.level());
    this.cy.on('pan zoom drag dragfree',()=>{clearTimeout(this.saveTimer);this.saveTimer=setTimeout(()=>this.remember(),240);this.labelsDirty=true;this.drawOnce();});
    this.ro=new ResizeObserver(()=>this.resize());this.ro.observe(this.el);
    this.ro.observe(this.view.querySelector('.compose'));this.ro.observe(this.view.querySelector('.inspector'));
    this.update(model,true);
    if(this.saved.zoom&&this.saved.pan)this.cy.viewport({zoom:this.saved.zoom,pan:this.saved.pan});
    else this.fit(false);
    this.restyle();this.resize();
    this.begin=performance.now();this.drawOnce();
  }
  theme(){
    const css=getComputedStyle(this.view);
    const v=k=>css.getPropertyValue(k).trim();
    return {spot:v('--spot'),fg:v('--ink'),bg:v('--bg'),muted:v('--muted'),panel:v('--pop'),change:v('--change'),
      sky:this.view.classList.contains('sky'),print:this.view.classList.contains('print')};
  }
  currentStyle(){return this.view.classList.contains('sky')?'sky':this.view.classList.contains('print')?'print':'desk';}
  storageKey(){return this.storageRoot+(this.styleName==='sky'?'':'-'+this.styleName)+(this.el.clientWidth<640?'-portrait':'');}
  // На каждом полотне своя камера и раскладка. Выборка, связи и выделение едины.
  restyle(){
    const cy=this.cy;
    if(!cy||cy.destroyed())return;
    const next=this.currentStyle(),changed=this.styleName!==next;
    const c=this.theme();this.colors=c;
    if(changed){
      this.hover=null;this.styleName=next;this.captionReset();
      cancelAnimationFrame(this.camera);this.nextZoom=null;
      this.resize();
    }
    const edge=c.sky?'#95b8fa':c.print?'#8a6e57':'#708bb9';
    cy.style([
      {selector:'node',style:{'label':'','width':24,'height':24,'background-opacity':0,'border-width':0,'overlay-opacity':0,'z-index':6,'events':c.sky?'yes':'no'}},
      {selector:'edge',style:{'curve-style':'unbundled-bezier','control-point-distances':'data(bend)','control-point-weights':[.52],
        'line-color':edge,'opacity':.44,'line-cap':'round','width':1,'overlay-opacity':0,'events':'no'}},
      {selector:'edge[kind="сходство"],edge[kind="ссылается"],edge[kind="предложение"]',style:{'line-style':'dashed','line-dash-pattern':[3,5],'opacity':.31}},
      {selector:'edge[kind="продолжение"],edge[kind="редакция"]',style:{'opacity':.75}},
      {selector:'edge[kind="опубликовано"],edge[kind="ссылка из текущей редакции"]',style:{'line-color':c.change,'opacity':.73}},
      {selector:'edge.secondary',style:{'opacity':.19}},
      {selector:'edge.remote',style:{'opacity':.064}},
      {selector:'edge.quiet',style:{'opacity':.045}},
      {selector:'edge.path',style:{'opacity':.92}}
    ]);
    this.scaleLevel=-1;this.level(true);this.paintBackground();
    if(changed){
      this.highlight();this.drawOnce();
      if(this.motion)AtlasPrint.animate(this.captions,[{opacity:.08,translate:c.print?'-12px 0':'0 11px'},{opacity:1,translate:'0 0'}],{duration:420});
    }
  }
  captionReset(){
    this.labels.clear();this.edition.reset();this.captions.replaceChildren();this.labelsDirty=true;
  }
  arrange(model){
    if(this.styleName!=='sky')return this.edition.arrange(model);
    const cy=this.cy,old=this.saved.positions||{},positions=new Map(),placed=[];
    const fixed=id=>{
      const obj=cy.getElementById(id);
      const q=!this.reflow&&obj.length?obj.position():old[id];
      return q&&Number.isFinite(q.x)&&Number.isFinite(q.y)?{x:q.x,y:q.y}:null;
    };
    const number=id=>{
      let value=0;
      for(let i=0;i<id.length;i++)value=(Math.imul(31,value)+id.charCodeAt(i))>>>0;
      return (value%1009)/1009;
    };
    const small=cy.width()<640,clusters=new Map(),owners=new Map();
    const hubs=model.nodes.filter(x=>x.activity);
    for(const n of hubs)clusters.set(n.id,{n,children:[],parents:new Set()});
    for(const e of model.edges){
      if(!clusters.has(e.from))continue;
      if(clusters.has(e.to))clusters.get(e.to).parents.add(e.from);
      else{
        const others=owners.get(e.to)||[];
        for(const owner of others.slice(-3))clusters.get(e.from).parents.add(owner);
        others.push(e.from);owners.set(e.to,others);
      }
    }
    for(const n of model.nodes){
      if(n.activity)continue;
      const id='a'+(n.request||n.change||'');
      const key=owners.get(n.id)?.[0]||(clusters.has(id)?id:hubs[0]?.id);
      clusters.get(key)?.children.push(n);
    }
    const ratio=small?clamp(.8*cy.width()/Math.max(260,cy.height()-260),.46,.83):clamp(cy.width()/Math.max(300,cy.height()-250),1.38,2.4);
    for(const [id,g] of clusters){
      const size=g.children.length;
      const radius=size?Math.min(1400,133+Math.sqrt(size)*48):110;
      const span=size<2?168:radius*.89+52;
      const links=[...g.parents].map(t=>positions.get(t)).filter(Boolean);
      const origin=links.length?links.reduce((a,t)=>({x:a.x+t.x/links.length,y:a.y+t.y/links.length}),{x:0,y:0}):{x:0,y:0};
      let pos=fixed(id);
      const phase=number(id)*Math.PI*2;
      if(!pos&&placed.length){
        // Размещение в свободных промежутках. Учитываются общие источники и продолжения.
        const first=placed.length>190?placed.at(-1):origin;
        let best=Infinity,available=0;
        for(let i=0;i<Math.min(470,48+placed.length*6);i++){
          const a=phase+i*2.39996323;
          const d=(span+150)*(.86+.106*Math.sqrt(i)+.004*i);
          const x=first.x+Math.cos(a)*d*ratio,y=first.y+Math.sin(a)*d;
          let gap=Infinity;
          for(let index=placed.length-1;index>=0;index--){
            const p=placed[index];
            gap=Math.min(gap,Math.hypot((p.x-x)/(small?.81:1.48),(p.y-y)/(small?1.06:.83))/(span+p.span));
            if(gap<.82)break;
          }
          if(gap<.82)continue;
          const score=Math.hypot(x/ratio,y)*(links.length?.31:1)+Math.hypot((x-origin.x)/ratio,y-origin.y)*(links.length?1:.11)+
            (gap<1?210*(1-gap):0)+Math.abs(Math.cos(a*2))*15;
          if(score<best){best=score;pos={x,y};}
          if(++available>18)break;
        }
        if(!pos){
          if(small){
            const maxY=placed.reduce((m,p)=>Math.max(m,p.y+p.span),0);
            pos={x:origin.x+Math.sin(phase)*170,y:maxY+span+120};
          }else{
            const maxX=placed.reduce((m,p)=>Math.max(m,p.x+p.span),0);
            pos={x:maxX+span+120,y:origin.y+Math.sin(phase)*170};
          }
        }
      }
      pos=pos||{x:0,y:0};
      placed.push({...pos,span});positions.set(id,pos);
      const group=g.children;
      group.sort((a,b)=>{const weight=n=>n.role==='part'?0:n.role==='hit'||n.role==='knowledge'?1:2;return weight(a)-weight(b);});
      const count=group.length;
      for(let i=0;i<count;i++){
        const n=group[i];
        let q=fixed(n.id);
        if(!q){
          const r=count<2?173:Math.min(radius*1.14,136+Math.sqrt(i+.55)*58);
          const angle=(count===1?-.61+number(id)*1.3:phase+i*2.39996323)+number(n.id)*.24;
          const s=.92+number(n.id)*.19;
          const near=owners.get(n.id);
          const center=near&&near.length>1?near.map(key=>positions.get(key)).filter(Boolean):[];
          const xx=Math.cos(angle)*r*(small?.74:1.23)*s,yy=Math.sin(angle)*r*(small?1.12:.79)*s;
          q=center.length>1?{x:center.reduce((a,t)=>a+t.x,0)/center.length+xx*.36,y:center.reduce((a,t)=>a+t.y,0)/center.length+yy*.36}:
             {x:pos.x+xx,y:pos.y+yy};
        }
        positions.set(n.id,q);
      }
    }
    return positions;
  }
  update(model,initial=false){
    this.model=model;
    const cy=this.cy,positions=this.arrange(model);
    const elements=[],nodeIds=new Set(),edgeIds=new Set();
    for(const n of model.nodes){
      const pos=positions.get(n.id);if(!pos)continue;
      nodeIds.add(n.id);
      const context=n.activity||n.request||n.change||'';
      const warn=['protected','conflict','invalid','error','interrupted'].includes(n.stage);
      const pending=n.activity&&!n.done;
      const tone=warn||n.role==='archived'||n.op==='delete'||n.role==='gap'?'warn':pending?'pending':
        ['change','knowledge'].includes(n.role)?'change':'query';
      elements.push({group:'nodes',data:{...n,context,tone,warn,pending:!!pending},classes:n.activity?'hub':'',position:pos});
    }
    for(const e of model.edges){
      if(!nodeIds.has(e.from)||!nodeIds.has(e.to))continue;
      const edge='l'+e.from+'_'+e.to+'_'+String(e.kind);
      if(edgeIds.has(edge))continue;
      edgeIds.add(edge);
      const a=positions.get(e.from),b=positions.get(e.to);
      const t=e.from.charCodeAt(3)+e.to.charCodeAt(7)||5;
      const bend=Math.max(9,Math.min(88,Math.hypot(a.x-b.x,a.y-b.y)*(.065+.015*(t%7))))*(t%2?1:-1);
      elements.push({group:'edges',data:{id:edge,source:e.from,target:e.to,kind:e.kind,bend}});
    }
    const fresh=[];
    cy.batch(()=>{
      cy.edges().filter(x=>!edgeIds.has(x.id())).remove();
      cy.nodes().filter(x=>!nodeIds.has(x.id())).remove();
      for(const el of elements){
        const old=cy.getElementById(el.data.id);
        if(!old.length)fresh.push(el);
        else{old.data(el.data);if(el.position&&this.styleName!=='sky')old.position(el.position);}
      }
      const entered=cy.add(fresh);
      if(!initial&&entered.length&&this.motion){
        const edges=entered.edges();
        edges.style('opacity',0);
        edges.animate({style:{opacity:.72}},{duration:650,easing:'ease-out',complete:()=>edges.removeStyle('opacity')});
        const start=performance.now();
        entered.nodes().forEach(x=>this.born.set(x.id(),start));
      }
    });
    this.scaleLevel=-1;this.level(true);this.highlight();this.newAt=performance.now();
    if(!initial&&this.active){
      const n=cy.getElementById(this.active);
      if(!n.length)this.clear();
      else if(this.styleName!=='sky')this.focus(n,true);
    }
  }
  level(force=false){
    const cy=this.cy;
    if(!cy||cy.destroyed())return;
    const z=cy.zoom(),v=z<.32?0:z<.62?1:z<1.46?2:3;
    this.percentage.textContent=Math.round(z*100)+'%';
    this.percentage.dataset.hint=['Обзор','Запросы','Связи','Выдержки'][v]+' · Вернуть 100%';
    this.el.dataset.level=String(v);
    const scale=Math.round(Math.log(z)*11);
    this.labelsDirty=true;
    if(!force&&this.scaleLevel===v&&this.lastScale===scale)return;
    const full=force||this.scaleLevel!==v;
    this.scaleLevel=v;this.lastScale=scale;
    if(this.styleName!=='sky'){this.drawOnce();return;}
    const unit=Math.max(.035,z);
    cy.batch(()=>{
      cy.nodes('.hub').style({width:29/unit,height:29/unit});
      cy.nodes().not('.hub').style({width:(v?16:9)/unit,height:(v?16:9)/unit});
      cy.edges().style('width',(.7+Math.min(1,z)*.27)/unit);
      if(full)for(const e of cy.edges()){
        const a=e.source().position(),b=e.target().position(),kind=e.data('kind');
        const weak=['ссылается','сходство','предложение'].includes(kind);
        const essential=['продолжение','редакция','опубликовано','ссылка из текущей редакции','переданное вложение'].includes(kind);
        const span=Math.hypot(a.x-b.x,a.y-b.y);
        e.toggleClass('secondary',v<2&&!essential&&(weak||span>420));
        e.toggleClass('remote',v<2&&!essential&&(span>930||weak&&span>550||!v&&span>530));
      }
    });
    if(full)this.relabel();
    this.drawOnce();
  }
  relabel(){
    if(this.styleName!=='sky'){this.labelsDirty=true;return;}
    const v=this.scaleLevel;
    const keep=new Set(),nodes=this.cy.nodes();
    for(const n of nodes){
      const x=this.at(n.data()),hub=!!x.activity,near=['hit','knowledge','archived'].includes(x.role);
      if(!hub&&!(v>=2||v===1&&near||x.id===this.hover||x.id===this.active))continue;
      if(!hub&&x.change&&nodes.getElementById('a'+x.change)?.data('title')===x.title&&v<3)continue;
      keep.add(x.id);
      const text=String(x.title||'').trim();
      const cut=s=>s.length>70?s.slice(0,66).replace(/\s+\S*$/,'')+'…':s;
      const date=x.when?new Date(x.when):null;
      const when=date&&!isNaN(date)?date.toLocaleDateString('ru-RU',{day:'numeric',month:'short',year:'numeric'}):'';
      const meta=v===3?(x.excerpt&&x.excerpt!==text?x.excerpt:when):'';
      let b=this.labels.get(x.id);
      if(!b){
        b=document.createElement('button');b.type='button';b.className='caption';b.dataset.nodeId=x.id;
        b.addEventListener('click',()=>this.choose(x.id));
        b.addEventListener('pointerenter',()=>{if(this.hover!==x.id){this.hover=x.id;this.highlight();}});
        b.addEventListener('pointerleave',()=>{if(this.hover===x.id){this.hover=null;this.highlight();}});
        this.labels.set(x.id,b);this.captions.append(b);
      }
      b.classList.toggle('hub',hub);b.classList.toggle('detail',!!meta);
      b.dataset.tone=x.tone;
      const stamp=[text,meta,x.op,x.stage,x.tone].join('|');
      if(b.stamp!==stamp){
        const line=document.createElement('span');
        let label=cut(text);
        if(x.op&&label.length>36)label=label.split(/[.?!]\s/)[0];
        line.textContent=label;
        if(x.warn||x.pending||x.op==='delete'){
          const i=document.createElement('span');i.className='mark';
          i.innerHTML=icon(x.pending?'clock':x.stage==='protected'?'lock':x.op==='delete'?'tray':'alert');
          line.prepend(i);
        }
        b.setAttribute('aria-label',text);
        b.replaceChildren(line);
        if(meta){const t=document.createElement('small');t.textContent=meta;b.append(t);}
        b.stamp=stamp;
      }
    }
    for(const [id,b] of this.labels)if(!keep.has(id)){b.remove();this.labels.delete(id);}
    this.labelsDirty=true;
  }
  layoutCaptions(){
    this.labelsDirty=false;
    const cy=this.cy,w=cy.width(),h=cy.height(),small=w<=740;
    const bounds=this.view.querySelector('.compose').getBoundingClientRect();
    const minY=this.view.querySelector('.head').getBoundingClientRect().bottom+9;
    const height=Math.min(h-40,bounds.top-14),occupied=[],entries=[];
    const faint=[],boxes=[];
    const hasPanel=!this.view.querySelector('.inspector').hidden;
    if(hasPanel){
      const r=this.view.querySelector('.inspector').getBoundingClientRect();
      occupied.push([r.x-21,r.y-30,r.right+16,r.bottom+30]);
    }
    const controls=this.view.querySelector('.mapbar').getBoundingClientRect();
    if(controls.width)occupied.push([controls.left-7,controls.top-10,controls.right+7,controls.bottom+12]);
    const nodes=cy.nodes();
    const compare=(a,b)=>a[2]-b[2];
    for(const n of nodes){
      const {x,y}=n.renderedPosition();
      const id=n.id(),hub=n.hasClass('hub'),b=this.labels.get(id);
      if(x<0||x>w||y<0||y>h){if(b)b.style.visibility='hidden';continue;}
      const r=hub?13:5;
      if(hub||this.scaleLevel||!small)occupied.push([x-r,y-r,x+r,y+r]);
      else faint.push([id,x,y]);
      if(!b)continue;
      const active=this.active===id;
      if(active&&hasPanel){b.style.visibility='hidden';continue;}
      const priority=this.hover===id?-5:active?-3:hub?0:n.hasClass('path')?1:n.data('role')==='hit'?2:3;
      entries.push([b,n,priority,x,y]);
    }
    entries.sort(compare);
    for(const entry of entries){
      const b=entry[0];entry.push(b.offsetWidth,b.offsetHeight);
    }
    const pad=small?9:24,drawn=new Set();
    let used=0;
    for(const [b,n,priority,x,y,bw,bh] of entries){
      const away=n.hasClass('quiet'),hub=n.hasClass('hub'),r=hub?23:12;
      const key=b.getAttribute('aria-label')?.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
      if(this.scaleLevel<2&&key&&drawn.has(key)&&priority>=0){b.style.visibility='hidden';continue;}
      const side=x<w*.5?-1:1;
      const right=[x+r,y-bh/2],left=[x-r-bw,y-bh/2],below=[x-bw*.5,y+r],above=[x-bw*.5,y-r-bh];
      const options=hub?[below,side<0?left:right,above,side<0?right:left]:[side<0?left:right,below,above,side<0?right:left];
      if(priority<0)options.push([x+r,y+r*.53],[x-r-bw,y+r*.53],[x+r,y-r*.53-bh],[x-r-bw,y-r*.53-bh]);
      let best=null,low=Infinity;
      const dense=used>Math.max(14,w*h/13400);
      for(const [i,[l,t]] of options.entries()){
        if(l<pad||l+bw>w-pad||t<minY||t+bh>height||dense)continue;
        if(occupied.some(o=>o[0]<l+bw+4&&o[2]>l-4&&o[1]<t+bh+3&&o[3]>t-3))continue;
        // Держим заголовки вне траектории их собственных связей.
        let cost=i;
        for(const [,px,py] of faint)if(px>l-6&&px<l+bw+6&&py>t-4&&py<t+bh+4)cost+=2;
        for(const m of n.neighborhood('node')){
          const q=m.renderedPosition(),dx=q.x-x,dy=q.y-y,d=Math.hypot(dx,dy)||1;
          for(let r=12;r<Math.min(d,bw+40);r+=12){
            const px=x+r*dx/d,py=y+r*dy/d;
            if(px>=l-5&&px<=l+bw+5&&py>=t-5&&py<=t+bh+5){cost+=9;break;}
          }
        }
        if(cost<low){low=cost;best=[l,t];}
      }
      if(!best){b.style.visibility='hidden';continue;}
      const [l,t]=best;
      occupied.push([l-5,t-4,l+bw+5,t+bh+5]);used++;if(key)drawn.add(key);
      b.classList.toggle('quiet',away);b.classList.toggle('peek',n.hasClass('current'));
      b.style.visibility='visible';
      b.style.transform='translate3d('+Math.round(l)+'px,'+Math.round(t)+'px,0)';
      boxes.push([l-4,t-4,l+bw+4,t+bh+4]);
    }
    this.underText=new Set(faint.filter(([,x,y])=>boxes.some(([l,t,r,b])=>l<x&&x<r&&t<y&&y<b)).map(([id])=>id));
  }
  remember(){
    if(!this.cy||this.cy.destroyed())return;
    const positions={};
    this.cy.nodes().forEach(x=>{positions[x.id()]={...x.position()};});
    const view=this.active&&this.lastOverview||{pan:this.cy.pan(),zoom:this.cy.zoom()};
    this.saved={positions,pan:{...view.pan},zoom:view.zoom};
    try{localStorage.setItem(this.storage,JSON.stringify(this.saved))}catch{}
  }
  highlight(){
    const cy=this.cy,x=cy.getElementById(this.hover||this.active||'none');
    cy.batch(()=>{
      cy.elements().removeClass('quiet path current');
      if(!x.length)return;
      let path=x.closedNeighborhood();
      const pending=[x],seen=new Set();
      for(let i=0;i<pending.length;i++){
        const n=pending[i];
        if(seen.has(n.id()))continue;
        seen.add(n.id());
        for(const e of n.incomers('edge')){
          if(n.hasClass('hub')&&!['продолжение','редакция','предложение'].includes(e.data('kind')))continue;
          if(e.data('kind')==='ссылается'&&(!n.same(x)||n.data('role')==='hit'))continue;
          const source=e.source();
          path=path.union(e).union(source);
          if(!seen.has(source.id()))pending.push(source);
        }
      }
      cy.elements().difference(path).addClass('quiet');path.addClass('path');x.addClass('current');
    });
    this.relabel();this.drawOnce();
  }
  clear(){
    this.active=null;this.hover=null;this.highlight();this.select(null);
    if(this.lastOverview){
      const view=this.lastOverview;
      this.lastOverview=null;
      this.move(view.zoom,view.pan);
    }
    this.labelsDirty=true;
  }
  // У общих источников свои выдержки и выбранные строки для каждого запроса.
  at(x,request=null){
    if(!x.card)return x;
    const r=request&&x.positions?.[request]?request:this.lastRead.get(x.id)||x.request;
    const where=x.positions?.[r];
    if(!where&&r!==x.request)return x;
    const selection=this.readings.get(x.id+':'+r);
    const card=where?.card||x.card;
    if(selection?.card===card)return {...x,...selection};
    return where&&r!==x.request?{...x,...where,request:r}:x;
  }
  choose(id,open=true,address=null){
    const cy=this.cy,n=cy.getElementById(id);
    if(!n.length)return;
    const x=n.data();
    if(x.card&&open){
      const parent=this.active&&cy.getElementById(this.active).data('activity');
      const request=address?.request||(parent&&x.positions?.[parent]?parent:null);
      if(request)this.lastRead.set(id,request);
      if(address?.focusLine&&request){
        const {card,line,through,excerpt,focusLine,focusThrough}=address;
        this.readings.set(id+':'+request,{request,card,line,through,excerpt,focusLine,focusThrough});
      }
    }
    if(!this.active&&open)this.lastOverview={zoom:cy.zoom(),pan:{...cy.pan()}};
    if(this.styleName!=='sky')this.edition.locate(id);
    this.active=id;this.hover=null;this.highlight();
    if(open)this.select(this.at(x));
    this.focus(n,open);
  }
  focus(n,open){
    if(this.styleName!=='sky')return this.edition.focus(n.id(),open);
    const cy=this.cy,pos=n.position(),rect=this.el.getBoundingClientRect();
    const z=Math.max(.94,Math.min(cy.zoom()*1.04,1.52));
    this.move(z,{x:rect.width*(open&&rect.width>740?.324:.5)-pos.x*z,y:rect.height*(rect.width<=740?.281:.438)-pos.y*z});
  }
  zoom(z,point){
    const cy=this.cy;
    z=Math.max(cy.minZoom(),Math.min(cy.maxZoom(),z));
    const p=point||{x:cy.width()*.5,y:cy.height()*.46},prev=cy.pan(),scale=z/cy.zoom();
    this.move(z,{x:p.x-(p.x-prev.x)*scale,y:p.y-(p.y-prev.y)*scale},185);
  }
  move(zoom,pan,ms=485){
    const cy=this.cy;
    cancelAnimationFrame(this.camera);
    const from={...cy.pan()},start=cy.zoom(),begin=performance.now();
    this.nextZoom=zoom;
    const step=t=>{
      if(!cy||cy.destroyed())return;
      const a=this.motion&&ms?Math.min(1,Math.max(0,(t-begin)/ms)):1;
      const k=1-(1-a)**3;
      cy.viewport({zoom:start+(zoom-start)*k,pan:{x:from.x+(pan.x-from.x)*k,y:from.y+(pan.y-from.y)*k}});
      this.labelsDirty=true;this.drawOnce();
      if(a<1)this.camera=requestAnimationFrame(step);
      else{this.nextZoom=null;this.remember();}
    };
    step(begin);
  }
  fit(animate=true){
    const cy=this.cy;
    if(animate&&this.active){this.lastOverview=null;this.clear();}
    if(this.styleName!=='sky')return this.edition.fit(animate);
    const W=cy.width(),H=cy.height();
    let x1=Infinity,y1=Infinity,x2=-Infinity,y2=-Infinity;
    for(const n of cy.nodes()){
      const p=n.position();
      x1=Math.min(x1,p.x);x2=Math.max(x2,p.x);y1=Math.min(y1,p.y);y2=Math.max(y2,p.y);
    }
    if(!isFinite(x1))return;
    const top=H<560?85:Math.max(111,H*.168);
    const bottom=H-(H<560?155:W<741?236:Math.max(181,H*.247));
    const horizontal=W<640?Math.max(192,W-65):W-Math.min(345,W*.26);
    const z=clamp(Math.min(horizontal/Math.max(1,x2-x1),Math.max(140,bottom-top)/Math.max(1,y2-y1)),cy.minZoom(),1.18);
    this.move(z,{x:W*.5-(x1+x2)*.5*z,y:(top+bottom)*.5-(y1+y2)*.5*z},animate?515:0);
  }
  resize(){
    if(!this.cy||this.cy.destroyed())return;
    if(!this.el.clientWidth||!this.el.clientHeight)return;
    const key=this.storageKey();
    const changed=this.storage!==key;
    if(changed){
      this.remember();this.storage=key;this.saved={};this.lastOverview=null;
      try{this.saved=JSON.parse(localStorage.getItem(key))||{};}catch{}
    }
    this.cy.resize();this.labelsDirty=true;
    if(changed){
      this.captionReset();
      this.reflow=true;
      const locations=this.arrange(this.model);
      this.reflow=false;
      this.cy.nodes().positions(n=>locations.get(n.id())||n.position());
      this.level(true);
    }
    this.amber=getComputedStyle(this.view).getPropertyValue('--amber').trim();
    if(this.lastWidth&&(changed||this.el.clientWidth!==this.lastWidth||this.el.clientHeight!==this.lastHeight)){
      const saved=changed&&this.saved.zoom&&this.saved.pan;
      if(saved)this.move(this.saved.zoom,this.saved.pan,0);
      else this.fit(false);
      if(this.active){
        this.lastOverview={zoom:this.cy.zoom(),pan:{...this.cy.pan()}};
        if(this.styleName!=='sky')this.edition.locate(this.active);
        this.focus(this.cy.getElementById(this.active),true);
      }
    }
    this.lastWidth=this.el.clientWidth;this.lastHeight=this.el.clientHeight;
    const rect=this.el.getBoundingClientRect(),d=Math.min(2,devicePixelRatio);
    for(const canvas of [this.pulse,this.dust]){
      const w=Math.round(rect.width*d),h=Math.round(rect.height*d);
      if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
      canvas.getContext('2d').setTransform(d,0,0,d,0,0);
    }
    this.paintBackground();this.drawOnce();
  }
  paintBackground(){
    const ctx=this.dust.getContext('2d'),w=this.el.clientWidth,h=this.el.clientHeight,c=this.theme();
    ctx.clearRect(0,0,w,h);
    if(!c.sky)return;
    const g=ctx.createRadialGradient(w*.5,h*.45,1,w*.5,h*.45,w*.6);
    g.addColorStop(0,'#2b327230');g.addColorStop(.64,'#26245609');g.addColorStop(1,'#080c1c06');
    ctx.fillStyle=g;ctx.fillRect(0,0,w,h);
    let seed=8141;const rand=()=>((seed=seed*16807%2147483647)/2147483647);
    for(let i=0;i<Math.min(2200,w*h/875);i++){
      ctx.fillStyle='rgba(162,186,255,'+(.055+.34*rand()**3)+')';
      ctx.beginPath();ctx.arc(w*rand(),h*rand(),.22+.83*rand()**4,0,2*Math.PI);ctx.fill();
    }
  }
  drawOnce(){
    if(this.frame||!this.cy||this.cy.destroyed())return;
    this.frame=requestAnimationFrame(t=>this.paint(t));
  }
  haze(ctx,x,y,r,t,index,col,alpha,weight){
    // Световой след показывает активную часть графа. У декоративных частиц нет подписей или связи с данными.
    ctx.save();ctx.translate(x,y);
    ctx.rotate(-.43+Math.sin(index*1.7)*.7+Math.sin(t*.2)*.06);
    const glow=ctx.createRadialGradient(0,0,r*.026,0,0,r*1.22);
    glow.addColorStop(0,col);glow.addColorStop(.24,'#5266dc85');glow.addColorStop(.61,'#444dc773');glow.addColorStop(1,'#3636b900');
    ctx.globalAlpha=alpha*.42;ctx.fillStyle=glow;ctx.fillRect(-r*1.3,-r*1.3,r*2.6,r*2.6);
    ctx.scale(1,.74);
    const tau=Math.PI*2;
    const timing=t*.095+index;
    const grad=ctx.createLinearGradient(-r,0,r,0);
    grad.addColorStop(0,'#8175ff');grad.addColorStop(.44,'#648dff');grad.addColorStop(.78,col);grad.addColorStop(1,'#b68bff');
    ctx.strokeStyle=grad;ctx.fillStyle=grad;
    const curves=weight>2?38:weight>1?16:6;
    for(let i=0;i<curves;i++){
      const p=i/curves*tau;
      ctx.beginPath();ctx.lineWidth=(i%7===0?1:.58);
      ctx.globalAlpha=alpha*(i%7===0?.34:.17);
      const points=weight>1?100:52;
      for(let j=0;j<=points;j++){
        const a=j/points*tau,b=p+timing+Math.sin(a*3+timing)*.86+a*2;
        const rad=r*(.68+.21*Math.cos(b)+.083*Math.cos(a*3+timing*.9+p*.32)+.047*Math.sin(5*a+b));
        const u=Math.cos(a)*rad,v=Math.sin(a)*rad*.92+r*.21*Math.sin(b);
        if(!j)ctx.moveTo(u,v);else ctx.lineTo(u,v);
      }
      ctx.stroke();
    }
    const count=Math.floor(350*weight);
    for(let i=0;i<count;i++){
      const a=i*2.39996323+timing*.22,b=(i*1.193+.39*timing)+Math.cos(a*3+.4*timing)*.6;
      const u=this.grain[i],v=this.grain[i+275];
      const rad=r*(.67+.26*Math.cos(b)+.091*Math.sin(3*a+timing)+(v-.5)*.51);
      const xx=Math.cos(a)*rad,yy=Math.sin(a)*rad*.92+r*.21*Math.sin(b)+r*.19*(u-.5);
      const size=(.44+u**3*1.18);
      ctx.globalAlpha=alpha*(.21+.75*v);ctx.fillRect(xx,yy,size,size);
    }
    ctx.restore();
  }
  paint(t){
    this.frame=0;
    if(!this.cy||this.cy.destroyed()||document.hidden||this.view.querySelector(".overlay:not([hidden]) .paper.spread")||!this.el.clientWidth)return;
    if(this.styleName!=='sky'){this.edition.paint(t);return;}
    if(this.motion&&!this.labelsDirty&&t-this.last<33){this.drawOnce();return;}
    this.last=t;
    if(this.labelsDirty)this.layoutCaptions();
    const c=this.colors||this.theme(),ctx=this.pulse.getContext('2d'),w=this.el.clientWidth,h=this.el.clientHeight;
    ctx.clearRect(0,0,w,h);
    const clock=this.motion?t*.001:0,cy=this.cy,z=cy.zoom();
    const top=cy.nodes('.hub'),active=cy.getElementById(this.hover||this.active||'none');
    const focused=!!active.length;
    const visible=cy.nodes().filter(n=>{const p=n.renderedPosition();return p.x>-130&&p.y>-130&&p.x<w+130&&p.y<h+130;});
    const tone=n=>n.data('tone')==='warn'?this.amber:n.data('tone')==='change'?c.change:c.spot;
    if(c.sky){
      let k=0;
      const supernova=focused?active:top.length===1?top:null;
      if(supernova&&supernova.length){
        const {x,y}=supernova.renderedPosition();
        const scale=this.active&&w>740?Math.min(w*.16,h*.248):Math.min(w*.23,h*.204);
        const size=clamp(scale*Math.sqrt(z),63,Math.min(w,h)*.34);
        this.haze(ctx,x,y,size,clock,2,tone(supernova),this.active?.93:.75,w<800?2.3:4.7);
      }
      for(const n of visible){
        if(!n.hasClass('hub')||n.hasClass('quiet')||n.same(supernova||cy.collection())||k>=17)continue;
        const {x,y}=n.renderedPosition(),p=Number.parseInt(n.id().slice(-3),16)||k;
        const r=clamp(Math.sqrt(z)*104,26,118);
        this.haze(ctx,x,y,r,clock,p,tone(n),focused?.25:top.length>9?.30:.46,top.length<6?1.3:.66);k++;
      }
    }
    let i=0;
    for(const e of (focused?cy.edges('.path'):cy.edges().slice(0,65))){
      if(i++>58||e.hasClass('quiet')||!focused&&e.hasClass('remote'))continue;
      const a=e.source().renderedPosition(),b=e.target().renderedPosition();
      const p=e.renderedControlPoints()?.[0]||{x:(a.x+b.x)*.5,y:(a.y+b.y)*.5};
      const q=(clock*(.078+.018*(i%5))+i*.184)%1;
      const x=a.x*(1-q)**2+2*p.x*q*(1-q)+b.x*q*q,y=a.y*(1-q)**2+2*p.y*q*(1-q)+b.y*q*q;
      if(x<0||x>w||y<0||y>h)continue;
      ctx.globalAlpha=Math.sin(q*Math.PI)*(e.hasClass('path')?.92:.66);
      ctx.fillStyle=c.sky?'#c2d9ff':c.spot;
      ctx.beginPath();ctx.arc(x,y,e.hasClass('path')?1.8:1.04,0,Math.PI*2);ctx.fill();
    }
    let idx=0;
    for(const n of visible){
      const {x,y}=n.renderedPosition();
      const hub=n.hasClass('hub'),mark=n.hasClass('current'),near=['hit','knowledge'].includes(n.data('role'));
      const born=this.born.get(n.id());
      let intro=born?Math.min(1,(t-born)/850):1;
      if(intro<=0)continue;
      if(intro>=1)this.born.delete(n.id());
      const amount=(this.underText?.has(n.id())?.1:n.hasClass('quiet')?.29:1)*intro;
      const col=tone(n),radius=(mark?9:hub?clamp(5+z*1.29,5.1,9):near?clamp(2+z*1.7,2.4,5):clamp(1.48+z,1.5,3.8))*intro;
      const wave=clock*.98+(idx++)*1.71;
      ctx.save();ctx.translate(x,y);
      if(c.sky&&amount>.31){
        const size=mark?51:hub?32:near?12:7;
        const g=ctx.createRadialGradient(0,0,0,0,0,size);
        g.addColorStop(0,col);g.addColorStop(1,'rgba(49,83,200,0)');
        ctx.globalAlpha=(hub?.39:.18)*amount;ctx.fillStyle=g;ctx.fillRect(-size,-size,size*2,size*2);
      }
      ctx.strokeStyle=col;ctx.fillStyle=col;
      if(hub||mark){
        ctx.globalAlpha=amount*(mark?.84:.53);ctx.lineWidth=.9;
        if(n.data('pending'))ctx.setLineDash([2,4]);
        const r=radius+7+Math.sin(wave)*.85;
        ctx.beginPath();ctx.arc(0,0,r,0,Math.PI*2);ctx.stroke();ctx.setLineDash([]);
        if(mark||n.data('pending')||intro<1){
          const a=wave*.75,b=r+6+(1-intro)*24;
          ctx.beginPath();ctx.arc(0,0,b,a,a+Math.PI*(.89+.15*Math.sin(wave)));ctx.stroke();
          ctx.beginPath();ctx.arc(Math.cos(a)*b,Math.sin(a)*b,1.7,0,Math.PI*2);ctx.fill();
        }
      }
      ctx.globalAlpha=amount;
      if(c.sky){
        const g=ctx.createRadialGradient(-radius*.27,-radius*.35,.1,0,0,radius*1.16);
        g.addColorStop(0,hub||mark?'#f6fcff':col);g.addColorStop(1,col);ctx.fillStyle=g;
      }
      ctx.beginPath();
      if(hub&&n.data('role')==='change'){
        ctx.rotate(Math.PI*.25);
        ctx.roundRect(-radius*.89,-radius*.89,radius*1.78,radius*1.78,radius*.45);
      }else if(hub&&(!n.data('warn')||mark)){
        const rad=radius*1.42;
        for(let l=0;l<4;l++){
          if(!l)ctx.moveTo(0,-rad);
          ctx.quadraticCurveTo(rad*.195,-rad*.18,rad,0);
          ctx.rotate(Math.PI*.5);
        }
      }else ctx.arc(0,0,radius,0,Math.PI*2);
      ctx.fill();ctx.restore();
    }
    ctx.globalAlpha=1;
    if(this.motion)this.drawOnce();
  }
  destroy(){
    this.remember();clearTimeout(this.saveTimer);cancelAnimationFrame(this.frame);this.ro.disconnect();
    this.el.removeEventListener('wheel',this.onWheel);
    this.el.removeEventListener('pointerdown',this.cancelMove);
    this.captions.removeEventListener('wheel',this.onWheel);
    document.removeEventListener('visibilitychange',this.onVisible);
    this.view.removeEventListener('transitionend',this.onMoveEnd);
    this.captionReset();cancelAnimationFrame(this.camera);
    this.cy.destroy();
  }
}
// Две проекции того же графа. Содержимое и отношения берутся только из ответа board.
// В обзоре один материал получает одно место, сколько бы раз на него ни ссылались.
class AtlasEdition{
  constructor(board){this.board=board;this.reset();}
  reset(){
    this.items=new Map();this.overview=new Set();this.near=new Map();this.details=null;
    this.links=[];this.drag=null;this.lastZoom=0;this.model=null;this.byId=new Map();
  }
  arrange(model){
    const b=this.board,cy=b.cy,print=b.styleName==='print',small=cy.width()<640;
    const points=new Map(),fixed=b.saved.positions||{};
    const entries=model.nodes.filter(x=>x.activity);
    this.model=model;this.byId=new Map(model.nodes.map(x=>[x.id,x]));
    this.print=print;this.small=small;
    const near=this.near=new Map(),order=this.order=new Map(),overview=this.overview=new Set();
    const give=(from,to,kind)=>{
      if(!near.has(from))near.set(from,[]);
      const links=near.get(from);if(links.some(x=>x.id===to))return;
      links.push({id:to,kind});
    };
    for(const {from,to,kind} of model.edges){
      if(!this.byId.has(from)||!this.byId.has(to))continue;
      give(from,to,kind);give(to,from,kind);
    }
    const rank=x=>({'опубликовано':0,'ссылка из текущей редакции':1,'переданное вложение':1,'совпадение':2,
      'редакция':3,'продолжение':3,'предыдущая версия':4,'предложение':5,'ссылается':6,'часть':7})[x.kind]??8;
    for(const list of near.values())list.sort((l,r)=>rank(l)-rank(r));
    const put=(n,x,y)=>{
      const live=cy.getElementById(n.id),p=(!b.reflow&&live.length)?live.position():fixed[n.id];
      points.set(n.id,p&&Number.isFinite(p.x)&&Number.isFinite(p.y)?{x:p.x,y:p.y}:{x,y});
    };
    const rows=small?5:print?4:5;
    const columns=small?1:Math.max(1,Math.ceil(Math.sqrt(entries.length/rows)*1.03-.16));
    const strideX=small?476:print?765:1024,strideY=small?814:print?603:708;
    let rankId=0;
    // У каждого блока своя колонка ссылок. Собираем сначала общие для нескольких запросов.
    for(let i=0;i<entries.length;i+=rows){
      const g=entries.slice(i,i+rows),bucket=Math.floor(i/rows);
      const ox=bucket%columns*strideX,oy=Math.floor(bucket/columns)*strideY;
      const materials=[],pending=new Map();
      const right=print||small;
      for(const [j,n] of g.entries()){
        const px=small?0:print?0:[407,585,358,634,426][j];
        const py=small?j*147:print?j*141:[0,125,249,374,507][j];
        overview.add(n.id);order.set(n.id,i+j+1);put(n,ox+px,oy+py);
        const direct=(near.get(n.id)||[]).filter(e=>!this.byId.get(e.id).activity&&rank(e)<7);
        pending.set(j,direct);
      }
      const max=g.length===1?3:small?3:4;
      for(let z=0;z<max&&materials.length<max;z++)for(const [j,list] of pending){
        if(materials.length===max)break;
        const e=list[z];if(!e||overview.has(e.id))continue;
        overview.add(e.id);materials.push({node:this.byId.get(e.id),j});
      }
      materials.sort((a,b)=>a.j-b.j);
      for(const [j,{node}] of materials.entries()){
        const mid=small?73.5*(g.length-1):print?70.5*(g.length-1):[0,58,112,171,239][g.length-1];
        const px=small?219:print?423:[-116,109,-108,115][j];
        const py=materials.length===1?mid:right?mid+(j-(materials.length-1)/2)*(small?188:124):
          mid+([[],[0],[-45,49],[-120,0,124],[-193,-69,82,196]][materials.length][j]);
        put(node,ox+px,oy+py);order.set(node.id,++rankId);
      }
    }
    // Менее близкие материалы и длинные задания раскрываются из узла или из списка связей.
    // Их координаты не увеличивают прямоугольник обзора за пределы активной части проекта.
    let rest=0;
    const floor=(Math.ceil(entries.length/(rows*columns))||1)*strideY;
    for(const n of model.nodes)if(!points.has(n.id)){
      order.set(n.id,++rankId);
      put(n,(rest%6)*(print?308:218),floor+Math.floor(rest/6)*(print?123:248));rest++;
    }
    for(const [id,el] of this.items)if(!this.byId.has(id)){el.remove();this.items.delete(id);}
    this.links=model.edges.filter(x=>this.byId.has(x.from)&&this.byId.has(x.to));
    this.details=null;
    return points;
  }
  bounds(n){
    const hub=!!n.activity,print=this.print,s=this.small;
    if(print)return hub?[s?190:307,s?118:114]:[s?169:266,s?100:91];
    if(hub)return [s?186:210,108];
    const id=(this.order.get(n.id)-1)%3;
    return s?[[133,129],[108,172],[118,134]][id]:[[167,159],[137,209],[138,152]][id];
  }
  fit(animate){
    this.details=null;
    const b=this.board,cy=b.cy,W=cy.width(),H=cy.height();
    let x1=Infinity,y1=Infinity,x2=-Infinity,y2=-Infinity;
    for(const id of this.overview){
      const n=cy.getElementById(id);if(!n.length)continue;
      const [w,h]=this.bounds(n.data()),p=n.position();
      x1=Math.min(x1,p.x-w*.55);x2=Math.max(x2,p.x+w*.55);
      y1=Math.min(y1,p.y-h*.55);y2=Math.max(y2,p.y+h*.55);
    }
    if(!Number.isFinite(x1))return;
    const top=H<560?72:Math.max(95,H*.126),bottom=H-(W<741?197:Math.max(146,H*.183));
    const z=clamp(Math.min((W-(W<640?20:W*.11))/(x2-x1),Math.max(104,bottom-top)/(y2-y1)),cy.minZoom(),1.08);
    b.move(z,{x:W*.5-(x1+x2)*.5*z,y:(top+bottom)*.5-(y1+y2)*.5*z},animate?524:0);
  }
  locate(id){
    this.picked=id;this.details=null;
  }
  focus(id,open){
    const b=this.board,cy=b.cy,n=cy.getElementById(id);
    if(!n.length)return;
    const W=cy.width(),H=cy.height(),read=open&&W>740;
    const w=read?W*.53:W*.92,top=H<570?69:Math.max(92,H*.136);
    const bottom=open&&W<=740?H*.472:H-Math.max(160,H*.198);
    const height=Math.max(138,bottom-top),ox=W*.04,mid=(top+bottom)*.5;
    const links=(this.near.get(id)||[]).slice(0,open&&W<=740?2:4);
    const pin=n.position(),p=this.print;
    const left=!!n.data('activity')===(p||this.small);
    const [mainWidth]=this.bounds(n.data());
    const others=links.map(x=>this.byId.get(x.id));
    const weights=others.map(x=>this.bounds(x)[1]+(p?25:34));
    const sum=weights.reduce((a,x)=>a+x,0),stack=W<=740&&open;
    const maxW=Math.max(0,...others.map(x=>this.bounds(x)[0]));
    const z=stack?Math.min(.83,w/(maxW*2+45),height/(this.bounds(n.data())[1]+Math.max(...weights,0)+22)):
      Math.min(1.02,w/Math.max(1,mainWidth+maxW+110),height/Math.max(1,sum));
    const scale=clamp(z,.29,1.08);
    const x=!others.length||stack?ox+w*.5:ox+w*(left?.283:.75),y=stack&&others.length?top+height*.276:mid;
    const map=new Map([[id,{x:pin.x,y:pin.y}]]);
    let run=mid-sum*.5*scale;
    for(let i=0;i<others.length;i++){
      const item=others[i],d=weights[i]*scale;
      const cx=stack?W*(others.length>1?i?.744:.256:.5):ox+w*(left?.773:.213);
      const cy=stack?top+height*.76:run+d*.5;
      map.set(item.id,{x:pin.x+(cx-x)/scale,y:pin.y+(cy-y)/scale});run+=d;
    }
    this.details={id,map,stack};b.labelsDirty=true;
    b.move(scale,{x:x-pin.x*scale,y:y-pin.y*scale});
  }
  build(n){
    const b=this.board,x=b.at(n.data()),id=x.id,hub=!!x.activity,k=this.order.get(id);
    const make=(tag,cls,value)=>{const a=document.createElement(tag);a.className=cls;if(value!=null)a.textContent=value;return a;};
    const el=make('button','edition'+(hub?' hub':' leaf'));
    el.type='button';el.dataset.nodeId=id;el.dataset.tone=x.tone;
    const full=AtlasPrint.compact(x.title||x.name||x.relation||'Материал');
    const title=AtlasPrint.cut(hub?full:AtlasPrint.title(full),this.small?47:57);
    el.setAttribute('aria-label',full);if(title!==full)el.dataset.hint=full;
    const kind=({query:'Запрос',change:'Правка',part:'Часть',knowledge:'Заметка',hit:'Источник',archived:'Архив',gap:'Пробел',related:'Ссылка'})[x.role]||'Материал';
    const tag=String(k).padStart(2,'0');
    const label=make('span','editionName'),heading=make('strong','',title);
    if(hub&&(x.warn||x.pending||x.op==='delete')){
      const notice=make('span','editionMark');notice.innerHTML=icon(x.pending?'clock':x.stage==='protected'?'lock':x.op==='delete'?'tray':'alert');
      heading.prepend(notice);
    }
    if(this.print&&hub)label.append(make('span','editionNo',kind+' / '+tag));
    if(!hub){
      if(this.print)el.append(make('span','editionNo',tag));
      const cover=make('span','mini');AtlasPrint.plate(cover,x,(k-1)%3);el.append(cover);
      if(!this.print)el.style.setProperty('--tilt',[-7,6,3,-4][(k-1)%4]+'deg');
    }else if(!this.print)el.style.setProperty('--tilt',[-1.85,1.25,-.6,2.4,-1.3][(k-1)%5]+'deg');
    const when=x.created?new Date(x.created):null;
    const stamp=when&&Number.isFinite(+when)?when.toLocaleString('ru-RU',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}):'';
    const caption=hub?stamp:x.through>x.line?'Строки '+x.line+'–'+x.through:x.line?'Строка '+x.line:kind;
    label.append(heading);if(caption)label.append(make('small','',caption));
    el.append(label,make('span','editionPin'));
    const [width,height]=this.bounds(x);el.style.width=width+'px';el.style.height=height+'px';
    el.addEventListener('pointerenter',ev=>{if(!this.drag&&ev.pointerType!=='touch'&&b.hover!==id){b.hover=id;b.highlight();}});
    el.addEventListener('pointerleave',()=>{if(b.hover===id){b.hover=null;b.highlight();}});
    let moved=false;
    el.addEventListener('pointerdown',e=>{
      if(e.button!==0||this.details)return;
      moved=false;b.cancelMove();el.setPointerCapture(e.pointerId);
      this.drag={id,x:e.clientX,y:e.clientY,origin:{...n.position()}};
    });
    el.addEventListener('pointermove',e=>{
      const a=this.drag;if(!a||a.id!==id)return;
      const dx=e.clientX-a.x,dy=e.clientY-a.y;
      if(!moved&&Math.hypot(dx,dy)<6)return;
      moved=true;const z=b.cy.zoom();
      n.position({x:a.origin.x+dx/z,y:a.origin.y+dy/z});b.labelsDirty=true;b.drawOnce();
    });
    el.addEventListener('lostpointercapture',()=>{if(this.drag?.id===id){this.drag=null;if(moved)b.remember();}});
    el.addEventListener('click',e=>{if(!moved||!e.detail)b.choose(id);moved=false;});
    this.items.set(id,el);b.captions.append(el);return el;
  }
  project(){
    const b=this.board,cy=b.cy,z=cy.zoom(),pan=cy.pan(),W=cy.width(),H=cy.height();
    const lens=this.details?.id===b.active?this.details:null;
    const positions=this.positions=new Map(),display=lens?lens.map.keys():this.overview;
    const compact=z<.76;
    for(const id of display){
      const n=cy.getElementById(id);if(!n.length)continue;
      const a=b.at(n.data()),p=lens?lens.map.get(id):n.position(),x=pan.x+p.x*z,y=pan.y+p.y*z;
      const [w,h]=this.bounds(a),r=Math.min(z,1.48);
      if(x+w*r*.57<0||y+h*r*.59<0||x-w*r*.57>W||y-h*r*.59>H)continue;
      let el=this.items.get(id);
      const version=[a.title,a.tone,a.stage,a.line,a.through,a.name,this.order.get(id)].join('|');
      if(el&&el.signature!==version){el.remove();this.items.delete(id);el=null;}
      const show=!el||el.hidden;
      if(!el){el=this.build(n);el.signature=version;}
      el.hidden=false;
      el.style.left=x+'px';el.style.top=y+'px';el.style.scale=String(r);
      el.style.setProperty('--unit',String(clamp(1/r,.91,2.4)));
      const current=id===b.active;
      el.classList.toggle('quiet',n.hasClass('quiet'));el.classList.toggle('peek',n.hasClass('current'));
      el.classList.toggle('compact',compact);el.classList.toggle('tiny',z<.265&&!lens);
      el.setAttribute('aria-pressed',String(current));
      const side=lens?(current?lens.id===id&&!a.activity:!!this.byId.get(lens.id)?.activity):!a.activity;
      const right=(this.print||this.small)!==side;
      const edge=lens?.stack?(current?'bottom':'top'):right?'right':'left';
      el.dataset.side=edge;
      const tilt=(parseFloat(el.style.getPropertyValue('--tilt'))||0)*Math.PI/180;
      const dx=edge==='left'?-w*.5:edge==='right'?w*.5:0,dy=edge==='top'?-h*.5:edge==='bottom'?h*.5:0;
      positions.set(id,{x:x+r*(dx*Math.cos(tilt)-dy*Math.sin(tilt)),y:y+r*(dy*Math.cos(tilt)+dx*Math.sin(tilt)),edge,
        tone:a.tone==='warn'?b.amber:a.tone==='change'?b.colors.change:b.colors.spot});
      if(show&&b.motion)AtlasPrint.animate(el,[{opacity:0,translate:'-50% -40%'},{opacity:1,translate:'-50% -50%'}],{duration:343,fill:'backwards'});
    }
    for(const [id,a] of this.items)if(!positions.has(id))a.hidden=true;
    this.visible=this.links.filter(e=>positions.has(e.from)&&positions.has(e.to));
    b.labelsDirty=false;
  }
  paint(t){
    const b=this.board;if(!b.colors)return;
    if(!b.labelsDirty&&b.motion&&t-b.last<27){b.drawOnce();return;}
    if(b.labelsDirty||!this.positions)this.project();
    b.last=t;
    const ctx=b.pulse.getContext('2d'),W=b.el.clientWidth,H=b.el.clientHeight;
    ctx.clearRect(0,0,W,H);ctx.save();ctx.lineCap='round';
    const target=b.hover||b.active;let i=0,sparks=0;
    for(const e of this.visible){
      const v=this.positions.get(e.from),u=this.positions.get(e.to);
      if(!v||!u)continue;
      const focus=target===e.from||target===e.to;
      const weak=['ссылается','сходство','предложение','предыдущая версия'].includes(e.kind);
      const change=/опубликовано|редакци|предыдущая/.test(e.kind);
      const dx=u.x-v.x,dy=u.y-v.y;
      const length=Math.hypot(dx,dy),same=v.edge===u.edge;
      const bend=clamp(length*(same?.34:.44),20,134);
      const ctrl=(p,q,side)=>({x:p.x+(p.edge==='right'?bend:p.edge==='left'?-bend:0),
        y:p.y+(p.edge==='bottom'?bend:p.edge==='top'?-bend:this.print?0:(side%2?1:-1)*Math.min(43,length*.15)+(q.y-p.y)*.09)});
      const a=ctrl(v,u,i),c=ctrl(u,v,i+1);
      ctx.globalAlpha=focus?.9:target?.11:weak?.2:change?.65:.44;
      ctx.strokeStyle=change?b.colors.change:v.tone;ctx.lineWidth=focus?1.52:change?1.19:.92;
      ctx.setLineDash(weak?[2.6,5]:[]);
      ctx.beginPath();ctx.moveTo(v.x,v.y);ctx.bezierCurveTo(a.x,a.y,c.x,c.y,u.x,u.y);ctx.stroke();
      if(b.motion&&(focus||!target&&!weak)&&sparks<5){
        const k=(t/4650+.227*i)%1,l=1-k;
        const point=f=>l*l*l*v[f]+3*l*l*k*a[f]+3*l*k*k*c[f]+k*k*k*u[f];
        ctx.fillStyle=ctx.strokeStyle;ctx.globalAlpha=Math.sin(k*Math.PI)*.82;
        ctx.beginPath();ctx.arc(point('x'),point('y'),1.88,0,Math.PI*2);ctx.fill();sparks++;
      }
      i++;
    }
    ctx.restore();if(sparks)b.drawOnce();
  }
}
window.AtlasBoard=AtlasBoard;
