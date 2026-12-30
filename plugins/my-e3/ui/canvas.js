// Only the drawing surface owns navigation. Each view keeps its camera in model units.
const Studio=(()=>{
  const root=$('#studio'),camera=new Map();
  const titles={...areaNames,states:'Состояния'};
  const sections=[
    ['Устройство',['circuit','apparatus','symbols','terminals','contacts','links','logic','library']],
    ['Библиотека',Atlas.keys],
    ['Симуляция',['states','transfer','scope','time','windows','reserve','faults']],
    ['Электрика',['power','pulse','channels','margins','sensor']],
    ['Оптимизация',['search','trade','outcomes','reasons','comparison','replacement']],
    ['Проект',['overview','ledger','coverage','impact','review','trace']]
  ],recall=new Map();
  const paths={
    assigned:'M3 4H21V20H3ZM3 10H21M9 10V20M12 15L14 17L18 12',
    parts:'M3 4H21V20H3ZM8 4V20M3 10H21M3 15H21',
    glyphs:'M3 3H10V10H3ZM14 3H21V10H14ZM3 14H10V21H3ZM14 14H21V21H14Z',
    kits:'M3 3H9V9H3ZM15 3H21V9H15ZM9 15H15V21H9ZM6 9V12H18V9M12 12V15',
    pick:'M3 4H21L14 12V19L10 21V12Z',
    wiring:'M2 5H9V19H2ZM4 8H7M4 15H7M9 8H16V5H22M9 15H16V18H22',
    feeders:'M5 2V22M5 6H12L16 3M16 6H22M5 13H12L16 10M16 13H22M5 20H12L16 17M16 20H22',
    screening:'M3 4H21V20H3ZM7 4V20M3 10H21M3 15H21M16 4V20',
    checks:'M4 4V20H22M9 4V19M17 4V19M2 14H12L15 7L18 13H22',
    audit:'M3 4H18V10M3 4V19H9M6 8H14M6 12H10M19 18L22 21M20 15a4 4 0 1 1-8 0a4 4 0 1 1 8 0',
    terminals:'M2 7h6m8 0h6M2 17h6m8 0h6M8 3h8v18H8zM8 12h8M11 7h2m-2 10h2',
    contacts:'M2 6h6l6 -3M15 6h7M2 16h6l6 -3m1 3h7M10 7v2m0 2v2m0 4v3',
    links:'M3 3h7v6H3zM14 15h7v6h-7zM6 9v9h8M10 6h8v9',
    scope:'M2 8h5V3h6v5h9M2 20h10v-6h6v6h4M10 1v22',
    windows:'M3 4h3v16H3M21 4h-3v16h3M8 9h7M10 15h6',
    pulse:'M2 17h5l3-12 4 15 3-9h5M3 4h3M18 4h3',
    channels:'M3 4h18v16H3zM9 4v16m6-16v16M3 12h18M6 7v2m6 6v2m6-10v2',
    margins:'M4 4v16h16M7 8h13M7 12h8M7 16h11M17 3v2m0 6v2',
    replacement:'M3 4h7v6H3zM14 14h7v6h-7zM14 6h7m-3-3 3 3-3 3M10 17H3l3-3m-3 3 3 3',
    trade:'M4 3v17h17M8 14h1v1H8zM11 10h1v1h-1zM17 5h1v1h-1zM16 15h1v1h-1z',
    reasons:'M6 7h11a5 5 0 0 1 0 10H8M10 3L6 7l4 4M4 15v5',
    outcomes:'M3 4h18l-7 9v6l-4 2v-8zM8 8h8',
    coverage:'M3 4h18v16H3zM3 9h18M9 4v16m3-6 2 2 4-4',
    impact:'M3 6h7m-7 12h7m0-12v12M10 12h11l-4-4m4 4-4 4',
    apparatus:'M2 7h6m0-4h8v8H8zM16 7h6M2 18h5l7-4m1 4h7',
    symbols:'M3 7h5l7-4m0 4h6M3 17h5m8 0h5M8 17a4 4 0 1 0 8 0a4 4 0 1 0-8 0M9 14l6 6m0-6-6 6',
    circuit:'M3 7h6l6 -4M15 7h6M3 17h6m6 0h6M9 14h6v6H9zM4 7v10M20 7v10',
    search:'M3 10h5v4H3zM16 3h5v4h-5zM16 17h5v4h-5zM8 12h4M16 5h-4v14h4',
    states:'M4 5h16v14H4zM4 10h16M4 15h16M9 5v14M14 5v14',
    transfer:'M3 6h14l-3-3M3 18h14l-3 3M20 9v6M6 10v4m5-4v4m4-4v4',
    time:'M12 3a9 9 0 1 0 .01 0M12 7v5l3 2',
    power:'M14 2L4 14h7l-1 8 10-12h-8z',
    overview:'M3 4h8v7H3zM14 4h7v7h-7zM3 14h8v6H3zM14 14h7v6h-7z',
    logic:'M3 5h6v5H3zM3 14h6v5H3zM16 9h5v6h-5zM9 7h3v10H9m3-5h4',
    ledger:'M6 3h12v18H6zM9 8h6m-6 4h6m-6 4h4',
    comparison:'M12 3v18M4 7h5v10H4zM15 5h5v14h-5z',
    reserve:'M3 7v10M21 7v10M4 12h16M7 9l-3 3 3 3m10-6 3 3-3 3',
    faults:'M12 3L2 20h20zM12 9v5m0 3v.1',
    review:'M5 12l5 5L20 6M3 4h9M3 20h18',
    sensor:'M3 17h6V7h11M3 12h18',
    library:'M4 4v16M9 4v16M14 5l6 14M2 20h20',
    trace:'M4 6h16M4 12h8M4 18h12',
    more:'M5 12h.2m6.7 0h.2m6.7 0h.2',
    info:'M12 3a9 9 0 1 1-.01 0M12 11v5M12 8v.1',
    out:'M5 12h14',in:'M5 12h14M12 5v14',
    fit:'M4 9V4h5m6 0h5v5m0 6v5h-5M9 20H4v-5M9 9h6v6H9z',
    close:'M6 6l12 12M18 6L6 18',
    layers:'M3 5H21V19H3ZM9 5V19M15 5V19M3 12H21',
    paper:'M12 3a9 9 0 1 1-.01 0M12 3v18M9 5v14M6 7v10',
    cross:'M3 12H8M16 12H21M12 3V8M12 16V21M9 9H15V15H9Z',
    back:'M20 12H4l6-6m-6 6 6 6',
    panel:'M3 5h18v14H3zM15 5v14',
    expand:'M4 9V4h5m6 0h5v5m0 6v5h-5M9 20H4v-5'
  };
  const icon=id=>`<svg viewBox="0 0 24 24" aria-hidden="true" class="ic"><path d="${paths[id]||paths.overview}"/></svg>`;
  const tool=(act,ic,tip,caption='',extra='')=>`<button type="button" data-cmd="${act}" title="${H(tip)}" aria-label="${H(tip)}" ${extra}>${icon(ic)}${caption?'<span>'+H(caption)+'</span>':''}</button>`;
  const logo=$('#emblem').innerHTML;
  let opened=false,frame=null,keys=[],model=null,closing=false,was='',gridOn=true,paper=false;
  const applyView=()=>{
    document.documentElement.classList.toggle('paper',paper);
    root.classList.toggle('no-grid',!gridOn);
    const grid=find('[data-cmd="grid"]'),theme=find('[data-cmd="paper"]');
    if(grid)grid.setAttribute('aria-pressed',String(gridOn));
    if(theme)theme.setAttribute('aria-pressed',String(paper))
  };
  const find=s=>root.querySelector(s);
  const available=k=>Atlas.has(k)||Engineering.can(k)&&
    (!!net||['apparatus','symbols','overview','logic','ledger','review','comparison','trace','search','library','sensor','trade','replacement','reasons','outcomes','coverage','impact'].includes(k));
  function tabItem(k,duplicate=false){
    const o=TabOrigin.compact(k),id=duplicate?'':` id="tab-${k}"`;
    return `<button role="tab"${id} aria-controls="panes" type="button" data-do="go" data-key="${k}" aria-selected="${k===tab}" class="tab ${k===tab?'on':''}" data-origin="${o.keys}" aria-description="${H(o.text)}" title="${H(titles[k]+' · '+o.text)}">${icon(k)}<span>${H(titles[k])}</span>${o.mark}</button>`
  }
  function top(){
    const groups=sections.map(([title,ids])=>[title,ids.filter(k=>keys.includes(k))]).filter(([,ids])=>ids.length);
    const [cur,visible]=groups.find(([,ids])=>ids.includes(tab));
    recall.set(cur,tab);
    const activeKey=(title,list)=>list.includes(recall.get(title))?recall.get(title):list[0];
    const categories=groups.map(([title,list])=>`<button type="button" data-do="go" data-key="${activeKey(title,list)}" class="group-button ${cur===title?'on':''}" aria-pressed="${cur===title}">${H(title)}<small>${list.length}</small></button>`).join('');
    const menuBody=groups.map(([title,list])=>`<section><b>${H(title)}</b><div role="tablist" aria-label="${H(title)}">${list.map(k=>tabItem(k,visible.includes(k))).join('')}</div></section>`).join('');
    const sel=Atlas.has(tab)&&tab!=='assigned'?'':C.length?choice('variant',C.map(c=>[c.id,short(c.id)+(c.id===S.leader?'   ✓':'')]),v,'Вариант'):'';
    const status=Atlas.has(tab)&&tab!=='assigned'?Atlas.status():D.draft?'Проект':D.partial?'В работе':!D.current?'Архив':q?names[q.state]||q.state:names[S.status]||'';
    const cls=Atlas.has(tab)&&tab!=='assigned'?'':!D.current||D.partial||D.draft?'warn':tint(q?.state||S.status);
    const full=[D.name,'Ред. '+D.revision,D.build?'Сборка '+D.build:'','MY E3 '+D.version,'24 В DC'].filter(Boolean).join(' · ');
    return `<div class="c-header">
      <button type="button" class="c-logo" data-do="go" data-key="overview" title="${H(full)}" aria-label="Обзор проекта">${logo}<b>MY E3</b></button>
      <nav class="c-groups" aria-label="Группы вкладок">${categories}</nav>
      ${tool('more','overview','Все виды (Ctrl+K)','Все виды','aria-expanded="false" aria-controls="extra-tabs"')}
      ${TabOrigin.legend()}
      <div class="c-user"><span class="c-state ${cls}" title="${H(status)}"><i></i><span>${H(status)}</span></span>${sel}
      ${tool('panel','panel','Свойства и расчёты (I)','','aria-pressed="'+opened+'"')}</div></div>
      <div class="c-views" role="tablist" aria-label="${H(cur)}">${visible.map(k=>tabItem(k)).join('')}</div>
      <div id="extra-tabs" class="c-pop" aria-label="Все виды" hidden>
       <div class="c-finder">${icon('cross')}<input type="search" id="find-object" aria-label="Найти в проекте" placeholder="Вкладка, УГО, аппараты, контакты, условия…" autocomplete="off" spellcheck="false"><kbd>/</kbd></div>
       ${TabOrigin.legend()}<div id="found-items" hidden></div>${menuBody}</div>`
  }
  // Translate the entire scene about its true centre. The plane itself has no edge.
  function attach(id){
    const box=find('#viewport'),plane=find('#world');
    const bounds=plane.getBBox();
    const center=[bounds.x+bounds.width/2,bounds.y+bounds.height/2];
    let pose=camera.get(id)||{x:center[0],y:center[1],scale:1,auto:true};
    const fit=()=>Math.max(.008,Math.min((box.clientWidth-Math.min(144,box.clientWidth*.087))/Math.max(bounds.width,1),
      (box.clientHeight-Math.min(90,box.clientHeight*.095))/Math.max(bounds.height,1),model.maxZoom||1.45));
    const update=()=>{
      if(pose.auto){pose.scale=fit();pose.x=center[0];pose.y=center[1]}
      const z=pose.scale,xx=box.clientWidth/2-z*pose.x,yy=box.clientHeight/2-z*pose.y;
      plane.setAttribute('transform',`translate(${xx},${yy}) scale(${z})`);
      const step=16*z*Math.pow(2,Math.ceil(Math.log2(12/(16*z))));
      box.style.setProperty('--pitch',step+'px');
      box.style.backgroundPosition=(xx%(5*step))+'px '+(yy%(5*step))+'px';
      find('#percentage').textContent=Math.round(z*100)+'%';
      camera.set(id,pose);
      model.redraw?.({x:pose.x,y:pose.y,z,w:box.clientWidth,h:box.clientHeight});
    };
    const zoom=(amt,x=box.clientWidth/2,y=box.clientHeight/2)=>{
      const prev=pose.scale,z=Math.max(Math.min(.035,fit()*.25),Math.min(18,prev*amt));
      pose.x+=(x-box.clientWidth/2)*(1/prev-1/z);
      pose.y+=(y-box.clientHeight/2)*(1/prev-1/z);
      pose.scale=z;pose.auto=false;update()
    };
    function pan(dx,dy){pose.auto=false;pose.x-=dx/pose.scale;pose.y-=dy/pose.scale;update()}
    function adjust(cmd){
      if(cmd==='fit'){pose.auto=true;update()}
      else if(cmd==='one')zoom(1/pose.scale);
      else if(cmd==='here'){
        const a=plane.querySelector('.picked');
        if(!a){pose.auto=true;update();return}
        const b=a.getBBox();
        pose={auto:false,x:b.x+b.width/2,y:b.y+b.height/2,scale:Math.max(1.28,fit())};
        update()
      }else zoom(cmd==='in'?1.25:.8)
    }
    box.addEventListener('wheel',e=>{
      e.preventDefault();resetTip();
      const r=box.getBoundingClientRect(),delta=e.deltaY*(e.deltaMode===1?15:1);
      zoom(Math.exp(-Math.max(-350,Math.min(350,delta))*.0019),e.clientX-r.left,e.clientY-r.top)
    },{passive:false});
    const fingers=new Map();
    let moved=false,base;
    function pinch(){
      const [a,b]=[...fingers.values()],r=box.getBoundingClientRect();
      return {x:(a.x+b.x)/2-r.left,y:(a.y+b.y)/2-r.top,d:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y))}
    }
    box.onpointerdown=e=>{
      if(e.button!==0&&e.button!==1)return;
      if(!fingers.size)moved=false;
      fingers.set(e.pointerId,{x:e.clientX,y:e.clientY});
      if(fingers.size===2){moved=true;base=pinch()}
    };
    box.onpointermove=e=>{
      const a=fingers.get(e.pointerId);
      const coord=find('#xy');
      if(coord&&coord.offsetWidth&&!a){
        const b=box.getBoundingClientRect();
        const x=pose.x+(e.clientX-b.left-b.width/2)/pose.scale;
        const y=pose.y+(e.clientY-b.top-b.height/2)/pose.scale;
        coord.textContent='X '+Math.round(x)+'   Y '+Math.round(y)
      }
      if(!a){model.hover?.(e);return}
      const dx=e.clientX-a.x,dy=e.clientY-a.y;
      if(!moved&&Math.hypot(dx,dy)<4)return;
      moved=true;box.classList.add('drag');
      if(!box.hasPointerCapture(e.pointerId)&&e.buttons&&box.isConnected)try{box.setPointerCapture(e.pointerId)}catch{}
      fingers.set(e.pointerId,{x:e.clientX,y:e.clientY});resetTip();
      if(fingers.size>=2){
        const now=pinch();pan(now.x-base.x,now.y-base.y);zoom(now.d/base.d,now.x,now.y);base=now
      }else pan(dx,dy)
    };
    const end=e=>{fingers.delete(e.pointerId);if(!fingers.size)box.classList.remove('drag')};
    box.onpointerup=box.onpointercancel=box.onlostpointercapture=end;
    box.onpointerleave=e=>{if(!box.hasPointerCapture(e.pointerId))end(e);resetTip();const coord=find('#xy');if(coord)coord.textContent=''};
    box.addEventListener('click',e=>{
      if(moved&&e.detail!==0){moved=false;e.preventDefault();e.stopPropagation();return}
      if(e.target.closest('[data-do],[data-cmd]'))return;
      if(model.pick?.(e))return;
      if(opened)panel(false)
    },true);
    box.ondblclick=e=>{if(!e.target.closest('[data-do]')&&!model.pick)adjust('fit')};
    update();return {update,adjust,pan}
  }
  function setHash(){
    if(location.hash==='#'+tab)return;
    try{history.replaceState(null,'','#'+tab)}catch{}
  }
  function panel(value){
    opened=value;
    if(!opened&&tab==='circuit'&&element){element='';display();return}
    if(!opened){
      find('#details').hidden=true;find('.c-stage').classList.remove('open');
      find('[data-cmd="panel"]').setAttribute('aria-pressed','false');
      frame?.update();return
    }
    const details=find('#details');
    const detail=model.details?.()||pad(model.title||titles[tab]);
    details.innerHTML=`<div class="c-cap"><b>${H(model.title||titles[tab])}</b>${tool('close','close','Закрыть свойства (Esc)')}</div>
        <nav class="c-props" aria-label="Сведения об объекте"></nav><div class="c-detail"></div>`;
    const view=details.querySelector('.c-detail'),menu=details.querySelector('.c-props');
    const body=document.createElement('div');body.innerHTML=detail;
    const pages=[];
    for(const el of [...body.querySelectorAll('[data-reading]')].reverse()){
      pages.unshift([el.dataset.reading,el.innerHTML]);el.remove()
    }
    if(body.textContent.trim()||body.querySelector('svg,img,input'))pages.unshift(['Свойства',body.innerHTML]);
    if(!pages.length)pages.push(['Свойства',detail]);
    const select=i=>{
     view.innerHTML=pages[i][1];
     view.querySelectorAll('.card,.pad,.split').forEach(el=>{el.classList.remove('card','pad','split');el.classList.add('c-reading')});
     [...menu.children].forEach((el,n)=>el.setAttribute('aria-current',String(n===i)));
     cadSmall.apply(details);view.scrollTop=0
    };
    menu.hidden=pages.length<2;
    if(!menu.hidden)for(const [i,[name]] of pages.entries()){
     const button=document.createElement('button');button.type='button';button.textContent=name;
     button.onclick=()=>select(i);menu.append(button)
    }
    select(0);
    details.hidden=false;find('.c-stage').classList.add('open');
    find('[data-cmd="panel"]').setAttribute('aria-pressed','true');frame?.update()
  }
  function schematicTools(){
    const map={rest:'no',labels:'terminal',exercise:'push_no',startCase:'scope',undoInput:'back',normal:'no'};
    for(const b of root.querySelectorAll('.c-tools button[data-cmd]')){
      const key=b.dataset.cmd,sign=map[key];if(!sign)continue;
      const title=b.textContent;b.title=title;b.setAttribute('aria-label',title);
      b.classList.add('signButton');
      if(key==='rest'||key==='labels'||key==='normal'){
        const active=key==='labels'?title.startsWith('Скрыть'):title.startsWith('Вернуть');
        b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active))
      }
      b.innerHTML=sign==='scope'||sign==='back'?icon(sign):
        '<svg aria-hidden="true" width="24" height="20" viewBox="-12 -10 24 20">'+UGO.make(sign,0,0,1.13,'currentColor',{w:1.5})+'</svg>'
    }
  }
  function paint(all,notice){
    const focused=document.activeElement?.closest('#studio select');
    resetTip();frame=null;
    keys=all.filter(available);
    if(!keys.includes(tab))tab='overview';
    const dest=tab;
    if(tab!==was){setHash();was=tab}
    model=CanvasViews.page();
    const subtitle=notice||((D.partial||D.draft||!D.current)?(D.draft?'До расчёта':D.partial?'Расчёт продолжается':'Архивная сборка'):'');
    const footer=`<div class="c-footer">
      <div class="c-source" title="${H(D.name)}"><b>${H(crop(D.name,32))}</b><span>${Atlas.has(tab)&&tab!=='assigned'?'MY E3 '+H(D.version):(D.build?'Сб. '+D.build:'Ред. '+D.revision)+' · 24 В DC'}</span><output id="xy" aria-live="off" title="Координаты полотна"></output></div>
      <div class="c-zoom">${tool('grid','layers','Сетка (G)')}${tool('paper','paper','Светлое поле')}<i></i>${tool('out','out','Отдалить (−)')}<button type="button" data-cmd="one" id="percentage" title="Масштаб 100 %"></button>${tool('in','in','Приблизить (+)')}${tool('fit','fit','По центру (F)')}</div>
      <div class="c-note">${model.note||''}</div></div>`;
    root.innerHTML=top()+`<div class="c-stage ${opened?'open':''}" id="panes" role="tabpanel" aria-labelledby="tab-${tab}">
      <div class="c-work">
        ${subtitle?'<button data-do="go" data-key="overview" class="c-alert" title="'+H(subtitle)+'">'+H(crop(subtitle,100))+'</button>':''}
        <div class="c-tools">${model.tools||''}</div>
        <div id="viewport" tabindex="0" aria-label="${H(titles[tab])}. Перемещение стрелками. Масштаб клавишами плюс и минус.">
          <svg id="paper" xmlns="http://www.w3.org/2000/svg" aria-label="${H(titles[tab])}"><g id="world">${model.art}</g></svg>
        </div>${footer}
      </div><aside id="details" aria-label="Свойства" hidden></aside></div>`;
    schematicTools();cadSmall.apply(root);applyView();
    if(opened)panel(true);
    cadSmall.restore(root,focused);
    frame=attach(model.id||dest);find('.c-views .on')?.scrollIntoView({block:'nearest',inline:'nearest'});
    if(closing){closing=false;find('#viewport')?.focus({preventScroll:true})}
  }
  function before(a,x){
    if(a==='zoom'){frame?.adjust(x);return true}
    if(a==='go'){
      if(!keys.includes(x))return true;
      opened=false;
      if(tab!==x)element='';
      if(tab===x){menu(false);panel(false);return true}
    }
    if(a==='variant'||a==='diagram'||a==='rowDiagram'||a==='pair'||a==='detail'||a==='backTime'||a==='moment'||a==='experimentTime'||a==='powerTime'||a==='boundTime'||a==='steady')opened=false;
    if(['jump','book','req','func','fault','pickFunction','edge','dcKey','focus','timerPick','caseRow','pairA','pairB'].includes(a))opened=true;
    if(a==='el'){opened=!!x;if(x&&x===element&&tab==='circuit'&&find('#details')&&!find('#details').hidden){element='';opened=false;display();return true}}
    if(['instrument','symbol'].includes(a))opened=true;
    if(a.startsWith('at')){
      const keep=['atTurn','atDots','atFlip','atPin','atPins','atNeighbor'];
      if(!keep.includes(a))opened=['atInspect','atGlyph','atSign','atLink','atCase','atLimit','atLine'].includes(a)
    }
    if(['operate','deviceUnit','symFamily','symMode'].includes(a))opened=false;
    if(a==='row')element='';
    if(['checkPage','tableMode','compView','transView','show','senseView','powerMode','view'].includes(a))opened=false;
    if(a==='jump'){
      // Keep the position of the search tree when changing the selected branch.
      useVariant(x);tab='search';display();return true
    }
    return false
  }
  // Index only data present in this immutable revision. All search strings are untrusted.
  function searchFor(query){
    const term=query.trim().toLocaleLowerCase('ru').replace(/^[bv](?=\d{1,4}$)/,'в');
    const list=find('#found-items');
    list.hidden=!term;
    for(const part of root.querySelectorAll('#extra-tabs>section'))part.hidden=!!term;
    if(!term){list.innerHTML='';return}
    const items=[];
    const add=(category,a,k,name,desc='')=>{
      const value=String(name).toLocaleLowerCase('ru'),detail=String(desc).toLocaleLowerCase('ru');
      const score=value===term?0:value.startsWith(term)?1:value.includes(term)?2:detail.includes(term)?3:4;
      if(score<4)items.push({category,a,k,name,desc,score})
    };
    keys.forEach(k=>add('Вид','go',k,titles[k]));
    Atlas.find(add);
    if(net){
      for(const z of Object.values(net.devices))add('Реле','el',z.id,z.id,z.code+' · '+D.cards[z.code].designation);
      for(const c of net.contacts)add('Контакт','el',c.id,c.id,c.relay+' · '+c.pins.join('–')+' · '+c.left+' → '+c.right);
    }
    for(const part of Devices.base)add('Устройство','instrument',Devices.key(part),Devices.str(part),Devices.caption(part)+' · '+part.ref);
    for(const [k,[label,group,ref]]of Object.entries(UGO.meta))add('УГО','symbol',k,label,group+' '+ref);
    for(const n of D.order)add('Функция','func',n,n,(D.logic[n]?.title||'')+' · '+(D.logic[n]?.expr||''));
    for(const [k,r] of Object.entries(D.history))add(D.active.includes(k)?'Условие':'История','req',k,k,r.text);
    for(const c of C)add('Вариант','jump',c.id,short(c.id),names[c.state]+' · '+c.id);
    for(const [k,r]of Object.entries(D.cards))add('Библиотека','book',k,k,r.designation+' · '+r.article);
    items.sort((a,b)=>a.score-b.score);
    list.innerHTML=items.length?items.slice(0,42).map(x=>'<button type="button" data-do="'+H(x.a)+'" data-key="'+H(x.k)+'"><small>'+H(x.category)+'</small><b>'+H(x.name)+'</b><span>'+H(crop(x.desc,128))+'</span></button>').join(''):'<span class="no-hit">Совпадений в этой сборке нет</span>'
  }
  root.addEventListener('input',e=>{if(e.target.id==='find-object')searchFor(e.target.value)});
  root.addEventListener('keydown',e=>{
    const q=find('#find-object');
    if(!q||find('#extra-tabs').hidden)return;
    const hits=[...root.querySelectorAll('#found-items button')],i=hits.indexOf(e.target);
    if(e.target===q&&e.key==='Enter'&&hits.length){e.preventDefault();hits[0].click()}
    if((i>=0||e.target===q)&&['ArrowUp','ArrowDown'].includes(e.key)){
      e.preventDefault();
      const dest=i+(e.key==='ArrowDown'?1:-1);(hits[dest]||q).focus()
    }
  });
  function menu(open){
    const popup=find('#extra-tabs'),btn=find('[data-cmd="more"]');
    if(!popup||!btn)return;
    popup.hidden=!open;btn.setAttribute('aria-expanded',String(open));
    if(open&&playing){pauseReplay();const t=find('[data-cmd="play"]');if(t)t.textContent='▶ По событиям'}
    if(open)popup.style.left=Math.max(6,Math.round((innerWidth-popup.offsetWidth)/2))+'px'
    if(open){
      const q=find('#find-object');q.value='';searchFor('');
      if(innerWidth>720)q.focus({preventScroll:true})
    }else if(popup.contains(document.activeElement))btn.focus({preventScroll:true})
  }
  function inspect(){opened=true;display()}
  root.addEventListener('wheel',e=>{
    const n=e.target.closest('.c-views,.c-groups');
    if(!n||e.ctrlKey||e.metaKey||Math.abs(e.deltaX)>=Math.abs(e.deltaY)||n.scrollWidth<=n.clientWidth)return;
    e.preventDefault();n.scrollLeft+=e.deltaY*(e.deltaMode===1?16:1)
  },{passive:false});
  root.addEventListener('click',e=>{
    if(e.target.closest('.c-finder'))return;
    const action=e.target.closest('[data-cmd]');if(!action){menu(false);return}
    const key=action.dataset.cmd;
    if(key!=='more')menu(false);
    if(key==='more')menu(find('#extra-tabs').hidden);
    else if(key==='grid'){gridOn=!gridOn;applyView()}
    else if(key==='paper'){paper=!paper;applyView()}
    else if(key==='panel')panel(!opened);
    else if(key==='close')panel(false);
    else if(key==='returnLeader'){opened=false;useVariant(S.leader);tab='circuit';display()}
    else if(['in','out','fit','one','here'].includes(key))frame?.adjust(key);
    else model.command?.(key,action.dataset.value)
  });
  root.addEventListener('change',e=>{if(e.target.dataset.control)model.command?.(e.target.dataset.control,e.target.value)});
  window.addEventListener('hashchange',()=>{
    const k=location.hash.slice(1);
    if(!hasTab(k))return;
    pauseReplay();opened=false;element='';motion=null;tab=k;display()
  });
  document.addEventListener('keydown',e=>{
    if(((e.ctrlKey||e.metaKey)&&e.code==='KeyK')||(e.key==='/'||e.key==='?')&&!e.ctrlKey&&!e.altKey&&!e.metaKey&&!e.target.closest('input,select,textarea,[contenteditable]')){
      e.preventDefault();menu(true);find('#find-object').focus({preventScroll:true});return
    }
    if(e.defaultPrevented||e.ctrlKey||e.altKey||e.metaKey)return;
    if(e.key==='Escape'){
      if(playing){pauseReplay();display();return}
      if(!find('#extra-tabs')?.hidden)menu(false);
      else if(opened){closing=true;panel(false);find('#viewport')?.focus({preventScroll:true})}
      return
    }
    if(e.target.closest('input,textarea,select,[contenteditable]'))return;
    if(['Enter',' '].includes(e.key)&&e.target.matches('#world g[data-cmd]')){
      e.preventDefault();model.command?.(e.target.dataset.cmd,e.target.dataset.value);return
    }
    const switcher=e.target.closest('#studio [role="tab"]');
    if(switcher&&['ArrowRight','ArrowLeft','Home','End'].includes(e.key)){
      e.preventDefault();
      const items=[...switcher.parentElement.querySelectorAll('[role=tab]')];
      let n=items.indexOf(switcher)+(e.key==='ArrowLeft'?-1:1);
      if(e.key==='Home')n=0;if(e.key==='End')n=items.length-1;
      items[(n+items.length)%items.length].focus();return
    }
    if(['i','I','ш','Ш'].includes(e.key)){e.preventDefault();panel(!opened);return}
    if(['g','G','п','П'].includes(e.key)){e.preventDefault();gridOn=!gridOn;applyView();return}
    if(e.target.closest('#details'))return;
    const cmd={'+':'in','=':'in','-':'out','0':'one',f:'fit','а':'fit',Home:'fit'}[e.key];
    if(cmd){e.preventDefault();frame?.adjust(cmd);return}
    const dir={ArrowRight:[-72,0],ArrowLeft:[72,0],ArrowDown:[0,-72],ArrowUp:[0,72]}[e.key];
    if(dir){e.preventDefault();frame?.pan(...dir)}
  });
  const hasTab=k=>k==='states'||Object.hasOwn(areaNames,k);
  return {paint,hasTab,inspect,before,
    resize(){
      resetTip();
      const t=document.createElement('template');t.innerHTML=top();
      for(const sel of ['.c-header','.c-views','#extra-tabs'])find(sel)?.replaceWith(t.content.querySelector(sel));
      find('.c-views .on')?.scrollIntoView({block:'nearest',inline:'nearest'});applyView();frame?.update()
    }}
})();
