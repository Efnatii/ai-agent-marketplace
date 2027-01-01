'use strict';
// Подключаемые элементы рабочего места. Внешние запросы возможны только через подтверждение основного поля.
window.AtlasTools=function({show,body,close,api,insert,escapeLabel,icon,notice,providers,scope,settings,flags,saveSettings,review,readSample}){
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
  function web(value,state={}){
    const box=begin('Поиск в интернете','mmWeb'),prefs=flags();
    const available=prefs.web?.length?prefs.web:['wikipedia'];
    let source=state.source||available[0];
    const query=field('Только этот текст получит поисковик',state.text??value,'textarea','mmPublic');
    query.maxLength=1800;query.rows=3;
    const listed=make('mmProviders');
    const map=button('Карта веб-поиска',()=>ledger(()=>web(value,{source,text:query.value})),'mmMap','route',true);
    const counter=text('','mmNumber');map.append(counter,mark('forward'));
    const note=text('','mmHelp');
    box.append(make('mmExactShare',mark('world'),query),listed,map);
    const apply=commit(box,'Добавить в Markdown',()=>{
      const q=query.value.trim();
      if(!q||q.length>1800)throw Error('Для внешнего поиска выберите фрагмент до 1 800 знаков.');
      insert('['+escapeLabel(q)+'](web:'+(source==='brave'?'strict':source)+')');
    },note,'forward');
    const buttons=[];
    const choose=k=>{
      source=k;
      for(const b of buttons)b.setAttribute('aria-pressed',String(k===b.dataset.provider));
      const strict=k==='brave';
      note.textContent=strict?(prefs.strictProvider?'Передача только с согласованным списком запретов':'Строгий поиск требует ключ Brave'):
        'Повторы исключаются на устройстве';
      apply.disabled=!query.value.trim()||strict&&!prefs.strictProvider||query.value.length>1800;
    };
    for(const k of available){
      const name=k==='brave'?'Brave':providers[k]||k;
      const b=button(name,()=>choose(k),'mmProvider');b.dataset.provider=k;
      if(k==='brave'){b.append(mark('lock'));b.dataset.hint='Строгие исключения у провайдера';}
      listed.append(b);buttons.push(b);
    }
    safe(async()=>{const r=await api('webmap',{limit:1});counter.textContent=String(r.total);})();
    query.addEventListener('input',()=>choose(source));enter(query,apply,true);choose(source);toFocus(query);
  }
  async function ledger(back=null){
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
  function engine(){
    const box=begin('Сборка ответа','mmEngine'),s=settings(),opts=flags();
    const result={...s},device=text('На устройстве','mmHelp');
    const more=button('Проходы',()=>{extra.hidden=!extra.hidden;more.setAttribute('aria-expanded',String(!extra.hidden));if(!extra.hidden)pulse(extra);},'mmPassMore','repeat',true);
    const extra=make('mmPassOptions'),seed=field('Seed',s.seed??'','text'),times=field('Проходы',s.passes||1,'number');
    const dice=button('Новый случайный seed',()=>{seed.value=String(crypto.getRandomValues(new Uint32Array(1))[0]%4294967295);pulse(seed);},'mmDice','dice');
    const {seedName,amountName}=inlineNumbers(seed,times,dice),line=make('passFields',seedName,amountName);
    const reuse=toggle('Учесть предыдущий ответ','',s.usePrevious!==false,v=>result.usePrevious=v);
    extra.append(line,reuse);
    extra.hidden=!s.passes&&s.seed==null;more.setAttribute('aria-expanded',String(!extra.hidden));
    const area=make('passOptions',more,extra);area.hidden=!s.assistant;
    box.append(toggle('По смыслу','Сопоставить фрагменты с вопросом',s.semantic,v=>result.semantic=v,!opts.semantic),
      toggle('Локальная модель','Черновик с проверкой ссылок',s.assistant,v=>{result.assistant=v;area.hidden=!v;},!opts.assistant));
    if(opts.assistant)box.append(area);
    commit(box,'Применить',()=>{
      if(!extra.hidden&&result.assistant){
        if(seed.value&&(!/^\d{1,10}$/u.test(seed.value)||Number(seed.value)>4294967294))throw Error('Seed от 0 до 4294967294.');
        if(!times.value||!times.checkValidity())throw Error('За один раз можно запросить от 1 до 32 проходов.');
        result.passes=Number(times.value);result.seed=seed.value?Number(seed.value):undefined;
      }else{delete result.passes;delete result.seed;delete result.usePrevious;}
      saveSettings(result);close();
    },device);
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
  function consent(lines,perform){
    const box=begin('Внешний запрос','mmConsent');
    for(const line of lines){
      const split=line.indexOf(' · ');
      box.append(make('mmDisclosure',mark('world'),make('mmWords',text(line.slice(0,split),'mmHelp'),text(line.slice(split+3)))));
    }
    commit(box,'Выполнить поиск',async()=>{close();await perform();},'Отправить только эти фрагменты','out');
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
      save(url.href);close();
    },note);
    function update(){
      const entry=fieldUrl.value.trim(),u=urlValue(entry);
      reset.hidden=!entry&&!value;ok.disabled=!u;open.hidden=!u;
      line.classList.toggle('hasError',!!entry&&!u);
      description.textContent='Поиск работает на этом устройстве. Сервер открывается в браузере по ссылке.';
      note.textContent=entry&&!u?'Введите URL с http или https без пароля.':!entry?'Адрес сервера не указан.':'Ссылка сохраняется только в этом браузере.';
    }
    fieldUrl.addEventListener('input',update);enter(fieldUrl,ok);
    update();toFocus(fieldUrl);
  }
  return {inlineNumbers,storage,link,dates,exact,web,ledger,tags,access,engine,area,consent,chips,toggle,commit,begin,button,make,text,field,mark,pulse,enter};
};
