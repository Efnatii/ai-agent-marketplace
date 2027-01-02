'use strict';
function AtlasJournal({body,node,btn,act,spanIcon,api,copy,notice,statuses,providerNames,state,openEvent,live}){
  const dict={
    kinds:{query:'Запрос',web:'Веб-поиск',change:'Правка',transfer:'Передача',version:'Редакция',project:'Проект',system:'Система',view:'Интерфейс',read:'Чтение'},
    ops:{submit:'Передача',add:'Добавление',edit:'Изменение',delete:'Удаление'},
    engines:{extract:'Выдержки',local:'Локальная модель',chatgpt:'ChatGPT'},providers:providerNames,
    stages:{...statuses,created:'Создано',indexed:'В индексе',sent:'Передано',sealed:'Зашифровано',waiting:'В очереди',
      processing:'Обработка',paused:'Уступил срочной заявке',resumed:'Обработка продолжена',retry:'Ожидает повтора',
      published:'Обновлён каталог', 'ai-error':'Неполный разбор модели',
      prepared:'Файл разобран',verified:'Архив проверен',processed:'Обработка завершена',duplicate:'Повтор без изменений',collision:'Повтор с другим содержимым отклонён',
      search:'Поиск',web:'Интернет',read:'Чтение',prepare:'Подготовка',consent:'Ожидание решения',verify:'Проверка',
      preview:'Первые данные',skipped:'Без GPT',gpt_wait:'Очередь GPT',web_wait:'Очередь поиска',
      parts:'Разбиение',gpt:'ChatGPT',semantic:'Подбор по смыслу',semantic_wait:'Ожидание поиска',summary:'Сводка',
      summary_wait:'Ожидание модели',interrupted:'Прервано',invalid:'Ошибка формата',protected:'Защищено',conflict:'Конфликт'}
  };
  const sorts={at:'Время',title:'Событие',kind:'Тип',project:'Проект',stage:'Статус',ms:'Длительность'};
  const defaults={q:'',events:true,regex:false,sensitive:false,kind:'',project:'',status:'',from:'',to:'',sort:'at',asc:false};
  const f=state.filters??={...defaults};
  const stamp=(s,withDate=true,ms=false)=>{
    if(!s)return '—';
    const dt=new Date(s);
    const part=dt.toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit',second:'2-digit',...(ms?{fractionalSecondDigits:3}:{})});
    return (withDate?dt.toLocaleDateString('ru-RU',{day:'numeric',month:'short',year:'numeric'})+' · ':'')+part;
  };
  const duration=v=>!Number.isFinite(v)?'—':v<1000?v+' мс':v<60000?(v/1000).toLocaleString('ru',{maximumFractionDigits:2})+' с':
    Math.floor(v/60000)+' мин '+Math.floor(v/1000%60)+' с';
  const fmt=n=>n.toLocaleString('ru-RU');
  const block=(cls,tag='div',label)=>node(tag,label,cls);
  const pageSize=40;
  const ctrl=new AbortController();
  let worker,delay,timer,check,pending=false,waiting=false,seq=0,data=null,page=[],version='',finished=false,hardError=false;
  const active=()=>!finished&&live();
  const shell=block('eventLog','section'),tools=block('logTools'),search=block('logSearch'),filters=block('logFilters'),
    frame=block('logFrame'),left=block('logIndex'),header=block('logColumns'),list=block('logRows'),detail=block('logDetails','aside'),
    foot=block('logFooter'),count=block('logCount','span','Читаю журнал…'),error=block('logError','div'),warning=block('logWarning');
  shell.setAttribute('aria-label','События всех проектов');
  detail.setAttribute('aria-label','Подробности события');
  count.setAttribute('role','status');error.setAttribute('role','alert');error.hidden=warning.hidden=true;
  const query=block('logQuery','input');
  query.type='text';query.autocomplete='off';query.spellcheck=false;query.value=f.q;
  query.setAttribute('aria-label','Поиск по журналу');query.setAttribute('aria-describedby','logMessage');
  error.id='logMessage';
  const clear=act('close','Очистить поиск',()=>{query.value=f.q='';focus();update();},'logClear');
  const toggle=(k,label,meaning)=>{
    const b=btn(label,()=>{f[k]=!f[k];focus();update();},'logToggle');
    b.setAttribute('aria-label',meaning);b.dataset.hint=meaning;b.dataset.setting=k;return b;
  };
  const sensitive=toggle('sensitive','Aa','Учитывать регистр');
  const regex=toggle('regex','.*','Регулярное выражение');
  const reload=act('refresh','Обновить журнал',()=>read(true),'logRefresh');
  const reset=act('refresh','Сбросить все фильтры',()=>{
    Object.assign(f,defaults);state.selected='';dates.hidden=true;focus();update();
  },'logReset');
  reset.replaceChildren(spanIcon('close'));
  search.append(spanIcon('search'),query,clear,sensitive,regex);
  const select=(key,title,options)=>{
    const el=block('logSelect log-'+key,'select');el.setAttribute('aria-label',title);
    if(key!=='sort')el.add(new Option(title,''));
    for(const [k,v] of Object.entries(options))el.add(new Option(v,k));
    el.addEventListener('change',()=>{
      f[key]=el.value;
      if(key==='sort')f.asc=!['at','ms'].includes(f.sort);
      update();
    });
    return el;
  };
  const projects=select('project','Все проекты',{'@':'Вне проектов'});
  const types=select('kind','Все типы',{query:'Запросы',web:'Веб-поиск',change:'Правки',transfer:'Передачи',version:'Редакции',project:'Проекты',read:'Чтение',view:'Интерфейс',system:'Система'});
  const statusesBox=select('status','Все статусы',{error:'Ошибки',review:'Требуют внимания',working:'В работе',waiting:'В очереди',done:'Завершены',stopped:'Остановлены',past:'Прошедшие этапы'});
  const sort=select('sort','Сортировка',sorts);
  const flip=act('down','Поменять направление сортировки',()=>{f.asc=!f.asc;update();},'logFlip');
  const order=block('logOrder');order.append(sort,flip);
  const dates=block('logDates'),calendar=act('calendar','Период',()=>{dates.hidden=!dates.hidden;sync();},'logCalendar');
  dates.hidden=true;
  const date=(key,label)=>{
    const field=block('logDate','input'),wrap=node('label',label);
    field.type='date';field.setAttribute('aria-label',label);
    field.addEventListener('change',()=>{f[key]=field.value;update();});wrap.append(field);dates.append(wrap);
    return field;
  };
  const from=date('from','С'),to=date('to','По');
  const dateValue=d=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
  for(const [n,label] of [[1,'Сегодня'],[7,'7 дней'],[30,'30 дней'],[0,'Всё время']]){
    dates.append(btn(label,()=>{
      const d=new Date();f.to=n?dateValue(d):'';d.setDate(d.getDate()-n+1);f.from=n?dateValue(d):'';update();
    },'logPreset'));
  }
  filters.append(projects,types,statusesBox,calendar,reset);
  tools.append(search,filters,reload);
  for(const key of ['at','title','project','stage','ms']){
    const b=btn(sorts[key],()=>{f.asc=f.sort===key?!f.asc:!['at','ms'].includes(key);f.sort=key;update();},'logCol col-'+key);
    b.dataset.order=key;b.append(spanIcon('down'));header.append(b);
  }
  const prev=act('left','Предыдущая страница',()=>move(-1)),next=act('forward','Следующая страница',()=>move(1));
  const range=block('logPage','span'),steps=block('logPager');
  const density=act('layers','Показать этапы отдельными строками',()=>{f.events=!f.events;update();},'logPhases');
  const totals=block('logTotals');totals.append(density,count);
  steps.append(prev,range,next);foot.append(totals,order,steps);
  left.append(header,list,foot);frame.append(left,detail);shell.append(tools,dates,warning,error,frame);body.append(shell);
  function focus(){query.focus({preventScroll:true});}
  function sync(){
    if(query.value!==f.q)query.value=f.q;
    query.placeholder=f.regex?'Например, поиск|проверка':'Поиск по журналу';
    clear.hidden=!f.q;
    density.setAttribute('aria-pressed',String(f.events));
    density.dataset.hint=f.events?'Свернуть этапы по операциям':'Показать этапы отдельными строками';
    density.setAttribute('aria-label',density.dataset.hint);
    shell.classList.toggle('byPhase',f.events);
    if(!f.events&&f.status==='past')f.status='';
    statusesBox.querySelector('[value=past]').hidden=!f.events;
    sorts.ms=f.events?'От старта':'Длительность';
    sort.querySelector('[value=ms]').textContent=sorts.ms;
    header.querySelector('[data-order=ms]').firstChild.nodeValue=sorts.ms;
    for(const b of [regex,sensitive])b.setAttribute('aria-pressed',String(f[b.dataset.setting]));
    for(const [el,key] of [[projects,'project'],[types,'kind'],[statusesBox,'status'],[sort,'sort'],[from,'from'],[to,'to']]){
      el.value=f[key];el.classList.toggle('filtered',!!f[key]&&key!=='sort');
      if(el.options)el.title=el.selectedOptions[0]?.text||'';
    }
    flip.dataset.asc=String(f.asc);flip.dataset.hint=f.asc?'По возрастанию':'По убыванию';
    flip.setAttribute('aria-label',flip.dataset.hint+' · поменять порядок');
    for(const b of header.children){
      const key=b.dataset.order,selected=key===f.sort;
      b.setAttribute('aria-pressed',String(selected));b.dataset.asc=String(f.asc);
      b.setAttribute('aria-label',sorts[key]+(selected?', '+flip.dataset.hint.toLowerCase():''));
    }
    calendar.setAttribute('aria-expanded',String(!dates.hidden));
    calendar.setAttribute('aria-pressed',String(!!(f.from||f.to)));
    calendar.dataset.hint=f.from||f.to?(f.from||'…')+' — '+(f.to||'…'):'Период';
    reset.hidden=!Object.keys(defaults).some(k=>defaults[k]!==f[k]);
  }
  // У длинного заголовка в видимой части строки остаётся совпадение.
  const reveal=new ResizeObserver(entries=>{
    for(const {target:el} of entries){
      if(!el.clientWidth||!el.isConnected)continue;
      const match=el.querySelector('mark');if(!match)continue;
      el.scrollLeft=0;
      if(el.scrollWidth<=el.clientWidth)continue;
      const a=el.getBoundingClientRect(),b=match.getBoundingClientRect();
      if(b.right>a.right-9)el.scrollLeft=Math.max(0,b.left-a.left-Math.max(0,(a.width-b.width)*.42));
    }
  });
  const mark=(el,value,hit)=>{
    if(!hit||hit.text!==value||hit.range[0]===hit.range[1]){el.textContent=value||'';return;}
    const [a,b]=hit.range;
    el.append(value.slice(0,a),node('mark',value.slice(a,b)),value.slice(b));
  };
  const symbol=x=>x.stage==='sealed'?'lock':x.issue||x.group==='error'?'alert':
    ({web:'world',transfer:'tray',project:'file',version:'layers',query:x.pass>1?'answer':'search',change:'pencil',system:'tune',view:'fit',read:'document'})[x.kind]||'journal';
  function tile(x){
    const b=btn('',()=>pick(x,true),'logItem');
    b.dataset.keyId=x.key;b.dataset.status=x.group;
    const when=block('col-at','time'),day=block('logDay','span'),clock=block('logTime','span');
    if(x.at){
      when.dateTime=x.at;
      const d=new Date(x.at);
      day.textContent=d.toLocaleDateString('ru-RU',{day:'numeric',month:'short',...(d.getFullYear()===new Date().getFullYear()?{}:{year:'2-digit'})});
    }
    clock.textContent=(x.at&&x.derived?'≈ ':'')+stamp(x.at,false,f.events&&!x.derived);when.append(day,clock);
    if(x.at)when.title=stamp(x.at,true,true);
    const text=block('logSubject','span'),title=block('logTitle','strong'),sub=block('logSub','span');
    mark(title,x.title,x.hit);
    const hiddenHit=x.hit?.text&&![x.title,x.area,x.state].includes(x.hit.text);
    if(hiddenHit)mark(sub,x.hit.text,x.hit);
    else if(x.index!=null&&x.note&&x.note!==x.state)sub.textContent=(x.pass>1?'№ '+x.pass+' · ':'')+x.note;
    else if(!x.steps?.length&&x.note)sub.textContent=x.note;
    else sub.textContent=[x.operation,...(x.models?.length?x.models:x.providerNames.length?x.providerNames:[x.engineLabel])].filter(Boolean).join(' · ');
    text.append(title,sub);
    const topic=block('col-title','span');topic.append(spanIcon(symbol(x)),text);
    const project=block('col-project','span'),status=block('col-stage','span');
    mark(project,x.area,x.hit);mark(status,x.state,x.hit);
    if(x.past)status.title='Прошедший этап. Сейчас — '+(dict.stages[x.summaryStage]||x.summaryStage);
    const spent=block('col-ms','span',duration(x.ms));
    b.append(when,topic,project,status,spent);
    b.setAttribute('aria-label',[stamp(x.at),x.title,x.operation,x.area,x.state].join(' · '));
    b.addEventListener('dblclick',()=>{if(x.action)launch(x);});
    return b;
  }
  async function launch(x,board=false){
    try{await openEvent(x,board);}catch(e){notice(e.message);}
  }
  function pick(x,user=false){
    if(!x)return;
    const changed=state.selected!==x.key;
    state.selected=x.key;
    for(const el of list.querySelectorAll('.logItem')){
      const selected=el.dataset.keyId===x.key;
      el.setAttribute('aria-pressed',String(selected));el.tabIndex=selected?0:-1;
    }
    if(!user&&!changed&&detail.dataset.snapshot===version&&detail.dataset.stage===x.stage&&detail.dataset.hit===JSON.stringify(x.hit||null))return;
    const before=changed?0:detail.scrollTop;
    detail.dataset.snapshot=version;detail.dataset.stage=x.stage;detail.dataset.hit=JSON.stringify(x.hit||null);
    detail.dataset.status=x.group;
    const top=block('logMeta'),headline=block('logHeadline','h2'),status=block('logStatus','span',x.state);
    const back=act('left','К списку событий',()=>hideDetail(),'logReturn');
    top.append(back,spanIcon(symbol(x)),node('span',x.operation),status);
    mark(headline,x.title,x.hit);
    detail.replaceChildren(top,headline,block('logByline','p',x.area+' · '+(x.at&&x.derived?'≈ ':'')+stamp(x.at)));
    const actions=block('logActions');
    if(x.action){
      const label=({request:(x.summaryStage||x.stage)==='ready'?'Открыть ответ':'К запросу',project:'Открыть проект',receipt:'Квитанция',version:'К редакциям'})[x.action];
      const open=btn(label,()=>launch(x),'logOpen');open.append(spanIcon('out'));actions.append(open);
    }
    if(x.action==='receipt')actions.append(act('network','Показать на полотне',()=>launch(x,true)));
    if(x.action==='receipt'&&x.versioned)actions.append(act('history','Перейти к редакции',()=>launch({...x,action:'version'})));
    if(x.id||x.token)actions.append(act('copy','Скопировать идентификатор',()=>copy(x.id||x.token)));
    if(actions.childElementCount)detail.append(actions);
    const meta=block('logFacts','dl');
    const add=(k,v)=>{if(v==null||v==='')return;const dd=node('dd');mark(dd,String(v),x.hit);meta.append(node('dt',k),dd);};
    if(x.past)add('Сейчас',dict.stages[x.summaryStage]||x.summaryStage);
    if(x.batchSize>1)add('Проход',x.batchPosition+' / '+x.batchSize);
    if(x.pass)add('Ответ',x.pass+(x.usePrevious?' · с учётом предыдущего':''));
    if(x.firstMs!=null)add('Первые данные',duration(x.firstMs));
    add('Метод',x.engineLabel);add('Модель',x.models?.join(', '));
    if(x.pass&&x.seed!=null)add('Сид',x.seed);
    if(Number.isFinite(x.ms))add(x.index==null?'Длительность':'От старта',duration(x.ms));
    if(x.queueMs>0)add('Ожидание',duration(x.queueMs));
    if(x.found!=null)add('Документов',x.found);
    for(const [i,p] of (x.providers||[]).entries())add(x.providerNames[i]+(p.ai?' · ИИ':''),p.error?p.issue||'Ошибка':p.found+' найдено'+(p.excluded?' · исключено '+p.excluded:''));
    if(x.token)add('Версия',x.token);
    if(meta.childElementCount)detail.append(meta);
    if(x.note&&!x.steps?.some(s=>s.note===x.note)){
      const note=block('logNote','p');mark(note,x.note,x.hit);detail.append(note);
    }
    if(x.steps?.length){
      const trail=block('logTimeline','ol');
      for(const [i,s] of x.steps.entries()){
        const item=node('li'),note=node('span'),time=node('time',(s.at&&s.derived?'≈ ':'')+stamp(s.at,false,f.events&&!s.derived));
        if(s.at){time.dateTime=s.at;time.title=stamp(s.at,true,true);}
        mark(note,s.note||dict.stages[s.stage]||s.stage,x.hit);
        if(i===x.index)item.setAttribute('aria-current','step');
        item.append(time,note);trail.append(item);
      }
      detail.append(trail);
    }
    if(x.hit&&!detail.querySelector('mark')){
      const match=block('logNote','p');mark(match,x.hit.text,x.hit);detail.append(match);
    }
    if(x.at&&x.derived||x.steps?.some(s=>s.at&&s.derived))detail.append(block('logApprox','small','≈ Время восстановлено по журналу выполнения.'));
    detail.scrollTop=before;
    if(user){
      frame.classList.add('chosen');
      if(getComputedStyle(back).display!=='none')back.focus({preventScroll:true});
    }
    if(changed)AtlasPrint.animate(detail,[{opacity:.3,translate:'0 6px'},{opacity:1,translate:'0 0'}],{duration:245});
  }
  function hideDetail(){
    if(!frame.classList.contains('chosen')||getComputedStyle(left).display!=='none')return false;
    frame.classList.remove('chosen');
    list.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});return true;
  }
  function draw(d){
    state.offset=d.offset;page=d.page;
    const focused=list.contains(document.activeElement)?document.activeElement.closest('.logItem')?.dataset.keyId:null;
    reveal.disconnect();
    list.replaceChildren(...page.map(tile));
    if(focused)Array.from(list.children).find(el=>el.dataset.keyId===focused)?.focus({preventScroll:true});
    for(const item of list.querySelectorAll('mark'))reveal.observe(item.parentElement);
    frame.classList.toggle('empty',!page.length);
    if(!page.length)state.scroll=0;
    count.textContent=fmt(d.count)+(d.count===d.total?'':' из '+fmt(d.total));
    count.title=count.textContent+(f.events?' · все этапы':' · по операциям');
    count.setAttribute('aria-label',count.title);shell.dataset.total=d.total;shell.dataset.matched=d.count;
    range.textContent=page.length?(d.offset+1)+'–'+(d.offset+page.length):'0';
    prev.disabled=d.offset<=0;next.disabled=d.offset+page.length>=d.count;
    if(!page.length){
      const empty=block('logEmpty');
      empty.append(spanIcon(d.total?'search':'journal'),node('strong',d.total?'Совпадений нет':'Событий пока нет'));
      if(d.total)empty.append(btn('Сбросить фильтры',()=>reset.click(),'logOpen'));
      list.append(empty);detail.replaceChildren();delete detail.dataset.snapshot;frame.classList.remove('chosen');
    }else{
      const selected=page.find(x=>x.key===state.selected)||page[0];
      pick(selected);list.scrollTop=state.scroll||0;
    }
    list.removeAttribute('aria-busy');shell.dataset.ready='true';
  }
  function stop(){
    clearTimeout(timer);worker?.terminate();worker=null;waiting=false;pending=false;
  }
  function fail(message,input=false){
    error.textContent=message;error.hidden=false;
    query.setAttribute('aria-invalid',String(input));
    count.textContent=page.length?'Предыдущая выдача':'Нет результатов';
    prev.disabled=next.disabled=true;list.removeAttribute('aria-busy');shell.dataset.ready='error';
  }
  function filter(){
    if(!data||waiting||!active())return;
    if(!worker){
      const w=worker=new Worker('/assets/journal-worker.js',{name:'atlas-journal'});
      waiting=true;
      w.onmessage=({data:d})=>{
        if(w!==worker||!active())return;
        if(d.ready){waiting=false;filter();return;}
        if(d.seq!==seq&&!waiting)return;
        clearTimeout(timer);pending=false;
        if(d.error){
          if(waiting)stop();
          fail(d.error,true);return;
        }
        draw(d);
      };
      w.onerror=e=>{
        if(w!==worker||!active())return;
        e.preventDefault();stop();fail('Не удалось запустить поиск. Обновите журнал.');
      };
      w.postMessage({init:data.items,projects:data.projects,dict});
      return;
    }
    pending=true;
    worker.postMessage({seq,filters:f,offset:state.offset||0,size:pageSize});
    timer=setTimeout(()=>{
      stop();fail(f.regex?'Выражение выполнялось слишком долго. Упростите его или сузьте период.':'Фильтр не ответил. Сузьте период или обновите журнал.',true);
    },f.regex?1700:9000);
  }
  function update(resetPage=true,wait=0){
    clearTimeout(delay);seq++;
    if(pending)stop();
    if(resetPage){state.offset=state.scroll=0;state.selected='';}
    if(resetPage||wait)frame.classList.remove('chosen');
    error.hidden=true;query.setAttribute('aria-invalid','false');sync();
    list.setAttribute('aria-busy','true');shell.dataset.ready='busy';
    if(wait)delay=setTimeout(filter,wait);else filter();
  }
  function move(step){
    state.offset=Math.max(0,(state.offset||0)+step*pageSize);state.scroll=0;state.selected='';
    frame.classList.remove('chosen');update(false);
  }
  function focusItem(i){
    const b=list.children[i];if(!b||!page[i])return;
    pick(page[i]);b.focus({preventScroll:true});b.scrollIntoView({block:'nearest'});
  }
  query.addEventListener('input',e=>{if(e.isComposing)return;f.q=query.value;update(true,125);});
  query.addEventListener('keydown',e=>{
    if(e.isComposing)return;
    if(e.key==='Enter'){e.preventDefault();update();}
    if(e.key==='ArrowDown'&&page.length){e.preventDefault();focusItem(0);}
  });
  list.addEventListener('keydown',e=>{
    const i=page.findIndex(x=>x.key===state.selected);
    if(i<0)return;
    if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){
      e.preventDefault();
      focusItem(e.key==='Home'?0:e.key==='End'?page.length-1:i+(e.key==='ArrowDown'?1:-1));
    }else if(e.key==='Enter'&&page[i].action&&getComputedStyle(detail).display!=='none'){
      e.preventDefault();launch(page[i]);
    }
  });
  list.addEventListener('scroll',()=>state.scroll=list.scrollTop,{passive:true});
  function remind(){
    clearTimeout(check);
    if(!active())return;
    check=setTimeout(async()=>{
      if(!active())return;
      if(document.hidden||reload.disabled){remind();return;}
      try{
        const peek=await api('journal',{peek:true},ctrl.signal);
        if(!active())return;
        if(peek.version!==version){
          // Не сдвигаем список под курсором, когда человек читает старую страницу или работает с её деталями.
          const canRefresh=!state.offset&&!state.scroll&&!detail.scrollTop&&!frame.classList.contains('chosen')&&
            !list.contains(document.activeElement)&&!detail.contains(document.activeElement)&&!pending&&!waiting&&
            !list.matches(':hover')&&!detail.matches(':hover')&&error.hidden;
          if(canRefresh){await read();return;}
          reload.classList.add('hasUpdates');reload.dataset.hint='Есть новые события · обновить';
          reload.setAttribute('aria-label',reload.dataset.hint);
        }
      }catch{if(active())reload.dataset.hint='Не удалось проверить обновления';}
      remind();
    },2400);
  }
  async function read(manual=false){
    if(reload.disabled)return;
    reload.disabled=true;clearTimeout(check);
    const items=[];let offset=0,first;
    try{
      do{
        const r=await api('journal',{version:first?.version,offset},ctrl.signal);
        if(!active())return;
        if(!first)first=r;
        if(first.version!==r.version||r.next!==null&&r.next<=offset)throw Error('Список изменился. Обновите журнал.');
        items.push(...r.items);offset=r.next;
        if(!data&&offset)count.textContent=fmt(items.length)+' из '+fmt(r.total);
      }while(offset!==null);
      if(items.length!==first.total)throw Error('Получена часть записей. Повторите обновление.');
      stop();hardError=false;
      data={...first,items};version=first.version;
      projects.options.length=2;
      for(const x of [...data.projects].sort((a,b)=>a.title.localeCompare(b.title,'ru',{numeric:true})))projects.add(new Option(x.title,x.id));
      if(f.project&&f.project!=='@'&&!data.projects.some(p=>p.id===f.project))f.project='';
      warning.textContent=Object.entries(data.warnings||{}).map(([k,v])=>k+' · '+v).join(' / ');
      warning.hidden=!warning.textContent;
      if(!warning.hidden)warning.prepend('Неполные данные · ');
      reload.classList.remove('hasUpdates');reload.dataset.hint='Обновить журнал';reload.setAttribute('aria-label',reload.dataset.hint);
      if(manual){state.offset=state.scroll=0;state.selected='';frame.classList.remove('chosen');}
      else if(!frame.classList.contains('chosen')&&!state.offset&&!state.scroll)state.selected='';
      update(false);
    }catch(e){if(active()){hardError=true;fail('Не удалось обновить журнал. '+e.message);}}
    finally{if(active()){reload.disabled=false;remind();}}
  }
  sync();if(f.from||f.to){dates.hidden=false;sync();}
  read();if(innerWidth>740)focus();
  return {back:hideDetail,focus,dispose(){
    finished=true;reveal.disconnect();ctrl.abort();stop();clearTimeout(delay);clearTimeout(check);
    if(hardError&&!data)state.offset=0;
  }};
}
