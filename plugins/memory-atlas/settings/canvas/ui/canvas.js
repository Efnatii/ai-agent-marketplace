(()=>{
const root=document.getElementById('atlas');
const template=document.getElementById('atlas-window');
const view=root.querySelector(".sv");let id=0;
 view.append(template.content.cloneNode(true));
 const $=s=>view.querySelector(s),all=s=>Array.from(view.querySelectorAll(s));
 all('[data-icon]').forEach(el=>{el.outerHTML=icon(el.dataset.icon)});
 const surface=$('.surface'),graph=$('.graph'),scene=$('.scene'),threads=$('.threads'),bridges=$('.bridges'),result=$('.result'),searchText=$('.compose textarea'),changeText=$('.changeText'),compose=$('.compose'),open=$('.more'),layer=$('.overlay'),menu=$('.panel'),host=$('.hostInfo'),memory=$('.memory'),add=$('.add'),ask=$('.ask');
 let text=searchText;
 let project=null,registry=null,changing=false,branch=null,editTarget=null,links=[],boardPoll=0,boardReady=0,boardFocus=null,projectCards=0;
 const ins=$('.inspector');
 const shadeExcerpt=el=>{
   el.style.setProperty('--first',el.scrollTop>1?0:1);
   el.style.setProperty('--last',el.scrollHeight-el.scrollTop>el.clientHeight+1?0:1);
 };
 const excerptSize=new ResizeObserver(items=>items.forEach(item=>shadeExcerpt(item.target)));
 const states=new Map();
 let theta=id===0,ink=id===1;
 let picked=0,blank=false,delay=0,prior=null,intersect=true,switchTimer=0;
 const selector=$('.modes'),buttons=all('.modes button'),header=$('.head'),paper=$('.paper');
 const stock=document.createElement('span');stock.className='stock';stock.setAttribute('aria-hidden','true');compose.prepend(stock);
 const tide=makeTide(surface);
 text.addEventListener('input',()=>compose.classList.toggle('writing',text.value.length>0));
 const options={width:64,power:85};
 const orb=makeOrb($('.nebula'));
 const transient=[];
 function mediaState(){
  const live=theta&&intersect&&!!view.clientWidth&&layer.hidden&&$('.atlasMap').hidden;
  orb.visible(live&&!blank);tide.show(live&&blank);
  if(live&&!blank)orb.draw();
 }
 function placeholder(){
  const small=surface.clientWidth<415;
  searchText.placeholder=blank?['Что найти в памяти?','О чём спросить память?','Что вы ищете?'][id]:branch?'Продолжить ветку…':small?'Спросить память…':'Новый запрос к памяти…';
  changeText.placeholder=small?(editTarget?'Что изменить?':'Что запомнить?'):editTarget?'Что изменить в этой записи?':'Что запомнить или изменить?';
 }
 function selectMode(next,animate=true){
  if(!Number.isInteger(next)||!modes[next]||id===next)return;
  const draftScroll=text.scrollTop,reading=paper.scrollTop;
  const keepEdit=document.activeElement===text;
  const point=[text.selectionStart,text.selectionEnd,text.selectionDirection];
  const before=animate&&!reduce.matches&&layer.hidden&&!blank&&!graphView?all('.object:not([hidden])').map(b=>[b,b.getBoundingClientRect()]):[];
   const sheetMove=animate&&!reduce.matches&&!layer.hidden&&paper.classList.contains('spread');
   const sheet=sheetMove?body.querySelector('.folioSlide,.pageSample,.statusMark'):null;
   const sheetFrom=sheet?.getBoundingClientRect();
  clearTimeout(switchTimer);clearTimeout(delay);cancelAnimationFrame(lineFrame);
  for(const a of transient.splice(0))a.cancel();
  surface.classList.add('switching');
  view.classList.replace(modes[id],modes[next]);id=next;theta=id===0;ink=id===1;
  selector.style.setProperty('--slide',id);
  buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===id)));
  compose.style.setProperty('--radius',[23,14,24][id]+'px');
  placeholder();
  threads.replaceChildren();bridges.replaceChildren();
  mediaState();lines(false);
  if(keepEdit&&document.activeElement!==text)text.focus({preventScroll:true});
  if(point[0]!==text.selectionStart||point[1]!==text.selectionEnd||point[2]!==text.selectionDirection)text.setSelectionRange(...point);
  text.scrollTop=draftScroll;paper.scrollTop=reading;
  if(animate&&!reduce.matches){
   const play=(el,keyframes,duration,wait=0,easing='cubic-bezier(.2,.8,.21,1)')=>transient.push(el.animate(keyframes,{duration,delay:wait,fill:'backwards',easing}));
   if(!layer.hidden){
     const paired=sheetMove&&body.querySelector('.bookPair');
     if(!paired||!sheetFrom?.width||!sheet?.isConnected){
       play(body,[{opacity:.52,translate:'0 7px'},{opacity:1,translate:'0 0'}],280);
     }else{
       const source=sheet.closest('.bookMain,.bookSide'),other=Array.from(paired.children).find(el=>el!==source);
       const to=sheet.getBoundingClientRect(),width=surface.clientWidth;
       const dx=sheetFrom.left+sheetFrom.width/2-to.left-to.width/2,travel=width>740&&Math.abs(dx)>width*.16;
       const from=travel?dx:clamp(dx,-20,20);
       const tilt=travel?(dx>0?4:-4):ink?-1.5:1.75;
       if(source&&to.width){
         play(source,[{translate:from+'px 0',rotate:'0deg',scale:1,opacity:.94},
           {translate:from*.5+'px -9px',rotate:tilt+'deg',scale:travel?.915:.985,opacity:1,offset:.5},
           {translate:'0 0',rotate:'0deg',scale:1,opacity:1}],travel?575:355,0,'cubic-bezier(.51,.03,.22,1)');
       }
       if(other&&other.offsetWidth)play(other,[{opacity:travel?0:.64,translate:travel?((dx<0?-22:22)+'px 0'):'0 9px'},
         {opacity:1,translate:'0 0'}],340,travel?258:20);
     }
   }
   else if(blank)play(compose,[{scale:'.975',opacity:.72},{scale:'1',opacity:1}],340);
   else if(!graphView){
     play(result,[{opacity:0,translate:(ink?'-18px':'18px')+' 4px'},{opacity:1,translate:'0 0'}],420,65);
     if(theta)play($('.nebula'),[{opacity:0,scale:'.83'},{opacity:1,scale:'1'}],610);
     for(const [i,[el,rect]] of before.entries()){
       const dest=el.getBoundingClientRect(),dx=rect.left+rect.width/2-dest.left-dest.width/2,dy=rect.top+rect.height/2-dest.top-dest.height/2;
       const d=Math.min(1,Math.min(innerWidth*.25,248)/Math.max(1,Math.hypot(dx,dy)));
       play(el,[{opacity:0,translate:dx*d+'px '+dy*d+'px',scale:'.79',rotate:(i===1?-5:5)+'deg'},
          {opacity:.88,offset:.49},{opacity:1,translate:'0px 0px',scale:'1',rotate:'0deg'}],530,30*i);
     }
     play(theta?threads:bridges,[{opacity:0},{opacity:1}],460,100);
     followLines(640);
   }
  }
  switchTimer=setTimeout(()=>{surface.classList.remove('switching');lines(false)},reduce.matches?0:635);
 }
 let lineFrame=0;
 function followLines(ms){
   cancelAnimationFrame(lineFrame);
   if(reduce.matches||graphView||blank)return;
   const until=performance.now()+ms;
   const draw=t=>{lines();if(t<until&&!graphView&&!blank)lineFrame=requestAnimationFrame(draw);};
   lineFrame=requestAnimationFrame(draw);
 }
 function lines(play=false){
   if(!view.clientWidth||!layer.hidden||blank||$('.results').hidden)return;
   const mobile=view.clientWidth<=665;
   const svg=theta?threads:bridges;
   const stage=theta?scene:$('.results');
   const [ex,ey]=center(theta?$('.nucleus'):$('.joint'),stage);
   const pts=all('.object:not([hidden]) .vertex').map(el=>center(el,stage));
   svg.replaceChildren();
   pts.forEach(([x,y],i)=>{
    const active=picked===i+1,weak=picked&&!active,old=i===2;
    const c=theta?(old?'#acc4f1':'#a0baff'):ink?(old?'#888474':'#be5a39'):(old?'#8997ad':'#2868f5');
    let d='M'+x+' '+y+' ',opacity=weak?.18:active?1:theta?.62:ink?.59:.75;
    if(theta){
     const dx=ex-x,dy=ey-y,j=[.38,.29,-.31][i],cx=x+dx*.5+dy*j,cy=y+dy*.5-dx*j,q=1-(mobile?19:26)/Math.max(42,Math.hypot(cx-ex,cy-ey)*2);
     d+='Q'+(x+(cx-x)*q)+' '+(y+(cy-y)*q)+' '+(x*(1-q)**2+2*cx*q*(1-q)+ex*q*q)+' '+(y*(1-q)**2+2*cy*q*(1-q)+ey*q*q);
    }else if(ink){
     d+=mobile?'C'+x+' '+(y-42)+' '+ex+' '+(ey+28)+' '+ex+' '+ey:'C'+(x-(x-ex)*.66)+' '+y+' '+(ex+(x-ex)*.6)+' '+ey+' '+ex+' '+ey;
    }else{
     if(mobile&&i===1)d+='C'+(x+83)+' '+(y+50)+' '+(ex+33)+' '+(ey-61)+' '+ex+' '+ey;
     else if(mobile)d+='C'+(x+36)+' '+(y+8)+' '+(ex-(i===0?10:4))+' '+(ey-60)+' '+ex+' '+ey;
     else if(i===2)d+='C'+(x+60)+' '+(y+139)+' '+(ex-34)+' '+(ey+155)+' '+ex+' '+ey;
     else if(i===0)d+='C'+(x+100)+' '+(y-45)+' '+(ex-75)+' '+(ey-118)+' '+ex+' '+ey;
     else d+='C'+(x+36)+' '+y+' '+(ex-33)+' '+ey+' '+ex+' '+ey;
    }
    track(svg,d,c,opacity,active?2:theta||ink?1:1.6,old?'3 5':null,play);
   });
 }
 function closeMenus(){
   hideTip();
  host.hidden=true;menu.hidden=true;add.setAttribute('aria-expanded','false');memory.setAttribute('aria-expanded','false');
 }
 function modal(on){
  if(on){prior=document.activeElement;layer.hidden=false;layer.prepend(selector)}
  else{header.insertBefore(selector,memory);layer.hidden=true}
  for(const el of surface.children)if(el!==layer)el.inert=on;
  mediaState();if(!on){lines(false);ask.inert=blank;$('.results').inert=blank}
  if(on)$('[data-key="close"]').focus({preventScroll:true});else prior?.focus({preventScroll:true});
 }
 function adapt(){
  compose.style.setProperty('--width',options.width+'cqw');compose.style.setProperty('--radius',[23,14,24][id]+'px');
  if(orb)orb.intensity(options.power/100);
  lines();
 }
 function observe(){
  mediaState();
  if(!view.clientWidth)return;
  requestAnimationFrame(()=>lines());
 }
 new ResizeObserver(observe).observe(view);
 new ResizeObserver(observe).observe(result);
 new IntersectionObserver(items=>{intersect=items[0].isIntersecting;mediaState()}).observe(surface);
 const action=k=>$('[data-key="'+k+'"]'), body=$('.sheetBody');
 const reader=window.markdownit({html:false,linkify:false,typographer:false,breaks:false});
 reader.renderer.rules.image=(tokens,i)=>reader.utils.escapeHtml(tokens[i].content||'Вложение');
 const compact=s=>String(s||'').replace(/\s+/g,' ').trim();
 const short=(s,max)=>s.length>max?s.slice(0,max-1).replace(/[\s,.:;]+$/,'')+'…':s;
 const shortName=x=>x?.title||'Материал';
 const caption=x=>x.role==='possible'?'По смыслу':x.role==='related'?'Связь':x.when?x.when.slice(0,10):x.line===x.through?'Строка '+x.line:'Строки '+x.line+'–'+x.through;
 const fmt=n=>new Intl.NumberFormat('ru-RU').format(n);
 const plural=(n,forms)=>forms[n%100>10&&n%100<15?2:n%10===1?0:n%10>1&&n%10<5?1:2];
 const stamp=s=>new Date(s).toLocaleString('ru-RU',{dateStyle:'medium',timeStyle:'short'});
 const escapeLabel=s=>String(s).replace(/[\\\[\]_*]/g,'\\$&');
 const stored=k=>{try{return localStorage.getItem('atlas-'+k)}catch{return null}};
 const setStore=(k,v)=>{try{localStorage.setItem('atlas-'+k,v)}catch{}};
 const node=(name='',value,cls)=>{const x=document.createElement(name||'div');if(cls)x.className=cls;if(value!=null)x.textContent=value;return x;};
 const row=(...items)=>{const x=node('div',null,'row');x.append(...items);return x;};
 const btn=(name,fn,cls='')=>{const b=node('button',name,cls);b.type='button';b.addEventListener('click',()=>safe(fn));return b;};
 const navIcon=(b,k,label)=>{
   b.replaceChildren(spanIcon(k));b.setAttribute('aria-label',label);b.dataset.hint=label;b.classList.add('glyph');return b;
 };
 const act=(k,label,fn,cls='')=>navIcon(btn('',fn,cls),k,label);
 let tipTimer,overTip;
 const tip=$('.tip');
 function hideTip(){clearTimeout(tipTimer);tip.hidden=true;overTip=null;}
 function showTip(b,delay){
   if(b===overTip)return;hideTip();
   if(!b||b.disabled)return;
   const label=b.dataset.hint||b.dataset.tooltip||(b.classList.contains('memory')?'Memory · интерфейс хранилища':b.textContent.trim()?'':b.getAttribute('aria-label'));
   if(!label||b.classList.contains('caption')||b.classList.contains('pageSample')||b.classList.contains('shelfTile')&&b.querySelector('strong')?.scrollHeight<=b.querySelector('strong')?.clientHeight)return;
   overTip=b;
   tipTimer=setTimeout(()=>{
     if(!b.isConnected||!b.getClientRects().length)return;
     const r=b.getBoundingClientRect();tip.textContent=label;tip.hidden=false;
     const x=clamp(r.left+r.width/2-tip.offsetWidth/2,9,innerWidth-tip.offsetWidth-9);
     const y=clamp(r.top>=tip.offsetHeight+12?r.top-tip.offsetHeight-9:r.bottom+9,8,Math.max(8,innerHeight-tip.offsetHeight-8));
     tip.style.transform='translate('+Math.round(x)+'px,'+Math.round(y)+'px)';
   },delay);
 }
 for(const b of all('button[title]')){b.dataset.hint=b.title;b.removeAttribute('title');}
 view.addEventListener('pointerover',e=>{if(e.pointerType!=='touch')showTip(e.target.closest('button'),400)});
 view.addEventListener('pointerout',e=>{if(overTip&&!overTip.contains(e.relatedTarget))hideTip();});
 view.addEventListener('focusin',e=>{if(e.target.matches('button:focus-visible'))showTip(e.target,150)});
 for(const ev of ['focusout','pointerdown','keydown','wheel'])view.addEventListener(ev,hideTip,{capture:true,passive:true});
 const sourceTypes={note:'Заметка',receipt:'Версия',evidence:'Извлечение',collection:'Коллекция',guide:'Руководство',object:'Объект',procedure:'Навык',knowledge:'Знание'};
 const shortType=x=>sourceTypes[x.kind]||'Карточка';
 const typeNames={file:'Файл',query:'Задание'};
 const mdNames={answer:'subAGENTS.md',summary:'Ответ модели',details:'Черновики по группам',trace:'Ход поиска',basis:'Основания по частям',
   input:'Текст после разбора',request:'Исходный Markdown',graph:'Граф JSON',parts:'Вопросы и фрагменты',web:'Ссылки JSON',matches:'Все совпадения',sources:'Покрытие'};
 const providerNames={duckduckgo:'DuckDuckGo',wikipedia:'Википедия','google-search':'Google','yandex-search':'Яндекс',brave:'Brave · строгие исключения',bing:'Bing'};
 const statuses={ready:'Готово',interrupted:'Прервано',error:'Ошибка',stopped:'Остановлено',waiting:'Ожидает обработки',accepted:'Принято',protected:'Защищено',conflict:'Версия изменилась',invalid:'Ошибка формата',exists:'Уже существует',size:'Превышен размер',duplicate:'Повтор'};
 let session=null,data=null,info=null,poll=0,sequence=0,graphView=null,toastTimer=0,editor=null;
 let selected=0,filesMode='file',uploadCount=0,settings={semantic:true,assistant:true},pane=0;
 let cardPreview=[],trail=[],snapshot=null,selection=[0,0],mapContent=null;
 const drafts=new Map(),locals=new Map();
 function notice(message,time=4200){
   const el=$('.toast');clearTimeout(toastTimer);
   el.textContent=message;el.hidden=false;toastTimer=setTimeout(()=>el.hidden=true,time);
 }
 async function safe(f){try{return await f()}catch(e){notice(e.message||'Не удалось выполнить операцию.',6000);}}
 async function api(op,p={}){
   const response=await fetch('/api/'+op,{method:'POST',headers:{'Content-Type':'application/json','X-Atlas-Client':'1'},body:JSON.stringify(p),cache:'no-store'});
   let r;try{r=await response.json()}catch{throw Error('Клиент не вернул данные. Проверьте локальную службу.')}
   if(!response.ok||r.error)throw Error(r.error||'Запрос не выполнен.');
   return r;
 }
 function show(title,size='',back=null){
   closeMenus();
   if(layer.hidden){trail=[];modal(true);}
   if(back)trail.push(back);
   editor=null;paper.className='paper '+size;
   $('#sheetTitle').textContent=title;action('back').hidden=!trail.length;
   body.replaceChildren();body.scrollTop=0;pane++;
   const spread=paper.classList.contains('spread');
   $('.sheetHead .sectionHome')?.remove();
   if(spread){
     const pr=btn(project.title,()=>{close();return chooseProject();},'sectionHome');
     pr.prepend(spanIcon('file'));pr.dataset.hint='Проекты';
     $('.sheetHead').prepend(pr);
   }
   hideTip();action(trail.length?'back':'close').focus({preventScroll:true});
   AtlasPrint.animate(body,[{opacity:.08,translate:ink?'10px 0':'0 9px'},{opacity:1,translate:'0 0'}],{duration:315});
   return pane;
 }
 function close(){
   if(layer.hidden)return;
   pane++;
   if(editor){text.value=editor.value;selection=[editor.selectionStart,editor.selectionEnd];text.setSelectionRange(...selection);updateDraft();}
   editor=null;modal(false);body.replaceChildren();trail=[];
   if(graphView)graphView.resize();
 }
 function input(label,value='',kind='text',opts=null){
   const el=node('label',label),f=node(opts?'select':kind==='textarea'?'textarea':'input');
   if(opts)for(const [v,title] of Object.entries(opts))f.add(new Option(title,v));
   else if(kind!=='textarea')f.type=kind;
   if(kind==='checkbox')f.checked=!!value;else f.value=value;
   if(kind==='checkbox')el.prepend(f);else el.append(f);
   body.append(el);return f;
 }
 function help(s){const p=node('small',s);body.append(p);return p;}
 function paragraph(s){body.append(node('p',s));}
 function apply(label,fn){
   const b=btn(label,fn,'primary');b.append(spanIcon('forward'));
   body.append(row(act('left','Вернуться',()=>{if(trail.length)return trail.pop()();close();}),b));
 }
 function list(){const x=node('div',null,'listing');body.append(x);return x;}
 function item(title,meta,summary,fn){
   const x=btn('',fn,'item');
   x.append(node('strong',title),node('small',meta));
   if(summary)x.append(node('p',summary));
   return x;
 }
 function updateDraft(){
   compose.classList.toggle('writing',text.value.length>0);
   drafts.set((project?.id||'')+'-'+(changing?'change':'search'),{value:text.value,a:text.selectionStart,b:text.selectionEnd});
 }
 function currentRange(){return [text.selectionStart,text.selectionEnd];}
 function selectedText(){return text.value.slice(selection[0],selection[1]);}
 function insert(s,range=selection){
   if(!s)return;close();closeMenus();
   const [a,b]=range;
   const before=a>0&&!/\s$/.test(text.value.slice(0,a))?' ':'';
   text.setRangeText(before+s+' ',a,b,'end');
   selection=currentRange();updateDraft();text.focus({preventScroll:true});
 }
 function switchMode(next){
   const reading=body.scrollTop;
   selectMode(next);body.scrollTop=reading;setStore('mode',modes[next]);
   if(graphView)updateGraphStyle();
 }
 function empty(on){
   blank=on;surface.classList.toggle('blank',on);$('.results').inert=on;ask.inert=on;
   placeholder();mediaState();
   if(on){picked=0;selected=0;}else requestAnimationFrame(()=>lines(true));
 }
 function displayText(value){
   return AtlasPrint.compact(value).replace(/!?\[([^\]\n]+)\]\((?:sha256:[a-f0-9]{64}|atlas:(?:file|query)\/[a-f0-9]+)\)/ig,'«$1»');
 }
 function deviceContext(back=null){
   const {main,side,ticket}=spread('Контекст устройства','historyBook',back);
   const links=row(act('layers','Разделы памяти',()=>libraryView(deviceContext),'primary'),
     act('tune','Сборка ответа',()=>{close();option('engine');}),act('clock','История',()=>{close();return showHistory();}));
   main.append(eyebrow('На этом устройстве'),storyTitle(project.title),node('p',fmt(info.cards)+' карточек · '+fmt(info.vectors)+' фрагментов в индексе','changeName'),links);
   const fields=node('div',null,'changePlaces');
   side.append(eyebrow('Клиент'),storyTitle('Контекст'),fields);
   const line=(k,name,value)=>{
     const p=node('div',null,'contextField'),v=node('span');
     v.append(node('strong',name),node('small',value));p.append(spanIcon(k),v);fields.append(p);
   };
   line('file','Проекты на устройстве',registry.items.map(x=>x.title).slice(0,5).join(' · '));
   line('layers','Поиск по смыслу',settings.semantic?'Включён':'Отключён');
   line('tune','Дополнительная локальная модель',settings.assistant?'Включена':'Отключена');
   line('lock','Закрытая передача',info.canSeal?'Доступна':'Нет открытого ключа получателя');
   line('branch','Первое сообщение в Codex','Профиль устройства и доступные коллекции передаются при подключённом и доверенном хуке.');
   safe(async()=>{
     const live=await api('info');if(ticket!==pane)return;
     line('tray','Очередь клиента','В работе · '+fmt(live.running)+'   Ожидают · '+fmt(live.waiting));
   });
 }
 function renderLead(prose,fragment,first,active){
   const plain=displayText(fragment);
   const max=view.clientWidth<666?140:view.clientHeight<710?193:243;
   const pieces=plain.match(/[^.!?]+[.!?]+(?:[»”])?(?=\s|$)|.+$/gu)||[];
   let snippet='';
   for(const p of pieces){
     if((snippet+p).trim().length>max&&snippet.length>=max*.53)break;
     snippet+=p;
   }
   const v=AtlasPrint.cut(snippet||plain,max).trim();
   const marks=/«[^»\n]{2,52}»|\b[\w-]{2,32}\.[a-z0-9]{2,6}\b/giu;
   let start=0;
   for(const m of v.matchAll(marks)){prose.append(v.slice(start,m.index),node('b',m[0]));start=m.index+m[0].length;}
   prose.append(v.slice(start));
   if(first&&!active){
     const n=data.sources.findIndex(x=>x.card===first.card);
     const cite=btn('['+(n>=0?n+1:first.card)+']',()=>readCard(findCard(first.card)));
     cite.dataset.cite=first.card;cite.dataset.hint=first.title;cite.setAttribute('aria-label','Источник · '+first.title);prose.append(' ',cite);
   }
   if(v.length<plain.length&&!v.endsWith('…')){
     const rest=btn('…',()=>active?readCard(active):showDoc(),'readRest');
     rest.setAttribute('aria-label','Читать целиком');rest.dataset.hint='Читать целиком';prose.append(' ',rest);
   }
 }
 function previewCard(x){
   if(!x)return;
   selected=x.card;
   picked=cardPreview.findIndex(y=>y.card===selected)+1;
   render();
 }
 function render(){
   const status=session;
   if(!status||blank)return;
   const busy=!status.done,ok=status.stage==='ready',error=status.done&&!ok;
   $('.step').hidden=!busy||!!graphView;
   $('.step span').textContent=status.note;
   $('progress').value=status.progress||0;
   action('stop').disabled=false;
   $('.question').textContent=status.title;
   const sources=data?.sources||[];
   if(!selected||!cardPreview.length)cardPreview=sources.slice(0,3);
   const active=sources.find(x=>x.card===selected);
   if(!active)selected=picked=0;
   all('.object').forEach((el,i)=>{
     const x=cardPreview[i];el.hidden=!x;if(!x)return;
     el.dataset.card=x.card;
     el.setAttribute('aria-pressed',String(x.card===selected));el.setAttribute('aria-label',x.title+' · '+caption(x));
     el.dataset.hint=x.name||x.title;
     el.querySelector('.name b').textContent=AtlasPrint.cut(AtlasPrint.title(x.title),42);
     el.querySelector('.name span').textContent=caption(x);
     AtlasPrint.plate(el.querySelector('.mini'),x,i);
   });
   const step=busy?status.note:ok?'Готово':'Проверка';
   const hits=data?.cards||[],webCount=data?.web.reduce((n,x)=>n+x.rows.length,0)||0;
   const first=hits[0];
   let rubric=active?shortType(active)+' · '+caption(active):
     data?(data.summary.documents+' '+plural(data.summary.documents,['источник','источника','источников'])+(data.gaps?' · есть пробелы':'')+(data.notes.length?' · нужна проверка':'')):step;
   $('.rubric').hidden=!data;
   $('.rubricText').textContent=!active&&data&&!data.gaps&&!data.notes.length?AtlasPrint.cut(project.title,26)+' / '+rubric:rubric;
   const title=active?.title||(data?.summary.mode==='каталог'?'Карта памяти':first?.title)||(webCount?'Внешние источники':
     error?'Запрос прерван':busy?'Изучаю память':data?.notes?.length?'Нужна проверка':'Нет совпадений');
   AtlasPrint.headline($('.answer h2'),AtlasPrint.cut(active?title:AtlasPrint.title(title),76));
   const prose=$('.prose');prose.replaceChildren();
   const fragment=active?.excerpt||data?.lead||(busy?'':status.note);
   renderLead(prose,fragment,first,active);
   $('.answer').scrollTop=0;
   if(active){
     navIcon(open,'document','Читать источник');
     navIcon(action('proof'),'left','К ответу');
   }else{
     open.classList.remove('glyph');open.dataset.hint='Открыть памятку';open.setAttribute('aria-label','Открыть subAGENTS.md');
     open.replaceChildren(spanIcon('document'),node('span','subAGENTS.md'),spanIcon('out'));
     navIcon(action('proof'),'layers',webCount?'Источники · '+(sources.length+webCount):data?.notes.length?'Подробности':'Источники');
   }
   open.hidden=!data;action('proof').hidden=!data;$('.actions [data-key="map"]').hidden=!data?.graphCount;
   $('.nucleus').hidden=!data;
   $('.nucleus').disabled=!data?.graphCount;
   if(error&&!data)prose.append(' ',btn('Повторить',()=>loadRequest(status.id)));
   if(!graphView&&!reduce.matches){
     AtlasPrint.animate($('.answer'),[{opacity:.18,translate:'0 10px'},{opacity:1,translate:'0 0'}],{duration:380});
     if(!active&&!picked)all('.object:not([hidden]) .name').forEach((el,i)=>AtlasPrint.animate(el,[{opacity:0,translate:'0 6px'},{opacity:1,translate:'0 0'}],{delay:85*i+65,fill:'backwards'}));
   }
   requestAnimationFrame(()=>{lines(true);clearTimeout(delay);delay=setTimeout(()=>lines(false),815)});
 }
 function spanIcon(k){const span=node('span');span.innerHTML=icon(k);return span.firstChild;}
 function navigate(hash){
   if(location.hash!=='#'+hash)history.pushState(null,'',location.pathname+(hash?'#'+hash:''));
   safe(()=>restore(hash));
 }
 function draft(){
   const d=drafts.get((project?.id||'')+'-'+(changing?'change':'search'));
   text.value=d?.value||'';text.setSelectionRange(d?.a||0,d?.b||0);selection=currentRange();
   compose.classList.toggle('writing',!!text.value);
 }
 async function restore(key){
   const current=++sequence;
   clearTimeout(poll);close();closeMenus();unmap();
   updateDraft();
   data=null;selected=picked=0;cardPreview=[];ins.hidden=true;
   $('.step').hidden=true;
   session=null;
   if(/^edit-[a-f0-9]{32}$/.test(key)){
     const ev=await api('receipt',{id:key.slice(5)});
     if(current!==sequence)return;
     await adoptProject(ev.project);
     empty(false);draft();await showGraph(ev.id);return;
   }
   if(!key||!/^[a-f0-9]{32}$/.test(key)){
     draft();document.title=project.title+' · Атлас';
     await showGraph();return;
   }
   async function load(){
     if(current!==sequence)return;
     try{
       const r=await api('status',{id:key,revision:data?session?.revision:-1});
       if(current!==sequence)return;
       const change=!session||r.revision!==session.revision||r.stage!==session.stage||r.done!==session.done;
       const first=!session;
       if(r.result)data=r.result;
       delete r.result;
       session=r;
       if(first){await adoptProject(r.project||'personal');draft();empty(false);document.title=short(session.title,65)+' · Атлас';}
       if(change){
         render();
         action('projectMap').hidden=true;
         if(graphView)await refreshBoard();
       }
       else $('.step span').textContent=r.note;
       if(!r.done)poll=setTimeout(load,850);
       if(r.done&&r.stage!=='ready')notice(r.note);
     }catch(e){
       if(!session){empty(true);draft();}
       notice(e.message);
       if(session&&!session.done&&current===sequence)poll=setTimeout(load,3500);
     }
   }
   await load();
 }
 async function upload(file,role='file'){
   const f=await api('begin',{name:file.name});
   let pos=0,part;
   if(!file.size)throw Error('Пустой файл.');
   while(pos<file.size){
     const chunk=new Uint8Array(await file.slice(pos,pos+768*1024).arrayBuffer());
     let binary='';
     for(let i=0;i<chunk.length;i+=16384)binary+=String.fromCharCode(...chunk.subarray(i,i+16384));
     part=await api('upload',{id:f.id,offset:pos,base64:btoa(binary),final:pos+chunk.length===file.size});
     pos=part.offset;
   }
   if(!part.complete)throw Error('Передача не завершена.');
   if(role!=='private')locals.set(f.id,{...part,role});
   return part;
 }
 async function attach(files,role='file'){
   if(!files.length)return;
   uploadCount++;action('search').disabled=true;
   try{
     const adds=[];
     for(const file of files){
       const f=await upload(file,role);
       adds.push((file.type.startsWith('image/')?'!':'')+'['+escapeLabel(f.name)+'](atlas:'+role+'/'+f.id+')');
     }
     insert(adds.join('\n'));notice('Добавлено к запросу · '+files.length,2100);
   }finally{uploadCount--;action('search').disabled=uploadCount>0;}
 }
 function externalLinks(value){
   const links=[];
   if(!/web:/i.test(value))return links;
   for(const t of reader.parse(value,{}))for(const [i,n] of (t.children||[]).entries()){
     let href=n.attrGet('href')||n.attrGet('src')||'';
     if(!href.startsWith('web:'))continue;
     let label=n.content;
     for(let j=i+1;n.type==='link_open'&&j<t.children.length&&t.children[j].type!=='link_close';j++)label+=t.children[j].content;
     const key=href.slice(4);
     links.push((providerNames[key==='strict'?'brave':key]||'Поисковик')+' · '+label);
   }
   return links;
 }
 async function search(external=false){
   if(changing)return reviewChange();
   if(!project)return notice('Загружаю список проектов.');
   const markdown=text.value.trim();
   if(!markdown){text.focus();notice('Добавьте вопрос, файл или область.');return;}
   if(uploadCount)return;
   const urls=externalLinks(markdown);
   if(urls.length&&!external){
     show('Что уйдёт в интернет','narrow');
     for(const l of urls)paragraph(l);
     help('Отправятся только эти фрагменты. Загруженные файлы и полный текст остаются здесь.');
     apply('Выполнить поиск',async()=>{close();await search(true)});return;
   }
   const owner=project.id,nodeField=text,previousBranch=branch;
   if(action('search').disabled)return;
   action('search').disabled=true;
   try{
     const params={markdown,external,project:owner,...settings};
     if(branch)params.parent=branch.id;
     if(new Blob([markdown]).size>3500000){
       const f=await upload(new File([markdown],'Запрос.md'),'private');
       params.input=f.id;params.markdown='';
     }
     const accepted=await api('ask',params);
     if(project.id!==owner)return;
     if(nodeField.value.trim()===markdown)nodeField.value='';
     if(branch===previousBranch)branch=null;
     if(text===nodeField)updateDraft();
     else drafts.set(owner+'-search',{value:nodeField.value,a:nodeField.selectionStart,b:nodeField.selectionEnd});
     syncMode();
     if(projectCards>0||graphView||session){
       clearTimeout(poll);sequence++;
       history.pushState(null,'',location.pathname+'#'+accepted.id);
       await showGraph(accepted.id);
     }else navigate(accepted.id);
   }finally{action('search').disabled=false;}
 }

 async function material(key,all=false,request=session.id){
   let offset=0,result='',v;
   do{
     v=await api('material',{id:request,key,offset,limit:all?800000:160000});
     result+=v.text;offset=v.next;
   }while(all&&offset!==null);
   return {...v,text:result};
 }
 async function loadRequest(request){
   const file=await material('request',true,request);
   const v=file.text|| (await material('input',true,request)).text;
   close();text.value=v;text.setSelectionRange(v.length,v.length);updateDraft();text.focus();
 }
 async function copy(value){
   await navigator.clipboard.writeText(value);notice('Скопировано',1600);
 }
 function download(value,name){
   const a=document.createElement('a');
   const url=URL.createObjectURL(new Blob([value],{type:'text/plain;charset=utf-8'}));
   a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1200);
 }
 // Общая навигация разворотов. Шаг назад сохраняет исходный запрос,
 // страницу и выбранную строку даже при переходе на другой вид полотна.
 function spread(title,sceneName,back=null){
   const ticket=show(title,'spread '+sceneName,back);
   const main=node('section',null,'bookMain'),side=node('section',null,'bookSide');
   const pair=node('div',null,'bookPair');
   pair.append(main,side);body.append(pair);
   return {main,side,pair,ticket};
 }
 function eyebrow(text){return node('div',text,'eyebrow');}
 function storyTitle(s,limit=75){
   const h=node('h2',null,'storyTitle'),value=AtlasPrint.compact(s);
   AtlasPrint.headline(h,AtlasPrint.cut(value,limit));
   if(value.length>limit)h.setAttribute('aria-label',value);
   return h;
 }
 function drift(el,n=0){
   AtlasPrint.animate(el,[{opacity:.12,translate:'0 '+(n>0?14:8)+'px'},{opacity:1,translate:'0 0'}],{duration:365,delay:n,fill:'backwards'});
 }
 function turnPage(el,forward=true){
   const x=(forward?1:-1)*(theta?9:ink?22:14);
   AtlasPrint.animate(el,[{opacity:.18,translate:x+'px 9px',rotate:theta||ink?'0deg':x*.26+'deg'},
     {opacity:1,translate:'0 0',rotate:'0deg'}],{duration:415});
 }
 function pathOf(x){return x?.type==='change'?'edit-'+x.id:x?.id;}
 function showInBoard(request,card,anchor=null){
   return safe(async()=>{
     close();
     if(!graphView)await showGraph();
     const g=graphView;if(!g)return;
     const found=card&&g.model.nodes.find(n=>n.card===card&&n.request===request||n.positions?.[request]?.card===card);
     g.choose(found?.id||'a'+request,true,found?{...found.positions?.[request],...anchor,request,card}:null);
   });
 }
 function linkToQuery(x,line,request){
   close();
   if(changing)shiftField(false);
   if(request&&request!=='library')branch={id:request,title:x.title||x.name};
   const end=text.value.length;
   selection=[end,end];insert((end?'\n':'')+'По материалу «'+(x.title||x.name)+'»'+(line?' (строка '+line+')':'')+' ');
   syncMode();
 }
 function shelfTile(title,caption,what,open){
   const b=btn('',open,'shelfTile'),name=node('span',null,'shelfMeta');
   name.append(node('strong',AtlasPrint.compact(title)),node('small',caption));
   b.append(what,name,spanIcon('forward'));
   b.dataset.hint=title;
   return b;
 }
 function plateFor(x,i){
   const mini=node('span');AtlasPrint.plate(mini,x,i);return mini;
 }
 function shelf(main,side,items,makeTile,preview,state={},empty='Здесь пока пусто'){
   const grid=node('div',null,'shelf'),caption=node('small',''),prev=act('left','Назад по списку',()=>draw((state.offset||0)-size)),
     next=act('forward','Вперёд по списку',()=>draw((state.offset||0)+size)),pager=row(caption,prev,next);
   const size=innerHeight<600?3:innerHeight>935?6:4;
   pager.classList.add('shelfPager');
   main.append(grid,pager);
   let seq=0,timeout=0;
   const showPreview=(obj,tile,index)=>{
     if(!body.contains(grid))return;
     if(state.selected===index&&tile.dataset.chosen==='true')return;
     for(const b of grid.children)b.dataset.chosen=String(b===tile);
     state.selected=index;
     const token=++seq,live=()=>token===seq&&body.contains(grid);
     clearTimeout(timeout);
     safe(()=>preview(obj,side,live,index));
   };
   function draw(offset){
     clearTimeout(timeout);seq++;
     const n=items.length;
     state.offset=Math.max(0,Math.min(offset||0,Math.max(0,Math.floor((n-1)/size)*size)));
     const i=state.offset,rows=items.slice(i,i+size);
     grid.replaceChildren();
     pager.hidden=!n;prev.disabled=i<=0;next.disabled=i+size>=n;
     caption.textContent=(i+1)+'–'+(i+rows.length)+' / '+fmt(n);
     if(!n){grid.append(node('p',empty));side.replaceChildren();return;}
     for(const [j,obj] of rows.entries()){
       const pos=i+j,tile=makeTile(obj,pos);
       tile.addEventListener('focus',()=>showPreview(obj,tile,pos));
       tile.addEventListener('pointerenter',e=>{
         if(e.pointerType==='touch')return;
         clearTimeout(timeout);timeout=setTimeout(()=>showPreview(obj,tile,pos),125);
       });
       tile.addEventListener('pointerleave',()=>clearTimeout(timeout));
       grid.append(tile);drift(tile,Math.min(135,j*35));
     }
     const pick=clamp((state.selected??i)-i,0,rows.length-1);
     showPreview(rows[pick],grid.children[pick],i+pick);
   }
   draw(state.offset||0);return {draw,grid,pager};
 }
 function coverPage(x,holder,open){
   const book=btn('',open,'pageSample'),paperStamp=node('span',null,'pageStamp');
   paperStamp.append(spanIcon('axis'),node('span',shortType(x)),node('em',x.line||x.card||''));
   const desc=node('span',AtlasPrint.compact(x.excerpt||x.relation||x.name),'pageQuote');
   const foot=node('span',x.name||caption(x),'pageBy');
   book.append(paperStamp,node('strong',AtlasPrint.title(x.title||x.name||'Материал')),desc,foot);
   book.setAttribute('aria-label','Читать · '+(x.title||x.name));book.dataset.hint=book.getAttribute('aria-label');
   const reveal=btn(x.line?'Открыть строку '+x.line:'Читать источник',open,'pageReveal');
   reveal.append(spanIcon('out'));
   holder.replaceChildren(book,reveal);turnPage(holder);
 }
 function decorateDoc(doc,click,sources=[]){
   for(const a of doc.querySelectorAll('a')){
     const href=a.getAttribute('href')||'';
     if(!/^https?:\/\//.test(href))a.replaceWith(document.createTextNode(a.textContent));
     else{a.target='_blank';a.rel='noopener noreferrer';}
   }
   if(!click)return;
   const it=document.createTreeWalker(doc,NodeFilter.SHOW_TEXT),blocks=[],known=new Map();
   const canonical=s=>s?.trim().toLowerCase().replace(/\.md$/,'');
   for(const x of sources)for(const y of [x.title,x.name,x.name?.split('/').pop()]){
     const key=canonical(y);
     if(key)known.set(key,known.has(key)&&known.get(key)!==x.card?null:x.card);
   }
   let part;while((part=it.nextNode()))if(!part.parentElement.closest('a,code,pre,button')&&/\[(?:\d+\]|\[)/.test(part.data))blocks.push(part);
   for(const t of blocks){
     const f=document.createDocumentFragment(),s=t.data;let last=0;
     for(const m of s.matchAll(/\[\[([^\]\n|#]+)(?:#[^\]\n|]*)?(?:\|([^\]\n]+))?\]\]|\[(\d+)\]/gu)){
       f.append(document.createTextNode(s.slice(last,m.index)));
       const key=m[3]?+m[3]:known.get(canonical(m[1])),label=m[3]?m[0]:m[2]||m[1];
       if(key){
         const after=s.slice(m.index+m[0].length,m.index+m[0].length+44);
         const at=m[3]&&after.match(/^\s*·\s*строк(?:а|и)\s+([1-9]\d*)(?:[–-](\d+))?/u);
         const line=at?Number(at[1]):null,through=at&&at[2]?+at[2]:null;
         const source=btn(label,()=>click(key,line,through),m[3]?'cite':'inlineSource');
         if(line)source.dataset.line=String(line);
         source.dataset.hint=m[3]?'К источнику '+key+(at?at[0]:''):'Открыть · '+m[1];
         source.setAttribute('aria-label',source.dataset.hint);
         f.append(source);
       }else f.append(document.createTextNode(label));
       last=m.index+m[0].length;
     }
     f.append(document.createTextNode(s.slice(last)));t.replaceWith(f);
   }
 }
 // Ссылки не переносятся между запросами. Номера карточек локальны для снимка.
 function findCard(card,context=data){return context?.sources?.find(x=>x.card===card)||{card,line:1,through:1,role:'related'};}
 async function showDoc(key='answer',back=null,settings={}){
   const request=settings.request||session?.id;if(!request)return;
   const ctx=settings.context||data;
   const {ticket,main,side}=spread(mdNames[key]||'Материал','documentBook',back);
   main.append(eyebrow('Открываю материал…'));
   const result=await material(key,false,request);
   if(ticket!==pane)return;
   const doc=node('article',null,'doc reading'),raw=node('pre',result.text,'rawText');
   const markdown=result.name.endsWith('.md')&&!['request','input'].includes(key);
   const sources=key==='answer'?ctx?.sources||[]:[];
   let asRaw=!!settings.raw||!markdown,offset=settings.slide||0;
   const here=()=>({request,context:ctx,slide:offset,raw:asRaw,scroll:(asRaw?raw:doc).scrollTop});
   const returnTo=()=>{const state=here();return ()=>showDoc(key,null,state);};
   const openSource=(card,line=null,through=null)=>readCard(findCard(card,ctx),returnTo(),null,request,ctx,line,through);
   const renderMarkdown=()=>{
     if(!markdown)return;
     doc.innerHTML=reader.render(result.text);
     decorateDoc(doc,key==='answer'?openSource:null,sources);
     if(key==='answer'){
       const heading=doc.querySelector('h1'),first=doc.querySelector('h2');
       if(heading&&first&&heading.parentElement===doc&&first.parentElement===doc){
         const preface=node('details',null,'preface');
         preface.append(node('summary','Срез, ограничения и происхождение'));
         while(heading.nextSibling&&heading.nextSibling!==first)preface.append(heading.nextSibling);
         if(preface.childElementCount>1)heading.after(preface);
       }
     }
   };
   const showPage=()=>{
     if(!sources.length)return;
     const x=sources[offset];coverPage(x,side,()=>openSource(x.card));
     if(sources.length<2)return;
     const shift=n=>{offset=(offset+n+sources.length)%sources.length;showPage();};
     const bar=row(act('left','Предыдущий источник',()=>shift(-1)),node('small',(offset+1)+' / '+sources.length),act('forward','Следующий источник',()=>shift(1)));
     bar.classList.add('shelfPager','turns');side.append(bar);
   };
   const actionRow=row(act('copy','Копировать весь файл',async()=>copy((await material(key,true,request)).text),'primary'));
   const toggle=act('code','Исходный Markdown',()=>{asRaw=!asRaw;draw();});
   if(markdown)actionRow.append(toggle);
   actionRow.append(act('download','Скачать',async()=>download((await material(key,true,request)).text,result.name)),
     act('link','Ссылка на запрос',()=>copy(location.origin+'/#'+request)));
   if(key==='answer')actionRow.append(act('layers','Источники',()=>proof(returnTo(),{request,context:ctx})));
   const draw=()=>{
     doc.hidden=asRaw;raw.hidden=!asRaw;
     navIcon(toggle,asRaw?'document':'code',asRaw?'Читать':'Исходный Markdown');
     if(!asRaw&&!doc.childNodes.length)renderMarkdown();
     drift(asRaw?raw:doc);
   };
   main.replaceChildren(eyebrow(result.name),doc,raw,actionRow);
   if(!sources.length){side.hidden=true;main.parentElement.classList.add('alone');}
   if(result.next!=null){
     const more=btn('Следующая часть',async()=>{
       more.disabled=true;
       try{
         const r=await api('material',{id:request,key,offset:result.next,limit:160000});
         if(ticket!==pane)return;
         result.text+=r.text;result.next=r.next;
         raw.textContent=result.text;renderMarkdown();
         more.hidden=r.next==null;
       }finally{more.disabled=false;}
     });
     actionRow.append(more);
   }
   showPage();draw();(asRaw?raw:doc).scrollTop=settings.scroll||0;
 }
 function sourcePage(request,x,offset,limit,chars=0){
   return request==='library'?api('library',{card:x.card,revision:x.revision,offset,limit,chars}):
     api('source',{id:request,card:x.card,offset,limit,chars});
 }
 async function libraryView(back=null,state={}){
   const {main,side,ticket}=spread('Разделы памяти','referenceBook libraryBook',back);
   const titles={note:'Заметки',procedure:'Навыки',knowledge:'Знания',guide:'Руководства',evidence:'Извлечения',collection:'Коллекции',
     receipt:'Редакции',object:'Объекты и связи'};
   main.append(eyebrow('Опубликованная память'),storyTitle(state.type?titles[state.type]||state.type:'Разделы'));
   let sources=state.sources;
   if(!sources){
     let after=0;sources=[];
     do{
       const p=await api('library',{after,limit:200});if(ticket!==pane)return;
       if(p.next!==null&&p.next<=after)throw Error('Не удалось продолжить список документов.');
       after=p.next;sources.push(...p.items);
     }while(after!==null);
     state.sources=sources;
   }
   const ctx={sources},again=()=>libraryView(null,state);
   const typeOf=x=>x.kind||'note',seen=new Map();
   for(const x of sources){
     const key=typeOf(x);
     if(!seen.has(key))seen.set(key,[]);
     seen.get(key).push(x);
   }
   const q=node('input');q.type='search';q.value=state.q||'';q.placeholder='Название или фрагмент описания';q.setAttribute('aria-label',q.placeholder);
   const holder=node('div',null,'friends');
   const tools=row(act('search','Спросить обо всей памяти',()=>{
     close();if(changing)shiftField(false);selection=currentRange();insert('[Вся память](atlas:all)');
   },'primary'),act('clock','Доступные редакции',()=>pickTarget('library',null,false,again)),
     act('tune','Контекст устройства',()=>deviceContext(again)));
   main.append(q,holder,tools);
   const open=x=>readCard(x,again,null,'library',ctx);
   const draw=()=>{
     holder.replaceChildren();side.replaceChildren();
     const term=state.q=q.value,needle=term.toLocaleLowerCase('ru').trim();
     if(!state.type&&!needle){
       const groups=[...seen.entries()].sort((a,b)=>b[1].length-a[1].length);
       const select=type=>libraryView(again,{sources,type});
       shelf(holder,side,groups,([type,rows],i)=>shelfTile(titles[type]||type,
         fmt(rows.length)+' '+plural(rows.length,['материал','материала','материалов']),plateFor(rows[0],i),()=>select(type)),
         ([type,rows],pane)=>{
           const first=rows[0];coverPage(first,pane,()=>open(first));
           const go=pane.querySelector('.pageReveal');go.remove();
           const label=btn('Открыть раздел',()=>select(type),'pageReveal');label.append(spanIcon('forward'));pane.append(label);
         },state,'Открытых документов пока нет.');
     }else{
       const rows=(state.type?seen.get(state.type)||[]:sources).filter(x=>!needle||[x.title,x.name,x.excerpt].join(' ').toLocaleLowerCase('ru').includes(needle));
       shelf(holder,side,rows,(x,i)=>shelfTile(x.title,[shortType(x),x.name].join(' · '),plateFor(x,i),()=>open(x)),
         x=>coverPage(x,side,()=>open(x)),state,'Совпадений нет.');
     }
   };
   q.addEventListener('input',()=>{state.offset=state.selected=0;draw();});
   draw();
 }
 async function readCard(x,back=null,start=null,requestId=null,context=null,focusLine=null,focusThrough=null){
   const request=requestId||session?.id;if(!request||!x?.card)return;
   const {ticket,main,side}=spread('Источник','readBook',back);
   main.append(eyebrow('Открываю источник…'));
   const ctx=context||(request===session?.id?data:(await api('status',{id:request})).result);
   if(ticket!==pane)return;
   const storedCard=ctx?.sources?.find(a=>a.card===x.card);
   x={...x,...storedCard};
   const width=72;
   let current=start??Math.max(0,Math.floor(((+focusLine||+x.line||1)-1)/width)*width);
   let page=await sourcePage(request,x,current,width);
   if(ticket!==pane)return;
   const title=x.title||page.name.split('/').pop().replace(/\.md$/i,'');
   const titleBox=storyTitle(AtlasPrint.title(title),82),tag=eyebrow(''),quote=node('p',null,'bookQuote'),
     quoteBody=node('div',null,'quoteBody'),controls=row(),frame=node('div',null,'folioFrame'),slide=node('div',null,'folioSlide'),
     pre=node('div',null,'folioLines'),bar=node('div',null,'folioBar');
   const top=node('div',null,'folioCap');top.append(spanIcon('axis'),node('span',page.name));
   const pageTitle=node('strong',AtlasPrint.cut(title,60),'folioTitle');
   frame.append(top,pageTitle,pre);slide.append(frame,bar);
   $('#sheetTitle').textContent=shortType(x)+' / '+title;
   let line=focusLine||x.line||current+1,remainder=page.chars||0;
   let through=focusThrough??(focusLine?line:x.through||line);
   const memo=()=>{const scroll=pre.scrollTop,n=line,to=through,offset=current,large=paper.classList.contains('fullPage');return async()=>{
     await readCard(x,null,offset,request,ctx,n,to);
     const box=$('.folioLines');
     if(box){if(large&&!paper.classList.contains('fullPage'))$('.folioBar button:last-child')?.click();box.scrollTop=scroll;}
   };};
   const copyQuote=act('copy','Скопировать выдержку',()=>copy(quote.dataset.copy),'primary');
   let anchor=line;
   const focus=(a,b=a,scroll=false)=>{
     line=a;through=b;
     const picked=[];
     for(const el of pre.querySelectorAll('.folioLine')){
       const i=+el.dataset.line,active=i>=line&&i<=through;
       el.classList.toggle('hit',active);el.querySelector('button').setAttribute('aria-pressed',String(active));
       if(active)picked.push(el);
     }
     tag.textContent=shortType(x)+' / '+(line===through?'строка '+line:'строки '+line+'–'+through);
     const exact=picked.map(t=>t.lastChild.textContent).join('\n');
     quote.dataset.copy=picked.length?exact:x.excerpt||'';
     copyQuote.disabled=!quote.dataset.copy.trim();
     const text=copyQuote.disabled?'Пустая строка':quote.dataset.copy.trim();let tail=0;
     const output=document.createDocumentFragment();
     for(const m of text.matchAll(/\[\[([^\]\n|#]+)(?:#[^\]\n|]*)?(?:\|([^\]\n]+))?\]\]/gu)){
       const reference=m[1].trim().toLowerCase().replace(/\.md$/,'');
       const match=related.find(t=>[t.title,t.name,t.name?.split('/').pop()].some(z=>z?.toLowerCase().replace(/\.md$/,'')===reference));
       output.append(text.slice(tail,m.index),match?btn(m[2]||m[1],()=>detail(match),'inlineSource'):m[2]||m[1]);
       tail=m.index+m[0].length;
     }
     output.append(text.slice(tail));quote.replaceChildren(output);
     const next=quoteBody.querySelector('.pageReveal');if(next)next.hidden=!!quote.querySelector('.inlineSource');
     quote.scrollTop=0;quoteBody.scrollTop=0;
     if(scroll&&picked.length){
       const rect=picked[0].getBoundingClientRect(),area=pre.getBoundingClientRect();
       pre.scrollTop+=rect.top-area.top-Math.max(10,area.height*.28);
     }
   };
   const showMeta=()=>{
     show('Об источнике','metaBook',memo());
     paragraph(page.name);help('Карточка '+x.card+' · '+fmt(page.total)+' '+plural(page.total,['строка','строки','строк'])+' · '+(x.via||'по ссылке'));
     const values=[['Получено',x.when&&stamp(x.when)],['Исходный файл',x.original],['Версия',x.ref||x.version],
       ['SHA-256 файла',x.sha],['SHA-256 карточки',page.sha256],['Запрос',request==='library'?null:request]];
     for(const [label,value] of values)if(value){
       const copyField=act('copy','Копировать · '+label,()=>copy(value));
       const p=node('div',null,'metaField');p.append(node('small',label),node('code',value),copyField);body.append(p);
     }
   };
   const more=act('forward','Читать дальше',async()=>{
     more.disabled=true;
     try{
       const p=await sourcePage(request,x,page.next,width,page.chars);
       if(ticket!==pane)return;
       if(page.next===current){
         page={...p,text:page.text+p.text};remainder=p.chars;
         const y=pre.scrollTop;paint();pre.scrollTop=y;focus(line,through);
       }else{
         current=p.offset;page=p;remainder=p.chars;
         paint();focus(current+1);pre.scrollTop=0;turnPage(frame);
       }
     }finally{more.disabled=page.next==null;}
   });
   const prev=act('left','Предыдущие строки',()=>readCard(x,null,Math.max(0,current-width),request,ctx,Math.max(1,current-width+1)));
   const range=btn('',()=>{
     const backTo=memo();
     show('Перейти к строке','narrow',backTo);
     const field=input('От 1 до '+fmt(page.total),line,'number');field.min=1;field.max=page.total;
     const jump=()=>{
       const pos=Number(field.value);
       if(!Number.isInteger(pos)||pos<1||pos>page.total)throw Error('Введите номер строки из указанного диапазона.');
       trail.pop();return readCard(x,null,Math.floor((pos-1)/width)*width,request,ctx,pos);
     };
     apply('Открыть',jump);field.focus();field.select();
     field.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();safe(jump);}});
   },'rangeButton');
   range.setAttribute('aria-label','Перейти к строке');range.dataset.hint='Перейти к строке';
   const expand=act('enlarge','Развернуть текст',()=>{
     const enlarged=paper.classList.toggle('fullPage');
     navIcon(expand,enlarged?'shrink':'enlarge',enlarged?'Вернуть разворот':'Развернуть текст');
     focus(line,through,true);drift(frame);
   });
   bar.append(prev,range,more,expand);
   const fullName=title.length>82?node('p',title,'longName'):null;
   const related=request==='library'?(page.links||[]).map(id=>ctx.sources.find(n=>n.card===id)).filter(Boolean):
     (x.links||[]).map(id=>findCard(id,ctx));
   const detail=(n)=>readCard(n,memo(),null,request,ctx);
   const same=(ctx?.sources||[]).filter(n=>n.card!==x.card&&(request!=='library'||n.kind===x.kind));
   const allRows=[...new Map([...related,...same].map(a=>[a.card,a])).values()];
   if(related.length){
     const y=related[0],follow=btn(AtlasPrint.cut(y.title||y.name||'Карточка '+y.card,39),()=>detail(y),'pageReveal');
     follow.append(spanIcon('out'));quoteBody.append(follow);
   }
   const other=(compare=false)=>{
     const goBack=memo(),state={};
     const showPick=()=>{
       const {main:m,side:s}=spread(compare?'Сопоставить':'Связи источника','referenceBook');
       m.append(eyebrow(AtlasPrint.cut(title,48)),storyTitle(compare?'Сопоставить с…':'В этом документе'));
       shelf(m,s,compare?allRows:related,(y,i)=>shelfTile(y.title||y.name||'Карточка '+y.card,
         related.some(r=>r.card===y.card)?'Прямая ссылка':request==='library'?'Из раздела':'Из ответа',plateFor(y,i),()=>open(y)),
         y=>coverPage(y,s,()=>open(y)),state);
     };
     const open=y=>{
       if(!compare)return readCard(y,showPick,null,request,ctx);
       return compareCards({...x,title,line,through,excerpt:quote.dataset.copy},y,request,ctx,showPick);
     };
     trail.push(goBack);showPick();
   };
   controls.append(copyQuote);
   if(related.length)controls.append(act('layers','Связанные материалы',()=>other()));
   if(allRows.length)controls.append(act('split','Сопоставить два фрагмента',()=>other(true)));
   controls.append(act('branch','Уточнить по источнику',()=>linkToQuery({...x,title},line,request)),
     request==='library'?act('catalog','Разделы памяти',()=>libraryView(memo())):act('network','На полотне',()=>showInBoard(request,x.card,{line,through,excerpt:quote.dataset.copy,focusLine:line,focusThrough:through})),
     act('pencil','Предложить изменение',async()=>{
       const ref=x.ref||x.version;
       const target=ref&&(await api('targets')).items.find(t=>t.token===ref);
       if(pane!==ticket)return;
       close();if(!changing)shiftField(true);
       if(target?.managed&&target.editable)useTarget(target);
       else{
         editTarget=null;
         if(target&&!links.includes(target.token))links.push(target.token);
         const end=text.value.length;
         selection=[end,end];
         insert((end?'\n':'')+'К материалу «'+title+'», строка '+line+'. ');
       }
       if(request!=='library')branch={id:request,title};
       syncMode();text.focus();
     }));
   const lineInfo=node('div',null,'sourceHead');
   lineInfo.append(tag,act('info','Сведения об источнике',showMeta));
   function paint(){
     const f=document.createDocumentFragment();
     for(const [i,t] of page.text.split('\n').entries()){
       const n=page.offset+i+1,part=node('div',null,'folioLine'),pick=node('button',String(n));
       pick.type='button';pick.setAttribute('aria-label','Строка '+n);pick.dataset.hint='Строка '+n+' · Shift для диапазона';
       part.dataset.line=String(n);
       part.append(pick,node('span',t||' '));
       part.addEventListener('click',e=>{
         if(!e.target.closest('button')&&!getSelection()?.isCollapsed)return;
         if(!e.shiftKey||!pre.querySelector('[data-line="'+anchor+'"]'))anchor=n;
         focus(Math.min(n,anchor),Math.max(n,anchor));
       });
       f.append(part);
     }
     pre.replaceChildren(f);
     prev.disabled=current===0;more.disabled=page.next==null;
     range.textContent=(current+1)+'–'+(current+pre.children.length)+' / '+fmt(page.total)+(remainder?' …':'');
   }
   pre.setAttribute('aria-label','Текст источника');pre.setAttribute('role','region');
   pre.tabIndex=0;
   paint();main.replaceChildren(slide);quoteBody.prepend(quote);
   side.append(lineInfo,titleBox);if(fullName)quoteBody.prepend(fullName);side.append(quoteBody,controls);
   focus(line,through,true);turnPage(slide);drift(side,60);
 }
 async function compareCards(a,b,request,ctx,back=null){
   const {main,side,ticket}=spread('Сопоставление','compareBook',back);
   const backTo=()=>compareCards(a,b,request,ctx);
   for(const [item,place,i] of [[a,main,0],[b,side,1]]){
     const x=ctx?.sources?.find(t=>t.card===item.card)||item;
     let value=item.excerpt||x.excerpt,label=x.title||x.name;
     if(!value||!label){
       const p=await sourcePage(request,item,Math.max(0,(item.line||1)-1),8);
       if(ticket!==pane)return;
       value=value||p.text;label=label||p.name;
     }
     const open=()=>readCard(x,backTo,null,request,ctx,item.line);
     place.append(eyebrow((i?'02':'01')+' / '+(x.when?stamp(x.when):'строка '+(item.line||1))),storyTitle(label,61),
       node('p',value,'bookQuote'),row(act('document','Открыть источник',open,'primary'),act('copy','Скопировать выдержку',()=>copy(value))));
     drift(place,i*100);
   }
 }
 function proof(back=null,state={}){
   const ctx=state.context||data,request=state.request||session?.id;
   if(!ctx||!request)return;
   const {main,side}=spread('Источники','referenceBook',back);
   const again=()=>proof(null,state);
   const open=x=>readCard(x,again,null,request,ctx);
   const material=key=>showDoc(key,again,{context:ctx,request});
   const pieces=ctx.sources;
   main.append(eyebrow('Основания ответа'),storyTitle('Источники'));
   if(pieces.length){
     shelf(main,side,pieces,(x,i)=>shelfTile(x.title,[shortType(x),x.via,'строка '+x.line].filter(Boolean).join(' · '),plateFor(x,i),()=>open(x)),
       x=>coverPage(x,side,()=>open(x)),state);
   }else{
     const webCount=ctx.web.reduce((n,x)=>n+x.rows.length,0);
     main.append(node('p',webCount?'Внешних результатов · '+webCount:'В этой области нет совпадений.'));
     side.append(eyebrow('Проверка'),storyTitle('Ход запроса'),node('p',ctx.audit));
     for(const msg of ctx.notes)side.append(node('p',msg));
   }
   const links=row(act('route','Ход поиска',()=>traceBook(again,{context:ctx,request}),'primary'),
     act('document','Открыть subAGENTS.md',()=>material('answer')),
     act('network','На полотне',()=>showInBoard(request)));
   if(pieces.length>1)links.append(act('split','Сопоставить с соседним источником',()=>{
     const a=state.selected||0;return compareCards(pieces[a],pieces[(a+1)%pieces.length],request,ctx,again);
   }));
   if(ctx.web.length)links.append(act('world','Веб-результаты',()=>detailsBook(again,ctx,request,'web')));
   if(ctx.gaps||ctx.notes.length||ctx.attachments?.length||ctx.scope?.end){
     const n=act(ctx.gaps?'alert':'info','Пробелы, вложения и версии',()=>detailsBook(again,ctx,request));n.classList.toggle('gap',!!ctx.gaps);links.append(n);
   }
   if(ctx.sourceCount>pieces.length)links.append(act('layers','Весь список материалов',()=>material('sources')));
   main.append(links);
 }
 function traceBook(back,state){
   const {context:ctx,request}=state;
   const {main,side}=spread('Ход поиска','historyBook traceBook',back);
   const again=()=>traceBook(null,state);
   const open=key=>showDoc(key,again,{context:ctx,request});
   const points=[
     {label:'Исходный запрос',icon:'exact',key:'request',value:ctx.questions?.[0]?.title||'Текст и параметры запроса',hint:'Markdown'},
     {label:'Поиск по частям',icon:'route',key:'parts',value:ctx.audit,hint:fmt(ctx.summary.matched)+' из '+fmt(ctx.summary.segments)+' с совпадениями'},
     {label:'Совпадения',icon:'layers',key:'matches',value:ctx.sources.slice(0,4).map(x=>x.title).join('\n')||'Прямых совпадений нет',hint:fmt(ctx.sourceCount)+' источников'},
     {label:'Основания и пробелы',icon:ctx.gaps?'alert':'check',key:'basis',value:ctx.gaps?ctx.missing.slice(0,4).map(x=>'№ '+x.id+' · '+x.title).join('\n'):ctx.lead,hint:ctx.gaps?'Пробелы · '+ctx.gaps:'Источники и выдержки'}
   ];
   if(ctx.web?.length)points.push({label:'Интернет',icon:'world',key:'web',hint:'Выдача и исключения',value:ctx.web.map(g=>providerNames[g.provider]+' · '+g.query).join('\n')});
   if(ctx.scope?.end||ctx.attachments?.length||ctx.notes.length)points.push({label:'Подробности',icon:'info',key:'more',hint:'Версии, вложения и замечания',value:ctx.notes.join('\n')||ctx.scope?.end||ctx.attachments.map(x=>x.name).join('\n')});
   const select=x=>x.key==='more'||x.key==='web'?detailsBook(again,ctx,request,x.key):open(x.key);
   main.append(eyebrow('Проверка ответа'),storyTitle('Ход поиска'));
   shelf(main,side,points,x=>shelfTile(x.label,x.hint,spanIcon(x.icon),()=>select(x)),(x,p,live,i)=>{
     p.replaceChildren(eyebrow('Шаг '+(i+1)+' / '+points.length),storyTitle(x.label),node('p',x.value,'bookQuote'),
       row(act('out','Открыть',()=>select(x),'primary'),act('document','Все материалы запроса',()=>detailsBook(again,ctx,request)),
         act('network','На полотне',()=>showInBoard(request)),act('layers','К источникам',()=>proof(again,state))));
     drift(p);
   },state);
 }
 function detailsBook(back,data,request,topic='all'){
   const ticket=show('Материалы запроса','wide metadata',back);
   const again=()=>detailsBook(null,data,request,topic);
   const readList=data.sources;
   const controls=row(act('network','На полотне',()=>showInBoard(request),'primary'),
     act('branch','Вернуть запрос',()=>loadRequest(request)),
     act('link','Скопировать ссылку',()=>copy(location.origin+'/#'+request)));
   if(session?.id===request&&session.parent)controls.append(act('left','Предыдущая ветка',()=>navigate(session.parent)));
   body.append(controls);paragraph(data.audit);
   for(const issue of data.notes)help(issue);
   if(data.scope?.end){
     body.append(node('h3','Версии на дату'));
     help('Учитывается дата получения в UTC. Для проверки действия нормы откройте исходник.');
     for(const item of data.scope.diff)paragraph(item.key+' · '+item.change+'\n'+(item.before||'нет версии')+' → '+item.after);
   }
   if(data.attachments?.length){
     body.append(node('h3','Вложения запроса'));
     for(const x of data.attachments){
       paragraph(x.name+' · '+fmt(x.size)+' байт · '+(x.tools.join(' · ')||'тип не распознан'));
       help('SHA-256 '+x.sha256);
       if(x.ocr)paragraph(x.ocr);
       if(x.vision){help('Описание визуальной модели');paragraph(x.vision);}
     }
   }
   for(const g of data.web){
     const title=node('h3',providerNames[g.provider]+' · '+g.query);title.className='webHeading';body.append(title);
     help('Показано '+g.rows.length+' · исключено '+g.excluded+(g.strict?' · строгие исключения':' · список проверен на клиенте'));
     for(const result of g.rows){
       const a=node('a',result.title||result.url);
       a.href=result.url;a.target='_blank';a.rel='noopener noreferrer';body.append(a);
       if(result.snippet)paragraph(result.snippet);
     }
   }
   if(data.gaps){
     body.append(node('h3','Не хватает оснований · '+data.gaps));
     for(const q of data.missing)help('№ '+q.id+' · '+q.title+(q.missing.length?' · не найдено '+q.missing.join(', '):''));
   }
   for(const [role,title] of [['hit','Найдены по запросу'],['possible','Похожие по смыслу'],['related','Входящие и исходящие связи']]){
     const rows=readList.filter(x=>x.role===role);if(!rows.length)continue;
     body.append(node('h3',title+' · '+rows.length));const l=list();
     for(const x of rows)l.append(item('['+x.card+'] '+x.title,(x.name+' · '+x.via+' · строки '+x.line+'–'+x.through),x.excerpt,()=>{
        const pos=body.scrollTop;
        return readCard(x,()=>{again();body.scrollTop=pos;},null,request,data);
     }));
   }
   if(data.sourceCount>readList.length)help('Все '+data.sourceCount+' материалов доступны в полном графе.');
   body.append(node('h3','Материалы запроса'));
   const r=row();
   for(const key of data.files)r.append(btn(mdNames[key]||key,()=>showDoc(key,again,{request,context:data})));
   if(ticket===pane)body.append(r);
   if(topic==='web')requestAnimationFrame(()=>{if(ticket===pane)body.querySelector('.webHeading')?.scrollIntoView({block:'nearest'});});
 }
 async function showHistory(state={}){
   const {main,side,ticket}=spread('История проекта','historyBook');
   const entries=state.entries||[],cached=new Map();
   const label=eyebrow(project.title+' / История'),filters=node('div',null,'bookFilters');
   main.append(label,filters);
   const open=x=>navigate(pathOf(x));
   function stage(x){return statuses[x.stage]||x.note||'Запрос';}
   const filterName=t=>t==='change'?'Правки':t==='query'?'Запросы':'Все';
   const renderList=(scope)=>{
     state.filter=scope;
     for(const a of filters.children)a.setAttribute('aria-pressed',String(a.dataset.val===scope));
     main.replaceChildren(label,filters);
     const items=entries.filter(x=>!scope||x.type===scope);
     shelf(main,side,items,x=>{
       const b=shelfTile(x.title,(x.parent?'Продолжение · ':'')+stamp(x.created)+' · '+stage(x),
         spanIcon(x.type==='change'?(x.stage==='protected'?'lock':x.stage==='conflict'?'alert':'pencil'):'search'),()=>open(x));
       b.dataset.kind=x.type;return b;
     },async(x,place,live)=>{
       const q=x.type!=='change',note=node('p',stage(x),'bookQuote'),actions=row(act('out','Открыть',()=>open(x),'primary'),
         act('network','Показать на полотне',()=>showInBoard(x.id)),act('branch','Продолжить ветку',()=>follow(x)));
       place.replaceChildren(eyebrow(q?'Запрос':'Изменение'),storyTitle(x.title,87),note,actions);
       drift(place);
       if(q){
         if(!cached.has(x.id))cached.set(x.id,api('status',{id:x.id,compact:true}));
         const r=await cached.get(x.id);if(!live())return;
         note.textContent=AtlasPrint.cut(displayText(r.result?.lead||r.note),313);
         actions.append(act('exact','Вставить запрос в поле',()=>loadRequest(x.id)));
       }else{
         note.textContent=stage(x)+' · '+(x.publication?.edges||[]).length+' '+plural(x.publication?.edges?.length||0,['связь','связи','связей']);
         actions.append(act('receipt','Квитанция',()=>receiptView(x,()=>showHistory(state))));
       }
     },state,entries.length?'В этом разделе пока пусто.':'Запросы и правки появятся здесь.');
     const tools=row(act('plus','Новый запрос',()=>{close();if(changing)shiftField(false);branch=null;syncMode();text.focus();},'primary'),
       act('layers','Вся память',()=>{close();if(changing)shiftField(false);selection=currentRange();insert('[Вся память](atlas:all)')}));
     if(session)tools.append(act('exact','Вернуть текст запроса',()=>loadRequest(session.id)));
     main.append(tools);
     if(!items.length){side.replaceChildren(eyebrow('На этом устройстве'),storyTitle(project.title),
       node('p',fmt(info?.cards||0)+' карточек · '+fmt(info?.vectors||0)+' фрагментов в индексе'));}
   };
   for(const k of ['','query','change']){
     const b=btn(filterName(k),()=>{state.offset=state.selected=0;renderList(k)});b.dataset.val=k;filters.append(b);
   }
   if(!state.entries){
     let offset=0;
     const seen=new Set();
     do{
       const p=await api('history',{project:project.id,offset,limit:100});
       if(ticket!==pane)return;
       for(const entry of p.items)if(!seen.has(entry.id)){seen.add(entry.id);entries.push(entry);}
       if(p.next!==null&&p.next<=offset)throw Error('Не удалось продолжить историю.');
       offset=p.next;
     }while(offset!==null);
     state.entries=entries;
   }
   renderList(state.filter||'');
 }
 function showEditor(){
   const ticket=show(changing?'Изменение памяти':'Запрос в Markdown','wide editorBook');
   const label=node('label',null,'draftBox');
   editor=node('textarea',null,'big');editor.setAttribute('aria-label','Текст запроса');
   editor.spellcheck=false;editor.value=text.value;editor.setSelectionRange(...selection);label.append(editor);
   const preview=node('article',null,'doc');preview.hidden=true;
   const toggle=act('document','Предпросмотр',()=>{
     preview.hidden=!preview.hidden;
     label.hidden=!preview.hidden;
     navIcon(toggle,preview.hidden?'document':'code',preview.hidden?'Предпросмотр':'К Markdown');
     if(!preview.hidden){
       preview.innerHTML=reader.render(editor.value);
       for(const a of preview.querySelectorAll('a'))a.removeAttribute('href');
       if(!preview.textContent.trim())preview.append(node('p','Поле пока пустое.'));
       drift(preview);
     }else{editor.focus({preventScroll:true});drift(editor);}
   });
   const count=node('small',null,'count');
   const footer=row(toggle,act('copy','Копировать',()=>copy(editor.value)),count,act('check','Вернуться к полотну',close,'primary'));
   const measure=()=>{count.textContent=fmt(editor.value.length)+' зн. · '+fmt(editor.value.split('\n').length)+' стр.';};
   editor.addEventListener('input',measure);
   editor.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();close();}});
   body.append(label,preview);
   const rows=node('div',null,'fileNotes');
   for(const [id,f] of locals){
     if(!editor.value.includes(id))continue;
     const remove=act('close','Удалить временную копию · '+f.name,async()=>{
       if(remove.disabled)return;
       const box=editor;remove.disabled=true;
       try{
         await api('erase',{id});locals.delete(id);
         const line=new RegExp('!?\\[(?:\\\\.|[^\\]])*\\]\\(atlas:(?:file|query)/'+id+'\\)','g');
         const clean=t=>t.replace(line,'');
         for(const d of drafts.values())d.value=clean(d.value);
         for(const f of [searchText,changeText,box])f.value=clean(f.value);
         if(ticket===pane){measure();remove.parentElement.remove();if(!preview.hidden)toggle.click();}
         notice('Временная копия удалена.');
       }finally{remove.disabled=false;}
     });
     rows.append(row(spanIcon(f.role==='query'?'document':'photo'),node('small',f.name+' · '+fmt(f.offset)+' байт'),remove));
   }
   if(rows.childElementCount){
     rows.append(node('small','Копии доступны '+(info?.retention||24)+' ч. Разобранный текст останется в истории.'));
     body.append(rows);
   }
   body.append(footer);measure();editor.focus({preventScroll:true});
 }
 function updateGraphStyle(){graphView?.restyle();}
 const byId=x=>registry?.items?.find(k=>k.id===x);
 function unmap(){
   boardReady++;clearTimeout(boardPoll);
   excerptSize.disconnect();
   graphView?.destroy();graphView=null;boardFocus=null;mapContent=null;
   ins.hidden=true;$('.atlasMap').hidden=true;$('.results').hidden=false;
   surface.classList.remove('onBoard');mediaState();requestAnimationFrame(()=>lines());
 }
 async function adoptProject(id){
   if(project?.id===id)return;
   if(!byId(id))registry=await api('projects');
   if(!byId(id))throw Error('Проект недоступен на этом устройстве.');
   if(project){
     updateDraft();states.set(project.id,{changing,editTarget,branch,links});
     unmap();
   }
   if(registry.current!==id)registry=await api('projects',{action:'select',id});
   project=byId(id);
   ({changing=false,editTarget=null,branch=null,links=[]}=states.get(id)||{});
   text=changing?changeText:searchText;
   searchText.hidden=changing;changeText.hidden=!changing;
   projectCards=0;
   $('.project span').textContent=project.title;$('.project').dataset.hint='Проекты · '+project.title;
   syncMode();draft();
 }
 async function switchProject(id){
   close();clearTimeout(poll);
   await adoptProject(id);
   history.pushState(null,'',location.pathname);
   await restore('');
 }
 async function chooseProject(){
   const ticket=show('Проекты','narrow projects');
   const p=await api('projects');
   if(ticket!==pane)return;
   registry=p;
   const filter=input('Найти проект','','search');filter.placeholder='Название';
   filter.parentElement.hidden=p.items.length<=5;
   const v=list();
   const edit=(a=null)=>{
     show(a?'Переименовать проект':'Новый проект','narrow projectTitle',chooseProject);
     const box=input('Название проекта',a?.title||'');box.maxLength=92;box.placeholder='Название';
     const save=async()=>{
       if(!box.value.trim())throw Error('Введите название проекта.');
       if(a){
         registry=await api('projects',{action:'rename',id:a.id,title:box.value});
         project=byId(project.id);$('.project span').textContent=project.title;$('.project').dataset.hint='Проекты · '+project.title;
         if(!session)document.title=project.title+' · Атлас';
         close();
       }else{
         const r=await api('projects',{action:'create',title:box.value});
         registry=r;await switchProject(r.current);
       }
     };
     const ok=act('check',a?'Сохранить название':'Создать проект',save,'primary');
     box.parentElement.classList.add('nameEntry');box.parentElement.append(ok);
     box.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();safe(save);}});
     box.focus();box.select();
   };
   const update=()=>{
     const term=filter.value.trim().toLocaleLowerCase('ru');v.replaceChildren();
     for(const a of p.items){
       if(!a.title.toLocaleLowerCase('ru').includes(term))continue;
       const x=btn('',()=>switchProject(a.id),'choice');
       x.dataset.active=a.id===project.id;
       x.append(spanIcon('file'),node('span',a.title));
       if(a.id===project.id)x.append(spanIcon('check'));
       const entry=row(x,act('pencil','Переименовать · '+a.title,()=>edit(a)));
       v.append(entry);
     }
     if(!v.childNodes.length)v.append(node('p','Проект не найден.'));
   };
   filter.addEventListener('input',update);update();
   const plus=btn('Новый проект',()=>edit(),'addProject');plus.prepend(spanIcon('plus'));body.append(plus);
   if(!filter.parentElement.hidden)filter.focus();
 }
 async function boardData(projectId){
   const allNodes=new Map(),edges=new Map();
   let offset=0,r;
   do{
     r=await api('board',{project:projectId,offset});
     for(const x of r.nodes){
       const old=allNodes.get(x.id);
       if(!old)allNodes.set(x.id,x);
       else{
         const winner=x.role==='hit'||!old.request&&x.request?x:old;
         allNodes.set(x.id,{...old,...x,...winner,positions:{...old.positions,...x.positions},uses:[...new Set([...(old.uses||[]),...(x.uses||[])])]});
       }
     }
     for(const e of r.edges)edges.set(e.from+'|'+e.to+'|'+e.kind,e);
     offset=r.next;
   }while(offset!=null);
   return {project:r.project,nodes:[...allNodes.values()],edges:[...edges.values()],total:r.total};
 }
 async function showGraph(focus=null){
   close();closeMenus();
   if(!project)return;
   const key=++boardReady,pr=project.id;
   const g=await boardData(pr);
   if(key!==boardReady||project?.id!==pr)return;
   projectCards=g.total;
   if(!g.total){unmap();empty(true);action('projectMap').hidden=true;return;}
   empty(false);
   surface.classList.add('onBoard');$('.results').hidden=true;$('.atlasMap').hidden=false;
   orb.visible(false);action('projectMap').hidden=true;$('.step').hidden=true;
   if(!graphView){
     graphView=new AtlasBoard(view,g,x=>safe(()=>inspectNode(x)));
   }else graphView.update(g);
   action('unmap').hidden=!session&&!g.nodes.some(x=>x.role==='query');
   if(focus)graphView.choose('a'+focus);else if(!ins.hidden&&boardFocus)graphView.choose(boardFocus);
   if(g.nodes.some(x=>x.role==='query'))$('.step').hidden=true;
   scheduleBoard(g);
 }
 function scheduleBoard(g){
   clearTimeout(boardPoll);
   if(!graphView)return;
   const working=g.nodes.some(x=>x.activity&&!x.done);
   boardPoll=setTimeout(()=>safe(async()=>{
     try{await refreshBoard();}catch(e){if(graphView)scheduleBoard(graphView.model);throw e;}
   }),working?1800:22000);
 }
 async function refreshBoard(){
   if(!graphView)return;
   const owner=graphView;
   if(document.hidden){scheduleBoard(owner.model);return;}
   const g=await boardData(project.id);
   if(graphView!==owner)return;
   const progress=g.nodes.find(t=>t.id===boardFocus);
   const before=owner.model.nodes.find(t=>t.id===boardFocus);
   const fresh=g.nodes.length!==owner.model.nodes.length||g.edges.length!==owner.model.edges.length||
     g.nodes.some((t,i)=>{const prev=owner.model.nodes[i];return !prev||t.stage!==prev.stage||t.id!==prev.id||t.done!==prev.done||t.token!==prev.token||t.current!==prev.current||t.title!==prev.title;})||
     g.edges.some((t,i)=>{const prev=owner.model.edges[i];return !prev||prev.kind!==t.kind||prev.from!==t.from||prev.to!==t.to;});
   if(fresh){
     graphView.update(g);projectCards=g.total;
     action('unmap').hidden=!g.nodes.some(x=>x.role==='query');
   }
   if(progress&&(fresh||!before?.done||progress.stage!==before?.stage)&&!ins.hidden)await inspectNode(owner.at(progress));
   scheduleBoard(g);
 }
 function openActivity(){
   if(!graphView)return;
   const keys=graphView.model.nodes.filter(x=>x.role==='query');
   const x=keys.find(y=>y.id===boardFocus)||keys.find(y=>y.activity===session?.id)||keys.at(-1);
   if(x)navigate(x.activity);else ins.hidden=true;
 }
 function follow(x){
   branch={id:x.activity||x.id,title:x.title};
   if(changing)shiftField(false);
   close();syncMode();text.focus();
 }
 async function inspectNode(x){
   boardFocus=x?.id;
   excerptSize.disconnect();
   ins.replaceChildren();ins.hidden=!x;
   ins.scrollTop=0;
   if(changing&&!changeText.value.trim()&&(!editTarget||editTarget.implicit)){
     const token=x?.token||(x?.kind==='knowledge'?x.version:null);
     editTarget=token&&x.current!==false&&!['archived','related'].includes(x.role)?{token,title:x.title,implicit:true}:null;
     syncMode();
   }
   if(!x)return;
   ins.dataset.role=x.role;ins.dataset.stage=x.stage||'';
   const dismiss=act('close','Закрыть',()=>{ins.hidden=true;boardFocus=null;graphView?.clear();},'dismiss');
   const label=node('small',x.kind||'Источник'),title=node('h3',x.title),desc=node('p',''),footer=row();
   ins.append(dismiss,label,title,desc,footer);
   if(x.role==='query'){
     const r=await api('status',{id:x.activity});
     if(boardFocus!==x.id)return;
     label.textContent=(r.done?'Запрос':'В работе')+' · '+stamp(x.created);
     desc.textContent=short(displayText(r.result?.lead||r.note),305);
     footer.append(act('answer','Открыть ответ',()=>navigate(x.activity)),act('branch','Продолжить ветку',()=>follow(x)));
     if(!r.done)footer.append(act('stop','Остановить запрос',async()=>{await api('stop',{id:r.id});await refreshBoard()}));
     if(r.result)footer.append(act('document','Открыть subAGENTS.md',async()=>{session={...r};data=r.result;await showDoc()}));
   }else if(x.role==='change'){
     const r=await api('receipt',{id:x.activity});
     if(boardFocus!==x.id)return;
     const c=r.publication;
     label.textContent=(statuses[r.stage]||r.stage)+' · '+stamp(x.created);
     ins.dataset.stage=r.stage;
     const state=r.stage==='protected'?'У этой ветки нет разрешения на изменение. Действующая версия сохранена.':
       r.stage==='conflict'?'Базовая версия уже изменилась. Выберите актуальную запись для новой заявки.':
       !r.done?'Отправлено в очередь. Связи появятся после публикации.':
       r.stage!=='accepted'?'Изменение не применено.':
       r.op==='delete'?'Снято с публикации. Исходная версия сохранена в истории.':
       !c.current?'Есть более новая версия этой записи.':
       c.edges.length?'Связи в опубликованной памяти\n'+c.edges.slice(0,5).map(e=>'· '+(e.title||e.key)+' · '+e.reason).join('\n'):
       'Сохранено в проекте «'+project.title+'».';
     desc.textContent=state+(c?.unresolved?'\nСвязей без опубликованной цели · '+c.unresolved:'');
     footer.append(act('receipt','Квитанция',()=>receiptView(r)),act('branch','Продолжить ветку',()=>follow(x)));
     if(c?.current&&c?.path&&r.op!=='delete')footer.prepend(act('document','Прочитать',()=>publishedRecord(c.token)));
   }else if(x.card&&x.request){
     label.textContent=shortType(x)+(x.line?x.through>x.line?' · строки '+x.line+'–'+x.through:' · строка '+x.line:'');
     const original=graphView?.cy.getElementById(x.id)?.data('request');
     let content=x.excerpt;
     if(!x.focusLine&&original&&x.request!==original){
       const packet=await api('status',{id:x.request});
       if(!label.isConnected||boardFocus!==x.id)return;
       content=packet.result?.sources?.find(a=>a.card===x.card)?.excerpt;
     }
     desc.textContent=short(displayText(content||x.name),280);
     footer.append(act('document','Читать источник',()=>readCard(x,null,null,x.request,null,x.focusLine,x.focusThrough)),act('answer','К ответу',()=>navigate(x.request)));
     if(x.version)footer.append(act('link','Связать с записью',()=>{if(!links.includes(x.version))links.push(x.version);if(!changing)shiftField(true);syncMode();}));
   }else if(x.token||x.change){
     label.textContent=x.role==='archived'?'Архив':'Знание';
     desc.textContent=x.relation||'';
     if(x.token&&x.current!==false&&x.role!=='archived')footer.append(act('document','Прочитать',()=>publishedRecord(x.token)));
     if(x.change)footer.append(act('receipt','Квитанция',async()=>receiptView(await api('receipt',{id:x.change}))));
   }else{
     label.textContent=x.role==='gap'?'Пробел':x.role==='part'?'Часть запроса':'Связь';
     desc.textContent=x.relation||x.name||'';
     if(x.context)footer.append(act('answer','К запросу',()=>navigate(x.context)));
   }
   const graph=graphView,edges=graph?.model.edges;
   if(edges?.some(e=>e.from===x.id||e.to===x.id)){
     const list=node('div',null,'peerLinks'),visited=new Set();
     const nearby=edges.filter(e=>e.from===x.id||e.to===x.id).sort((a,b)=>Number(b.from===x.id)-Number(a.from===x.id));
     for(const edge of nearby){
       const targetId=edge.from===x.id?edge.to:edge.from;
       if(visited.has(targetId))continue;
       visited.add(targetId);
       const n=graph.cy.getElementById(targetId).data();
       if(!n?.title||n.title===x.title)continue;
       const item=btn('',()=>{if(graphView===graph)graph.choose(targetId);});
       item.append(node('span',displayText(n.title)),spanIcon('out'));
       item.dataset.hint=edge.kind+' · '+n.title;item.setAttribute('aria-label',item.dataset.hint);
       list.append(item);if(list.childElementCount===2)break;
     }
     if(list.childElementCount)ins.insertBefore(list,footer);
     footer.append(act('network','Все связи',()=>inspectRelations(x)));
   }
   desc.addEventListener('scroll',()=>shadeExcerpt(desc),{passive:true});excerptSize.observe(desc);
   if(reduce.matches||ins.hidden)return;
   for(const [i,el] of [...ins.querySelectorAll('h3,p,.peerLinks,.row')].entries())drift(el,32*i);
 }
 function inspectRelations(x){
   const b=graphView;if(!b)return;
   const near=b.model.edges.filter(e=>e.from===x.id||e.to===x.id).map(e=>{
     const outward=e.from===x.id,id=outward?e.to:e.from,n=b.cy.getElementById(id);
     if(!n.length)return null;
     return {id,kind:e.kind,outward,n:b.at(n.data(),x.activity)};
   }).filter(Boolean);
   const {main,side}=spread('Связи','links referenceBook');
   main.append(eyebrow('На полотне'),storyTitle(x.title||x.name||'Материал',52));
   const filter=node('input');filter.type='search';filter.placeholder='Найти среди связей';filter.setAttribute('aria-label',filter.placeholder);
   filter.hidden=near.length<=6;
   const group=node('div',null,'friends');main.append(filter,group);
   const open=id=>{close();if(graphView===b){const at=near.find(v=>v.id===id)?.n;b.choose(id,true,at?.request===x.activity?at:null);}};
   const draw=()=>{
     const q=compact(filter.value).toLocaleLowerCase('ru');
     const found=near.filter(({n,kind})=>!q||[n.title,n.name,n.excerpt,kind].join(' ').toLocaleLowerCase('ru').includes(q));
     group.replaceChildren();
     shelf(group,side,found,({n,id,kind,outward},i)=>shelfTile(n.title||n.name||'Материал',
       (outward?'→ ':'← ')+kind+(n.line?' · строка '+n.line:''),n.activity?spanIcon(n.role==='change'?'pencil':'branch'):plateFor(n,i),()=>open(id)),
       ({n,id,kind},target)=>{
         const controls=row(act('network','На полотне',()=>open(id),'primary'));
         if(n.card&&n.request)controls.append(act('document','Читать источник',()=>readCard(n,()=>inspectRelations(x),null,n.request,null,n.focusLine,n.focusThrough)));
         if(n.activity&&n.role==='query')controls.append(act('answer','Открыть ответ',()=>navigate(n.activity)));
         if(n.activity&&n.role==='change')controls.append(act('receipt','Квитанция',async()=>receiptView(await api('receipt',{id:n.activity}),()=>inspectRelations(x))));
         target.replaceChildren(eyebrow(kind),storyTitle(n.title||n.name||'Материал',64),node('p',AtlasPrint.compact(n.excerpt||n.relation||n.name),'bookQuote'),controls);
         drift(target);
       },{},'Нет совпадений');
   };
   filter.addEventListener('input',draw);draw();
 }
 function sealView(main,sign,kind='ok'){
   const mark=node('div',null,'statusMark');mark.dataset.tone=kind;mark.setAttribute('aria-hidden','true');
   for(let i=0;i<3;i++){const orbit=node('i');orbit.style.setProperty('--n',i);mark.append(orbit);}
   mark.append(spanIcon(sign));main.append(mark);drift(main);
 }
 function receiptView(r,back=null){
   const {main,side,ticket}=spread('Квитанция','receiptBook',back),c=r.publication;
   const problem=r.done&&r.stage!=='accepted';
   const removed=r.op==='delete',retired=c&&!c.current&&r.stage==='accepted';
   const infoOf=()=>receiptView(r);
   sealView(main,problem?r.stage==='protected'?'lock':'alert':r.done?removed?'tray':'check':'clock',problem?'warn':r.done?'ok':'pending');
   const message=!r.done?'В очереди':problem?statuses[r.stage]||r.stage:removed?'Снято с публикации':retired?'Есть новая редакция':'Опубликовано';
   const notes=!r.done?'Передача завершена. Обработка и обновление каталога продолжаются отдельно.':
     problem?r.stage==='protected'?'Запись защищена. Исходная версия сохранена.':r.stage==='conflict'?'Версия изменилась во время обработки. Эта правка не применена.':'Изменение не применено.':
     removed?'Прежняя версия осталась в истории.':retired?'В поиске доступна более поздняя версия.':
     c?.edges?.length?c.edges.slice(0,3).map(e=>e.title||e.key).join(' · '):'Проект «'+project.title+'»';
   side.append(eyebrow('Квитанция / '+project.title),storyTitle(message),node('p',r.title,'changeName'),node('p',notes,'bookQuote'));
   const metadata=()=>{
     show('О передаче','metaBook',infoOf);
     paragraph(r.title);
     const fields=[['Статус',message],['Передано',stamp(r.created)],['Область',r.scope],['Объект',r.object],['Идентификатор',r.id],
       ['Базовая версия',r.base],['Редакция',c?.token],['Обработано',c?.received&&stamp(c.received)]];
     for(const [name,value] of fields)if(value){
       const meta=node('div',null,'metaField');meta.append(node('small',name),node('code',value),act('copy','Копировать · '+name,()=>copy(value)));body.append(meta);
     }
     if(c?.edges?.length){body.append(node('h3','Установленные связи'));for(const e of c.edges)paragraph((e.title||e.key)+' · '+e.reason);}
     if(c?.unresolved)help('Цель ещё не опубликована или снята. Ожидают подтверждения связей · '+c.unresolved);
   };
   const actions=row(act('network','На полотне',()=>showInBoard(r.id),'primary'));
   if(c?.current&&!removed&&r.stage==='accepted')actions.append(act('document','Прочитать',()=>publishedRecord(c.token,infoOf)));
   if(problem)actions.append(act('layers','Выбрать актуальную запись',()=>pickTarget('target',null,false,infoOf)));
   actions.append(act('info','Сведения о передаче',metadata),act('link','Скопировать ссылку',()=>copy(r.url||location.origin+'/#edit-'+r.id)));
   side.append(node('small',stamp(c?.received||r.created)),actions);
   if(!r.done){
     const poll=async()=>{
       if(ticket!==pane)return;
       if(document.hidden){setTimeout(poll,2600);return;}
       try{
         const next=await api('receipt',{id:r.id});if(ticket!==pane)return;
         if(next.done){receiptView(next);return;}
       }catch(e){if(ticket===pane)notice(e.message);}
       if(ticket===pane)setTimeout(poll,3400);
     };
     setTimeout(poll,2600);
   }
 }
 async function publishedRecord(token,back=null){
   const {main,side,ticket}=spread('Опубликованная запись','recordBook documentBook',back);
   const r=await api('targets',{token});
   if(ticket!==pane)return;
   const again=()=>publishedRecord(token);
   const rendered=node('article',null,'reading doc');
   rendered.innerHTML=reader.render(r.markdown||'Оригинал опубликован в реестре. Найдите его по названию или идентификатору.');
   decorateDoc(rendered);
   const tools=row(act('copy','Скопировать',()=>copy(r.markdown||r.title),'primary'));
   if(r.managed&&r.editable)tools.append(act('pencil','Уточнить эту запись',()=>{close();useTarget(r);}));
   tools.append(act('link','Связать с новой заметкой',()=>linkNote(r)),act('info','Версия',()=>{
     show('Версия','narrow metaBook',again);paragraph(r.title);help(r.scope+' / '+r.object);paragraph(r.token);
     body.append(row(act('copy','Копировать идентификатор',()=>copy(r.token),'primary')));
   }));
   main.append(eyebrow(r.scope),storyTitle(r.title),rendered,tools);
   sealView(side,r.editable?'pencil':'lock',r.editable?'ok':'pending');
 }
 function linkNote(r){
   close();if(!changing)shiftField(true);
   editTarget=null;
   if(!links.includes(r.token))links.push(r.token);
   if(!/^запомни\b/iu.test(text.value)&&!/^запомни(?:[,:\s]|$)/iu.test(text.value)){
     text.value='Запомни: '+text.value.trim();text.setSelectionRange(text.value.length,text.value.length);updateDraft();
   }
   syncMode();text.focus();
 }
 function syncMode(){
   surface.classList.toggle('changing',changing);
   const shift=action('shift');
   shift.setAttribute('aria-pressed',String(changing));
   shift.dataset.hint=changing?'К поиску · Alt+←':'Изменить память · Alt+→';
   shift.setAttribute('aria-label',shift.dataset.hint);
   action('search').replaceChildren(spanIcon(changing?'send':'search'));
   const sendLabel=changing?'Проверить изменение':'Выполнить запрос';
   action('search').setAttribute('aria-label',sendLabel);action('search').dataset.hint=sendLabel+' · Ctrl + Enter';
   for(const b of all('[data-add]')){
     const k=b.dataset.add;
     b.hidden=changing?!['file','url','link','queue','target'].includes(k):['target','link'].includes(k)||(k==='follow'&&!session&&!boardFocus);
   }
   const target=action('binding');
   const label=changing?(editTarget?.title||(links.length?'Связей · '+links.length:'')):branch?.title;
   target.hidden=!label;
   if(label){navIcon(target,changing?editTarget?'pencil':'link':'branch',label+(changing&&!editTarget?'':' · отвязать'));}
   placeholder();
 }
 function shiftField(next=!changing){
   if(next===changing)return;
   closeMenus();updateDraft();
   const old=text,dir=next?1:-1;
   changing=next;text=changing?changeText:searchText;
   if(next&&!editTarget&&!changeText.value.trim()){
     const x=graphView?.model.nodes.find(x=>x.id===boardFocus);
     const candidate=x?.token||(x?.kind==='knowledge'?x.version:null)||(!graphView&&selected&&findCard(selected).kind==='knowledge'?findCard(selected).ref:null);
     if(candidate&&x?.current!==false&&!['archived','related'].includes(x?.role))editTarget={token:candidate,title:x?.title||findCard(selected).title,implicit:true};
   }
   old.hidden=true;text.hidden=false;
   draft();syncMode();
   if(!reduce.matches){
     const glow=old.cloneNode(false);glow.removeAttribute('aria-label');glow.setAttribute('aria-hidden','true');
     glow.className='leaving';glow.value=old.value;glow.hidden=false;glow.inert=true;glow.tabIndex=-1;
     compose.append(glow);
     const a=glow.animate([{opacity:.85,transform:'translateX(0)'},{opacity:0,transform:'translateX('+(-dir*44)+'px)'}],{duration:190,easing:'ease-in',fill:'both'});
     a.finished.then(()=>glow.remove(),()=>glow.remove());
     text.animate([{opacity:0,transform:'translateX('+(dir*45)+'px)'},{opacity:1,transform:'translateX(0)'}],{duration:350,easing:'cubic-bezier(.15,.83,.3,1)'});
     compose.animate([{transform:'translate(-50%,'+(blank?'-50%':'-100%')+') scale(1)'},{transform:'translate(calc(-50% + '+dir*7+'px),'+(blank?'-50%':'-100%')+') scale(.985)'},{transform:'translate(-50%,'+(blank?'-50%':'-100%')+') scale(1)'}],{duration:415,easing:'ease-out'});
   }
   text.focus({preventScroll:true});
 }
 function useTarget(r){
   if(!changing)shiftField(true);
   editTarget=r;syncMode();text.focus();
 }
 async function pickTarget(op,candidates=null,again=false,back=null){
   const associate=op==='link',library=op==='library';
   const {main,side,ticket}=spread(library?'Редакции':'Связанные записи','selectionBook historyBook',back);
   main.append(eyebrow(library?'Опубликованные версии':project.title),storyTitle(library?'Память':associate?'Связи':'О какой записи идёт речь?'));
   const filter=node('input');filter.type='search';filter.placeholder='Название или область';filter.setAttribute('aria-label',filter.placeholder);
   const group=node('div',null,'friends'),tools=row();main.append(filter,group,tools);
   const targets=candidates||(await api('targets')).items;
   if(ticket!==pane)return;
   targets.sort((a,b)=>(b.scope===project.scope)-(a.scope===project.scope)||Number(b.managed||false)-Number(a.managed||false)||b.token.localeCompare(a.token));
   const active=new Set(links),state={};
   const returnTo=()=>pickTarget(op,candidates,again);
   const open=async x=>{
     if(library)return publishedRecord(x.token,returnTo);
     if(associate){
       if(active.has(x.token))active.delete(x.token);else active.add(x.token);
       for(const el of group.querySelectorAll('.shelfTile')){
         const on=active.has(el.dataset.token);el.setAttribute('aria-pressed',String(on));
         el.firstElementChild.replaceWith(spanIcon(on?'check':el.dataset.icon));
       }
       return;
     }
     if(!x.editable)return protectedView(x,returnTo);
     close();useTarget(x);if(again)await reviewChange();
   };
   const details=(x,p)=>{
     const tools=row();
     if(!associate){
       if(!library&&x.editable)tools.append(act('check','Выбрать запись',()=>open(x),'primary'));
       tools.append(act('document','Открыть запись',()=>publishedRecord(x.token,returnTo),library?'primary':''),
         act('link','Связать с новой заметкой',()=>linkNote(x)));
     }
     const meta=node('p',x.editable?'Можно предложить правку':'Только чтение','bookQuote');
     p.replaceChildren(eyebrow(x.scope),storyTitle(x.title),meta,tools);
     drift(p);
   };
   const draw=()=>{
     group.replaceChildren();
     const q=filter.value.trim().toLocaleLowerCase('ru'),visible=targets.filter(t=>(t.title+' '+t.scope+' '+t.object).toLocaleLowerCase('ru').includes(q));
     if(!visible.length)side.replaceChildren();
     shelf(group,side,visible,x=>{
        const mainIcon=x.editable?'document':'lock';
        const b=shelfTile(x.title,x.scope+(x.editable?'':' · только чтение'),spanIcon(associate&&active.has(x.token)?'check':mainIcon),()=>open(x));
        b.dataset.token=x.token;b.dataset.icon=mainIcon;
        if(associate)b.setAttribute('aria-pressed',String(active.has(x.token)));return b;
     },details,state,'Нет подходящих записей.');
   };
   if(associate)tools.append(act('check','Применить связи',()=>{links=[...active];close();syncMode();},'primary'),
     act('close','Снять все связи',()=>{active.clear();draw();}));
   if(library){
     tools.append(act('search','Искать по всем карточкам',()=>{close();if(changing)shiftField(false);selection=currentRange();insert('[Вся память](atlas:all)');},'primary'),
       act('clock','История проекта',()=>{close();return showHistory();}));
     if(!targets.length)main.append(node('p','Для поиска по остальным материалам откройте всю память.'));
   }
   filter.addEventListener('input',()=>{state.offset=state.selected=0;draw();});
   draw();if(!library)filter.focus({preventScroll:true});
 }
 function protectedView(x,back=null){
   const {main,side}=spread('Доступ','historyBook protectedBook',back);
   sealView(main,'lock','warn');
   side.append(eyebrow('Только чтение'),storyTitle('Источник защищён'),node('p',x.title,'changeName'),
     node('p','Оригинал останется неизменным. Предложение можно сохранить в отдельной заметке.','bookQuote'));
   const link=btn('Связать заметку',()=>linkNote(x),'primary');link.append(spanIcon('link'));
   side.append(row(link,act('document','Читать источник',()=>publishedRecord(x.token,()=>protectedView(x)))));
 }
 async function reviewChange(){
   const markdown=changeText.value.trim();
   if(!markdown){text.focus();return;}
   if(uploadCount||action('search').disabled)return;
   const saveProject=project.id,context=editTarget?.token;
   const request={project:saveProject,base:context,implicit:!!editTarget?.implicit,markdown,links,editable:true};
   if(branch)request.parent=branch.id;
   const send=action('search');
   send.disabled=true;compose.setAttribute('aria-busy','true');
   let preview;
   try{preview=await api('change',request);}
   finally{send.disabled=false;compose.removeAttribute('aria-busy');}
   if(saveProject!==project.id||!changing||markdown!==changeText.value.trim()||context!==editTarget?.token)return;
   if(preview.clarify){
     if(preview.clarify.includes('защищена')&&context){
       const target=(await api('targets')).items.find(t=>t.token===context);
       if(target&&project.id===saveProject)return protectedView(target);
     }
     if(preview.candidates?.length)return pickTarget('target',preview.candidates,true);
     return notice(preview.clarify,6500);
   }
   const {op,base,object,scope}=preview;
   const removing=op==='delete',adding=op==='add';
   const {main,side,ticket}=spread('Проверка изменения','revision');
   main.append(eyebrow(project.title+' / Проверка'),storyTitle(removing?'Снять с публикации?':adding?'Запомнить':'Новая редакция'));
   if(preview.model)main.append(node('p','Предложение локальной модели. Сверьте текст перед отправкой.','operationNote'));
   if(removing)main.append(node('p','Запись исчезнет из текущего поиска. В истории останется её прежняя версия.','operationNote'));
   const name=node('input');name.value=preview.title;name.setAttribute('aria-label','Заголовок');name.maxLength=160;
   name.className='revisionTitle';name.readOnly=removing;main.append(name);
   const contents=node('textarea'),before=node('div',null,'beforeEdit'),comparison=node('div',null,'editComparison');
   contents.value=preview.markdown;contents.readOnly=removing;contents.setAttribute('aria-label','Текст записи');
   contents.rows=Math.min(9,Math.max(3,contents.value.split('\n').length+1));
   before.hidden=adding||preview.previous==null;
   if(!before.hidden){
     const old=node('del',preview.previous);if(removing)old.className='retired';
     before.append(node('small',removing?'Снимается с публикации':'Было'),old);
   }
   if(!adding)contents.hidden=removing;
   const after=node('div',null,'afterEdit');after.hidden=removing;
   if(!adding&&!removing)after.append(node('small','Станет'));
   after.append(contents);comparison.append(before,after);main.append(comparison);
   const hint=eyebrow('Куда попадёт запись'),destination=node('div',null,'changePlaces');
   side.append(hint,destination);
   function place(iconKey,title,description,more){
     const item=node('details',null,'changePlace'),head=node('summary'),p=node('span');
     p.append(node('strong',title),node('small',description));head.append(spanIcon(iconKey),p,spanIcon('chevron'));
     item.append(head,typeof more==='string'?node('p',more):more);
     destination.append(item);return item;
   }
   place('file',project.title,'Папка проекта',scope+' / '+object);
   const names=node('div');
   const references=preview.links||links;
   if(references.length){
     place('link','Связанные записи',fmt(references.length)+' '+plural(references.length,['ссылка','ссылки','ссылок']),names);
     names.textContent=references.join(' · ');
     safe(async()=>{
       const targets=(await api('targets')).items;
       if(ticket!==pane)return;
       const labels=new Map(targets.map(t=>[t.token,t.title]));
       names.replaceChildren(...references.map(t=>node('p',labels.get(t)||t)));
     });
   }
   let allow;
   if(adding){
     allow=input('Разрешить дальнейшие правки',true,'checkbox');
     const pref=place('lock','Доступ','Правки с сохранением версий',allow.parentElement);
     const label=pref.querySelector('small');
     allow.addEventListener('change',()=>{label.textContent=allow.checked?'Правки с сохранением версий':'Только чтение';});
   }else{
     place('clock','Исходная редакция','Останется в истории',base||'');
   }
   if(preview.attachments.length)place('photo','Вложения','Копии в открытой очереди',preview.attachments.join(' · ')).open=true;
   place('tray','Очередь','Обработка по правилам хранилища','Сначала появится заявка на полотне. После обработки в квитанции появятся решение и найденные связи.');
   const confirm=btn(removing?'Снять с публикации':'В очередь',async()=>{
     if(confirm.disabled||saveProject!==project.id)return;
     confirm.disabled=true;
     try{
       const sent=await api('change',{...request,op,base,title:name.value.trim(),markdown:contents.value.trim(),scope,object,
         editable:allow?.checked||false,confirm:true,confirmToken:base});
       if(project.id!==saveProject)return;
       close();if(markdown===changeText.value.trim())changeText.value='';editTarget=null;links=[];branch=null;syncMode();updateDraft();
       clearTimeout(poll);
       history.pushState(null,'',location.pathname+'#edit-'+sent.id);
       await showGraph(sent.id);
     }finally{confirm.disabled=false;}
   },removing?'warn':'primary');
   confirm.append(spanIcon(removing?'tray':'send'));
   const actions=row(act('left','Вернуться к черновику',()=>{close();changeText.focus();}));
   if(!removing)actions.append(act('pencil','Перейти к тексту',()=>{contents.focus();contents.setSelectionRange(contents.value.length,contents.value.length);}));
   actions.append(confirm);main.append(actions);drift(main);drift(side,85);
 }

 function queue(){
   const token=show('В очередь на разбор','intakeBook');
   const choices={note:'Текстовая пометка',upload:'Выбрать файл…'};
   for(const [id,f] of locals)choices[id]=f.name;
   const source=input('Что передать','note','text',choices);
   const target=input('Файл','','file');
   const note=input('Пометка',selectedText()||(session?.title||''),'textarea');
   note.placeholder='Что сохранить и с чем связать';
   const kind=input('Тип','метка','text',Object.fromEntries(['метка','данные','проект','набор','образец','правило','связь','ветка','навык','источник'].map(s=>[s,s])));
   const scope=input('Область или проект',project.scope);
   const obj=input('Объект','');
   const now=new Date(),date=String(now.getFullYear())+'-'+String(now.getMonth()+1).padStart(2,'0')+'-'+String(now.getDate()).padStart(2,'0');
   const tag=input('Метки',date);
   obj.maxLength=tag.maxLength=36;scope.maxLength=24;
   const sealed=input('Зашифровать для получателя',false,'checkbox');
   sealed.disabled=!info?.canSeal;
   const reminder=help('');
   const parcel=node('details',null,'parcel'),heading=node('summary'),route=node('span'),meta=node('div',null,'formGrid');
   const hint=node('small','Буквы, цифры и дефис. Несколько меток разделяйте знаком +.');
   heading.append(spanIcon('layers'),route,spanIcon('chevron'));parcel.append(heading,meta,hint);
   sealed.parentElement.before(parcel);for(const field of [kind,scope,obj,tag])meta.append(field.parentElement);
   let manual=false;
   obj.addEventListener('input',()=>{manual=!!obj.value.trim()});
   const label=()=>{
     target.parentElement.hidden=source.value!=='upload';
     note.parentElement.hidden=source.value!=='note';
     parcel.hidden=sealed.checked;paper.classList.toggle('sealed',sealed.checked);
     const fileName=(source.value==='upload'?target.files[0]:locals.get(source.value))?.name||'';
     if(!manual){
       const base=source.value==='note'?note.value.trim().slice(0,120):fileName.replace(/\.[^.]+$/,'');
       obj.value=base.replace(/[^а-яёa-z0-9]+/gi,'-').replace(/^-+/,'').slice(0,36).replace(/-+$/,'')||(source.value==='note'?'Пометка':'Файл');
     }
     route.textContent=[kind.value,scope.value||'Проект',obj.value||'Объект',tag.value||'Метки'].join('  ·  ');
     reminder.textContent=sealed.checked?'В очередь попадёт пакет age без открытых меток. В поиске его содержимого не будет.':
       !info?.canSeal?'Получатель шифрования не задан. В очередь попадёт открытая копия.':
       source.value==='note'?'Пометка и метки будут доступны службе хранилища.':'В очередь попадёт копия файла с метками. Оригинал останется на месте.';
   };
   source.addEventListener('change',()=>{kind.value=source.value==='note'?'метка':'данные';label();});
   for(const i of [kind,scope,obj,tag,sealed,target,note])i.addEventListener('input',label);label();
   const send=btn('Передать',async()=>{
     send.disabled=true;
     let temp;
     try{
       const p={confirm:true,kind:kind.value,scope:scope.value.trim(),object:obj.value.trim(),tag:tag.value.trim(),sealed:sealed.checked};
       if(!sealed.checked){
         const invalid=[scope,obj,tag].find(f=>!(f===tag?/^[а-яёa-z0-9-]+(?:\+[а-яёa-z0-9-]+)*$/i:/^[а-яёa-z0-9-]+$/i).test(f.value.trim()));
         if(invalid){parcel.open=true;invalid.focus();throw Error('Проверьте поле «'+invalid.parentElement.firstChild.textContent+'». Для пробелов используйте дефис.');}
       }
       if(source.value==='note')p.note=note.value;
       else if(source.value==='upload'){
         if(!target.files.length)throw Error('Выберите файл.');
         temp=await upload(target.files[0],'private');p.file=temp.id;
       }else p.file=source.value;
       const receipt=await api('queue',p);
       if(token!==pane){notice('Передано в очередь · '+receipt.label);return;}
       const {main,side}=spread('Квитанция','receiptBook');
       sealView(main,('sealed' in receipt?receipt.sealed:sealed.checked)?'lock':'tray','pending');
       side.append(eyebrow('На этом устройстве'),storyTitle('В очереди'),node('p',receipt.label,'bookQuote'),
         node('small',stamp(receipt.received)+' · копия передана, обработка выполняется отдельно.'),
         row(act('check','Готово',close,'primary'),act('copy','Копировать имя',()=>copy(receipt.label))));
     }finally{send.disabled=false;if(temp)await api('erase',{id:temp.id});}
   },'primary');
   send.append(spanIcon('send'));body.append(row(act('left','Вернуться',close),send));
 }
 function option(key){
   const value=selectedText().trim();closeMenus();
   if(key==='follow'){
     const active=graphView?.model.nodes.find(x=>x.id===boardFocus);
     if(active?.activity)follow(active);else if(session)follow(session);
     else notice('Выберите запрос или правку на полотне.');
     return;
   }
   if(key==='link'||key==='target')return pickTarget(key);
   if(key==='file'||key==='query'){
     filesMode=key;$('.files').value='';$('.files').click();return;
   }
   if(key==='url'){
     show('Ссылка','narrow');
     const address=input('Адрес',/^https?:\/\//i.test(value)?value:'','url');
     const label=input('Название',address.value?'':value);
     help(changing?'В запись попадёт ссылка.':'Буду искать упоминания адреса в памяти. Сайт останется закрытым.');
     apply('Вставить',()=>{
       let url;
       try{url=new URL(address.value.trim());}catch{}
       if(!url||!['https:','http:'].includes(url.protocol)||url.username||url.password)throw Error('Нужен адрес HTTP или HTTPS без данных входа.');
       const target=url.href.replace(/\(/g,'%28').replace(/\)/g,'%29');
       insert('['+escapeLabel(label.value.trim()||url.hostname)+']('+target+')');
     });
     address.focus();return;
   }
   if(key==='all'){insert('[Вся память](atlas:all)');return;}
   if(key==='queue'){queue();return;}
   if(key==='scope'){
     show('Область памяти','narrow');
     const name=input('Проект, набор, объект или тип',value);
     help('Укажите точное имя из опубликованной карточки. Можно добавить несколько областей.');
     apply('Добавить',()=>{if(!name.value.trim())throw Error('Введите имя.');insert('['+escapeLabel(name.value.trim())+'](atlas:scope)')});
     name.focus();
   }
   if(key==='exact'){
     show('Условие совпадения','narrow');
     const find=input('Строка или регулярное выражение',value);
     const type=input('Режим','exact','text',{exact:'Точная подстрока',rx:'Регулярное выражение · ripgrep'});
     help('Учитывается регистр. При нескольких условиях возвращаются все совпавшие карточки.');
     apply('Добавить',()=>{if(!find.value)throw Error('Введите строку.');insert('['+escapeLabel(find.value)+']('+type.value+':match)')});
     find.focus();
   }
   if(key==='date'){
     show('Срез по времени','dateBook');
     const date=input('На дату',new Date().toISOString().slice(0,10),'date');
     const hour=input('Время UTC · по умолчанию конец дня','','time');hour.step='1';
     const from=input('Сравнить с датой · необязательно','','date');
     const since=input('Время сравнения UTC','','time');since.step='1';
     const meta=node('div',null,'formGrid');body.append(meta);
     for(const f of [date,hour,from,since])meta.append(f.parentElement);
     const stamp=(day,t)=>day+(t?'T'+t+'Z':'');
     help('Учитывается время поступления. Срок действия документа нужно проверять отдельно.');
     apply('Добавить',()=>{
       const a=stamp(from.value,since.value),b=stamp(date.value,hour.value);
       const when=x=>Date.parse(x.length===10?x+'T23:59:59.999Z':x);
       if(!date.value||!from.value&&since.value||from.value&&when(a)>when(b))throw Error('Проверьте даты и время.');
       insert((from.value?'['+a+'](atlas:from) ':'')+'['+b+'](atlas:date)');
     });
   }
   if(key==='web'){
     show('Поиск в интернете','narrow');
     const question=input('Только этот текст будет передан провайдеру',value,'textarea');
     const providers=Object.fromEntries((info?.web||['wikipedia']).map(k=>[k,providerNames[k]||k]));
     const provider=input('Поисковик',Object.keys(providers)[0],'text',providers);
     const note=help('');
     const desc=()=>note.textContent=provider.value==='brave'?'Если нельзя применить все разрешённые исключения у провайдера, отправка будет остановлена.':
       'Адреса из карты веб-поиска отсекаются локально. Страницы автоматически не открываются.';
     provider.addEventListener('change',desc);desc();
     apply('Добавить в Markdown',()=>{
       const t=question.value.trim();if(!t)throw Error('Укажите фрагмент для поиска.');
       insert('['+escapeLabel(t)+'](web:'+(provider.value==='brave'?'strict':provider.value)+')');
     });question.focus();
   }
   if(key==='engine'){
     show('Как собрать ответ','narrow');
     const semantics=input('Сопоставить по смыслу',settings.semantic,'checkbox');
     const ai=input('Дополнительно запустить локальную модель',settings.assistant,'checkbox');
     semantics.disabled=!info?.semantic;ai.disabled=!info?.assistant;
     help('Сначала появятся текстовые основания. Обработка на этом устройстве продолжится в фоне. Для точных условий используется только заданное совпадение.');
     apply('Применить',()=>{
       settings={semantic:semantics.checked,assistant:ai.checked};
       setStore('semantic',String(settings.semantic));setStore('assistant',String(settings.assistant));close();
     });
   }
 }
 for(const field of [searchText,changeText]){
 field.addEventListener('input',updateDraft);
 field.addEventListener('select',()=>selection=currentRange());
 field.addEventListener('keydown',e=>{
   if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&!e.isComposing){e.preventDefault();safe(()=>search());}
 });
 field.addEventListener('paste',e=>{
   const files=[...e.clipboardData.files];
   if(files.length){e.preventDefault();selection=currentRange();safe(()=>attach(files));}
 });
 }
 graph.addEventListener('wheel',e=>{
   if(blank||!data||graphView||!layer.hidden)return;
   e.preventDefault();
   safe(async()=>{
     await showGraph();
     graphView?.zoom(graphView.cy.zoom()*(e.deltaY<0?1.32:.81),{x:e.clientX,y:e.clientY});
   });
 },{passive:false});
 $('.files').addEventListener('change',e=>safe(()=>attach([...e.target.files],filesMode)));
 let dragging=0;
 surface.addEventListener('dragenter',e=>{
   if(!layer.hidden||!e.dataTransfer.types.includes('Files'))return;
   e.preventDefault();dragging++;$('.drop').hidden=false;
 });
 surface.addEventListener('dragover',e=>{if(e.dataTransfer.types.includes('Files'))e.preventDefault();});
 surface.addEventListener('dragleave',()=>{dragging=Math.max(0,dragging-1);if(!dragging)$('.drop').hidden=true;});
 surface.addEventListener('drop',e=>{
   e.preventDefault();dragging=0;$('.drop').hidden=true;
   if(layer.hidden){selection=currentRange();safe(()=>attach([...e.dataTransfer.files]));}
 });
 async function go(key){
   if(key!=='menu'&&key!=='memory')closeMenus();
   switch(key){
     case 'project':return chooseProject();
     case 'projectMap':if(graphView)return openActivity();return showGraph();
     case 'binding':
       if(changing){if(!editTarget)return pickTarget('link');editTarget=null;syncMode();return;}
       branch=null;syncMode();return;
     case 'shift':return shiftField();
     case 'history':return showHistory();
     case 'home':return navigate('');
     case 'search':return search();
     case 'menu':{
       const on=menu.hidden;
       syncMode();
       selection=currentRange();closeMenus();menu.hidden=!on;add.setAttribute('aria-expanded',String(on));
       if(on)menu.querySelector('button').focus({preventScroll:true});break;
     }
     case 'editor':selection=currentRange();return showEditor();
     case 'memory':{
       if(info?.memoryUrl){window.open(info.memoryUrl,'_blank','noopener,noreferrer');break;}
       const on=host.hidden;closeMenus();host.hidden=!on;memory.setAttribute('aria-expanded',String(on));break;
     }
     case 'library':return libraryView();
     case 'device':return deviceContext();
     case 'open':return selected?readCard(findCard(selected)):showDoc();
     case 'proof':if(selected){selected=picked=0;cardPreview=[];render();return;}return proof();
     case 'map':return showGraph();
     case 'unmap':return openActivity();
     case 'fit':graphView?.fit();break;
     case 'zoomReset':graphView?.zoom(1);break;
     case 'zoomIn':case 'zoomOut':if(graphView)graphView.zoom(graphView.cy.zoom()*(key==='zoomIn'?1.35:1/1.35));break;
     case 'stop':if(session&&!session.done){await api('stop',{id:session.id});action('stop').disabled=true;notice('Обработка остановится после текущего шага.');}break;
     case 'back':if(trail.length)return trail.pop()();break;
     case 'close':return close();
   }
 }
 view.addEventListener('pointerover',e=>{
   const b=e.target.closest('.object');
   if(b&&!b.contains(e.relatedTarget)&&!theta)followLines(510);
 });
 view.addEventListener('pointerout',e=>{
   const b=e.target.closest('.object');
   if(b&&!b.contains(e.relatedTarget)&&!theta)followLines(510);
 });
 view.addEventListener('click',e=>{
   const b=e.target.closest('button');
   if(e.target===layer){close();return;}
   if(b?.hasAttribute('data-mode')){hideTip();switchMode(Number(b.dataset.mode));return;}
   if(b?.hasAttribute('data-node')){closeMenus();const x=cardPreview[Number(b.dataset.node)-1];if(x?.card===selected)safe(()=>readCard(x));else previewCard(x);return;}
   if(b?.hasAttribute('data-add')){safe(()=>option(b.dataset.add));return;}
   if(b?.dataset.key){safe(()=>go(b.dataset.key));return;}
   if(!e.target.closest('.hostInfo,.panel'))closeMenus();
 });
 document.addEventListener('keydown',e=>{
   if(e.defaultPrevented||e.isComposing)return;
   if(e.altKey&&layer.hidden&&['ArrowRight','ArrowLeft'].includes(e.key)){e.preventDefault();shiftField(e.key==='ArrowRight');return;}
   if(e.key==='Escape'){
     if(!layer.hidden){if(trail.length)safe(trail.pop());else close();}
     else if(!menu.hidden||!host.hidden){closeMenus();text.focus();}
     else if(graphView&&!ins.hidden){boardFocus=null;ins.hidden=true;graphView.clear();}
     else if(graphView)openActivity();
     else if(selected){selected=picked=0;cardPreview=[];render();}
     return;
   }
   if(!layer.hidden&&e.key==='Tab'){
     const elements=[...layer.querySelectorAll('button:not(:disabled),input,select,textarea,a[href]')].filter(x=>x.getClientRects().length);
     const first=elements[0],last=elements.at(-1);
     if(e.shiftKey&&document.activeElement===first){last?.focus();e.preventDefault();}
     if(!e.shiftKey&&document.activeElement===last){first?.focus();e.preventDefault();}
     return;
   }
   if(e.target.closest('input,textarea,select,[contenteditable="true"]')||e.ctrlKey||e.altKey||e.metaKey)return;
   if(/^[123]$/.test(e.key)){switchMode(Number(e.key)-1);return;}
   if(layer.hidden&&e.key==='/'){e.preventDefault();text.focus();}
 });
 window.addEventListener('hashchange',()=>safe(()=>restore(location.hash.slice(1))));
 adapt();empty(true);
 const choice=modes.indexOf(stored('mode'));
 if(choice>0)selectMode(choice,false);
 safe(async()=>{
   info=await api('info');
   registry=info.projects;
   await adoptProject(registry.current);
   if(choice<0&&modes.includes(info.mode))selectMode(modes.indexOf(info.mode),false);
   settings={semantic:!!info.semantic&&stored('semantic')!=='false',assistant:!!info.assistant&&stored('assistant')!=='false'};
   await restore(location.hash.slice(1));
 });
})();
