'use strict';
// Один экземпляр Cytoscape на открытое полотно. Идентификаторы узлов стабильны между публикациями.
class AtlasBoard{
  constructor(view,model,select,record=()=>{}){
    this.record=record;
    this.view=view;this.select=select;this.model=model;
    this.el=view.querySelector('.viewport');
    this.motion=!document.getElementById('atlas')?.matches('[data-motion="quiet"]')&&!matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.pulse=view.querySelector('.pulse');this.dust=view.querySelector('.dust');
    this.inspector=view.querySelector('.inspector');
    this.percentage=view.querySelector('[data-key="zoomReset"]');
    this.storageRoot='atlas-board-v6-'+model.project.id;
    this.styleName=this.currentStyle();
    this.storage=this.storageKey();
    this.edition=new AtlasEdition(this);
    this.readings=new Map();this.lastRead=new Map();
    this.captions=view.querySelector('.captions');this.captions.replaceChildren();
    this.labels=new Map();this.born=new Map();this.labelsDirty=true;
    this.glyphs=new Map();
    this.onVisible=()=>{if(document.hidden)this.releaseHover();else{this.labelsDirty=true;this.drawOnce();}};
    document.addEventListener('visibilitychange',this.onVisible);
    this.onMoveEnd=e=>{
      if(['height','top','transform','translate','bottom'].includes(e.propertyName)&&e.target.matches('.compose,.head,.surface')){
        this.resize();this.onVisible();
      }
    };
    this.view.addEventListener('transitionend',this.onMoveEnd);
    this.readLayout();
    this.frame=0;this.last=0;this.scaleLevel=-1;this.hover=null;this.active=null;
    this.cy=cytoscape({container:this.el,styleEnabled:true,style:[],minZoom:.002,maxZoom:5,
      boxSelectionEnabled:false,userZoomingEnabled:false,layout:{name:'preset'},pixelRatio:Math.min(devicePixelRatio,2)});
    this.onWheel=e=>{
      if(this.branch||e.altKey||!e.deltaY)return;
      e.preventDefault();
      const bounds=this.el.getBoundingClientRect();
      const d=Math.min(250,Math.max(-250,e.deltaY*(e.deltaMode===1?17:e.deltaMode===2?120:1)));
      const z=this.nextZoom||this.cy.zoom();
      const rate=Number(document.getElementById('atlas')?.dataset.wheel)||1;
      this.zoom(z*Math.exp(-d*.0023*rate),{x:e.clientX-bounds.x,y:e.clientY-bounds.y});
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
    this.el.addEventListener('pointerdown',this.cancelMove=()=>{cancelAnimationFrame(this.settling);this.settling=0;cancelAnimationFrame(this.placement);this.placement=0;cancelAnimationFrame(this.camera);this.nextZoom=null;this.releaseHover();});
    for(const el of [this.el,this.captions]){
      el.addEventListener('pointerleave',this.releaseHover);
      el.addEventListener('pointercancel',this.releaseHover);
    }
    window.addEventListener('blur',this.releaseHover);
    this.captions.addEventListener('wheel',this.onWheel,{passive:false});
    this.cy.on('grab','node',e=>{if(this.styleName==='sky')this.startBranch(e.target.id());});
    this.cy.on('drag','node',e=>this.moveBranch(e.target.id(),e.target.position()));
    this.cy.on('free','node',e=>{if(this.branch?.id===e.target.id())this.dropBranch();});
    this.cy.on('tap','node',e=>{this.choose(e.target.id());});
    this.cy.on('tap',e=>{
      if(e.target!==this.cy)return;
      if(this.styleName!=='sky'&&e.renderedPosition){
        const {x,y}=e.renderedPosition;
        let near=null,r=8;
        for(const [id,q] of this.edition.positions||[])if(q.dot){
          const d=Math.hypot(q.cx-x,q.cy-y);if(d<r){near=id;r=d;}
        }
        if(near){this.choose(near);return;}
      }
      this.clear();
    });
    this.cy.on('position add remove','node',()=>{this.routes=null;});
    this.cy.on('mousemove','node',e=>{this.pointAt(e.target.id(),e.originalEvent);if(this.hover)this.el.style.cursor='pointer';});
    this.cy.on('mouseout','node',e=>{if(this.hover===e.target.id())this.releaseHover();});
    this.cy.on('zoom',()=>{if(!this.starting)this.level();});
    this.cy.on('pan zoom drag dragfree',()=>{clearTimeout(this.saveTimer);this.saveTimer=setTimeout(()=>this.remember(),240);this.labelsDirty=true;this.drawOnce();});
    this.ro=new ResizeObserver(()=>this.resize());this.ro.observe(this.el);
    this.ro.observe(this.view.querySelector('.compose'));this.ro.observe(this.view.querySelector('.inspector'));
    this.starting=true;
    this.update(model,true);
    if(Number.isFinite(this.saved.zoom)&&this.saved.zoom>0&&this.saved.pan)this.cy.viewport({zoom:this.saved.zoom,pan:this.saved.pan});
    else this.fit(false);
    this.starting=false;
    this.restyle();this.resize();
    this.begin=performance.now();this.drawOnce();
    this.formTimer=setTimeout(()=>this.resize(),820);
  }
  theme(){
    const css=getComputedStyle(this.view);
    const v=k=>css.getPropertyValue(k).trim();
    return {spot:v('--spot'),fg:v('--ink'),bg:v('--bg'),muted:v('--muted'),panel:v('--pop'),change:v('--change'),
      sky:this.view.classList.contains('sky'),print:this.view.classList.contains('print')};
  }
  currentStyle(){return this.view.classList.contains('sky')?'sky':this.view.classList.contains('print')?'print':'desk';}
  storageKey(){return this.storageRoot+(this.styleName==='sky'?'':'-pairs2-'+this.styleName)+(this.el.clientWidth<640?'-portrait':'');}
  readLayout(){
    this.saved={};this.arrangement=null;this.lastMoved=null;
    try{
      const stored=localStorage.getItem(this.storage);
      if(stored){this.saved=JSON.parse(stored)||{};this.lastMoved=this.saved.lastMoved||null;return;}
      const previous=JSON.parse(localStorage.getItem(this.storage.replace('atlas-board-v6-','atlas-board-v5-'))||'null');
      if(!previous?.positions)return;
      if(!AtlasPlacement.dense(this.model)){this.saved=previous;return;}
      // Прежний ключ не перезаписывается. Первую раскладку можно отменить штатной кнопкой.
      const points=new Map(Object.entries(previous.positions).filter(([,p])=>Number.isFinite(p?.x)&&Number.isFinite(p?.y)));
      if(!points.size||!previous.zoom||!Number.isFinite(previous.pan?.x+previous.pan?.y))return;
      this.arrangement={points,zoom:previous.zoom,pan:previous.pan};
      const tool=this.view.querySelector('[data-key="organize"]');
      tool.dataset.hint='Вернуть прежнее расположение';tool.setAttribute('aria-label',tool.dataset.hint);tool.setAttribute('aria-pressed','true');
    }catch{}
  }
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
    if(!!this.fast!==this.large())cy.elements().removeStyle();
    this.fast=this.large();this.routes=null;
    if(this.fast){
      const ratio=this.widthStep();
      cy.style([
        {selector:'node',style:{width:ratio.node,height:ratio.node,'background-opacity':0,'overlay-opacity':0,'events':c.sky?'yes':'no'}},
        // Для плотных карт связи выводит denseLinks или AtlasEdition. Убираем второй слой.
        {selector:'edge',style:{'display':'none','events':'no'}}
      ]);
    }else cy.style([
      {selector:'node',style:{'label':'','width':24,'height':24,'background-opacity':0,'border-width':0,'overlay-opacity':0,'z-index':6,'events':c.sky?'yes':'no'}},
      {selector:'edge',style:{'curve-style':'unbundled-bezier','control-point-distances':'data(bend)','control-point-weights':[.52],
        'source-endpoint':'inside-to-node','target-endpoint':'inside-to-node','edge-distances':'node-position',
        'line-color':edge,'opacity':.44,'line-cap':'round','width':1,'overlay-opacity':0,'events':'no'}},
      {selector:'edge[kind="ответ"]',style:{'line-color':c.sky?'#cddcff':edge,'opacity':.93}},
      {selector:'edge[kind="раздел"]',style:{'opacity':.69}},
      {selector:'edge[kind="сходство"],edge[kind="ссылается"],edge[kind="предложение"]',style:{'line-style':'dashed','line-dash-pattern':[3,5],'opacity':.31}},
      {selector:'edge[kind="продолжение"],edge[kind="редакция"]',style:{'opacity':.75}},
      {selector:'edge[kind="опубликовано"],edge[kind="ссылка из текущей редакции"]',style:{'line-color':c.change,'opacity':.73}},
      {selector:'edge.secondary',style:{'opacity':.32}},
      {selector:'edge.remote',style:{'opacity':.235}},
      {selector:'edge.bundle',style:{'edge-distances':'node-position','control-point-weights':'data(route)','control-point-distances':'data(arc)'}},
      {selector:'edge[zone]',style:{'line-color':'data(zone)','opacity':.39}},
      {selector:'edge[zone][kind="раздел"]',style:{'opacity':.62}},
      {selector:'edge[zone][kind="материал"]',style:{'opacity':.28}},
      {selector:'edge[zone].twin',style:{'opacity':.17}},
      {selector:'edge[zone][kind="ссылается"]',style:{'opacity':.14}},
      {selector:'edge[zone][kind="ссылается"].remote',style:{'opacity':.09}},
      {selector:'edge[zone].quiet',style:{'opacity':.08}},
      {selector:'edge.quiet',style:{'opacity':.145}},
      {selector:'edge.path',style:{'opacity':.94}}
    ]);
    if(changed)this.routeLinks();
    this.scaleLevel=-1;this.level(true);if(this.lastWidth)this.paintBackground();
    if(changed){
      this.highlight();this.drawOnce();
      if(this.motion)AtlasPrint.animate(this.captions,[{opacity:.08,translate:c.print?'-12px 0':'0 11px'},{opacity:1,translate:'0 0'}],{duration:420});
    }
  }
  large(){return this.model.edges.length>950||this.model.nodes.length>680;}
  widthStep(){
    const z=this.cy.zoom(),unit=z<.055?.036:z<.12?.08:z<.24?.17:z<.47?.35:z<.92?.68:z<1.8?1.35:2.8;
    this.widthUnit=unit;
    return {node:clamp(10/unit,10,114)};
  }
  adjustWidth(){
    clearTimeout(this.widthTimer);
    this.widthTimer=setTimeout(()=>{
      const cy=this.cy;
      if(!cy||cy.destroyed()||!this.fast||this.styleName!=='sky')return;
      const old=this.widthUnit,ratio=this.widthStep();
      if(old!==this.widthUnit)cy.batch(()=>{
        cy.nodes().style({width:ratio.node,height:ratio.node});
      });
    },220);
  }
  captionReset(){
    this.labels.clear();this.edition.reset();this.captions.replaceChildren();this.labelsDirty=true;
  }
  // Как и в печатном виде, Cytoscape хранит исходные связи. Canvas рисует их
  // одним путём на цвет. Каждое ребро остаётся отдельным отрезком с обоими концами.
  denseLinks(ctx,cy,z,target,w,h){
    const view=cy.pan(),width=this.pulse.width,height=this.pulse.height;
    if(!this.routes||this.routes.focus!==target||this.routes.style!==this.styleName){
      const paths=new Map(),lights=[];
      let total=0;
      for(const e of cy.edges()){
        const u=e.source(),v=e.target(),a=u.position(),b=v.position(),kind=e.data('kind');
        const hot=e.hasClass('path'),primary=kind==='ответ'||kind==='продолжение';
        const change=kind==='редакция'||kind==='опубликовано'||kind==='переданное вложение';
        const hue=hot?'#e3f2ff':change?this.colors.change:e.data('zone')||this.atlas?.tint?.get(u.id())||
          this.atlas?.tint?.get(v.id())||(primary?'#c3d9ff':'#8ba9e8');
        const weight=hot?3:primary||change?2:kind==='раздел'||kind==='материал'?1:0;
        const group=hue+'-'+weight;
        if(!paths.has(group))paths.set(group,{color:hue,weight,path:new Path2D()});
        const {path}=paths.get(group);
        path.moveTo(a.x,a.y);
        const dx=b.x-a.x,dy=b.y-a.y;
        const d=Math.hypot(dx,dy)||1;
        const bend=primary?0:Math.sign(e.data('bend')||1)*Math.min(220,d*.085);
        const cx=(a.x+b.x)*.5-dy/d*bend,y=(a.y+b.y)*.5+dx/d*bend;
        if(!bend)path.lineTo(b.x,b.y);else path.quadraticCurveTo(cx,y,b.x,b.y);
        total++;
        if(lights.length<56&&(hot||!target&&!primary&&total%7===1))lights.push({e,cx,cy:y});
      }
      this.pulse.dataset.links=String(total);
      this.routes={focus:target,style:this.styleName,lights,paths:[...paths.values()].sort((a,b)=>a.weight-b.weight)};
    }
    const cache=this.routes;
    const key=[view.x,view.y,z,width,height].join('/');
    if(key!==cache.key){
      const surface=this.linkSheet??=document.createElement('canvas');
      if(surface.width!==width||surface.height!==height){surface.width=width;surface.height=height;}
      const c=surface.getContext('2d'),dx=width/w,dy=height/h;
      c.resetTransform();c.clearRect(0,0,width,height);
      c.setTransform(dx*z,0,0,dy*z,dx*view.x,dy*view.y);
      const k=clamp(z/.58,0,1);
      for(const {color,weight,path} of cache.paths){
        c.strokeStyle=color;
        c.lineWidth=([.69,.8,.98,1.55][weight]+k*.19)/z;
        c.globalAlpha=target?(weight===3?.94:.065):[.086+.16*k,.31,.68,.96][weight];
        c.stroke(path);
      }
      cache.key=key;
    }
    ctx.drawImage(this.linkSheet,0,0,w,h);
  }
  arrange(model){
    this.atlas=AtlasPlacement.library(model,this.styleName!=='sky');
    this.view.classList.toggle('libraryBoard',!!this.atlas);
    if(this.styleName!=='sky')return this.edition.arrange(model);
    const cy=this.cy,old=this.saved.positions||{},positions=new Map(),placed=[];
    const fixed=id=>{
      const obj=cy.getElementById(id);
      const q=!this.reflow&&obj.length?obj.position():old[id];
      return q&&Number.isFinite(q.x)&&Number.isFinite(q.y)?{x:q.x,y:q.y}:null;
    };
    if(this.atlas){
      const small=cy.width()<640;
      const ratio=small?clamp((cy.height()-250)/cy.width(),1.3,2.23):clamp(cy.width()/Math.max(260,cy.height()-257),1.5,2.65);
      return AtlasPlacement.regionPositions(model,this.atlas,fixed,small,ratio);
    }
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
        let q=fixed(n.id);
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
    return AtlasPlacement.sky(model,positions,fixed,small);
  }
  linkOrigin(id){
    if(id===this.linked)return;
    this.linked=id||null;this.labelsDirty=true;this.drawOnce();
  }
  // Переоценка результатов не должна всякий раз заново открывать выбранный узел и двигать камеру.
  reconcile(model,structure){
    // Фоновая сверка не прерывает жест. Накопленные изменения применяются одним пакетом.
    clearTimeout(this.resumeSync);
    structure=structure||this.waitingStructure;
    if(this.branch||this.placement||this.settling){
      this.waitingStructure=structure;
      this.resumeSync=setTimeout(()=>this.reconcile(model,structure),95);
      return;
    }
    this.waitingStructure=false;
    if(structure){this.update(model,false,true);return;}
    const cy=this.cy;
    cy.batch(()=>{
      for(const [i,v] of model.nodes.entries()){
        const old=this.model.nodes[i];
        if(old&&v.stage===old.stage&&v.revision===old.revision&&v.done===old.done&&v.title===old.title&&v.current===old.current&&
          v.excerpt===old.excerpt&&v.token===old.token&&v.cover===old.cover&&v.ext===old.ext&&v.sample?.cover===old.sample?.cover&&v.sample?.name===old.sample?.name)continue;
        const item=cy.getElementById(v.id);
        if(item.length)item.data(this.nodeData(v));
        if(this.styleName!=='sky')this.edition.byId.set(v.id,v);
      }
    });
    this.model=model;
    if(this.styleName!=='sky')this.edition.model=model;
    this.labelsDirty=true;this.relabel();this.drawOnce();
  }
  nodeData(n){
    const warn=['protected','conflict','invalid','error','interrupted'].includes(n.stage);
    const pending=!!((n.activity||n.role==='answer')&&n.done===false);
    const tone=warn||n.stage==='review'||n.role==='archived'||n.op==='delete'||n.role==='gap'?'warn':pending?'pending':
      ['change','knowledge','edition'].includes(n.role)?'change':'query';
    return {...n,context:n.activity||n.request||n.change||'',warn,pending,tone,glyph:AtlasPrint.symbol(n)};
  }
  routeLinks(){
    const cy=this.cy;
    if(this.styleName!=='sky'||this.large()||!cy||cy.destroyed())return;
    const curve=AtlasPlacement.curves(this.atlas,id=>cy.getElementById(id).position());
    if(!curve&&!cy.edges('.bundle').length)return;
    cy.batch(()=>{
      for(const e of cy.edges()){
        const u=e.source(),v=e.target(),a=u.position(),b=v.position();
        const ctrl=curve?.(e.data('kind'),u.id(),v.id(),a,b);
        const dx=b.x-a.x,dy=b.y-a.y,d=Math.hypot(dx,dy);
        if(!ctrl||d<65){if(e.hasClass('bundle'))e.removeClass('bundle');continue;}
        const weights=[],distances=[];
        for(const p of ctrl){
          const x=p.x-a.x,y=p.y-a.y;
          weights.push(clamp((dx*x+dy*y)/(d*d),.07,.93).toFixed(5));
          distances.push(clamp((dx*y-dy*x)/d,-.44*d,.44*d).toFixed(3));
        }
        const route=weights.join(' '),arc=distances.join(' ');
        if(e.data('arc')!==arc||e.data('route')!==route)e.data({arc,route});
        if(!e.hasClass('bundle'))e.addClass('bundle');
      }
    });
  }
  startBranch(id){
    if(this.branch)this.dropBranch(true);
    const cy=this.cy;
    this.cancelMove();
    if(!cy.getElementById(id).length)return;
    const base=new Map(cy.nodes().map(n=>[n.id(),{...n.position()}]));
    this.branch={id,base,target:base.get(id),frame:0,moved:false};
  }
  moveBranch(id,point){
    const drag=this.branch;
    if(!drag||drag.id!==id||!Number.isFinite(point.x+point.y))return;
    const start=drag.base.get(id);
    if(!drag.moved&&Math.hypot(point.x-start.x,point.y-start.y)*this.cy.zoom()<2.4)return;
    if(!drag.moved){
      drag.moved=true;
      drag.weights=AtlasPlacement.dependencies(this.model,this.atlas,id,drag.base);
      this.view.classList.add('movingBranch');
    }
    drag.target={x:point.x,y:point.y};
    if(drag.frame)return;
    drag.frame=requestAnimationFrame(()=>{
      drag.frame=0;
      if(!this.cy||this.cy.destroyed()||this.branch!==drag)return;
      const points=AtlasPlacement.shift(this,drag,false);
      this.positionBranch(drag,points);
    });
  }
  positionBranch(drag,points){
    const cy=this.cy,delta=this.motion?.08:.001;
    cy.batch(()=>{
      for(const [key,p] of points){
        const n=cy.getElementById(key);if(!n.length)continue;
        const q=n.position();
        if(Math.abs(q.x-p.x)+Math.abs(q.y-p.y)>(key===drag.id?.0001:delta))n.position(p);
      }
    });
    this.labelsDirty=true;this.drawOnce();
  }
  dropBranch(immediate=false,cancel=false){
    const drag=this.branch;if(!drag)return;
    cancelAnimationFrame(drag.frame);this.branch=null;
    this.view.classList.remove('movingBranch');
    if(!drag.moved)return;
    if(!cancel){this.lastMoved=drag.id;this.record('drag');}
    const cy=this.cy,end=cancel?drag.base:AtlasPlacement.shift(this,drag,true);
    const begin=performance.now(),frames=this.motion&&!immediate&&end.size<750;
    const start=frames?new Map(cy.nodes().map(n=>[n.id(),{...n.position()}])):null;
    const step=t=>{
      if(cy.destroyed())return;
      const k=frames?1-(1-clamp((t-begin)/186,0,1))**3:1;
      if(k===1){
        this.positionBranch(drag,end);this.settling=0;this.routeLinks();this.remember();return;
      }
      const points=new Map();
      for(const [key,to] of end){
        const from=start.get(key);
        if(!from||key===drag.id)points.set(key,to);
        else points.set(key,{x:from.x+(to.x-from.x)*k,y:from.y+(to.y-from.y)*k});
      }
      this.positionBranch(drag,points);
      this.settling=requestAnimationFrame(step);
    };
    step(begin);
  }
  wireDrag(el,n){
    const id=n.id();
    let gesture=null,moved=false;
    el.addEventListener('pointerdown',e=>{
      if(e.button!==0||e.isPrimary===false||this.branch)return;
      moved=false;
      this.startBranch(id);
      if(!this.branch)return;
      const projected=this.styleName==='sky'?null:this.edition.positions?.get(id);
      const pan=this.cy.pan(),zoom=this.cy.zoom();
      const origin=projected?{x:(projected.cx-pan.x)/zoom,y:(projected.cy-pan.y)/zoom}:this.branch.base.get(id);
      gesture={pointer:e.pointerId,x:e.clientX,y:e.clientY,origin,zoom};
      el.setPointerCapture(e.pointerId);
    });
    el.addEventListener('pointermove',e=>{
      if(!gesture||gesture.pointer!==e.pointerId||this.branch?.id!==id)return;
      const dx=e.clientX-gesture.x,dy=e.clientY-gesture.y;
      if(!moved&&Math.hypot(dx,dy)<5)return;
      moved=true;
      const p={x:gesture.origin.x+dx/gesture.zoom,y:gesture.origin.y+dy/gesture.zoom};
      n.position(p);this.moveBranch(id,p);
    });
    const release=e=>{
      if(!gesture||gesture.pointer!==e.pointerId)return;
      gesture=null;
      if(this.branch?.id===id)this.dropBranch(false,e.type==='pointercancel');
    };
    for(const name of ['pointerup','pointercancel','lostpointercapture'])el.addEventListener(name,release);
    el.addEventListener('click',e=>{if(!moved||!e.detail)this.choose(id);});
  }
  organize(){
    const cy=this.cy,tool=this.view.querySelector('[data-key="organize"]');
    if(!cy||cy.destroyed()||this.branch)return;
    this.cancelMove();this.lastOverview=null;
    if(this.active)this.clear();
    const nodes=cy.nodes(),before=new Map(nodes.map(n=>[n.id(),{...n.position()}]));
    const previous=this.arrangement,lastMoved=this.lastMoved;
    this.lastMoved=previous?.lastMoved||null;
    this.arrangement=previous?null:{points:before,lastMoved,zoom:cy.zoom(),pan:{...cy.pan()}};
    const hint=previous?'Автораскладка':'Вернуть расположение';
    tool.dataset.hint=hint;tool.setAttribute('aria-label',hint);tool.setAttribute('aria-pressed',String(!previous));
    const saved=this.saved;
    this.reflow=true;this.saved={};
    const locations=this.arrange(this.model);
    this.reflow=false;this.saved=saved;
    if(previous)for(const [id,point] of previous.points)if(locations.has(id))locations.set(id,point);
    const begin=performance.now(),animate=this.motion&&nodes.length<520;
    const frame=t=>{
      if(cy.destroyed())return;
      const u=animate?clamp((t-begin)/398,0,1):1,k=u*u*(3-2*u);
      cy.batch(()=>nodes.positions(n=>{
        const p=before.get(n.id()),q=locations.get(n.id())||p;
        return {x:p.x+(q.x-p.x)*k,y:p.y+(q.y-p.y)*k};
      }));
      this.labelsDirty=true;this.drawOnce();
      if(u<1)this.placement=requestAnimationFrame(frame);
      else{
        this.placement=0;this.routeLinks();this.level(true);
        if(previous)this.move(previous.zoom,previous.pan,310);
        else this.fit(true);
        this.remember();
      }
    };
    frame(begin);
  }
  update(model,initial=false,background=false){
    clearTimeout(this.resumeSync);this.waitingStructure=false;
    this.dropBranch(true);cancelAnimationFrame(this.settling);this.settling=0;cancelAnimationFrame(this.placement);this.placement=0;
    this.releaseFocus();
    this.routes=null;
    this.model=model;
    const cy=this.cy,positions=this.arrange(model);
    const elements=[],nodeIds=new Set(),edgeIds=new Set();
    for(const n of model.nodes){
      const pos=positions.get(n.id);if(!pos)continue;
      nodeIds.add(n.id);
      elements.push({group:'nodes',data:this.nodeData(n),classes:n.activity?'hub':'',position:pos});
    }
    for(const e of model.edges){
      if(!nodeIds.has(e.from)||!nodeIds.has(e.to))continue;
      const edge='l'+e.from+'_'+e.to+'_'+String(e.kind);
      if(edgeIds.has(edge))continue;
      edgeIds.add(edge);
      const a=positions.get(e.from),b=positions.get(e.to);
      const t=e.from.charCodeAt(3)+e.to.charCodeAt(7)||5;
      const bend=Math.max(9,Math.min(88,Math.hypot(a.x-b.x,a.y-b.y)*(.065+.015*(t%7))))*(t%2?1:-1);
      const group=this.atlas?.zone.get(e.to)||this.atlas?.zone.get(e.from);
      const twin=group&&e.kind==='материал'&&group.heads.length>1;
      const curve=twin?bend*.24:group&&e.kind==='материал'?bend*.48:bend;
      elements.push({group:'edges',classes:twin?'twin':'',data:{id:edge,source:e.from,target:e.to,kind:e.kind,bend:curve,
        ...(group?{zone:group.color}:{})}});
    }
    const fresh=[];
    cy.batch(()=>{
      cy.edges().filter(x=>!edgeIds.has(x.id())).remove();
      cy.nodes().filter(x=>!nodeIds.has(x.id())).remove();
      for(const el of elements){
        const old=cy.getElementById(el.data.id);
        if(!old.length)fresh.push(el);
        else{
          old.data(el.data);
          if(el.position&&this.reflow)old.position(el.position);
          if(el.group==='edges'){
            old.toggleClass('twin',el.classes==='twin');
            if(!el.data.zone&&old.data('zone'))old.removeData('zone');
          }
        }
      }
      const entered=cy.add(fresh);
      if(!initial&&entered.length&&this.motion){
        const start=performance.now();
        entered.nodes().forEach(x=>this.born.set(x.id(),start));
      }
    });
    this.routeLinks();
    this.newAt=performance.now();
    // При открытии сначала задаём камеру. Размеры и подписи нужны только для её масштаба.
    if(initial)return;
    if(this.fast!==this.large())this.restyle();
    else{this.scaleLevel=-1;this.level(true);}
    this.highlight();
    if(!initial&&this.active){
      const n=cy.getElementById(this.active);
      if(!n.length)this.clear();
      else if(!background)this.focus(n,true);
    }
  }
  level(force=false){
    const cy=this.cy;
    if(!cy||cy.destroyed())return;
    const z=cy.zoom(),sky=this.styleName==='sky',print=this.styleName==='print';
    const v=sky?(z<.32?0:z<.62?1:z<1.46?2:3):print?(z<.47?0:z<.85?1:z<1.52?2:3):(z<.48?0:z<.88?1:z<1.48?2:3);
    const levels=sky?['Обзор','Разделы','Связи','Выдержки']:print?
      ['Оглавление','Развороты','Сноски','Чтение']:['Папки','Стопки','Карточки','Фрагменты'];
    this.percentage.textContent=(z<.05?Number((z*100).toFixed(z<.01?2:1)).toLocaleString('ru-RU'):Math.round(z*100))+'%';
    this.percentage.dataset.hint=levels[v]+' · Вернуть 100%';
    this.percentage.setAttribute('aria-label',levels[v]+' · '+this.percentage.textContent+' · Вернуть 100%');
    this.el.dataset.level=String(v);this.captions.dataset.level=String(v);
    const scale=Math.round(Math.log(z)*11);
    this.labelsDirty=true;
    if(!force&&this.scaleLevel===v&&this.lastScale===scale)return;
    const full=force||this.scaleLevel!==v;
    this.scaleLevel=v;this.lastScale=scale;
    if(this.styleName!=='sky'){this.drawOnce();return;}
    if(this.fast){
      if(!force)this.adjustWidth();
      if(full||this.labelsAtZoom!==this.brief())this.relabel();
      this.drawOnce();return;
    }
    const unit=Math.max(.002,z),shape=clamp(z/.38,.22,1);
    cy.batch(()=>{
      cy.nodes('.hub').style({width:25*shape/unit,height:25*shape/unit});
      const leaf=clamp(10*shape+16*clamp((z-.84)/.55,0,1),3,26)/unit;
      cy.nodes().not('.hub').style({width:leaf,height:leaf});
      cy.nodes('[role="answer"]').style({width:25*shape/unit,height:25*shape/unit});
      cy.edges().style('width',(.74+Math.min(1,z)*.34)/unit);
      if(this.atlas){
        cy.edges('[zone][kind="ссылается"]').style('width',(.69+Math.min(1,z)*.25)/unit);
        cy.edges('[zone][kind="раздел"]').style('width',1.12/unit);
      }
      cy.edges('[kind="ответ"]').style('width',(1.12+.42*shape)/unit);
      if(full)for(const e of cy.edges()){
        const a=e.source().position(),b=e.target().position(),kind=e.data('kind');
        const weak=['ссылается','сходство','предложение','метка'].includes(kind);
        const essential=['ответ','раздел','продолжение','редакция','опубликовано','ссылка из текущей редакции','переданное вложение'].includes(kind);
        const span=Math.hypot(a.x-b.x,a.y-b.y);
        e.toggleClass('secondary',v<2&&!essential&&(weak||span>420));
        e.toggleClass('remote',v<2&&!essential&&(span>930||weak&&span>550||!v&&span>530));
      }
    });
    if(full)this.relabel();
    this.drawOnce();
  }
  headingFor(family){
    const focus=this.active&&this.cy.getElementById(this.active);
    const key=focus&&(focus.data('request')||focus.data('activity'));
    return (key&&family.heads.find(n=>n.request===key))||family.heads.at(-1);
  }
  brief(){return !!this.fast&&this.cy.zoom()<.13;}
  relabel(){
    if(this.styleName!=='sky'){this.labelsDirty=true;return;}
    const v=this.scaleLevel;
    const keep=new Set(),nodes=this.cy.nodes();
    this.labelsAtZoom=this.brief();
    const selected=this.active&&this.cy.getElementById(this.active);
    const overview=selected&&(selected.data('catalogue')||this.atlas?.roots.has(this.active));
    for(const n of nodes){
      const x=this.at(n.data()),hub=!!x.activity||x.role==='answer',near=['section','hit','tag','edition','knowledge','archived'].includes(x.role);
      if(this.labelsAtZoom&&this.hover!==x.id&&this.active!==x.id&&!n.hasClass('path')&&this.atlas?.repeated.get(x.id)>1)continue;
      if(x.role==='answer'&&(v===0||this.atlas&&v===1)&&!(x.passCount>1)&&!x.catalogue&&this.hover!==x.id&&this.active!==x.id)continue;
      const family=this.atlas?.zone.get(x.id),heading=family&&x.role==='section';
      if(heading&&this.headingFor(family)?.id!==x.id&&v<2&&x.id!==this.hover&&x.id!==this.active)continue;
      if(overview&&v<2&&n.hasClass('quiet')&&this.hover!==x.id)continue;
      if(!hub&&!heading&&!(v>=2||v===1&&near&&!family||x.id===this.hover||x.id===this.active))continue;
      if(!hub&&x.change&&nodes.getElementById('a'+x.change)?.data('title')===x.title&&v<3)continue;
      keep.add(x.id);
      const index=this.atlas?.repeated.get(x.id);
      const detail=v===3?AtlasPrint.describe(x):null;
      const text=heading&&!this.active&&family.heads.length>1&&v<2?family.name+' · '+family.members.length:
        AtlasPrint.compact(x.title||x.name||x.relation||'Материал')+
        (index&&!this.labelsAtZoom?' · '+index:this.labelsAtZoom&&index===1&&this.atlas?.counts.get(x.title)>1?' ×'+this.atlas.counts.get(x.title):'');
      const date=detail&&(x.when||x.created)&&!detail.info?new Date(x.when||x.created):null;
      const when=date&&!isNaN(date)?(this.dateLabel??=new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'short',year:'numeric'})).format(date):'';
      const meta=detail?.info||when;
      let b=this.labels.get(x.id);
      if(!b){
        b=document.createElement('button');b.type='button';b.className='caption';b.dataset.nodeId=x.id;
        this.wireDrag(b,n);
        b.addEventListener('pointermove',e=>this.pointAt(x.id,e));
        b.addEventListener('pointerleave',()=>{if(this.hover===x.id)this.releaseHover();});
        this.labels.set(x.id,b);this.captions.append(b);
      }
      b.dataset.role=x.role;
      if(family)b.style.setProperty('--family',family.color);else b.style.removeProperty('--family');
      b.classList.toggle('hub',hub);b.classList.toggle('detail',!!detail);
      b.dataset.tone=x.tone;b.dataset.symbol=x.glyph||'document';
      const stamp=[text,meta,x.op,x.stage,x.tone,detail?.token,detail?.tag,detail?.symbol].join('|');
      if(b.stamp!==stamp){
        const line=document.createElement('span');line.className='skyTitle';
        line.textContent=AtlasPrint.cut(text,detail?92:hub?63:54);
        if(x.warn||x.pending||x.op==='delete'){
          const i=document.createElement('span');i.className='mark';
          i.innerHTML=icon(x.stage==='consent'?'pause':x.pending?'clock':x.stage==='protected'?'lock':x.op==='delete'?'tray':'alert');
          line.prepend(i);
        }
        b.setAttribute('aria-label',text);
        b.replaceChildren();
        if(detail){
          const seal=document.createElement('span'),copy=document.createElement('span'),type=document.createElement('span');
          seal.className='skySample';seal.innerHTML=icon(detail.symbol);seal.setAttribute('aria-hidden','true');
          if(detail.token)seal.dataset.token=detail.token;
          copy.className='skyBody';type.className='skyType';type.textContent=detail.tag;
          copy.append(type);
          if(text!==detail.label&&!(x.role==='answer'&&x.passCount>1&&text==='Ответ '+x.pass)){
            if(x.kind==='receipt')line.textContent=line.textContent.replace(/^Паспорт\s*·\s*/,'');
            copy.append(line);
          }
          if(meta){const t=document.createElement('small');t.textContent=meta;copy.append(t);}
          b.append(seal,copy);
        }else b.append(line);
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
    const height=Math.min(h-40,bounds.top-14),entries=[];
    // Подпись проверяет только соседние участки экрана. Координаты в CSS-пикселях.
    const occupied=new Map(),columns=Math.ceil(w/88)+4;
    const reserve=box=>{
      for(let i=Math.floor(box[0]/88);i<=Math.floor(box[2]/88);i++){
        for(let j=Math.floor(box[1]/48);j<=Math.floor(box[3]/48);j++){
          const k=i+j*columns;
          if(!occupied.has(k))occupied.set(k,[]);
          occupied.get(k).push(box);
        }
      }
    };
    const intersects=(l,t,r,b)=>{
      for(let i=Math.floor(l/88);i<=Math.floor(r/88);i++){
        for(let j=Math.floor(t/48);j<=Math.floor(b/48);j++){
          const list=occupied.get(i+j*columns);
          if(list)for(const o of list)if(o[0]<r&&o[2]>l&&o[1]<b&&o[3]>t)return true;
        }
      }
      return false;
    };
    const faint=[],boxes=[];this.guides=[];
    const hasPanel=!this.view.querySelector('.inspector').hidden;
    if(hasPanel){
      const r=this.view.querySelector('.inspector').getBoundingClientRect();
      reserve([r.x-21,r.y-30,r.right+16,r.bottom+30]);
      if(w>740)reserve([Math.min(w*.544,r.x-38),0,w,h]);
    }
    const controls=this.view.querySelector('.mapbar').getBoundingClientRect();
    if(controls.width)reserve([controls.left-7,controls.top-10,controls.right+7,controls.bottom+12]);
    const nodes=cy.nodes();
    const compare=(a,b)=>a[2]-b[2];
    for(const n of nodes){
      const {x,y}=n.renderedPosition();
      const id=n.id(),hub=n.hasClass('hub')||n.data('role')==='answer',b=this.labels.get(id);
      if(x<0||x>w||y<0||y>h){if(b)b.style.visibility='hidden';continue;}
      const r=this.disc(n,cy.zoom())+1;
      if(this.atlas||hub||this.scaleLevel||!small)reserve([x-r,y-r,x+r,y+r]);
      else faint.push([id,x,y]);
      if(!b)continue;
      const active=this.active===id;
      if(active&&hasPanel&&n.data('role')!=='answer'){b.style.visibility='hidden';continue;}
      const root=this.atlas?.roots.has(id),summary=this.atlas?.boundary.has(id);
      const priority=this.hover===id?-7:active?-6:this.atlas?.sections.has(id)?n.hasClass('path')?-5.5:-5:root?-4:summary?-3:
        n.hasClass('path')?-1:hub?0:n.data('role')==='section'?1:n.data('role')==='hit'?2:3;
      entries.push([b,n,priority,x,y]);
    }
    entries.sort(compare);
    for(const entry of entries){
      const b=entry[0];entry.push(b.offsetWidth,b.offsetHeight);
    }
    const pad=small?9:24,drawn=new Set();
    let used=0,activity=0;
    const budget=!this.atlas||this.scaleLevel>0?Infinity:Math.max(3,Math.floor(w*h/(this.atlas.groups.length?89000:44000)));
    for(const [b,n,priority,x,y,bw,bh] of entries){
      const away=n.hasClass('quiet'),hub=n.hasClass('hub')||n.data('role')==='answer',r=Math.ceil(this.disc(n,cy.zoom())+7);
      if(hub&&priority>=0&&activity>=budget){b.style.visibility='hidden';continue;}
      const key=b.getAttribute('aria-label')?.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
      if(this.scaleLevel<2&&key&&drawn.has(key)&&priority>=0&&n.data('role')!=='answer'){b.style.visibility='hidden';continue;}
      const side=x<w*.5?-1:1;
      const right=[x+r,y-bh/2],left=[x-r-bw,y-bh/2],below=[x-bw*.5,y+r],above=[x-bw*.5,y-r-bh];
      const options=hub?[below,side<0?left:right,above,side<0?right:left]:[side<0?left:right,below,above,side<0?right:left];
      const group=this.atlas?.zone.get(n.id());
      if(group&&n.data('role')==='section'){
        options.unshift(group.side>0?left:group.side<0?right:group.vert===1?above:below);
      }
      if(priority<0)options.push([x+r,y+r*.53],[x-r-bw,y+r*.53],[x+r,y-r*.53-bh],[x-r-bw,y-r*.53-bh]);
      let best=null,low=Infinity;
      const dense=used>Math.max(14,w*h/13400);
      for(const [i,[l,t]] of options.entries()){
        if(l<pad||l+bw>w-pad||t<minY||t+bh>height||dense)continue;
        if(intersects(l-4,t-3,l+bw+4,t+bh+3))continue;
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
      if(!best&&(priority<0||this.atlas&&(!!n.data('activity')||n.data('catalogue')))&&!dense){
        // Ищем подпись за ближайшими звёздами, не заслоняя точки и соседние заголовки.
        const rad=Math.atan2(y-h*.45,x-w*.5);
        const max=group||priority<-2?Math.min(302,Math.max(small?138:Math.min(270,w*.19),Math.sqrt(group?.members.length||1)*23)):small?47:77;
        search:for(let d=r+2;d<max;d+=7){
          const turns=Math.max(12,Math.ceil(d*.56));
          for(let j=0;j<turns;j++){
            const a=rad+Math.PI*2*(j%2?1:-1)*Math.ceil(j/2)/turns;
            const l=x+Math.cos(a)*(d+bw*.5)-bw*.5,t=y+Math.sin(a)*(d+bh*.5)-bh*.5;
            if(l<pad||l+bw>w-pad||t<minY||t+bh>height)continue;
            if(intersects(l-3,t-2,l+bw+3,t+bh+2))continue;
            best=[l,t];
            const ex=clamp(x,l,l+bw),ey=clamp(y,t,t+bh);
            if(Math.hypot(ex-x,ey-y)>r+7)this.guides.push({x,y,ex,ey,col:group?.color,away});
            break search;
          }
        }
      }
      if(!best){b.style.visibility='hidden';continue;}
      const [l,t]=best;
      reserve([l-5,t-4,l+bw+5,t+bh+5]);used++;if(key)drawn.add(key);
      if(hub&&priority>=0)activity++;
      b.classList.toggle('quiet',away);b.classList.toggle('peek',n.hasClass('current'));
      b.classList.toggle('originPoint',n.id()===this.linked);
      if(this.scaleLevel===3){
        const seal=b.querySelector('.skySample[data-token]');
        if(seal&&!seal.dataset.cover)AtlasPrint.picture(seal,seal.dataset.token);
      }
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
    this.saved={positions,passes,lastMoved:this.lastMoved,pan:{...view.pan},zoom:view.zoom};
    try{localStorage.setItem(this.storage,JSON.stringify(this.saved))}catch{}
  }
  pinned(){
    return this.styleName==='sky'&&this.active&&!this.inspector.hidden?this.active:null;
  }
  highlight(){
    this.routes=null;
    const cy=this.cy,x=cy.getElementById(this.pinned()||this.hover||this.active||'none');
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
  excerpt(s){return AtlasPrint.excerpt(String(s||'').replace(/!?\[([^\]\n]+)\]\((?:sha256:[a-f0-9]{64}|atlas:(?:file|query)\/[a-f0-9]+)\)/ig,'«$1»'));}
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
    if(open&&this.pinned()!==id)this.pinnedAt=this.hover===id?this.arrived:performance.now();
    this.active=id;this.hover=null;this.highlight();
    if(open)this.select(this.at(x));
    this.focus(n,open);
  }
  releaseFocus(){
    // Узлы остаются в координатах проекта, инспектор меняет только камеру.
    this.pocket=null;
  }
  focus(n,open){
    if(!n.length)return;
    const cy=this.cy,w=cy.width(),h=cy.height(),narrow=w<=740,side=open&&!narrow;
    const p=n.position(),sky=this.styleName==='sky';
    const top=(this.view.querySelector('.head')?.getBoundingClientRect().bottom||68)+31;
    const edge=this.view.querySelector('.compose').getBoundingClientRect().top-31;
    const bottom=narrow&&open?Math.min(h*.46,edge):edge;
    const width=(side?w*.53:w*.91),height=Math.max(108,bottom-top);
    const neighbors=n.neighborhood('node').toArray().sort((a,b)=>{
      const priority=o=>o.data('activity')?0:o.data('role')==='answer'?1:o.data('role')==='part'?2:3;
      return priority(a)-priority(b);
    });
    // Для обзора нужна вся его окрестность, включая удалённый небольшой раздел.
    const root=n.data('catalogue')?n:n.data('role')==='query'?neighbors.find(o=>o.data('catalogue')):null;
    const section=n.data('role')==='section'&&!n.data('basis');
    if(root||section){
      const group=root?root.closedNeighborhood().nodes():n.closedNeighborhood().nodes().filter(q=>q.data('role')!=='answer');
      if(group.length>1){
        let l=Infinity,r=-Infinity,u=Infinity,d=-Infinity;
        for(const q of group){
          const {x,y}=q.position();
          l=Math.min(l,x);r=Math.max(r,x);u=Math.min(u,y);d=Math.max(d,y);
        }
        const pad=sky?[Math.min(width*.29,150),31]:this.edition.bounds(n.data());
        const zw=sky?Math.max(80,width-pad[0])/(r-l+25):width/(r-l+pad[0]);
        const zh=sky?Math.max(55,height-pad[1])/(d-u+25):height/(d-u+pad[1]);
        const z=clamp(Math.min(zw,zh),cy.minZoom(),sky?1.15:1.04);
        this.level();this.move(z,{x:(side?w*.277:w*.5)-(l+r)*z/2,y:(top+bottom-(u+d)*z)/2},430);return;
      }
    }
    const area=[p];
    for(const x of neighbors){
      const q=x.position();
      if(Math.abs(q.x-p.x)>(sky?380:540)||Math.abs(q.y-p.y)>(sky?242:256))continue;
      area.push(q);if(area.length>=(narrow?2:sky?8:4))break;
    }
    const bounds=k=>[Math.min(...area.map(q=>q[k])),Math.max(...area.map(q=>q[k]))];
    const [x1,x2]=bounds('x'),[y1,y2]=bounds('y'),d=sky?[149,105]:this.edition.bounds(n.data());
    const extra=this.edition.extras?.has(n.id())&&!sky;
    const z=clamp(Math.min(width/(x2-x1+d[0]+(sky?40:51)),height/(y2-y1+d[1]+24)),narrow?.52:extra?1:sky?.76:.70,sky?1.27:extra?1.52:1.09);
    const offset=k=>k===0?clamp(((x1+x2)/2-p.x)*z,-width*.26,width*.26):clamp(((y1+y2)/2-p.y)*z,-height*.27,height*.27);
    const x=(side?w*.293:w*.5)-offset(0),y=(top+bottom)*.5-offset(1);
    this.level();this.move(z,{x:x-p.x*z,y:y-p.y*z},420);
  }
  zoom(z,point){
    const cy=this.cy,sky=this.styleName==='sky';
    z=clamp(z,cy.minZoom(),sky?cy.maxZoom():3.65);
    this.releaseHover();
    const p=point||{x:cy.width()*(this.active&&cy.width()>740?.298:.5),y:cy.height()*.46};
    const prev=cy.pan(),scale=z/cy.zoom();
    this.move(z,{x:p.x-(p.x-prev.x)*scale,y:p.y-(p.y-prev.y)*scale},point?147:228);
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
      this.arrangement=null;this.cancelMove();
      const tool=this.view.querySelector('[data-key="organize"]');
      tool.setAttribute('aria-pressed','false');tool.dataset.hint='Автораскладка';tool.setAttribute('aria-label',tool.dataset.hint);
      this.remember();this.storage=key;this.saved={};this.lastOverview=null;
      this.readLayout();
    }
    if(changed)this.releaseFocus();
    const same=!changed&&this.el.clientWidth===this.lastWidth&&this.el.clientHeight===this.lastHeight;
    if(!same)this.cy.resize();
    this.labelsDirty=true;
    if(changed){
      this.captionReset();
      this.reflow=true;
      const locations=this.arrange(this.model);
      this.reflow=false;
      this.cy.nodes().positions(n=>locations.get(n.id())||n.position());
      this.routeLinks();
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
    if(!this.inspector.hidden&&this.inspector.offsetLeft>0)
      map.style.setProperty('--panel-edge',this.inspector.offsetLeft+'px');
    map.style.setProperty('--nav-edge',Math.ceil(nav.bottom)+'px');
    this.formEdge=Math.max(45,Math.min(this.el.clientHeight*.48,this.el.clientHeight-form.top));
    map.style.setProperty('--form-edge',this.formEdge+'px');
    this.lastWidth=this.el.clientWidth;this.lastHeight=this.el.clientHeight;
    const rect=this.el.getBoundingClientRect(),d=Math.min(2,devicePixelRatio);
    for(const canvas of [this.pulse,this.dust]){
      const w=Math.round(rect.width*d),h=Math.round(rect.height*d);
      if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
      canvas.getContext('2d').setTransform(d,0,0,d,0,0);
    }
    if(!same)this.paintBackground();this.drawOnce();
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
  // Расчёт в экранных пикселях общий для отрисовки, подписей и затемнения линий.
  disc(n,z){
    const id=n.id(),hub=n.hasClass('hub')||n.data('role')==='answer',mark=n.hasClass('current');
    const shape=clamp(Math.sqrt(z/.58),.16,1),member=this.atlas?.sections.has(id);
    const reveal=clamp((z-.82)/.56,0,1);
    const r=hub?clamp(11.6+z*1.55,12,15):member?7+reveal*6:
      (['hit','knowledge','edition'].includes(n.data('role'))?3.85:2.6)*(1-reveal)+12*reveal;
    return mark?Math.max(13,r*1.04):r*shape*(this.fast&&!member?.53+.47*clamp(z/.31,0,1):1);
  }
  glyph(ctx,name,r,tint){
    if(!Object.hasOwn(icons,name))name='document';
    if(!this.glyphs.has(name))this.glyphs.set(name,new Path2D(icons[name]));
    const k=r/19.5;
    ctx.save();ctx.scale(k,k);ctx.translate(-12,-12);
    ctx.lineWidth=r<11?2.05:1.67;ctx.lineJoin='round';ctx.lineCap='round';ctx.strokeStyle=tint;
    ctx.stroke(this.glyphs.get(name));ctx.restore();
  }
  paint(t){
    this.frame=0;
    if(!this.cy||this.cy.destroyed()||document.hidden||this.view.querySelector(".overlay:not([hidden]) .paper.spread")||!this.el.clientWidth)return;
    if(this.styleName!=='sky'){this.edition.paint(t);return;}
    if(this.motion&&!this.labelsDirty&&t-this.last<33){this.drawOnce();return;}
    this.last=t;
    const inset=Math.max(45,Math.min(this.el.clientHeight*.48,this.el.clientHeight-this.view.querySelector('.compose').getBoundingClientRect().top));
    if(Math.abs(this.formEdge-inset)>.9){
      this.formEdge=inset;this.el.closest('.atlasMap').style.setProperty('--form-edge',inset+'px');this.labelsDirty=true;
    }
    if(this.labelsDirty)this.layoutCaptions();
    const c=this.colors||this.theme(),ctx=this.pulse.getContext('2d'),w=this.el.clientWidth,h=this.el.clientHeight;
    ctx.clearRect(0,0,w,h);
    const clock=this.motion?t*.001:0,cy=this.cy,z=cy.zoom();
    const pinned=this.pinned(),target=pinned||this.hover;
    const active=cy.getElementById(target||this.active||'none');
    const focused=!!active.length;
    if(this.fast)this.denseLinks(ctx,cy,z,active.id()||'',w,h);
    const visible=cy.nodes().filter(n=>{const p=n.renderedPosition();return p.x>-130&&p.y>-130&&p.x<w+130&&p.y<h+130;});
    const tone=n=>n.data('stage')==='consent'||n.data('tone')==='warn'?this.amber:n.data('tone')==='change'?c.change:this.atlas?.tint?.get(n.id())||(n.data('role')==='answer'?'#bdd6ff':this.atlas?.zone.get(n.id())?.color||c.spot);
    // Описание удерживает тороид на выбранном узле даже во время перемещения и масштабирования.
    // Без открытой карточки работает только наведение, и колесо его сбрасывает.
    if(c.sky&&target&&focused&&(pinned||this.nextZoom==null)){
      const {x,y}=active.renderedPosition();
      const start=(pinned?this.pinnedAt:this.arrived)??t;
      const reveal=this.motion?1-(1-clamp((t-start)/255,0,1))**3:1;
      const size=clamp(Math.min(w,h)*.145*Math.sqrt(z),Math.min(68,w*.157),Math.min(155,Math.min(w,h)*.198));
      if(x>-size*1.3&&y>-size*1.3&&x<w+size*1.3&&y<h+size*1.3)
        AtlasPrint.orbit(ctx,clock*.18,x,y,size*(.81+.19*reveal),reveal,-.15,.28,clamp(size/183,.44,.75));
    }
    let i=0;
    const lights=this.fast?this.routes.lights:focused?cy.edges('.path'):cy.edges().slice(0,65);
    for(const item of lights){
      const e=this.fast?item.e:item;
      if(i++>58||e.hasClass('quiet')||!focused&&e.hasClass('remote'))continue;
      const a=e.source().renderedPosition(),b=e.target().renderedPosition();
      const controls=this.fast?[{x:item.cx*z+cy.pan().x,y:item.cy*z+cy.pan().y}]:e.renderedControlPoints();
      const q=(clock*(.078+.018*(i%5))+i*.184)%1;
      const p=controls?.[0]||{x:(a.x+b.x)*.5,y:(a.y+b.y)*.5};
      let x,y;
      if(controls?.length===2){
        const c=controls[1],m={x:(p.x+c.x)*.5,y:(p.y+c.y)*.5};
        const [u,r,v,t]=q<.5?[a,p,m,2*q]:[m,c,b,2*q-1];
        x=u.x*(1-t)**2+2*r.x*t*(1-t)+v.x*t*t;
        y=u.y*(1-t)**2+2*r.y*t*(1-t)+v.y*t*t;
      }else{
        x=a.x*(1-q)**2+2*p.x*q*(1-q)+b.x*q*q;
        y=a.y*(1-q)**2+2*p.y*q*(1-q)+b.y*q*q;
      }
      if(x<0||x>w||y<0||y>h)continue;
      ctx.globalAlpha=Math.sin(q*Math.PI)*(e.hasClass('path')?.92:.66);
      ctx.fillStyle=c.sky?'#c2d9ff':c.spot;
      ctx.beginPath();ctx.arc(x,y,e.hasClass('path')?1.8:1.04,0,Math.PI*2);ctx.fill();
    }
    if(this.guides?.length){
      ctx.save();ctx.lineWidth=.8;
      for(const {x,y,ex,ey,col,away} of this.guides){
        ctx.strokeStyle=col||c.spot;ctx.globalAlpha=away?.17:.59;
        ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(ex,ey);ctx.stroke();
      }
      ctx.restore();
    }
    let idx=0;
    for(const n of visible){
      const {x,y}=n.renderedPosition();
      const answer=n.data('role')==='answer',hub=n.hasClass('hub')||answer,mark=n.hasClass('current');
      const born=this.born.get(n.id());
      let intro=born?Math.min(1,(t-born)/850):1;
      if(intro<=0)continue;
      if(intro>=1)this.born.delete(n.id());
      const amount=(mark?1:this.underText?.has(n.id())?.42:n.hasClass('quiet')?.38:1)*intro;
      const col=tone(n),radius=this.disc(n,z)*intro;
      const symbol=radius>8.4||mark,paused=n.data('stage')==='consent',waiting=n.data('pending');
      const wave=clock*.98+(idx++)*1.71;
      ctx.save();ctx.translate(x,y);
      const circle=r=>{ctx.beginPath();ctx.arc(0,0,r,0,Math.PI*2);};
      // Перед отрисовкой знака гасим линии под ним, в том числе у приглушённых соседей.
      ctx.globalAlpha=1;circle(radius+.55);ctx.fillStyle='#101729';ctx.fill();
      if(this.fast&&z<.25&&!mark&&!waiting&&intro===1){
        ctx.globalAlpha=(answer?.96:hub?.66:.82)*amount;ctx.fillStyle=col;ctx.fill();ctx.restore();continue;
      }
      if(amount>.44&&(mark||hub||radius>=2.6)){
        const size=mark?49:hub?radius*2.32:radius*2.85;
        const g=ctx.createRadialGradient(0,0,0,0,0,size);
        g.addColorStop(0,col);g.addColorStop(1,'rgba(49,83,200,0)');
        ctx.globalAlpha=(hub?.36:.25)*amount;ctx.fillStyle=g;ctx.fillRect(-size,-size,size*2,size*2);
        if(answer||!symbol){
          circle(radius+Math.min(4.3,radius*.87));
          ctx.globalAlpha=.22*amount;ctx.fillStyle=col;ctx.fill();
        }
      }
      if(n.id()===this.linked||waiting||intro<1){
        ctx.strokeStyle=n.id()===this.linked?c.change:col;
        ctx.lineWidth=n.id()===this.linked?1.7:1.18;
        ctx.globalAlpha=.88*amount;
        const a=paused?0:wave*1.42,r=radius+5+(1-intro)*17;
        if(paused)ctx.setLineDash([3,4]);
        ctx.beginPath();ctx.arc(0,0,r,a,a+(paused||!waiting?2:1.22)*Math.PI);ctx.stroke();ctx.setLineDash([]);
      }
      ctx.globalAlpha=1;circle(radius);ctx.fillStyle='#121b31';ctx.fill();
      ctx.globalAlpha=amount;
      if(answer||!symbol||paused){
        ctx.fillStyle=col;ctx.fill();
      }else{
        ctx.strokeStyle=col;ctx.globalAlpha=amount*(mark?.93:.55);ctx.lineWidth=.95;ctx.stroke();
      }
      if(symbol){
        ctx.globalAlpha=amount;
        this.glyph(ctx,paused?'pause':n.data('glyph'),radius,answer||paused?'#152644':n.data('role')==='query'?'#edf5ff':col);
      }
      ctx.restore();
    }
    ctx.globalAlpha=1;
    if(this.motion)this.drawOnce();
  }
  destroy(){
    clearTimeout(this.resumeSync);clearTimeout(this.formTimer);clearTimeout(this.widthTimer);
    this.dropBranch(true);cancelAnimationFrame(this.settling);
    cancelAnimationFrame(this.placement);this.remember();clearTimeout(this.saveTimer);cancelAnimationFrame(this.frame);this.ro.disconnect();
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
    this.view.classList.remove('libraryBoard');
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
    this.links=[];this.lastZoom=0;this.model=null;this.byId=new Map();
    this.notes=new Map();this.owner=new Map();
    this.projection=null;this.positions=null;this.paths=[];
  }
  arrange(model){
    const b=this.board,cy=b.cy,print=b.styleName==='print',small=cy.width()<640;
    const fixed=b.saved.positions||{};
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
      return p&&Number.isFinite(p.x)&&Number.isFinite(p.y)?{x:p.x,y:p.y}:null;
    };
    this.owner=new Map();
    for(const n of entries){overview.add(n.id);order.set(n.id,sequence.get(n.id));}
    for(const n of entries){
      const direct=(near.get(n.id)||[]).filter(e=>!overview.has(e.id)&&!this.byId.get(e.id).activity&&rank(e)<7);
      const answers=direct.filter(e=>e.kind==='ответ').sort((a,b)=>this.byId.get(a.id).pass-this.byId.get(b.id).pass);
      const first=direct.find(e=>['на проверке','опубликовано','предыдущая версия','снято с публикации'].includes(e.kind))||direct[0];
      for(const e of answers.length?answers:first?[first]:[]){
        this.owner.set(e.id,n.id);overview.add(e.id);order.set(e.id,sequence.get(n.id));
      }
    }
    let index=entries.length;
    for(const n of model.nodes)if(!order.has(n.id))order.set(n.id,++index);
    for(const [id,el] of this.items)if(!this.byId.has(id)){el.remove();this.items.delete(id);}
    this.links=model.edges.filter(x=>this.byId.has(x.from)&&this.byId.has(x.to));
    this.details=null;
    return AtlasPlacement.paper(this,model,stored);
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
    for(const id of this.byId.keys()){
      const n=cy.getElementById(id);if(!n.length)continue;
      const extra=this.extras.get(id);
      const [w,h]=extra?[extra.w,extra.h]:this.bounds(n.data()),p=n.position();
      x1=Math.min(x1,p.x-w*.55);x2=Math.max(x2,p.x+w*.55);
      y1=Math.min(y1,p.y-h*.55);y2=Math.max(y2,p.y+h*.55);
    }
    if(!Number.isFinite(x1))return;
    const top=H<560?78:Math.max(108,H*.142),bottom=Math.min(H-(W<741?197:Math.max(167,H*.198)),b.view.querySelector('.compose').getBoundingClientRect().top-25);
    const available=Math.max(104,bottom-top),wide=W-(W<640?26:W*.11);
    let z=clamp(Math.min(wide/(x2-x1),available/(y2-y1)),cy.minZoom(),1.08);
    let cx=(x1+x2)*.5*z,cy0=(y1+y2)*.5*z;
    // В плотном оглавлении малая метка занимает место листа, её центр не смещается.
    if(b.large()&&z<.275){b.move(z,{x:W*.5-cx,y:(top+bottom)*.5-cy0},animate?524:0);return;}
    // У остальных подписей при отдалении остаётся минимальный размер в пикселях.
    for(let i=0;i<4;i++){
      const frame=AtlasPlacement.paperOverview(this,z);if(!frame)break;
      let l=Infinity,t=Infinity,r=-Infinity,d=-Infinity;
      for(const [id,p] of frame.points){
        const [w,h]=frame.dimensions.get(id).size;
        l=Math.min(l,p.x-w/2);t=Math.min(t,p.y-h/2);r=Math.max(r,p.x+w/2);d=Math.max(d,p.y+h/2);
      }
      cx=(l+r)*.5;cy0=(t+d)*.5;
      const k=Math.min((W-20)/(r-l),available/(d-t));
      if(k>=.999||i===3||z<=cy.minZoom())break;
      z=Math.max(cy.minZoom(),z*k*.966);
    }
    b.move(z,{x:W*.5-cx,y:(top+bottom)*.5-cy0},animate?524:0);
  }
  locate(id){this.picked=id;this.details=null;}
  build(n,point=false){
    const b=this.board,x=b.at(n.data()),id=x.id,hub=!!x.activity,k=this.order.get(id);
    const make=(tag,cls,value)=>{const a=document.createElement(tag);a.className=cls;if(value!=null)a.textContent=value;return a;};
    const el=make('button','edition'+(hub?' hub':' leaf'));
    el.type='button';el.dataset.nodeId=id;el.dataset.tone=x.tone;el.dataset.role=x.role;
    const full=AtlasPrint.compact(x.title||x.name||x.relation||'Материал');
    const title=AtlasPrint.cut(hub||x.ext||x.role==='web'?full:AtlasPrint.title(full),this.small?50:84);
    el.setAttribute('aria-label',full);if(title!==full)el.dataset.hint=full;
    const description=AtlasPrint.describe(x),kind=description.label;
    if(AtlasPrint.format(x))el.classList.add('isFile');
    const tag=String(k).padStart(2,'0');
    el.dataset.index=hub?(x.role==='change'?'Δ ':'№ ')+tag:x.role==='answer'?'↳ '+tag+(x.passCount>1?'·'+x.pass:''):x.ext?String(x.ext).toUpperCase().slice(0,5):'§ '+tag;
    el.dataset.hint=full;
    el.addEventListener('pointermove',ev=>{if(!b.branch&&!b.nextZoom&&!ev.buttons&&ev.pointerType!=='touch'&&b.hover!==id){b.hover=id;b.highlight();}});
    el.addEventListener('pointerleave',()=>{if(b.hover===id){b.hover=null;b.highlight();}});
    b.wireDrag(el,n);
    this.items.set(id,el);b.captions.append(el);
    // В общем виде значок остаётся настоящей кнопкой с полным названием и тем же жестом.
    if(point){el.minimal=true;return el;}
    const label=make('span','editionName'),heading=make('strong','',title);
    el.dataset.symbol=x.glyph||'document';
    const glyph=make('span','editionGlyph');
    glyph.setAttribute('aria-hidden','true');glyph.innerHTML=icon(x.stage==='consent'?'pause':x.glyph||'document');
    if(hub&&(x.warn||x.pending||x.op==='delete')){
      const notice=make('span','editionMark');notice.innerHTML=icon(x.stage==='consent'?'pause':x.pending?'clock':x.stage==='protected'?'lock':x.op==='delete'?'tray':'alert');
      heading.prepend(notice);
    }
    if(hub){
      const mark=make('span','editionNo',this.print?kind+' / '+tag:'');
      mark.prepend(glyph);label.append(mark);
    }
    if(!hub){
      if(x.role==='answer'){
        const head=make('span','answerNo');
        head.append(glyph,make('span','',x.passCount>1?kind:kind+' / '+tag));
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
        AtlasPrint.plate(cover,x.sample?.ext?{...x.sample,title:x.sample.name,role:'hit'}:{...x,index},(k-1)%3,true);
        el.append(cover);el.plate=cover;
      }
      if(!this.print)el.style.setProperty('--tilt',[-4,3.8,1.3,-2.5][(k-1)%4]+'deg');
    }else if(!this.print)el.style.setProperty('--tilt',[-1.85,1.25,-.6,2.4,-1.3][(k-1)%5]+'deg');
    const when=x.created?new Date(x.created):null;
    const stamp=when&&Number.isFinite(+when)?when.toLocaleString('ru-RU',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}):'';
    const file=x.role==='edition',state=x.stage==='review'?'На проверке':file?(x.current?'Действующая':'В истории'):null;
    const caption=hub?stamp:x.role==='web'?AtlasPrint.hostname(x.url):x.sample?.name||state|| (x.through>x.line?'Строки '+x.line+'–'+x.through:x.line?'Строка '+x.line:kind);
    label.append(heading);if(caption&&x.role!=='answer')label.append(make('small','',caption));
    const excerpt=description.info;
    if(excerpt&&excerpt!==caption&&x.role!=='answer')label.append(make('span','editionExtract',excerpt));
    if(x.role==='answer'){
      const related=(this.near.get(id)||[]).map(e=>this.byId.get(e.id)).filter(i=>!i.activity&&i.role!=='answer');
      if(related.length){
        const line=make('span','editionFoot');
        for(const g of related.slice(0,4)){
          const note=this.extras.get(g.id)?.number??this.order.get(g.id);
          const ref=make('span','',this.print?'['+note+']':AtlasPrint.cut(g.sample?.name||AtlasPrint.title(g.title),21));
          ref.dataset.ref=g.id;
          ref.title=g.title;line.append(ref);
        }
        label.append(line);
      }
    }
    el.append(label,make('span','editionPin'));
    const [width,height]=this.bounds(x);el.style.width=width+'px';el.style.height=height+'px';
    return el;
  }
  project(){
    const b=this.board,cy=b.cy,z=cy.zoom(),pan=cy.pan(),W=cy.width(),H=cy.height();
    const positions=this.positions=new Map(),quality=b.scaleLevel;
    const compact=quality<2,smallest=z<.38,shown=new Set();
    const overview=AtlasPlacement.paperOverview(this,z);
    // Вне кадра сохраняются якоря. Нить пересекает границу окна даже без обеих карточек в окне.
    for(const [id,raw] of this.byId){
      const n=cy.getElementById(id);if(!n.length)continue;
      const p=n.position(),insert=this.extras?.get(id),s=n.data();
      const q=overview?.points.get(id),extent=overview?.dimensions.get(id);
      const x=pan.x+(q?q.x:p.x*z),y=pan.y+(q?q.y:p.y*z);
      const [w0,h0]=extent?[extent.w,extent.h]:insert?[insert.w,insert.h]:this.bounds(s);
      const scale=extent?.ratio||Math.min(z,insert?1.34:this.print?1.09:1.04);
      const growth=insert?clamp((z-1.38)/1.12,0,1):clamp((z-1.16)/1.3,0,1);
      const w=w0*(1+growth*(insert?.46:this.print?.49:.44)),h=h0*(1+growth*(insert?.81:this.print?.42:.4));
      const right=(this.print||this.small)===!!s.activity,edge=right?'right':'left';
      const tone=s.tone==='warn'?b.amber:s.tone==='change'?b.colors.change:b.colors.spot;
      const item={cx:x,cy:y,w:w*scale,h:h*scale,tilt:0,edge,tone,insert:!!insert,anchor:insert?.source,
        x:x+(right?1:-1)*w*scale/2,y};
      item.point=!!extent?.compact;
      if(item.point){item.w=extent.dot;item.h=extent.dot;item.x=x;item.y=y;}
      positions.set(id,item);
      if(b.fast&&item.point&&extent.ink){
        item.dot=true;item.type=extent.type;item.tone=s.tone==='warn'?b.amber:s.tone==='change'?b.colors.change:extent.ink;
        continue;
      }
      if(x+item.w*.65<0||y+item.h*.68<0||x-item.w*.65>W||y-item.h*.68>H)continue;
      if(insert&&!insert.section&&z<.185&&(!b.atlas||this.byId.size>2300)){item.dot=true;continue;}
      const a=b.at(s);
      let el=this.items.get(id);
      const refs=a.role==='answer'?(this.near.get(id)||[]).slice(0,9).map(e=>[e.id,this.extras.get(e.id)?.number,this.byId.get(e.id)?.title].join(':')).join('/'):'';
      const version=[a.title,a.tone,a.stage,a.line,a.through,a.name,a.excerpt,a.count,a.cover,a.sample?.name,a.sample?.cover,a.git,a.outline,a.current,a.ext,a.relation,this.order.get(id),a.passCount,refs].join('|');
      const first=!el;
      if(el&&(el.signature!==version||el.minimal&&!item.point)){el.remove();this.items.delete(id);el=null;}
      if(!el){el=this.build(n,item.point);el.signature=version;}
      el.hidden=false;shown.add(id);
      el.classList.toggle('interleaf',!!insert);
      el.classList.toggle('regionHeading',!!insert?.section&&!item.point);
      if(b.atlas){
        const index=b.atlas.repeated.get(id);
        const group=extent?.copies>1?' ×'+extent.copies:index?' · '+index:'';
        el.dataset.glance=(a.role==='answer'?(a.catalogue?'Обзор':'Ответ'):AtlasPrint.cut(a.title||a.name||'',group?21:29))+group;
        if(insert?.section){
          const family=b.atlas.zone.get(id);
          el.dataset.region=b.active&&family?.heads.length>1?a.title:family?.name||a.title;
        }
      }
      if(insert){
        el.dataset.note=String(insert.number);
        el.style.setProperty('--tilt',this.print?'0deg':(-2.4+((insert.number*7)%11)*.49)+'deg');
        el.classList.toggle('token',z<.57);
      }
      el.classList.toggle('pointOnly',item.point);
      el.classList.toggle('overviewSize',smallest);
      el.classList.toggle('originPoint',id===b.linked);
      const set=(key,v)=>{if(el.style[key]!==v)el.style[key]=v;};
      set('width',(item.point?item.w/scale:w)+'px');set('height',(item.point?item.h/scale:h)+'px');set('left',x+'px');set('top',y+'px');set('scale',String(scale));
      el.style.setProperty('--unit',String(clamp(1/scale,.79,2.4)));
      el.style.setProperty('--ratio',String(clamp(1/scale,1,5)));
      el.classList.toggle('quiet',n.hasClass('quiet'));el.classList.toggle('peek',n.hasClass('current'));
      el.classList.toggle('compact',compact);el.classList.toggle('tiny',quality===0);
      if(el.dataset.detail!==String(quality))el.dataset.detail=String(quality);
      if(el.getAttribute('aria-pressed')!==String(id===b.active))el.setAttribute('aria-pressed',String(id===b.active));
      el.dataset.side=edge;
      if(!item.point&&!smallest&&(!insert||quality===3)&&el.plate?.dataset.preview&&!el.plate.dataset.cover){
        AtlasPrint.picture(el.plate,el.plate.dataset.preview);
      }
      item.tilt=(parseFloat(el.style.getPropertyValue('--tilt'))||0)*Math.PI/180;
      const sign=(right?1:-1)*item.w*.5;
      item.x=x+sign*Math.cos(item.tilt);item.y=y+sign*Math.sin(item.tilt);
      if(item.point){item.x=x;item.y=y;}
      if(first&&b.motion&&!b.nextZoom&&this.byId.size<120)AtlasPrint.animate(el,this.print?[{opacity:0},{opacity:1}]:
        [{opacity:.25,translate:'-50% -46%',rotate:'2deg'},{opacity:1,translate:'-50% -50%'}],{duration:280,fill:'backwards'});
    }
    for(const [id,a] of this.items)if(!shown.has(id))a.hidden=true;
    this.connect(shown);
    b.labelsDirty=false;
  }
  port(u,v,force){
    if(u.dot||u.point)return u;
    const dx=v.cx-u.cx,dy=v.cy-u.cy;
    const gx=Math.abs(dx)-(u.w+v.w)/2,gy=Math.abs(dy)-(u.h+v.h)/2;
    const horizontal=gx>0&&gy<=0||!(gx<=0&&gy>0)&&Math.abs(dx)*u.h>=Math.abs(dy)*u.w;
    const edge=force||(horizontal?dx>0?'right':'left':dy>0?'bottom':'top');
    if(edge===u.edge)return u;
    const a=edge==='right'?u.w/2:edge==='left'?-u.w/2:0,c=edge==='bottom'?u.h/2:edge==='top'?-u.h/2:0;
    return {edge,tone:u.tone,x:u.cx+a*Math.cos(u.tilt)-c*Math.sin(u.tilt),y:u.cy+a*Math.sin(u.tilt)+c*Math.cos(u.tilt)};
  }
  // Координаты линий нужны один раз на изменение геометрии. Анимация
  // и подсветка используют тот же путь и фактические точки входа.
  connect(shown){
    const b=this.board,positions=this.positions,paths=this.paths=[];
    this.lines=null;
    const curve=AtlasPlacement.curves(b.atlas,id=>{
      const p=positions.get(id);return p&&{x:p.cx,y:p.cy};
    });
    // У дуги с двумя видимыми концами должен оставаться видимым и изгиб.
    const W=b.cy.width(),H=b.cy.height();
    const top=Math.min(H*.3,(b.view.querySelector('.head')?.getBoundingClientRect().bottom||65)+18);
    const bottom=Math.max(H*.66,(b.view.querySelector('.compose')?.getBoundingClientRect().top||H)-18);
    const check=this.links.length<=165&&positions.size<=78;
    const cards=check?[...positions.values()].filter(q=>!q.point&&!q.dot):[];
    for(const p of cards){p.cos=Math.cos(p.tilt);p.sin=Math.sin(p.tilt);}
    const masks={left:1,right:2,top:4,bottom:8};
    const mark=(p,side)=>{if(!p.point&&!p.dot)p.ports=(p.ports||0)|masks[side];};
    const obstructed=({v,u,a,c},start,end)=>{
      const steps=Math.max(26,Math.min(72,Math.ceil((Math.abs(u.x-v.x)+Math.abs(u.y-v.y))/7)));
      let score=0;
      for(let k=1;k<steps;k++){
        const t=k/steps,s=1-t,m=s*s*s,n=3*s*s*t,h=3*s*t*t,j=t*t*t;
        const x=m*v.x+n*a.x+h*c.x+j*u.x,y=m*v.y+n*a.y+h*c.y+j*u.y;
        for(const p of cards){
          const dx=x-p.cx,dy=y-p.cy,pad=p===start||p===end?-.8:3;
          if(Math.abs(dx*p.cos+dy*p.sin)<p.w*.5+pad&&Math.abs(dy*p.cos-dx*p.sin)<p.h*.5+pad){score++;break;}
        }
      }
      return score;
    };
    for(const e of this.links){
      const start=positions.get(e.from),end=positions.get(e.to);
      if(!start||!end)continue;
      const primary=this.owner.get(e.to)===e.from||this.owner.get(e.from)===e.to;
      const weak=['ссылается','сходство','предложение'].includes(e.kind);
      const change=/опубликовано|редакци|предыдущая/.test(e.kind);
      const connect=(from,to,lift=0)=>{
        const v=this.port(start,end,from),u=this.port(end,start,to);
        const dx=u.x-v.x,dy=u.y-v.y,length=Math.hypot(dx,dy);
        const bend=lift||clamp(length*.42,Math.min(9,length*.37),135);
        const ctrl=(p,q,side,port)=>{
          if(!port&&(p.dot||p.point))return {x:p.x+(q.x-p.x)*.32,y:p.y+(q.y-p.y)*.32};
          const edge=port||p.edge;
          const arc=this.print||lift?0:(side%2?1:-1)*Math.min(24,length*.115);
          return {x:p.x+(edge==='right'?bend:edge==='left'?-bend:arc),
            y:p.y+(edge==='bottom'?bend:edge==='top'?-bend:arc)};
        };
        const route=!from&&curve?.(e.kind,e.from,e.to,v,u);
        const a=route?.[0]||ctrl(v,u,paths.length,from),c=route?.[1]||ctrl(u,v,paths.length+1,to);
        if(v.x>=0&&u.x>=0&&v.x<=W&&u.x<=W&&v.y>=top&&u.y>=top&&v.y<=bottom&&u.y<=bottom){
          for(const k of [a,c]){
            k.x=clamp(k.x,8,W-8);
            k.y=clamp(k.y,top,bottom);
          }
        }
        return {v,u,a,c,length};
      };
      let path=connect();
      if(check&&cards.length){
        const hits=obstructed(path,start,end);
        if(hits){
          let cost=hits*500+path.length;
          const dx=end.cx>start.cx,dy=end.cy>start.cy;
          const x=dx?'right':'left',xx=dx?'left':'right',y=dy?'bottom':'top',yy=dy?'top':'bottom';
          const variants=[[x,xx],[y,yy],[x,yy],[y,xx]];
          for(const side of ['top','bottom','left','right']){
            const span=Math.min(198,Math.max(35,path.length*.61));
            variants.push([side,side,span*.59],[side,side,span],[side,side,span*1.55]);
          }
          for(const [a,c,d] of variants){
            const candidate=connect(a,c,d);
            const {v,u,a:q,c:r}=candidate;
            const detour=Math.hypot(q.x-v.x,q.y-v.y)+Math.hypot(q.x-r.x,q.y-r.y)+Math.hypot(r.x-u.x,r.y-u.y);
            const penalty=obstructed(candidate,start,end)*490+candidate.length*.61+detour*.39+(d||0)*.67;
            if(penalty<cost){cost=penalty;path=candidate;}
          }
        }
      }
      mark(start,path.v.edge);mark(end,path.u.edge);
      paths.push({e,primary,weak,change,...path});
    }
    // Со стороны, с которой нет рёбер, не показываем ложный контакт.
    for(const id of shown){
      const p=positions.get(id),el=this.items.get(id);
      if(p.point||p.dot||el.ports===(p.ports||0))continue;
      el.ports=p.ports||0;
      const pins=el.pins??=[...el.querySelectorAll('.editionPin')];
      let n=0;
      el.classList.toggle('pinLeft',!!(el.ports&1));el.classList.toggle('pinRight',!!(el.ports&2));
      for(const [side,flag] of Object.entries(masks)){
        if(!(flag&el.ports))continue;
        if(!pins[n]){
          const dot=document.createElement('span');dot.className='editionPin';el.append(dot);pins.push(dot);
        }
        const pin=pins[n++];pin.hidden=false;pin.dataset.port=side;
        pin.style.left=side==='left'?'0':side==='right'?'100%':'50%';
        pin.style.top=side==='top'?'0':side==='bottom'?'100%':'50%';
      }
      while(n<pins.length)pins[n++].hidden=true;
    }
  }
  // Статичная часть печатной схемы и стола перерисовывается только при
  // смене проекции или подсветки. Каждая связь сохраняет оба своих порта.
  threads(ctx,W,H,target,t){
    const b=this.board,z=b.cy.zoom(),width=b.pulse.width,height=b.pulse.height;
    if(!this.lines||this.lines.target!==target||this.lines.width!==width||this.lines.height!==height){
      const sheet=this.backdrop??=document.createElement('canvas');
      if(sheet.width!==width||sheet.height!==height){sheet.width=width;sheet.height=height;}
      const c=sheet.getContext('2d'),batches=new Map(),sparks=[],dots=new Map();
      c.setTransform(width/W,0,0,height/H,0,0);c.clearRect(0,0,W,H);c.lineCap='round';
      const near=clamp((z-.025)/.36,0,1),theme=this.print?['#986647','#956042','#b54519']:['#5b78bc','#4867c3','#205bec'];
      let paintCount=0;
      for(const line of this.paths){
        const {e,primary,weak,change,v,u,a,c:handle}=line;
        const focus=target&&(e.from===target||e.to===target);
        const strength=focus?4:change?3:primary?2:e.kind==='раздел'||e.kind==='материал'?1:0;
        const color=change?b.colors.change:focus?b.colors.spot:theme[Math.min(2,strength)];
        const key=strength+color+(weak&&z>.1?'s':'');
        if(!batches.has(key))batches.set(key,{path:new Path2D(),color,strength,dash:weak&&z>.1});
        const p=batches.get(key).path;
        p.moveTo(v.x,v.y);p.bezierCurveTo(a.x,a.y,handle.x,handle.y,u.x,u.y);
        if(sparks.length<6&&(focus||!target&&strength>0&&!weak)&&Math.hypot(u.x-v.x,u.y-v.y)>28&&
           Math.min(u.x,v.x)<W&&Math.min(u.y,v.y)<H&&Math.max(u.x,v.x)>0&&Math.max(u.y,v.y)>0)sparks.push(line);
        paintCount++;
      }
      for(const {path,color,strength,dash} of [...batches.values()].sort((l,r)=>l.strength-r.strength)){
        c.globalAlpha=target?(strength===4?.94:.07):[.13+near*.22,.26+near*.38,.47+near*.38,.69,.96][strength];
        c.strokeStyle=color;c.lineWidth=[.71,.82,.94,1.1,1.63][strength]+.22*near;
        c.setLineDash(dash?[2.7,4]:[]);c.stroke(path);
      }
      c.globalAlpha=1;c.globalCompositeOperation='destination-out';c.fillStyle='#000';
      for(const [id,p] of this.positions){
        if(p.dot){
          if(p.cx<-8||p.cy<-8||p.cx>W+8||p.cy>H+8)continue;
          const tone=p.tone,dim=target&&target!==id&&!this.near.get(target)?.some(l=>l.id===id);
          const key=tone+'-'+Number(dim||0);
          if(!dots.has(key))dots.set(key,{tone,path:new Path2D(),dim});
          const dot=dots.get(key).path;
          const r=(p.type===0?1.12:p.type===1?.94:.83)*.5*clamp(p.w,2.55,5.5);
          if(p.type===1&&this.print){dot.moveTo(p.cx+r,p.cy);dot.arc(p.cx,p.cy,r,0,Math.PI*2);}
          else dot.rect(p.cx-r,p.cy-r*(this.print?.9:.75),2*r,r*(this.print?1.8:1.5));
        }else if(!p.point){
          c.save();c.translate(p.cx,p.cy);c.rotate(p.tilt);
          c.beginPath();c.roundRect(-p.w*.5,-p.h*.5,p.w,p.h,this.print?0:9);c.fill();c.restore();
        }
      }
      c.globalCompositeOperation='source-over';
      for(const {tone,path,dim} of dots.values()){
        c.fillStyle=tone;c.globalAlpha=dim?.35:.9;c.fill(path);
      }
      this.lines={width,height,target,sheet,sparks,paintCount};
    }
    this.painted=this.lines.paintCount;
    ctx.drawImage(this.lines.sheet,0,0,W,H);
    if(!b.motion||!this.lines.sparks.length)return;
    let i=0;
    for(const {v,u,a,c} of this.lines.sparks){
      const k=(t/5050+.19*i++)%1,l=1-k;
      const point=f=>l*l*l*v[f]+3*l*l*k*a[f]+3*l*k*k*c[f]+k*k*k*u[f];
      ctx.globalAlpha=Math.sin(k*Math.PI)*.79;ctx.fillStyle=b.colors.spot;
      ctx.beginPath();ctx.arc(point('x'),point('y'),1.61,0,Math.PI*2);ctx.fill();
    }
    b.drawOnce();
  }
  paint(t){
    const b=this.board;if(!b.colors)return;
    if(!b.labelsDirty&&b.motion&&t-b.last<27){b.drawOnce();return;}
    if(b.labelsDirty||!this.positions)this.project();
    b.last=t;
    const ctx=b.pulse.getContext('2d'),W=b.el.clientWidth,H=b.el.clientHeight;
    ctx.clearRect(0,0,W,H);ctx.save();ctx.lineCap='round';
    const target=b.hover||b.active;let i=0,sparks=0;
    if(b.fast){this.threads(ctx,W,H,target,t);ctx.restore();return;}
    this.painted=0;
    const z=b.cy.zoom(),dense=z<(b.atlas?.groups.length ? .7 : .42)&&this.links.length>96;
    const far=dense&&this.links.length>950&&z<.22;
    for(const {e,primary,weak,change,v,u,a,c,length} of this.paths){
      const focus=target===e.from||target===e.to;
      ctx.globalAlpha=focus?.97:target?.13:weak?far?.049:dense?.089:.31:change?.71:primary?.89:
        b.atlas&&e.kind==='раздел'?.55:far?.135:dense?(b.atlas?.20:.32):.53;
      ctx.strokeStyle=change?b.colors.change:v.tone;ctx.lineWidth=focus?1.75:change||primary?1.21:1;
      ctx.setLineDash(weak&&length>33?[2.9,4.3]:[]);
      ctx.beginPath();ctx.moveTo(v.x,v.y);ctx.bezierCurveTo(a.x,a.y,c.x,c.y,u.x,u.y);ctx.stroke();
      this.painted++;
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
      if(p.dot||p.point)continue;
      ctx.save();ctx.translate(p.cx,p.cy);ctx.rotate(p.tilt);
      ctx.beginPath();ctx.roundRect(-p.w*.5,-p.h*.5,p.w,p.h,this.print?0:10);ctx.fill();ctx.restore();
    }
    ctx.restore();ctx.setLineDash([]);
    for(const [id,p] of this.positions)if(p.dot){
      ctx.fillStyle=p.tone;ctx.globalAlpha=target&&target!==id?.48:.95;
      ctx.beginPath();ctx.roundRect(p.cx-2.2,p.cy-2.35,4.4,4.7,this.print?.7:1.2);ctx.fill();
    }
    ctx.restore();if(sparks)b.drawOnce();
  }
}
window.AtlasBoard=AtlasBoard;
