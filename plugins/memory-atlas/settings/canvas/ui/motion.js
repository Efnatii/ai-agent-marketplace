'use strict';
const motionSystem=window.matchMedia('(prefers-reduced-motion:reduce)');
const reduce={get matches(){return motionSystem.matches||document.getElementById('atlas')?.dataset.motion==='quiet';}};
const icons={
 signal:'M2.5 12h4l3.1-8.2L14 20l3-8h4.5',
 journal:'M9 5h12M9 12h12M9 19h12M3 5h1m-1 7h1m-1 7h1',
 sort:'M4 7l3-3 3 3M7 4v16M14 17l3 3 3-3M17 20V4',
 browser:'M2.5 7V5a2 2 0 0 1 2-2h15a2 2 0 0 1 2 2v6M2.5 7h19M2.5 7v10a2 2 0 0 0 2 2H9m4-6-1.5 1.5a3 3 0 0 0 4.25 4.25l1-1m1.25-3.5 1-1a3 3 0 0 1 4.25 4.25L21 19m-6-3 4 0',
 pause:'M9 6v12M15 6v12',
 down:'M12 4v16m-6-6 6 6 6-6',
 refresh:'M4 10a8 8 0 1 1 .5 6M4 4v6h6',
 left:'M20 12H4m7-7-7 7 7 7',out:'M5 19 19 5M6 5h13v13',document:'M5 2h10l4 4v16H5zM14 2v6h5M8 12h8M8 16h6',
 close:'m5 5 14 14m-14 0L19 5',plus:'M4 12h16M12 4v16',search:'M18 10.5A7.5 7.5 0 1 1 3 10.5a7.5 7.5 0 0 1 15 0Zm-2.2 5.3L21 21',
 photo:'M3 4h18v16H3zm0 13 6-7 4 5 4-4 4 5M15 7a1 1 0 1 0 .1 0',file:'M3 5h7l3 3h8v12H3zm0 6h18',
 clock:'M12 3a9 9 0 1 0 .01 0M12 6v6l4 2',world:'M12 3a9 9 0 1 0 .01 0M3 12h18M12 3c-6 5-6 13 0 18M12 3c6 5 6 13 0 18'
};
function icon(k){
 if(k==='axis')return '<svg viewBox="0 0 100 100" fill="currentColor" aria-hidden="true">'+[0,90,180,270].map(a=>'<path transform="rotate('+a+' 50 50)" d="M50 1 64 36 96 48 69 48 50 30 39 40Z"/>').join('')+'</svg>';
 if(k==='vintage')return '<svg viewBox="0 0 100 100" fill="currentColor" aria-hidden="true"><path d="M50 2 61 39 98 50 61 61 50 98 39 61 2 50 39 39Z"/></svg>';
 return '<svg viewBox="0 0 24 24" width="18" height="18" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" fill="none" aria-hidden="true"><path d="'+icons[k]+'"/></svg>';
}

// Первая опубликованная страница или обозначение формата, если её нет.
const AtlasPrint = {
  excerpt(s){
    return this.compact(s).replace(/(?:^|\s)#{1,6}\s+/g,' ').replace(/\[([^\]]+)\]\([^)]+\)/g,'$1').replace(/[*_]{2}|`{1,3}/g,'').replace(/^\s*[-•]\s+/,'').trim();
  },
  // Обозначение читается и без титульного листа. Роль узла важнее расширения служебной копии.
  format(x){
    if(['web','query','answer','gap','section','part','change','basis','tag'].includes(x.role))return '';
    const ext=String(x.ext||String(x.title||'').match(/\.([\p{L}0-9_]{1,12})(?:\s+[·—]|$)/u)?.[1]||
      String(x.name||'').match(/\.([\p{L}0-9_]{1,12})$/u)?.[1]||'').replace(/^\./,'').toLowerCase();
    return ext==='atlas'||ext==='md'&&x.kind&&x.kind!=='knowledge'?'':ext;
  },
  symbol(x){
    const role=x.role;
    if(role==='query')return 'search';
    if(role==='answer')return x.catalogue?'catalog':'answer';
    if(role==='change')return x.op==='delete'?'trash':x.op==='submit'?'tray':x.op==='add'?'plus':'pencil';
    if(role==='section'||role==='basis')return 'layers';
    if(role==='tag')return 'tag';
    if(role==='archived')return 'archive';
    if(role==='knowledge')return 'note';
    if(role==='gap'||x.warn)return 'alert';
    if(role==='part')return 'split';
    if(role==='web'||x.kind==='web')return 'world';
    if(x.stage==='sealed')return 'lock';
    if(x.kind==='receipt')return 'history';
    if(x.kind==='guide')return 'book';
    const t=this.format(x);
    if(t==='pdf')return 'leafPDF';
    if(/^(csv|xls[xmb]?|ods|tsv)$/.test(t))return 'cellGrid';
    if(/^(pptx?|odp|key)$/.test(t))return 'slides';
    if(/^(dwg|cdw|dxf|step|stp|svg|eps|ai|psd|cdr|kicad_pcb)$/.test(t))return 'bezier';
    if(/^(gif|webp|jpeg|jpg|png|heic|tiff?|bmp|avif)$/.test(t))return 'photo';
    if(/^(js|jsx|mjs|cjs|ts|tsx|py|html|xml|css|sql|json|sh|ps1|cs|cpp|c|go|ini|toml|yaml|yml|rs|java)$/.test(t))return 'code';
    if(/^(mp[34]|mov|avi|m4[av]|wav|flac|webm|mkv|ogg)$/.test(t))return 'media';
    if(/^(7z|zip|rar|tar|gz)$/.test(t))return 'archive';
    if(t&&t!=='md')return 'document';
    const dict={procedure:'route',note:'note',knowledge:'document',object:'network',guide:'book',
      evidence:'inspect',collection:'file'};
    return Object.hasOwn(dict,x.kind)?dict[x.kind]:role==='edition'?'layers':role==='attachment'?'link':'document';
  },
  // Одна подпись для всех масштабов, без выдуманного содержимого и технических путей к копиям.
  describe(x){
    const roles={query:'Запрос',answer:x.catalogue?'Обзор':x.passCount>1?'Ответ '+x.pass+' из '+x.passCount:'Ответ',
      part:'Часть запроса',web:'Веб-источник',change:'Изменение',section:'Раздел',basis:'Основание',archived:'Архив',
      edition:x.current?'Текущая версия':'Редакция',gap:'Без ответа',tag:'Метка',attachment:'Вложение',knowledge:'Запись'};
    const kinds={note:'Заметка',guide:'Руководство',receipt:'Паспорт',evidence:'Извлечение',object:'Объект',
      knowledge:'Документ',procedure:'Навык',collection:'Коллекция',web:'Веб-источник'};
    const label=Object.hasOwn(roles,x.role)?roles[x.role]:Object.hasOwn(kinds,x.kind)?kinds[x.kind]:x.role==='related'?'Связь':'Источник';
    const ext=this.format(x).toUpperCase(),title=this.compact(x.title||x.name||label);
    const token=x.cover||x.sample?.cover;
    const hints=[label];
    if(ext)hints.push(ext);
    if(x.role==='web'&&x.url){try{hints.push(new URL(x.url).hostname);}catch{}}
    else if(x.pages)hints.push(x.pages+' стр.');
    else if(x.edition)hints.push('№ '+x.edition);
    else if(x.line)hints.push('строка '+x.line);
    else if(x.role==='change'&&x.stage==='review')hints.push('на проверке');
    const info=[x.excerpt,x.sample?.name,x.outline?.slice(0,3).join(' · '),x.relation,x.git?'Git · '+x.git:'']
      .map(t=>this.excerpt(t)).find(t=>t&&t!==title&&!title.startsWith(t+' · '));
    return {label,title,token,tag:hints.join(' · '),info:this.cut(info||'',155),symbol:this.symbol(x)};
  },
  compact(s){return String(s||'').replace(/\[\[([^\]\n]+?)\]\]/g,'$1').replace(/\s+/g,' ').trim();},
  cut(s,n){
    const t=this.compact(s);
    if(t.length<=n)return t;
    const a=t.slice(0,n).replace(/\s+\S*$/,'').replace(/[,.:;––\s]+$/,'');
    return (a.length>=n*.53?a:t.slice(0,n-1))+'…';
  },
  title(s){
    const clean=this.compact(s);
    const stem=clean.replace(/^как (?:сохранить|подготовить|найти|получить|проверить|открыть|настроить|использовать|создать|собрать|выбрать|передать|применять|разметить|оформить|выпустить|оформлять) /i,'').replace(/[?!.]+$/,'');
    const t=stem.length>=7&&stem.length<clean.length&&!/^(?:в|с|из|на|при|по|для|во|к|ли|без) /i.test(stem)?stem:clean;
    return t.slice(0,1).toLocaleUpperCase('ru')+t.slice(1);
  },
  headline(h,raw){
    const s=this.compact(raw),a=s.split(' ');let split=0,best=Infinity;
    for(let i=1;i<a.length;i++){
      if(/^(?:[ивсако]|из|при|по|как|на|об|о|для|не|под|или|без|от|во|со|над|до|у|её)$/i.test(a[i-1]))continue;
      const left=a.slice(0,i).join(' ').length,right=a.slice(i).join(' ').length;
      const cost=Math.abs(left-right)+(Math.min(left,right)<3?8:0);
      if(cost<best){split=i;best=cost;}
    }
    const add=(tag,v)=>{const el=document.createElement(tag);el.textContent=v;h.append(el);};
    h.replaceChildren();h.dataset.length=s.length>47?'long':s.length>30?'medium':'short';
    if(split&&s.length>12){add('span',a.slice(0,split).join(' '));h.append(' ');add('em',a.slice(split).join(' '));}
    else add('span',s);
  },
  images:new Map(),waiting:new Map(),loads:0,
  picture(el,token){
    if(!token||!this.firstPage||!/^\d{6}-\d{6}-[a-f0-9]{8}$/.test(token))return;
    el.dataset.cover=token;
    const show=url=>{
      if(!url||el.dataset.cover!==token)return;
      const image=new Image();
      image.alt='';image.decoding='async';image.draggable=false;
      image.onload=()=>{
        if(el.dataset.cover!==token)return;
        el.classList.add('withPaper');
        el.querySelector('img')?.remove();el.append(image);
      };
      image.src=url;
    };
    if(this.images.has(token)){show(this.images.get(token));return;}
    if(!this.waiting.has(token))this.waiting.set(token,[]);
    this.waiting.get(token).push({el,show});
    if(!this.scheduled)this.scheduled=requestAnimationFrame(()=>{this.scheduled=0;this.pump();});
  },
  pump(){
    for(const [token,list] of this.waiting){
      if(this.loads>=3)break;
      if(list.loading)continue;
      if(!list.some(x=>x.el.isConnected&&x.el.dataset.cover===token)){this.waiting.delete(token);continue;}
      list.loading=true;this.loads++;
      Promise.resolve().then(()=>this.firstPage(token)).then(url=>{
        if(!url||!url.startsWith('data:image/png;base64,'))return;
        // В кэше только уменьшенные копии, без байтов исходного документа.
        const image=new Image();image.src=url;
        return image.decode().then(()=>{
          const scale=Math.min(1,432/Math.max(image.width,image.height));
          const canvas=document.createElement('canvas');
          canvas.width=Math.max(1,Math.round(image.width*scale));canvas.height=Math.max(1,Math.round(image.height*scale));
          const ctx=canvas.getContext('2d');ctx.imageSmoothingQuality='high';
          ctx.drawImage(image,0,0,canvas.width,canvas.height);
          const thumb=canvas.toDataURL();
          if(this.images.size>=42)this.images.delete(this.images.keys().next().value);
          this.images.set(token,thumb);
          for(const record of list)record.show(thumb);
        });
      }).catch(()=>{}).finally(()=>{this.loads--;this.waiting.delete(token);this.pump();});
    }
  },
  plate(el,x,i,deferred=false){
    const {label,symbol,token}=this.describe(x);
    el.setAttribute('aria-hidden','true');el.replaceChildren();
    const add=(tag,cls,s='')=>{const t=document.createElement(tag);t.className=cls;t.textContent=s;el.append(t);return t;};
    delete el.dataset.category;delete el.dataset.cover;
    const format=this.format(x).toUpperCase();
    const category=x.role==='section';
    const family=({cellGrid:'grid',slides:'slide',bezier:'vector',leafPDF:'pdf',code:'code',
      photo:'vector',split:'part',tag:'tag',document:'word'})[symbol]||'file';
    {
      const typed=category?'section':family;
      el.className='mini typePlate '+typed;
      const badge=category?(this.cut(x.title||label,19)):typed==='part'?String(x.index||i+1).padStart(2,'0'):
        ['history','book'].includes(symbol)?label:format||label;
      const art=add('span','plateArt');art.innerHTML=icon(symbol);
      add('b','plateKind',badge);
      if(category)el.dataset.category=x.kind||'note';else delete el.dataset.category;
      if(typed==='code'&&x.outline?.length){
        const lines=add('span','plateOutline'),bar=document.createElement('b');
        bar.textContent=String(x.title||x.object||format).slice(0,25);lines.append(bar);
        for(const text of x.outline.slice(0,4)){
          const code=document.createElement('code'),word=document.createElement('i');
          word.textContent=text.split(' ')[0];code.append(word,text.slice(word.textContent.length));lines.append(code);
        }
      }
      if(!category&&token){
        if(deferred)el.dataset.preview=token;
        else this.picture(el,token);
      }
    }
  },
  animate(el,keyframes,config){
    if(reduce.matches||!el)return;
    const old=el.__transition;old?.cancel();
    el.__transition=el.animate(keyframes,{duration:460,easing:'cubic-bezier(.2,.8,.2,1)',...config});
  }
};
Object.assign(icons,{
 book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1zm0 0v14',
 note:'M4 3h16v12l-6 6H4zm10 18v-6h6M8 8h8M8 12h4',
 media:'M12 2.75a9.25 9.25 0 1 0 .01 0M10 8.5l6 3.5-6 3.5z',
 archive:'M3 4h18v5H3zM5 9v11h14V9M10 13h4',
 inspect:'M13 21H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7l5 5v2m-5-7v5h5M8 12h2m-2 4h1m10.5-.5a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0ZM18.6 18.1 22 21.5',
 eye:'M2 12C4.4 7.5 8 5 12 5s7.6 2.5 10 7c-2.4 4.5-6 7-10 7s-7.6-2.5-10-7Zm13 0a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
 bold:'M7 12h7a4 4 0 0 0 0-8H7v16h8a4 4 0 0 0 0-8h-1M8 4v16',
 italic:'M11 4h8M5 20h8M15 4 9 20',
 repeat:'M4 10a8 8 0 0 1 14-3l2 2m0-5v5h-5M20 14a8 8 0 0 1-14 3l-2-2m0 5v-5h5',
 dice:'M7 3h10q4 0 4 4v10q0 4-4 4H7q-4 0-4-4V7q0-4 4-4ZM7.6 7.6h.5v.5h-.5zM12 12h.5v.5H12ZM16 16h.5v.5H16Z',
 cellGrid:'M3 4h18v16H3zM3 9h18M3 14.5h18M9 4v16M15 9v11',
 leafPDF:'M5 4c0-1 .6-2 2-2h7l5 5v13c0 1-.7 2-2 2H7c-1.4 0-2-.7-2-2V4Zm9-2v6h5M8 16c5-1 6-7 3-7-2 0 3 8 5 6 1-2-5-3-8 1z',
 bezier:'M3 17q8-25 18 0M3 6h18M10 4h4v4h-4zM1 16h4v4H1zM19 16h4v4h-4z',
 slides:'M3 5h18v13H3zM3 9h18M7 12h6M7 15h4M16 12h2v3h-2z',
 alert:'M12 3 2 20h20L12 3Zm0 6v5m0 3v.1',
 download:'M4 16v4h16v-4M12 3v12m-5-5 5 5 5-5',
 forward:'M4 12h16M13 5l7 7-7 7',chevron:'m6 9 6 6 6-6',send:'M12 20V4m-7 7 7-7 7 7',
 minus:'M5 12h14',stop:'M6 6h12v12H6z',check:'m4 12 5 5L20 6',
 fit:'M3 9V5a2 2 0 0 1 2-2h4M15 3h4a2 2 0 0 1 2 2v4M21 15v4a2 2 0 0 1-2 2h-4M9 21H5a2 2 0 0 1-2-2v-4M12 9a3 3 0 1 1-.01 0',
 organize:'M4 4h6v6H4zM14 14h6v6h-6zM14 7h6m-3-3v6M4 17h6m-3-3v6',
 layers:'m3 7 9-4 9 4-9 4-9-4Zm0 5 9 4 9-4M3 17l9 4 9-4',
 catalog:'M3 4h4v16H3zM10 4h3v16h-3zM15 5l3-1 4 15-3 1z',
 answer:'M6 18H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-8l-5 3v-3ZM8 9h8m-8 4h5',
 receipt:'M5 3h14v18l-3.5-2-3.5 2-3.5-2L5 21zM9 8h6M9 12h5',
 link:'M10 13a4 4 0 0 0 6 0l4-4a4 4 0 0 0-6-6l-2 2M14 11a4 4 0 0 0-6 0l-4 4a4 4 0 0 0 6 6l2-2',
 pencil:'m14 6 4 4m-15 11 5-1L21 7a2 2 0 0 0 0-3l-1-1a2 2 0 0 0-3 0L4 16z',
 lock:'M6 10h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2Zm2 0V7a4 4 0 0 1 8 0v3M12 14v3',
 copy:'M9 8h10a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2Zm-6 7V5a2 2 0 0 1 2-2h10',
 branch:'M6 4v11a4 4 0 0 0 4 4h8M6 4v3a4 4 0 0 0 4 4h8M15 8l3 3-3 3',
 enlarge:'M4 10V4h6M14 4h6v6M20 14v6h-6M10 20H4v-6',
 exact:'M4 8V5h16v3M12 5v14m-4 0h8M3 19h1m16 0h1',
 tune:'M4 7h3m5 0h8M4 17h8m5 0h3M7 5h5v4H7zM12 15h5v4h-5z',
 tray:'M4 6h16l2 9v4H2v-4zM2 14h6l1 2h6l1-2h6',
 info:'M12 3a9 9 0 1 0 .01 0M12 11v5m0-9v.25',
 code:'m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
 split:'M12 3v18M8 5H5a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h3m8 0h3a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3',
 spanBoth:'M2 12h20M7 7l-5 5 5 5m10-10 5 5-5 5',
 shrink:'M4 10h6V4m4 0v6h6m0 4h-6v6m-4 0v-6H4',
 route:'M6 3a3 3 0 1 0 .1 0M18 15a3 3 0 1 0 .1 0M9 6h6a3 3 0 0 1 0 6H9a3 3 0 0 0 0 6h6',
 block:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M6 6l12 12',
 trash:'M3 6h18M9 6V3h6v3m4 0-.9 13a2 2 0 0 1-2 2H7.9a2 2 0 0 1-2-2L5 6m5 4v7m4-7v7',
 tag:'M3 3h7l11 11-7 7L3 10V3zm4 4a1 1 0 1 0 0 .1',
 calendar:'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2M3 10h18M8 3v4m8-4v4M7 14h2m4 0h3m-9 3h2',
 pin:'M14 3l7 7-3 1-4 4-1 5-9-9 5-1 4-4zM8 16l-5 5',
 upload:'M4 16v4h16v-4M12 16V4M7 9l5-5 5 5',
 history:'M3 11a9 9 0 1 1 0 3M3 5v6h6M12 7v5l3 2',
 network:'M6 4a2 2 0 1 0 .1 0M18 5a2 2 0 1 0 .1 0M12 16a2 2 0 1 0 .1 0M8 7l8 .5m-9 1 4 8m6-7-4 7'
});
const modes=['sky','print','desk'];
const clamp=(x,a,b)=>Math.max(a,Math.min(x,b));
const NS='http://www.w3.org/2000/svg';
function track(svg,d,color,alpha,width,gap,play){
 const path=document.createElementNS(NS,'path');
 for(const [k,v] of Object.entries({d,fill:'none',stroke:color,opacity:alpha,'stroke-linecap':'round','stroke-width':width}))path.setAttribute(k,v);
 if(gap)path.setAttribute('stroke-dasharray',gap);
 else if(play&&!reduce.matches){path.setAttribute('pathLength',1);path.setAttribute('stroke-dasharray','1');path.style.animation='svTrace .78s cubic-bezier(.25,.68,.26,1) both'}
 svg.append(path);
}
function center(item,base){
 const a=item.getBoundingClientRect(),b=base.getBoundingClientRect();
 const style=getComputedStyle(base),sx=b.width/parseFloat(style.width)||1,sy=b.height/parseFloat(style.height)||1;
 return [(a.x+a.width/2-b.x)/sx,(a.y+a.height/2-b.y)/sy];
}
function makeTide(surface){
 const canvas=document.createElement('canvas');canvas.className='tide';canvas.setAttribute('aria-hidden','true');surface.prepend(canvas);
 const ctx=canvas.getContext('2d');let frame=0,previous=0,on=false,inside=false;
 function paint(now){
  const w=surface.clientWidth,h=surface.clientHeight,scale=Math.min(2,window.devicePixelRatio||1);if(!w||!h)return;
  if(canvas.width!==Math.round(w*scale)||canvas.height!==Math.round(h*scale)){canvas.width=Math.round(w*scale);canvas.height=Math.round(h*scale)}
  ctx.setTransform(scale,0,0,scale,0,0);ctx.clearRect(0,0,w,h);
  const t=reduce.matches?0:now*.00037,pi=Math.PI,small=w<665;
  const gradient=ctx.createLinearGradient(0,0,w,0);
  for(const [x,c] of [[0,'#83b6fd'],[.28,'#749ffc'],[.5,'#615ffd'],[.73,'#8d71ff'],[1,'#93b7ff']])gradient.addColorStop(x,c);
  ctx.strokeStyle=gradient;ctx.globalCompositeOperation='lighter';
  for(let i=0;i<57;i++){
   const p=i/56;
   ctx.beginPath();ctx.lineWidth=.85;ctx.globalAlpha=.036+.17*(1-p)**4;
   for(let j=0;j<=138;j++){
    const u=j/138,m=Math.sin(u*2*pi-.7+t*.46+p*1.14),s=Math.cos(u*pi*4.44-.34-t*.38+p*1.24);
    const v=h*.5+h*(small?.185:.149)*(m*.83+s*.34+.22*Math.sin(t+u*2*pi*1.37))+h*(p-.44)*(.22+.03*Math.sin(u*11+t))*(.5+.62*Math.cos(u*6.28+t*.6+1));
    if(j===0)ctx.moveTo(0,v);else ctx.lineTo(u*w,v);
   }
   ctx.stroke();
  }
  ctx.globalAlpha=1;
 }
 function tick(now){frame=0;if(!inside||!on||document.hidden)return;if(now-previous>55){paint(now);previous=now}if(!reduce.matches)frame=requestAnimationFrame(tick)}
 function show(b){on=b;if(frame)cancelAnimationFrame(frame);frame=0;if(b&&inside&&!document.hidden){paint(performance.now());if(!reduce.matches)frame=requestAnimationFrame(tick)}}
 new IntersectionObserver(items=>{inside=items[0].isIntersecting;show(on)}).observe(surface);
 document.addEventListener('visibilitychange',()=>show(on));return {show};
}
function makeOrb(canvas){
 const ctx=canvas.getContext('2d');
 let width=0,height=0,frame=0,last=0,visible=false,power=.85,mouseX=0,mouseY=0,lastX=0,lastY=0;
 let seed=76211;
 const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
 const pi=Math.PI,tau=pi*2;
 const dots=Array.from({length:9300},(_,i)=>{
  let v=rand(),u=rand()*tau,scat=rand()**3;
  let a=v*tau,b=u;
  return [a,b,.85+rand()*.32,scat,rand(),rand()*tau];
 });
 const stars=Array.from({length:165},()=>[rand(),rand(),rand(),rand()*tau]);
 const colors=['#6c63ff','#645fff','#6d69ff','#a480ff','#5b89ff','#51acff','#5accff','#86beff','#c6bdff','#def0ff'];
 function pause(){if(frame)cancelAnimationFrame(frame);frame=0}
 function tick(now){
  frame=0;if(!visible||document.hidden)return;
  if(now-last>42)paint(now);if(!reduce.matches)frame=requestAnimationFrame(tick);
 }
 function paint(now){
  last=now;let dpr=Math.min(window.devicePixelRatio||1,2),w=canvas.clientWidth,h=canvas.clientHeight;if(!w||!h)return;
  if(width!==w||height!==h||canvas.width!==Math.round(w*dpr)){width=w;height=h;canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr)}
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
  const t=reduce.matches?0:now*.00018,cx=w*.5,cy=h*.5,r=Math.min(h*.352,w*.305);
  lastX+=.06*(mouseX-lastX);lastY+=.06*(mouseY-lastY);
  ctx.globalCompositeOperation='source-over';ctx.fillStyle='#b9dafd';
  for(const [x,y,a,p] of stars){ctx.globalAlpha=(.2+.22*Math.sin(t*3+p))*a+.09;let k=a*1.3+.28;ctx.fillRect(x*w,y*h,k,k)}
  orbit(ctx,t,cx,cy,r,power,lastX,lastY,1);
 }
 function orbit(ctx,t,cx,cy,r,power,dx=0,dy=0,density=.65){
  if(!(r>0)||power<=0)return;
  ctx.save();ctx.globalCompositeOperation='source-over';
  ctx.globalAlpha=power;const glow=ctx.createRadialGradient(cx,cy,0,cx,cy,r*1.6);
  glow.addColorStop(0,'#090f275d');glow.addColorStop(.31,'#264eaa63');glow.addColorStop(.58,'#5642c553');glow.addColorStop(1,'#40329700');
  ctx.fillStyle=glow;ctx.fillRect(cx-r*1.6,cy-r*1.6,r*3.2,r*3.2);
  ctx.globalCompositeOperation='lighter';
  const cos=Math.cos,sin=Math.sin,angle=.59+.21*sin(.7*t)+.21*dx,sa=sin(angle),ca=cos(angle),tilt=-.36+dy*.17+.06*cos(.8*t),ct=cos(tilt),st=sin(tilt);
  const grad=ctx.createLinearGradient(cx-r,cy-r,cx+r,cy+r);
  grad.addColorStop(0,'#658bff');grad.addColorStop(.27,'#8172ff');grad.addColorStop(.6,'#61c4ff');grad.addColorStop(1,'#c397ff');
  ctx.strokeStyle=grad;
  const wires=Math.round(64*density),points=Math.round(56+68*density);
  for(let i=0;i<wires;i++){
   const s=i/(wires-1),b0=s*tau;
   ctx.lineWidth=i%8?.56:1.04;ctx.globalAlpha=(i%8?.095:.21)*power;ctx.beginPath();
   for(let j=0;j<=points;j++){
    const a=j/points*tau,b=b0+.67*t+.75*sin(a*3-.9*t)+a*2;
    const rad=.78+.20*cos(b)+.083*sin(a*3-.76*t+b0*.32)+.038*sin(5*a+b);
    const xx=rad*cos(a),yy=rad*sin(a),zz=.31*sin(b)+.11*cos(2*a-.9*t);
    const py=yy*ca-zz*sa,d=1/(1-(zz*ca+yy*sa)*.19);
    const X=cx+r*(xx*ct-py*st)*d,Y=cy+r*(xx*st+py*ct)*d;
    if(j)ctx.lineTo(X,Y);else ctx.moveTo(X,Y)
   }
   ctx.stroke();
  }
  const count=Math.floor(dots.length*density),scale=Math.min(1,.57+r*.0034);
  for(let i=0;i<count;i++){
   const [a0,b,m,s,q,p]=dots[i];
   const a=a0+.24*t,ab=b+.8*t+.44*sin(3*a-t),bump=.12*sin(3*a-.7*t)+.07*cos(5*a+ab+1.4*t);
   const radius=.716+bump+(.232+.068*cos(2*a+t))*cos(ab)+s*.22*sin(p+1.1*t);
   let x=cos(a)*radius,y=sin(a)*radius,z=.35*sin(ab)+.18*cos(2*a-.9*t)+s*.34*cos(p+t);
   let yy=y*ca-z*sa,zz=z*ca+y*sa;
   let depth=1/(1-zz*.19),u=(x*ct-yy*st)*depth,v=(x*st+yy*ct)*depth;
   let px=cx+u*r,py=cy+v*r,k=clamp(.65+.4*zz,.18,1.1);
   let alpha=power*(.25+q*.62)*k*(1-s*.48);
   let size=(.53+q*.8)*depth*(.8+zz*.38)*m*scale;
   if(q>.986){size*=1.53;alpha*=1.75}
   ctx.globalAlpha=Math.min(1,alpha);
   let group=u+v*.45>.1?3:0;
   if(sin(a*2-1.6+t*.36)>.45)group=2;
   let color=clamp(group+Math.floor(1.48+zz*2.35+q*2.4),0,9);
   ctx.fillStyle=colors[color];ctx.fillRect(px,py,size,size);
  }
  ctx.restore();
 }
 AtlasPrint.orbit=orbit;
 function draw(){if(!canvas.clientWidth||!visible)return;paint(performance.now());if(!reduce.matches&&!frame)frame=requestAnimationFrame(tick)}
 canvas.parentElement.addEventListener('pointermove',ev=>{let b=canvas.getBoundingClientRect();if(!b.width||!b.height)return;mouseX=2*(ev.clientX-b.x)/b.width-1;mouseY=2*(ev.clientY-b.y)/b.height-1});
 canvas.parentElement.addEventListener('pointerleave',()=>{mouseX=0;mouseY=0});
 document.addEventListener('visibilitychange',()=>{if(document.hidden)pause();else draw()});
 return {draw,pause,intensity:x=>{power=x},visible:x=>{visible=x;if(!x)pause()}};
}
