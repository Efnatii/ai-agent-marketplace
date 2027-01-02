'use strict';
// Рабочее место управляет только локальными параметрами. История поиска читается из самого запроса.
window.AtlasPreferences=function({body,view,root,controls,show,close,api,stored,setStore,action,record,notice,
  node,btn,act,spanIcon,fmt,stamp,plural,flags,choices,use,current,projectInfo,mode,style,appearance,
  docs,editions,history,read,doc,sources,storageURL,urlSettings}){
  const div=cls=>node('div',null,cls),copy=(s,cls)=>node('span',s,cls);
  const append=(a,...children)=>{a.append(...children.filter(Boolean));return a;};
  const h2=s=>node('h2',s,'prefTitle'),note=s=>node('p',s,'prefNote'),bar=(...a)=>append(div('prefBar'),...a);
  const number=n=>n==null?'—':fmt(n);
  const time=n=>!Number.isFinite(n)||n<0?'—':n>=1000?(n/1000).toLocaleString('ru-RU',{maximumFractionDigits:2})+' с':fmt(n)+' мс';
  const freshness={ready:'Поиск готов',partial:'Индекс неполный',unavailable:'Поиск не проверен',offline:'Нет связи с клиентом'};
  const detail={
    catalog:'Не удалось прочитать каталог клиента.',empty:'В каталоге ещё нет документов.',
    drift:'Файлы и индекс различаются.',publication:'Каталог редакций пока не читается.',
    catalogVersion:'Редакция в поиске ещё не совпала с публикацией. Можно продолжить работу по предыдущему индексу.',
    newer:'Публикация новее отметки индекса.',stamp:'Нет актуальной отметки индексации.',
    fts:'В полнотекстовом индексе Basic Memory есть пропуски.',
    encoder:'Не найдены файлы MiniLM или локальная среда запуска. Поиск по словам остаётся доступен.',
    vectors:'Число векторов, готовность или модель требуют проверки.',index:'Не удалось проверить базу поиска.',
    tools:'Не все компоненты поиска установлены.',offline:'Клиент не ответил. Попробуйте повторить проверку.'};
  const tabs=[['search','search','Поиск'],['models','tune','Модели'],['web','world','Интернет'],['canvas','network','Полотно'],['workload','layers','Нагрузка'],['state','signal','Состояние']];
  let health=null,pending=null,last='search',healthFrame,webPick,appearanceState;
  const caption=()=>health?.documents!=null?fmt(health.documents)+' '+plural(health.documents,['карточка','карточки','карточек'])+' · '+number(health.fragments)+' фрагм. текста':'Локальный каталог';
  function paint(){
    const label=freshness[health.state],memory=action('memory'),item=action('device');
    const summary=label+(health.documents!=null?' · '+number(health.documents)+' '+plural(health.documents,['карточка','карточки','карточек']):'');
    memory.dataset.hint='Локальная память · '+summary;
    memory.setAttribute('aria-label',memory.dataset.hint);
    item.querySelector('small').textContent=summary;
    for(const el of [memory,item])el.dataset.index=health.state;
    if(healthFrame?.isConnected)status(healthFrame);
  }
  async function check(refresh=false){
    if(pending)return pending;
    const sender=async()=>{
      const ctl=new AbortController(),timeout=setTimeout(()=>ctl.abort(),8000);
      try{health=await api('health',{refresh},ctl.signal);}
      catch{health={state:'offline',issues:['offline'],at:new Date().toISOString()};}
      finally{clearTimeout(timeout);}
      paint();return health;
    };
    pending=sender().finally(()=>{pending=null;});return pending;
  }
  function pref(label,help='',control=null){
    const parts=append(div('prefLabel'),node('strong',label),help&&node('small',help));
    return append(div('prefLine'),parts,control);
  }
  function go(icon,label,sub,fn,suffix='forward'){
    const a=btn('',fn,'prefLink');
    return append(a,spanIcon(icon),append(copy(null,'prefLabel'),node('strong',label),sub&&node('small',sub)),spanIcon(suffix));
  }
  function values(label,options,value,choose){
    const group=div('prefValues');
    group.setAttribute('role','group');group.setAttribute('aria-label',label);
    const mark=k=>{for(const b of group.children)b.setAttribute('aria-pressed',String(b.dataset.value===String(k)));};
    for(const [key,name] of options){
      const b=btn(name,async()=>{
        if(b.getAttribute('aria-pressed')==='true')return;
        await choose(key);mark(key);
      });
      b.dataset.value=String(key);group.append(b);
    }
    mark(value);return group;
  }
  function metric(title,n){
    return append(div('prefMetric'),node('strong',n),node('small',title));
  }
  function chip(name,value){
    return append(div('prefFact'),copy(name),node('strong',value));
  }
  const again=tab=>()=>open(tab,null,false);
  function search(panel){
    const s=choices(),mode=s.retrieval||(s.semantic?'local':'off'),semantic=mode!=='off'&&flags().semantic;
    const route=mode==='chatgpt'?(semantic?'Слова, смысл и уточнение GPT':'Слова и уточнение GPT'):semantic?'Слова и смысл':'Только слова';
    const here=current(),engineLabel=()=>semantic?'FTS5 · BM25 + MiniLM · sqlite-vec · RRF':'SQLite FTS5 · BM25';
    panel.append(h2('Поиск в памяти'),go('layers',route,engineLabel(),()=>controls.engine(again('search'))));
    if(semantic){
      const deep=flags().mpnet;
      const explain=()=>choices().reranker==='mpnet'?'MPNet сопоставляет содержание. При первом поиске займёт больше времени.':'MiniLM сравнивает заголовки, текст и содержание карточек.';
      if(deep){
        const card=pref('Содержание карточек',explain(),values('Модель для карточек',[['minilm','MiniLM'],['mpnet','MPNet']],s.reranker,reranker=>{
          use({reranker});card.querySelector('small').textContent=explain();
        }));
        panel.append(card);
      }
      panel.append(controls.toggle('Совпадения только по смыслу','Включать сильные совпадения в ответ. Остальные показывать отдельно.',s.semanticSources!==false,v=>use({semanticSources:v})));
    }
    panel.append(pref('Источников на часть запроса','Без ограничений для точной строки и регулярных выражений.',
      values('Источников на часть запроса',[[3,'3'],[5,'5'],[8,'8']],s.depth||5,depth=>use({depth}))));
    if(here)panel.append(go('signal','Ход текущего поиска','Время, отбор и источники',()=>how(here.request,here.ctx,again('search'))));
    const details=node('details',null,'prefMethods');
    details.append(node('summary','Как устроен поиск'),chip('Слова и префиксы','SQLite FTS5 · BM25'),chip('Точное вхождение','SQLite instr'),chip('Выражения','ripgrep'));
    if(semantic)details.append(chip('Поиск фрагментов','FastEmbed · MiniLM · 384'),chip('Ближайшие фрагменты','sqlite-vec · косинус'),
      chip('Порядок материалов','Взвешенный RRF'),note('Сравниваем места карточек в текстовой и смысловой выдаче. Точные коды проверяем по тексту. Векторное сходство само по себе не подтверждает артикул.'));
    panel.append(details);
  }
  function state(panel){
    healthFrame=div('healthBody');
    const update=act('refresh','Проверить ещё раз',async()=>{
      update.disabled=true;record('health');
      try{await check(true);if(update.isConnected)notice('Проверка завершена · '+freshness[health.state]);}
      finally{update.disabled=false;}
    });
    panel.append(bar(h2('Локальная память'),update),healthFrame);
    if(health)status(healthFrame);else healthFrame.append(note('Сверяю каталог и индекс…'));
    check();
    const {project,registry}=projectInfo();
    panel.append(go('layers','Разделы памяти',project.title+' · проектов на устройстве '+fmt(registry.items.length),()=>docs(again('state'))));
    const versions=go('history','История версий','Редакции, сохранённые хранилищем',()=>editions({},again('state')));
    versions.hidden=!health?.editions;versions.classList.add('stateEditions');panel.append(versions);
    panel.append(go('tray','Передачи','Проверить квитанции проекта',()=>{close();return history({filter:'intake'});}));
    panel.append(go('link','Ссылка на хранилище',storageURL()?new URL(storageURL()).host:'Задать внешний адрес вручную',()=>urlSettings(again('state'))));
    panel.append(note('В Codex контекст устройства передаётся при первом сообщении, если подключён и одобрен хук. Браузер не проверяет доверие к хуку.'));
  }
  function status(panel){
    const h=health,expanded=panel.querySelector('.prefMethods')?.open,drift=panel.querySelector('.diffNames')?.open;
    const link=panel.parentElement?.querySelector('.stateEditions');
    if(link)link.hidden=!h.editions;
    panel.replaceChildren();
    const status=append(div('healthTitle'),node('i',null,'indexLight'),node('strong',freshness[h.state]),
      node('small',new Date(h.at).toLocaleTimeString('ru-RU')));
    status.dataset.index=h.state;panel.append(status);
    if(h.issues?.length){
      const alerts=div('prefAlert');
      for(const k of h.issues)alerts.append(note(detail[k]||k));
      if(h.issues.includes('drift'))alerts.append(note('Вне индекса '+number(h.extra)+' · нет файла '+number(h.missing)+' · изменилось '+number(h.changed)));
      if(h.examples?.length){
        const list=node('details',null,'diffNames');
        list.open=!!drift;
        list.append(node('summary','Показать расхождения'+(h.changed+h.missing+h.extra>h.examples.length?' · первые '+h.examples.length:'')));
        for(const x of h.examples)list.append(note(({extra:'Вне индекса',missing:'Файл отсутствует',changed:'Текст изменился'})[x.reason]+' · '+x.name));
        alerts.append(list);
      }
      panel.append(alerts);
    }
    if(h.state==='offline')return;
    panel.append(append(div('prefMetrics'),metric('Карточки',number(h.documents)),metric('Тексты в индексе',number(h.indexed)),
      metric('Все векторы',number(h.vectors))));
    panel.append(chip('Индексация',h.indexedAt?stamp(h.indexedAt):'Нет отметки'),chip('Последняя публикация',h.latest?stamp(h.latest):'Нет даты'),
      chip('Папка приёма',h.inbox?'Видна клиенту':'Не найдена'));
    panel.append(note('Зелёная точка подтверждает готовность локального поиска. Данные службы хранилища приходят с публикацией.'));
    const data=h.tickets?.publication;
    if(data){
      const issues=data.damaged||data.ai_error||data.office_pending||data.preview_pending||data.vector_pending||data.pending||data.review||h.tickets.pending;
      const healthLine=append(div('serverSnapshot'),node('i',null,'indexLight'),
        node('strong','Хранилище · последний отчёт'),node('small',stamp(data.utc)));
      healthLine.dataset.index=data.damaged?'unavailable':issues?'partial':data.items===data.indexed+data.review?'ready':'unknown';
      panel.append(healthLine,chip('Обработано версий',number(data.indexed)+' из '+number(data.items)),
        chip('Проверить · повреждено',number(data.review)+' · '+number(data.damaged)),
        chip('Незавершённых заявок',number(h.tickets.pending)));
      if(data.search)panel.append(chip('Каталог в поиске',data.search.current?'Редакция совпадает':'Ожидает обновления'));
      if(data.pending||data.ai_error||data.office_pending||data.preview_pending||data.vector_pending)panel.append(note('В обработке '+number(data.pending)+' · ошибки ИИ '+number(data.ai_error)+
        ' · ожидают векторов '+number(data.vector_pending)+' · ожидают представлений '+number((data.office_pending||0)+(data.preview_pending||0))));
      panel.append(chip('Разобрано ИИ · фрагментов',number(data.ai_sections)),
        chip('Объекты · связи',number(data.objects)+' · '+number(data.edges)),
        note('Время относится к отчёту. Прямого соединения с процессом службы нет.'));
    }
    if(h.tickets?.enabled){
      if(h.tickets.maxWorkers)panel.append(chip('Параллельный разбор на момент отчёта',number(h.tickets.workers)+' из '+number(h.tickets.maxWorkers)+' мест'));
      panel.append(chip('Заявки .ticket',h.tickets.allowUrgent?'4 приоритета':'3 приоритета'),
        chip('Объём заявки',number(Math.ceil(h.tickets.maxBytes/1048576))+' МиБ · до '+number(h.tickets.maxFiles)+' файлов'),
        note(h.tickets.allowUrgent&&h.tickets.interruptModels?'Срочная заявка может прервать расчёт модели. После публикации служба повторит прерванный фрагмент.':'Служба выбирает следующую заявку по приоритету после завершения текущего шага.'));
    }else panel.append(chip('Заявки',h.tickets?.updating?'Обновление каталога':'Без приоритета'));
    const details=node('details',null,'prefMethods');
    details.open=!!expanded;
    details.append(node('summary','Индекс и результаты обработки'),
      chip('В каталоге редакций',number(h.editions)),
      chip('Разобрано хранилищем',number(h.completed)),
      chip('Помечено для проверки',number(h.review)),
      chip('Сверены тексты',number(h.checked)+' из '+number(h.documents)),
      chip('Фрагменты текстов',number(h.fragments)),
      chip('Все объекты Basic Memory',number(h.objects)));
    if(h.semantic&&h.model)details.append(chip('Модель',h.model.split('/').pop()));
    details.append(chip('Получатель age',h.recipient?'Задан':'Не задан'),
      chip('В работе · в очереди клиента',number(h.active)+' · '+number(h.waitingJobs)));
    panel.append(details);
  }
  function web(panel){
    const {search={},defaultProvider}=flags(),book=search.book||{},keys=Object.keys(book);
    const category=k=>book[k].ai?'ai':'normal';
    panel.append(h2('Интернет'));
    if(!keys.length){panel.append(note('Источники отключены в профиле клиента. Внешние запросы недоступны.'));return;}
    const kind=k=>book[k].tab?'с вкладкой':book[k].label||({api:'API',strict:'строгие исключения',browser:'мост',direct:'напрямую',feed:'лента',account:'аккаунт'})[book[k].kind]||'';
    const select=node('select',null,'prefSelect');
    select.setAttribute('aria-label','Источник по умолчанию');
    for(const [key,label] of [['normal','Обычный поиск'],['ai','Поиск с ИИ']]){
      const group=node('optgroup');group.label=label;
      for(const k of keys.filter(x=>category(x)===key))group.append(new Option([book[k].name,kind(k)].filter(Boolean).join(' · '),k));
      if(group.children.length)select.append(group);
    }
    select.value=controls.webDefault(book,defaultProvider);
    const details=div('prefServices');
    const describe=()=>{
      const k=select.value,t=book[k];
      const base=t.service?search.keys[t.service]?'Ключ задан':'Нужен ключ API':t.kind==='browser'?'Через расширение браузера':k==='chatgpt'?'Расходуется лимит Codex':'Без браузерного моста';
      details.replaceChildren(note(base+' · '+(t.ai?'поиск с ИИ':'обычный поиск')+'. Только для текста, отмеченного через «+».'));
      if(k==='chatgpt')details.append(go('tune','Модель веб-поиска',controls.modelLine(choices().gpt?.webRoute),()=>open('models',again('web'))));
    };
    select.addEventListener('change',()=>{
      const k=select.value;
      controls.saveRoute('kind',category(k));controls.saveRoute(category(k),k);
      use({webRoute:k==='chatgpt'?'chatgpt':'off'});describe();
    });
    panel.append(append(node('label',null,'prefField'),copy('Источник по умолчанию'),select),details);
    describe();
    if(keys.some(k=>book[k].kind==='browser')){
      const bridge=action('bridge');
      panel.append(go('browser','Браузерный мост',bridge.dataset.state==='ready'?'Подключён · проверить профиль':'Подключение и инструкция',()=>controls.webBridge(undefined,again('web'),'settings')));
    }
    panel.append(go('route','Карта поиска','Проверить ссылки и исключения',()=>controls.ledger(again('web'))));
    const available=new Set(keys.map(k=>book[k].service).filter(Boolean));
    if(available.size)panel.append(copy('Ключи API','prefCaption'));
    for(const k of available){
      const state=search.keys[k],name=controls.webApps[k]?.[0];
      if(name)panel.append(go('lock',name,state==='env'?'Задан в профиле':state==='session'?'До перезапуска':'Подключить',()=>controls.webAccount(k,again('web'))));
    }
  }
  function applyAppearance(){
    root.dataset.wheel=appearanceState.wheel;
    root.dataset.motion=appearanceState.motion;
    root.dataset.composer=appearanceState.composer;
    appearance(64,85);
  }
  function look(patch){
    const changes={...appearanceState,...patch},encoded=JSON.stringify(changes);
    setStore('view',encoded);
    if(stored('view')!==encoded)throw Error('Не удалось сохранить оформление.');
    appearanceState=changes;applyAppearance();record('tuning');
  }
  function canvas(panel){
    const s=appearanceState;
    panel.append(h2('Полотно'));
    const styles=div('prefStyles');
    for(const [i,name] of ['Созвездие','На полях','Рабочий стол'].entries()){
      const b=btn('',()=>{style(i);for(const a of styles.children)a.setAttribute('aria-pressed',String(a===b));});
      b.dataset.style=i;b.setAttribute('aria-pressed',String(mode()===i));
      const miniature=div('prefMini');
      miniature.setAttribute('aria-hidden','true');
      for(let j=0;j<5;j++)miniature.append(node('i'));
      append(b,miniature,copy(name));styles.append(b);
    }
    const motion=controls.toggle('Меньше движения','Сократить переходы и остановить фоновые анимации.',s.motion==='quiet',v=>look({motion:v?'quiet':'system'}));
    panel.append(styles,
      pref('Масштаб колёсиком','Скорость приближения к курсору',
        values('Скорость масштабирования',[[0.55,'Плавно'],[1,'Обычно'],[1.6,'Быстро']],s.wheel,wheel=>look({wheel}))),
      pref('Ширина поля','На больших экранах',
        values('Ширина поля',[[0,'Уже'],[1,'Обычно'],[2,'Шире']],s.composer,composer=>look({composer}))),motion);
    if(motionSystem.matches)panel.append(note('В системе включено сокращение движения.'));
    panel.append(go('refresh','Сбросить оформление','Вернуть исходный вид и скорость',()=>{
      look({motion:'system',wheel:1,composer:1});style(0);panel.replaceChildren();canvas(panel);notice('Оформление сброшено');
    }));
  }
  function workload(panel){
    const layout=div('prefLoad'),counter=div('prefMetrics'),list=div('laneList'),msg=note('Получаю данные очереди…');
    const names={read:'Текстовый поиск',vectors:'Поиск по смыслу',summary:'Локальные сводки',gpt:'ChatGPT',web:'Веб-поиск'};
    const actions=div('loadActions'),selected={},cells=new Map();
    let previous,draft,active=false,timer,stale=false;
    const refresh=act('refresh','Обновить показатели',()=>get(true));
    const reset=btn('Как в профиле',()=>{if(previous){draft={...previous.stock};mark();}},'loadReset');
    const apply=btn('Применить',()=>get(false,true),'loadApply');
    actions.append(reset,apply);
    const mark=()=>{
      if(!previous)return;
      let diff=false,custom=false;
      for(const [k,group] of Object.entries(selected)){
        for(const item of group.children)item.setAttribute('aria-pressed',String(item.dataset.value===String(draft[k])));
        diff=diff||draft[k]!==previous.limits[k];custom=custom||draft[k]!==previous.stock[k];
      }
      apply.disabled=active||stale||!diff&&!previous.warning;reset.disabled=active||stale||!custom;
      if(stale)msg.textContent='Лимиты изменены в другой вкладке. Обновите показатели, чтобы получить новые значения.';
      else if(previous.warning)msg.textContent='Файл лимитов не читается. Действуют значения профиля. Можно сохранить их заново.';
      else if(diff)msg.textContent='Изменения действуют для всех вкладок на устройстве. Текущие операции завершатся со старым лимитом.';
      else msg.textContent=(previous.approval?'Ждут разрешения · '+previous.approval+' / ':'')+'Логических процессоров · '+previous.cores+' · свободно '+previous.freeGiB.toLocaleString('ru-RU')+' ГБ памяти';
    };
    const draw=data=>{
      if(!layout.isConnected)return;
      if(!previous){
        draft={...data.limits};
        for(const [k,title] of Object.entries(names)){
          const cap=data.maximum[k];
          const group=cap===1?node('span','1','singleLane'):values(title,Array.from({length:cap},(_,i)=>[i+1,String(i+1)]),draft[k],n=>{draft[k]=n;mark();});
          if(cap!==1)selected[k]=group;
          const lane=pref(title,'…',group);
          cells.set(k,lane.querySelector('small'));list.append(lane);
        }
        actions.hidden=false;
      }else stale=previous.revision!==data.revision;
      previous=data;
      counter.replaceChildren(metric('В работе',number(data.running)),metric('Ожидают',number(data.waiting)),
        metric('Заданий всего',number(data.total)));
      for(const [k,label] of cells){
        const lane=data.lanes[k],used=lane?.active||0;
        label.textContent=used+' из '+data.limits[k]+' занято · ожидают '+(lane?.pending||0);
        label.dataset.busy=String(used>0);
      }
      mark();
    };
    async function get(force=false,save=false){
      if(active||!layout.isConnected)return;
      clearTimeout(timer);active=true;
      if(force){stale=false;previous=null;list.replaceChildren();cells.clear();actions.hidden=true;}
      if(save){apply.disabled=reset.disabled=true;list.inert=true;}
      refresh.disabled=true;
      try{
        const data=await api('workload',save?{action:'apply',revision:previous.revision,limits:draft}:{});
        if(!layout.isConnected)return;
        if(save){previous=data;notice('Лимиты клиента сохранены');}
        active=false;draw(data);
      }catch(e){
        if(!layout.isConnected)return;
        active=false;
        if(save){mark();msg.textContent=e.message||'Не удалось записать настройки.';}
        else msg.textContent='Не удалось обновить нагрузку. Повторю проверку.';
      }finally{
        active=false;list.inert=false;refresh.disabled=false;
        if(layout.isConnected&&!stale)timer=setTimeout(()=>get(),document.hidden?9000:2500);
      }
    }
    actions.hidden=true;
    append(layout,bar(h2('Нагрузка клиента'),refresh),counter,list,actions,msg,
      note('Лимиты действуют на этом устройстве. Смысловым поиском занят один процесс.'));
    panel.append(layout);get();
  }

  function open(tab=last,back=null,log=true){
    if(!tabs.some(t=>t[0]===tab))tab='search';
    if(log)record(tab==='state'?'health':'preferences');
    show('Настройки','preferences',back);
    const layout=div('prefSplit'),menu=node('nav',null,'prefNav'),panel=div('prefPage mm');
    menu.setAttribute('aria-label','Разделы настроек');
    layout.append(menu,panel);body.append(layout);
    let modelsPage;
    const paintPage=k=>{
      const old=panel.querySelector('.mmEngine');
      if(old)modelsPage=old;
      last=k;
      for(const b of menu.children)b.setAttribute('aria-pressed',String(b.dataset.tab===k));
      panel.replaceChildren();panel.dataset.page=k;panel.scrollTop=0;
      if(k==='models'){
        panel.append(h2('Модели клиента'));
        if(modelsPage){panel.append(modelsPage);modelsPage.syncWeb?.();}
        else controls.engine(null,panel);
      }else ({search,web,canvas,workload,state})[k](panel);
      controls.pulse(panel);
    };
    for(const [k,icon,title] of tabs){
      const button=btn('',()=>{if(k!==last)paintPage(k);},'prefTab');
      button.setAttribute('aria-label',title);button.dataset.tab=k;
      append(button,spanIcon(icon),copy(title));menu.append(button);
    }
    paintPage(tab);
  }
  function init(){
    const s=choices(),depth=Number(stored('depth'));
    s.depth=[3,5,8].includes(depth)?depth:5;s.semanticSources=stored('semanticSources')!=='false';
    s.reranker=flags().mpnet&&stored('reranker')==='mpnet'?'mpnet':'minilm';
    let a;
    try{a=JSON.parse(stored('view'));}catch{}
    appearanceState={wheel:[.55,1,1.6].includes(a?.wheel)?a.wheel:1,motion:a?.motion==='quiet'?'quiet':'system',
      composer:[0,1,2].includes(a?.composer)?a.composer:1};
    applyAppearance();
    check();
    const visible=()=>{if(!document.hidden)check();};
    document.addEventListener('visibilitychange',visible);
    window.addEventListener('pageshow',visible);
    window.addEventListener('storage',e=>{if(e.key==='atlas-interface')action('storage').hidden=!storageURL();});
    setInterval(visible,60000);
  }
  async function how(request,ctx,back=null){
    if(!request||!ctx)return;
    show('Ход поиска','preferences traceSheet',back);
    record('lookup',request);
    const panel=div('traceBody'),again=()=>how(request,ctx);
    body.append(panel);panel.append(note('Читаю ход запроса…'));
    let d;
    try{
      if(ctx.coverage&&!ctx.summary){
        const full=await api('status',{id:request});
        if(!panel.isConnected)return;
        if(!full.result)throw Error('result');
        ctx=full.result;
      }
      d=await api('diagnostics',{id:request});
    }
    catch{
      if(panel.isConnected)panel.replaceChildren(note('Не удалось прочитать ход запроса.'),go('refresh','Повторить','',again));
      return;
    }
    if(!panel.isConnected)return;
    const c={...d.coverage,...ctx.summary},more=d.pass>1,answer=ctx.ai?.valid;
    const caption=more?'Ответ '+d.pass:d.category==='exact'?'Точные условия':d.category==='catalog'?'Обзор памяти':d.category==='web'?'Веб-поиск':
      d.semantic?'Слова и смысл':'Поиск по словам';
    panel.replaceChildren(h2(caption));
    if(more)panel.append(note('Этот проход использует уже найденные материалы. Показаны замеры исходного поиска.'));
    panel.append(append(div('prefMetrics'),metric('Первая выдача',time(d.first)),metric(d.done?'Готово за':'Прошло',time(d.total)),
      metric(more?'Этот проход':'В очереди',time(more?d.passMs:d.queued))));
    const flow=div('traceSteps');
    const step=(name,sub,value='')=>{
      const item=append(div('traceStep'),node('i'),append(div('prefLabel'),node('strong',name),node('small',sub)),value&&node('span',value));
      flow.append(item);
    };
    const advanced=c.lexicalCandidates!=null;
    if(d.category==='exact')step('Точное условие',[d.methods.includes('exact:match')?'Подстрока · SQLite instr':null,d.methods.includes('rx:match')?'Выражение · ripgrep':null].filter(Boolean).join(' / '),number(c.matched)+' из '+number(c.segments));
    else if(d.category==='catalog')step('Каталог','Срез опубликованных карточек',number(c.documents));
    else if(d.category==='text'){
      const memo=d?.fullText;
      const how=memo?.strategy==='reuse'?'Индекс использован повторно. Сверено по содержимому · '+number(memo.checked):
        memo?.strategy==='build'?'Индекс собран заново. Карточек · '+number(memo.checked):'Слова, обозначения и словарь. Проверено карточек · '+number(c.library);
      step('SQLite FTS5 · BM25',how+(memo?.totalMs!=null?' · '+number(memo.totalMs)+' мс':''),advanced?number(c.lexicalCandidates):'');
      if(c.weakWords)step('Для проверки','Совпало слишком мало слов для уверенного ответа. Проверяем силу других совпадений отдельно.',number(c.weakWords));
      if(d.semantic){
        const info=d.vectors;
        step('MiniLM · sqlite-vec',info?'FastEmbed · '+(info.cold?'загрузка модели и ':'')+'кодирование '+time(info.ms):'По опубликованным фрагментам',advanced?number(c.vectorCandidates):'');
        const p=info?.profiles;
        if(p){
          const method=info.contextModel==='mpnet'?'MPNet · 768':'MiniLM · 384';
          step('Содержание · '+method,'Карточек '+number(info.titles)+' из '+number(p.candidates)+'. Новых векторов '+number(p.encoded)+' · из кэша '+number(p.total-p.encoded)+'.');
        }
      }else if(d.semanticError)step('Смысловой поиск недоступен','Сохранены результаты по тексту.');
      if(d.gpt)step('Подбор с GPT','Дополнительных совпадений '+number(d.gpt.added)+' · уточнён порядок для '+number(d.gpt.ordered)+' материалов.');
      else if(d.gptError)step('Уточнение GPT недоступно','Использованы локальные совпадения.');
      if(d.semantic&&advanced)step('Объединение · RRF','Сводим места в двух списках. Только слова '+number(c.textOnly)+' · оба метода '+number(c.both)+' · только смысл '+number(c.semanticOnly)+'.');
      step('Отбор источников',number(c.matched)+' из '+number(c.segments)+' частей с опорой'+(advanced?' · до '+number(c.depth)+' на часть':''),number(c.documents));
    }
    for(const web of ctx.web||[])step(web.provider,web.error||'Исключено известных ссылок · '+number(web.excluded||0),number(web.rows?.length));
    if(d.category!=='catalog')step('Ответ',answer?d.engine==='chatgpt'?controls.modelLine(ctx.ai.choice):'Qwen3.5 2B · llama.cpp · локально':ctx.ai?'Черновик исключён при проверке':'Выдержки из источников');
    panel.append(flow);
    if((ctx.sources||[]).some(x=>x.retrieval)){
      panel.append(copy('Почему эти материалы','prefCaption'));
      for(const x of ctx.sources.filter(x=>x.role==='hit').slice(0,8)){
        const v=x.retrieval,ranks=v?[v.text!=null?'слова №'+v.text:null,v.meaning!=null?'смысл №'+v.meaning:null].filter(Boolean).join(' · '):x.via;
        panel.append(go('document',x.title,[ranks,'строка '+x.line].filter(Boolean).join(' · '),()=>read(x,again,request,ctx)));
      }
    }
    if(ctx.sources?.length||ctx.web?.length)panel.append(go('layers','Все источники','',()=>sources(again,request,ctx)));
    if(ctx.files?.includes('trace'))panel.append(go('inspect','Протокол по фрагментам','trace.jsonl',()=>doc('trace',again,d.root,ctx)));
    if(!d.done)panel.append(go('refresh','Обновить ход поиска','',async()=>{
      const updated=await api('status',{id:request});
      if(panel.isConnected)how(request,updated.result||ctx);
    }));
  }
  return {init,check,how,open,caption};
};
