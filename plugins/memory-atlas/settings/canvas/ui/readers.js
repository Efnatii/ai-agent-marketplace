'use strict';
// Общий разворот для форматов. Все данные поступают из клиентской копии.
window.AtlasReaders=function({api,active,spread,title,eyebrow,paper,node,btn,act,icon,row,turn,short,stamp,fmt,copy,download,
  meta,history,compare,body,name,catalogue,link,notice,safe,reuse}){
  const kinds={pdf:'Страницы',svg:'Вектор',docx:'Документ',xlsx:'Книга',pptx:'Слайды',js:'Исходник',ts:'Исходник',mjs:'Исходник',cjs:'Исходник'};
  const typeNames={import:'Импорт',export:'Экспорт',binding:'Объявление',class:'Класс',function:'Функция'};
  const compact=s=>String(s||'').replace(/\s+/g,' ').trim();
  const el=(cls,...children)=>{const a=node('div',null,cls);a.append(...children);return a;};
  const small=(s,cls='')=>node('small',s,cls);
  const mark=(x)=>x.tag?.includes('+')?x.tag.split('+').at(-1):x.token.slice(-8);
  const label=x=>x.ext.toUpperCase()+'    /    '+mark(x);
  const can=x=>x.keys?.includes('structure')&&!!kinds[x.ext]&&(x.ext!=='pdf'||x.pages);
  function jump(x,back,state={}){return can(x)?read(x,back,state):body(x,x.keys?.includes('snapshot')?'snapshot':x.keys?.includes('text')?'text':'report',back);}
  async function byToken(token,back,state={}){
    const ticket=active();
    const rows=await catalogue({token},ticket);if(!rows)return;
    const dest=rows.find(x=>x.token===token);
    if(!dest)throw Error('Этой редакции нет в копии каталога.');
    return jump(dest,back,state);
  }
  async function read(x,back=null,state={}){
    const proof=!!state.proof&&x.renderer==='LibreOffice'&&x.pages;
    const kind=proof?'pdf':x.ext;
    const {main,side,ticket}=spread(proof?'Страницы документа':kinds[kind],'folioBook f'+kind,back);
    const live=()=>ticket===active(),again=()=>read(x,null,state);
    const frame=el('folioArt'),tray=el('folioTray'),caption=eyebrow(x.scope+'   /   '+label(x));
    const details=el('folioFacts'),activity=el('folioActions'),foot=row();
    const turnTo=(other,params={})=>byToken(other,again,params);
    const nav=el('folioNav');
    main.append(frame,tray);side.append(caption,title(name(x),49),details,nav,activity);
    const pending=small('Открываю…','folioPending');frame.append(pending);
    const tool=(k,h,f)=>act(k,h,f);
    const popup=(text,action,ico='forward')=>{
      const b=btn('',action,'folioAction');
      b.append(node('span',text),icon(ico));return b;
    };
    const get=(token=x.token,key='structure',limit)=>versionText(token,key,live,limit);
    const fullscreen=()=>{
      const open=paper.classList.toggle('folioFull');
      expand.replaceChildren(icon(open?'shrink':'enlarge'));
      expand.dataset.hint=open?'Вернуть разворот':'Развернуть';
      expand.setAttribute('aria-label',expand.dataset.hint);turn(frame);
    };
    const expand=tool('enlarge','Развернуть',fullscreen);
    const structure=()=>body(x,'structure',again);
    foot.append(tool('code','Текст структуры',structure));
    if(x.keys.includes('roles'))foot.append(tool('layers','Памятка к материалу',()=>body(x,'roles',again)));
    if(x.renderer==='LibreOffice'&&x.pages>0){
      const look=()=>read(x,again,proof?{page:x.ext==='pptx'?state.page:undefined,quote:state.quote}:{proof:true,
        page:x.ext==='pptx'?state.page:undefined,quote:state.quote||details.querySelector('.folioQuote')?.textContent});
      foot.prepend(tool(proof?'left':'leafPDF',proof?'Объекты и структура':'Печатные страницы',look));
    }
    if(x.prior||x.next)foot.append(tool('split','Сравнить редакции',()=>compare(x,again,undefined,undefined,{page:state.page,visual:proof?true:undefined})));
    foot.append(tool('history','История версий',()=>history({token:x.token},again)),tool('info','Сведения о версии',()=>meta(x,again)));
    if(x.current)foot.append(tool('link','Связать с новой заметкой',()=>link(x)));
    activity.append(small(stamp(x.received)),foot);
    const say=(heading,text)=>{
      details.replaceChildren(eyebrow(heading),node('p',text,'folioQuote'));
    };
    const inline=(a,b,open)=>{
      const link=btn('',open,'folioJump');
      link.append(icon('link'),el('folioJumpText',node('strong',a),small(b)),icon('forward'));return link;
    };
    const fact=(a,b)=>el('folioFact',small(a),node('strong',b));
    function switcher(prev,next,num,size,action){
      const val=node('input');val.type='number';val.min='1';val.max=String(size);val.value=num;
      val.setAttribute('aria-label','Перейти к странице');
      const set=()=>{const go=Number(val.value);if(Number.isInteger(go)&&go>=1&&go<=size&&num!==go)safe(()=>action(go));else val.value=num;};
      val.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();set();}});
      val.addEventListener('change',set);
      const left=tool('left',prev,()=>action(num-1)),right=tool('forward',next,()=>action(num+1));
      left.disabled=num===1;right.disabled=num===size;
      return el('folioSwitch',left,val,small(' / '+size),right);
    }
    const reader={x,state,frame,tray,details,nav,main,side,ticket,activity,foot,get,live,again,byToken,turnTo,popup,tool,
      structure,say,inline,fact,expand,switcher};
    try{
      if(kind==='pdf')await pdf(reader);
      else if(kind==='svg')await svg(reader);
      else if(kind==='xlsx')await workbook(reader);
      else if(kind==='docx')await words(reader);
      else if(kind==='pptx')await slides(reader);
      else await source(reader);
    }catch(e){
      if(!live())return;
      frame.replaceChildren(el('folioUnavailable',icon('document'),node('p',e.message||'Нет предварительного просмотра.'),popup('Читать по частям',structure)));
      tray.replaceChildren();say('Исходные данные','Доступны опубликованные представления и история приёма.');
    }
  }
  // Меняем размер самого листа. Точка под указателем остаётся на месте.
  function zoom(holder,sheet,state,adjust,tool){
    const min=.7,max=5;
    let value=Math.max(min,Math.min(max,state.scale||1));
    const reset=btn('',()=>set(value===1?1.65:1),'folioActual');reset.dataset.hint='Исходный размер';
    const minus=tool('minus','Уменьшить',()=>set(value/1.26)),plus=tool('plus','Увеличить',()=>set(value*1.26));
    const set=(v,pointer)=>{
      const rect=holder.getBoundingClientRect(),at=sheet.getBoundingClientRect();
      const p=pointer||{clientX:rect.left+rect.width/2,clientY:rect.top+rect.height/2};
      const u=(p.clientX-at.left)/at.width||.5,w=(p.clientY-at.top)/at.height||.5;
      value=state.scale=Math.max(min,Math.min(max,v));adjust(value);
      const after=sheet.getBoundingClientRect();
      holder.scrollBy(after.left+u*after.width-p.clientX,after.top+w*after.height-p.clientY);
      reset.textContent=Math.round(value*100)+'%';
      reset.setAttribute('aria-label','Масштаб '+reset.textContent+'. Сбросить или приблизить');
      minus.disabled=value<=min;plus.disabled=value>=max;
    };
    holder.addEventListener('wheel',e=>{
      if(!e.deltaY||e.ctrlKey)return;
      e.preventDefault();set(value*Math.exp(-Math.max(-180,Math.min(180,e.deltaY))*.0018),e);
    },{passive:false});
    sheet.addEventListener('dblclick',e=>set(value>1.3?1:1.75,e));
    let grab=null;
    holder.addEventListener('pointerdown',e=>{
      if(e.button||e.pointerType==='touch'||value<=1)return;
      e.preventDefault();grab={x:e.clientX,y:e.clientY,a:holder.scrollLeft,b:holder.scrollTop};
      holder.setPointerCapture(e.pointerId);holder.dataset.panning='true';
    });
    holder.addEventListener('pointermove',e=>{if(grab)holder.scrollTo(grab.a+grab.x-e.clientX,grab.b+grab.y-e.clientY)});
    holder.addEventListener('lostpointercapture',()=>{grab=null;delete holder.dataset.panning;});
    set(value);
    return el('folioSwitch folioZoom',minus,reset,plus);
  }
  const normalized=s=>compact(s).toLowerCase().replace(/ё/g,'е');
  function choosePage(list,quote){
    if(!quote)return 1;
    const a=normalized(quote),words=[...new Set(a.split(/[^\p{L}\d]+/u).filter(s=>s.length>3))];
    let best=0,n=1;
    for(const [key,text] of list){
      const b=normalized(text);
      if(b.includes(a))return +key;
      const score=words.reduce((n,w)=>n+(b.includes(w)?w.length:0),0);
      if(score>best){n=+key;best=score;}
    }
    return n;
  }
  async function pdf(ctx){
    const {x,state,frame,tray,details,nav,ticket,foot,get,live,turnTo,say,tool,inline,expand,switcher}=ctx;
    const all=await get(x.token,state.proof?'sheets':'structure');
    if(!live())return;
    const pages=new Map([...all.matchAll(/^# Страница (\d+)\n([\s\S]*?)(?=^# Страница \d+\n|$(?![\s\S]))/gm)].map(m=>[+m[1],m[2].trim()]));
    const other=await catalogue({scope:x.scope},ticket);if(!other)return;
    let num=state.page||choosePage(pages,state.quote),order=0;
    const holder=el('paperViewport');holder.tabIndex=0;
    holder.setAttribute('aria-label','Страница документа. Колесо меняет масштаб, стрелки листают.');
    frame.replaceChildren(holder);
    async function draw(n){
      if(n<1||n>x.pages)return;
      const seq=++order,old=num;
      const p=await api('versions',{token:x.token,page:n});
      if(!live()||seq!==order)return;
      num=state.page=n;
      const controls=switcher('Предыдущая страница','Следующая страница',n,x.pages,draw);
      tray.replaceChildren(controls);nav.replaceChildren();
      const img=node('img',null,'folioImage');
      img.alt=name(x)+' · страница '+num;img.draggable=false;
      const lines=p.text.split('\n').map(compact).filter(Boolean);
      details.replaceChildren(eyebrow('Страница   '+num+' / '+x.pages));
      const quote=node('p',p.text||'Текстовый слой не найден.','folioQuote pdfQuote');
      if(lines.length>2){
        const index=lines[0].length<48&&/\d$/.test(lines[0])?1:0;
        const clean=lines.slice(index+1);
        quote.replaceChildren(node('strong',lines[index]),node('span',clean.join('\n')));
      }
      details.append(quote);
      const tags=new Set();
      for(const row of other){
        if(row.object===x.object||row.tag!==x.tag&&!row.current)continue;
        const filename=row.object+'.'+row.ext;
        if(!normalized(p.text).includes(normalized(filename))||tags.has(filename))continue;
        tags.add(filename);
        const b=inline(filename,'Упоминание на странице '+n,()=>turnTo(row.token));
        b.dataset.linked=row.ext;nav.append(b);if(tags.size===3)break;
      }
      if(p.image){
        img.src=p.image;await img.decode();
        if(!live()||seq!==order)return;
        // Каждый разворот имеет собственный viewport и собственные обработчики жестов.
        const view=holder.cloneNode(false);frame.replaceChildren(view);
        const sheet=el('paperLeaf',img);view.append(sheet);
        const ratio=img.naturalWidth/img.naturalHeight;
        const resize=value=>{
          sheet.style.width=Math.max(1,Math.min(view.clientWidth-38,(view.clientHeight-30)*ratio))*value+'px';
          sheet.style.aspectRatio=String(ratio);
          view.classList.toggle('canDrag',value>1);
        };
        const sized=new ResizeObserver(()=>{if(!view.isConnected)sized.disconnect();else resize(state.scale||1);});
        sized.observe(view);
        const bar=zoom(view,sheet,state,resize,tool);
        tray.append(bar);
        view.addEventListener('keydown',e=>{
          if(!['ArrowLeft','ArrowRight'].includes(e.key))return;e.preventDefault();
          safe(()=>draw(num+(e.key==='ArrowRight'?1:-1)));
        });
        turn(sheet,num>=old);
      }else{
        frame.replaceChildren(el('folioMissing',icon('document'),small('Доступен текст страницы'),node('p',p.text)));
      }
      if(state.proof)tray.append(small('LibreOffice','sheetOrigin'));
      tray.append(expand);
    }
    foot.prepend(tool('copy','Копировать текст страницы',()=>copy(pages.get(num)||'')));
    await draw(Math.max(1,Math.min(x.pages,num)));
  }
  // Собираем статическое изображение только из геометрии, локальных заливок и текста.
  function svgSubset(raw){
    if(/<!DOCTYPE|<!ENTITY/i.test(raw)||raw.length>3000000)throw Error('Для этого SVG доступна только структура.');
    const doc=new DOMParser().parseFromString(raw,'image/svg+xml'),root=doc.documentElement;
    if(root.localName!=='svg'||doc.querySelector('parsererror'))throw Error('Не удалось прочитать векторный документ.');
    const ns='http://www.w3.org/2000/svg',tags=new Set('svg g line circle ellipse rect polygon polyline path text tspan title desc defs linearGradient radialGradient stop clipPath'.split(' '));
    const attrs=new Set('id fill fill-opacity stroke stroke-width stroke-linecap stroke-linejoin stroke-dasharray stroke-dashoffset stroke-opacity opacity font-family font-weight font-style font-size text-anchor dominant-baseline fill-rule clip-rule clip-path offset stop-color stop-opacity gradientUnits gradientTransform transform viewBox x y x1 y1 x2 y2 d points rx ry r cx cy fx fy width height preserveAspectRatio'.split(' '));
    let count=0,omitted=0;const list=[];
    function build(n,level){
      if(++count>35000||level>50)throw Error('Вектор слишком велик для интерактивного разбора.');
      if(!tags.has(n.localName)||n.namespaceURI&&n.namespaceURI!==ns){omitted++;return null;}
      const t=document.createElementNS(ns,n.localName);
      for(const a of n.attributes){
        if(!attrs.has(a.name)){if(!/^xmlns/.test(a.name))omitted++;continue;}
        if(/[\\<>]/.test(a.value)||/url|:|@/i.test(a.value)&&!/^url\(#[\w-]+\)$/.test(a.value)){omitted++;continue;}
        t.setAttribute(a.name,a.value);
      }
      if(n!==root&&n.parentElement===root&&!['desc','title','defs'].includes(n.localName))list.push({label:n.id||n.localName,kind:n.localName});
      for(const child of n.childNodes){
        if(child.nodeType===1){const c=build(child,level+1);if(c)t.append(c);}
        if(child.nodeType===3&&['text','tspan','title','desc'].includes(n.localName))t.append(child.nodeValue);
      }
      return t;
    }
    const clean=build(root,0);
    if(!clean||!list.length)throw Error('Нет доступных слоёв для просмотра.');
    if(!clean.getAttribute('viewBox')){
      const w=parseFloat(clean.getAttribute('width')),h=parseFloat(clean.getAttribute('height'));
      if(w>0&&h>0)clean.setAttribute('viewBox','0 0 '+w+' '+h);
    }
    clean.setAttribute('width','100%');clean.setAttribute('height','100%');
    return {clean,list,omitted,count};
  }
  async function svg(ctx){
    const {x,state,frame,tray,details,nav,foot,get,live,tool,fact,expand,again}=ctx;
    const raw=await get();if(!live())return;
    const {clean,list,omitted,count}=svgSubset(raw);
    const holder=el('paperViewport vectorViewport'),sheet=el('vectorLeaf'),img=node('img');
    img.alt=name(x);img.draggable=false;
    sheet.append(img);holder.append(sheet);frame.replaceChildren(holder);
    const fields=el('folioRows',fact('viewBox',clean.getAttribute('viewBox')||'Не задан'),fact('Элементы',fmt(count)),fact('Верхние слои',fmt(list.length)));
    details.replaceChildren(fields);
    if(omitted)details.append(small('Упрощённый просмотр. Пропущено атрибутов и элементов · '+fmt(omitted)));
    const layers=el('folioLayers'),bgs=el('folioSwitch backgrounds');
    nav.append(layers);
    const pickLayer=()=>{
      const v=clean.cloneNode(true),children=[...v.children].filter(c=>!['desc','title','defs'].includes(c.localName));
      for(const [i,t] of children.entries())if(state.layer!=null&&i!==state.layer)t.remove();
      const svg=new XMLSerializer().serializeToString(v);
      img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);
      for(const b of layers.children)b.setAttribute('aria-pressed',String(Number(b.dataset.i)===(state.layer??-1)));
      turn(sheet);
    };
    if(list.length>1){
      for(const [i,a] of [{label:'Все слои'},...list.slice(0,100)].entries()){
        const b=btn(a.label,()=>{state.layer=i?i-1:null;pickLayer();},'folioChip');
        b.dataset.i=i-1;layers.append(b);
      }
    }
    function background(value){
      state.bg=holder.dataset.bg=value;
      for(const b of bgs.children)b.setAttribute('aria-pressed',String(b.dataset.bg===value));
    }
    for(const [value,text] of [['clear','Прозрачность'],['light','Белый фон'],['dark','Тёмный фон']]){
      const b=btn('',()=>background(value),'bgTone');b.dataset.hint=text;
      b.setAttribute('aria-label',text);b.dataset.bg=value;bgs.append(b);
    }
    background(state.bg||'light');pickLayer();
    const resize=v=>{sheet.style.width=v*74+'%';sheet.style.height=v*74+'%';};
    tray.append(bgs,zoom(holder,sheet,state,resize,tool),expand);
    foot.prepend(tool('copy','Копировать исходный SVG',()=>copy(raw)));
  }
  async function source(ctx){
    const {x,state,frame,tray,details,nav,get,live,turnTo,say,tool,fact,expand,inline,foot}=ctx;
    const [raw,points]=await Promise.all([get(),api('versions',{token:x.token,symbols:true})]);
    if(!live())return;
    const lines=raw.replace(/\r/g,'').split('\n'),list=points.items,top=el('codeHead',icon('branch'),node('span',x.gitPath||name(x)),small(x.git?.slice(0,8)));
    const box=el('codeScroll'),code=el('codeView',top,box);frame.replaceChildren(code);
    const tabs=el('folioLayers');nav.append(tabs);
    let at=0;
    function select(i,scroll=true){
      state.symbol=i;const obj=list[i];if(!obj)return;
      if(obj.line<at+1||obj.line>at+420)redraw(Math.max(0,obj.line-8));
      for(const b of tabs.children)b.setAttribute('aria-pressed',String(Number(b.dataset.index)===i));
      for(const row of box.children)row.classList.toggle('picked',row.dataset.line>=obj.line&&row.dataset.line<=obj.through);
      const hit=box.querySelector('.picked');
      if(scroll&&hit)box.scrollTo({top:Math.max(0,hit.offsetTop-73),behavior:'auto'});
      details.replaceChildren(eyebrow((typeNames[obj.type]||'Узел')+' · '+(obj.line===obj.through?'Строка '+obj.line:'Строки '+obj.line+'–'+obj.through)),
        node('p',obj.name,'folioSymbol'));
      if(obj.token){
        details.append(inline(obj.module,obj.match==='edition'?'Модуль той же редакции':'Версия на дату импорта',()=>turnTo(obj.token,{target:obj.name})));
      }else if(obj.module)details.append(small('Путь в исходнике · '+obj.module));
      else if(obj.type==='export')details.append(small('Экспортируется из '+x.object+'.'+x.ext));
    }
    function redraw(start=0){
      at=start;state.offset=at;
      box.replaceChildren();
      for(const [i,line] of lines.slice(at,at+420).entries()){
        const no=i+at+1,gutter=node('span',no,'lineNo'),text=node('code');
        const row=btn('',()=>{
          const co=list.findIndex(v=>no>=v.line&&no<=v.through);
          if(co>=0)return select(co,false);
          for(const el of box.children)el.classList.toggle('picked',el===row);
          say('Строка '+no,line);state.symbol=null;
        },'sourceLine');
        for(const [j,l] of line.split(/('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|\/\/.*|\b(?:export|import|from|const|let|function|return|interface|type|async|await|default|class|static|var|new|if|else|throw)\b)/g).entries()){
          if(j%2===0)text.append(l);
          else text.append(node('span',l,/^["']/.test(l)?'syntaxText':l.startsWith('//')?'syntaxComment':'syntaxWord'));
        }
        row.dataset.line=no;row.append(gutter,text);box.append(row);
      }
      box.scrollTop=0;tray.replaceChildren();
      if(lines.length>420)tray.append(switchLines(-1));
      tray.append(small(fmt(lines.length)+' строк  ·  Git '+x.git.slice(0,9)));
      if(lines.length>420)tray.append(switchLines(1));
      tray.append(expand);
    }
    function switchLines(n){
      const b=tool(n>0?'forward':'left',n>0?'Ещё строки':'Предыдущие строки',()=>redraw(Math.max(0,at+420*n)));
      b.disabled=n>0?at+420>=lines.length:at===0;return b;
    }
    redraw(state.offset||0);
    for(const [i,p] of list.entries()){
      const b=btn('',()=>select(i),'folioChip');
      b.dataset.index=i;b.append(small(typeNames[p.type]),node('span',p.name));tabs.append(b);
    }
    const index=state.symbol??Math.max(0,list.findIndex(p=>state.target===p.name));
    if(list.length)select(index);
    else say('Исходник',points.note||'Явных импортов и экспортов нет.');
    foot.prepend(tool('copy','Копировать код',()=>copy(raw)));
  }
  function mappedCells(text){
    const sheets=new Map(),values=new Map();
    for(const l of text.split('\n')){
      const [address,value,...extra]=l.split('\t');
      const m=address.match(/^(.+)!([A-Z]+)(\d+)$/);
      if(!m)continue;
      const [,sheet,col,num]=m;
      if(!sheets.has(sheet))sheets.set(sheet,{rows:new Map(),cols:new Set()});
      const t=sheets.get(sheet);t.cols.add(col);
      if(!t.rows.has(num))t.rows.set(num,new Map());
      const cell={col,num,sheet,address,value,extra,formula:extra.find(v=>v.startsWith('='))||''};
      t.rows.get(num).set(col,cell);values.set(address,cell);
    }
    return {sheets,values};
  }
  // В версии книги сначала находим одноимённые столбцы и строку по ключу.
  // Совпадение адреса само по себе не связывает два разных товара.
  function sheetKeys(sheet){
    const rows=[...sheet.rows],byName=new Map();
    const identify=/(?:артикул|код(?:\s|$)|sku|идентификатор|номер позиции|номенклатурный номер|обозначение|инвентарный номер)/iu;
    const location=/(?:склад|площадка|филиал|отделение|место хранения|размер|цвет|вариант|партия)/iu;
    let header=rows.slice(0,32).find(([,r])=>r.size>1&&[...r.values()].some(c=>identify.test(normalized(c.value))));
    header??=rows.find(([,r])=>[...r.values()].filter(c=>c.value).length>1)||rows[0];
    const [num,cells]=header;
    for(const c of cells.values()){
      const label=normalized(c.value);if(!label)continue;
      byName.set(label,byName.has(label)?null:c.col);
    }
    const ids=[...byName].filter(([name,c])=>c&&identify.test(name));
    const axes=ids.length?[...ids,...[...byName].filter(([name,c])=>c&&location.test(name))].sort(([a],[b])=>a.localeCompare(b)):[];
    const key=r=>{
      if(!axes.length||!r)return;
      const names=axes.map(([,c])=>normalized(r.get(c)?.value||''));
      return names.every(Boolean)?JSON.stringify(names):null;
    };
    const index=new Map();
    for(const [i,r] of rows){
      if(Number(i)<=Number(num))continue;
      const k=key(r);if(k)index.set(k,index.has(k)?null:i);
    }
    return {num,cells,byName,axes:JSON.stringify(axes.map(x=>x[0])),key,index,typed:ids.length>0};
  }
  function pairedCell(c,here,there){
    const sheet=here.sheets.get(c.sheet),other=there?.sheets.get(c.sheet);
    if(!sheet||!other)return;
    const left=sheet.keys??=sheetKeys(sheet),right=other.keys??=sheetKeys(other);
    if(Number(c.num)<=Number(left.num)||!left.typed&&!right.typed)return there.values.get(c.address);
    if(left.axes!==right.axes)return;
    const k=left.key(sheet.rows.get(c.num));
    if(!k||left.index.get(k)!==c.num)return;
    const hit=right.index.get(k),name=normalized(left.cells.get(c.col)?.value||'');
    if(!hit||!name||left.byName.get(name)!==c.col)return;
    const col=right.byName.get(name);if(!col)return;
    return other.rows.get(hit)?.get(col)||{address:c.sheet+'!'+col+hit,col,num:hit,sheet:c.sheet,value:'',formula:'',empty:true};
  }
  async function workbook(ctx){
    const {x,state,frame,tray,details,nav,get,live,turnTo,say,tool,fact,inline,expand,foot}=ctx;
    const raw=await get();if(!live())return;
    const bookCells=mappedCells(raw),{sheets,values}=bookCells;
    if(!sheets.size)throw Error('Для этой книги нет доступных значений ячеек.');
    const prev=x.prior?mappedCells(await get(x.prior).catch(()=>'')):null;
    if(!live())return;
    const locate=address=>{
      if(!address)return;
      const present=values.get(address);if(present)return present;
      const m=address.match(/^(.+)!([A-Z]+)(\d+)$/),sheet=m&&sheets.get(m[1]);
      if(!sheet||!sheet.cols.has(m[2])||!sheet.rows.has(m[3]))return;
      return {address,sheet:m[1],col:m[2],num:m[3],value:'',formula:'',extra:[],empty:true};
    };
    const changed=prev?[...values.values()].filter(c=>{
      const old=pairedCell(c,bookCells,prev);return !old||old.value!==c.value||old.formula!==c.formula;
    }):[];
    if(prev)for(const old of prev.values.values()){
      const blank=pairedCell(old,prev,bookCells);if(blank?.empty&&(old.value||old.formula))changed.push(blank);
    }
    const changedSet=new Set(changed.map(c=>c.address));
    const tabs=el('folioLayers'),frameBody=el('tableScroll');
    const book=el('folioGrid',frameBody,tabs);frame.replaceChildren(book);
    let byQuote;
    if(state.quote){
      const q=normalized(state.quote);let best=0;
      for(const sheet of sheets.values())for(const cells of sheet.rows.values()){
        let score=0,proof=null,pick=null;
        for(const c of cells.values()){
          const value=normalized(c.value);
          if(!value||value.length<2||!q.includes(value))continue;
          score+=Math.min(42,value.length);proof=proof||c;
          if(changedSet.has(c.address))pick=c;
        }
        if(score>best){best=score;byQuote=pick||proof;}
      }
    }
    const begin=locate(state.address)||byQuote||changed[0]||[...values.values()].find(c=>Number(c.num)>1)||[...values.values()][0];
    const search=node('input');search.type='search';search.placeholder='Адрес или значение';search.setAttribute('aria-label',search.placeholder);
    const run=()=>{
      const v=normalized(search.value);if(!v)return;
      const ask=search.value.trim(),address=/^[a-zA-Z]{1,3}\d+$/.test(ask)?state.sheet+'!'+ask.toUpperCase():ask;
      const match=locate(address)||[...values.values()].find(c=>normalized(c.col+c.num)===v&&c.sheet===state.sheet)||
        [...values.values()].find(c=>normalized(c.address).includes(v)||normalized(c.value).includes(v)||normalized(c.formula).includes(v));
      if(!match){notice('Ничего не найдено в этой редакции.');return;}
      draw(match.sheet,match);
    };
    search.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();run();}};
    const lookup=el('folioCellSearch',search,tool('search','Найти в книге',run));
    nav.append(lookup);
    function pick(c,sel){
      if(!c)return;
      state.address=c.address;
      for(const row of frameBody.querySelectorAll('tr.markRow'))row.classList.remove('markRow');
      for(const b of frameBody.querySelectorAll('button.picked'))b.classList.remove('picked');
      if(sel){
        sel.classList.add('picked');sel.closest('tr').classList.add('markRow');
        const b=sel.getBoundingClientRect(),a=frameBody.getBoundingClientRect();
        const margin=frameBody.classList.contains('pinnedCol')?Math.min(a.width*.38,frameBody.querySelector('tbody td')?.offsetWidth||0)+42:37;
        if(b.left<a.left+margin)frameBody.scrollLeft-=a.left+margin-b.left;
        else if(b.right>a.right-4)frameBody.scrollLeft+=b.right-a.right+6;
        if(b.top<a.top+24||b.bottom>a.bottom-8)frameBody.scrollTop+=b.top-a.top-a.height*.4;
      }
      const sheet=sheets.get(c.sheet),first=(sheet.keys??=sheetKeys(sheet)).cells;
      const field=first?.get(c.col)?.value,rowItems=[...sheet.rows.get(c.num).values()];
      const key=rowItems[0]?.value,extra=rowItems[1]?.value;
      details.replaceChildren(eyebrow(c.address),node('p',c.value||(c.formula?'Формула':'Пустая ячейка'),'folioSymbol'));
      if(!c.value&&!c.formula)details.append(small('Значение не указано. В расчёте его нельзя считать нулём.'));
      if(field&&field!==c.value)details.append(small(field));
      if(key&&key!==c.value)details.append(node('p',key+(extra&&extra!==c.value?'    ·    '+extra:''),'cellSubject'));
      const prior=pairedCell(c,bookCells,prev);
      if(prior&&(prior.value!==c.value||prior.formula!==c.formula)){
        const diff=Number(c.value)-Number(prior.value);
        const numeric=prior.value!==''&&c.value!==''&&Number.isFinite(diff)&&diff!==0;
        const msg=numeric?(diff>0?'+':'')+fmt(diff):'Было в прошлой редакции';
        const prevLink=inline((prior.value||prior.formula||'Пусто')+'   →   '+(c.value||c.formula||'Пусто'),msg+(prior.address!==c.address?' · '+prior.address:''),()=>turnTo(x.prior,{address:prior.address}));
        prevLink.dataset.prev='true';details.append(prevLink);
      }
      const keyValue=c.formula;
      if(keyValue){
        const line=el('cellFormula',node('code',keyValue),tool('copy','Копировать формулу',()=>copy(keyValue)));
        details.append(line,small(c.value?'Значение сохранено в файле. Пересчёт не выполнялся.':'Сохранённого значения нет. Пересчёт не выполнялся.'));
        const group=el('cellSources');
        const references=new Set();
        for(const m of keyValue.replace(/"(?:[^"]|"")*"/gu,'').matchAll(/(?:^|[^_\p{L}\d.])(?:(?:'((?:''|[^'])+)'|([\p{L}_][\p{L}_0-9.]*))!)?\$?([A-Z]{1,3})\$?([1-9]\d{0,6})(?![A-Z0-9_(])/gu)){
          const id=(m[1]?.replaceAll("''","'")||m[2]||c.sheet)+'!'+m[3]+m[4];
          const target=locate(id);
          if(target&&id!==c.address&&!references.has(id)){
            references.add(id);
            const ref=btn(id,()=>draw(target.sheet,target),'folioChip');
            ref.dataset.reference=id;ref.dataset.hint=target.value||target.formula||'Пустая ячейка';group.append(ref);
          }
          if(references.size===10)break;
        }
        if(group.childElementCount)details.append(group);
      }
      const attrs=c.extra.filter(v=>!v.startsWith('='));
      if(attrs.length)details.append(small(attrs.join('  ·  ')));
    }
    function draw(sheet,sel=null,offset=null,colStart=null){
      const chosen=sheets.get(sheet);if(!chosen)return;
      state.sheet=sheet;
      const rows=[...chosen.rows],cols=[...chosen.cols].sort((a,b)=>a.length-b.length||a.localeCompare(b));
      const from=offset??Math.max(0,Math.floor(rows.findIndex(([i])=>i===sel?.num)/200)*200);
      const start=colStart??Math.max(0,Math.floor(cols.indexOf(sel?.col)/36)*36);
      frameBody.classList.toggle('pinnedCol',!start&&frameBody.clientWidth>=470&&cols.length>=4);
      const slice=cols.slice(start,start+36),table=node('table'),thead=node('thead'),header=node('tr');
      // На среднем окне помещаем короткую таблицу целиком, на узком прокручиваем по границе столбцов.
      const fit=slice.length>=4&&slice.length<=7&&frameBody.clientWidth>=37+slice.length*87;
      table.classList.toggle('tableFit',fit);
      if(fit){
        const group=node('colgroup'),first=node('col');first.style.width='36px';group.append(first);
        for(const c of slice){
          const col=node('col');
          const width=c===slice[1]?1.45:c===slice[0]?1.07:(slice.length-2.52)/(slice.length-2);
          col.style.width='calc('+(100*width/slice.length)+'% - '+(36*width/slice.length)+'px)';
          group.append(col);
        }
        table.prepend(group);
      }
      header.append(node('th',''));for(const c of slice)header.append(node('th',c));thead.append(header);
      const tb=node('tbody');table.append(thead,tb);
      let active=null;
      for(const [idx,items] of rows.slice(from,from+200)){
        const line=node('tr');line.append(node('th',idx));
        for(const letter of slice){
          const c=items.get(letter)||locate(sheet+'!'+letter+idx),slot=node('td');
          if(c){
            const b=btn(c.value||c.formula||' ',()=>pick(c,b),'sheetCell');b.dataset.cell=letter+idx;b.title=c.address+' · '+(c.value||c.formula||'Пусто');
            b.setAttribute('aria-label',b.title);if(!c.value&&!c.formula)b.dataset.empty='true';
            if(c.formula)b.dataset.function='yes';
            if(changedSet.has(c.address))b.classList.add('cellDelta');
            if(idx===(chosen.keys??=sheetKeys(chosen)).num)b.classList.add('colHead');
            if(c.address===sel?.address)active=b;slot.append(b);
          }
          line.append(slot);
        }
        tb.append(line);
      }
      frameBody.replaceChildren(table);
      if(fit)frameBody.scrollLeft=0;
      for(const tab of tabs.children)tab.setAttribute('aria-pressed',String(tab.dataset.name===sheet));
      tray.replaceChildren();
      for(const [k,text,row,col,skip] of [['left','Предыдущие строки',Math.max(0,from-200),start,from<=0],
        ['forward','Ещё строки',from+200,start,from+200>=rows.length],['left','Предыдущие столбцы',from,Math.max(0,start-36),!start],
        ['forward','Ещё столбцы',from,start+36,start+36>=cols.length]]){
        if(!skip)tray.append(tool(k,text,()=>draw(sheet,null,row,col)));
      }
      tray.append(small(fmt(rows.length)+' строк · '+fmt(cols.length)+' столбцов'),expand);
      if(sel)pick(sel,active);else say(sheet,'Выберите ячейку.');
      turn(table);
    }
    for(const [s,v] of sheets){
      const b=btn(s,()=>draw(s,[...v.rows.values()][0]?.values().next().value),'folioChip');
      b.dataset.name=s;tabs.append(b);
    }
    draw(begin.sheet,begin);
    if(changed.length){
      const change=btn('',()=>{
        const c=changed[(changed.findIndex(t=>t.address===state.address)+1)%changed.length];
        draw(c.sheet,c);
      },'folioAction');
      change.append(node('span','Изменённые значения    ·    '+fmt(changed.length)),icon('forward'));nav.append(change);
    }
    foot.prepend(tool('copy','Копировать значение',()=>{
      const v=locate(state.address);
      if(!v?.value){notice(v?.formula?'Значение формулы не сохранено.':'В ячейке нет значения.');return;}
      copy(v.value);
    }));
  }
  async function words(ctx){
    const {x,state,frame,tray,details,nav,get,live,turnTo,say,tool,inline,expand,foot}=ctx;
    const parse=s=>s.split('\n').filter(l=>l.includes('\t')).map(l=>l.split('\t'));
    const ls=parse(await get());if(!live())return;
    if(!ls.length)throw Error('Абзацы не распознаны.');
    const old=x.prior?parse(await get(x.prior).catch(()=>'')):[];
    if(!live())return;
    const text=el('wordPaper'),scroll=el('wordScroll',text);frame.replaceChildren(scroll);
    const buttons=new Map(),pageSize=350;
    const pick=i=>{
      state.i=i;
      for(const [index,b] of buttons)b.classList.toggle('picked',i===index);
      const [key,value]=ls[i],prev=old[i];say(key,value||'Пустой абзац');
      if(prev&&prev[0]===key&&prev[1]!==value)details.append(inline(prev[1]||'Пустой абзац','Ранее по этому адресу',()=>turnTo(x.prior,{i})));
    };
    const draw=i=>{
      i=Math.max(0,Math.min(ls.length-1,i));
      const start=Math.floor(i/pageSize)*pageSize,end=Math.min(start+pageSize,ls.length);
      buttons.clear();text.replaceChildren();tray.replaceChildren();
      for(let j=start;j<end;j++){
        const [key,value]=ls[j];
        const type=key.includes('Title')?'wordTitle':key.includes('Heading')?'wordHeading':key.startsWith('Таблица')?'wordCell':'wordP';
        const b=btn(value||' ',()=>pick(j),'wordBlock '+type);buttons.set(j,b);
        b.dataset.hint=key;text.append(b);
      }
      pick(i);scroll.scrollTop=Math.max(0,buttons.get(i).offsetTop-scroll.clientHeight*.43);
      if(start)tray.append(tool('left','Предыдущие абзацы',()=>draw(start-pageSize)));
      tray.append(small('Структура Word    /    '+(ls.length>pageSize?fmt(start+1)+'–':'')+fmt(end)+' из '+fmt(ls.length)));
      if(end<ls.length)tray.append(tool('forward','Ещё абзацы',()=>draw(end)));
      tray.append(expand);
    };
    const changed=ls.findIndex(([k,v],i)=>old[i]?.[0]===k&&v!==old[i]?.[1]);
    draw(state.i??(state.quote?ls.findIndex(([,v])=>v?.length>5&&state.quote.includes(v)):changed));
    if(ls.length>pageSize){
      const field=node('input');field.type='search';field.placeholder='Абзац или фраза';field.setAttribute('aria-label',field.placeholder);
      const run=()=>{
        const q=normalized(field.value);if(!q)return;
        if(/^\d+$/.test(q)&&Number(q)>0&&Number(q)<=ls.length){draw(Number(q)-1);return;}
        for(let j=1;j<=ls.length;j++){
          const i=(state.i+j)%ls.length;
          if(normalized(ls[i].join(' ')).includes(q)){draw(i);return;}
        }
        notice('Фраза не найдена в этой редакции.');
      };
      field.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();run();}};
      nav.append(el('folioCellSearch',field,tool('search','Искать в абзацах',run)));
    }
    foot.prepend(tool('copy','Копировать фрагмент',()=>copy(ls[state.i][1]||'')));
  }
  async function slides(ctx){
    const {x,state,frame,tray,details,nav,get,live,tool,foot,fact,inline,expand,switcher,again}=ctx;
    const raw=await get();if(!live())return;
    const slides=raw.split(/^# /gm).filter(v=>v.includes('ppt/slides/slide')).map(v=>{
      const [name,...rows]=v.split('\n');
      return {name,idx:Number(name.match(/Слайд (\d+)/)?.[1]),objects:rows.filter(l=>l.startsWith('Объект ')).map(l=>{
        const [id,title,kind,...data]=l.split('\t');
        const value=data.shift();
        const pos=value?.match(/^EMU (-?\d+),(-?\d+) \+ (\d+)×(\d+)$/);
        const box=pos&&pos.slice(1).map(Number);
        if(!pos)data.unshift(value);
        let text=kind==='grpSp'?'':data.shift()||'';
        const meta=Object.create(null);
        for(const entry of data){
          const k=entry.indexOf('=');if(k>0)meta[entry.slice(0,k)]=entry.slice(k+1);
        }
        return {id,title,kind,box,text,meta};
      })};
    }).sort((a,b)=>a.idx-b.idx);
    if(!slides.length)throw Error('Список слайдов пуст.');
    function draw(n){
      const slide=slides[n-1];if(!slide)return;
      const dir=n>=(state.page||1);
      const old=state.page;state.page=n;
      const board=el('slideBoard'),tabs=el('folioLayers slideLegend');
      const positioned=slide.objects.filter(s=>s.box);
      const rect=slide.name.match(/размер (\d+)×(\d+)/);
      const width=Number(rect?.[1])||Math.max(1,...positioned.map(({box:b})=>b[0]+b[2]))*1.1;
      const height=Number(rect?.[2])||Math.max(width*.61,...positioned.map(({box:b})=>b[1]+b[3]))*1.1;
      const targets=[];
      board.style.setProperty('--slide-ratio',String(width/height));
      board.style.aspectRatio=String(width/height);board.setAttribute('aria-label','Положение объектов слайда');
      const select=i=>{
        const t=slide.objects[i];if(!t)return;
        state.layer=i;
        for(const [j,item] of targets.entries()){
          item.hit?.classList.toggle('picked',i===j);item.b.setAttribute('aria-pressed',String(j===i));
        }
        const description=t.meta['Описание'];
        details.replaceChildren(eyebrow('Слайд '+n+'    /    '+t.id),node('p',t.title||t.kind,'folioSymbol'));
        const summary=[t.text,description].filter(Boolean).join('\n');
        if(summary)details.append(node('p',summary,'folioQuote'));
        const shade=t.meta['Фон']||t.meta['Цвет'];
        if(/^[a-f0-9]{6}$/i.test(shade)){
          const sample=fact(t.meta['Фон']?'Заливка':'Цвет текста','#'+shade.toUpperCase());
          const chip=node('span',null,'swatch');chip.style.backgroundColor='#'+shade;sample.querySelector('strong').prepend(chip);details.append(sample);
        }
        const family=t.meta['Гарнитура'],size=Number(t.meta['Размер'])/100;
        if(family||size)details.append(fact('Шрифт',[family,size?fmt(size)+' пт':''].filter(Boolean).join(' · ')));
        const mm=v=>fmt(Math.round(v/3600)/10);
        if(t.box){
          const [a,b,w,h]=t.box;
          details.append(fact('Размер, мм',mm(w)+' × '+mm(h)),fact('Положение, мм',mm(a)+' × '+mm(b)));
        }else details.append(small('Положение задано в макете или образце.'));
      };
      for(const [i,t] of slide.objects.entries()){
        const b=btn(t.title||t.id,()=>select(i),'folioChip');
        tabs.append(b);let hit=null;
        if(t.box&&(!t.meta['Родитель']||t.meta['Родитель']==='1')){
          const [a,top,w,h]=t.box;
          hit=btn('',()=>select(i),'slidePart');
          hit.style.left=a/width*100+'%';hit.style.top=top/height*100+'%';
          hit.style.width=w/width*100+'%';hit.style.height=h/height*100+'%';
          hit.dataset.hint=t.title||t.id;hit.setAttribute('aria-label',t.title||t.id);
          const angle=Number(t.meta['Поворот']||0)/60000;if(Number.isFinite(angle)&&angle)hit.style.rotate=angle+'deg';
          if(!t.text)hit.dataset.flat='fill';
          if(t.meta['Форма']==='ellipse')hit.dataset.shape='ellipse';
          hit.append(node('span',t.text||t.title||t.id));board.append(hit);
        }
        targets.push({b,hit});
      }
      nav.replaceChildren(tabs);
      const reuseButton=btn('',()=>reuse(x,slide.objects[state.layer],n,again),'folioAction');
      reuseButton.append(node('span','Применить в проекте'),icon('forward'));nav.append(reuseButton);
      frame.replaceChildren(board);
      if(!positioned.length)board.append(small('Геометрия задана образцом'));
      const legend=small(rect?'Схема объектов':'Относительные позиции');
      tray.replaceChildren(legend);
      if(x.renderer==='LibreOffice'&&x.images?.includes(n)&&x.pages===slides.length){
        // Совмещение по исходному размеру листа. Не привязываем к другому слайду при расхождении страниц.
        (async()=>{
          const p=await api('versions',{token:x.token,page:n});
          if(!p.image||!live()||!board.isConnected)return;
          const backdrop=node('img',null,'slideRender');backdrop.alt=name(x)+' · слайд '+n;backdrop.draggable=false;
          backdrop.src=p.image;await backdrop.decode();
          if(!board.isConnected||!live())return;
          if(rect&&Math.abs(backdrop.naturalWidth/backdrop.naturalHeight-width/height)>.05)return;
          board.prepend(backdrop);board.classList.add('inPrint');legend.textContent='Слайд '+n+'    /    LibreOffice';
        })().catch(()=>{if(board.isConnected)legend.textContent='Схема объектов';});
      }
      if(slides.length>1)tray.append(switcher('Предыдущий слайд','Следующий слайд',n,slides.length,draw));tray.append(expand);
      if(!targets.length){details.replaceChildren(small('Нет объектов для выбора.'));reuseButton.disabled=true;}
      else select(Math.min(targets.length-1,old===n?state.layer||0:0));
      turn(board,dir);
    }
    draw(state.page||1);
    foot.prepend(tool('copy','Копировать текст объекта',()=>copy(slides[state.page-1].objects[state.layer]?.text||'')));
  }
  function compareImages(left,right){
    if(!left||!right||left.token===right.token||left.ext!==right.ext)return false;
    if(left.ext==='svg')return [left,right].every(x=>x.keys?.includes('structure'));
    return [left,right].every(x=>x.pages>0&&x.images?.length)&&left.images.some(n=>right.images.includes(n));
  }
  // Геометрия относится к самому вектору. Единицы viewBox не подменяем миллиметрами.
  function vectorChanges(a,b){
    const names={r:'Радиус круга',rx:'Радиус по X',ry:'Радиус по Y',cx:'Центр по X',cy:'Центр по Y',
      fill:'Заливка',stroke:'Обводка','stroke-width':'Толщина обводки',width:'Ширина',height:'Высота',opacity:'Непрозрачность'};
    const left=[...a.querySelectorAll('*')],right=[...b.querySelectorAll('*')];
    if(left.length!==right.length||left.some((n,i)=>n.localName!==right[i].localName||n.id!==right[i].id))return '';
    const diff=[];
    for(let i=0;i<left.length;i++){
      const x=left[i],y=right[i];
      for(const [key,label] of Object.entries(names)){
        const v=x.getAttribute(key),w=y.getAttribute(key);
        if(v&&w&&v!==w&&v.length<=32&&w.length<=32&&!(key==='r'&&x.localName!=='circle'))diff.push(label+'   '+v+' → '+w);
      }
      if(diff.length>=2)break;
    }
    return diff.slice(0,2).join('   ·   ');
  }
  async function imagePair({pair,main,side,ticket,rows,versions,state,open,select,asText}){
    const vector=versions[0].ext==='svg',live=()=>ticket===active();
    paper.classList.remove('editionDiff');paper.classList.add('visualDiff');
    const viewport=el('proofLens'),layers=el('proofLayers'),handle=node('span'),line=el('proofBlade',handle);
    handle.append(icon('spanBoth'));
    const value=node('input',null,'proofRange');value.type='range';value.min='0';value.max='100';value.step='1';
    value.setAttribute('aria-label','Граница сравнения');value.value=String(state.boundary??50);
    const detail=node('p','','proofNote'),group=el('proofMarks'),toggles=el('proofTabs');
    const pending=small('Сопоставляю…','proofWaiting');pending.role='status';
    viewport.append(layers,pending,line,value);
    main.append(viewport,toggles);
    const file=name(versions[1]);
    side.append(eyebrow(versions[1].scope+'   /   '+(vector?'SVG':'Печатный вид')),title(file,57),detail,group);
    const use=(p,move=false)=>{
      if(move&&!matchMedia('(prefers-reduced-motion: reduce)').matches)viewport.classList.add('proofMove');
      else viewport.classList.remove('proofMove');
      state.boundary=p;value.value=String(p);viewport.style.setProperty('--boundary',p+'%');
      line.classList.toggle('edge',p===0||p===100);
      value.setAttribute('aria-valuetext','Исходная редакция '+p+' %, вторая '+(100-p)+' %');
      for(const b of toggles.querySelectorAll('button'))b.setAttribute('aria-pressed',String(Number(b.dataset.boundary)===p));
    };
    for(const [at,label] of [[100,'До'],[50,'Вместе'],[0,'После']]){
      const b=btn(label,()=>use(at,true),'proofPreset');b.dataset.boundary=at;toggles.append(b);
    }
    value.oninput=()=>use(value.valueAsNumber);value.ondblclick=()=>use(50,true);use(Number(value.value));
    const pages=vector?[1]:versions[0].images.filter(p=>versions[1].images.includes(p));
    if(!pages.includes(state.page))state.page=pages[0];
    const tray=el('proofPairTools'),tools=row(act('code','Сравнить по тексту',asText,'primary'));
    for(const [i,x] of versions.entries()){
      const other=versions[1-i],menu=node('select');
      menu.setAttribute('aria-label',i?'Вторая редакция':'Исходная редакция');
      const shortDate=new Intl.DateTimeFormat('ru-RU',{day:'2-digit',month:'2-digit',year:'2-digit',hour:'2-digit',minute:'2-digit',timeZone:'UTC'});
      for(const r of rows){
        const tag=mark(r),time=stamp(r.received);
        const text=short(tag,11)+'  ·  '+shortDate.format(new Date(r.received)).replace(',','');
        const option=new Option(text,r.token);option.title=tag+' · '+time;
        option.disabled=r.token===other.token;menu.add(option);
      }
      menu.value=x.token;menu.title=mark(x)+' · '+stamp(x.received);
      menu.setAttribute('aria-description',menu.title);
      menu.onchange=()=>safe(()=>select(i,menu.value));
      const dot=small(i?'02':'01');
      const go=act('out','Открыть '+(i?'вторую':'исходную')+' редакцию',()=>open(x,state.page));
      group.append(el('proofVersion',dot,menu,go));
    }
    const dims=el('proofSize'),marks=el('proofStamp');
    const utc=small('UTC','proofUTC');utc.title='Даты редакций указаны по всемирному времени';group.append(utc);
    let order=0;
    const jump=step=>{const n=pages[pages.indexOf(state.page)+step];if(n)return render(n);};
    const prev=act('left','Предыдущая пара страниц',()=>jump(-1)),next=act('forward','Следующая пара страниц',()=>jump(1));
    const page=node('select',null,'proofPage');page.setAttribute('aria-label','Номер страницы в обеих редакциях');
    if(!vector&&pages.length>1){
      for(const n of pages)page.add(new Option('Стр. '+n,String(n)));
      page.onchange=()=>safe(()=>render(Number(page.value)));
      marks.append(prev,page,next);
    }
    if(vector){
      for(const [shade,name] of [['clear','Прозрачность'],['light','Белый фон'],['dark','Тёмный фон']]){
        const b=btn('',()=>color(shade),'proofTone');
        b.dataset.bg=shade;b.dataset.hint=name;b.setAttribute('aria-label',name);marks.append(b);
      }
      function color(shade){
        viewport.dataset.bg=state.shade=shade;
        for(const b of marks.children)b.setAttribute('aria-pressed',String(b.dataset.bg===shade));
      }
      color(state.shade||'clear');
    }
    tray.append(marks,tools);side.append(dims,tray);
    async function picture(x,n,current){
      const img=node('img');img.draggable=false;img.alt=mark(x)+' · '+name(x)+(vector?'':' · '+n);
      let clean=null,omitted=0,scale='';
      if(vector){
        const raw=await versionText(x.token,'structure',current,3000000);
        if(!current())return;
        ({clean,omitted}=svgSubset(raw));scale=clean.getAttribute('viewBox')||'';
        img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new XMLSerializer().serializeToString(clean));
      }else{
        const p=await api('versions',{token:x.token,page:n});
        if(!current())return;
        if(!p.image)throw Error('Для этой страницы доступен только текст.');
        img.src=p.image;
      }
      await img.decode();if(!current())return;
      if(!vector)scale=img.naturalWidth+' × '+img.naturalHeight;
      return {img,clean,scale,omitted};
    }
    async function render(n){
      const tick=++order,current=()=>live()&&tick===order;
      state.page=n;page.value=String(n);prev.disabled=n===pages[0];next.disabled=n===pages.at(-1);
      pending.hidden=false;pending.textContent='Сопоставляю…';layers.replaceChildren();detail.textContent=dims.textContent='';
      line.hidden=value.hidden=toggles.hidden=true;
      try{
        if(!n)throw Error('Нет страницы, подготовленной для обеих редакций.');
        const [old,now]=await Promise.all(versions.map(x=>picture(x,n,current)));
        if(!current())return;
        // Два слоя не просвечивают друг через друга даже у прозрачного SVG.
        layers.append(old.img,now.img);pending.hidden=true;line.hidden=value.hidden=toggles.hidden=false;
        detail.textContent=vector?vectorChanges(old.clean,now.clean):
          'Страница '+n+' · '+(versions[1].renderer==='LibreOffice'?'LibreOffice':'PDF');
        const source=vector?'viewBox ':'';
        dims.textContent=(old.scale===now.scale?(old.scale?source+old.scale:''):source+old.scale+'  /  '+now.scale+' · вписано по центру');
        if(old.omitted||now.omitted)dims.append(small('Упрощённый SVG · пропусков '+old.omitted+' / '+now.omitted));
        turn(layers);
      }catch(e){if(current())pending.textContent=e.message||'Сравните доступный текст.';}
    }
    await render(state.page);
  }
  async function versionText(token,key,live,limit=12582912){
    let offset=0,result='';
    do{
      const data=await api('versions',{token,key,offset});
      if(!live())return '';
      result+=data.text;
      if(data.next!=null&&(data.next<=offset||data.next>limit)||result.length>limit)throw Error('Разворот слишком велик. Доступно чтение по частям.');
      offset=data.next;
    }while(offset!=null);
    return result.replace(/\r\n?/g,'\n');
  }
  return {can,read,jump,byToken,compareImages,imagePair};
};
