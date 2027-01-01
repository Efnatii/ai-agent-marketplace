'use strict';
// Один экземпляр Cytoscape на открытое полотно. Идентификаторы узлов стабильны между публикациями.
class AtlasBoard{
  constructor(view,model,select){
    this.view=view;this.select=select;this.model=model;
    this.el=view.querySelector('.viewport');
    this.motion=!matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.pulse=view.querySelector('.pulse');this.dust=view.querySelector('.dust');
    this.percentage=view.querySelector('[data-key="zoomReset"]');
    this.storageRoot='atlas-board-v4-'+model.project.id;
    this.styleName=this.currentStyle();
    this.storage=this.storageKey();
    this.edition=new AtlasEdition(this);
    this.readings=new Map();this.lastRead=new Map();
    this.captions=view.querySelector('.captions');this.captions.replaceChildren();
    this.labels=new Map();this.born=new Map();this.labelsDirty=true;
    this.grain=Array.from({length:2200},(_,i)=>(i*179424673%104729)/104729);
    this.onVisible=()=>{if(document.hidden)this.releaseHover();else{this.labelsDirty=true;this.drawOnce();}};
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
    this.pointAt=(id,event)=>{
      if(!event||event.buttons||event.pointerType==='touch'||event.sourceCapabilities?.firesTouchEvents||
        this.nextZoom!=null||event.type==='touchmove'||this.hover===id)return;
      this.hover=id;this.arrived=performance.now();this.highlight();
    };
    this.releaseHover=()=>{
      if(this.hover==null)return;
      this.hover=null;this.el.style.cursor='grab';this.highlight();
    };
    this.el.addEventListener('wheel',this.onWheel,{passive:false});
    this.el.addEventListener('pointerdown',this.cancelMove=()=>{cancelAnimationFrame(this.camera);this.nextZoom=null;this.releaseHover();});
    for(const el of [this.el,this.captions]){
      el.addEventListener('pointerleave',this.releaseHover);
      el.addEventListener('pointercancel',this.releaseHover);
    }
    window.addEventListener('blur',this.releaseHover);
    this.captions.addEventListener('wheel',this.onWheel,{passive:false});
    this.cy.on('tap','node',e=>{this.choose(e.target.id());});
    this.cy.on('tap',e=>{if(e.target===this.cy)this.clear();});
    this.cy.on('mousemove','node',e=>{this.pointAt(e.target.id(),e.originalEvent);if(this.hover)this.el.style.cursor='pointer';});
    this.cy.on('mouseout','node',e=>{if(this.hover===e.target.id())this.releaseHover();});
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
  storageKey(){return this.storageRoot+(this.styleName==='sky'?'':'-pairs2-'+this.styleName)+(this.el.clientWidth<640?'-portrait':'');}
  // На каждом полотне своя камера и раскладка. Выборка, связи и выделение едины.
  restyle(){
    const cy=this.cy;
    if(!cy||cy.destroyed())return;
    const next=this.currentStyle(),changed=this.styleName!==next;
    const c=this.theme();this.colors=c;
    if(changed){
      this.releaseFocus();
      this.hover=null;this.styleName=next;this.captionReset();
      cancelAnimationFrame(this.camera);this.nextZoom=null;
      this.resize();
    }
    const edge=c.sky?'#95b8fa':c.print?'#8a6e57':'#708bb9';
    cy.style([
      {selector:'node',style:{'label':'','width':24,'height':24,'background-opacity':0,'border-width':0,'overlay-opacity':0,'z-index':6,'events':c.sky?'yes':'no'}},
      {selector:'edge',style:{'curve-style':'unbundled-bezier','control-point-distances':'data(bend)','control-point-weights':[.52],
        'line-color':edge,'opacity':.44,'line-cap':'round','width':1,'overlay-opacity':0,'events':'no'}},
      {selector:'edge[kind="ответ"]',style:{'line-color':c.sky?'#cddcff':edge,'opacity':.93}},
      {selector:'edge[kind="раздел"]',style:{'opacity':.69}},
      {selector:'edge[kind="сходство"],edge[kind="ссылается"],edge[kind="предложение"]',style:{'line-style':'dashed','line-dash-pattern':[3,5],'opacity':.31}},
      {selector:'edge[kind="продолжение"],edge[kind="редакция"]',style:{'opacity':.75}},
      {selector:'edge[kind="опубликовано"],edge[kind="ссылка из текущей редакции"]',style:{'line-color':c.change,'opacity':.73}},
      {selector:'edge.secondary',style:{'opacity':.19}},
      {selector:'edge.remote',style:{'opacity':.064}},
      {selector:'edge.quiet',style:{'opacity':.045}},
      {selector:'edge.obscure',style:{opacity:0}},
      {selector:'edge.path',style:{'opacity':.92}},
      {selector:'edge.path.obscure',style:{'opacity':.32}},
      {selector:'node.asleep',style:{events:'no'}},
      {selector:'node.asleep.path',style:{events:'yes'}},
      {selector:'.unrelated',style:{'visibility':'hidden','events':'no'}}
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
    const parents=new Map(model.nodes.filter(n=>n.role==='answer').map(n=>[n.id,'a'+(n.root||n.request)]));
    for(const e of model.edges){
      if(!clusters.has(e.from))continue;
      if(clusters.has(e.to))clusters.get(e.to).parents.add(e.from);
      else{
        const others=owners.get(e.to)||[];
        for(const owner of others.slice(-3))clusters.get(e.from).parents.add(owner);
        others.push(e.from);owners.set(e.to,others);
      }
    }
    const sourceGroups=new Map();
    for(const e of model.edges){
      if(e.kind==='материал'&&!sourceGroups.has(e.to))sourceGroups.set(e.to,e.from);
      if(e.kind==='продолжение'&&clusters.has(e.to)&&parents.has(e.from)){
        clusters.get(e.to).parents.add(parents.get(e.from));continue;
      }
      if(!['совпадение','часть','материал','раздел','интернет','сходство','основания'].includes(e.kind))continue;
      const owner=parents.get(e.from)||'a'+(e.from.match(/^a([0-9a-f]{32})/)?.[1]||'');
      if(!clusters.has(owner))continue;
      const others=owners.get(e.to)||[];
      for(const parent of others.slice(-3))if(parent!==owner)clusters.get(owner).parents.add(parent);
      if(!others.includes(owner))others.push(owner);
      owners.set(e.to,others);
    }
    for(const n of model.nodes){
      if(n.activity)continue;
      const id='a'+(n.root||n.request||n.change||'');
      const key=owners.get(n.id)?.[0]||(clusters.has(id)?id:hubs[0]?.id);
      clusters.get(key)?.children.push(n);
    }
    const ratio=small?clamp(.8*cy.width()/Math.max(260,cy.height()-260),.46,.83):clamp(cy.width()/Math.max(300,cy.height()-250),1.38,2.4);
    for(const [id,g] of clusters){
      const size=g.children.length;
      const catalog=g.children.some(n=>n.role==='section');
      const passes=g.children.filter(n=>n.role==='answer').sort((a,b)=>a.pass-b.pass);
      const multiple=passes.length>1;
      const radius=size?Math.min(1900,(catalog?188:133)+Math.sqrt(size)*(catalog?61:48)):110;
      const span=Math.max(size<2?168:radius*.89+52,multiple?356+Math.min(passes.length,9)*39:0);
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
      group.sort((a,b)=>{const weight=n=>n.role==='answer'?-3:n.role==='section'?-2:n.role==='part'?0:n.role==='hit'||n.role==='knowledge'?1:2;return weight(a)-weight(b);});
      const indexing=new Map(),sections=group.filter(n=>n.role==='section');
      const branches=Math.ceil(passes.length/8),reach=204+(branches-1)*139;
      const point=(u,v)=>({x:pos.x+(small?v:u),y:pos.y+(small?u:v)});
      const centre=multiple?point(reach+(catalog?340:222),0):{x:pos.x+(small?32:180),y:pos.y+(small?132:0)};
      for(let k=0;k<sections.length;k++)indexing.set(sections[k].id,{angle:phase+k*2*Math.PI/sections.length,num:0});
      const count=group.length;
      for(let i=0;i<count;i++){
        const n=group[i];
        let q=multiple&&this.redistribute.has(id)?null:fixed(n.id);
        if(!q&&n.role==='answer'){
          const p=passes.indexOf(n),row=Math.floor(p/8),num=Math.min(8,passes.length-row*8),col=p%8;
          const dist=col-(num-1)/2;
          q=multiple?point(207+row*139-Math.abs(dist)*14,dist*(small?127:114)):
            catalog?centre:{x:pos.x+(small?29:172),y:pos.y+(small?143:-57+number(id)*108)};
        }
        if(!q&&multiple&&n.basis)q=point(reach+174,0);
        if(!q&&multiple&&!catalog){
          const j=i-passes.length,angle=j*2.39996-.42,dist=136+Math.sqrt(j+.4)*63;
          q=point(reach+241+Math.cos(angle)*dist*.69,Math.sin(angle)*dist*.89);
        }
        if(!q&&indexing.has(n.id)){
          const {angle}=indexing.get(n.id),d=226;
          q={x:centre.x+d*Math.cos(angle)*(small?.82:1.26),y:centre.y+d*Math.sin(angle)*(small?1.18:.91)};
        }
        const family=sourceGroups.get(n.id);
        if(!q&&family&&indexing.has(family)){
          const familyIndex=indexing.get(family),j=familyIndex.num++,a=familyIndex.angle;
          const p=Math.floor((Math.sqrt(4*j+9)-3)/2);
          const width=2*p+4,step=j-p*(p+3),d=332+p*74;
          const angle=a+((step+.5)/width-.5)*(Math.PI*1.77/Math.max(3,sections.length));
          q={x:centre.x+Math.cos(angle)*d*(small?.82:1.26),y:centre.y+Math.sin(angle)*d*(small?1.18:.91)};
        }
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
    this.releaseFocus();
    this.redistribute=new Set(model.nodes.filter(n=>n.activity&&n.passCount>1&&
      n.passCount!==(this.cy.getElementById(n.id).data('passCount')||this.saved.passes?.[n.id])).map(n=>n.id));
    this.model=model;
    const cy=this.cy,positions=this.arrange(model);
    const elements=[],nodeIds=new Set(),edgeIds=new Set();
    for(const n of model.nodes){
      const pos=positions.get(n.id);if(!pos)continue;
      nodeIds.add(n.id);
      const context=n.activity||n.request||n.change||'';
      const warn=['protected','conflict','invalid','error','interrupted'].includes(n.stage);
      const pending=(n.activity||n.role==='answer')&&n.done===false;
      const tone=warn||n.stage==='review'||n.role==='archived'||n.op==='delete'||n.role==='gap'?'warn':pending?'pending':
        ['change','knowledge','edition'].includes(n.role)?'change':'query';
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
        else{old.data(el.data);if(el.position&&(this.reflow||this.styleName!=='sky'||this.redistribute.size))old.position(el.position);}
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
      else this.focus(n,true);
    }
  }
  level(force=false){
    const cy=this.cy;
    if(!cy||cy.destroyed())return;
    const z=cy.zoom(),sky=this.styleName==='sky',print=this.styleName==='print';
    const v=sky?(z<.32?0:z<.62?1:z<1.46?2:3):print?(z<.47?0:z<.85?1:z<1.52?2:3):(z<.48?0:z<.88?1:z<1.48?2:3);
    const levels=sky?['Обзор','Разделы','Связи','Выдержки']:print?
      ['Оглавление','Развороты','Сноски','Чтение']:['Папки','Стопки','Карточки','Фрагменты'];
    this.percentage.textContent=Math.round(z*100)+'%';
    this.percentage.dataset.hint=levels[v]+' · Вернуть 100%';
    this.percentage.setAttribute('aria-label',levels[v]+' · '+this.percentage.textContent+' · Вернуть 100%');
    this.el.dataset.level=String(v);this.captions.dataset.level=String(v);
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
      cy.nodes('[role="answer"]').style({width:27/unit,height:27/unit});
      cy.edges().style('width',(.7+Math.min(1,z)*.27)/unit);
      cy.edges('[kind="ответ"]').style('width',1.45/unit);
      if(full)for(const n of cy.nodes()){
        const sleepy=v<2&&n.incomers('edge[kind="материал"]').length>0;
        n.toggleClass('asleep',sleepy);
      }
      if(full)for(const e of cy.edges()){
        const a=e.source().position(),b=e.target().position(),kind=e.data('kind');
        const weak=['ссылается','сходство','предложение'].includes(kind);
        const essential=['ответ','раздел','продолжение','редакция','опубликовано','ссылка из текущей редакции','переданное вложение'].includes(kind);
        const span=Math.hypot(a.x-b.x,a.y-b.y);
        e.toggleClass('obscure',kind==='материал'&&v<2||weak&&v<2||kind==='ссылается'&&span>495&&v<3);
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
      const x=this.at(n.data()),hub=!!x.activity||x.role==='answer',near=['section','hit','tag','edition','knowledge','archived'].includes(x.role);
      if(n.hasClass('asleep')&&!n.hasClass('path'))continue;
      if(n.hasClass('unrelated'))continue;
      if(!this.pocket&&x.role==='answer'&&v<2&&!(x.passCount>1)&&!x.catalogue&&this.hover!==x.id)continue;
      if(!hub&&!(v>=2||v===1&&near||x.id===this.hover||x.id===this.active))continue;
      if(!hub&&x.change&&nodes.getElementById('a'+x.change)?.data('title')===x.title&&v<3)continue;
      keep.add(x.id);
      const text=String(x.title||'').trim();
      const cut=s=>s.length>70?s.slice(0,66).replace(/\s+\S*$/,'')+'…':s;
      const date=x.when?new Date(x.when):null;
      const when=date&&!isNaN(date)?date.toLocaleDateString('ru-RU',{day:'numeric',month:'short',year:'numeric'}):'';
      const meta=v===3?(x.excerpt&&x.excerpt!==text?this.excerpt(x.excerpt):when):'';
      let b=this.labels.get(x.id);
      if(!b){
        b=document.createElement('button');b.type='button';b.className='caption';b.dataset.nodeId=x.id;
        b.addEventListener('click',()=>this.choose(x.id));
        b.addEventListener('pointermove',e=>this.pointAt(x.id,e));
        b.addEventListener('pointerleave',()=>{if(this.hover===x.id)this.releaseHover();});
        b.addEventListener('pointerdown',this.releaseHover);
        this.labels.set(x.id,b);this.captions.append(b);
      }
      b.dataset.role=x.role;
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
      if(w>740)occupied.push([Math.min(w*.544,r.x-38),0,w,h]);
    }
    const controls=this.view.querySelector('.mapbar').getBoundingClientRect();
    if(controls.width)occupied.push([controls.left-7,controls.top-10,controls.right+7,controls.bottom+12]);
    const nodes=cy.nodes();
    const compare=(a,b)=>a[2]-b[2];
    for(const n of nodes){
      const {x,y}=n.renderedPosition();
      const id=n.id(),hub=n.hasClass('hub')||n.data('role')==='answer',b=this.labels.get(id);
      if(n.hasClass('unrelated')||n.hasClass('asleep')&&!n.hasClass('path')){if(b)b.style.visibility='hidden';continue;}
      if(x<0||x>w||y<0||y>h){if(b)b.style.visibility='hidden';continue;}
      const r=hub?13:5;
      if(hub||this.scaleLevel||!small)occupied.push([x-r,y-r,x+r,y+r]);
      else faint.push([id,x,y]);
      if(!b)continue;
      const active=this.active===id;
      if(active&&hasPanel&&n.data('role')!=='answer'){b.style.visibility='hidden';continue;}
      const priority=this.hover===id?-5:active?-3:n.hasClass('path')?-1:hub?0:n.data('role')==='section'?1:n.data('role')==='hit'?2:3;
      entries.push([b,n,priority,x,y]);
    }
    entries.sort(compare);
    for(const entry of entries){
      const b=entry[0];entry.push(b.offsetWidth,b.offsetHeight);
    }
    const pad=small?9:24,drawn=new Set();
    let used=0;
    for(const [b,n,priority,x,y,bw,bh] of entries){
      const away=n.hasClass('quiet'),hub=n.hasClass('hub')||n.data('role')==='answer',r=hub?23:12;
      const key=b.getAttribute('aria-label')?.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
      if(this.scaleLevel<2&&key&&drawn.has(key)&&priority>=0&&n.data('role')!=='answer'){b.style.visibility='hidden';continue;}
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
          if(m.hasClass('unrelated'))continue;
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
    this.cy.nodes().forEach(x=>{positions[x.id()]={...(this.pocket?.get(x.id())||x.position())};});
    const view=this.active&&this.lastOverview||{pan:this.cy.pan(),zoom:this.cy.zoom()};
    const passes=Object.fromEntries(this.model.nodes.filter(n=>n.activity&&n.passCount>1).map(n=>[n.id,n.passCount]));
    this.saved={positions,passes,pan:{...view.pan},zoom:view.zoom};
    try{localStorage.setItem(this.storage,JSON.stringify(this.saved))}catch{}
  }
  highlight(){
    const cy=this.cy,x=cy.getElementById(this.hover||this.active||'none');
    cy.batch(()=>{
      cy.elements().removeClass('quiet path current');
      if(!x.length)return;
      let path=x.closedNeighborhood();
      if(x.data('role')==='query')for(const a of x.outgoers('node[role="answer"]'))path=path.union(a.closedNeighborhood());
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
    this.releaseFocus();this.edition.details=null;
    this.active=null;this.hover=null;this.highlight();this.select(null);
    if(this.lastOverview){
      const view=this.lastOverview;
      this.lastOverview=null;
      this.move(view.zoom,view.pan);
    }
    this.labelsDirty=true;
  }
  // У общих источников свои выдержки и выбранные строки для каждого запроса.
  excerpt(s){return AtlasPrint.compact(s).replace(/!?\[([^\]\n]+)\]\((?:sha256:[a-f0-9]{64}|atlas:(?:file|query)\/[a-f0-9]+)\)/ig,'«$1»').replace(/\[\[(.*?)\]\]/g,'$1').replace(/^#+\s*/,'');}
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
      const current=this.active&&cy.getElementById(this.active),parent=current&&(current.data('activity')||current.data('request'));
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
  releaseFocus(){
    const base=this.pocket;if(!base)return;
    const cy=this.cy;
    cy.batch(()=>{
      for(const [id,p] of base){
        const n=cy.getElementById(id);
        if(n.length)n.position(p);
      }
      cy.elements().removeClass('unrelated');
    });
    this.pocket=null;this.labelsDirty=true;
  }
  focus(n,open){
    if(this.styleName!=='sky')return this.edition.focus(n.id(),open);
    const cy=this.cy,rect=this.el.getBoundingClientRect();
    this.releaseFocus();
    const pin={...n.position()},tiny=rect.width<=740;
    const area=open&&!tiny?rect.width*.557:rect.width;
    const top=(this.view.querySelector('.head')?.getBoundingClientRect().bottom||68)+23;
    const stop=this.view.querySelector('.compose').getBoundingClientRect().top-28;
    const bottom=tiny&&open?Math.min(rect.height*.455,stop):stop;
    const span=Math.max(138,bottom-top);
    const center={x:area*.526,y:(top+bottom)*.5};
    const role=n.data('role'),g=new Set([n.id()]),corridor=new Map();
    const put=(peer,dx,dy)=>{
      if(!peer.length||corridor.has(peer.id()))return;
      g.add(peer.id());corridor.set(peer.id(),{x:pin.x+dx,y:pin.y+dy});
    };
    put(n,0,0);
    const leaves=new Map();
    for(const e of n.connectedEdges()){
      const other=e.source().same(n)?e.target():e.source();
      if(other.same(n))continue;
      if(role==='answer'&&other.data('role')==='query')put(other,-area*.323,span*.07);
      else if(role==='section'&&other.data('role')==='answer'&&other.data('passCount')<=1)put(other,-area*.29,span*.06);
      else leaves.set(other.id(),other);
    }
    const items=[...leaves.values()];
    const count=items.length;
    const wide=role==='answer'||role==='section';
    const makeRing=(start,limit,rx,ry,angle)=>{
      const count=limit-start;
      for(let j=start;j<limit;j++){
        const a=angle+(j-start)*(2*Math.PI/count);
        put(items[j],Math.cos(a)*rx,Math.sin(a)*ry);
      }
    };
    if(count<=4&&wide){
      for(const [j,item] of items.entries()){
        const delta=count<2?0:(j/(count-1)-.5);
        put(item,area*(.316-.18*Math.abs(delta)),span*(delta*.76-.032));
      }
    }else if(count<=11){
      for(let j=0;j<count;j++){
        const a=(wide?-Math.PI:-Math.PI*.79)+2*Math.PI*(j+(wide?1:0))/(count+(wide?1:0));
        put(items[j],area*(.332+.018*(j%2))*Math.cos(a),span*(.37+.016*(j%2))*Math.sin(a));
      }
    }else{
      let i=0,ring=0;
      const total=Math.ceil((Math.sqrt(100+80*count)-10)/20);
      while(i<count){
        ring++;
        const end=Math.min(count,i+ring*10);
        makeRing(i,end,(.14+.26*ring/total)*area,(.155+.252*ring/total)*span,ring*.21);
        i=end;
      }
    }
    // Линза временная. В журнал и в сохранённую раскладку отдельная камера не записывается.
    this.pocket=new Map();
    cy.batch(()=>{
      for(const [id,p] of corridor){
        const it=cy.getElementById(id);this.pocket.set(id,{...it.position()});it.position(p);
      }
      for(const node of cy.nodes())node.toggleClass('unrelated',!g.has(node.id()));
      for(const e of cy.edges())e.toggleClass('unrelated',!e.source().same(n)&&!e.target().same(n));
    });
    this.level(true);
    this.move(1,{x:center.x-pin.x,y:center.y-pin.y});
    if(this.motion)AtlasPrint.animate(this.captions,[{opacity:.01},{opacity:1}],{duration:380,easing:'ease-out'});
  }
  zoom(z,point){
    const cy=this.cy;
    const sky=this.styleName==='sky',w=cy.width(),full=w>=935&&!this.edition.details;
    const bound=clamp((w-(this.styleName==='print'?208:136))/(this.styleName==='print'?572:535),1.65,2.7);
    z=clamp(z,cy.minZoom(),sky?cy.maxZoom():full?bound:2.3);
    this.releaseHover();
    const p=point||{x:cy.width()*.5,y:cy.height()*.46},prev=cy.pan(),scale=z/cy.zoom();
    if(!sky)return this.edition.zoom(z,p,!!point);
    this.move(z,{x:p.x-(p.x-prev.x)*scale,y:p.y-(p.y-prev.y)*scale},185);
  }
  move(zoom,pan,ms=485){
    const cy=this.cy;
    this.releaseHover();cancelAnimationFrame(this.camera);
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
    if(changed)this.releaseFocus();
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
    const map=this.el.closest('.atlasMap'),form=this.view.querySelector('.compose').getBoundingClientRect();
    const nav=this.view.querySelector('.head').getBoundingClientRect();
    map.style.setProperty('--nav-edge',Math.ceil(nav.bottom)+'px');
    map.style.setProperty('--form-edge',Math.max(45,this.el.clientHeight-form.top)+'px');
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
    // Один короткий отклик непосредственно под указателем.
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
    const active=cy.getElementById(this.hover||this.active||'none');
    const focused=!!active.length;
    const visible=cy.nodes().filter(n=>{if(n.hasClass('unrelated')||n.hasClass('asleep')&&!n.hasClass('path'))return false;const p=n.renderedPosition();return p.x>-130&&p.y>-130&&p.x<w+130&&p.y<h+130;});
    const tone=n=>n.data('tone')==='warn'?this.amber:n.data('tone')==='change'?c.change:n.data('role')==='answer'?'#d9c6ff':c.spot;
    // Закреплённый выбор управляет связями. Частицы видны только при наведении.
    if(c.sky&&this.hover&&focused&&active.id()===this.hover&&this.nextZoom==null&&!active.hasClass('unrelated')){
      const {x,y}=active.renderedPosition();
      const reveal=this.motion?1-(1-clamp((t-this.arrived)/255,0,1))**3:1;
      const size=clamp(Math.min(w,h)*.134*Math.sqrt(z),39,Math.min(140,Math.min(w,h)*.19));
      this.haze(ctx,x,y,size*(.82+.18*reveal),clock,2,tone(active),.78*reveal,w<800?2.3:3.65);
    }
    let i=0;
    for(const e of (focused?cy.edges('.path'):cy.edges().slice(0,65))){
      if(e.hasClass('unrelated')||i++>58||e.hasClass('quiet')||!focused&&(e.hasClass('remote')||e.hasClass('obscure')))continue;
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
      const answer=n.data('role')==='answer',hub=n.hasClass('hub')||answer,mark=n.hasClass('current'),near=['hit','knowledge','section'].includes(n.data('role'));
      const born=this.born.get(n.id());
      let intro=born?Math.min(1,(t-born)/850):1;
      if(intro<=0)continue;
      if(intro>=1)this.born.delete(n.id());
      const amount=(this.underText?.has(n.id())?.1:n.hasClass('quiet')?.29:1)*intro;
      const col=tone(n),radius=(mark?9:hub?clamp(5+z*1.29,5.1,9):near?clamp(2+z*1.7,2.4,5):clamp(1.48+z,1.5,3.8))*intro;
      const wave=clock*.98+(idx++)*1.71;
      ctx.save();ctx.translate(x,y);
      // Непрозрачная подложка гасит проходящие под знаком рёбра и движущиеся точки.
      ctx.globalAlpha=1;ctx.beginPath();ctx.arc(0,0,radius+(hub||mark?6.6:1),0,2*Math.PI);
      ctx.fillStyle='#111728';ctx.fill();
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
      if(answer){
        ctx.arc(0,0,radius*1.19,0,Math.PI*2);
      }else if(hub&&n.data('role')==='change'){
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
      ctx.fill();
      if(answer&&amount>.58){
        ctx.fillStyle='#3c315d';
        ctx.fillRect(-radius*.53,-radius*.34,radius*1.06,1.4);
        ctx.fillRect(-radius*.53,radius*.14,radius*.71,1.4);
      }
      ctx.restore();
    }
    ctx.globalAlpha=1;
    if(this.motion)this.drawOnce();
  }
  destroy(){
    this.remember();clearTimeout(this.saveTimer);cancelAnimationFrame(this.frame);this.ro.disconnect();
    this.el.removeEventListener('wheel',this.onWheel);
    this.el.removeEventListener('pointerdown',this.cancelMove);
    this.captions.removeEventListener('wheel',this.onWheel);
    for(const el of [this.el,this.captions]){
      el.removeEventListener('pointerleave',this.releaseHover);
      el.removeEventListener('pointercancel',this.releaseHover);
    }
    window.removeEventListener('blur',this.releaseHover);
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
    this.notes=new Map();this.owner=new Map();
  }
  arrange(model){
    const b=this.board,cy=b.cy,print=b.styleName==='print',small=cy.width()<640;
    const points=new Map(),fixed=b.saved.positions||{};
    const chronological=model.nodes.filter(x=>x.activity);
    const sequence=new Map(chronological.map((x,i)=>[x.id,i+1]));
    // В оглавлении две редакции идут рядом. Номера — по времени подачи.
    const successor=new Map(),seen=new Set(),entries=[];
    for(const e of model.edges)if(['редакция','продолжение'].includes(e.kind)&&sequence.has(e.to)&&sequence.has(e.from)){
      if(!successor.has(e.from))successor.set(e.from,[]);
      successor.get(e.from).push(e.to);
    }
    this.model=model;this.byId=new Map(model.nodes.map(x=>[x.id,x]));
    this.print=print;this.small=small;
    for(const n of chronological){
      const chain=[n.id];
      while(chain.length){
        const id=chain.pop();if(seen.has(id))continue;
        entries.push(this.byId.get(id));seen.add(id);
        for(const key of successor.get(id)||[])chain.push(key);
      }
    }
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
    const rank=x=>({'ответ':-2,'раздел':-1,'опубликовано':0,'материал':0,'ссылка из текущей редакции':1,'переданное вложение':1,
      'на проверке':0,'снято с публикации':0,'совпадение':2,'часть':2,'интернет':2,'вложение':2,'редакция':3,'продолжение':3,'предыдущая версия':4,'предложение':5,'ссылается':6})[x.kind]??8;
    for(const list of near.values())list.sort((l,r)=>rank(l)-rank(r));
    const stored=n=>{
      const live=cy.getElementById(n.id),p=(!b.reflow&&live.length)?live.position():fixed[n.id];
      if(b.redistribute.has(n.activity?n.id:'a'+(n.root||n.request)))return null;
      return p&&Number.isFinite(p.x)&&Number.isFinite(p.y)?{x:p.x,y:p.y}:null;
    };
    const put=(n,x,y)=>points.set(n.id,stored(n)||{x,y});
    const count=entries.length;
    const spans=entries.map(x=>Math.max(1,x.passCount||0)),units=spans.reduce((s,n)=>s+n,0);
    const columns=small?1:Math.max(1,Math.ceil(Math.sqrt(units/4.6)-.05));
    const rows=Math.max(1,...spans,Math.ceil(units/columns));
    const strideX=small?464:print?806:767,step=this.step=small?178:print?158:196;
    const used=new Set();
    for(const entry of entries){
      const p=stored(entry);
      if(!p)continue;
      const col=Math.round((p.x-(small||print?0:405))/strideX),s=Math.max(1,entry.passCount||1),at=Math.round(p.y/step-(s-1)/2);
      for(let j=0;j<s;j++)used.add(col+'/'+(at+j));
    }
    let free=0;
    let rankId=0;
    this.notes=new Map();this.owner=new Map();
    // Единицей чтения служит пара. У каждой записи есть собственная помета на полях или стопка.
    for(const [i,n] of entries.entries()){
      const kept=stored(n);
      const span=spans[i],middle=(span-1)/2;
      if(!kept)while(free%rows+span>rows||Array.from({length:span},(_,j)=>j).some(j=>used.has(Math.floor(free/rows)+'/'+(free%rows+j))))free++;
      const batch=kept?Math.max(0,Math.round(kept.y/step-middle)):free%rows,col=kept?Math.round((kept.x-(small||print?0:405))/strideX):Math.floor(free/rows);
      if(!kept){for(let j=0;j<span;j++)used.add(col+'/'+(batch+j));free+=span;}
      const right=print||small;
      const tx=small?0:print?0:405+[7,-28,26,-12,11][batch%5];
      const ty=right?0:[-6,4,0,-9,8][batch%5];
      const ox=kept?kept.x-tx:col*strideX,oy=kept?kept.y-ty:(batch+middle)*step;
      overview.add(n.id);order.set(n.id,sequence.get(n.id));put(n,ox+tx,oy+ty);
      const direct=(near.get(n.id)||[]).filter(e=>!this.byId.get(e.id).activity&&rank(e)<7);
      if(n.passCount>1){
        const variants=direct.filter(e=>e.kind==='ответ').map(e=>this.byId.get(e.id)).sort((a,b)=>a.pass-b.pass);
        for(const [j,note] of variants.entries()){
          const px=small?228:print?405:[-19,37,5,32,-12][(batch+j)%5];
          const py=right?0:[6,-10,8,-2,7][(batch+j)%5];
          overview.add(note.id);order.set(note.id,sequence.get(n.id));
          put(note,ox+px,oy+py+(j-middle)*step);
          this.owner.set(note.id,n.id);
        }
        continue;
      }
      const first=direct.find(e=>!overview.has(e.id)&&['ответ','на проверке','опубликовано','предыдущая версия','снято с публикации'].includes(e.kind))||
        direct.find(e=>!overview.has(e.id));
      if(!first)continue;
      const note=this.byId.get(first.id);
      const px=small?228:print?405:[-19,53,5,74,-12][batch%5];
      const py=right?0:[6,-12,8,-2,7][batch%5];
      overview.add(note.id);order.set(note.id,sequence.get(n.id));rankId=Math.max(sequence.get(n.id),rankId);
      put(note,ox+px,oy+py);
      this.owner.set(note.id,n.id);
    }
    // Связанные материалы разворачиваются между строками по мере приближения.
    // Общий источник остаётся тем же узлом и сохраняет все связи с другими ответами.
    const extra=new Set(overview);
    for(const [id,owner] of this.owner){
      const list=[];
      for(const link of near.get(id)||[]){
        const node=this.byId.get(link.id);
        if(extra.has(link.id)||node.activity||node.role==='answer')continue;
        list.push(link.id);
        if(list.length===8)break;
      }
      this.notes.set(id,list);
    }
    let rest=0;rankId=Math.max(rankId,count);
    const floor=rows*step+180;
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
    const hub=!!n.activity,print=this.print,s=this.small,answer=n.role==='answer';
    if(print)return hub?[s?190:309,s?118:125]:[s?173:283,s?105:117];
    if(hub)return [s?186:240,s?111:114];
    if(answer)return [s?155:229,s?118:130];
    return s?[135,131]:[178,138];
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
    const top=H<560?78:Math.max(108,H*.142),bottom=Math.min(H-(W<741?197:Math.max(167,H*.198)),b.view.querySelector('.compose').getBoundingClientRect().top-25);
    const z=clamp(Math.min((W-(W<640?20:W*.11))/(x2-x1),Math.max(104,bottom-top)/(y2-y1)),cy.minZoom(),1.08);
    b.move(z,{x:W*.5-(x1+x2)*.5*z,y:(top+bottom)*.5-(y1+y2)*.5*z},animate?524:0);
  }
  zoom(z,point,pointer){
    const b=this.board,cy=b.cy,prev=cy.pan(),scale=z/cy.zoom();
    const width=cy.width(),height=cy.height();
    const read=this.details;
    if(read&&z<Math.min(read.start*.61,.52)&&scale<1&&b.lastOverview){
      b.clear();return;
    }
    let px=point.x,py=point.y;
    const right=read&&width>740?width*.59:width;
    const bottom=read&&width<=740?height*.47:Math.min(height-132,b.view.querySelector('.compose').getBoundingClientRect().top-15);
    const top=height<590?78:97;
    if(!pointer&&read){px=right*.5;py=(top+bottom)*.5;}
    let near=null,best=Infinity;
    for(const [id,p] of this.positions||[]){
      if(p.insert)continue;
      if(p.cx<0||p.cy<top-p.h*.2||p.cx>right||p.cy>bottom+p.h*.2)continue;
      const dist=Math.hypot(Math.max(0,Math.abs(p.cx-px)-p.w*.5),Math.max(0,Math.abs(p.cy-py)-p.h*.5));
      if(dist<best){near={id,...p};best=dist;}
    }
    // Над карточкой сохраняется точка чтения. В межстрочном поле подтягивается ближайшая пара.
    let x=px-(px-prev.x)*scale,y=py-(py-prev.y)*scale;
    if(near&&scale>1){
      const offset=Math.min(1,(scale-1)*1.82);
      const shifted=(u,c,floor,ceiling,r)=>{
        const next=u+(c-u)*scale;
        const delta=best<3?0:(c-next)*offset;
        const pad=Math.min((ceiling-floor)*.46,Math.max(20,r*.57));
        return clamp(next+delta,floor+pad,ceiling-pad)-next;
      };
      x+=shifted(px,near.cx,0,right,near.w);
      y+=shifted(py,near.cy,top,bottom,near.h);
      if(!read&&z>1.22&&width>=924){
        const partner=this.owner.get(near.id)||[...this.owner].find(([,hub])=>hub===near.id)?.[0];
        const other=partner&&cy.getElementById(partner).position();
        if(other){
          const source=cy.getElementById(near.id).position();
          const dx=Math.abs(other.x-source.x),dy=Math.abs(other.y-source.y);
          // Переход к развороту. При ручной разнесённости карточек сохраняем локальную точку.
          if(dx<530&&dy<125){
            const weight=clamp((z-1.22)/.5,0,1);
            const mx=width*.5-(source.x+other.x)*.5*z;
            const my=top+(bottom-top)*(this.print?.37:.35)-(source.y+other.y)*.5*z;
            x+=(mx-x)*weight;y+=(my-y)*weight;
          }
        }
      }
    }
    b.move(z,{x,y},this.print?240:216);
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
    const links=(this.near.get(id)||[]).slice(0,open&&W<=740?2:this.print?5:4);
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
    this.details={id,map,stack,start:scale};b.labelsDirty=true;
    b.move(scale,{x:x-pin.x*scale,y:y-pin.y*scale});
  }
  build(n){
    const b=this.board,x=b.at(n.data()),id=x.id,hub=!!x.activity,k=this.order.get(id);
    const make=(tag,cls,value)=>{const a=document.createElement(tag);a.className=cls;if(value!=null)a.textContent=value;return a;};
    const el=make('button','edition'+(hub?' hub':' leaf'));
    el.type='button';el.dataset.nodeId=id;el.dataset.tone=x.tone;el.dataset.role=x.role;
    const full=AtlasPrint.compact(x.title||x.name||x.relation||'Материал');
    const title=AtlasPrint.cut(hub||x.ext?full:AtlasPrint.title(full),this.small?50:84);
    el.setAttribute('aria-label',full);if(title!==full)el.dataset.hint=full;
    const kind=({query:'Запрос',answer:x.catalogue?'Обзор':'Ответ',section:'Раздел',change:x.op==='submit'?'Файл':x.op==='delete'?'Снятие':x.op==='add'?'Запись':'Правка',web:'Интернет',attachment:'Вложение',
      edition:'Редакция',tag:'Метка',part:'Часть',knowledge:'Заметка',hit:'Источник',archived:'Архив',gap:'Пробел',related:'Ссылка'})[x.role]||'Материал';
    const tag=String(k).padStart(2,'0');
    const label=make('span','editionName'),heading=make('strong','',title);
    if(hub&&(x.warn||x.pending||x.op==='delete')){
      const notice=make('span','editionMark');notice.innerHTML=icon(x.pending?'clock':x.stage==='protected'?'lock':x.op==='delete'?'tray':'alert');
      heading.prepend(notice);
    }
    if(this.print&&hub)label.append(make('span','editionNo',kind+' / '+tag));
    if(!hub){
      if(x.role==='answer'){
        const head=make('span','answerNo');
        head.append(make('span','',x.passCount>1?kind+' '+x.pass+' / '+x.passCount:kind+' '+tag));
        if(x.count>0){
          const count=make('span','paperCount');
          count.innerHTML=icon('layers');count.append(document.createTextNode(String(x.count)));head.append(count);
        }
        label.append(head);
        const summary=b.excerpt(x.excerpt||x.title);
        heading.textContent=summary;
        el.setAttribute('aria-label',(x.passCount>1?x.title:kind)+' · '+summary.slice(0,170));
        if(!this.print)el.prepend(make('span','deckSheet'),make('span','deckSheet reverse'));
      }else{
        if(this.print)el.append(make('span','editionNo',x.role==='part'?'§':tag));
        const cover=make('span','mini');
        const index=x.role==='part'?Number(x.id.split('-q').at(-1))||k:k;
        AtlasPrint.plate(cover,x.sample?.ext?{...x.sample,title:x.sample.name,role:'hit'}:{...x,index},(k-1)%3);
        el.append(cover);
      }
      if(!this.print)el.style.setProperty('--tilt',[-4,3.8,1.3,-2.5][(k-1)%4]+'deg');
    }else if(!this.print)el.style.setProperty('--tilt',[-1.85,1.25,-.6,2.4,-1.3][(k-1)%5]+'deg');
    const when=x.created?new Date(x.created):null;
    const stamp=when&&Number.isFinite(+when)?when.toLocaleString('ru-RU',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}):'';
    const file=x.role==='edition',state=x.stage==='review'?'На проверке':file?(x.current?'Действующая':'В истории'):null;
    const caption=hub?stamp:x.sample?.name||state|| (x.through>x.line?'Строки '+x.line+'–'+x.through:x.line?'Строка '+x.line:kind);
    label.append(heading);if(caption&&x.role!=='answer')label.append(make('small','',caption));
    const excerpt=b.excerpt(x.git?'Git · '+x.git:x.pages?x.pages+' стр.':x.excerpt||(!file&&x.relation)||x.name||'');
    if(excerpt&&excerpt!==full&&!full.startsWith(excerpt+' · ')&&x.role!=='answer')label.append(make('span','editionExtract',excerpt));
    if(!hub&&file&&x.ext){
      const main=String(x.ext).toUpperCase();
      const light=x.ext==='svg'?'Векторная графика':x.relation?.split(' · ')[0];
      const name=this.print?light||main:full;
      heading.textContent=this.print?name.slice(0,1).toLocaleUpperCase('ru')+name.slice(1):name;
    }
    if(x.role==='answer'){
      const related=(this.near.get(id)||[]).map(e=>this.byId.get(e.id)).filter(i=>!i.activity&&i.role!=='answer');
      if(related.length){
        const line=make('span','editionFoot');
        for(const [j,g] of related.slice(0,4).entries()){
          const ref=make('span','',this.print?'['+(j+1)+']':AtlasPrint.cut(g.sample?.name||AtlasPrint.title(g.title),21));
          ref.title=g.title;line.append(ref);
        }
        label.append(line);
      }
    }
    el.append(label,make('span','editionPin'));
    const [width,height]=this.bounds(x);el.style.width=width+'px';el.style.height=height+'px';
    el.addEventListener('pointermove',ev=>{if(!this.drag&&!b.nextZoom&&!ev.buttons&&ev.pointerType!=='touch'&&b.hover!==id){b.hover=id;b.highlight();}});
    el.addEventListener('pointerleave',()=>{if(b.hover===id){b.hover=null;b.highlight();}});
    let moved=false;
    el.addEventListener('pointerdown',e=>{
      if(e.button!==0||this.details||el.classList.contains('interleaf'))return;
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
    const positions=this.positions=new Map(),display=new Set(lens?lens.map.keys():this.overview);
    const compact=b.scaleLevel<2,extras=new Map(),quality=b.scaleLevel;
    if(!lens&&quality>=3){
      for(const [id,group] of this.notes){
        const n=cy.getElementById(id),owner=cy.getElementById(this.owner.get(id));
        if(!n.length||!owner.length||!group.length)continue;
        const center=n.renderedPosition(),p=owner.renderedPosition();
        const slack=this.step*z-(this.small?136:this.print?137:165);
        if(slack<66)continue;
        const w=this.small?151:this.print?207:165,h=this.print?59:66;
        const cols=Math.max(1,Math.min(this.small?3:4,Math.floor(((this.small?415:640)*z)/(w+21))));
        const rows=Math.max(1,Math.min(3,Math.floor((slack-5)/(h+17))));
        const take=Math.min(group.length,rows*cols);
        const ax=(center.x+p.x)*.5,ay=n.data('passCount')>1?center.y:(center.y+p.y)*.5;
        for(let i=0;i<take;i++){
          const row=Math.floor(i/cols),num=Math.min(cols,take-row*cols);
          const x=ax+(i%cols-(num-1)*.5)*(w+20);
          const y=ay+this.step*z*.5+(row-(Math.ceil(take/cols)-1)*.5)*(h+17);
          const score=Math.hypot(ax-W*.5,ay-H*.42);
          if((extras.get(group[i])?.score??Infinity)>score)extras.set(group[i],{x,y,w,h,number:i+1,source:id,score});
          display.add(group[i]);
        }
      }
    }
    for(const id of display){
      const n=cy.getElementById(id);if(!n.length)continue;
      const a=b.at(n.data()),p=lens?lens.map.get(id):n.position(),insert=extras.get(id);
      const x=insert?insert.x:pan.x+p.x*z,y=insert?insert.y:pan.y+p.y*z;
      const [w0,h0]=insert?[insert.w,insert.h]:this.bounds(a);
      const r=insert?1:Math.min(z,this.print?1.09:1.04);
      const growth=insert?0:clamp((z-1.16)/1.3,0,1);
      const w=w0*(1+growth*(this.print?.49:.44)),h=h0*(1+growth*(this.print?.42:.4));
      if(x+w*r*.59<0||y+h*r*.62<0||x-w*r*.59>W||y-h*r*.62>H)continue;
      let el=this.items.get(id);
      const version=[a.title,a.tone,a.stage,a.line,a.through,a.name,a.excerpt,a.count,a.cover,a.sample?.name,a.sample?.cover,a.git,a.outline,a.current,a.ext,a.relation,this.order.get(id)].join('|');
      if(el&&el.signature!==version){el.remove();this.items.delete(id);el=null;}
      const show=!el||el.hidden;
      if(!el){el=this.build(n);el.signature=version;}
      el.hidden=false;
      el.classList.toggle('interleaf',!!insert);
      if(insert){el.dataset.note=String(insert.number);el.style.setProperty('--tilt','0deg');}
      el.style.width=w+'px';el.style.height=h+'px';
      el.style.left=x+'px';el.style.top=y+'px';el.style.scale=String(r);
      el.style.setProperty('--unit',String(clamp(1/r,.91,2.4)));
      const current=id===b.active;
      el.classList.toggle('quiet',n.hasClass('quiet'));el.classList.toggle('peek',n.hasClass('current'));
      el.classList.toggle('compact',compact);el.classList.toggle('tiny',quality===0&&!lens);
      el.dataset.detail=String(quality);
      el.setAttribute('aria-pressed',String(current));
      const side=lens?(current?lens.id===id&&!a.activity:!!this.byId.get(lens.id)?.activity):!a.activity;
      const right=(this.print||this.small)!==side;
      const edge=insert?'top':lens?.stack?(current?'bottom':'top'):right?'right':'left';
      el.dataset.side=edge;
      const tilt=(parseFloat(el.style.getPropertyValue('--tilt'))||0)*Math.PI/180;
      const dx=edge==='left'?-w*.5:edge==='right'?w*.5:0,dy=edge==='top'?-h*.5:edge==='bottom'?h*.5:0;
      positions.set(id,{cx:x,cy:y,w:w*r,h:h*r,tilt,anchor:insert?.source,insert:!!insert,x:x+r*(dx*Math.cos(tilt)-dy*Math.sin(tilt)),y:y+r*(dy*Math.cos(tilt)+dx*Math.sin(tilt)),edge,
        tone:a.tone==='warn'?b.amber:a.tone==='change'?b.colors.change:b.colors.spot});
      if(show&&b.motion)AtlasPrint.animate(el,this.print?[{opacity:0,translate:'-47% -50%'},{opacity:1,translate:'-50% -50%'}]:
        [{opacity:0,translate:'-50% -42%',rotate:'3deg'},{opacity:1,translate:'-50% -50%'}],{duration:insert?430:343,fill:'backwards'});
    }
    for(const [id,a] of this.items)if(!positions.has(id))a.hidden=true;
    const direct=this.details?.id||b.hover;
    this.visible=this.links.filter(e=>{
      const f=positions.get(e.from),t=positions.get(e.to);if(!f||!t)return false;
      if(direct===e.from||direct===e.to||f.anchor===e.to||t.anchor===e.from)return true;
      if(f.insert||t.insert||lens)return false;
      if(this.owner.get(e.from)===e.to||this.owner.get(e.to)===e.from)return true;
      // Дальняя ссылка разворачивается по наведению, короткая цепочка остаётся в оглавлении.
      return ['продолжение','редакция','уточнение'].includes(e.kind)&&Math.abs(t.cx-f.cx)<110*z&&Math.abs(t.cy-f.cy)<this.step*z*1.38;
    });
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
      if(u.insert&&u.anchor!==e.from&&!focus)continue;
      const weak=['ссылается','сходство','предложение'].includes(e.kind);
      const change=/опубликовано|редакци|предыдущая/.test(e.kind);
      const dx=u.x-v.x,dy=u.y-v.y;
      const length=Math.hypot(dx,dy),same=v.edge===u.edge;
      const span=same?Math.min(v.w,u.w)*.21:Math.max(24,length*.43);
      const bend=clamp(length*(same?.23:.44),10,Math.min(same?64:134,Math.max(14,span)));
      const ctrl=(p,q,side)=>({x:p.x+(p.edge==='right'?bend:p.edge==='left'?-bend:0),
        y:p.y+(p.edge==='bottom'?bend:p.edge==='top'?-bend:this.print?0:(side%2?1:-1)*Math.min(43,length*.15)+(q.y-p.y)*.09)});
      const a=ctrl(v,u,i),c=ctrl(u,v,i+1);
      if(weak&&!focus&&b.scaleLevel<2)continue;
      ctx.globalAlpha=focus?.9:target?.11:weak?.2:change?.65:e.kind==='ответ'?.68:.44;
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
    // Отсекаем все участки нитей под бумагой, в том числе у приглушённых карточек.
    ctx.save();ctx.globalAlpha=1;ctx.globalCompositeOperation='destination-out';ctx.fillStyle='#000';
    for(const p of this.positions.values()){
      ctx.save();ctx.translate(p.cx,p.cy);ctx.rotate(p.tilt);
      ctx.beginPath();ctx.roundRect(-p.w*.5,-p.h*.5,p.w,p.h,this.print?0:10);ctx.fill();ctx.restore();
    }
    ctx.restore();ctx.restore();if(sparks)b.drawOnce();
  }
}
window.AtlasBoard=AtlasBoard;
