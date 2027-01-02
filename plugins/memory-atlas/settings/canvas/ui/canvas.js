(()=>{
const root=document.getElementById('atlas');
const template=document.getElementById('atlas-window');
const view=root.querySelector(".sv");let id=0;
 view.dataset.nav='pointer';
 document.addEventListener('keydown',e=>{
   if(e.key==='Tab'||(e.key.startsWith('Arrow')&&!e.target.matches('input,textarea,[contenteditable=true]')))view.dataset.nav='keys';
 },true);
 document.addEventListener('pointerdown',()=>view.dataset.nav='pointer',true);
 view.append(template.content.cloneNode(true));
 const $=s=>view.querySelector(s),all=s=>Array.from(view.querySelectorAll(s));
 all('[data-icon]').forEach(el=>{el.outerHTML=icon(el.dataset.icon)});
 const surface=$('.surface'),result=$('.result'),searchText=$('.compose textarea'),changeText=$('.changeText'),compose=$('.compose'),open=$('.more'),layer=$('.overlay'),menu=$('.panel'),host=$('.hostInfo'),memory=$('.memory'),add=$('.add'),ask=$('.ask');
 let text=searchText;
 let project=null,registry=null,changing=false,branch=null,editTarget=null,links=[],boardPoll=0,boardReady=0,boardFocus=null,projectCards=0;
 let changeTags=null,writeAllowed=true;
 const ins=$('.inspector');
 const shadeExcerpt=el=>{
   el.style.setProperty('--first',el.scrollTop>1?0:1);
   el.style.setProperty('--last',el.scrollHeight-el.scrollTop>el.clientHeight+1?0:1);
 };
 const excerptSize=new ResizeObserver(items=>items.forEach(item=>shadeExcerpt(item.target)));
 const states=new Map();
 let theta=id===0,ink=id===1;
 let blank=false,prior=null,intersect=true,switchTimer=0;
 const selector=$('.modes'),buttons=all('.modes button'),header=$('.head'),paper=$('.paper');
 const stock=document.createElement('span');stock.className='stock';stock.setAttribute('aria-hidden','true');compose.prepend(stock);
 const tide=makeTide(surface);
 text.addEventListener('input',()=>compose.classList.toggle('writing',text.value.length>0));
 const options={width:64,power:85};
 const transient=[];
 let overview=null,sourceView=null;
 function dropOverview(){overview?.destroy();overview=null;}
 function mediaState(){
  const live=theta&&intersect&&!!view.clientWidth&&layer.hidden&&$('.atlasMap').hidden;
  overview?.display(intersect&&!!view.clientWidth&&layer.hidden&&$('.atlasMap').hidden&&!blank);
  sourceView?.display(intersect&&!!view.clientWidth&&layer.hidden&&$('.atlasMap').hidden&&!blank&&!overview);
  tide.show(live&&blank);
 }
 function placeholder(){
  const small=surface.clientWidth<415,slim=surface.clientWidth<370||small&&!$('.binding').hidden;
  searchText.placeholder=blank?['Что найти в памяти?','О чём спросить память?','Что вы ищете?'][id]:branch?(slim?'Уточнение…':'Что уточнить?'):slim?'Запрос…':small?'Спросить память…':'Новый запрос к памяти…';
  changeText.placeholder=small?(editTarget?(slim?'Изменить…':'Что изменить?'):slim?'Записать…':'Что запомнить?'):editTarget?'Что изменить в этой записи?':'Что запомнить или изменить?';
 }
 function selectMode(next,animate=true){
  if(!Number.isInteger(next)||!modes[next]||id===next)return;
  const draftScroll=text.scrollTop,reading=paper.scrollTop;
  const keepEdit=document.activeElement===text;
  const point=[text.selectionStart,text.selectionEnd,text.selectionDirection];
   const sheetMove=animate&&!reduce.matches&&!layer.hidden&&paper.classList.contains('spread');
   const sheet=sheetMove?body.querySelector('.folioSlide,.pageSample,.statusMark'):null;
   const sheetFrom=sheet?.getBoundingClientRect();
  clearTimeout(switchTimer);
  for(const a of transient.splice(0))a.cancel();
  surface.classList.add('switching');
  view.classList.replace(modes[id],modes[next]);id=next;theta=id===0;ink=id===1;
  selector.style.setProperty('--slide',id);
  buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===id)));
  compose.style.setProperty('--radius',[23,14,24][id]+'px');
  placeholder();
  mediaState();sourceView.schedule(animate);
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
   else if(!graphView&&!overview){
     play($('.answer'),[{opacity:.84,translate:(ink?'-9px':'9px')+' 3px'},{opacity:1,translate:'0 0'}],315);
     const visible=$('.sourceFlow').getBoundingClientRect();
     let delay=0;
     for(const el of all('.sourceEntry')){
       const r=el.getBoundingClientRect();
       if(el.hidden||r.bottom<visible.top||r.top>visible.bottom)continue;
       play(el.querySelector('.sourceLabel'),[{opacity:.82,translate:ink?'0 5px':'7px 0'},{opacity:1,translate:'0 0'}],320,delay);
       delay=Math.min(110,delay+18);
     }
   }
  }
  switchTimer=setTimeout(()=>{surface.classList.remove('switching');sourceView.schedule()},reduce.matches?0:355);
 }
 function closeMenus(){
   hideTip();
  host.hidden=true;menu.hidden=true;add.setAttribute('aria-expanded','false');memory.setAttribute('aria-expanded','false');
 }
 function modal(on){
  if(on){prior=document.activeElement;layer.hidden=false;layer.prepend(selector)}
  else{header.insertBefore(selector,$('.bridgeLaunch'));layer.hidden=true}
  for(const el of surface.children)if(el!==layer)el.inert=on;
  mediaState();if(!on){sourceView.schedule();ask.inert=blank;$('.results').inert=blank}
  if(on)$('[data-key="close"]').focus({preventScroll:true});else prior?.focus({preventScroll:true});
 }
 function adapt(){
  compose.style.setProperty('--width',options.width+'cqw');compose.style.setProperty('--radius',[23,14,24][id]+'px');
  surface.style.setProperty('--trace-power',String(options.power/100));
  sourceView.schedule();
 }
 function observe(){
  mediaState();
  if(!view.clientWidth)return;
  placeholder();sourceView.schedule();
 }
 new ResizeObserver(observe).observe(view);
 new ResizeObserver(observe).observe(result);
 new IntersectionObserver(items=>{intersect=items[0].isIntersecting;mediaState()}).observe(surface);
 const action=k=>$('[data-key="'+k+'"]'), body=$('.sheetBody');
 const reader=window.markdownit({html:false,linkify:false,typographer:false,breaks:false});
 reader.renderer.rules.image=(tokens,i,opts,env)=>{
   const t=tokens[i],name=reader.utils.escapeHtml(t.content||'Вложение');
   const local=env?.writer&&/^atlas:file\/([a-f0-9]{32})$/.exec(t.attrGet('src')||'');
   return local?'<span data-local-figure="'+local[1]+'">'+name+'</span>':name;
 };
 const compact=s=>String(s||'').replace(/\s+/g,' ').trim();
 const short=(s,max)=>s.length>max?s.slice(0,max-1).replace(/[\s,.:;]+$/,'')+'…':s;
 const shortName=x=>x?.title||'Материал';
 const caption=x=>x.kind==='web'?AtlasPrint.hostname(x.url):x.role==='possible'?'Для проверки':x.role==='related'?'Связь':x.edition?'Ред. '+x.edition+(x.when?' · '+x.when.slice(0,10):''):x.when?x.when.slice(0,10):!x.line?'':!x.through||x.line===x.through?'Строка '+x.line:'Строки '+x.line+'–'+x.through;
 const fmt=n=>new Intl.NumberFormat('ru-RU').format(n);
 const plural=(n,forms)=>forms[n%100>10&&n%100<15?2:n%10===1?0:n%10>1&&n%10<5?1:2];
 const stamp=s=>new Date(s).toLocaleString('ru-RU',{dateStyle:'medium',timeStyle:'short'});
 const escapeLabel=s=>String(s).replace(/[\\\[\]_*`~<&>]/g,'\\$&');
 const stored=k=>{try{return localStorage.getItem('atlas-'+k)}catch{return null}};
 const setStore=(k,v)=>{try{localStorage.setItem('atlas-'+k,v)}catch{}};
 const node=(name='',value,cls)=>{const x=document.createElement(name||'div');if(cls)x.className=cls;if(value!=null)x.textContent=value;return x;};
 const row=(...items)=>{const x=node('div',null,'row');x.append(...items);return x;};
 const btn=(name,fn,cls='')=>{const b=node('button',name,cls);b.type='button';b.addEventListener('click',()=>safe(fn));return b;};
 const navIcon=(b,k,label)=>{
   b.replaceChildren(spanIcon(k));b.setAttribute('aria-label',label);b.dataset.hint=label;b.classList.add('glyph');return b;
 };
 const act=(k,label,fn,cls='')=>navIcon(btn('',fn,cls),k,label);
 let tipTimer,overTip,tipShift=0;
 const tip=$('.tip');
 function hideTip(){clearTimeout(tipTimer);tip.hidden=true;overTip=null;}
 function showTip(b,delay){
   if(b===overTip)return;hideTip();
   if(!b||b.disabled)return;
   if(b.classList.contains('edition')&&(graphView?.nextZoom!=null||graphView?.branch||graphView?.settling||graphView?.placement))return;
   const label=b.dataset.hint||b.dataset.tooltip||(b.textContent.trim()?'':b.getAttribute('aria-label'));
   if(!label||b.classList.contains('caption')||b.classList.contains('pageSample')||b.classList.contains('shelfTile')&&b.querySelector('strong')?.scrollHeight<=b.querySelector('strong')?.clientHeight)return;
   overTip=b;
   tipTimer=setTimeout(()=>{
     if(!b.isConnected||!b.getClientRects().length)return;
     if(b.classList.contains('edition')&&!b.matches(':hover,:focus-visible'))return;
     const r=b.getBoundingClientRect();tip.textContent=label;tip.hidden=false;
     const x=clamp(r.left+r.width/2-tip.offsetWidth/2,9,innerWidth-tip.offsetWidth-9);
     const y=clamp(r.top>=tip.offsetHeight+12?r.top-tip.offsetHeight-9:r.bottom+9,8,Math.max(8,innerHeight-tip.offsetHeight-8));
     tip.style.transform='translate('+Math.round(x)+'px,'+Math.round(y)+'px)';
   },delay);
 }
 for(const b of all('button[title]')){b.dataset.hint=b.title;b.removeAttribute('title');}
 view.addEventListener('pointerover',e=>{
   if(e.pointerType!=='touch'&&performance.now()>tipShift)showTip(e.target.closest('button'),400);
 });
 view.addEventListener('pointermove',e=>{
   if(tipShift&&e.pointerType!=='touch'&&(e.movementX||e.movementY)){
     tipShift=0;showTip(e.target.closest('button'),400);
   }
 });
 view.addEventListener('pointerout',e=>{if(overTip&&!overTip.contains(e.relatedTarget))hideTip();});
 view.addEventListener('focusin',e=>{if(e.target.matches('button:focus-visible'))showTip(e.target,150)});
 for(const ev of ['focusout','pointerdown','keydown','wheel'])view.addEventListener(ev,hideTip,{capture:true,passive:true});
 const sourceTypes={note:'Заметка',receipt:'Версия',evidence:'Извлечение',collection:'Коллекция',guide:'Руководство',object:'Объект',procedure:'Навык',knowledge:'Знание'};
 const shortType=x=>x.kind==='web'?'Сайт':sourceTypes[x.kind]||'Карточка';
 const typeNames={file:'Файл',query:'Задание'};
 const mdNames={answer:'subAGENTS.md',summary:'Ответ модели',details:'Черновики по группам',trace:'Ход поиска',basis:'Основания по частям',
   input:'Текст после разбора',request:'Исходный Markdown',graph:'Граф JSON',parts:'Вопросы и фрагменты',web:'Ссылки JSON',matches:'Все совпадения',sources:'Покрытие'};
 const providerNames={chatgpt:'ChatGPT',news:'Google Новости',duckduckgo:'DuckDuckGo',wikipedia:'Википедия','google-search':'Google','yandex-search':'Яндекс',brave:'Brave · строгие исключения',bing:'Bing'};
 const statuses={consent:'Нужно подтверждение',review:'Проверить формат',sealed:'Закрытый пакет',ready:'Готово',interrupted:'Прервано',error:'Ошибка',stopped:'Остановлено',waiting:'Ожидает обработки',accepted:'Принято',protected:'Защищено',conflict:'Версия изменилась',invalid:'Ошибка формата',exists:'Уже существует',size:'Превышен размер',duplicate:'Повтор'};
 let session=null,data=null,info=null,poll=0,sequence=0,graphView=null,toastTimer=0,editor=null;
 let uploadCount=0,settings={semantic:true,assistant:true},pane=0;
 // При открытии ссылки на проект поле уже принимает ввод, пока загружается его история.
 let preparing=true,deferredBoard=null;
 let trail=[],snapshot=null,selection=[0,0],mapContent=null;
 const drafts=new Map(),locals=new Map();
 function bridgeState(b){
   const label=b?.state==='ready'?'Подключён один профиль · '+b.version:
      b?.state==='multiple_extensions'?'Несколько активных профилей':b?.state==='outdated'?'Требуется обновление':
      b?'Проверить подключение':'Инструкция по подключению';
   for(const el of [action('bridge'),action('bridgeHelp')]){
     el.dataset.state=b?.state||'unknown';
     el.dataset.hint='Браузерный мост · '+label;el.setAttribute('aria-label',el.dataset.hint);
   }
 }
 // Фиксируем осмысленные переходы один раз. Перерисовки, наведение и ввод остаются вне журнала.
 function record(view,id){
   if(!project)return;
   api('journal',{view,project:project.id,id}).catch(()=>{});
 }
 // В журнал уходит только вид сбоя. Стек, данные карточки и текст запроса остаются в браузере.
 let lastFault=-Infinity;
 function reportFault(){
   const now=performance.now();if(now-lastFault<3000||!project)return;
   lastFault=now;record('fault');
 }
 window.addEventListener('error',event=>{if(event instanceof ErrorEvent)reportFault();});
 window.addEventListener('unhandledrejection',event=>{if(event.reason?.name!=='AbortError')reportFault();});
 view.addEventListener('click',event=>{
   if(event.target.closest?.('a[href^="http://"],a[href^="https://"]'))record('browser',session?.id);
 });
 const controls=AtlasTools({show,body,close,api,insert,escapeLabel,icon,notice,providers:providerNames,bridgeState,record,
   returnSheet:()=>{if(trail.length)return trail.pop()();close();},
   scope:()=>project?.scope||'',settings:()=>settings,flags:()=>info||{},
   saveSettings:v=>{
     record('models');
     settings=v;setStore('semantic',String(v.semantic));setStore('assistant',String(v.assistant));
     if(v.gpt)setStore('model-choices',JSON.stringify(v.gpt));
     for(const k of ['engine','retrieval','vision','edits','webRoute'])setStore(k,v[k]);
     syncMode();
   },
   readSample:(x,back)=>readCard(x,back,null,'library',{sources:[x]})});
 const activity=AtlasActivity({view,compose,node,btn,act,spanIcon,api,notice,
   project:()=>project?.id,focus:()=>graphView?(graphView.model.nodes.find(x=>x.id===boardFocus)?.request||graphView.model.nodes.find(x=>x.id===boardFocus)?.activity):session?.id,
   select:id=>navigate(id),locate:s=>showInBoard(s.id),review:checkPacket,
   changed:events=>{
     if(graphView&&events.some(x=>x.structure||x.stage==='consent'||x.stage==='gpt'||x.stage==='gpt_wait'))boardSoon();
     if(session&&!session.done&&events.some(s=>s.id===session.id&&(s.done||s.revision!==session.revision||s.stage!==session.stage)))loadStatus?.();
   }});
 const resultsPane=$('.results');
 const providerLabel=g=>g?.choice?controls.modelName(g.choice):g?.provider?providerNames[g.provider]||g.provider:'';
 sourceView=AtlasResultView({
   host:resultsPane,view,node,act,btn,fmt,spanIcon,mode:()=>id,kind:shortType,caption,provider:providerLabel,
   read:readEntry,change:()=>render({preview:true})
 });
 function readEntry(item){
   if(item.web&&!item.href)return;
   if(item.web){record('browser',session.id);window.open(item.href,'_blank','noopener,noreferrer');return;}
   const p=item.part;
   return readCard(item.src,null,null,session.id,data,p?.line,p?.through);
 }
 function webSize(set){
   const {web:n,sites}=set;
   const total=fmt(n)+' '+plural(n,['ссылка','ссылки','ссылок']);
   return total+(sites?' с '+fmt(sites)+' '+plural(sites,['сайта','сайтов','сайтов']):'');
 }
 function webDescription(d){
   const set=AtlasResultData(d);
   if(set.summaries.length)return set.summaries.map(g=>g.summary).join('\n');
   if(set.web)return webSize(set);
   return set.warnings[0]||d?.lead||'Нет результатов';
 }
 function answerType(r){
   const d=r.result;
   if(d?.ai?.valid)return r.engine==='chatgpt'?controls.modelName(r.gpt?.engine):'Локальная модель';
   if(d?.webOnly)return d.web?.some(g=>g.summary)?'Сводка поиска':'Веб-поиск';
   return 'Выдержки';
 }
 let loadStatus=null,boardLoading=false,boardAgain=false,showing=0;
 let mapRequest=null,mapFrame=0,leavingAnswer=null;
 const mapWait=node('span',null,'mapWait');
 mapWait.setAttribute('role','status');mapWait.setAttribute('aria-label','Открываю карту проекта');
 mapWait.hidden=true;surface.append(mapWait);
 function finishOpening(){
   mapWait.hidden=true;
   cancelAnimationFrame(mapFrame);mapFrame=0;
   leavingAnswer?.cancel();leavingAnswer=null;
   $('.atlasMap').classList.remove('preparingMap');
 }
 function revealMap(owner,results){
   if(graphView!==owner)return;
   const map=$('.atlasMap');
   map.classList.remove('preparingMap');mapWait.hidden=true;mapFrame=0;
   if(reduce.matches||results.hidden||document.hidden){results.hidden=true;return;}
   // Предыдущий ответ остаётся на экране, пока не нарисован первый кадр графа.
   const timing={duration:195,easing:'cubic-bezier(.25,.66,.29,1)'};
   map.animate([{opacity:0},{opacity:1}],timing);
   const old=leavingAnswer=results.animate([{opacity:1},{opacity:0}],timing);
   old.onfinish=()=>{
     if(old!==leavingAnswer||owner!==graphView)return;
     results.hidden=true;leavingAnswer=null;
   };
 }
 function boardSoon(ms=95){
   if(!graphView)return;
   if(boardLoading){boardAgain=true;return;}
   clearTimeout(boardPoll);boardPoll=setTimeout(()=>safe(refreshBoard),ms);
 }
 function originNode(x){
   if(!x)return null;
   const kind=x.role==='answer'||x.root&&x.pass?'answer':x.role==='change'||x.type==='change'?'change':'query';
   const id=x.activity||x.request||x.id,root=x.root||id;
   const host=graphView?.model.nodes.find(n=>n.activity===root);
   const title=displayText(kind==='answer'?(host?.title||x.questionTitle||x.title):x.title);
   if(!/^[a-f0-9]{32}$/.test(id))return null;
   return {id,kind,pass:kind==='answer'?x.pass||1:null,title,root,source:kind==='answer'?'a'+id+'-answer':'a'+id};
 }
 function branchHere(){
   if(!graphView)return session?originNode({...session,role:session.revision?'answer':'query'}):null;
   const n=graphView.model.nodes.find(t=>t.id===boardFocus);
   if(!n)return null;
   if(n.activity||n.role==='answer')return originNode(n);
   if(!n.request)return null;
   const parent=graphView.model.nodes.find(t=>t.request===n.request&&t.role==='answer')||graphView.model.nodes.find(t=>t.activity===n.request);
   return originNode(parent);
 }
 const branchWhat=b=>b.kind==='answer'?'Ответ '+b.pass:b.kind==='change'?'Правка':'Вопрос';
 const branchLabel=b=>branchWhat(b)+' · '+b.title;
 const branchAction=b=>b.kind==='answer'?'Уточнить ответ '+b.pass:b.kind==='change'?'Спросить о правке':'Уточнить вопрос';
 const thread=node('div',null,'originLine'),jumpFrom=btn('',async()=>{
   const b=branch;if(!b)return;
   if(!graphView)await showGraph();
   if(!graphView||branch!==b)return;
   if(!graphView.cy.getElementById(b.source).length)await refreshBoard();
   if(graphView?.cy.getElementById(b.source).length)graphView.choose(b.source,true);
   else notice('Узел больше не виден в этом проекте.');
 },'originJump');
 const firstPart=node('strong'),lastPart=node('span'),unhook=act('close','Снять привязку',()=>{branch=null;syncMode();text.focus({preventScroll:true});},'originDrop');
 jumpFrom.append(spanIcon('branch'),firstPart,lastPart);
 thread.hidden=true;thread.append(jumpFrom,unhook);compose.append(thread);
 function bindSource(){
   const from=branchHere(),b=$('[data-add=follow]');
   b.hidden=changing||!from;
   if(from){
     b.querySelector('strong').textContent=branchAction(from);
     b.querySelector('small').textContent=from.title;
     b.setAttribute('aria-label',branchAction(from)+' · '+from.title);
   }
   thread.hidden=!branch;
   if(branch){
     firstPart.textContent=branchWhat(branch);lastPart.textContent=branch.title;
     jumpFrom.setAttribute('aria-label','На полотне · '+branchLabel(branch));jumpFrom.dataset.hint='К началу · '+branchLabel(branch);
     thread.dataset.kind=branch.kind;
   }
   graphView?.linkOrigin?.(branch?.source);
 }
 function savedAnswer(request,title){
   const parent=graphView?.model.nodes.find(n=>n.role==='answer'&&n.request===request);
   return originNode(parent||{id:request,role:'answer',pass:session?.id===request?session.pass:1,title:session?.id===request?session.title:title});
 }
 async function checkPacket(key){
   const ticket=show('Отправить в ChatGPT?','wide packetSheet');
   let data;
   try{data=await api('packet',{id:key});}
   catch(error){if(ticket===pane)close();activity.refresh();throw error;}
   if(ticket!==pane)return;
   renderApproval(data,async action=>{
     try{await api('packet',{id:key,digest:data.digest,action});}
     catch(error){activity.refresh();throw error;}
     if(ticket===pane)close();
     activity.refresh();
     if(graphView)boardSoon(80);
     if(session?.id===key)loadStatus?.();
   },async choice=>{
     const changed=await api('packet',{id:key,digest:data.digest,action:'choose',choice});
     Object.assign(data,changed);
   });
 }
 function renderApproval(data,complete,change){
   const top=node('div',null,'packetIntro'),details=node('pre',data.prompt,'packetPreview');
   const img=data.image;
   const desc=img?img.name+' · '+fmt(img.size)+' Б · весь файл':
     data.count+' '+plural(data.count,['фрагмент','фрагмента','фрагментов'])+(data.calls>1?' · '+data.calls+' '+plural(data.calls,['запрос','запроса','запросов'])+' к GPT':'')+(data.omitted?' · не вошло '+data.omitted:'');
   const series=data.batchSize>1;
   const step=series?'Проход '+data.batchPosition+' из '+data.batchSize+' · ':'';
   top.append(spanIcon('lock'),node('span',step+(data.purpose||'Сводка')+' · '+desc+' · без веб-поиска'));
   if(data.choice){
     const pick=controls.modelField(data.task||'engine',data.choice,change);
     pick.classList.add('packetModel');body.append(pick);
   }
   if(img){
     const pic=node('img',null,'approvalImage');pic.alt=img.name;pic.src='data:image/'+img.type+';base64,'+img.data;
     details.prepend(pic);
   }
   details.tabIndex=0;
   const decide=async action=>{
     if(ok.disabled)return;
     ok.disabled=no.disabled=true;
     try{await complete(action);}
     finally{ok.disabled=no.disabled=false;}
   };
   const ok=btn(data.calls>1?'Отправить все ('+data.calls+')':'Отправить в GPT',()=>decide('accept'),'packetGo');
   ok.append(spanIcon('forward'));
   const no=btn(series?'До конца серии без GPT':'Оставить на устройстве',()=>decide(series?'declineSeries':'decline'),'packetNo');
   const bar=node('div',null,'packetButtons');bar.append(no,ok);
   body.append(top,details);
   if(data.expires){
     const until=new Date(data.expires).toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit',second:'2-digit'});
     const scope=series?'Продолжу серию':'Продолжу';
     body.append(node('p',scope+' без отправки фрагментов, если до '+until+' не будет решения.','packetExpiry'));
   }
   body.append(bar);
 }
 function rerunWeb(g,setup=null){
   close();if(changing)shiftField(false);
   selection=currentRange();
   const book=info?.search?.book||{},route=book[g.provider],peer=Object.keys(book).find(k=>book[k].name===route?.name&&
     (setup==='tab'?book[k].tab:book[k].kind===(setup==='bridge'?'browser':'api')&&!book[k].tab));
   controls.web(g.query,{source:setup&&peer||g.provider,text:g.query,setup});
 }
 function retrySearch(box,g){
   const t=info?.search?.book?.[g.provider];
   if(g.error&&t?.kind==='browser'&&!t.tab&&Object.values(info.search.book).some(r=>r.name===t.name&&r.tab)&&!/(мост|профил)/iu.test(g.error))
     box.append(btn('С вкладкой',()=>rerunWeb(g,'tab'),'siteMore'));
   else if(g.error&&t?.plugin&&Object.values(info.search.book).some(r=>r.kind==='browser'&&r.plugin===t.plugin))
     box.append(btn('Подключить мост',()=>rerunWeb(g,'bridge'),'siteMore'));
   if(g.error&&t&&Object.values(info.search.book).some(r=>r.name===t.name&&r.kind==='api'&&r.service))
     box.append(btn('Настроить API',()=>rerunWeb(g,'api'),'siteMore'));
   box.append(btn('Сменить источник',()=>rerunWeb(g),'siteMore'));
 }
 function webRibbon(holder,d,request){
   const set=AtlasResultData(d);
   holder.replaceChildren();
   const head=node('div',null,'netProvider');
   head.append(node('span',[...new Set(set.groups.map(providerLabel))].join(' · ')),
     act('route','Веб-выдача и исключения',()=>detailsBook(null,d,request,'web')));
   holder.append(head);
   if(set.web){
     const list=node('div',null,'netResults');
     for(const entry of set.entries){
       if(!entry.web)continue;
       const row=node('div',null,'netRow');
       const label=node('span',entry.title);
       if(entry.target||entry.card){
         const pin=btn('',()=>showInBoard(request,entry.card,{url:entry.src.url||entry.src.name}),'netLocate');
         pin.dataset.hint='На графе · '+entry.title;pin.setAttribute('aria-label',pin.dataset.hint);
         pin.append(spanIcon('fit'),label);row.append(pin);
       }else row.append(label);
       if(entry.href){
         const link=node('a',null,'netOpen');
         link.href=entry.href;link.target='_blank';link.rel='noopener noreferrer';
         link.setAttribute('aria-label','Открыть сайт · '+entry.title);
         link.append(spanIcon('out'));row.append(link);
       }
       list.append(row);
     }
     holder.append(list);
   }
   for(const g of set.groups){
     if(g.error&&d.summary.documents)holder.append(node('p',g.error,'siteWarning'));
     if(!g.error&&g.rows.length&&!g.unrelated)continue;
     const items=node('div',null,'siteRows');retrySearch(items,g);holder.append(items);
   }
 }
 function trackOrigin(r){
   const from=$('.fromAnswer');from.hidden=!r.parent;from.replaceChildren();
   if(!r.parent)return;
   const b={kind:r.parentKind||'query',id:r.parent,pass:r.parentPass||1,title:r.parentTitle||'К началу ветки'};
   const link=btn('',()=>navigate((b.kind==='change'?'edit-':'')+b.id));
   link.append(spanIcon('branch'),node('span',branchLabel(b)));
   link.dataset.hint='Начало ветки · '+branchLabel(b);link.setAttribute('aria-label',link.dataset.hint);from.append(link);
 }
 function notice(message,time=4200){
   const el=$('.toast');clearTimeout(toastTimer);
   el.textContent=message;el.hidden=false;toastTimer=setTimeout(()=>el.hidden=true,time);
 }
 async function safe(f){try{return await f()}catch(e){notice(e.message||'Не удалось выполнить операцию.',6000);}}
 async function api(op,p={},signal){
   const response=await fetch('/api/'+op,{method:'POST',headers:{'Content-Type':'application/json','X-Atlas-Client':'1'},body:JSON.stringify(p),cache:'no-store',signal});
   let r;try{r=await response.json()}catch{throw Error('Клиент не вернул данные. Проверьте локальную службу.')}
   if(!response.ok||r.error&&op!=='preview')throw Error(r.error||'Запрос не выполнен.');
   return r;
 }
 AtlasPrint.firstPage=async token=>(await api('versions',{token,page:1})).image;
 let journalScreen=null;
 const journalState={};
 function finishJournal(){journalScreen?.dispose();journalScreen=null;}
 function show(title,size='',back=null){
   finishJournal();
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
   hideTip();tipShift=performance.now()+420;action(trail.length?'back':'close').focus({preventScroll:true});
   AtlasPrint.animate(body,[{opacity:.08,translate:ink?'10px 0':'0 9px'},{opacity:1,translate:'0 0'}],{duration:315});
   return pane;
 }
 function close(){
   finishJournal();
   if(layer.hidden)return;
   pane++;
   if(editor){text.value=editor.value;selection=[editor.selectionStart,editor.selectionEnd];text.setSelectionRange(...selection);updateDraft();}
   hideTip();tipShift=performance.now()+420;editor=null;modal(false);body.replaceChildren();trail=[];
   if(graphView)graphView.resize();
   if(deferredBoard)requestAnimationFrame(()=>{
     if(!layer.hidden||!deferredBoard)return;
     const owner=deferredBoard;deferredBoard=null;
     if(owner===project?.id&&!location.hash&&!session&&!graphView&&!mapRequest)safe(()=>showGraph());
   });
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
   if(preparing)return;
   drafts.set((project?.id||'')+'-'+(changing?'change':'search'),{value:text.value,a:text.selectionStart,b:text.selectionEnd});
 }
 function currentRange(){return [text.selectionStart,text.selectionEnd];}
 function selectedText(){return text.value.slice(selection[0],selection[1]);}
 function insert(s,range=selection){
   if(!s)return;close();closeMenus();
   const [a,b]=range;
   const before=a>0&&!/\s$/.test(text.value.slice(0,a))?' ':'';
   const after=b<text.value.length&&/\s/u.test(text.value[b])?'':' ';
   text.setRangeText(before+s+after,a,b,'end');
   selection=currentRange();updateDraft();text.focus({preventScroll:true});
 }
 let modeEffect=null,modeRevision=0;
 function switchMode(next){
   if(!Number.isInteger(next)||!modes[next])return;
   const revision=++modeRevision,prior=modeEffect;
   prior?.skipTransition();
   if(id===next)return;
   const reading=body.scrollTop;
   const change=()=>{
     if(revision!==modeRevision)return;
     record(modes[next]);selectMode(next);body.scrollTop=reading;setStore('mode',modes[next]);
     for(const b of body.querySelectorAll('.prefStyles [data-style]'))b.setAttribute('aria-pressed',String(Number(b.dataset.style)===id));
     if(graphView)updateGraphStyle();
   };
   if(prior||reduce.matches||!layer.hidden||blank||overview||graphView||!document.startViewTransition){
     change();return;
   }
   // В кадре перехода текст и фон должны принадлежать одному стилю.
   const html=document.documentElement,box=buttons[next].getBoundingClientRect();
   const x=box.left+box.width/2,y=box.top+box.height/2;
   html.style.setProperty('--atlas-point',x+'px '+y+'px');
   html.style.setProperty('--atlas-radius',Math.ceil(Math.hypot(Math.max(x,innerWidth-x),Math.max(y,innerHeight-y)))+'px');
   html.classList.add('atlasFlip');
   const effect=modeEffect=document.startViewTransition(change);
   effect.ready.catch(()=>{});
   const finish=()=>{
     if(modeEffect!==effect)return;
     modeEffect=null;html.classList.remove('atlasFlip');
     html.style.removeProperty('--atlas-point');html.style.removeProperty('--atlas-radius');
   };
   effect.finished.then(finish,finish);
 }
 function empty(on){
   blank=on;surface.classList.toggle('blank',on);$('.results').inert=on;ask.inert=on;
   placeholder();mediaState();
   if(!on)sourceView.schedule(true);
 }
 function displayText(value){
   return AtlasPrint.compact(value).replace(/!?\[([^\]\n]+)\]\((?:sha256:[a-f0-9]{64}|atlas:(?:file|query)\/[a-f0-9]+)\)/ig,'«$1»');
 }
 function storageURL(){
   const raw=stored('interface')||info?.memoryUrl;
   if(!raw)return null;
   try{const u=new URL(raw);return /^https?:$/.test(u.protocol)&&!u.username&&!u.password?u.href:null;}catch{return null;}
 }
 function urlSettings(back=null){
   return controls.storage(stored('interface'),info?.memoryUrl,v=>{
     setStore('interface',v);if(stored('interface')!==v)throw Error('Браузер не разрешил сохранение ссылки.');
     action('storage').hidden=!storageURL();
   },back);
 }
 const preferences=AtlasPreferences({body,view,root,controls,show,close,api,stored,setStore,action,record,notice,
   spanIcon,node,btn,act,row,fmt,stamp,plural,storageURL,urlSettings,flags:()=>info,choices:()=>settings,
   use:patch=>{
     for(const [key,value] of Object.entries(patch)){
       setStore(key,String(value));
       if(stored(key)!==String(value))throw Error('Браузер не разрешил сохранить настройку.');
     }
     Object.assign(settings,patch);syncMode();record('tuning');
   },
   current:()=>session&&data?{request:session.id,ctx:data}:null,
   projectInfo:()=>({project,registry}),mode:()=>id,style:switchMode,
   appearance:(width,power)=>{
     options.width=width;options.power=power;
     if(graphView)graphView.motion=!reduce.matches;
     adapt();mediaState();graphView?.resize();
   },
   docs:libraryView,editions:versionsView,history:showHistory,
   read:(x,b,id,ctx)=>readCard(x,b,null,id,ctx),doc:(key,b,id,ctx)=>showDoc(key,b,{request:id,context:ctx}),
   sources:(b,request,ctx)=>proof(b,{request,context:ctx})});
 function deviceContext(back=null){return preferences.open('state',back);}
 // Один вопрос, несколько ответов. Сам номер прохода не меняется при ветвлении.
 const followingPasses=new Map();
 function followSeries(scheduled){
   for(const p of scheduled||[])if(p.nextPass)followingPasses.set(p.id,p.nextPass);
 }
 function passArrow(){
   const series=session?.series||[],nav=$('.passNav');
   nav.replaceChildren();nav.hidden=series.length<2||!!sourceView.active;
   if(nav.hidden)return;
   const i=series.findIndex(x=>x.id===session.id);
   if(i<0){nav.hidden=true;return;}
   const l=act('left','Предыдущий ответ',()=>navigate(series[i-1].id)),r=act('forward','Следующий ответ',()=>navigate(series[i+1].id));
   l.disabled=i===0;r.disabled=i===series.length-1;
   const pos=btn((i+1)+' / '+series.length,()=>passBook(session.id),'passIndex');
   pos.dataset.hint='Все ответы';pos.setAttribute('aria-label','Ответ '+(i+1)+' из '+series.length);
   nav.append(l,pos,r);
 }
 function phrasing(r){
   const d=r?.result;
   if(d?.ai?.valid)return d.ai.text;
   if(d?.draft)return d.draft;
   if(d?.webOnly)return webDescription(d);
   if(d?.coverage?.mode==='интернет'&&d.coverage.links)return fmt(d.coverage.links)+' '+plural(d.coverage.links,['ссылка','ссылки','ссылок']);
   return d?.lead||r.note;
 }
 function draftLines(raw){
   return raw.replace(/^\s*(\[\d+\])\s*([^\n\[\]]{1,90}\.[a-z0-9]{1,12}\s+·\s+[^\n\[\]]{1,52}?)\s*(?:\n| — )([^\n]+)/gimu,(_,tag,where,line)=>line+' '+tag+'\n').trim();
 }
 function answerEvidence(d){
   return d.ai?.valid?d.ai.evidence:d.leadParts?.map(p=>({text:p.text,refs:[{
     card:p.card,line:p.line,through:p.through||p.line,label:p.place?.label||('строка '+p.line)
   }]}));
 }
 // Короткое последнее слово и первая сноска переносятся вместе.
 function citeAfter(holder,button){
   const last=holder.lastChild;
   const tail=last?.nodeType===Node.TEXT_NODE&&last.data.match(/(?:^|\s)(\S{1,18})$/u)?.[1];
   if(!tail){holder.append('\u202f',button);return;}
   const group=node('span',tail+'\u202f','citedWord');
   last.deleteData(last.length-tail.length,tail.length);
   group.append(button);holder.append(group);
 }
 function markedDraft(holder,r,back,limit=0,units=answerEvidence(r.result),peer=null){
   const d=r.result,body=draftLines(phrasing(r));
   if(units?.length){
     let room=limit||Infinity;
     for(const [j,line] of units.entries()){
       if(!line.text||room<1)continue;
       const text=limit?AtlasPrint.cut(line.text,room):line.text;
       if(j)holder.append('\n');
       const delta=peer!==null?changeRange(peer,text):null;
       if(delta){
         holder.append(delta.before);
         if(delta.now)holder.append(node('mark',delta.now));
         holder.append(delta.after);
       }else holder.append(text);
       room-=text.length;
       for(const ref of line.refs){
         const i=d.sources.findIndex(t=>t.card===ref.card);
         if(i<0)continue;
         const src=d.sources[i],same=d.leadParts?.filter(t=>t.card===src.card).length>1;
         const place=ref.label?.replace(/^Страница /iu,'с. ').replace(/^строка /iu,'стр. ');
         const mark=same&&place?(i+1)+' · '+place:String(i+1);
         const button=btn('['+mark+']',()=>readCard(src,back,null,r.id,d,ref.line,ref.through),'modelRef');
         button.dataset.cite=String(src.card);button.dataset.line=String(ref.line||src.line);
         button.dataset.hint=(src.title||src.name)+(ref.label?' · '+ref.label:'');
         button.setAttribute('aria-label','Источник · '+button.dataset.hint);
         citeAfter(holder,button);room-=mark.length+3;
       }
       if(limit&&room<31&&j<units.length-1){
         const more=btn('…',()=>passBook(r.id,back),'readRest');
         more.setAttribute('aria-label','Открыть ответ целиком');holder.append(more);break;
       }
     }
     return;
   }
   let from=0;
   const cap=limit?AtlasPrint.cut(body,limit):body;
   for(const m of cap.matchAll(/\[(\d+)\]/gu)){
     const card=+m[1],i=d.sources.findIndex(x=>x.card===card);
     if(i<0)continue;
     const src=d.sources[i],p=d.leadParts?.find(x=>x.card===card);
     const button=btn('['+(i+1)+']',()=>readCard(src,back,null,r.id,d,p?.line||src.line,p?.through||src.through),'modelRef');
     button.dataset.cite=String(card);button.dataset.hint=src.title+(p?.place?' · '+p.place.label:'');
     button.setAttribute('aria-label','Источник · '+button.dataset.hint);
     holder.append(cap.slice(from,m.index),button);
     from=m.index+m[0].length;
   }
   holder.append(cap.slice(from));
 }
 async function passBook(id,back=null,state={}){
   record('pass',id);
   const {main,side,ticket}=spread('Ответы на запрос','passBook',back);
   const active=()=>ticket===pane;
   const cache=new Map();
   const more=async id=>{
     if(cache.has(id))return cache.get(id);
     const r=await api('status',{id,series:true});
     if(r.done)cache.set(id,r);
     return r;
   };
   const entry=await more(id);if(!active())return;
   const list=node('div',null,'passList');
   list.setAttribute('aria-label','Все проходы');
   main.append(eyebrow('Запрос'),storyTitle(entry.title,132),list);
   let chosen=id,turn=0,current=entry,series=entry.series||[],pending=false;
   const route=()=>passBook(chosen,null,state);
   const remember=()=>{state.chosen=chosen;};
   function tags(r){
     const tag=r.pass===1?'Первый':r.usePrevious?'На основе '+(series.find(t=>t.id===r.previous)?.pass||'…'):'Независимый';
     return (r.stage==='ready'?tag:statuses[r.stage]||'В работе');
   }
   function paint(){
     const old=list.scrollTop;list.replaceChildren();
     for(const p of series){
       const b=btn('',()=>choose(p.id),'answerPick');b.dataset.id=p.id;
       b.setAttribute('aria-pressed',String(p.id===chosen));
       b.setAttribute('aria-label','Ответ '+p.pass+' · '+tags(p));
       b.classList.toggle('inFlight',!p.done);
       const dot=node('span',String(p.pass).padStart(2,'0'),'passDot');
       const note=node('span',tags(p),'passOrigin');
       const seed=node('small',p.engine==='chatgpt'&&(!p.done||p.generated)?controls.modelName(p.gpt?.engine):p.generated||!p.done&&p.model?'Seed '+p.seed:stamp(p.created),'passSeed');
       b.append(dot,note,seed,spanIcon(p.id===chosen?'forward':p.done?p.stage==='ready'?'check':'alert':'clock'));list.append(b);
     }
     list.scrollTop=old;
     const el=list.querySelector('[aria-pressed=true]');
     if(el&&(el.offsetTop<list.scrollTop||el.offsetTop+el.offsetHeight>list.clientHeight+list.scrollTop))list.scrollTop=Math.max(0,el.offsetTop-list.clientHeight/2);
   }
   const random=()=>{
     let seed;
     do seed=crypto.getRandomValues(new Uint32Array(1))[0];while(seed===4294967295||series.some(p=>p.seed===seed));
     return seed;
   };
   async function choose(key){
     if(pending)return;
     const token=++turn,old=chosen;chosen=key;remember();
     const r=await more(key);
     if(!active()||turn!==token)return;
     current=r;
     if(r.series.length>series.length)series=r.series;
     paint();
     side.replaceChildren();
     const activePass=series.find(t=>t.id===key);
     const prev=r.usePrevious&&r.previous||series.filter(t=>t.stage==='ready'&&t.id!==key).at(-1)?.id;
     const head=row(eyebrow('Ответ '+(r.pass||1)+(r.done&&r.stage==='ready'?' · '+answerType(r):'')));
     head.classList.add('passHeadline');
     const open=act('out','Открыть ответ',()=>navigate(key));
     if(prev&&r.stage==='ready')head.append(act('split','Сопоставить ответы',()=>comparePasses(r,series,prev,route)));
     head.append(act('network','Показать этот ответ на полотне',()=>showInBoard(key)),open);
     if(r.revision)head.append(act('branch','Уточнить ответ '+r.pass,()=>follow({...r,role:'answer'})));
     const copy=node('div',null,'passText');
      if(r.result&&(r.result.ai?.valid||r.result.leadParts?.length))markedDraft(copy,r,route);else copy.textContent=phrasing(r);
     side.append(head,copy);
     if(r.stage==='ready'){
       if(r.result.ai&&!r.result.ai.valid)side.append(node('small',r.result.notes.find(x=>/черновик/iu.test(x))||'Для следующего прохода использую только выдержки.','passAlert'));
       const eligible=r.result.summary.mode!=='каталог'&&!!r.result.summary.matched;
       const engine=eligible?(state.engine||settings.engine||(settings.assistant?'local':'extract')):'extract';
       const useModel=engine!=='extract';
       const opts=node('div',null,'passInputs');
       const fields=controls.make('mm passFields');
       const seed=controls.field('Seed','', 'text','passValue'),passes=controls.field('Проходы',String(state.passes||1),'number','passAmount');
       const dice=act('dice','Новый случайный seed',()=>{
         state.seed=random();seed.value=state.seed;controls.pulse(seed);controls.pulse(dice);
       });
       passes.min='1';passes.max='32';passes.step='1';seed.inputMode='numeric';seed.maxLength=14;
       seed.value=state.seed??random();seed.oninput=()=>state.seed=seed.value;
       const {seedName,amountName}=controls.inlineNumbers(seed,passes,dice);
       seedName.hidden=engine!=='local';
       const run=act('forward',useModel?'Запустить проход':'Повторно сверить строки',async()=>{
         if(pending)return;
         const n=Number(passes.value);
         if(!Number.isInteger(n)||n<1||n>32){passes.focus();throw Error('Задайте от 1 до 32 проходов.');}
         if(engine==='local'&&(!/^\d{1,10}$/u.test(seed.value)||Number(seed.value)>4294967294)){seed.focus();throw Error('Seed от 0 до 4294967294.');}
         pending=true;run.disabled=true;
         try{
           const ack=await api('ask',{engine,gpt:{engine:state.gptChoice||settings.gpt?.engine},passOf:key,project:r.project,assistant:useModel,usePrevious:state.usePrevious!==false,
             ...(engine==='local'?{seed:Number(seed.value)}:{}),passes:useModel?n:1});
           if(!active())return;
           activity.track(ack);followSeries(ack.scheduled);navigate(ack.id);
         }finally{pending=false;run.disabled=false;}
       },'primary runPass');
       controls.enter(seed,run);controls.enter(passes,run);
       passes.oninput=()=>state.passes=passes.value;amountName.hidden=!useModel;
       fields.append(seedName,amountName,run);
       const base=controls.toggle('Учесть ответ '+activePass.pass,'',state.usePrevious!==false,v=>state.usePrevious=v);
       const bar=controls.make('mm passToggles',base);
       if(eligible)opts.append(controls.engineOptions(engine,v=>{state.engine=v;return choose(key);}));
       if(engine==='chatgpt'){
         const model=controls.modelField('engine',state.gptChoice||settings.gpt?.engine,v=>state.gptChoice=v);
         opts.append(model);model.activate();
       }
       if(!useModel)bar.prepend(node('small','Сверка строк без генерации'));
       base.hidden=!useModel;
       opts.append(bar,fields);side.append(opts);
     }else if(!r.done){
       if(r.stage==='consent')side.append(btn('Проверить перед отправкой в GPT',()=>checkPacket(key),'packetGo'));
       side.append(row(act('stop','Остановить серию',async()=>{await api('stop',{id:key});notice('Серия остановится после текущего шага.');})));
     }
     turnPage(side,old!==key);
   }
   await choose(chosen);drift(main);
   if(!active())return;
   const refresh=async()=>{
     if(!active()||!series.some(p=>!p.done))return;
     try{
       const r=await api('status',{id,series:true,revision:entry.revision});if(!active())return;
       const signature=a=>a.map(p=>p.id+'|'+p.done+'|'+p.stage).join();
       if(signature(series)!==signature(r.series)){
         series=r.series;
         if(!current.done&&!pending)await choose(chosen);else paint();
       }
     }finally{if(active()&&series.some(p=>!p.done))setTimeout(()=>safe(refresh),1400);}
   };
   if(series.some(p=>!p.done))setTimeout(()=>safe(refresh),1150);
 }
 async function comparePasses(current,series,previous,back){
   record('compare',current.id);
   const {main,side,ticket}=spread('Сравнение ответов','passBook passCompare',back);
   const alternatives=series.filter(p=>p.id!==current.id&&p.stage==='ready');
   let pending=0;
   const picker=node('select',null,'passPicker');picker.setAttribute('aria-label','С чем сравнить');
   for(const p of alternatives)picker.add(new Option('Ответ '+p.pass,p.id));
   picker.value=previous;
   async function paint(){
     const turn=++pending,key=picker.value;
     const other=await api('status',{id:key});if(ticket!==pane||turn!==pending)return;
     const compared=()=>comparePasses(current,series,picker.value,null);
     const clean=t=>compact(t).replace(/\[\d+\]/g,'').trim();
     const lines=r=>{
       if(r.result?.ai?.valid){
          if(r.result.ai.evidence?.length)return r.result.ai.evidence.map(u=>u.text);
         const paragraphs=draftLines(phrasing(r)).split(/\n+/).map(s=>s.trim()).filter(Boolean);
         if(paragraphs.length>1)return paragraphs;
       }else if(r.result.leadParts?.length)return r.result.leadParts.map(p=>p.text);
       return [...new Intl.Segmenter('ru',{granularity:'sentence'}).segment(phrasing(r))].map(a=>a.segment.trim()).filter(Boolean);
     };
     function fill(r,peer,col,first){
       const label=row(first?picker:node('strong','Ответ '+(r.pass||1)),act('out','Открыть ответ '+(r.pass||1),()=>navigate(r.id)));
       label.classList.add('comparePassTitle');
       col.replaceChildren(eyebrow(answerType(r)+(r.result?.ai?.valid&&r.engine!=='chatgpt'?' · Seed '+r.seed:'')),label);
        const compareTo=lines(peer),known=new Set(compareTo.map(clean)),body=node('div',null,'passText');
        const left=answerEvidence(r.result),right=answerEvidence(peer.result);
        const overlaps=(a,b)=>a.card===b.card&&a.line<=b.through&&b.line<=a.through;
        for(const [index,line] of lines(r).entries()){
          const unit=left?.[index],part=node('span');
          if(unit){
            const same=right?.find(u=>u.refs.some(a=>unit.refs.some(b=>overlaps(a,b))));
            const other=known.has(clean(line))?null:same?.text||'';
            markedDraft(part,r,compared,0,[unit],other);
          }else if(r.result?.ai?.valid)markedDraft(part,{...r,result:{...r.result,ai:{text:line,valid:true}}},compared);
          else part.textContent=line;
          const block=node('p');block.append(part);body.append(block);
        }
        col.append(body);
        const set=new Set(left?.length?left.flatMap(u=>u.refs.map(f=>f.card)):r.result.sources.filter(x=>x.role==='hit').map(x=>x.card));
        const same=lines(r).map(clean).join(' ' )===compareTo.map(clean).join(' ');
        const foot=btn(same?'Формулировки совпадают':fmt(set.size)+' '+plural(set.size,['источник','источника','источников']),
         ()=>proof(compared,{request:r.id,context:r.result}),'comparisonProof');
       foot.prepend(spanIcon('layers'));col.append(foot);
       turnPage(body,!first);
     }
     fill(other,current,main,true);fill(current,other,side,false);
   }
   picker.onchange=()=>safe(paint);await paint();
 }
 async function matchedRows(id,ctx,back=null,state={}){
   const {main,side,ticket}=spread('Строки таблиц','passBook tableBook',back);
   const size=12,offset=state.offset||0,again=()=>matchedRows(id,ctx,null,state);
   const r=await api('source',{id,card:0,rows:true,limit:size,offset});if(pane!==ticket)return;
   const list=node('div',null,'passList matchedList');
   main.append(eyebrow(fmt(r.total)+' '+plural(r.total,['строка','строки','строк'])),storyTitle(r.items[0]?.question||'Выборка'),list);
   if(!r.items.length){side.append(node('p','Для этого ответа нет сохранённой таблицы.'));return;}
   const choose=i=>{
     state.index=i;
     for(const [j,b] of [...list.children].entries())b.setAttribute('aria-pressed',String(j===i));
     const a=r.items[i],src=ctx.sources.find(x=>x.card===a.card)||a,fields=node('dl',null,'matchCells');
     for(const c of a.columns){
       const value=node('dd',c.blank?'Не указано':c.display);
       fields.append(node('dt',c.name),value);
     }
     const action=row();
     if(a.ref&&a.place)action.append(act('cellGrid','Открыть '+a.place.address,()=>readers.byToken(a.ref,again,{...a.place,quote:a.excerpt}),'primary'));
     action.append(act('document','Показать строку в тексте',()=>readCard(src,again,null,id,ctx,a.line,a.through)),
       act('copy','Скопировать строку',()=>copy(a.columns.map(c=>c.value).join('\t'))));
     side.replaceChildren(eyebrow(a.place?.label||a.sheet||'Строка '+a.line),storyTitle(src.title||a.name,65),fields,action);
     if(a.question!==r.items[0].question)side.prepend(node('p',a.question));
     turnPage(side);
   };
   for(const [i,a] of r.items.entries()){
     const b=btn('',()=>choose(i),'answerPick');
     b.append(spanIcon('cellGrid'),node('span',a.place?.label||a.sheet+' · '+a.line),
       node('small',a.columns.filter(t=>/склад|артикул|площадка|код/iu.test(t.name)).map(c=>c.display).join(' · '),'passSeed'),spanIcon('forward'));
     list.append(b);
   }
   if(offset||r.next!=null){
     const pager=row(),go=i=>{state.index=0;state.offset=i;return again();};
     if(offset)pager.append(act('left','Предыдущие строки',()=>go(Math.max(0,offset-size))));
     pager.append(node('small',fmt(offset+1)+'–'+fmt(offset+r.items.length)+' / '+fmt(r.total)));
     if(r.next!=null)pager.append(act('forward','Следующие строки',()=>go(r.next)));
     main.append(pager);
   }
   choose(Math.min(state.index||0,r.items.length-1));drift(main);
 }
 function renderContent(prose,meta,strip,status,set,active){
   prose.replaceChildren();meta.replaceChildren();strip.replaceChildren();
   strip.hidden=meta.hidden=true;
   const tag=(s,cls='')=>{if(s){meta.append(node('span',s,cls));meta.hidden=false;}};
   if(active){
     const {web,group,row,href,excerpt,src}=active;
     if(web){
       if(excerpt)prose.textContent=excerpt;
       const address=href||'Адрес недоступен';
       const path=node(href?'a':'span',address,'entryUrl');
       if(href){path.href=href;path.rel='noopener noreferrer';path.target='_blank';}
       meta.hidden=false;meta.append(path);
       tag([providerLabel(group),group?.query].filter(Boolean).join(' · '));
       if(typeof row?.opened==='boolean')tag(row.opened?'Открыто во время поиска':'Открытие страницы не подтверждено');
       if(row?.revisit)tag('Повторное посещение');
     }else{
       prose.textContent=displayText(excerpt||src.name);
       tag([active.part?.place?.label||caption(src),src.via].filter(Boolean).join(' · '));
       for(const v of active.via)tag((v.step.role==='part'?'Часть ':'Раздел ')+v.step.number+' · '+v.step.title);
     }
   }else if(!data){
     if(status.stage==='consent')prose.append(btn('Проверить отправку',()=>checkPacket(status.id)));
     else if(status.note)prose.textContent=status.note;
     if(status.done&&status.stage!=='ready')strip.append(btn('Повторить',()=>loadRequest(status.id),'siteMore'));
   }else{
     const generated=data.ai?.valid;
     if(generated||data.leadParts?.length)markedDraft(prose,{...status,result:data},null);
     else if(!set.only&&data.lead){
       prose.textContent=displayText(data.lead);
       const norm=x=>AtlasPrint.excerpt(x).toLocaleLowerCase('ru');
       const lead=norm(data.lead);
       const match=lead&&set.entries.find(x=>!x.web&&x.src.role==='hit'&&norm(x.src.excerpt).includes(lead));
       if(match){
         const cite=btn('['+match.num+']',()=>readEntry(match),'modelRef');
         cite.dataset.cite=String(match.card);cite.dataset.hint=match.title;
         cite.setAttribute('aria-label','Источник · '+match.title);citeAfter(prose,cite);
       }
     }
     if(set.summaries.length&&!generated){
       for(const g of set.summaries){
         const paragraph=node('p',g.summary,'webFinding');
         if(!set.only||set.groups.length>1)paragraph.prepend(node('strong',providerLabel(g)+' · '+g.query));
         prose.append(paragraph);
       }
     }
     if(set.web){
       const size=webSize(set);
       if(set.plain)prose.textContent=size;
       else tag(size);
     }
     if(data.sourceCount>data.sources.length)tag('В списке '+fmt(data.sources.length)+' из '+fmt(data.sourceCount));
     if(data.graphIssue)tag(data.graphIssue,'issue');
     if(set.local&&set.local>data.summary.documents){
       const related=set.entries.filter(i=>!i.web&&i.src.role==='related').length;
       if(related)tag('По связям · '+fmt(related));
     }
     if(!set.entries.length&&!prose.textContent)prose.textContent=set.warnings[0]||data.lead||status.note;
     if(data.gaps)tag('Без ответа · '+fmt(data.gaps),'issue');
     const excluded=set.groups.reduce((a,g)=>a+(Number(g.excluded)||0),0);
     if(excluded)tag('Исключено · '+fmt(excluded));
     for(const note of new Set([...set.warnings,...(data.notes||[])])){
       if(note&&note!==prose.textContent)tag(note,'issue');
     }
     for(const g of set.groups){
       if(!g.error&&g.rows?.length&&!g.unrelated)continue;
       const retry=node('div',null,'siteRows');
       if(set.groups.length>1)retry.append(node('span',providerLabel(g)));
       retrySearch(retry,g);strip.append(retry);
     }
     if(!set.entries.length&&!set.groups.length)strip.append(act('pencil','Вернуть запрос в поле',()=>loadRequest(status.id)));
     if(status.stage==='consent')strip.append(btn('Проверить отправку',()=>checkPacket(status.id),'siteMore'));
   }
   strip.hidden=!strip.childElementCount;prose.hidden=!prose.textContent;
 }
 let savedReading=null;
 function render({refresh=false,preview=false}={}){
   const status=session;
   if(!status||blank)return;
   const busy=!status.done,ok=status.stage==='ready',error=status.done&&!ok;
   const answer=$('.answer'),reading=answer.querySelector('.answerReading'),scroll=reading.scrollTop;
   $('.question').textContent=status.title;
   if(data?.summary?.mode==='каталог'&&ok){
     if(overview?.request!==status.id||overview.version!==status.revision){
       dropOverview();sourceView.update(null,status.id);
       for(const el of answer.querySelectorAll('h2,.prose,.rubricText,.answerMeta,.webRibbon,.passNav')){
         el.replaceChildren();delete el.dataset.content;delete el.snapshot;
       }
       const snapshot=data,request=status.id;
       overview=AtlasOverview({host:$('.results'),data:snapshot,request:status,node,act,btn,spanIcon,plural,fmt,record,notice,mode:()=>id,
         readGraph:async()=>JSON.parse((await material('graph',true,request)).text),
         read:x=>readCard(x,null,null,request,snapshot),locate:x=>showInBoard(request,x.card),
         board:()=>showGraph(request),doc:()=>showDoc('answer',null,{request,context:snapshot})});
     }
     mediaState();return;
   }
   if(overview){dropOverview();mediaState();}
   const set=sourceView.update(data,status.id),active=sourceView.active;
   const title=active?.title||(busy&&!data?(status.stage==='consent'?'Нужно подтверждение':status.root?'Готовлю ответ '+status.pass:status.webOnly?'Ищу в интернете':'Изучаю память'):
     error&&!data?(status.stage==='stopped'?'Серия остановлена':'Запрос прерван'):
     (set.only&&set.groups.length===1?set.groups[0].query:null)||status.title||'Результаты');
   const providers=[...new Set((set.summaries.length?set.summaries:set.groups).map(providerLabel).filter(Boolean))].join(' · ');
   const count=data?.summary?.documents??set.local;
   let rubric=active?'№ '+active.num+' · '+(active.web?active.host||'Веб-источник':shortType(active.src)):
     !data?'':data.ai?.valid?answerType({...status,result:data})+' · черновик':
     set.only?(set.summaries.length?'Сводка · ':'')+(providers||'Веб-поиск'):
     [project.title,count?fmt(count)+' '+plural(count,['документ','документа','документов']):'Поиск в памяти',set.web?'Интернет':''].filter(Boolean).join(' · ');
   if(!active&&data&&status.stage==='consent')rubric='Предварительные результаты · нужно подтверждение';
   else if(!active&&data&&status.stage==='stopped')rubric='Серия остановлена';
   $('.rubric').hidden=!rubric;$('.rubricText').textContent=rubric;
   passArrow();
   const heading=answer.querySelector('h2');
   if(heading.dataset.content!==title){
     AtlasPrint.headline(heading,AtlasPrint.cut(title,180));
     heading.dataset.content=title;heading.title=title;
   }
   answer.classList.toggle('readingSource',!!active);
   const prose=$('.prose');
   const sign=[status.id,status.stage,status.revision,active?.num].join(':');
   if(!refresh||prose.dataset.render!==sign||prose.snapshot!==data){
     prose.snapshot=data;prose.dataset.render=sign;
     renderContent(prose,$('.answerMeta'),answer.querySelector('.webRibbon'),status,set,active);
   }
   if(!refresh&&active&&preview&&!savedReading)savedReading={id:status.id,scroll};
   reading.scrollTop=refresh?scroll:preview&&!active&&savedReading?.id===status.id?savedReading.scroll:0;
   if(!active||savedReading?.id!==status.id)savedReading=null;
   if(active){
     navIcon(open,active.web?'out':'document',active.web?'Открыть сайт':'Читать источник');
     navIcon(action('proof'),'left','К результатам');
   }else{
     navIcon(open,'document','Открыть subAGENTS.md');
     open.append(node('span','subAGENTS.md','documentName'),spanIcon('out'));
     navIcon(action('proof'),set.only?'route':'layers',set.only?'Веб-выдача и исключения':'Материалы запроса');
   }
   open.hidden=active?active.web?!active.href:active.card==null:!data?.files?.includes('answer');
   action('copyUrl').hidden=!active?.href;
   action('proof').hidden=!data;
   const mapButton=$('.actions [data-key="map"]');
   mapButton.hidden=!data?.graphCount||!!active&&!active.card&&!active.target;
   navIcon(mapButton,'network',active?'Показать источник на полотне':'Показать результат на полотне');
   action('how').hidden=!!active||!data;
   action('passes').hidden=!!active||!ok||!data||set.only&&!set.web;
   action('passes').dataset.hint=session?.series?.length>1?'Все проходы · Ещё ответ':set.plain?'Подготовить ответ по результатам':'Ещё ответ';
   action('passes').setAttribute('aria-label',action('passes').dataset.hint);
   action('rows').hidden=!!active||!data?.summary?.tableRows;
   if(!refresh&&!graphView&&!reduce.matches){
     AtlasPrint.animate(answer,[{opacity:.56,translate:preview?'0 4px':'0 8px'},{opacity:1,translate:'0 0'}],{duration:preview?175:300});
   }
   sourceView.schedule(!preview&&!refresh);
 }
 function spanIcon(k){const span=node('span');span.innerHTML=icon(k);return span.firstChild;}
 function navigate(hash){
   if(location.hash!=='#'+hash)history.pushState(null,'',location.pathname+(hash?'#'+hash:''));
   safe(()=>restore(hash));
 }
 function draft(){
   if(preparing)return;
   const d=drafts.get((project?.id||'')+'-'+(changing?'change':'search'));
   text.value=d?.value||'';text.setSelectionRange(d?.a||0,d?.b||0);selection=currentRange();
   compose.classList.toggle('writing',!!text.value);
 }
 // Статус большого ответа приходит раньше его графа. Обновлять можно
 // только открытый запрос с той же редакцией результата.
 async function completeLinks(snapshot,key,revision){
   let enriched;
   try{
     const graph=JSON.parse((await material('graph',true,key)).text);
     if(!Array.isArray(graph?.nodes)||!Array.isArray(graph.edges))throw Error('graph');
     enriched=AtlasResultSnapshot(snapshot,graph);
   }catch{
     enriched={...snapshot,graphIssue:'Не удалось загрузить связи этого ответа.'};
   }
   if(revision!==sequence||session?.id!==key||snapshot!==data)return;
   data=enriched;render({refresh:true});
 }
 async function restore(key){
   deferredBoard=null;
   const current=++sequence;
   clearTimeout(poll);loadStatus=null;activity.hide();dropOverview();close();closeMenus();unmap();
   updateDraft();
   data=null;ins.hidden=true;
   $('.fromAnswer').hidden=true;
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
   let awaiting=false,again=false;
   async function load(){
     if(current!==sequence)return;
     if(awaiting){again=true;return;}
     awaiting=true;clearTimeout(poll);
     try{
       const r=await api('status',{id:key,series:true,revision:data?session?.revision:-1});
       if(current!==sequence)return;
       const first=!session,had=!!data,prior=session;
       const draw=first||!!r.result||r.series?.length!==prior?.series?.length||r.stage!==prior?.stage&&(r.stage==='consent'||prior?.stage==='consent')||r.done!==prior?.done;
       if(r.result)data=AtlasResultSnapshot(r.result);
       delete r.result;
       session=r;
       if(first){
         const other=project?.id!==(r.project||'personal');
         await adoptProject(r.project||'personal');
         if(current!==sequence)return;
         if(other)draft();
         record('answer',r.id);
         if(blank)empty(false);
         document.title=short(r.title,65)+' · Атлас';trackOrigin(r);activity.acknowledge(key);
       }
       activity.track(r);
       if(draw){
         render({refresh:!first,had});
         if(r.done&&r.stage==='ready'&&data&&!data.graph&&data.graphCount&&data.files?.includes('graph')&&data.summary?.mode!=='каталог'){
           safe(()=>completeLinks(data,key,current));
         }
         if(graphView&&prior?.revision!==r.revision)boardSoon();
       }
       if(!r.done)poll=setTimeout(load,2200);
       if(r.done&&r.stage!=='ready')notice(r.note);
       if(r.done&&followingPasses.has(key)){
         const next=followingPasses.get(key);followingPasses.delete(key);
         if(r.stage==='ready'&&r.nextPass===next&&current===sequence&&!graphView&&layer.hidden&&!text.value.trim())navigate(next);
       }
     }catch(e){
       if(current!==sequence)return;
       if(!session)empty(true);
       notice(e.message);
       if(session&&!session.done)poll=setTimeout(load,3500);
     }finally{
       awaiting=false;
       if(again&&current===sequence){again=false;clearTimeout(poll);poll=setTimeout(load,55);}
     }
   }
   loadStatus=load;
   await load();
 }
 const writing=AtlasWriting({node,act,show,body,controls,active:()=>pane,back:()=>go('back'),close,api,notice,reader,
   locals,upload,discard,copy,fmt,escapeLabel,profile:()=>({id:project?.id,title:project?.title,scope:project?.scope,
     changing,value:text.value,ttl:info?.retention||24})});
 async function discard(id,clean=false){
   await api('erase',{id,project:project?.id});locals.delete(id);
   if(!clean)return;
   const pattern=new RegExp('!?\\[(?:\\\\.|[^\\]])*\\]\\(atlas:(?:file|query)/'+id+'\\)','g');
   for(const d of drafts.values())d.value=d.value.replace(pattern,'');
   for(const f of [searchText,changeText])f.value=f.value.replace(pattern,'');
   updateDraft();
 }
 async function upload(file,role='file',progress=null){
   if(!file.size)throw Error('Пустой файл.');
   const owner=project?.id;
   const f=await api('begin',{project:owner,name:file.name});
   let pos=0,part;
   try{
     while(pos<file.size){
       progress?.(pos,file.size);
       const chunk=new Uint8Array(await file.slice(pos,pos+768*1024).arrayBuffer());
       let binary='';
       for(let i=0;i<chunk.length;i+=16384)binary+=String.fromCharCode(...chunk.subarray(i,i+16384));
       part=await api('upload',{project:owner,id:f.id,offset:pos,base64:btoa(binary),final:pos+chunk.length===file.size});
       if(part.offset!==pos+chunk.length)throw Error('Проверьте длину переданной части.');
       pos=part.offset;
     }
     if(!part.complete)throw Error('Передача не завершена.');
     progress?.(pos,file.size);
     if(role!=='private'){
       locals.set(f.id,{...part,role,owner,blob:file.size<=24*1048576&&file.type.startsWith('image/')?file:undefined});
       for(const x of [...locals.values()].filter(x=>x.blob).slice(0,-16))delete x.blob;
     }
     return part;
   }catch(e){await discard(f.id).catch(()=>{});throw e;}
 }
 async function attach(files,role='file'){
   if(!files.length)return;
   const owner=project.id,field=text,wasChanging=changing,value=field.value,point=currentRange(),added=[];
   uploadCount++;action('search').disabled=true;
   try{
     for(const file of files){
       if(project.id!==owner)throw Error('Проект сменился. Добавьте файлы заново.');
       const f=await upload(file,role);added.push(f);
     }
     if(owner!==project.id||wasChanging!==changing||text!==field||!layer.hidden||value!==field.value){
       notice('Файлы доступны в выборе вложений исходного проекта.');return;
     }
     insert(added.map(f=>writing.link(f,role)).join('\n'),point);
     notice('Добавлено к запросу · '+files.length,2100);
   }catch(e){
     for(const f of added)await discard(f.id).catch(()=>{});
     throw e;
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
     const key=href.slice(4)==='selection'?info.defaultProvider:href.slice(4);
     const id=key==='strict'?'brave':key,route=info.search?.book?.[id];
     links.push({id,strict:route?.kind==='strict',provider:providerNames[id]||'Поисковик',label,tab:!!route?.tab,gpt:id==='chatgpt',service:route?.service});
   }
   return links;
 }
 async function search(external=false){
   if(preparing){
     const value=text.value;await initialized;
     if(text.value!==value)return;
   }
   if(changing)return reviewChange();
   if(!project)return notice('Загружаю список проектов.');
   const markdown=text.value.trim();
   if(!markdown){text.focus();notice('Добавьте вопрос, файл или область.');return;}
   if(uploadCount)return;
   const urls=externalLinks(markdown);
   if(urls.length&&!external){
     const sourceProject=project.id;
     const model=urls.some(x=>x.gpt)?await controls.ensureGPT('webRoute',settings.gpt?.webRoute):null;
     for(const item of urls)if(item.strict){
       item.filter=await api('websetup',{action:'filter',provider:item.id,text:item.label.trim()});
     }
     if(markdown!==text.value.trim()||sourceProject!==project?.id||changing)return;
     return controls.consent(urls,confirmed=>{
       if(markdown!==text.value.trim()||sourceProject!==project?.id||changing)return notice('Запрос изменился. Ещё раз проверьте текст.');
       return search({model:confirmed,browserTab:urls.some(x=>x.tab),exclusions:urls.filter(x=>x.filter).map(x=>x.filter.digest)});
     },model);
   }
   if(action('search').disabled)return;
   const owner=project.id,nodeField=text,previousBranch=branch,original=text.value;
   const ownerKey=owner+'-search',preferences={...settings},viewTicket=sequence;
   const params={markdown,external:!!external,project:owner,...preferences};
   if(external?.browserTab)params.browserTab=true;
   if(external?.exclusions?.length)params.exclusions=external.exclusions;
   if(external?.model)params.gpt={...preferences.gpt,webRoute:external.model};
   const direct=!activity.busy&&!graphView&&(!session||session.done);
   if(branch){params.parent=branch.id;params.parentKind=branch.kind;}
   const rollBack=()=>{
     if(owner!==project?.id||changing)return false;
     if(nodeField.value){
       selection=currentRange();insert(original);return true;
     }
     nodeField.value=original;branch=previousBranch||branch;settings=preferences;
     updateDraft();syncMode();nodeField.focus({preventScroll:true});return true;
   };
   const handoff=activity.start(owner,short(displayText(markdown.slice(0,165)).split('\n')[0],95),rollBack);
   nodeField.value='';branch=null;selection=[0,0];
   delete settings.passes;delete settings.seed;delete settings.usePrevious;
   updateDraft();syncMode();nodeField.focus({preventScroll:true});
   let accepted;
   try{
     if(new Blob([markdown]).size>3500000){
       const f=await upload(new File([markdown],'Запрос.md'),'private',(i,n)=>handoff.update('Передаю текст · '+Math.floor(i/n*100)+'%'));
       params.input=f.id;params.markdown='';
     }
     accepted=await api('ask',params);
   }catch(e){
     const recover=!drafts.get(ownerKey)?.value&&owner===project?.id&&!nodeField.value&&!changing&&layer.hidden;
     handoff.fail(recover&&rollBack());
     throw e;
   }
   handoff.accept(accepted);
   if(accepted.scheduled?.length>1)followSeries(accepted.scheduled);
   if(owner!==project?.id)return;
   if(graphView){boardSoon(15);return;}
   if(direct&&layer.hidden&&!changing&&sequence===viewTicket){
     navigate(accepted.id);
   }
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
   record('export');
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
     const found=card!=null?g.model.nodes.find(n=>n.positions?.[request]?.card===card||n.card===card&&n.request===request):
       anchor?.url&&g.model.nodes.find(n=>n.url===anchor.url&&(n.request===request||n.uses?.includes(request)));
     const answer='a'+request+'-answer';
     if(!found&&(card!=null||anchor?.url))notice('В этом снимке графа нет узла источника. Открыт результат запроса.');
     g.choose(found?.id||(g.cy.getElementById(answer).length?answer:'a'+request),true,found?{...found.positions?.[request],...anchor,request,card:card??found.card}:null);
   });
 }
 function linkToQuery(x,line,request){
   close();
   if(changing)shiftField(false);
   if(request&&request!=='library')branch=savedAnswer(request,x.title||x.name);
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
 const keyLabel={sheets:'Страницы',report:'Паспорт',text:'Извлечение',snapshot:'Запись',roles:'Памятка',structure:'Структура'};
 const shortDate=s=>new Date(s).toLocaleString('ru-RU',{dateStyle:'short',timeStyle:'medium',timeZone:'UTC'})+' UTC';
 const editionMark=x=>x.git?x.git.slice(0,8):x.tag.includes('+')?x.tag.split('+').at(-1).slice(-16):x.token.slice(-8);
 const editionLabel=x=>editionMark(x)+'   ·   '+shortDate(x.received);
 const editionName=x=>x.title||x.object.replaceAll('-',' ')+(x.ext&&x.ext!=='atlas'?'.'+x.ext:'');
 const readers=AtlasReaders({api,active:()=>pane,spread,title:storyTitle,eyebrow,paper,node,btn,act,icon:spanIcon,row,turn:turnPage,short,
   stamp:shortDate,fmt,copy,download,meta:versionMeta,history:versionsView,compare:editionDiff,body:editionBody,name:editionName,
   catalogue,link:linkNote,notice,safe,reuse:reuseSlide});
 const editionDefault=x=>readers.can(x)?'view':['structure','snapshot','text','report'].find(k=>x.keys.includes(k));
 function reuseSlide(x,part,page,back){
   if(!part)return;
   const {main,side}=spread('Применить в проекте','historyBook reuseBook',back);
   const fields=node('div',null,'changePlaces');
   const title=part.title||part.id,dest=project.title;
   const path=editionName(x)+' · слайд '+page+' · '+part.id+' · '+title;
   const f=node('textarea');f.rows=3;f.value=part.text||'';f.placeholder='Содержание для проекта';
   f.setAttribute('aria-label','Значение в копии');
   main.append(eyebrow(x.scope+'   /   '+markScope(x)),storyTitle(title),node('p',path,'bookQuote'),f);
   const draft=()=>{
     const m=part.meta||{};
     const size=part.box?'Положение и размер в EMU, x / y / ширина / высота — '+part.box.join(' / ')+'.':'Уточните положение в макете слайда.';
     const design=[m['Гарнитура'],m['Размер']?Number(m['Размер'])/100+' пт':'',m['Цвет']?'цвет #'+m['Цвет']:'',
       m['Фон']?'заливка #'+m['Фон']:'',m['Поворот']?'наклон '+Number(m['Поворот'])/60000+'°':'',m['Форма']].filter(Boolean).join(' · ');
     const keep=m['Описание']||(
       part.kind==='pic'?'Используйте замену изображения с сохранением пропорций. Сверьте рамку кадрирования и альфа-канал.':
       part.text?'Сохраните разбиение на текстовые фрагменты и стили. Сверьте переносы, базовую линию и границы блока.':
       'Сверьте заливку, порядок наложения и место привязки. Изменяйте фигуру в копии без растрирования.');
     return ['# Перенос в проект «'+dest+'»','','Материал «'+editionName(x)+'»   ·   '+x.token,
       'SHA-256 '+x.sha,'','1. Создайте копию презентации. Сохраните исходные размеры, образец и тему.',
       '2. Откройте слайд '+page+'. В области выделения найдите «'+title+'» ('+part.id+', '+part.kind+'). '+size,
       '3. '+keep+(design?' Параметры — '+design+'.':''),'',
       '> '+(f.value.trim()||'Оставить исходное значение').replace(/\n/g,'\n> '),'',
       '4. Проверьте порядок объектов и выход за границы. Сверьте с оригиналом в режиме показа.',
       '5. Передайте копию отдельной редакцией после проверки.'].join('\n');
   };
   const update=()=>{fields.replaceChildren(node('p',draft(),'bookQuote'));};f.oninput=update;update();
   const apply=row(act('copy','Копировать памятку',()=>copy(draft()),'primary'),
     act('download','Скачать памятку в Markdown',()=>download(draft(),'Перенос — '+x.object+'.md')),
     act('pencil','Предложить как связанную заметку',()=>{
       const content=draft();close();if(!changing)shiftField(true);
       editTarget=null;if(!links.includes(x.token))links.push(x.token);const n=text.value.length;
       insert((n?'\n':'')+'Запомни: '+content,[n,n]);syncMode();
     }));
   side.append(eyebrow('Памятка для переноса'),storyTitle(dest),fields,apply);
 }
 function markScope(x){return x.git?x.git.slice(0,8):x.tag||x.kind;}
 function versionMeta(x,back){
   record('edition');
   show('Сведения о версии','metaBook',back);paragraph(editionName(x));help(x.scope+' / '+x.kind);
   if(x.detail)paragraph(x.detail);
   for(const [label,value] of [['Время приёма',x.received],['Формат',x.format||x.ext],['Способ хранения',x.method],['Метка',x.tag],
     ['Размер',fmt(x.bytes)+' байт'],['Редакция',x.token],['SHA-256',x.sha],['Коммит Git',x.git],['Путь в Git',x.gitPath],
     ['Программа для печатного представления',x.renderer],['Отпечатано страниц',x.renderer&&x.images?.length],
     ['Исходный файл',x.original],['Связи',x.edges?.slice(0,20).map(e=>e.key.replace(/ · [a-f0-9]{8}$/,'')+' · '+e.reason).join('\n')]]){
     if(!value)continue;
     const line=node('div',null,'metaField');
     line.append(node('small',label),node('code',value),act('copy','Копировать · '+label,()=>copy(value)));body.append(line);
   }
 }
 // Для длинных документов получаем следующую порцию только по запросу.
 async function editionBody(x,key,back=null,start=0,steps=[]){
   if(key==='view')return readers.read(x,back);
   const {main,side,ticket}=spread(keyLabel[key],'editionBook readBook',back);
   const p=await api('versions',{token:x.token,key,offset:start});
   if(ticket!==pane)return;
   const again=()=>editionBody(x,key,null,start,steps);
   const opened=node('div',null,'versionSheet'),content=node('article',null,'reading doc');
   const name=editionName(x);
   opened.append(eyebrow([x.scope,shortDate(x.received)].join('   /   ')),storyTitle(name,66));
   const asCode=key==='structure'||start||p.next!=null||x.git&&key==='text';
   if(asCode){content.classList.add('versionCode');content.textContent=p.text;}
   else{content.innerHTML=reader.render(p.text);decorateDoc(content);}
   const toolbar=row();
   if(steps.length)toolbar.append(act('left','Предыдущая часть',()=>editionBody(x,key,null,steps.at(-1),steps.slice(0,-1))));
   if(p.next!=null)toolbar.append(act('forward','Читать дальше',()=>editionBody(x,key,null,p.next,[...steps,start])));
   toolbar.append(act('copy','Копировать видимую часть',()=>copy(p.text)));
   toolbar.append(act('download','Скачать полное представление',async()=>{
     let data=p,full='';
     if(start)data=await api('versions',{token:x.token,key});
     while(true){if(ticket!==pane)return;full+=data.text;if(data.next==null)break;
       data=await api('versions',{token:x.token,key,offset:data.next});}
     download(full,x.object+' — '+keyLabel[key]+' '+x.token+(asCode?'.txt':'.md'));
   }));
   if(start||p.next!=null)toolbar.append(node('small',fmt(start)+' / '+fmt(p.size)+' байт'));
   opened.append(content,toolbar);main.append(opened);
   side.append(eyebrow(x.kind+' / '+x.method));
   const nav=node('div',null,'editionList');
   if(readers.can(x)){
     const see=btn('Просмотр',()=>readers.read(x,again),'editionTab');see.prepend(spanIcon('enlarge'));nav.append(see);
   }
   for(const k of x.keys){
     const b=btn(keyLabel[k],()=>editionBody(x,k),'editionTab');
     b.setAttribute('aria-pressed',String(k===key));
     b.prepend(spanIcon(({sheets:'leafPDF',text:'document',roles:'layers',snapshot:'pencil',report:'receipt',structure:'route'})[k]));nav.append(b);
   }
   side.append(nav);
   const actions=row(act('history','Ко всем редакциям',()=>versionsView({token:x.token},again)),
     act('info','Сведения о версии',()=>versionMeta(x,again)));
   if(x.prior||x.next)actions.prepend(act('split','Сравнить редакции',()=>editionDiff(x,again),'primary'));
   if(x.current)actions.append(act('link','Связать с новой заметкой',()=>linkNote(x)));
   side.append(actions);turnPage(opened);
 }
 async function catalogue(p,ticket){
   let rows=[],offset=0;
   do{
     const r=await api('versions',{...p,offset,limit:100});
     if(ticket!==pane)return null;
     if(r.next!==null&&r.next<=offset)throw Error('Не удалось продолжить список версий.');
     rows.push(...r.items);offset=r.next;
   }while(offset!=null);
   return rows;
 }
 async function editionDiff(x,back=null,old=x.prior||x.token,recent=x.prior?x.token:x.next,state={}){
   const {pair,main,side,ticket}=spread('Сравнение версий','editionDiff',back);
   const rows=await catalogue({token:x.token},ticket);if(!rows)return;
   const again=()=>editionDiff(x,null,old,recent,state);
   const versions=[old,recent].map(id=>rows.find(v=>v.token===id));
   const available=readers.compareImages(...versions);
   const mode=visual=>{state.visual=visual;return again();};
   if(available&&(state.visual??['svg','pdf','pptx'].includes(x.ext))){
     return readers.imagePair({main,side,pair,ticket,rows,versions,state,
       open:(r,page)=>readers.jump(r,again,{page,proof:r.renderer==='LibreOffice'}),
       select:(which,token)=>{if(which)recent=token;else old=token;return again();},
       asText:()=>mode(false)});
   }
   const pick=(which,token,label,place)=>{
     const select=node('select');select.setAttribute('aria-label',label);
     for(const r of rows)select.add(new Option(editionLabel(r),r.token));
     select.value=token;
     const open=act('document','Открыть редакцию',()=>{
       const current=rows.find(y=>y.token===select.value);return editionBody(current,editionDefault(current),again);
     });
     place.append(eyebrow(label),row(select,open));
     select.onchange=()=>{if(which)recent=select.value;else old=select.value;safe(()=>draw());};
     return select;
   };
   const before=pick(false,old,'01   /   Исходная',main),after=pick(true,recent,'02   /   Сравнить с',side);
   const foot=node('div',null,'revisionFoot'),bar=node('div',null,'editionBar'),lines=node('div',null,'edits');
   const heading=node('h3',editionName(x),'changeName'),result=node('small'),tools=row();
   bar.append(heading,result);foot.append(bar,lines,tools);pair.append(foot);
   let seq=0,steps=[];
   async function draw(offset=0,history=[]){
     const turn=++seq;steps=history;
     tools.replaceChildren();lines.replaceChildren();
     for(const item of before.options)item.disabled=item.value===recent;
     for(const item of after.options)item.disabled=item.value===old;
     result.textContent='Сопоставляю…';
     const p=await api('versions',{token:recent,compare:old,offset});
     if(ticket!==pane||seq!==turn)return;
     result.textContent=p.same?'Файлы идентичны':!p.changed?'Это представление совпадает. SHA-256 файлов различается.':
       keyLabel[p.key]+'    ·    +'+fmt(p.added)+'    −'+fmt(p.removed);
     const collection=document.createDocumentFragment();
     for(const line of p.text.split('\n')){
       if(!line)continue;
       if(line.startsWith('@@')){
         const h=line.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)/);
         collection.append(node('small',h?'Строки   '+h[1]+'    →    '+h[2]:'Следующее отличие','editLoc'));continue;
       }
       if(line.startsWith('\\ '))continue;
       const band=node('div',null,'editLine');
       band.dataset.sign=line[0]==='+'?'after':line[0]==='-'?'before':'equal';
       band.append(node('span',line[0]==='-'?'−':line[0]==='+'?'+':''),node('span',line[0]==='+'||line[0]==='-'||line[0]===' '?line.slice(1):line));
       collection.append(band);
     }
     if(!p.changed)collection.append(node('p',p.same?'В обе даты принят один и тот же файл.':'Сверьте оформление и другие слои по оригиналам.'));
     lines.replaceChildren(collection);lines.scrollTop=0;turnPage(lines);
     if(readers.compareImages(...[old,recent].map(id=>rows.find(v=>v.token===id))))tools.append(act('photo','Сравнить изображения',()=>mode(true),'primary'));
     if(steps.length)tools.append(act('left','Предыдущие отличия',()=>draw(steps.at(-1),steps.slice(0,-1))));
     if(p.next!=null)tools.append(act('forward','Следующие отличия',()=>draw(p.next,[...steps,offset])));
     if(p.text)tools.append(act('copy','Скопировать видимые отличия',()=>copy(p.text)));
     if(p.key==='report')tools.append(node('small','Доступны только сведения из реестра.'));
     tools.append(act('info','Сведения о второй редакции',()=>versionMeta(rows.find(r=>r.token===recent),again)));
   }
   await draw();
 }
 async function versionsView(filter={},back=null,state={}){
   record('versions');
   const {main,side,ticket}=spread('История версий','historyBook versionBook',back);
   const rows=state.rows||await catalogue(filter,ticket);
   if(!rows)return;
   state.rows=rows;
   const series=filter.token||filter.object;
   const again=()=>versionsView(filter,null,state);
   const input=node('input');input.type='search';input.value=state.q||'';
   input.placeholder=series?'Дата, метка или версия':'Название, раздел, формат или дата';
   input.setAttribute('aria-label',input.placeholder);
   const list=node('div',null,'editionShelf');
   const title=series&&rows.length?editionName(rows[0]):'Редакции';
   const category=eyebrow(series&&rows.length?rows[0].scope:'Хранилище   /   История');
   main.append(category,storyTitle(title,53),input,list);
   const preview=(x,place,live)=>{
     const actions=row(),open=()=>editionBody(x,editionDefault(x),again);
     const stamp=node('button',null,'editionStamp');
     stamp.type='button';stamp.setAttribute('aria-label','Открыть '+editionName(x));
     const mark=node('span',(x.ext||'файл').toUpperCase());
     stamp.append(spanIcon(x.git?'branch':x.state==='review'?'lock':'document'),mark);
     stamp.addEventListener('click',()=>safe(open));
     place.replaceChildren(stamp,eyebrow((x.current?'Последняя редакция':'Сохранённая редакция')+'   /   '+x.method),
       storyTitle(editionName(x),49),node('p',editionLabel(x),'versionTime'));
     actions.append(act('document','Открыть материал',open,'primary'));
     if(x.prior||x.next)actions.append(act('split','Сравнить редакции',()=>editionDiff(x,again)));
     if(!series)actions.append(act('history','Все редакции объекта',()=>versionsView({token:x.token},again)));
     if(x.keys.includes('roles'))actions.append(act('layers','Памятка по работе с файлом',()=>editionBody(x,'roles',again)));
     actions.append(act('info','Сведения о версии',()=>versionMeta(x,again)));
     const extra=x.previewPending?'Предпросмотр ещё не готов. Доступны материалы разбора.':x.git?'Git  ·  '+x.git.slice(0,10):x.state==='review'?'Оригинал на проверке':x.kind+'  ·  '+fmt(x.bytes)+' байт';
     place.append(node('small',extra),actions);drift(place);
   };
   function draw(){
     const q=(state.q=input.value).trim().toLowerCase();
     const found=rows.filter(x=>[x.title,x.object,editionName(x),x.scope,x.kind,x.tag,x.token,x.git,x.received,x.ext].join(' ').toLowerCase().includes(q));
     if(state.selected==null&&filter.token&&!q){
       state.selected=Math.max(0,found.findIndex(x=>x.token===filter.token));
       const n=innerHeight<600?3:innerHeight>935?6:4;state.offset=state.selected-state.selected%n;
     }
     list.replaceChildren();side.replaceChildren();
     shelf(list,side,found,(x,i)=>{
       const open=()=>editionBody(x,editionDefault(x),again);
       const b=shelfTile(series?editionLabel(x):editionName(x),
         series?x.tag:x.scope+'   ·   '+editionMark(x)+'   ·   '+shortDate(x.received),
         spanIcon(x.git?'branch':x.state==='review'?'lock':x.current?'document':'history'),open);
       b.dataset.token=x.token;return b;
     },preview,state,q?'Совпадений нет':'В этой копии пока нет опубликованных редакций.');
   }
   input.oninput=()=>{state.offset=0;state.selected=0;draw();};draw();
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
   if(key==='answer')record('document',request);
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
 async function openLibraryMap(){
   if(!project)return;
   const owner=project.id,from=sequence;
   close();closeMenus();
   const request=activity.start(owner,'Вся память',()=>owner===project?.id&&openLibraryMap());
   try{
     const accepted=await api('ask',{project:owner,markdown:'[Вся память](atlas:all)',engine:'extract',retrieval:'off',vision:'off'});
     request.accept(accepted);
     if(project?.id!==owner||from!==sequence||!layer.hidden)return;
     navigate(accepted.id);
   }catch(e){request.fail(false);throw e;}
 }
 async function libraryView(back=null,state={}){
   record('library');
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
   const tools=row(act('network','Построить обзор всех разделов',openLibraryMap,'primary'),
     act('clock','Доступные редакции',()=>versionsView({},again)),
     act('signal','Состояние локальной памяти',()=>deviceContext(again)));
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
   if(x?.kind==='web'||x?.role==='web'){
     const link=AtlasPrint.site(x.url||x.name);
     if(!link)return notice('Адрес источника недоступен.');
     record('browser',requestId||session?.id);window.open(link.href,'_blank','noopener,noreferrer');return;
   }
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
   controls.classList.add('readingTools');
   const top=node('div',null,'folioCap');top.append(spanIcon('axis'),node('span',x.area?[x.area.replaceAll('-',' '),x.ext?.toUpperCase(),x.edition?'Ред. '+x.edition:null].filter(Boolean).join('   /   '):page.name));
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
     if(line===through&&/^\s*\|/.test(text)){
       const tokens=s=>s.trim().replace(/^\||\|$/g,'').split(/(?<!\\)\|/g).map(s=>s.trim().replace(/\\\|/g,'|'));
       const source=page.text.split('\n');let i=line-page.offset-2;
       while(i>0&&/^\s*\|/.test(source[i])&&!/^\s*\|[:\s-]+\|/.test(source[i]))i--;
       if(i>0&&/^\s*\|[:\s-]+\|/.test(source[i])&&/^\s*\|/.test(source[i-1])){
         const headers=tokens(source[i-1]),row=tokens(text);
         if(headers.length===row.length&&headers.length<=16){
           const pair=node('dl',null,'rowQuote');
           headers.forEach((v,n)=>{
             const data=row[n],unknown=!data||data==='⟦формула без значения⟧'||(data==='NaN'&&x?.ext==='xlsx');
             pair.append(node('dt',v),node('dd',unknown?(data==='⟦формула без значения⟧'?'Формула, результат не сохранён':'Не указано'):data,unknown?'muted':''));
           });
           quote.replaceChildren(pair);
         }
       }
     }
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
     const t=[x.ref,x.version].find(v=>/^\d{6}-\d{6}-[a-f0-9]{8}$/.test(v));
     if(t)body.append(row(act('history','История версий',()=>versionsView({token:t},showMeta),'primary')));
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
   copyQuote.classList.remove('primary');controls.append(copyQuote);
   if(related.length)controls.append(act('layers','Связанные материалы',()=>other()));
   if(allRows.length)controls.append(act('split','Сопоставить два фрагмента',()=>other(true)));
   const tokenRef=[x.ref,x.version,page.name?.match(/(\d{6}-\d{6}-[a-f0-9]{8})\.md$/)?.[1]].find(v=>/^\d{6}-\d{6}-[a-f0-9]{8}$/.test(v));
   if(tokenRef){
     controls.prepend(act('enlarge','Открыть материал',()=>{
       const place=ctx?.leadParts?.find(p=>p.card===x.card&&p.line===line)?.place;
       return readers.byToken(tokenRef,memo(),{...place,quote:quote.dataset.copy||x.excerpt});
     },'primary'));
     controls.append(act('history','История версий',()=>versionsView({token:tokenRef},memo())));
   }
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
       if(request!=='library')branch=savedAnswer(request,title);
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
   record('compare',request);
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
   if(ctx.webOnly)return detailsBook(back,ctx,request,'web');
   record('sources',request);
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
   const links=row(act('signal','Ход поиска',()=>preferences.how(request,ctx,again),'primary'),
     act('route','Фрагменты и основания',()=>traceBook(again,{context:ctx,request})),
     act('document','Открыть subAGENTS.md',()=>material('answer')),
     act('network','На полотне',()=>showInBoard(request)));
   if(ctx.summary.tableRows)links.append(act('cellGrid','Строки таблиц',()=>matchedRows(request,ctx,again)));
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
   const {main,side}=spread('Фрагменты и основания','historyBook traceBook',back);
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
   main.append(eyebrow('Проверка ответа'),storyTitle('Фрагменты и основания'));
   shelf(main,side,points,x=>shelfTile(x.label,x.hint,spanIcon(x.icon),()=>select(x)),(x,p,live,i)=>{
     p.replaceChildren(eyebrow('Шаг '+(i+1)+' / '+points.length),storyTitle(x.label),node('p',x.value,'bookQuote'),
       row(act('out','Открыть',()=>select(x),'primary'),act('document','Все материалы запроса',()=>detailsBook(again,ctx,request)),
         act('network','На полотне',()=>showInBoard(request)),act('layers','К источникам',()=>proof(again,state))));
     drift(p);
   },state);
 }
 function detailsBook(back,data,request,topic='all'){
   record('sources',request);
   const ticket=show('Материалы запроса','wide metadata',back);
   const again=()=>detailsBook(null,data,request,topic);
   const readList=data.webOnly?[]:data.sources;
   const navigation=row(act('network','На полотне',()=>showInBoard(request),'primary'),
     act('branch','Вернуть запрос',()=>loadRequest(request)),
     act('link','Скопировать ссылку',()=>copy(location.origin+'/#'+request)));
   if(session?.id===request&&session.parent)navigation.append(act('left','К началу · '+(session.parentTitle||'Источник'),()=>navigate((session.parentKind==='change'?'edit-':'')+session.parent)));
   body.append(navigation);paragraph(data.audit);
   for(const issue of data.notes)help(issue);
   if(data.summary?.conditions&&data.summary.mode!=='каталог'){
     body.append(node('h3','Условия поиска'));
     for(const q of data.questions)paragraph((q.file?q.file+' · '+q.fileLine+' — ':'')+q.title+' · '+(q.hits.length?fmt(q.hits.length)+' совп.':'не найдено'));
   }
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
     const title=node('h3',(g.choice?controls.modelLine(g.choice):providerLabel(g))+' · '+g.query);title.className='webHeading';body.append(title);
     help('Показано '+g.rows.length+' · исключено на устройстве '+g.excluded);
     if(g.filter?.remote)help(g.filter.type+' · передано исключений '+g.filter.count+' · повторов от провайдера '+g.filter.conflicts);
     if(g.error)paragraph(g.error);
     if(g.summary)paragraph(g.summary);
     if(g.warning)help(g.warning);
     if(!g.rows.length||g.unrelated)retrySearch(body,g);
     for(const result of g.rows){
       const site=AtlasPrint.site(result.url),a=node(site?'a':'span',result.title||result.url);
       if(site){a.href=site.href;a.target='_blank';a.rel='noopener noreferrer';}
       body.append(a);
       if(typeof result.opened==='boolean')help(result.opened?'Открыто во время поиска':'Открытие не подтверждено');
       if(result.snippet)paragraph(result.snippet);
     }
   }
   if(data.gaps){
     body.append(node('h3','Не хватает оснований · '+data.gaps));
     for(const q of data.missing)help((data.summary?.conditions?'Условие ':'№ ')+q.id+' · '+q.title+(q.missing.length?' · не найдено '+q.missing.join(', '):''));
   }
   for(const [role,title] of [['hit','Найдены по запросу'],['possible','Для проверки'],['related','Входящие и исходящие связи']]){
     const rows=readList.filter(x=>x.role===role);if(!rows.length)continue;
     body.append(node('h3',title+' · '+rows.length));const l=list();
     for(const x of rows)l.append(item('['+(data.sources.indexOf(x)+1)+'] '+x.title,[x.name,x.via,x.line?'строки '+x.line+'–'+(x.through||x.line):''].filter(Boolean).join(' · '),x.excerpt,()=>{
        const pos=body.scrollTop;
        return readCard(x,()=>{again();body.scrollTop=pos;},null,request,data);
     }));
   }
   if(!data.webOnly&&data.sourceCount>readList.length)help('В списке '+fmt(readList.length)+' из '+fmt(data.sourceCount)+'. Остальные материалы доступны в полном графе.');
   body.append(node('h3','Материалы запроса'));
   const r=row();
   for(const key of data.files)r.append(btn(mdNames[key]||key,()=>showDoc(key,again,{request,context:data})));
   if(ticket===pane)body.append(r);
   if(topic==='web')requestAnimationFrame(()=>{if(ticket===pane)body.querySelector('.webHeading')?.scrollIntoView({block:'nearest'});});
 }
 function showJournal(){
   activity.hide();
   const ticket=show('Журнал','spread journalBook');
   $('.sheetHead .sectionHome')?.remove();
   journalScreen=AtlasJournal({body,api,node,btn,act,spanIcon,copy,notice,statuses,providerNames,
     state:journalState,live:()=>pane===ticket,
     async openEvent(x,board=false){
       if(x.action==='request')return navigate(x.id);
       if(x.action==='project')return switchProject(x.project);
       if(x.action==='version')return versionsView({token:x.token},showJournal);
       if(x.action==='receipt'){
         if(board)return navigate('edit-'+x.id);
         const r=await api('receipt',{id:x.id});
         if(ticket!==pane)return;
         if(r.project!==project.id)await switchProject(r.project);
         return receiptView(r,showJournal);
       }
     }});
 }
 async function showHistory(state={}){
   record('history');
   const {main,side,ticket}=spread('История проекта','historyBook');
   const entries=state.entries||[],cached=new Map();
   const label=eyebrow(project.title+' / История'),filters=node('div',null,'bookFilters');
   main.append(label,filters);
   const open=x=>navigate(pathOf(x));
   function stage(x){return (ticketCaption(x)||statuses[x.stage]||x.note||'Запрос')+(x.transport==='ticket'?' · '+priorityTitles[x.priority]:'');}
   const filterName=t=>t==='change'?'Правки':t==='intake'?'Передачи':t==='query'?'Запросы':'Все';
   const renderList=(scope)=>{
     state.filter=scope;
     for(const a of filters.children)a.setAttribute('aria-pressed',String(a.dataset.val===scope));
     main.replaceChildren(label,filters);
     const items=entries.filter(x=>!scope||(scope==='intake'?x.op==='submit':x.type===scope&&x.op!=='submit'));
     shelf(main,side,items,x=>{
       const b=shelfTile(x.title,(x.parent?'Продолжение · ':'')+(x.passCount>1?x.passCount+' '+plural(x.passCount,['ответ','ответа','ответов'])+' · ':'')+stamp(x.created)+' · '+stage(x),
         spanIcon(x.op==='submit'?(x.sealed?'lock':'tray'):x.type==='change'?(x.stage==='protected'?'lock':x.stage==='conflict'?'alert':'pencil'):'search'),()=>open(x));
       b.dataset.kind=x.type;return b;
     },async(x,place,live)=>{
       const q=x.type!=='change',note=node('p',stage(x),'bookQuote'),actions=row(act('out','Открыть',()=>open(x),'primary'),
         act('network','Показать на полотне',()=>showInBoard(x.id)),act('branch',(q?'Уточнить вопрос':'Спросить о правке')+' · '+x.title,()=>follow(x)));
       place.replaceChildren(eyebrow(q?'Запрос':x.op==='submit'?'Передача':'Изменение'),storyTitle(x.title,87),note,actions);
       if(x.parent&&x.parentTitle){
         const source=btn('',()=>navigate((x.parentKind==='change'?'edit-':'')+x.parent),'parentJump');
         source.append(spanIcon('branch'),node('span',branchLabel({kind:x.parentKind||'query',pass:x.parentPass,title:x.parentTitle})));
         place.insertBefore(source,note);
       }
       drift(place);
       if(q){
         if(!cached.has(x.id))cached.set(x.id,api('status',{id:x.id,compact:!x.webOnly}));
         const r=await cached.get(x.id);if(!live())return;
         note.textContent=AtlasPrint.cut(displayText(phrasing(r)),313);
         const choices=Object.entries(r.gpt||{}).filter(([,v])=>v?.model);
         if(choices.length)place.insertBefore(node('p',choices.map(([k,c])=>controls.taskNames[k]+' · '+controls.modelLine(c)).join('\n'),'choiceHistory'),actions);
         actions.append(act('exact','Вставить запрос в поле',()=>loadRequest(x.id)));
         if(r.result)actions.append(act('signal','Ход поиска',()=>preferences.how(x.id,r.result,()=>showHistory(state))));
         if(x.stage==='ready')actions.append(act('repeat',x.passCount>1?'Все ответы':'Ещё ответ',()=>passBook(x.latest||x.id,()=>showHistory(state))));
       }else{
         note.textContent=stage(x)+' · '+(x.publication?.edges||[]).length+' '+plural(x.publication?.edges?.length||0,['связь','связи','связей']);
         actions.append(act('receipt','Квитанция',()=>receiptView(x,()=>showHistory(state))));
       }
     },state,scope==='intake'?'В проекте пока нет передач.':scope==='change'?'В проекте пока нет правок.':'В проекте пока нет запросов.');
     const tools=scope==='intake'?row(act('tray','Передать материалы на разбор',()=>queue(),'primary')):
       scope==='change'?row(act('pencil','Предложить изменение',()=>{close();if(!changing)shiftField(true);text.focus();},'primary')):
       row(act('plus','Новый запрос',()=>{close();if(changing)shiftField(false);branch=null;syncMode();text.focus();},'primary'));
     tools.append(act('journal','Общий журнал всех проектов',showJournal));
     if(session)tools.append(act('exact','Вернуть текст запроса',()=>loadRequest(session.id)));
     main.append(tools);
     if(!items.length){
       side.replaceChildren(eyebrow('На этом устройстве'),storyTitle(project.title),
         node('p',scope==='intake'?'Передайте файл или заметку на разбор. Здесь появится квитанция.':scope==='change'?'Опишите изменение своими словами. Перед отправкой вы увидите, что изменится.':preferences.caption()));
     }
   };
   for(const k of ['','query','change','intake']){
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
   record('editor');
   const box=text;
   const sync=({value,a,b})=>{
     box.value=value;box.setSelectionRange(a,b);selection=[a,b];updateDraft();
   };
   writing.edit({value:box.value,a:selection[0],b:selection[1]},sync,el=>editor=el);
 }
 function updateGraphStyle(){graphView?.restyle();}
 const byId=x=>registry?.items?.find(k=>k.id===x);
 function unmap(){
   boardReady++;clearTimeout(boardPoll);
   mapRequest?.controller.abort();mapRequest=null;finishOpening();
   excerptSize.disconnect();
   graphView?.destroy();graphView=null;boardFocus=null;mapContent=null;
   ins.hidden=true;$('.atlasMap').hidden=true;$('.results').hidden=false;$('.results').inert=blank;
   surface.classList.remove('onBoard');mediaState();sourceView.schedule();
 }
 async function adoptProject(id){
   if(project?.id===id)return;
   if(!byId(id))registry=await api('projects');
   if(!byId(id))throw Error('Проект недоступен на этом устройстве.');
   if(project){
     updateDraft();states.set(project.id,{changing,editTarget,branch,links,changeTags,writeAllowed});
     unmap();
   }
   if(registry.current!==id)registry=await api('projects',{action:'select',id});
   project=byId(id);
   ({changing=false,editTarget=null,branch=null,links=[],changeTags=null,writeAllowed=true}=states.get(id)||{});
   text=changing?changeText:searchText;
   searchText.hidden=changing;changeText.hidden=!changing;
   projectCards=0;
   $('.project span').textContent=project.title;$('.project').dataset.hint='Проекты · '+project.title;
   activity.adopt(id);syncMode();draft();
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
   const filter=node('input');filter.type='search';filter.placeholder='Найти проект';
   filter.autocomplete='off';filter.setAttribute('aria-label',filter.placeholder);
   const find=node('label',null,'mmLine projectFind');find.append(spanIcon('search'),filter);
   find.hidden=p.items.length<=5;body.append(find);
   const v=list();
   let editing=false;
   const edit=(a=null,entry=null)=>{
     if(editing)return;editing=true;
     const box=node('input');box.maxLength=92;box.value=a?.title||'';box.placeholder='Название проекта';
     box.setAttribute('aria-label','Название проекта');box.autocomplete='off';
     const form=node('div',null,'mmRename');
     const stop=()=>{editing=false;plus.hidden=false;filter.disabled=false;update();};
     const save=async()=>{
       if(ok.disabled)return;if(!box.value.trim())throw Error('Введите название проекта.');
       ok.disabled=true;
       try{
         if(a){
           registry=await api('projects',{action:'rename',id:a.id,title:box.value});
           a.title=byId(a.id).title;project=byId(project.id);
           $('.project span').textContent=project.title;$('.project').dataset.hint='Проекты · '+project.title;
           if(!session)document.title=project.title+' · Атлас';
           stop();
         }else{
           registry=await api('projects',{action:'create',title:box.value});await switchProject(registry.current);
         }
       }finally{ok.disabled=false;}
     };
     const ok=act('check',a?'Сохранить название':'Создать проект',save,'primary');
     form.append(spanIcon('file'),box,act('close','Отменить ввод',stop),ok);
     filter.disabled=true;plus.hidden=true;
     if(entry)entry.replaceWith(form);else v.prepend(form);
     box.addEventListener('keydown',e=>{
       if(e.key==='Escape'){e.preventDefault();stop();}
       if(e.key==='Enter'&&!e.isComposing){e.preventDefault();safe(save);}
     });
     form.scrollIntoView({block:'nearest'});box.focus({preventScroll:true});
     if(view.dataset.nav==='keys')box.select();else box.setSelectionRange(box.value.length,box.value.length);
     drift(form);
   };
   const update=()=>{
     const term=filter.value.trim().toLocaleLowerCase('ru');v.replaceChildren();
     for(const a of p.items){
       if(!a.title.toLocaleLowerCase('ru').includes(term))continue;
       const x=btn('',()=>switchProject(a.id),'choice');
       x.dataset.active=a.id===project.id;
       x.append(spanIcon('file'),node('span',a.title));
       if(a.id===project.id)x.append(spanIcon('check'));
       const entry=row(x,act('pencil','Переименовать · '+a.title,()=>edit(a,entry)));
       v.append(entry);
     }
     if(!v.childNodes.length)v.append(node('p','Проект не найден.'));
   };
   filter.addEventListener('input',update);update();
   const plus=btn('Новый проект',()=>edit(),'addProject');plus.prepend(spanIcon('plus'));body.append(plus);
   if(!filter.parentElement.hidden)filter.focus();
 }
 async function boardData(projectId,signal,known=null){
   const allNodes=new Map(),edges=new Map();
   let offset=0,r,stamp;
   do{
     r=await api('board',{project:projectId,offset,limit:100,...(!offset?{watch:true,known}:{})},signal);
     if(!offset&&r.unchanged)return null;
     if(!offset)stamp=r.stamp;
     if(signal&&!signal.aborted&&!mapWait.hidden&&r.total>100){
       const done=r.next??r.total,percent=Math.round(100*done/r.total);
       mapWait.style.setProperty('--done',percent+'%');mapWait.classList.add('measured');
       mapWait.setAttribute('aria-label','Карта проекта · '+done+' из '+r.total);
     }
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
   // В ранних ответах без сводки заголовок или фрагмент первого сайта
   // записывался в поле excerpt. Оригинал оставляем в сохранённом снимке.
   const sites=new Map();
   for(const n of allNodes.values())if(n.role==='web'){
     for(const request of n.uses||[n.request]){
       if(!sites.has(request))sites.set(request,[]);
       sites.get(request).push(n);
     }
   }
   for(const n of allNodes.values()){
     if(n.role!=='answer'||n.draft||n.catalogue||n.count)continue;
     const web=sites.get(n.request);
     if(!web?.length)continue;
     const linked=session?.id===n.request&&data?.webOnly?sourceView.current:null;
     if(linked?!linked.plain:!web.some(s=>n.excerpt&&[s.title,s.excerpt].includes(n.excerpt)))continue;
     const count=linked?.web||web.length;
     const label=fmt(count)+' '+plural(count,['ссылка','ссылки','ссылок']);
     if(n.title==='Веб-ответ')n.title=label;
     n.excerpt=linked?webSize(linked):label;
   }
   return {project:r.project,stamp,nodes:[...allNodes.values()],edges:[...edges.values()],total:r.total};
 }
 async function showGraph(focus=null){
   deferredBoard=null;
   close();closeMenus();
   if(!project)return;
   hideTip();
   const key=++boardReady,pr=project.id;
   let request=mapRequest;
   if(!request||request.project!==pr){
     request?.controller.abort();
     const controller=new AbortController();
     request=mapRequest={project:pr,controller,data:boardData(pr,controller.signal)};
   }
   const results=$('.results'),map=$('.atlasMap');
   if(!graphView){
     mapWait.classList.remove('measured');mapWait.setAttribute('aria-label','Открываю карту проекта');
     mapWait.hidden=false;
   }
   try{
     const g=await request.data;
     if(key!==boardReady||project?.id!==pr)return;
     projectCards=g.total;
     if(!g.total){unmap();empty(true);return;}
     const opening=!graphView;
     if(blank||!session)results.hidden=true;
     empty(false);results.inert=true;
     surface.classList.add('onBoard');
     if(opening)map.classList.add('preparingMap');
     map.hidden=false;mediaState();
     if(opening){
       record('board',focus);
       graphView=new AtlasBoard(view,g,x=>safe(()=>inspectNode(x)),record);
       const owner=graphView;
       mapFrame=requestAnimationFrame(()=>revealMap(owner,results));
     }else graphView.reconcile(g,true);
     boardReturn(g);
     if(focus){
       const nodeId='a'+focus;
       graphView.choose(graphView.cy.getElementById(nodeId+'-answer').length?nodeId+'-answer':nodeId);
     }else if(!ins.hidden&&boardFocus)graphView.choose(boardFocus);
     bindSource();
     scheduleBoard(g);
   }catch(error){
     if(request.controller.signal.aborted||key!==boardReady)return;
     if(!graphView&&!map.hidden)unmap();
     throw error;
   }finally{
     if(mapRequest===request&&key===boardReady){mapRequest=null;if(!mapFrame)mapWait.hidden=true;}
   }
 }
 function scheduleBoard(g){
   clearTimeout(boardPoll);
   if(!graphView)return;
   const working=g.nodes.some(x=>(x.activity||x.role==='answer')&&x.done===false);
   boardPoll=setTimeout(()=>safe(async()=>{
     try{await refreshBoard();}catch(e){if(graphView)scheduleBoard(graphView.model);throw e;}
   }),working?3500:22000);
 }
 async function refreshBoard(){
   if(!graphView)return;
   if(boardLoading){boardAgain=true;return;}
   const owner=graphView;
   if(document.hidden){scheduleBoard(owner.model);return;}
   boardLoading=true;
   try{
     const g=await boardData(project.id,undefined,owner.model.stamp);
     if(graphView!==owner||!g)return;
     const progress=g.nodes.find(t=>t.id===boardFocus);
     const before=owner.model.nodes.find(t=>t.id===boardFocus);
     const structure=g.nodes.length!==owner.model.nodes.length||g.edges.length!==owner.model.edges.length||
       g.nodes.some((t,i)=>owner.model.nodes[i]?.id!==t.id)||
       g.edges.some((t,i)=>{const r=owner.model.edges[i];return r.kind!==t.kind||r.from!==t.from||r.to!==t.to;});
     const fresh=structure||g.nodes.some((t,i)=>{
       const prev=owner.model.nodes[i];
       return t.stage!==prev.stage||t.done!==prev.done||t.token!==prev.token||t.current!==prev.current||t.title!==prev.title||t.revision!==prev.revision;
     });
     if(fresh){
       if(owner.reconcile)owner.reconcile(g,structure);else owner.update(g);
       projectCards=g.total;bindSource();
       boardReturn(g);
     }else owner.model.stamp=g.stamp;
     if(progress&&before&&!ins.hidden&&layer.hidden&&
        (progress.done!==before.done||progress.revision!==before.revision||progress.stage!==before.stage)){
       await inspectNode(owner.at(progress),true);
     }
   }finally{
     boardLoading=false;
     if(boardAgain){boardAgain=false;boardSoon(75);}
     else if(owner===graphView)scheduleBoard(owner.model);
   }
 }
 function boardReturn(g){
   const back=action('unmap'),query=g.nodes.some(x=>x.role==='query'),change=g.nodes.some(x=>x.role==='change');
   back.hidden=!query&&!change;
   back.setAttribute('aria-label',query?'К ответу':'К квитанции');
 }
 async function openActivity(){
   if(!graphView)return;
   const keys=graphView.model.nodes.filter(x=>x.role==='query');
   const point=graphView.model.nodes.find(y=>y.id===boardFocus);
   if(!keys.length){
     const last=point?.role==='change'?point:graphView.model.nodes.filter(x=>x.role==='change').at(-1);
     if(last?.activity){
       const owner=graphView,receipt=await api('receipt',{id:last.activity});
       if(graphView===owner)receiptView(receipt);
     }
     return;
   }
   if(session&&data&&(!overview||session.id===overview.request)&&(!point||point.request===session.id||point.activity===session.id||point.positions?.[session.id])){
     unmap();return;
   }
   if(point?.role==='answer'&&point.request)return navigate(point.request);
   if(!point&&session&&graphView.model.nodes.some(y=>y.request===session.id))return navigate(session.id);
   const request=point?.request;
   const x=keys.find(y=>y.id===boardFocus||y.activity===request)||keys.find(y=>y.activity===session?.id)||keys.at(-1);
   if(x)navigate(x.activity);else ins.hidden=true;
 }
 function follow(x){
   branch=x.source?x:originNode(x);
   if(!branch)return notice('Выберите вопрос, ответ или правку в этом проекте.');
   record('branch',branch.id);
   if(changing)shiftField(false);
   close();syncMode();text.focus({preventScroll:true});
 }
 async function inspectNode(x,refresh=false){
   boardFocus=x?.id;bindSource();
   const previousScroll=refresh?ins.scrollTop:0;
   let loaded;
   if(refresh&&['query','answer'].includes(x.role)){
     loaded=await api('status',{id:x.activity||x.request});
     if(boardFocus!==x.id||ins.hidden||!graphView)return;
   }
   excerptSize.disconnect();
   ins.replaceChildren();ins.hidden=!x;
   ins.scrollTop=0;
   if(changing&&!changeText.value.trim()&&(!editTarget||editTarget.implicit)){
     const token=x?.token||(x?.kind==='knowledge'?x.version:null);
     editTarget=token&&x.current!==false&&!['archived','related'].includes(x.role)?{token,title:x.title,implicit:true}:null;
     syncMode();
   }
   if(!x)return;
   if(!refresh)record('node',x.request||x.activity);
   ins.dataset.role=x.role;ins.dataset.stage=x.stage||'';
   const dismiss=act('close','Закрыть',()=>{ins.hidden=true;boardFocus=null;graphView?.clear();},'dismiss');
   const label=node('small',x.kind||'Источник'),title=node('h3',x.title),desc=node('p',''),footer=row();
   footer.setAttribute('role','group');footer.setAttribute('aria-label','Действия с узлом');
   ins.append(dismiss,label,title,desc,footer);
   if(x.role==='answer'||x.role==='query'){
     const key=x.activity||x.request;
     const r=loaded||await api('status',{id:key});
     if(boardFocus!==x.id)return;
     const isAnswer=x.role==='answer';
     label.textContent=(r.done?(isAnswer?(x.catalogue?'Обзор':x.passCount>1?'Ответ '+x.pass+' / '+x.passCount:'Ответ'):'Запрос'):r.stage==='consent'?'Нужно подтверждение':r.stage==='waiting'&&r.previous?'Жду предыдущий проход':'В работе')+' · '+stamp(r.created);
     const summary=displayText(phrasing(r));
     if(isAnswer)title.textContent=r.title;
     desc.textContent=short(summary,355);
     const catalogue=x.catalogue||r.result?.summary?.mode==='каталог';
     if(catalogue&&r.result){
       const count=x.count??r.result.summary.documents;
       title.textContent=isAnswer?fmt(count)+' '+plural(count,['материал','материала','материалов']):r.title;
       desc.hidden=true;
       const sections=graphView.model.nodes.filter(t=>t.role==='section'&&!t.basis&&t.request===key);
       const list=node('div',null,'overviewLinks');
       for(const t of sections){
         const name=t.title.replace(/\s*·\s*\d+$/,'');
         const jump=btn('',()=>graphView?.choose(t.id),'overviewJump');
         jump.append(spanIcon(AtlasPrint.symbol({kind:t.kind})),node('span',name),node('b',fmt(t.count)),spanIcon('forward'));
         list.append(jump);
       }
       if(list.childElementCount)ins.insertBefore(list,footer);
     }else if(isAnswer&&r.result?.leadParts?.length){
       const pieces=r.result.leadParts;
       const first=displayText(pieces[0].text);
       const regular=first.length>14&&first.length<72&&!/^Артикул\s*[—-]/iu.test(first);
       if(regular){
         title.textContent=first;
         desc.textContent=pieces.slice(1).map(a=>displayText(a.text)).join(' ');
       }else{
         title.textContent=AtlasPrint.title(r.title);
         title.classList.add('briefHeading');
       }
       const proof=node('div',null,'evidenceLinks');
       for(const part of pieces){
         const src=r.result.sources.find(n=>n.card===part.card);if(!src)continue;
         const source=graphView.model.nodes.find(n=>n.positions?.[key]?.card===part.card);
         const row=node('div',null,'evidenceLink');
         const place=part.place;
         const read=()=>readCard(src,null,null,key,r.result,part.line,part.through);
         const leaf=btn('',()=>place&&src.ref?readers.byToken(src.ref,read,{...place,quote:part.fragment||src.excerpt}):read(),'evidenceText');
         const location=place?.label||(part.through>part.line?'Строки '+part.line+'–'+part.through:'Строка '+part.line);
         const label=node('span');label.append(node('b',src.title),node('span',location));
         leaf.append(node('span','['+(r.result.sources.indexOf(src)+1)+']','evidenceIndex'),label);
         leaf.setAttribute('aria-label',src.title+' · '+location);leaf.dataset.hint=place?'Открыть в документе':'Показать в тексте';
         leaf.dataset.evidence=String(part.card);
         row.append(leaf);
         if(source){
           const pin=act('fit','Показать источник на графе',()=>showInBoard(key,src.card,{...part,focusLine:part.line,focusThrough:part.through,excerpt:part.text}));
           pin.dataset.mapSource=String(src.card);row.append(pin);
         }
         proof.append(row);
       }
       if(proof.childElementCount)ins.insertBefore(proof,footer);
     }
     if(isAnswer&&r.result?.ai?.valid){
       title.textContent=AtlasPrint.title(r.title);title.classList.add('briefHeading');
       desc.textContent=short(displayText(draftLines(r.result.ai.text).replace(/\[\d+\]/g,'')),290);label.textContent+=' · Черновик';
     }
     const source=originNode({...x,activity:key,questionTitle:r.title,title:r.title});
     footer.append(act(catalogue?'catalog':'answer',catalogue?'Открыть обзор':'Открыть ответ',()=>{
       if(session?.id===key&&data)unmap();else navigate(key);
     }));
     if(source&&(!isAnswer||r.revision))footer.append(act('branch',branchAction(source)+' · '+source.title,()=>follow(source)));
     if(r.stage==='consent')footer.append(act('inspect','Проверить перед отправкой в ChatGPT',()=>checkPacket(key),'packetInspect'));
     if(r.result?.web?.length){const strip=node('div',null,'webRibbon');webRibbon(strip,r.result,key);ins.insertBefore(strip,footer);}
     if(refresh)ins.scrollTop=previousScroll;
     if(!catalogue&&(r.done&&r.stage==='ready'||x.passCount>1))footer.append(act('repeat',x.passCount>1?'Все ответы':'Ещё ответ',()=>passBook(key)));
     if(!r.done)footer.append(act('stop','Остановить запрос',async()=>{await api('stop',{id:r.id});await refreshBoard()}));
     if(r.result)footer.append(act('signal','Ход поиска',()=>preferences.how(key,r.result)));
     if(r.result)footer.append(act('document','Открыть subAGENTS.md',()=>showDoc('answer',null,{request:key,context:r.result})));
   }else if(x.role==='section'){
     label.textContent='Раздел ответа';
     desc.textContent=displayText(x.excerpt);
     if(!x.basis){
       const keys=new Set(graphView.model.edges.filter(e=>e.from===x.id).map(e=>e.to));
       const hits=graphView.model.nodes.filter(t=>keys.has(t.id)&&t.card);
       if(hits.length){
         desc.hidden=true;
         const list=node('div',null,'overviewLinks');
         for(const hit of hits){
           const jump=btn('',()=>graphView?.choose(hit.id,true,{...hit.positions?.[x.request],request:x.request}),'overviewJump');
           jump.append(spanIcon(AtlasPrint.symbol(hit)),node('span',hit.title),spanIcon('forward'));
           list.append(jump);
         }
         ins.insertBefore(list,footer);
       }
     }
     footer.append(act('answer','К ответу',()=>overview?.request===x.request?unmap():navigate(x.request)));
     if(x.basis)footer.append(act('layers','Источники',async()=>{
       const r=await api('status',{id:x.request});if(r.result)proof(null,{context:r.result,request:x.request});
     }));
   }else if(x.role==='web'||x.role==='attachment'){
     label.textContent=x.role==='web'?AtlasPrint.hostname(x.url)||'В интернете':'Вложение запроса';
     desc.textContent=displayText(x.excerpt||x.sha256||x.url);
     if(AtlasPrint.site(x.url))footer.append(act('out','Открыть источник',()=>{record('browser',x.request);window.open(x.url,'_blank','noopener,noreferrer');}));
     footer.append(act('answer','К ответу',()=>session?.id===x.request&&data?unmap():navigate(x.request)));
   }else if(x.role==='change'){
     const r=await api('receipt',{id:x.activity});
     if(boardFocus!==x.id)return;
     const c=r.publication;
     label.textContent=(ticketCaption(r)||statuses[r.stage]||r.stage)+(r.transport==='ticket'?' · '+priorityTitles[r.priority]:'')+' · '+stamp(x.created);
     ins.dataset.stage=r.stage;
     const state=r.ticket?.stage==='invalid'?'Архив отклонён. Подробности в квитанции.':r.op==='submit'?(r.sealed?r.ticket?.stage==='done'?'Хранилище приняло зашифрованную копию.':'Закрытый пакет передан в очередь.':c?c.detail||'Копия получена.':'Копия передана в очередь. Обработка выполняется отдельно.'):
       r.stage==='protected'?'У этой ветки нет разрешения на изменение. Действующая версия сохранена.':
       r.stage==='conflict'?'Базовая версия уже изменилась. Выберите актуальную запись для новой заявки.':
       !r.done?'Отправлено в очередь. Связи появятся после публикации.':
       r.stage!=='accepted'?'Изменение не применено.':
       r.op==='delete'?'Снято с публикации. Исходная версия сохранена в истории.':
       !c.current?'Есть более новая версия этой записи.':
       c.edges.length?'Связи в опубликованной памяти\n'+c.edges.slice(0,5).map(e=>'· '+(e.title||e.key)+' · '+e.reason).join('\n'):
       'Сохранено в проекте «'+project.title+'».';
     desc.textContent=state+(c?.unresolved?'\nСвязей без опубликованной цели · '+c.unresolved:'');
     footer.append(act('receipt','Квитанция',()=>receiptView(r)),act('branch','Спросить о правке · '+x.title,()=>follow(x)));
     if(r.stage==='conflict'&&r.canCompare)footer.prepend(act('split','Сверить мою правку',()=>recheck(r)));
     if(c?.current&&c?.path&&r.op!=='delete')footer.prepend(act('document','Прочитать',()=>publishedRecord(c.token)));
     if(r.op==='submit'&&c)footer.prepend(act('history','История версий',()=>versionsView({token:c.token})));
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
   }else if(x.role==='edition'){
     label.textContent=x.current?'Последняя редакция':'Сохранённая редакция';
     desc.textContent=x.relation||'';
     footer.append(act('document','Открыть материал',()=>readers.byToken(x.token)),
       act('history','История версий',()=>versionsView({token:x.token})));
     if(x.change)footer.append(act('receipt','Квитанция',async()=>receiptView(await api('receipt',{id:x.change}))));
   }else if(x.role==='tag'){
     label.textContent='Метка';desc.textContent=x.relation;
     footer.append(act('search','Искать по метке',()=>{if(changing)shiftField(false);insert('['+escapeLabel(x.title)+'](atlas:scope)',currentRange());}));
   }else if(x.token||x.change){
     label.textContent=x.role==='archived'?'Архив':'Знание';
     desc.textContent=x.relation||'';
     if(x.token&&x.current!==false&&x.role!=='archived')footer.append(act('document','Прочитать',()=>publishedRecord(x.token)));
     if(x.change)footer.append(act('receipt','Квитанция',async()=>receiptView(await api('receipt',{id:x.change}))));
   }else{
     label.textContent=x.role==='gap'?'Пробел':x.role==='part'?'Часть запроса':'Связь';
     desc.textContent=x.sample?.name||x.relation||x.name||'';
     if(x.sample?.card)footer.append(act('document','Прочитать материал',()=>readCard({card:x.sample.card},null,null,x.request)));
     if(x.context)footer.append(act('answer','К запросу',()=>navigate(x.context)));
   }
   const graph=graphView,edges=graph?.model.edges;
   if(edges?.some(e=>e.from===x.id||e.to===x.id)){
     const list=node('div',null,'peerLinks'),visited=new Set();
     const nearby=edges.filter(e=>e.from===x.id||e.to===x.id).sort((a,b)=>Number(b.from===x.id)-Number(a.from===x.id));
     const passes=x.role==='query'?nearby.filter(e=>e.from===x.id&&e.kind==='ответ'):[];
     const series=passes.length>1;
     if(series){
       passes.sort((a,b)=>Number(graph.cy.getElementById(a.to).data('pass'))-Number(graph.cy.getElementById(b.to).data('pass')));
       list.classList.add('passLinks');
     }
     for(const edge of series?passes:nearby){
       const targetId=edge.from===x.id?edge.to:edge.from;
       if(visited.has(targetId))continue;
       visited.add(targetId);
       const n=graph.cy.getElementById(targetId).data();
       if(!n?.title||n.title===x.title||n.role==='web'&&ins.querySelector('.netResults'))continue;
       const item=btn('',()=>{if(graphView===graph)graph.choose(targetId);});
       item.append(node('span',displayText(n.title)),spanIcon('out'));
       item.dataset.hint=edge.kind+' · '+n.title;item.setAttribute('aria-label',item.dataset.hint);
       list.append(item);if(list.childElementCount===(series?(passes.length>3?2:3):2))break;
     }
     if(series&&passes.length>3){
       const more=btn('+'+(passes.length-2),()=>passBook(x.activity||x.request));
       more.dataset.hint='Все ответы · '+passes.length;more.setAttribute('aria-label',more.dataset.hint);
       list.append(more);
     }
     if(list.childElementCount&&!ins.querySelector('.evidenceLinks,.overviewLinks,.netResults'))ins.insertBefore(list,footer);
     footer.append(act('network','Все связи',()=>inspectRelations(x)));
   }
   desc.addEventListener('scroll',()=>shadeExcerpt(desc),{passive:true});excerptSize.observe(desc);
   if(reduce.matches||ins.hidden)return;
   for(const [i,el] of [...ins.querySelectorAll('h3,p,.evidenceLink,.peerLinks,.row')].entries())drift(el,32*i);
 }
 function inspectRelations(x){
   const b=graphView;if(!b)return;
   const near=b.model.edges.filter(e=>e.from===x.id||e.to===x.id).map(e=>{
     const outward=e.from===x.id,id=outward?e.to:e.from,n=b.cy.getElementById(id);
     if(!n.length)return null;
     return {id,kind:e.kind,outward,n:b.at(n.data(),x.activity||x.request)};
   }).filter(Boolean);
   const {main,side}=spread('Связи','links referenceBook');
   main.append(eyebrow('На полотне'),storyTitle(x.title||x.name||'Материал',52));
   const filter=node('input');filter.type='search';filter.placeholder='Найти среди связей';filter.setAttribute('aria-label',filter.placeholder);
   filter.hidden=near.length<=6;
   const group=node('div',null,'friends');main.append(filter,group);
   const open=id=>{close();if(graphView===b){const at=near.find(v=>v.id===id)?.n;b.choose(id,true,at?.request===(x.activity||x.request)?at:null);}};
   const draw=()=>{
     const q=compact(filter.value).toLocaleLowerCase('ru');
     const found=near.filter(({n,kind})=>!q||[n.title,n.name,n.excerpt,kind].join(' ').toLocaleLowerCase('ru').includes(q));
     group.replaceChildren();
     shelf(group,side,found,({n,id,kind,outward},i)=>shelfTile(n.title||n.name||'Материал',
       (outward?'→ ':'← ')+kind+(n.line?' · строка '+n.line:''),n.activity?spanIcon(n.role==='change'?'pencil':'branch'):plateFor(n,i),()=>open(id)),
       ({n,id,kind},target)=>{
         const controls=row(act('network','На полотне',()=>open(id),'primary'));
         if(n.card&&n.request)controls.append(act('document','Читать источник',()=>readCard(n,()=>inspectRelations(x),null,n.request,null,n.focusLine,n.focusThrough)));
         if(n.role==='answer'||n.role==='query')controls.append(act('answer','Открыть ответ',()=>navigate(n.activity||n.request)));
         if(n.activity&&n.role==='change')controls.append(act('receipt','Квитанция',async()=>receiptView(await api('receipt',{id:n.activity}),()=>inspectRelations(x))));
         target.replaceChildren(eyebrow(kind),storyTitle(n.title||n.name||'Материал',64),node('p',AtlasPrint.compact(n.excerpt||n.relation||n.name),'bookQuote'),controls);
         drift(target);
       },{},'Нет совпадений');
   };
   filter.addEventListener('input',draw);draw();
 }
 function sealView(main,sign,kind='ok'){
   const current=main.querySelector('.statusMark');
   if(current){
     if(current.dataset.tone!==kind){
       current.dataset.tone=kind;current.lastElementChild.replaceWith(spanIcon(sign));
       AtlasPrint.animate(current,[{scale:.96},{scale:1}],{duration:265});
     }
     return;
   }
   const mark=node('div',null,'statusMark');mark.dataset.tone=kind;mark.setAttribute('aria-hidden','true');
   for(let i=0;i<3;i++){const orbit=node('i');orbit.style.setProperty('--n',i);mark.append(orbit);}
   mark.append(spanIcon(sign));main.append(mark);drift(main);
 }
 const priorityTitles={background:'Фоновый',normal:'Обычный',high:'Высокий',urgent:'Срочный'};
 const ticketStages={prepared:'Файл разобран',verified:'Архив проверен',queued:'В очереди',staging:'Подготовка',running:'Обработка',
   paused:'Уступил срочной заявке',resumed:'Обработка продолжена',retry:'Ожидает повтора',review:'Нужна проверка',
    published:'Обновлён каталог хранилища',
   done:'Обработка завершена',invalid:'Архив отклонён',duplicate:'Повтор без изменений',collision:'Повтор с другим содержимым отклонён'};
 function ticketCaption(r){
   const step=r.ticket?.stage;
   return r.transport==='ticket'&&step&&!r.done?(step==='done'?'Ожидает публикации':ticketStages[step]||'В очереди'):null;
 }
 function priorityPicker(side,cfg=info.tickets){
   if(!cfg?.enabled)return ()=>undefined;
   const frame=node('section',null,'ticketPicker'),title=node('strong','Приоритет');
   const header=node('div',null,'ticketHeader'),state=node('span'),note=node('small');
   const options=node('div',null,'ticketLevels'),levels=Object.keys(priorityTitles).filter(k=>k!=='urgent'||cfg.allowUrgent);
   const hints={background:'После остальных заявок',normal:'По порядку поступления',high:'Перед обычными и фоновыми',
     urgent:cfg.interruptModels?'Приостановит обычный расчёт модели. Запись файлов завершится.':'Первым после текущего шага'};
   header.append(title,state);frame.append(header,options,note);
   options.setAttribute('role','radiogroup');options.setAttribute('aria-label','Приоритет заявки');
   state.setAttribute('aria-live','polite');
   let level='normal';
   function pick(value,focus=false){
     level=value;frame.dataset.priority=level;state.textContent=priorityTitles[level];note.textContent=hints[level];
     for(const b of options.children){
       const chosen=b.dataset.level===level;
       b.setAttribute('aria-checked',String(chosen));b.tabIndex=chosen?0:-1;
       if(chosen&&focus)b.focus({preventScroll:true});
     }
   }
   levels.forEach((key,i)=>{
     const b=btn('',()=>pick(key));b.dataset.level=key;b.dataset.hint=priorityTitles[key]+' · '+hints[key];
     b.setAttribute('role','radio');b.setAttribute('aria-label',priorityTitles[key]);
     for(let n=0;n<4;n++){
       const tick=node('i');tick.style.setProperty('--n',n);tick.dataset.lit=String(n<=i);b.append(tick);
     }
     b.addEventListener('keydown',e=>{
       const delta={ArrowLeft:-1,ArrowUp:-1,ArrowRight:1,ArrowDown:1}[e.key];
       if(delta){e.preventDefault();pick(levels[(i+delta+levels.length)%levels.length],true);}
     });
     options.append(b);
   });
   pick(level);side.append(frame);return ()=>level;
 }
 function ticketTrail(side,r){
   if(r.transport!=='ticket')return;
   const trail=node('details',null,'ticketTrail'),heading=node('summary');
   heading.append(spanIcon('tray'),node('strong',priorityTitles[r.priority]+' · .ticket'),spanIcon('chevron'));
   trail.append(heading);
   const timeline=[[r.received||r.created,'Передано']];
   for(const x of r.ticket?.history||[])timeline.push([x.at,ticketStages[x.event]||'Обновлено']);
   if(r.publication)timeline.push([r.publication.processed||r.publication.received,statuses[r.stage]||r.stage]);
   if(r.stage==='accepted'&&r.ticket?.search?.current)timeline.push([r.ticket.search.checked,'Сверен текущий индекс']);
   for(const [at,value]of timeline.sort((a,b)=>Date.parse(a[0])-Date.parse(b[0]))){
     if(!Number.isFinite(Date.parse(at)))continue;
     const t=new Date(at),row=node('div'),time=node('time',t.toLocaleTimeString('ru-RU'));
     time.dateTime=t.toISOString();time.title=stamp(at);row.append(time,node('span',value));trail.append(row);
   }
   if(r.ticket?.stage==='invalid'){
     trail.open=true;
     trail.append(node('p',({digest:'Контрольная сумма не совпала',size:'Превышен размер архива',count:'Проверьте число вложений',
       'urgent-disabled':'Срочный приоритет отключён',collision:'Идентификатор уже занят'})[r.ticket.reason]||'Служба отложила архив для проверки'));
   }
    if(r.stage==='accepted'&&r.ticket?.search){
      const {current,checked}=r.ticket.search;
      const status=node('div',null,'receiptSearch');
      status.dataset.index=current?'ready':'partial';
      status.append(node('i',null,'indexLight'),node('span',current?'Поисковый индекс обновлён':'Обновляется поисковый индекс'));
      if(current&&checked)status.title='Сверено с опубликованным каталогом · '+stamp(checked);
      side.append(status);
      if(r.publication?.state==='ai-error')side.append(node('small','Текст извлечён. Модель не завершила разбор.','ticketIssue'));
    }
   side.append(trail);
 }
 function watchReceipt(r,view){
    if(r.done&&!(r.stage==='accepted'&&r.ticket?.search?.current===false))return;
   const {ticket,side}=view;
   let warnings=0;
   const later=()=>setTimeout(poll,document.hidden?5000:Date.now()-Date.parse(r.received||r.created)<30000?(r.priority==='urgent'?900:1650):3900);
   const poll=async()=>{
     if(ticket!==pane||!side.isConnected)return;
     if(document.hidden){later();return;}
     try{
       const next=await api('receipt',{id:r.id});
       if(ticket!==pane)return;
       warnings=0;
        if(next.done!==r.done||next.stage!==r.stage||next.ticket?.updated!==r.ticket?.updated||
           next.ticket?.history?.length!==r.ticket?.history?.length||next.ticket?.search?.current!==r.ticket?.search?.current||
           next.publication?.state!==r.publication?.state){
         const old=side.querySelector('.ticketTrail'),expanded=old?.open;
         const focused=side.contains(document.activeElement),label=document.activeElement?.getAttribute('aria-label');
         const scroll=body.scrollTop,at=side.scrollTop;
         receiptView(next,null,view);
         const fresh=side.querySelector('.ticketTrail');
         if(fresh&&expanded)fresh.open=true;
         if(focused){
           const button=label&&[...side.querySelectorAll('button')].find(el=>el.getAttribute('aria-label')===label);
           (button||fresh?.querySelector('summary'))?.focus({preventScroll:true});
         }
         body.scrollTop=scroll;side.scrollTop=at;
         boardSoon();
         return;
       }
     }catch(e){if(ticket===pane&&!warnings++)notice(e.message);}
     if(ticket===pane)later();
   };
   later();
 }
 function receiptView(r,back=null,refresh=null){
   if(!refresh)record('receipt');
   const view=refresh||spread('Квитанция','receiptBook',back),{main,side}=view,c=r.publication;
   if(refresh)side.replaceChildren();
   side.setAttribute('aria-live','polite');
   watchReceipt(r,view);
   if(r.op==='submit')return intakeReceipt(r,view);
   const problem=r.done&&r.stage!=='accepted';
   const removed=r.op==='delete',retired=c&&!c.current&&r.stage==='accepted';
   const infoOf=()=>receiptView(r);
   sealView(main,problem?r.stage==='protected'?'lock':'alert':r.done?removed?'tray':'check':'clock',problem?'warn':r.done?'ok':'pending');
   const message=!r.done?ticketCaption(r)||'В очереди':problem?statuses[r.stage]||r.stage:removed?'Снято с публикации':retired?'Есть новая редакция':'Опубликовано';
   const notes=!r.done?'Передача завершена. Обработка и обновление каталога продолжаются отдельно.':
     problem?r.stage==='protected'?'Запись защищена. Исходная версия сохранена.':r.stage==='conflict'?'Версия изменилась во время обработки. Эта правка не применена.':'Изменение не применено.':
     removed?'Прежняя версия осталась в истории.':retired?'В поиске доступна более поздняя версия.':
     c?.edges?.length?c.edges.slice(0,3).map(e=>e.title||e.key).join(' · '):'Проект «'+project.title+'»';
   side.append(eyebrow('Квитанция / '+project.title),storyTitle(message),node('p',r.title,'changeName'),node('p',notes,'bookQuote'));
   ticketTrail(side,r);
   const metadata=()=>{
     show('О передаче','metaBook',infoOf);
     paragraph(r.title);
     const fields=[['Статус',message],['Передано',stamp(r.created)],['Область',r.scope],['Объект',r.object],['Идентификатор',r.id],
       ['Метки',(c?.tags||r.tags||[]).join(' · ')],['Базовая версия',r.base],['Редакция',c?.token],['Обработано',c?.received&&stamp(c.received)]];
     for(const [name,value] of fields)if(value){
       const meta=node('div',null,'metaField');meta.append(node('small',name),node('code',value),act('copy','Копировать · '+name,()=>copy(value)));body.append(meta);
     }
     if(c?.edges?.length){body.append(node('h3','Установленные связи'));for(const e of c.edges)paragraph((e.title||e.key)+' · '+e.reason);}
     if(c?.unresolved)help('Цель ещё не опубликована или снята. Ожидают подтверждения связей · '+c.unresolved);
   };
   const actions=row(act('network','На полотне',()=>showInBoard(r.id),'primary'));
   if(c?.current&&!removed&&r.stage==='accepted')actions.append(act('document','Прочитать',()=>publishedRecord(c.token,infoOf)));
   if(r.stage==='accepted'&&c?.token||r.stage==='conflict'&&r.base)actions.append(act('history','История версий',()=>versionsView({token:r.stage==='accepted'?c.token:r.base},infoOf)));
   if(r.stage==='conflict'&&r.canCompare)actions.prepend(act('split','Сверить мою правку',()=>recheck(r,infoOf),'primary'));
   else if(problem&&r.ticket?.stage!=='invalid')actions.append(act('layers','Выбрать актуальную запись',()=>pickTarget('target',null,false,infoOf)));
   actions.append(act('info','Сведения о передаче',metadata),act('link','Скопировать ссылку',()=>copy(r.url||location.origin+'/#edit-'+r.id)));
   actions.append(act('pencil','Все правки',()=>showHistory({filter:'change'})));
   side.append(node('small',stamp(c?.received||r.created)),actions);
 }
 async function publishedRecord(token,back=null){
   const {main,side,ticket}=spread('Опубликованная запись','recordBook documentBook',back);
   const r=await api('targets',{token});
   if(ticket!==pane)return;
   if(!r.managed)return versionsView({token});
   const again=()=>publishedRecord(token);
   const rendered=node('article',null,'reading doc');
   rendered.innerHTML=reader.render(r.markdown||'');
   decorateDoc(rendered);
   const tools=row(act('copy','Скопировать',()=>copy(r.markdown||r.title),'primary'));
   if(r.managed&&r.editable)tools.append(act('pencil','Уточнить эту запись',()=>{close();useTarget(r);}));
   tools.append(act('history','История версий',()=>versionsView({token},again)));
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
 function describeTools(){
   const label=changing?'Дополнить правку':'Дополнить запрос';
   add.setAttribute('aria-label',label);menu.setAttribute('aria-label',label);
   $('#toolsContext').textContent=changing?'К записи':'К вопросу';
   $('#toolsAction').textContent=changing?'Что изменить':'Как искать';
   const describe=(key,title,note)=>{
     const b=$('[data-add='+key+']');
     b.querySelector('strong').textContent=title;
     b.querySelector('small').textContent=note;
   };
   describe('file','Файл или фото',changing?'Приложить копию к правке':'Использовать как источник');
   describe('url','Ссылка',changing?'Сохранить адрес в тексте':'Найти упоминания адреса');
   describe('target',editTarget?'Выбрана запись':'Выбрать запись',editTarget?.title||'Указать, что именно изменится');
   describe('tags','Метки',changeTags===null?'Помочь найти запись позже':changeTags.join(' · ')||'Все метки сняты');
   describe('link','Связать записи',links.length?'Выбрано записей · '+links.length:'Выбрать соседей на графе');
   describe('access','Дальнейшие правки',writeAllowed?'Разрешены с сохранением версий':'Только чтение');
   describe('queue','В очередь хранилища','Разобрать и сохранить файлы или заметку');
 }
 function fitTools(){
   if(!menu.hidden)compose.style.setProperty('--menuHeight',menu.offsetHeight+'px');
 }
 new ResizeObserver(fitTools).observe(menu);
 menu.addEventListener('keydown',e=>{
   if(e.altKey||e.ctrlKey||e.metaKey||e.isComposing)return;
   const items=all('.panel button:not([hidden])'),i=items.indexOf(e.target.closest('button'));
   if(i<0)return;
   let next=i;
   if(e.key==='Home')next=0;
   else if(e.key==='End')next=items.length-1;
   else if(e.key==='Tab'||e.key==='ArrowUp'||e.key==='ArrowDown'){
     next=i+((e.key==='Tab'?e.shiftKey:e.key==='ArrowUp')?-1:1);
     if(e.key==='Tab'&&!items[next]){
       e.preventDefault();closeMenus();(e.shiftKey?add:action('editor')).focus({preventScroll:true});return;
     }
     next=(next+items.length)%items.length;
   }else if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
     const sign=e.key==='ArrowLeft'?-1:1,here=items[i];
     const options=items.filter(b=>(b.offsetLeft-here.offsetLeft)*sign>15);
     if(options.length){
       options.sort((a,b)=>Math.abs(a.offsetTop-here.offsetTop)-Math.abs(b.offsetTop-here.offsetTop));next=items.indexOf(options[0]);
     }else next=(i+sign+items.length)%items.length;
   }else return;
   e.preventDefault();items[next].focus({preventScroll:true});
   items[next].scrollIntoView({block:'nearest',inline:'nearest'});
 });
 menu.addEventListener('focusout',e=>{
   if(!menu.hidden&&e.relatedTarget&&e.relatedTarget!==add&&!menu.contains(e.relatedTarget))closeMenus();
 });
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
     b.hidden=changing?!['file','url','link','queue','target','tags','access','batch'].includes(k)||k==='access'&&!!editTarget||k==='batch'&&!info.tickets?.batch:['target','link','tags','access','batch'].includes(k);
     b.classList.toggle('chosen',Boolean(k==='tags'&&changeTags!==null||k==='link'&&links.length||k==='target'&&editTarget||k==='access'&&!writeAllowed));
   }
   const target=action('binding');
   const label=changing?(editTarget?.title||(links.length?'Связей · '+links.length:'')):null;
   target.hidden=!label;
   if(label){navIcon(target,changing?editTarget?'pencil':'link':'branch',label+(changing&&!editTarget?'':' · отвязать'));}
   describeTools();bindSource();
   const uses=changing?settings.edits==='chatgpt':['engine','retrieval','vision','webRoute'].some(k=>settings[k]==='chatgpt');
   const route=action('settings');
   route.classList.toggle('usesGPT',uses);
   const routes=(changing?['edits']:['engine','retrieval','vision','webRoute']).filter(k=>settings[k]==='chatgpt');
   const name=routes.length===1?controls.taskNames[routes[0]]+' · '+controls.modelLine(settings.gpt?.[routes[0]]):
     routes.length?'GPT · '+routes.map(k=>controls.taskNames[k]).join(', '):'';
   route.dataset.hint='Настройки · Ctrl + ,'+(name?'  ·  '+name:'');
   route.setAttribute('aria-label','Настройки клиента');
   placeholder();
 }
 function shiftField(next=!changing){
   if(next===changing)return;
   record(next?'change':'question');
   closeMenus();updateDraft();
   const old=text,dir=next?1:-1;
   changing=next;text=changing?changeText:searchText;
   if(next&&!editTarget&&!changeText.value.trim()){
     const x=graphView?graphView.model.nodes.find(x=>x.id===boardFocus):session&&data?sourceView.active?.src:null;
     const candidate=x?.token||(x?.kind==='knowledge'?x.ref||x.version:null);
     if(candidate&&x?.current!==false&&!['archived','related'].includes(x?.role))editTarget={token:candidate,title:x.title,implicit:true};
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
     p.replaceChildren(eyebrow(x.scope.replaceAll('-',' ')),storyTitle(x.title),meta,tools);
     drift(p);
   };
   const draw=()=>{
     group.replaceChildren();
     const q=filter.value.trim().toLocaleLowerCase('ru'),visible=targets.filter(t=>(t.title+' '+t.scope+' '+t.object).toLocaleLowerCase('ru').includes(q));
     if(!visible.length)side.replaceChildren();
     shelf(group,side,visible,x=>{
        const mainIcon=x.editable?'document':'lock';
        const b=shelfTile(x.title,x.scope.replaceAll('-',' ')+(x.editable?'':' · только чтение'),spanIcon(associate&&active.has(x.token)?'check':mainIcon),()=>open(x));
        b.dataset.token=x.token;b.dataset.icon=mainIcon;
        if(associate)b.setAttribute('aria-pressed',String(active.has(x.token)));return b;
     },details,state,'Нет подходящих записей.');
   };
   if(associate)tools.append(act('check','Применить связи',()=>{links=[...active];close();syncMode();},'primary'),
     act('close','Снять все связи',()=>{active.clear();draw();}));
   if(library){
     tools.append(act('catalog','Разделы памяти',()=>libraryView(returnTo)),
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
 // Один запрос правки задаёт один диапазон. Не перечёркиваем неизменившиеся абзацы.
 function changeRange(a,b){
   let i=0,tail=0;
   while(i<a.length&&i<b.length&&a[i]===b[i])i++;
   while(tail<a.length-i&&tail<b.length-i&&a[a.length-tail-1]===b[b.length-tail-1])tail++;
   if(i===a.length&&i===b.length)return null;
   // Общую границу выравниваем по словам и составным символам, включая эмодзи.
   const word=new Intl.Segmenter(undefined,{granularity:'word'});
   const previous=word.segment(a),next=word.segment(b);
   for(const [text,segments] of [[a,previous],[b,next]]){
     const u=segments.containing(i);
     if(u&&i>u.index)i=u.index;
     const v=segments.containing(text.length-tail);
     if(v&&text.length-tail>v.index)tail=Math.max(0,text.length-v.index-v.segment.length);
   }
   return {before:a.slice(0,i),old:a.slice(i,a.length-tail),now:b.slice(i,b.length-tail),after:a.slice(a.length-tail)};
 }
 async function recheck(r,back=null,restored=null){
   const {main,side,ticket}=spread('Сверка правки','revision recheck',back);
   main.append(eyebrow('Две правки одной записи'),storyTitle(r.title));
   const reply=await api('receipt',{id:r.id,reconcile:true});
   if(ticket!==pane)return;
   const {current,before,proposed,merged,method}=reply.comparison;
   function sample(value,title,cls){
     const delta=changeRange(before,value),wrap=node('div',null,'parallel '+cls),p=node('p',null,'deltaText');
     if(!delta)p.textContent=before;
     else{
       p.append(delta.before);
       if(delta.old)p.append(node('del',delta.old));
       if(delta.old&&delta.now)p.append(spanIcon('forward'));
       if(delta.now)p.append(node('ins',delta.now));
       p.append(delta.after);
     }
     const copyIt=act('copy','Скопировать · '+title,()=>copy(value));
     wrap.append(row(node('small',title),copyIt),p);
     main.append(wrap);
   }
   sample(current.markdown,'Опубликовано · '+stamp(current.received),'present');
   sample(proposed,'Ваша правка · '+stamp(r.created),'mine');
   const look=act('history','Сравнить исходную и действующую редакции',()=>editionDiff(
     {token:current.token},again,r.base,current.token));
   const original=act('document','Открыть исходный текст',()=>{
     const view=spread('Исходная редакция','recordBook documentBook',again);
     const original=node('article',null,'reading doc');original.innerHTML=reader.render(before);decorateDoc(original);
     view.main.append(eyebrow('До обеих правок'),storyTitle(r.title),original);
     view.side.append(eyebrow('Идентификатор редакции'),node('p',r.base,'bookQuote'),
       row(act('copy','Скопировать',()=>copy(before))));
   });
   main.append(row(original,look));
   const message={same:'Текст уже совпадает или остался прежним.',simple:'Проверьте текст перед отправкой.',
     git:'Git совместил изменения в разных строках. Проверьте результат.',
     manual:'Правки пересекаются. Здесь опубликованный текст. Исправьте его или перенесите свой вариант.'}[method];
   side.append(eyebrow('Черновик'),storyTitle(current.title===r.title?'Итоговый текст':current.title),node('p',message,'operationNote'));
   const area=node('textarea');area.value=restored?.input??merged??current.markdown;
   area.setAttribute('aria-label','Совмещённый текст');area.rows=4;
   const field=node('div',null,'editComparison'),after=node('div',null,'afterEdit');
   after.append(area);field.append(after);side.append(field);
   const again=()=>recheck(r,null,{input:area.value});
   const take=(value)=>{
     area.select();
     area.setRangeText(value,0,area.value.length,'end');
     area.dispatchEvent(new Event('input'));
     area.focus();
   };
   const submit=btn('Проверить',async()=>{
     const request={op:'edit',project:r.project,base:current.token,parent:r.id,title:current.title,
       tags:[...new Set([...(current.tags||[]),...(r.tags||[])])],
       links:r.links||[],markdown:area.value.trim()};
     const preview=await api('change',request);
     if(ticket!==pane)return;
     showProposal(preview,request,again);
   },'primary');
   submit.append(spanIcon('forward'));
   const controls=row(act('forward','Перенести мой вариант в поле',()=>take(proposed)),
     act('history','Вернуть опубликованный текст',()=>take(current.markdown)));
   if(method==='git')controls.append(act('branch','Вернуть совмещённый текст',()=>take(merged)));
   controls.append(submit);
   const update=()=>{submit.disabled=!current.editable||!area.value.trim()||area.value.trim()===current.markdown.trim();};
   area.addEventListener('input',update);update();side.append(controls);drift(main);drift(side,85);
 }
 async function reviewChange(approval=null,choice=settings.gpt?.edits){
   const markdown=changeText.value.trim();
   if(!markdown){text.focus();return;}
   if(uploadCount||action('search').disabled)return;
   const saveProject=project.id,context=editTarget?.token;
   const request={edits:settings.edits,gpt:{edits:choice},approval,project:saveProject,base:context,implicit:!!editTarget?.implicit,markdown,links,editable:writeAllowed,...(changeTags===null?{}:{tags:changeTags})};
   if(branch){request.parent=branch.id;request.parentKind=branch.kind;}
   const send=action('search');
   send.disabled=true;compose.setAttribute('aria-busy','true');
   let preview;
   try{preview=await api('change',request);}
   finally{send.disabled=false;compose.removeAttribute('aria-busy');}
   if(saveProject!==project.id||!changing||markdown!==changeText.value.trim()||context!==editTarget?.token)return;
   if(preview.offer){
     const offer=preview.offer;
     const ticket=show('Подготовить правку через GPT?','wide packetSheet');
     return renderApproval(offer,async action=>{
       if(ticket!==pane)return;
       close();
       if(action==='decline'){changeText.focus();return notice('Текст остался на устройстве. Укажите точную замену в кавычках.');}
       if(markdown!==changeText.value.trim()||context!==editTarget?.token||saveProject!==project.id)return;
       return reviewChange({key:offer.key,digest:offer.digest},offer.choice);
     },async choice=>{
       const next=await api('change',{...request,approval:null,gpt:{edits:choice},replaceOffer:offer.key});
       if(!next.offer||next.offer.prompt!==offer.prompt)throw Error('Данные изменились. Откройте предложение ещё раз.');
       Object.assign(offer,next.offer);
     });
   }
   if(preview.clarify){
     if(preview.clarify.includes('защищена')&&context){
       const target=(await api('targets')).items.find(t=>t.token===context);
       if(target&&project.id===saveProject)return protectedView(target);
     }
     if(preview.candidates?.length)return pickTarget('target',preview.candidates,true);
     return notice(preview.clarify,6500);
   }
   showProposal(preview,request);
 }
 function showProposal(preview,request,returnTo=null){
   const saveProject=request.project,markdown=request.markdown;
   const {op,base,object,scope}=preview;
   const removing=op==='delete',adding=op==='add';
   const {main,side,ticket}=spread('Проверка изменения','revision',returnTo);
   main.append(eyebrow(project.title+' / Проверка'),storyTitle(removing?'Снять с публикации?':adding?'Запомнить':'Новая редакция'));
   if(preview.model)main.append(node('p',(preview.model==='chatgpt'?'Предложение '+controls.modelLine(preview.choice)+'.':'Предложение локальной модели.')+' Сверьте текст перед отправкой.','operationNote'));
   if(removing)main.append(node('p','Запись исчезнет из текущего поиска. В истории останется её прежняя версия.','operationNote'));
   const name=node('textarea');name.rows=1;name.setAttribute('aria-label','Заголовок');name.maxLength=160;
   const auto=adding&&preview.markdown.trimStart().startsWith(preview.title.replace(/(?:…|\.{3})$/u,''));
   name.value=auto?'':preview.title;name.placeholder=auto?'Название по первой строке':'Название';
   name.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();contents.focus();}});
   name.addEventListener('input',()=>{if(/[\r\n]/.test(name.value))name.value=name.value.replace(/\s*[\r\n]+\s*/g,' ');});
   name.className='revisionTitle';name.readOnly=removing;main.append(name);
   const contents=node('textarea'),before=node('div',null,'beforeEdit'),comparison=node('div',null,'editComparison');
   contents.value=preview.markdown;contents.readOnly=removing;contents.setAttribute('aria-label','Текст записи');
   contents.rows=Math.min(9,Math.max(3,contents.value.split('\n').length+1));
   before.hidden=adding||preview.previous==null;
   if(!before.hidden){
     const line=node('p',null,'deltaText');
     if(removing){
       line.textContent=preview.previous;
       before.append(node('small','Снимается с публикации'),line);
     }else{
       const caption=node('small','Изменения');
       const showMore=act('enlarge','Показать весь текст',()=>{
         expanded=!expanded;navIcon(showMore,expanded?'shrink':'enlarge',expanded?'Свернуть':'Показать весь текст');showMore.setAttribute('aria-pressed',String(expanded));paint();
       });
       const head=node('div',null,'deltaLine');head.append(caption,showMore);before.append(head,line);
       let expanded=false;
       const paint=()=>{
         const delta=changeRange(preview.previous,contents.value.trim());
         caption.textContent=!delta?'Текст без изменений':delta.old&&delta.now?'Замена':delta.old?'Удаление фрагмента':'Дополнение';
         line.replaceChildren();
         showMore.hidden=!delta||delta.before.length+delta.after.length<226;
         const short=!expanded&&!showMore.hidden;
         if(!delta){line.textContent=preview.previous;return;}
         const {before:start,after:end}=delta;
         const clip=short&&start.length>100?start.slice(-98).replace(/^\S{0,26}\s/u,''):'';
         const rest=short&&end.length>124?end.slice(0,122).replace(/\s\S{0,26}$/u,''):'';
         if(clip)line.append('… ',clip);else line.append(start);
         if(delta.old)line.append(node('del',delta.old));
         if(delta.old&&delta.now)line.append(spanIcon('forward'));
         if(delta.now)line.append(node('ins',delta.now));
         if(rest)line.append(rest,' …');else line.append(end);
       };
       let frame;
       contents.addEventListener('input',()=>{
         cancelAnimationFrame(frame);frame=requestAnimationFrame(paint);
       });
       paint();
     }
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
   let allow,tagControl;
   if(!removing){
     const inner=node('div',null,'mm');
     const line=place('tag','Метки','Добавить метку',inner);
     tagControl=controls.chips(preview.tags||[],[project.title],tags=>{
       line.querySelector('summary small').textContent=tags.map(x=>x.replaceAll('-',' ')).join(' · ')||'Добавить метку';
     });
     inner.append(tagControl.box);
   }
   if(adding){
     allow=input('Разрешить дальнейшие правки',writeAllowed,'checkbox');
     const pref=place('lock','Доступ',writeAllowed?'Правки с сохранением версий':'Только чтение',allow.parentElement);
     const label=pref.querySelector('small');
     allow.addEventListener('change',()=>{label.textContent=allow.checked?'Правки с сохранением версий':'Только чтение';});
   }else{
     place('clock','Исходная редакция','Останется в истории',base||'');
   }
   if(preview.attachments.length)place('photo','Вложения','Копии в открытой очереди',preview.attachments.join(' · ')).open=true;
   const priority=priorityPicker(side);
   const confirm=btn(removing?'Снять с публикации':'В очередь',async()=>{
     if(confirm.disabled||saveProject!==project.id)return;
     confirm.disabled=true;
     try{
       const sent=await api('change',{...request,approval:undefined,gpt:undefined,proposedBy:preview.choice,op,base,title:name.value.trim(),markdown:contents.value.trim(),scope,object,
         priority:priority(),tags:tagControl?.read()||[],editable:allow?.checked||false,confirm:true,confirmToken:base});
       if(project.id!==saveProject)return;
       close();
       if(!returnTo){
         if(markdown===changeText.value.trim())changeText.value='';
         editTarget=null;links=[];changeTags=null;writeAllowed=true;branch=null;syncMode();updateDraft();
       }
       clearTimeout(poll);
       history.pushState(null,'',location.pathname+'#edit-'+sent.id);
       await showGraph(sent.id);
     }finally{confirm.disabled=false;}
   },removing?'warn':'primary');
   confirm.append(spanIcon(removing?'tray':'send'));
   const actions=row(act('left','Вернуться к черновику',()=>{
     if(returnTo)return action('back').click();
     close();changeText.focus();
   }));
   if(!removing)actions.append(act('pencil','Перейти к тексту',()=>{contents.focus();contents.setSelectionRange(contents.value.length,contents.value.length);}));
   actions.append(confirm);side.append(actions);drift(main);drift(side,85);
 }

 function queue(state=null){
   const {make,text:word,button,field,mark,toggle,chips}=controls;
   const box=controls.begin('В очередь на разбор','mmIntake');
   const token=pane;
   const date=new Date().toISOString().slice(0,10),initial=state||{entries:[],text:selectedText(),tags:[date],scope:project.scope,object:'',kind:'данные',sealed:false};
   let entries=[...initial.entries],sealed=initial.sealed;
   const picker=field('Файлы','','file');picker.multiple=true;picker.hidden=true;
   const choose=button('Выбрать файлы',()=>picker.click(),'mmZone','upload');
   choose.append(make('mmWords',word('Файлы для разбора'),word('Перетащите сюда или выберите','mmHelp')),mark('plus'));
   const fileList=make('mmFiles'),eligible=make('mmSuggestions');
   const note=field('Что сохранить и с чем связать',initial.text,'textarea');note.rows=2;
   note.setAttribute('aria-label','Пометка');
   const add=parts=>{
     for(const a of parts){
       if(!a.size){notice('Пустой файл · '+a.name);continue;}
       if(!entries.some(item=>item.name===a.name&&item.size===a.size&&item.lastModified===a.lastModified))entries.push(a instanceof File?{name:a.name,file:a,size:a.size,lastModified:a.lastModified}:a);
     }
     draw();
   };
   picker.addEventListener('change',()=>{add([...picker.files]);picker.value='';});
   for(const event of ['dragenter','dragover','dragleave','drop'])box.addEventListener(event,e=>{
     if(!e.dataTransfer.types.includes('Files'))return;
     e.stopPropagation();e.preventDefault();
     choose.classList.toggle('over',event==='dragenter'||event==='dragover');
     if(event==='drop')add([...e.dataTransfer.files]);
   });
   note.addEventListener('paste',e=>{const files=[...e.clipboardData.files];if(files.length){e.preventDefault();add(files);}});
   function draw(){
     fileList.replaceChildren();eligible.replaceChildren();
     for(const [index,f] of entries.entries()){
       let thumb=mark('document');
       if(f.file&&/^image\/(?:png|jpeg|webp|gif|bmp)$/i.test(f.file.type)){
         thumb=node('img');thumb.alt=f.name;
         const url=URL.createObjectURL(f.file);
         thumb.onload=thumb.onerror=()=>URL.revokeObjectURL(url);thumb.src=url;
       }
       const meta=make('mmWords',word(f.name),word(fmt(f.size)+' байт','mmHelp'));
       fileList.append(make('mmFile',thumb,meta,button('Убрать '+f.name,()=>{entries.splice(index,1);draw();},'mmSoft','close')));
     }
     for(const [id,f] of locals){
       if(f.owner!==project.id||entries.some(i=>i.id===id)||eligible.childElementCount>=4)continue;
       eligible.append(button(f.name,()=>add([{id,name:f.name,size:f.offset,lastModified:id}]),'mmAddTag','plus',true));
     }
     fileList.hidden=!entries.length;eligible.hidden=!eligible.childElementCount;choose.classList.toggle('has',!!entries.length);
   }
   const extra=node('details',null,'mmParcel'),head=node('summary');
   head.append(mark('file'),word(project.title),mark('chevron'));
   const scope=field('Область',initial.scope),object=field('Имя объекта',initial.object);
   scope.maxLength=24;object.maxLength=36;
   const kind=node('select');kind.setAttribute('aria-label','Тип материала');
   for(const name of ['данные','проект','набор','образец','правило','навык','источник','метка','связь'])kind.add(new Option(name,name));
   kind.value=initial.kind;
   const route=(title,field)=>make('mmLine mmRoute',word(title,'mmHelp'),field);
   extra.append(head,route('Тип',kind),route('Раздел',scope),route('Объект',object));
   const control=chips(initial.tags,[project.scope,date,...(changeTags||[])],()=>{},true);
   const privateInfo=make('mmWords',word('Закрытая передача'),word('age шифрует содержимое до передачи. Имя и метки не публикуются. Номер, время, размер и приоритет видны службе.','mmHelp'));
   const privacy=toggle('Зашифровать',info.canSeal?'Для получателя хранилища':'Получатель не настроен',sealed,v=>{sealed=v;privacyView();},!info.canSeal);
   const privacyView=()=>{privateInfo.hidden=!sealed;extra.hidden=control.box.hidden=sealed;box.dataset.private=String(sealed);};
   box.append(picker,choose,fileList,eligible,make('mmExactShare',mark('pencil'),note),extra,control.box,privateInfo,privacy);
   const slug=s=>String(s||'').trim().normalize('NFC').replace(/[^а-яёa-z0-9-]+/ig,'-').replace(/^-+/,'').slice(0,36).replace(/-+$/,'');
   const review=()=>{
     const current={entries:entries.map(f=>f instanceof File?{file:f,size:f.size,lastModified:f.lastModified,name:f.name}:f),
       text:note.value.trim(),tags:sealed?[]:control.read(),scope:scope.value.trim(),object:object.value.trim(),kind:kind.value,sealed};
     if(!current.text&&!entries.length){toNote();throw Error('Напишите пометку или выберите файл.');}
     if(!sealed&&(!/^[а-яёa-z0-9-]{1,24}$/i.test(current.scope)||current.object&&!/^[а-яёa-z0-9-]{1,36}$/i.test(current.object))){
       extra.open=true;throw Error('Для области и объекта используйте буквы, цифры и дефис.');
     }
     if(!sealed&&!current.tags.length)current.tags=[date];
     const items=[...current.entries];
     if(current.text)items.push({note:current.text,name:short(compact(current.text),82),size:new Blob([current.text]).size});
     const tag=current.tags.join('+'),single=slug(current.entries[0]?.name?.replace(/\.[^.]+$/,''))||'Материал';
     const parcels=items.map((item,n)=>{
       const base=current.object||(!item.note?slug(item.name.replace(/\.[^.]+$/,'')):current.entries.length===1?single:slug(item.name))||'Запись';
       const object=current.entries.length>1&&(current.object||!slug(item.name))?base.slice(0,28)+'-'+(n+1):base;
       const kind=item.note&&(current.entries.length||current.kind==='данные')?'метка':current.kind;
       return {...item,object,kind,scope:current.scope,tag};
     });
     const distinct=new Set();
     for(const [i,t] of parcels.entries()){
       let k=t.kind+'/'+t.object,n=1;
       while(distinct.has(k)){t.object=t.object.slice(0,27)+'-'+(i+1)+'-'+n++;k=t.kind+'/'+t.object;}
       distinct.add(k);
     }
     intakePlan(current,parcels);
   };
   const toNote=()=>note.focus({preventScroll:true});
   const go=controls.commit(box,'Проверить передачу',review,'Исходные файлы останутся на месте','forward');
   controls.enter(note,go,true);privacyView();draw();
   if(token===pane&&initial.text)toNote();
 }
 function intakePlan(state,items){
   const {main,side,ticket}=spread('Передача','intakePreview historyBook',()=>queue(state));
   const results=[];
   main.append(eyebrow(project.title),storyTitle('Проверить передачу'),node('p',state.sealed?'Пакеты age · отдельно для каждого материала':
     'Открытые копии · '+state.tags.join(' · '),'bookQuote'));
   const files=node('div',null,'mm mmOutgoing');main.append(files);
   for(const a of items){
     const meta=node('div',null,'mmWords');
     meta.append(node('span',a.name),node('small',state.sealed?fmt(a.size)+' байт':[a.kind,a.scope,a.object].join(' / ')));
     const line=node('div',null,'mmFile');line.append(spanIcon(a.note?'pencil':'document'),meta,spanIcon('clock'));files.append(line);
   }
   side.append(eyebrow('Очередь'),storyTitle(state.sealed?'Закрытый пакет':'Разбор материалов'),
     node('p',state.sealed?'В очереди будет зашифрованная копия без имени файла и текста. Время, размер, номер и приоритет остаются видимыми.':
       'Служба разбирает каждое поступление отдельно. Статус можно проверить в истории проекта.','bookQuote'));
   const status=node('small',items.length+' '+plural(items.length,['материал','материала','материалов'])+' · '+fmt(items.reduce((s,t)=>s+t.size,0))+' байт');side.append(status);
   const selectedProject=project.id,parent=branch?.id,parentKind=branch?.kind;
   const priority=state.sealed&&!info.tickets?.sealed?()=>undefined:priorityPicker(side);
   const send=btn('В очередь',async()=>{
     if(send.disabled||ticket!==pane||project.id!==selectedProject)return;
     send.disabled=true;
     let ok=false;
     try{
       for(let i=results.length;i<items.length;i++){
         const a=items[i];let temp=null;
         status.textContent='Передача '+(i+1)+' из '+items.length;
         try{
           const p={confirm:true,priority:priority(),project:selectedProject,parent,parentKind,kind:a.kind,scope:a.scope,object:a.object,tag:a.tag,title:a.name,sealed:state.sealed};
           if(a.note)p.note=a.note;else if(a.id)p.file=a.id;else{temp=await upload(a.file,'private');p.file=temp.id;}
           const entry=await api('queue',p);results.push(entry);
           files.children[i]?.lastChild?.replaceWith(spanIcon('check'));
         }finally{if(temp)await api('erase',{id:temp.id});}
       }
       ok=true;
       if(ticket!==pane){notice('Передано · '+results.length);return;}
       trail=[];
       if(results.length===1)return receiptView(await api('receipt',{id:results[0].id}));
       return showHistory({filter:'intake'});
     }finally{
       if(!ok){send.disabled=false;status.textContent='Передано '+results.length+' из '+items.length+'. Повтор продолжит с первого непереданного.';}
     }
   },'primary');
   send.append(spanIcon('send'));side.append(row(act('left','Вернуться к материалам',()=>queue(state)),send));
 }
 function intakeReceipt(r,{main,side}){
   const closed=r.sealed,hit=r.publication,review=r.stage==='review';
   const confirmed=closed&&r.ticket?.stage==='done';
   sealView(main,closed?'lock':review?'alert':hit?'check':'tray',review?'warn':hit||confirmed?'ok':'pending');
   const message=review?'Нужна проверка':closed?(confirmed?'Хранилище приняло пакет':'Зашифровано и передано'):hit?'В хранилище':ticketCaption(r)||'В очереди';
   const where=hit?[hit.scope,hit.object].filter(Boolean).join(' / '):'';
   const kind=({метка:'Пометка',связь:'Связь',образец:'Образец',навык:'Навык',правило:'Правило',набор:'Набор',
     проект:'Проект',источник:'Источник',ветка:'Ветка'})[hit?.kind]||'Материал';
   side.append(eyebrow('Передача / '+project.title),storyTitle(message),node('p',r.title,'changeName'),
     node('p',closed?(review?'Архив отклонён. Проверьте квитанцию.':confirmed?'Проверена целостность зашифрованной копии. Содержимое доступно получателю с ключом.':
       'Сохранена местная квитанция. Подтверждения от хранилища пока нет.'):
       r.ticket?.stage==='invalid'?'Материал не попал в библиотеку.':hit?(review?'Оригинал сохранён. Нужна проверка формата.':kind+' · '+where):
       'Обработка выполняется отдельно. Зафиксирована отправка копии.','bookQuote'));
   ticketTrail(side,r);
   const tools=row(act('network','На полотне',()=>showInBoard(r.id),'primary'),
     act('copy','Копировать квитанцию',()=>copy(JSON.stringify(r,null,2))),act('tray','Все передачи',()=>showHistory({filter:'intake'})));
   if(hit)tools.prepend(act('history','История версий',()=>versionsView({token:hit.token},()=>receiptView(r))));
   if(hit)tools.prepend(act('document','Открыть принятую редакцию',async()=>{
     const owner=pane,entries=await catalogue({token:hit.token},owner);
     if(owner!==pane)return;
     const item=entries?.find(x=>x.token===hit.token),back=()=>receiptView(r);
     if(!item?.keys?.length)return versionsView({token:hit.token},back);
     return editionBody(item,item.keys.includes('text')?'text':item.keys[0],back);
   }));
   side.append(node('small',stamp(hit?.received||r.created)),tools);
 }
 async function reviewBranch(){
   const active=project.id,{main,side,ticket}=spread('Вся ветка','branchBook');
   const targets=(await api('targets')).items;
   if(ticket!==pane||active!==project.id)return;
   const editable=targets.filter(t=>t.managed&&t.editable);
   const scopes=[...new Set(editable.map(t=>t.scope))].sort((a,b)=>a.localeCompare(b,'ru'));
   main.append(eyebrow(project.title),storyTitle('Вся ветка'));
   if(!scopes.length){
     main.append(node('p','Пока нет записей с разрешением на правку.','bookQuote'));
     side.append(node('p','В новой записи откройте доступ для дальнейших правок. Она появится здесь после публикации.','bookQuote'),
       row(act('pencil','К полю изменения',()=>{close();changeText.focus();},'primary')));
     return;
   }
   const start=editable.find(t=>t.token===editTarget?.token)?.scope||(scopes.includes(project.scope)?project.scope:scopes[0]);
   const scope=input('Область',start,'text',Object.fromEntries(scopes.map(s=>[s,s.replaceAll('-',' ')])));
   const tag=input('Общая метка'),find=input('Точная строка'),replacement=input('Замена');
   const fields=node('div',null,'branchFields');
   tag.maxLength=48;tag.placeholder='Связать записи одной меткой';find.placeholder='Что заменить';replacement.placeholder='Новый фрагмент';
   for(const f of [scope,tag,find,replacement])fields.append(f.parentElement);
   const status=node('p',null,'bookQuote');status.setAttribute('aria-live','polite');
   const priority=priorityPicker(main);
   main.insertBefore(fields,main.querySelector('.ticketPicker'));
   const preview=act('eye','Сверить изменения',async()=>{
     const data=request(),revision=++generation;
     preview.disabled=true;
     try{
       const approved=await api('branch',data);
       if(ticket!==pane||revision!==generation)return;
       ready=approved.changed?{...data,revision:approved.revision,confirm:true}:null;
       view(approved.items);
       status.textContent=approved.changed?'Изменится '+approved.changed+' из '+approved.total+'. Все отмеченные записи получат версию в одном пакете.':'Совпадений для изменения нет.';
       submit.hidden=!ready;
       if(ready)submit.focus({preventScroll:true});
     }finally{if(revision===generation)preview.disabled=false;}
   });
   const submit=act('send','Передать ветку в очередь',async()=>{
     if(!ready||active!==project.id||submit.disabled)return;
     submit.disabled=true;
     try{
       const job=await api('branch',ready);
       ready=null;
       if(active!==project.id||ticket!==pane)return;
       close();clearTimeout(poll);
       history.pushState(null,'',location.pathname+'#edit-'+job.id);
       await showGraph(job.id);
     }finally{submit.disabled=false;}
   },'primary');
   const heading=eyebrow(''),list=node('div',null,'branchList');
   side.append(heading,list);
   main.append(row(preview,submit,status));
   let ready=null,generation=0;
   function request(){
     return {project:active,scope:scope.value,tag:tag.value.trim(),find:find.value,replace:replacement.value,priority:priority()};
   }
   function view(records){
     const total=targets.filter(t=>t.managed&&t.scope===scope.value).length;
     heading.textContent=records.length+' '+plural(records.length,['запись','записи','записей'])+' · только чтение '+(total-records.length);
     list.replaceChildren();
     for(const [i,r] of records.entries()){
       const entry=node('section',null,'branchLeaf'),line=node('div');
       line.append(spanIcon(r.changed?'check':'document'),node('strong',r.title));
       entry.dataset.changed=String(!!r.changed);entry.append(line);
       if(r.before!=null&&r.before!==r.after){
         const delta=changeRange(r.before,r.after),line=node('p',null,'branchDifference');
         line.append(delta.before);
         if(delta.old)line.append(node('del',delta.old));
         if(delta.now)line.append(node('ins',delta.now));
         line.append(delta.after);entry.append(line);
       }
       if(r.tags?.length)entry.append(node('small',r.tags.join(' · ')));
       list.append(entry);
       if(!reduce.matches&&i<11)entry.animate([{opacity:0,transform:'translateY(5px)'},{opacity:1,transform:'none'}],{duration:250,delay:i*24,fill:'backwards'});
     }
   }
   function invalidate(){
     ready=null;generation++;submit.hidden=true;
     status.textContent='Задайте метку или замену. Сначала проверьте результат.';
     replacement.disabled=!find.value;preview.disabled=!find.value&&!tag.value.trim();
     view(editable.filter(t=>t.scope===scope.value));
   }
   fields.addEventListener('input',invalidate);
   main.querySelector('.ticketPicker')?.addEventListener('click',invalidate);
   main.querySelector('.ticketPicker')?.addEventListener('keydown',event=>{if(event.key.startsWith('Arrow'))invalidate();});
   invalidate();
 }
 async function option(key){
   const value=selectedText().trim();closeMenus();
   if(menu.contains(document.activeElement))add.focus({preventScroll:true});
   if(key==='follow'){
     const b=branchHere();if(b)return follow(b);
     notice('Выберите вопрос, ответ или правку на полотне.');return;
   }
   if(key==='batch')return reviewBranch();
   if(key==='link'||key==='target')return pickTarget(key);
   if(key==='file'||key==='query')return writing.picker(key,s=>insert(s));
   if(key==='url')return controls.link(value,changing);
   if(key==='queue')return queue();
   if(key==='scope')return controls.area(value);
   if(key==='exact')return controls.exact(selectedText());
   if(key==='date')return controls.dates();
   if(key==='web'){
     const all=!value&&text.value.trim().length<=1800&&!/(?:atlas|web|rx|exact):/i.test(text.value);
     if(all)selection=[0,text.value.length];
     return controls.web(all?text.value.trim():value);
   }
   if(key==='tags'){
     const origin=project.id,targets=(await api('targets')).items;
     if(origin!==project.id||!changing)return;
     const current=targets.find(t=>t.token===editTarget?.token);
     return controls.tags(changeTags??current?.tags??[],[project.title,...targets.flatMap(t=>t.tags||[])],v=>{changeTags=v;syncMode();});
   }
   if(key==='access'){
     if(editTarget)return notice('Права существующей записи задаются в хранилище.');
     return controls.access(writeAllowed,v=>{writeAllowed=v;syncMode();});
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
   if(preparing&&key!=='search')await initialized;
   if(key!=='menu'&&key!=='memory')closeMenus();
   switch(key){
     case 'project':return chooseProject();
     case 'binding':
       if(changing){if(!editTarget)return pickTarget('link');editTarget=null;syncMode();return;}
       branch=null;syncMode();return;
     case 'shift':return shiftField();
     case 'history':return showHistory();
     case 'journal':return showJournal();
     case 'bridge':case 'bridgeHelp':return controls.webBridge();
     case 'home':return navigate('');
     case 'search':return search();
     case 'menu':{
       const on=menu.hidden;
       syncMode();
       selection=currentRange();closeMenus();menu.hidden=!on;add.setAttribute('aria-expanded',String(on));
       if(on){menu.scrollTop=0;fitTools();menu.querySelector('button:not([hidden])')?.focus({preventScroll:true});}
       else text.focus({preventScroll:true});
       break;
     }
     case 'editor':selection=currentRange();return showEditor();
     case 'memory':{
       const on=host.hidden;closeMenus();host.hidden=!on;memory.setAttribute('aria-expanded',String(on));
       if(on)preferences.check();break;
     }
     case 'library':return libraryView();
     case 'versions':return versionsView();
     case 'storage':{
       const addr=storageURL();
       if(addr){record('storage');window.open(addr,'_blank','noopener,noreferrer');}
       else{action('storage').hidden=true;notice('Ссылка на хранилище больше не задана.');}break;
     }
     case 'deliveries':return showHistory({filter:'intake'});
     case 'device':return deviceContext();
     case 'settings':return preferences.open();
     case 'how':return preferences.how(session.id,data);
     case 'open':return sourceView.active?readEntry(sourceView.active):showDoc();
     case 'copyUrl':if(sourceView.active?.href)return copy(sourceView.active.href);break;
     case 'proof':if(sourceView.active)return sourceView.clear();return proof();
     case 'passes':return passBook(session.id);
     case 'rows':return matchedRows(session.id,data);
     case 'answerMap':return showGraph(session?.id);
     case 'map':{
       const x=sourceView.active;
       return x&&session?showInBoard(session.id,x.card,x.web?{url:x.src.url||x.src.name}:x.part):showGraph(session?.id);
     }
     case 'unmap':return openActivity();
     case 'fit':if(graphView){graphView.fit();record('fit');}break;
     case 'organize':if(graphView){graphView.organize();record('organize');}break;
     case 'zoomReset':graphView?.zoom(1);break;
     case 'zoomIn':case 'zoomOut':if(graphView)graphView.zoom(graphView.cy.zoom()*(key==='zoomIn'?1.35:1/1.35));break;
     case 'back':if(trail.length)return trail.pop()();break;
     case 'close':return close();
   }
 }
 view.addEventListener('click',e=>{
   const b=e.target.closest('button');
   if(e.target===layer){close();return;}
   if(b?.hasAttribute('data-mode')){hideTip();switchMode(Number(b.dataset.mode));return;}
   if(b?.hasAttribute('data-add')){safe(()=>option(b.dataset.add));return;}
   if(b?.dataset.key){safe(()=>go(b.dataset.key));return;}
   if(!e.target.closest('.hostInfo,.panel'))closeMenus();
 });
 document.addEventListener('keydown',e=>{
   if(e.defaultPrevented||e.isComposing)return;
   if(!preparing&&layer.hidden&&(e.ctrlKey||e.metaKey)&&e.code==='Comma'){
     e.preventDefault();preferences.open();return;
   }
   if(!preparing&&e.altKey&&!e.ctrlKey&&!e.metaKey&&e.code==='KeyJ'&&(layer.hidden||journalScreen)){
     e.preventDefault();if(journalScreen)journalScreen.focus();else showJournal();return;
   }
   if(journalScreen&&e.key==='Escape'&&journalScreen.back()){e.preventDefault();return;}
   if(e.altKey&&!preparing&&layer.hidden&&['ArrowRight','ArrowLeft'].includes(e.key)){e.preventDefault();shiftField(e.key==='ArrowRight');return;}
   if(e.key==='Escape'){
     if(!menu.hidden){closeMenus();text.focus({preventScroll:true});return;}
     if(activity.open){activity.hide();return;}
     if(!layer.hidden&&paper.classList.contains('folioFull')){paper.querySelector('.folioTray [aria-label="Вернуть разворот"]')?.click();return;}
     if(!layer.hidden){if(trail.length)safe(trail.pop());else close();}
     else if(mapRequest&&session&&!graphView){mapRequest.controller.abort();mapRequest=null;boardReady++;finishOpening();}
     else if(!menu.hidden||!host.hidden){closeMenus();text.focus();}
     else if(graphView&&!ins.hidden){boardFocus=null;ins.hidden=true;graphView.clear();}
     else if(graphView)openActivity();
     else if(overview?.escape())return;
     else if(sourceView.active)sourceView.clear();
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
 surface.setAttribute('aria-busy','true');
 const initialized=safe(async()=>{
   info=await api('info');
   for(const [k,r] of Object.entries(info.search?.book||{})){
     if(k==='chatgpt'||k==='brave')continue;
     const method=r.tab?'с вкладкой':r.label||({browser:'браузер',direct:'напрямую',api:'API',feed:'лента',strict:'исключения'})[r.kind];
     providerNames[k]=r.name+(r.ai&&!r.mode&&!r.name.includes('ИИ')?' с ИИ':'')+(method?' · '+method:'');
   }
   registry=info.projects;
   action('storage').hidden=!storageURL();
   const hasBridge=Object.values(info.search?.book||{}).some(r=>r.kind==='browser');
   action('bridge').hidden=action('bridgeHelp').hidden=!hasBridge;
   if(hasBridge&&!new URL(location.href).searchParams.has('bridge')){
     controls.bridgeStatus().catch(()=>bridgeState(null));
   }
   await adoptProject(registry.current);
   if(choice<0&&modes.includes(info.mode))selectMode(modes.indexOf(info.mode),false);
   settings={semantic:!!info.semantic&&stored('semantic')!=='false',assistant:!!info.assistant&&stored('assistant')!=='false'};
   for(const k of ['engine','retrieval','vision','edits','webRoute']){
     const x=stored(k);
     if((k==='engine'?['chatgpt','local','extract']:['local','off','chatgpt']).includes(x))settings[k]=x;
   }
   try{const choices=JSON.parse(stored('model-choices'));if(choices&&typeof choices==='object')settings.gpt=choices;}catch{}
   if(settings.engine==='local'&&!info.assistant)settings.engine='extract';
   if(settings.engine)settings.assistant=settings.engine!=='extract';
   if(settings.retrieval)settings.semantic=settings.retrieval!=='off';
   preferences.init();
   syncMode();
   const entry=new URL(location.href);
   if(!entry.hash&&['settings','status','journal','bridge'].some(k=>entry.searchParams.has(k))){
     // Панель можно открыть сразу. Загружаем карту после выхода, если остались в этом проекте.
     deferredBoard=project.id;document.title=project.title+' · Атлас';
   }else{
     const painting=restore(location.hash.slice(1));
     if(!entry.hash){preparing=false;surface.removeAttribute('aria-busy');}
     await painting;
   }
   if(entry.searchParams.has('settings')||entry.searchParams.has('status')){
     const tab=entry.searchParams.has('status')?'state':entry.searchParams.get('settings');
     entry.searchParams.delete('settings');entry.searchParams.delete('status');history.replaceState(history.state,'',entry);
     if(layer.hidden)preferences.open(tab);
   }else if(entry.searchParams.has('journal')){
     entry.searchParams.delete('journal');history.replaceState(history.state,'',entry);
     if(layer.hidden)showJournal();
   }else if(entry.searchParams.has('bridge')){
     entry.searchParams.delete('bridge');history.replaceState(history.state,'',entry);
     if(layer.hidden)controls.webBridge();
   }
 }).finally(()=>{
   preparing=false;
   surface.removeAttribute('aria-busy');
   if(project)updateDraft();
 });
})();
