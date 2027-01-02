'use strict';
// Подключаемые элементы рабочего места. Внешние запросы возможны только через подтверждение основного поля.
window.AtlasTools=function({show,returnSheet,body,close,api,insert,escapeLabel,icon,notice,providers,scope,settings,flags,bridgeState,record,saveSettings,review,readSample}){
  const node=(name,cls,value)=>{
    const el=document.createElement(name);if(cls)el.className=cls;
    if(value!=null)el.textContent=String(value);return el;
  };
  const make=(cls,...children)=>{const a=node('div',cls);a.append(...children);return a;};
  const text=(s,cls)=>node('span',cls,s);
  const mark=name=>{const s=node('span','mmIcon');s.innerHTML=icon(name);s.setAttribute('aria-hidden','true');return s;};
  const safe=fn=>async(...args)=>{try{return await fn(...args);}catch(e){notice(e.message||'Операция недоступна');}};
  const field=(label,value='',type='text',cls='')=>{
    const f=node(type==='textarea'?'textarea':'input',cls);if(type!=='textarea')f.type=type;
    f.value=value;f.placeholder=label;f.setAttribute('aria-label',label);f.autocomplete='off';return f;
  };
  const button=(label,fn,cls='',glyph='',visible=false)=>{
    const b=node('button','mmButton '+cls);b.type='button';b.setAttribute('aria-label',label);
    if(glyph)b.append(mark(glyph));if(visible||!glyph)b.append(text(label));
    if(glyph&&!visible)b.dataset.hint=label;
    b.addEventListener('click',safe(fn));return b;
  };
  const pulse=(element,dir=1)=>{
    if(!element.isConnected||matchMedia('(prefers-reduced-motion: reduce)').matches)return;
    const print=!!element.closest('.print');
    element.animate([{opacity:.1,translate:print?dir*11+'px 0':'0 5px'},{opacity:1,translate:'0 0'}],{duration:245,easing:'cubic-bezier(.27,.75,.22,1)'});
  };
  const toFocus=f=>{if(f.isConnected&&!f.disabled)f.focus({preventScroll:true});};
  function begin(title,style,back=null){
    show(title,'toolSheet '+style,back);
    const box=make('mm '+style);body.append(box);
    return box;
  }
  function commit(box,label,fn,lead='',sign='check'){
    const action=button(label,async()=>{
      if(action.disabled)return;
      action.disabled=true;
      try{await fn();}finally{action.disabled=false;}
    },'mmAccept',sign);
    const info=typeof lead==='string'?text(lead,'mmHelp'):lead;
    box.append(make('mmEnd',info,action));
    return action;
  }
  function enter(f,b,ctrl=false){
    f.addEventListener('keydown',e=>{
      if(!e.isComposing&&e.key==='Enter'&&(!ctrl||e.ctrlKey||e.metaKey)){e.preventDefault();b.click();}
    });
  }
  function toggle(label,description,checked,change,disabled=false){
    const sw=button(label,()=>{
      const v=sw.getAttribute('aria-checked')!=='true';
      sw.setAttribute('aria-checked',String(v));change(v);
    },'mmSwitch');
    sw.disabled=disabled;sw.setAttribute('role','switch');sw.setAttribute('aria-checked',String(checked));
    sw.replaceChildren(make('mmWords',text(label),text(description,'mmHelp')),text('','mmTrack'));return sw;
  }
  function urlValue(raw){
    let u;try{u=new URL(raw.trim());}catch{}
    return u&&['https:','http:'].includes(u.protocol)&&!u.username&&!u.password?u:null;
  }
  function link(value,changing){
    const box=begin('Ссылка','mmLink');
    const href=field('https://',urlValue(value)?value:'','url');
    href.setAttribute('aria-label','Адрес');
    const title=field('Подпись',urlValue(value)?'':value);
    const a=make('mmLine mmAddress',mark('link'),href);
    const b=make('mmLine mmCaption',mark('exact'),title);
    box.append(a,b);
    const apply=commit(box,'Вставить ссылку',()=>{
      const u=urlValue(href.value);
      if(!u)throw Error('Проверьте адрес. Нужна ссылка HTTP или HTTPS без логина и пароля.');
      const dest=u.href.replace(/\(/g,'%28').replace(/\)/g,'%29');
      insert('['+escapeLabel(title.value.trim()||u.hostname)+']('+dest+')');
    },changing?'Ссылка попадёт в запись':'Поиск по упоминаниям в памяти','forward');
    const update=()=>{
      const u=urlValue(href.value);
      a.classList.toggle('hasError',!!href.value&&!u);
      apply.disabled=!u;
      title.placeholder=u?u.hostname:'Подпись';
      href.setAttribute('aria-invalid',String(!!href.value&&!u));
    };
    for(const f of [href,title]){f.addEventListener('input',update);enter(f,apply);}
    update();toFocus(href.value?title:href);
  }
  function exact(value){
    const box=begin('Совпадение','mmExact');
    const find=field('Что искать',value);
    let regex=false,sensitive=true,revision=0,timer;
    find.spellcheck=false;find.setAttribute('aria-label','Строка или регулярное выражение');
    const sample=make('mmFinds'),count=text('','mmHelp');
    count.setAttribute('aria-live','polite');
    const rx=button('Регулярное выражение',()=>{regex=!regex;update();toFocus(find);},'mmCase');
    const aa=button('Учитывать регистр',()=>{sensitive=!sensitive;update();toFocus(find);},'mmCase');
    for(const [b,s] of [[rx,'.*'],[aa,'Aa']]){b.textContent=s;b.dataset.hint=b.getAttribute('aria-label');}
    const line=make('mmLine',mark('search'),find,aa,rx);
    box.append(line,sample);
    const pattern=()=>{
      const escape=s=>s.replace(/[\\^$.*+?()[\]{}|]/g,'\\$&');
      return sensitive?find.value:'(?i)'+(regex?find.value:escape(find.value));
    };
    const apply=commit(box,'Вставить условие',()=>{
      if(!find.value)throw Error('Введите условие.');
      insert('['+escapeLabel(pattern())+']('+(regex||!sensitive?'rx':'exact')+':match)');
    },count,'forward');
    function update(){
      for(const [b,v] of [[rx,regex],[aa,sensitive]])b.setAttribute('aria-pressed',String(v));
      const key=++revision,expression=pattern();
      clearTimeout(timer);sample.replaceChildren();line.classList.remove('hasError');
      apply.disabled=!find.value;
      find.placeholder=regex?'Выражение ripgrep':'Точная подстрока';
      count.textContent=regex?'ripgrep · регулярное выражение':sensitive?'С учётом регистра':'Без учёта регистра';
      if(!find.value||expression.length>=3000)return;
      timer=setTimeout(async()=>{
        if(key!==revision||!box.isConnected)return;
        try{
          const r=await api('preview',{expression,regex:regex||!sensitive});
          if(!box.isConnected||key!==revision)return;
          if(r.error){
            count.textContent=r.error;line.classList.toggle('hasError',!!r.syntax);apply.disabled=!!r.syntax;return;
          }
          count.textContent=(r.items.length?'Примеры в описаниях':'Нет примеров в описаниях')+' · '+r.checked;
          for(const [i,x] of r.items.entries()){
            const el=make('mmFind');
            const strong=node('strong','',x.title);
            const excerpt=text('');excerpt.append(x.before,node('mark','',x.match||'∅'),x.after);
            el.append(strong,excerpt);
            if(readSample)el.append(button('Читать пример '+(i+1),()=>readSample(x,()=>exact(find.value)),'mmSoft','out'));
            sample.append(el);
          }
          pulse(sample);
        }catch{if(key===revision)count.textContent='Предпросмотр недоступен. Полный поиск доступен.';}
      },235);
    }
    find.addEventListener('input',update);enter(find,apply);update();toFocus(find);
  }
  function dates(){
    const box=begin('Срез памяти','mmDate');
    const today=new Date().toISOString().slice(0,10),initial=new Date(today+'T12:00Z');
    let page=Date.UTC(initial.getUTCFullYear(),initial.getUTCMonth(),1),includeHistory=false,range=false,active=1;
    const days=['Пн','Вт','Ср','Чт','Пт','Сб','Вс'];
    const values=['',today],times=['',''];
    const title=button('',()=>{page=Date.parse(today.slice(0,7)+'-01T00:00Z');render();},'mmMonth');
    title.setAttribute('aria-label','Текущий месяц');title.dataset.hint='К сегодняшней дате';
    function turn(n){
      const d=new Date(page);d.setUTCMonth(d.getUTCMonth()+n);
      if(d.getUTCFullYear()<1000||d.getUTCFullYear()>9999)return;
      page=+d;render(n>0?1:-1);
    }
    const before=button('Предыдущий месяц',()=>turn(-1),'mmSoft','left');
    const after=button('Следующий месяц',()=>turn(1),'mmSoft','forward');
    const grid=make('mmCalendar');grid.setAttribute('aria-label','Дни месяца');grid.setAttribute('role','group');
    const tabs=make('mmEnds');
    const start=button('Начало',()=>choose(0),'mmBound');
    const finish=button('Конец',()=>choose(1),'mmBound');
    const compare=button('Сравнить две даты',()=>{
      range=!range;active=range?0:1;render();
    },'mmSoft','split');
    const dayField=field('Дата среза',today,'date','mmDayField');
    const hour=field('Время UTC','','time','mmHour');hour.step='1';
    const clear=button('До конца дня',()=>{times[active]='';render();},'mmSoft','close');
    const details=make('mmClock',mark('clock'),dayField,hour,text('UTC'),clear);
    function choose(i){
      active=i;if(values[i])page=Date.parse(values[i].slice(0,7)+'-01T00:00Z');render();
    }
    dayField.addEventListener('change',()=>{
      const d=dayField.value;if(!d||+d.slice(0,4)<1000){render();return;}
      values[active]=d;choose(active);
    });
    hour.addEventListener('input',()=>{times[active]=hour.value;clear.hidden=!hour.value;});
    tabs.append(start,mark('forward'),finish);
    box.append(make('mmDateLine',tabs,compare),make('mmStepper',before,title,after),grid,details);
    const versions=button('Включить предыдущие редакции',()=>{
      includeHistory=!includeHistory;versions.setAttribute('aria-pressed',String(includeHistory));
      versions.dataset.hint=includeHistory?'Поиск и в прошлых редакциях':'Включить предыдущие редакции';
      versions.setAttribute('aria-label',versions.dataset.hint);
    },'mmSoft mmOlder','history');
    versions.setAttribute('aria-pressed','false');
    box.querySelector('.mmDateLine').append(versions);
    const stamp=i=>values[i]+(times[i]?'T'+times[i]+'Z':'');
    const at=i=>Date.parse(times[i]?stamp(i):values[i]+'T23:59:59.999Z');
    const add=commit(box,'Применить срез',()=>{
      if(range&&(!values[0]||at(0)>at(1)))throw Error('Начало должно быть раньше конца среза.');
      insert((range?'['+stamp(0)+'](atlas:from) ':'')+'['+stamp(1)+'](atlas:date)'+(includeHistory?' [Все редакции](atlas:editions)':''));
    },'По дате поступления','forward');
    const fmt=(day,opt)=>new Date(day).toLocaleDateString('ru-RU',{timeZone:'UTC',...opt});
    function pick(s){
      values[active]=s;
      if(range&&values[0]&&values[0]>values[1]){
        if(active===0)values[1]=s;
        else{values.reverse();times.reverse();}
      }
      if(range)active=1-active;
      page=Date.parse(s.slice(0,7)+'-01T00:00Z');render();
    }
    function render(dir=0){
      const d=new Date(page),month=d.getUTCMonth();
      box.dataset.range=String(range);compare.setAttribute('aria-pressed',String(range));
      const stamp=fmt(page,{year:'numeric',month:'long'}).replace(/\s*г\.$/,'');
      title.textContent=stamp.charAt(0).toUpperCase()+stamp.slice(1);
      const first=page-((d.getUTCDay()+6)%7)*86400000;
      grid.replaceChildren(...days.map(day=>text(day,'mmDOW')));
      for(let i=0;i<42;i++){
        const day=new Date(first+i*86400000),s=day.toISOString().slice(0,10);
        const b=button(fmt(s,{dateStyle:'long'}),()=>pick(s),'mmDay');
        b.textContent=day.getUTCDate();b.dataset.date=s;
        b.classList.toggle('outside',day.getUTCMonth()!==month);
        b.classList.toggle('isToday',s===today);
        b.classList.toggle('between',range&&!!values[0]&&s>values[0]&&s<values[1]);
        b.setAttribute('aria-pressed',String(values[1]===s||range&&values[0]===s));
        const chosen=values[active]&&values[active].startsWith(d.toISOString().slice(0,7))?values[active]:new Date(page).toISOString().slice(0,10);
        b.tabIndex=s===chosen?0:-1;
        grid.append(b);
      }
      for(const [i,b] of [start,finish].entries()){
        b.textContent=values[i]?fmt(values[i],{day:'numeric',month:'short',year:'numeric'}).replace(/\s*г\.$/,''):'От даты';
        b.setAttribute('aria-pressed',String(active===i));
      }
      dayField.value=values[active];hour.value=times[active];clear.hidden=!hour.value;
      add.disabled=range&&!values[0];if(dir)pulse(grid,dir);
    }
    grid.addEventListener('keydown',e=>{
      const delta={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7}[e.key];
      if(!delta||!e.target.dataset.date)return;
      e.preventDefault();
      const neighbor=new Date(Date.parse(e.target.dataset.date)+delta*86400000).toISOString().slice(0,10);
      for(const b of grid.querySelectorAll('button'))b.tabIndex=-1;
      let el=grid.querySelector('[data-date="'+neighbor+'"]');
      if(!el){turn(Math.sign(delta));el=grid.querySelector('[data-date="'+neighbor+'"]');}
      if(el){for(const b of grid.querySelectorAll('button'))b.tabIndex=-1;el.tabIndex=0;el.focus();}
    });
    render();
  }
  const webKind={api:'API',strict:'Строгий',browser:'Браузер',direct:'Напрямую',feed:'Лента',account:'Аккаунт'};
  const webApps={
    serpapi:['SerpApi','https://serpapi.com/manage-api-key'],
    brave:['Brave Search','https://api-dashboard.search.brave.com/app/keys'],
    yandex:['Yandex Search','https://aistudio.yandex.ru/ru/docs/search-api/api-ref/authentication'],
    tavily:['Tavily','https://app.tavily.com/']
  };
  const savedRoute=kind=>{try{return localStorage.getItem('atlas-web-'+kind);}catch{return null;}};
  const saveRoute=(kind,k)=>{try{localStorage.setItem('atlas-web-'+kind,k);}catch{}};
  function webAccount(service,back){
    const [title,url]=webApps[service],box=begin(title+(service==='serpapi'?'':' API'),'mmWebKey',back);
    const connect=node('a','keyGuide','Как получить ключ');
    connect.href=url;connect.target='_blank';connect.rel='noopener noreferrer';connect.append(mark('out'));
    const account=flags().search.keys[service],key=field('Ключ API','','password','apiSecret');
    key.autocomplete='new-password';key.spellcheck=false;key.autocapitalize='none';key.maxLength=1024;
    const folder=field('Идентификатор каталога','','text','apiFolder');folder.spellcheck=false;folder.maxLength=50;
    box.append(connect);
    if(account)box.append(text(account==='env'?'Ключ задан в окружении клиента.':'Ключ активен до перезапуска клиента.','mmHelp'));
    box.append(make('apiEntry',mark('lock'),key));
    if(service==='yandex')box.append(make('apiEntry',mark('file'),folder));
    const note=text('Ключ останется в оперативной памяти клиента. Поиск расходует квоту API.','mmHelp');
    const update=async action=>{
      const value=key.value.trim(),id=folder.value.trim();
      if(action==='set'&&(!value||service==='yandex'&&!id))throw Error('Заполните данные для подключения.');
      const r=await api('websetup',{action,service,...(action==='set'?{key:value,folder:id}:{})});
      key.value=folder.value='';flags().search.keys=r.keys;
      if(box.isConnected)return returnSheet();
    };
    if(account==='session')box.append(button('Отключить до повторного ввода',()=>update('forget'),'forgetKey'));
    const ok=commit(box,'Применить до перезапуска',()=>update('set'),note);
    const ready=()=>ok.disabled=!key.value.trim()||service==='yandex'&&!folder.value.trim();
    key.addEventListener('input',ready);folder.addEventListener('input',ready);ready();toFocus(key);enter(key,ok);enter(folder,ok);
  }
  // Проверка состояния сама по себе не запускает браузер и не отправляет запрос.
  let bridgeTicket=0;
  async function bridgeStatus(action='status',plugin,manual=false){
    const key=++bridgeTicket;
    const {bridge}=await api('websetup',{action,plugin,manual});
    if(key===bridgeTicket){
      const services=flags().search;
      if(services&&bridge.plugins)services.plugins=bridge.plugins;
      bridgeState(bridge);
    }
    return bridge;
  }
  function webBridge(plugin,back,context='search'){
    record('bridge');
    const box=begin('Браузерный мост','mmBridge',back);
    const title=text('Проверяю подключение…','bridgeLabel'),intro=text('','mmHelp'),badge=mark('browser');
    title.setAttribute('role','status');
    const refresh=button('Обновить статус',()=>read('status'),'mmSoft bridgeRetry','refresh');
    const summary=make('connectState',badge,make('mmWords',title,intro),refresh);
    const help=node('details','bridgeGuide'),fold=node('summary','bridgeFold');
    fold.append(mark('file'),text('Расширение и подключение'),mark('chevron'));
    const stack=make('bridgeSteps'),note=text('','bridgeNotice');
    note.setAttribute('role','status');
    help.append(fold,stack);
    const check=button('Подключить',()=>read('connect'),'connectBridge','link',true);
    const more=button(back?context==='settings'?'К настройкам':'К поиску':'Закрыть',()=>returnSheet(),'mmAccept',back?'forward':'check');
    const bottom=make('mmEnd',check,more);
    const browser=node('select','bridgeBrowser');
    browser.setAttribute('aria-label','Браузер для установки расширения');
    for(const [k,label] of [['edge','Microsoft Edge'],['chrome','Google Chrome'],['browser','Яндекс Браузер']])browser.add(new Option(label,k));
    browser.value=navigator.userAgent.includes('Edg/')?'edge':navigator.userAgent.includes('YaBrowser/')?'browser':'chrome';
    const address=field('Адрес расширений','','text','bridgePath');
    browser.onchange=()=>{address.value=browser.value+'://extensions/';};
    browser.onchange();
    const location=(label,x)=>{
      const f=typeof x==='string'?node('code','bridgeFolder',x):x;
      const select=()=>{
        if(f===address){f.select();return;}
        const selection=getSelection();selection.removeAllRanges();selection.selectAllChildren(f);
      };
      f.tabIndex=0;f.readOnly=true;f.onclick=select;
      const b=button('Скопировать '+label.toLowerCase(),async()=>{
        try{await navigator.clipboard.writeText(f===address?f.value:x);notice('Скопировано');}
        catch{f.focus();select();notice('Путь выделен. Нажмите Ctrl+C.');}
      },'mmSoft','copy');
      return make('bridgeLocation',f,b);
    };
    const step=(i,txt,...parts)=>make('bridgeStep',text(i),make('bridgeWords',text(txt),...parts));
    const guide=b=>{
      const prepped=!!(b.prepared&&b.folder);
      const needsUpdate=prepped&&String(b.bundled||'').localeCompare(b.installed||'','en',{numeric:true})>0;
      const install=button(prepped?'Обновить файлы расширения':'Подготовить расширение',()=>read('prepare'),'prepareBridge','file',true);
      stack.replaceChildren();
      if(b.state==='missing'||plugin&&b.plugins?.[plugin]===false){
        const target=plugin==='google-search'?'«Google Поиск»':plugin==='yandex-search'?'«Яндекс Поиск»':'«Google Поиск» или «Яндекс Поиск»';
        stack.append(text('В Codex откройте каталог efnatii-search-preview и установите '+target+(b.required?' версии '+b.required:'')+'. Вернитесь сюда и обновите статус.','mmHelp'));
        if(b.state==='missing')return;
      }
      if(!prepped||needsUpdate){
        stack.append(text(prepped?'На диске версия '+b.installed+'. Доступна '+b.bundled+'.':'Подготовьте папку на этом устройстве. Браузер попросит вас выбрать её вручную.','mmHelp'),install);
      }
      stack.append(step('1','Откройте страницу расширений в нужном профиле.',browser,location('Адрес расширений',address)));
      stack.append(step('2','Включите режим разработчика и выберите «Загрузить распакованное расширение».',
        prepped?location('Путь к расширению',b.folder):text('Путь появится после подготовки.','mmHelp'),
        text('Если «Поисковый мост Codex» уже установлен, нажмите «Обновить» или «Перезагрузить» на его карточке.','mmHelp')));
      stack.append(step('3','В меню расширения включите «Принимать запросы Codex» в одном профиле. Когда вы вернётесь сюда, статус обновится автоматически.'));
      pulse(stack);
    };
    let busy=false,first=true,lastStatus='',recheck=0;
    async function read(action,automatic=false){
      if(busy||!box.isConnected)return;
      busy=true;
      if(!automatic)note.hidden=true;check.disabled=refresh.disabled=true;
      const old=stack.querySelector('.prepareBridge');if(old)old.disabled=true;
      box.classList.add('checking');
      if(!automatic)title.textContent=action==='prepare'?'Готовлю расширение…':action==='connect'?'Подключаю браузер…':'Проверяю подключение…';
      try{
        const b=await bridgeStatus(action,plugin,!first&&!automatic);if(!box.isConnected)return;
        const identity=JSON.stringify(b);
        if(automatic&&lastStatus===identity)return;
        lastStatus=identity;note.hidden=true;
        const ok=b.state==='ready',several=b.state==='multiple_extensions',missing=b.state==='missing';
        const unavailable=plugin&&b.plugins?.[plugin]===false;
        title.textContent=unavailable||missing?'Нужен поисковый плагин':ok?'Профиль подключён':several?'Активны несколько профилей':
          b.state==='outdated'?'Обновите расширение':b.state==='bridge_unavailable'?'Мост остановлен':'Нет связи с расширением';
        const available=b.plugins?['google-search','yandex-search'].filter(k=>b.plugins[k]).map(k=>k==='google-search'?'Google':'Яндекс').join(' и '):'Google и Яндекс';
        intro.textContent=ok?available+' · версия '+b.version:several?
          'Оставьте приём запросов включённым в одном профиле.':missing?'Выберите поисковую систему в Codex.':
          b.state==='outdated'?'Перезагрузите «Поисковый мост Codex» в браузере.':'Один мост для Google и Яндекса';
        box.classList.toggle('ready',ok&&!unavailable);box.dataset.state=b.state;
        check.hidden=missing||ok;
        const caption=b.state==='bridge_unavailable'?'Запустить мост':'Подключить';
        check.setAttribute('aria-label',caption);check.lastElementChild.textContent=caption;
        if(ok&&!unavailable){
          note.textContent=back&&context==='settings'?'Подключение можно использовать в меню «Интернет».':back?'Вернитесь к поиску. Ввод и поисковая система сохранены.':'В поле запроса нажмите «+» → «Интернет». Выберите поисковую систему, затем «Браузер» или «С вкладкой».';
          note.hidden=false;
        }else if(action==='prepare'&&b.prepared){
          note.textContent='Файлы готовы. Загрузите папку в браузере и включите приём запросов Codex.';
          note.hidden=false;
        }
        guide(b);
        if(first||!ok||unavailable)help.open=!ok||!!unavailable;
        first=false;
      }catch(e){
        if(!box.isConnected)return;
        lastStatus='';box.dataset.state='error';note.hidden=true;
        title.textContent=action==='prepare'?'Не удалось подготовить расширение':action==='connect'?'Не удалось подключить браузер':'Не удалось проверить мост';
        intro.textContent=e.message;
        box.classList.remove('ready');check.hidden=action==='prepare';
        if(!stack.childElementCount)guide({});
        help.open=true;
      }finally{
        box.classList.remove('checking');busy=false;check.disabled=refresh.disabled=false;if(old)old.disabled=false;
      }
    }
    box.append(summary,note,help,bottom);
    // Возврат из страницы расширений только читает статус. Установку и запуск инициирует человек.
    const onReturn=()=>{
      clearTimeout(recheck);
      if(!document.hidden)recheck=setTimeout(()=>read('status',true),375);
    };
    window.addEventListener('focus',onReturn);
    document.addEventListener('visibilitychange',onReturn);
    const removed=new MutationObserver(()=>{
      if(box.isConnected)return;
      window.removeEventListener('focus',onReturn);document.removeEventListener('visibilitychange',onReturn);
      clearTimeout(recheck);removed.disconnect();
    });
    removed.observe(body,{childList:true});
    read('status');
  }
  function webDefault(book,defaultProvider){
    const all=Object.keys(book);
    const chosen=settings().webRoute,saved=savedRoute(savedRoute('kind')==='ai'?'ai':'normal');
    const ids=[chosen==='chatgpt'?'chatgpt':null,saved,defaultProvider,savedRoute('normal'),...all];
    return ids.find(k=>all.includes(k)&&(k!=='chatgpt'||chosen!=='off'))||all[0];
  }
  function web(value,state={}){
    record('web');
    const prefs=flags(),services=prefs.search||{},book=services.book||{};
    const box=begin('Поиск в интернете','mmWeb'),available=Object.keys(book);
    if(!available.length){box.append(text('В настройках клиента нет доступных источников.','mmHelp'));return;}
    const first=available.includes(state.source)?state.source:webDefault(book,prefs.defaultProvider);
    let source=first,ai=!!book[source].ai,bridge,account;
    const query=field('Текст для поисковика',state.text??value,'textarea','mmPublic');
    query.rows=2;
    const modes=make('webMode engineChoice'),listed=make('mmProviders'),ways=make('webWays'),connection=make('webConnection'),connectionNote=text('','mmHelp');
    const again=()=>web(value,{source,text:query.value});
    const map=button('Карта веб-поиска',()=>ledger(again),'mmMap','route',true);
    const counter=text('','mmNumber');map.append(counter,mark('forward'));
    const note=text('','mmHelp');note.setAttribute('role','status');
    const webModel=modelField('webRoute',settings().gpt?.webRoute,c=>saveSettings({...settings(),gpt:{...settings().gpt,webRoute:c}}));
    const normal=button('Обычный поиск',()=>changeMode(false),'modelPick'),smart=button('Поиск с ИИ',()=>changeMode(true),'modelPick');
    normal.dataset.search='normal';smart.dataset.search='ai';modes.append(normal,smart);
    modes.setAttribute('role','group');modes.setAttribute('aria-label','Режим веб-поиска');
    listed.setAttribute('role','group');listed.setAttribute('aria-label','Поисковая система');
    ways.setAttribute('role','group');ways.setAttribute('aria-label','Способ подключения');
    const bridgeHelp=button('Браузерный мост и инструкция',()=>webBridge(undefined,again),'mmSoft webHelp','browser');
    const webTools=make('webTools',map,bridgeHelp);
    box.append(make('mmExactShare',mark('world'),query),modes,listed,ways,webModel,connection,webTools);
    const apply=commit(box,'Добавить в Markdown',()=>{
      const q=query.value.trim();
      if(!q||q.length>(book[source].limit||1800))throw Error('Сократите текст для этого источника.');
      saveRoute(ai?'ai':'normal',source);saveRoute('kind',ai?'ai':'normal');
      const next=source==='chatgpt'?'chatgpt':'off';
      if(settings().webRoute!==next)saveSettings({...settings(),webRoute:next});
      insert('['+escapeLabel(q)+'](web:'+(source==='brave'?'strict':source)+')');
    },note,'forward');
    const subset=v=>available.filter(k=>!!book[k].ai===v);
    const family=k=>subset(ai).filter(t=>book[k].name===book[t].name);
    const preferred=list=>[source,savedRoute(ai?'ai':'normal'),...list.filter(k=>services.keys[book[k].service]),...list.filter(k=>book[k].kind==='browser'&&services.plugins[book[k].plugin]),...list].find(k=>list.includes(k));
    function changeMode(value){
      const list=subset(value);if(!list.length)return;
      ai=value;choose(preferred(list));pulse(listed);
    }
    function status(){
      const t=book[source],strict=t.kind==='strict',limit=t.limit||1800;
      const need=t.service&&!services.keys[t.service],missing=t.plugin&&!services.plugins[t.plugin];
      const mode=t.kind==='browser'?'bridge':t.service?'api':null;
      const isGPT=source==='chatgpt',ready=!missing&&bridge?.state==='ready';
      const n=query.value.trim().length;
      const msg=missing?'Плагин не установлен':need?'Подключите '+webApps[t.service][0]+' API':strict?'Перед поиском проверьте список исключений':
        t.service?'Расход квоты '+webApps[t.service][0]:isGPT?(account?.ok?'Расход лимита Codex':account?.note||'Проверяю вход…'):
        t.kind==='browser'?(t.tab?'Откроется вкладка в подключённом браузере':ready?'Без открытия вкладки':'Сначала проверьте мост'):
        t.plugin?'Без аккаунта · сайт может запросить проверку':t.kind==='api'?'API без ключа':t.kind==='feed'?'Публичная лента':'Без аккаунта';
      note.textContent=n>limit?n+' / '+limit+' знаков':msg;
      const bridgeRequired=mode==='bridge'&&!ready;
      bridgeHelp.hidden=mode==='bridge'||!available.some(k=>book[k].kind==='browser');
      apply.disabled=!n||n>limit||!!missing||!!need||isGPT&&!account?.ok||bridgeRequired;
      if(bridgeRequired&&!missing)note.textContent=bridge?'Подключите браузер или выберите другой способ':'Проверяю браузер…';
      if(connection.dataset.source!==source){
        connection.dataset.source=source;connection.replaceChildren();
        connection.hidden=!mode;
        if(mode){
          const act=button(mode==='bridge'?'Подключить браузер':'Настроить API',()=>mode==='bridge'?webBridge(t.plugin,again):webAccount(t.service,again),'connectSearch',mode==='bridge'?'browser':'tune');
          act.append(connectionNote,mark('forward'));connection.append(act);
        }
      }
      connectionNote.textContent=mode==='bridge'?ready?'Мост подключён · '+bridge.version:missing?'Установить плагин · Инструкция':bridge?'Подключить мост · Инструкция':'Проверяю мост…':
        t.service?(need?'Указать ключ · ':'Ключ задан · ')+webApps[t.service][0]:'';
      connection.classList.toggle('ready',mode==='bridge'?ready:!need);
    }
    function choose(k){
      source=k;const t=book[k];ai=!!t.ai;
      normal.setAttribute('aria-pressed',String(!ai));smart.setAttribute('aria-pressed',String(ai));
      normal.disabled=!subset(false).length;smart.disabled=!subset(true).length;
      if(listed.dataset.mode!==String(ai)){
        listed.dataset.mode=String(ai);listed.replaceChildren();
        for(const name of new Set(subset(ai).map(x=>book[x].name))){
          const list=subset(ai).filter(x=>book[x].name===name);
          if(ai&&list.some(k=>book[k].service))list.sort((a,b)=>Number(!!book[b].plugin)-Number(!!book[a].plugin));
          const b=button(name,()=>choose(preferred(list)),'mmProvider');
          b.dataset.provider=list[0];b.dataset.name=name;listed.append(b);
        }
      }
      for(const b of listed.children)b.setAttribute('aria-pressed',String(b.dataset.name===t.name));
      const list=family(k);ways.replaceChildren();ways.hidden=list.length<2;
      if(!ways.hidden)for(const key of list){
        const b=button(book[key].tab?'С вкладкой':webKind[book[key].kind],()=>choose(key),'webWay');
        b.dataset.route=key;b.setAttribute('aria-pressed',String(key===k));
        if(book[key].kind==='strict')b.prepend(mark('lock'));
        ways.append(b);
      }
      webModel.hidden=k!=='chatgpt';if(!webModel.hidden)webModel.activate();
      status();
    }
    safe(async()=>{const r=await api('webmap',{limit:1});counter.textContent=String(r.total);})();
    if(available.includes('chatgpt'))safe(async()=>{account=await api('account');if(box.isConnected)status();})();
    if(available.some(k=>book[k].kind==='browser'))bridgeStatus().then(v=>{bridge=v;if(box.isConnected)status();}).catch(()=>{bridge={};if(box.isConnected)status();});
    query.addEventListener('input',status);enter(query,apply,true);choose(source);toFocus(query);
    if(state.setup==='bridge')webBridge(book[source].plugin,again);
    if(state.setup==='api'&&book[source].service)webAccount(book[source].service,again);
  }
  async function ledger(back=null){
    record('webmap');
    const box=begin('Карта веб-поиска','mmLedger',back);
    const find=field('Адрес или фрагмент', '', 'search');
    const add=button('Исключить адрес',async()=>{
      const s=find.value.trim();
      const u=urlValue(/^[a-z]+:\/\//i.test(s)?s:'https://'+s);
      if(!u)throw Error('Введите полный адрес страницы.');
      await api('webmap',{action:'block',url:u.href,confirm:true});if(!box.isConnected)return;
      find.value='';offset=0;rule='block';await draw();
    },'mmSoft','plus');
    const tabs=make('mmTabs'),list=make('mmRules'),line=make('mmLine',mark('search'),find,add);
    let offset=0,rule='',revision=0,timer;
    const past=button('Предыдущие адреса',async()=>{offset=Math.max(0,offset-6);await draw();},'mmSoft','left');
    const next=button('Ещё адреса',async()=>{offset+=6;await draw();},'mmSoft','forward');
    const counter=text('','mmHelp');counter.setAttribute('aria-live','polite');
    box.append(line,tabs,list,make('mmPager',past,counter,next));
    const filters=[['','Все','total'],['block','Запреты','blocked'],['skip','Просмотрено','skipped']].map(([value,label,key])=>{
      const b=button(label,async()=>{offset=0;rule=value;await draw();},'mmTab');
      const count=text('');b.append(count);tabs.append(b);return {value,b,count,key};
    });
    async function draw(){
      const local=++revision,q=find.value.trim();add.disabled=!q;
      const r=await api('webmap',{offset,limit:6,rule,find:q});if(!box.isConnected||local!==revision)return;
      if(!r.items.length&&offset&&r.count){offset=Math.max(0,offset-6);return draw();}
      list.replaceChildren();
      for(const f of filters){f.count.textContent=r[f.key];f.b.setAttribute('aria-pressed',String(f.value===rule));}
      for(const a of r.items){
        const u=new URL(a.url);
        let desc=u.pathname+u.search;
        try{desc=decodeURI(desc);}catch{}
        const meta=make('mmWords',text(u.hostname),text(desc==='/'?'Главная страница':desc,'mmHelp'));
        const control=a.personal?button('Снять свой запрет для '+a.url,async()=>{
          await api('webmap',{action:'remove',url:a.url,confirm:true});await draw();
        },'mmSoft','close'):a.rule==='block'?mark('lock'):button('Запретить '+a.url,async()=>{
          await api('webmap',{action:'block',url:a.url,confirm:true});await draw();
        },'mmSoft','block');
        if(!a.personal&&a.rule==='block')control.title='Запрет из публикации или общих правил';
        const entry=make('mmRule',mark(a.rule==='block'?'block':a.rule==='skip'?'clock':'route'),meta,control);
        entry.title=a.url;entry.dataset.rule=a.rule;list.append(entry);
      }
      if(!r.items.length)list.append(make('mmEmpty',mark('route'),text(q?'Адресов не найдено':'Список пуст')));
      counter.textContent=r.count?(offset+1)+'–'+(offset+r.items.length)+' из '+r.count:'';
      past.disabled=!offset;next.disabled=r.next==null;
      pulse(list);
    }
    find.addEventListener('input',()=>{clearTimeout(timer);offset=0;timer=setTimeout(safe(draw),145);});
    enter(find,add);toFocus(find);await draw();
  }
  function chips(initial,choices=[],onChange=()=>{},narrow=false){
    const set=new Set(initial||[]),box=make('mmTags'),items=make('mmChips'),list=make('mmSuggestions');
    const input=field('Новая метка');input.maxLength=120;
    input.setAttribute('aria-label','Метки');input.spellcheck=false;
    const normalize=s=>narrow?s.trim().replace(/\s+/g,'-'):s.trim().replace(/\s+/g,' ');
    const ok=t=>narrow?/^[а-яёa-z0-9-]+$/i.test(t):/^[\p{L}\p{N}][\p{L}\p{N} ._-]{0,47}$/u.test(t);
    const put=(s)=>{
      const tokens=s.split(/[,;+\n]/).map(normalize).filter(Boolean);
      if(!tokens.every(ok))throw Error(narrow?'В метке допустимы буквы, цифры и дефис.':'До 48 знаков. Начните с буквы или цифры.');
      const result=new Set([...set,...tokens]);
      if(result.size>32||narrow&&[...result].join('+').length>36)throw Error(narrow?'Для имени передачи доступны 36 знаков меток.':'Допустимо не больше 32 меток.');
      for(const t of tokens)set.add(t);input.value='';draw();
    };
    function draw(){
      items.replaceChildren();list.replaceChildren();
      for(const label of set){
        const item=button('Снять метку '+label,()=>{set.delete(label);draw();toFocus(input);},'mmTag');
        item.replaceChildren(text(label),mark('close'));items.append(item);
      }
      items.append(input);
      for(const label of [...new Set(choices.map(normalize))].filter(t=>ok(t)&&!set.has(t)).slice(0,6)){
        const b=button(label,()=>{put(label);toFocus(input);},'mmAddTag','plus',true);
        list.append(b);
      }
      list.hidden=!list.childElementCount;onChange([...set]);pulse(list);
    }
    input.addEventListener('keydown',safe(e=>{
      if(e.isComposing)return;
      if(['Enter',',',';','+'].includes(e.key)){e.preventDefault();put(input.value);toFocus(input);}
      else if(e.key==='Backspace'&&!input.value&&set.size){set.delete([...set].at(-1));draw();toFocus(input);}
    }));
    items.addEventListener('click',e=>{if(e.target===items)toFocus(input);});
    box.append(items,list);draw();
    return {box,input,read:()=>{if(input.value.trim())put(input.value);return [...set];}};
  }
  function tags(initial,choices,fn){
    const box=begin('Метки','mmTagBook'),c=chips(initial,choices);
    box.append(c.box);
    commit(box,'Применить метки',()=>{fn(c.read());close();},'Enter добавляет метку');
    toFocus(c.input);
  }
  function access(selected,fn){
    const box=begin('Доступ','mmAccess');
    const current=text('','mmHelp');
    const icon=mark('lock');const art=make('mmAccessArt',icon,current);
    let open=selected;
    const change=v=>{
      open=v;box.dataset.open=String(open);
      icon.replaceChildren(...mark(open?'pencil':'lock').childNodes);
      current.textContent=open?'Агент сможет предлагать новые редакции. Исходная версия останется в истории.':
        'Эта запись будет защищена от дальнейшей правки. Связывать с ней другие материалы можно.';
      pulse(art);
    };
    box.append(art,toggle('Разрешить правки','Для новой записи',selected,change));
    commit(box,'Применить доступ',()=>{fn(open);close();},'Зависит от правил хранилища');
    change(open);
  }
  function counter(f){
    const step=d=>{
      const n=Math.min(32,Math.max(1,Math.trunc(Number(f.value)||1)+d));
      f.value=String(n);f.dispatchEvent(new Event('input',{bubbles:true}));pulse(f,d);
    };
    const minus=button('На один проход меньше',()=>step(-1),'mmStep','minus');
    const plus=button('На один проход больше',()=>step(1),'mmStep','plus');
    f.inputMode='numeric';f.min='1';f.max='32';f.step='1';
    const sync=()=>{minus.disabled=+f.value<=1;plus.disabled=+f.value>=32;};
    sync();f.addEventListener('input',sync);
    return make('passFieldInput mmCounter',minus,f,plus);
  }
  function inlineNumbers(seed,times,dice){
    seed.inputMode='numeric';seed.autocomplete='off';seed.spellcheck=false;
    seed.placeholder='Случайный';
    const seedName=make('passField seedEdit',text('Seed','passLabel'),make('passFieldInput',seed,dice));
    const amountName=make('passField passEdit',text('Проходы','passLabel'),counter(times));
    for(const [box,input] of [[seedName,seed],[amountName,times]]){
      box.querySelector('.passLabel').onclick=()=>{input.focus();input.select();};
    }
    return {seedName,amountName};
  }
  const taskNames={engine:'Сводка',retrieval:'Поиск по смыслу',vision:'Изображения',edits:'Правки',webRoute:'Интернет'};
  const effortName={none:'Без рассуждения',minimal:'Минимум',low:'Низкий',medium:'Средний',high:'Высокий',xhigh:'Очень высокий',max:'Максимум',ultra:'Ультра',persistent:'Длительный'};
  const modelName=c=>c?.name||c?.model||'ChatGPT';
  const modelLine=c=>modelName(c)+(c?.effort?' · '+(effortName[c.effort]||c.effort):'');
  let catalog=null,expires=0;
  async function modelsFor(task,refresh=false){
    if(refresh||!catalog||Date.now()>expires){
      expires=Date.now()+60000;
      catalog=api('models',{refresh}).then(v=>v.items).catch(e=>{catalog=null;throw e;});
    }
    const list=(await catalog).filter(x=>task!=='vision'||x.images);
    if(!list.length)throw Error('Нет доступных моделей для этой задачи.');
    return list;
  }
  async function ensureGPT(task,selected){
    const list=await modelsFor(task);
    const row=selected?.model?list.find(x=>x.model===selected.model):list.find(x=>x.primary)||list[0];
    if(!row||selected?.effort&&!row.efforts.includes(selected.effort))throw Error('Обновите выбор модели · '+taskNames[task]);
    return {model:row.model,name:row.name,effort:selected?.effort||row.normal};
  }
  function modelField(task,choice,change){
    const label=taskNames[task];
    let current=choice,pending;
    const chip=button('Выбрать GPT · '+label,open,'profileGPT');
    chip.dataset.gpt=task;
    function paint(c,missing=false){
      chip.replaceChildren(text(c?modelName(c):'Выбрать модель','profileName'),text(missing?'Недоступно':effortName[c?.effort]||c?.effort||'','profileLevel'),mark('forward'));
      chip.setAttribute('aria-label',label+' · '+(missing?'Недоступно · ':'')+modelLine(c)+' · Выбрать модель и рассуждение');
      chip.classList.toggle('missing',missing);
    }
    paint(choice);
    chip.activate=()=>{
      if(pending||current?.model)return;
      pending=ensureGPT(task,current).then(v=>{if(!current?.model){current=v;paint(v);}}).catch(()=>paint(null,true)).finally(()=>pending=null);
    };
    async function open(){
      const pane=node('dialog','modelPicker');
      pane.setAttribute('aria-label',label+' · Модель и рассуждение');
      const title=text(label,'pickerTask'),note=text('','pickerHint');
      const back=button('Назад',()=>pane.close(),'modelBack','left');
      const reload=button('Обновить перечень моделей',()=>load(true),'modelReload','repeat');
      const first=make('modelStrip',back,title,reload);
      const models=make('modelList'),efforts=make('effortList');
      const modelBlock=make('modelGroup',text('Модель','pickerCaption'),models);
      const effortBlock=make('modelGroup',text('Рассуждение','pickerCaption'),efforts);
      let rows=[],selected=null,difficulty;
      const use=button('Выбрать модель',async()=>{
        if(!selected||use.disabled)return;
        const choice={model:selected.model,name:selected.name,effort:difficulty};
        use.disabled=true;
        try{await change(choice);current=choice;paint(current);pane.close();}
        catch(e){note.textContent=e.message;use.disabled=false;}
      },'useModel','check');
      use.disabled=true;
      pane.append(first,make('modelGrid',modelBlock,effortBlock),make('pickerFoot',note,use));
      pane.addEventListener('close',()=>{pane.remove();chip.focus({preventScroll:true});},{once:true});
      pane.addEventListener('keydown',e=>{
        e.stopPropagation();
        if(!['ArrowUp','ArrowDown','Home','End'].includes(e.key)||!e.target.closest('.modelList,.effortList'))return;
        e.preventDefault();const all=[...e.target.parentElement.children],offset=e.key==='ArrowUp'?-1:1;
        all[e.key==='Home'?0:e.key==='End'?all.length-1:(all.indexOf(e.target)+offset+all.length)%all.length].focus();
      });
      pane.addEventListener('click',e=>{
        if(e.target!==pane)return;
        const r=pane.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)pane.close();
      });
      body.append(pane);pane.showModal();
      if(!matchMedia('(prefers-reduced-motion: reduce)').matches)pane.animate([{opacity:0,transform:'translateY(6px) scale(.985)'},{opacity:1,transform:'none'}],{duration:180});
      function pickLevel(key){
        difficulty=key;
        for(const a of efforts.children)a.setAttribute('aria-pressed',String(key===a.dataset.effort));
        note.textContent=selected.model+(key?' · '+key:'');
        use.disabled=false;
      }
      function pickModel(x,value){
        selected=x;
        for(const a of models.children)a.setAttribute('aria-pressed',String(x.model===a.dataset.modelId));
        efforts.replaceChildren();
        for(const f of x.efforts){
          const option=button(effortName[f]||f,()=>pickLevel(f),'selectEffort');
          option.dataset.effort=f;
          if(f===x.normal)option.classList.add('standard');
          efforts.append(option);
        }
        if(!x.efforts.length)efforts.append(text('Задаёт модель','mmHelp'));
        pickLevel(x.efforts.includes(value)?value:x.normal);
      }
      async function load(refresh=false){
        reload.disabled=true;use.disabled=true;
        const preserve=selected?{model:selected.model,effort:difficulty}:current;
        for(const b of pane.querySelectorAll('.selectModel,.selectEffort'))b.disabled=true;
        note.textContent='Читаю список из Codex…';
        try{
          rows=await modelsFor(task,refresh);
          if(!pane.open)return;
          models.replaceChildren();
          for(const x of rows){
            const a=button(x.name,()=>pickModel(x,selected?.model===x.model?difficulty:current?.model===x.model?current.effort:undefined),'selectModel');
            a.dataset.modelId=x.model;
            if(x.primary)a.classList.add('standard');
            models.append(a);
          }
          const old=rows.find(r=>r.model===preserve?.model);
          pickModel(old||rows.find(r=>r.primary)||rows[0],old&&preserve.effort);
          if(!old&&preserve?.model){note.textContent='Прежняя модель недоступна. Выберите другую.';use.disabled=true;}
          models.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});
        }catch(e){note.textContent=e.message;models.replaceChildren();efforts.replaceChildren();}
        finally{reload.disabled=false;}
      }
      await load();
    }
    return chip;
  }
  function engineOptions(current,select,help,access){
    const wrap=make('engineChoice'),controls=[],values=[['extract','Выдержки'],['local','Локально'],['chatgpt','ChatGPT']];
    wrap.setAttribute('role','group');wrap.setAttribute('aria-label','Источник сводки');
    let account=null;
    const draw=()=>{
      for(const b of controls)b.setAttribute('aria-pressed',String(b.dataset.engine===current));
      if(help)help.textContent=current==='chatgpt'?(account?.ok?'Перед отправкой покажу фрагменты':account?.note||'Проверяю вход…'):
        current==='local'?'Qwen3.5 2B · llama.cpp · на устройстве':'Выдержки · без генерации';
    };
    for(const [k,name] of values){
      const b=button(name,async()=>{
        if(k==='chatgpt'&&!account?.ok)throw Error(account?.note||'Проверяю вход в ChatGPT.');
        if(current!==k){current=k;draw();await select(k);}
      },'modelPick');
      b.dataset.engine=k;
      b.disabled=k==='local'&&!flags().assistant||k==='chatgpt';
      controls.push(b);wrap.append(b);
    }
    draw();
    safe(async()=>{
      // При смене раздела элементы временно сняты с экрана. Ответ нужен и при возврате.
      account=await (access||api('account'));
      const g=controls[2];g.disabled=false;g.dataset.hint=account.note;
      g.classList.toggle('notReady',!account.ok);draw();
    })();
    return wrap;
  }
  function engine(back=null,host=null){
    const box=host?make('mm mmEngine'):begin('Модели клиента','mmEngine',back),s={...settings()},opts=flags();
    if(host)host.append(box);
    const result={...s,gpt:{...s.gpt}},device=text('','mmHelp');
    const more=button('Проходы',()=>{extra.hidden=!extra.hidden;more.setAttribute('aria-expanded',String(!extra.hidden));if(!extra.hidden)pulse(extra);},'mmPassMore','repeat',true);
    const extra=make('mmPassOptions'),seed=field('Seed',s.seed??'','text'),times=field('Проходы',s.passes||1,'number');
    const dice=button('Новый случайный seed',()=>{seed.value=String(crypto.getRandomValues(new Uint32Array(1))[0]%4294967295);pulse(seed);},'mmDice','dice');
    const {seedName,amountName}=inlineNumbers(seed,times,dice),line=make('passFields',seedName,amountName);
    const reuse=toggle('Учесть предыдущий ответ','',s.usePrevious!==false,v=>result.usePrevious=v);
    extra.append(line,reuse);
    extra.hidden=!s.passes&&s.seed==null;more.setAttribute('aria-expanded',String(!extra.hidden));
    const area=make('passOptions',more,extra);
    const select=k=>{
      result.engine=k;result.assistant=k!=='extract';area.hidden=!result.assistant;
      seedName.hidden=k!=='local';line.classList.toggle('onlyAmount',k==='chatgpt');
    };
    select(s.engine||(s.assistant?'local':'extract'));
    const roles=make('taskRoutes'),clouds=[];
    const hint=text('','mmHelp roleHelp');
    const tasks=[
      ['retrieval','Подбор источников',s.semantic&&opts.semantic,'Текст','Локально','GPT уточняет подбор после локального поиска.'],
      ['vision','Изображения',opts.vision,'OCR','Локально','GPT увидит изображение целиком, включая метаданные.'],
      ['edits','Правки',opts.assistant,'Правила','Локально','GPT предлагает замену, если правило не распознало правку.'],
      ['webRoute','Интернет',false,'Поисковик',null,'Только запросы, отмеченные для интернета.']
    ];
    const picks=new Map(['engine',...tasks.map(t=>t[0])].map(k=>[k,modelField(k,result.gpt[k],v=>result.gpt[k]=v)]));
    const describe=()=>{
      const cloud=['engine',...tasks.map(a=>a[0])].some(k=>result[k]==='chatgpt');
      hint.hidden=!cloud;device.hidden=cloud;
      for(const [k,f] of picks){f.hidden=result[k]!=='chatgpt';if(!f.hidden)f.activate();}
      hint.textContent='Перед отправкой покажу данные. Расходуется лимит Codex.';
    };
    for(const [key,label,on,off,local,description] of tasks){
      const line=make('taskRoute'),options=make('engineChoice');
      const available=key==='retrieval'?opts.semantic:key==='edits'?opts.assistant:key==='vision'?opts.vision:false;
      let mode=s[key]||(on?'local':'off');
      if(mode==='local'&&!available)mode='off';
      result[key]=mode;
      options.setAttribute('role','group');options.setAttribute('aria-label',label);
      const choose=v=>{
        result[key]=v;
        for(const item of options.children)item.setAttribute('aria-pressed',String(item.dataset.value===v));
        describe();
      };
      if(key==='webRoute')box.syncWeb=()=>{
        const next=settings().webRoute;
        if(next&&s.webRoute!==next){s.webRoute=next;choose(next);}
      };
      for(const [v,name] of [['off',off],['local',local],['chatgpt','GPT']]){
        if(!name)continue;
        const control=button(name,()=>choose(v),'modelPick');
        control.dataset.task=key;control.dataset.value=v;
        control.setAttribute('aria-label',label+' · '+name);
        control.disabled=v==='local'&&!available||v==='chatgpt';
        if(v==='chatgpt'){clouds.push(control);control.dataset.hint=description;}
        options.append(control);
      }
      line.append(text(label,'taskName'),options,picks.get(key));roles.append(line);choose(mode);
    }
    const access=api('account').catch(()=>({ok:false,note:'Не удалось проверить вход. Откройте настройки ещё раз.'}));
    safe(async()=>{
      const account=await access;
      for(const control of clouds){
        control.disabled=!account.ok||control.dataset.task==='webRoute'&&!opts.web?.includes('chatgpt');
        if(!account.ok)control.dataset.hint=account.note;
      }
    })();
    const group=engineOptions(result.engine,k=>{select(k);describe();},device,access);
    group.setAttribute('aria-label','Сводка и повторные ответы');
    const top=make('summaryChoice',text('Сводка','taskName'),group,picks.get('engine'));
    box.append(top,roles,area);
    describe();
    commit(box,'Применить',async()=>{
      for(const [k,control] of picks)if(!control.hidden)result.gpt[k]=await ensureGPT(k,result.gpt[k]);
      if(!extra.hidden&&result.assistant){
        if(result.engine==='local'&&seed.value&&(!/^\d{1,10}$/u.test(seed.value)||Number(seed.value)>4294967294))throw Error('Seed от 0 до 4294967294.');
        if(!times.value||!times.checkValidity())throw Error('За один раз можно запросить от 1 до 32 проходов.');
        result.passes=Number(times.value);result.seed=result.engine==='local'&&seed.value?Number(seed.value):undefined;
      }else{delete result.passes;delete result.seed;delete result.usePrevious;}
      const current=settings();
      for(const k of ['depth','semanticSources','reranker'])if(k in current)result[k]=current[k];
      if(s.webRoute!==current.webRoute&&result.webRoute===s.webRoute)result.webRoute=current.webRoute;
      if(result.webRoute==='off'&&savedRoute('ai')==='chatgpt'&&savedRoute('kind')==='ai')saveRoute('kind','normal');
      result.semantic=result.retrieval!=='off';saveSettings(result);if(host)close();else returnSheet();
    },make('deviceHelp',device,hint));
  }
  async function area(value){
    const box=begin('Область поиска','mmScope'),f=field('Проект, метка, объект или раздел',value,'search');
    const list=make('mmAreas');
    box.append(make('mmLine',mark('file'),f),list);
    const apply=()=>{const t=f.value.trim();if(t)insert('['+escapeLabel(t)+'](atlas:scope)');};
    const b=commit(box,'Вставить область',apply,'Без ограничения поиск идёт по всей памяти','forward');
    enter(f,b);toFocus(f);
    let names=[scope()];
    const draw=()=>{
      list.replaceChildren();b.disabled=!f.value.trim();
      const q=f.value.trim().toLowerCase();
      for(const s of [...new Set(names)].filter(v=>v&&v.toLowerCase().includes(q)).slice(0,9)){
        const choice=button(s,()=>{f.value=s;apply();},'mmArea',s===scope()?'file':'layers',true);
        choice.append(mark('out'));list.append(choice);
      }
    };
    f.addEventListener('input',draw);draw();
    const r=await api('targets');if(!box.isConnected)return;
    names.push(...r.items.map(t=>t.scope),...r.items.flatMap(t=>t.tags||[]),...r.items.map(t=>t.object));draw();
  }
  function consent(lines,perform,model=null){
    const box=begin('Внешний запрос','mmConsent');
    if(model){const pick=modelField('webRoute',model,c=>model=c);pick.classList.add('packetModel');box.append(pick);}
    for(const line of lines){
      box.append(make('mmDisclosure',mark('world'),make('mmWords',text(line.provider,'mmHelp'),text(line.label))));
      if(line.filter?.count){
        const list=node('details','mmFilterPreview');
        const title=node('summary','',line.filter.count+' исключений · '+(line.filter.host||'Brave Goggles'));
        const note=line.filter.host?'Номера и названия статей передаются этой Википедии.':'Вместе с запросом Brave получит указанные адреса. Нужен тариф с Goggles.';
        list.append(title,text(note,'mmHelp'),node('pre','',line.filter.payload));
        box.append(list);
      }
    }
    const quota=lines.some(l=>l.tab)?'Откроется вкладка в браузере'+(lines.some(l=>l.gpt||l.service)?' · расход квоты':''):lines.some(l=>l.gpt)?'ChatGPT · расход лимита Codex':lines.some(l=>l.service)?'Поиск расходует квоту API':lines.some(l=>l.filter?.count)?'Передать текст и исключения':'Отправить только эти фрагменты';
    commit(box,'Выполнить поиск',async()=>{close();await perform(model);},quota,'out');
  }
  function storage(value,preset,save,back=null){
    const box=begin('Интерфейс хранилища','mmStorage',back);
    const fieldUrl=field('Адрес интерфейса',value||preset||'','url');
    fieldUrl.placeholder='https://';
    fieldUrl.spellcheck=false;
    const reset=button('Убрать адрес на этом устройстве',()=>{
      save('');fieldUrl.value=preset||'';toFocus(fieldUrl);update();
    },'mmSoft','close');
    const line=make('mmLine',mark('link'),fieldUrl,reset);
    const description=text('','mmHelp');
    const open=button('Открыть в новой вкладке',()=>{
      const u=urlValue(fieldUrl.value);
      if(u)window.open(u.href,'_blank','noopener,noreferrer');
    },'mmSoft','out');
    const summary=make('mmDisclosure',mark('file'),make('mmWords',text('Локальная копия'),description),open);
    const note=text('','mmHelp');note.setAttribute('role','status');
    box.append(line,summary);
    const ok=commit(box,'Сохранить адрес',()=>{
      const url=urlValue(fieldUrl.value);
      if(!url)return;
      save(url.href);returnSheet();
    },note);
    function update(){
      const entry=fieldUrl.value.trim(),u=urlValue(entry);
      reset.hidden=!entry&&!value;ok.disabled=!u;open.hidden=!u;
      line.classList.toggle('hasError',!!entry&&!u);
      description.textContent='Внешняя страница откроется только по нажатию. Клиент использует локальный каталог.';
      note.textContent=entry&&!u?'Введите URL с http или https без пароля.':!entry?'Адрес сервера не указан.':'Ссылка сохраняется только в этом браузере.';
    }
    fieldUrl.addEventListener('input',update);enter(fieldUrl,ok);
    update();toFocus(fieldUrl);
  }
  return {webDefault,webApps,webAccount,savedRoute,saveRoute,modelField,modelLine,modelName,ensureGPT,taskNames,engineOptions,inlineNumbers,storage,link,dates,exact,web,webBridge,bridgeStatus,ledger,tags,access,engine,area,consent,chips,toggle,commit,begin,button,make,text,field,mark,pulse,enter};
};
