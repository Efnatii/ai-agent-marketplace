'use strict';
// Ход запросов живёт отдельно от камеры, поля ввода и открытого ответа.
window.AtlasActivity=function({view,compose,node,btn,act,spanIcon,api,project,focus,select,locate,review,notice,changed}){
  const dock=node('div',null,'runDock'),bar=node('div',null,'runBar'),menu=node('section',null,'runMenu');
  const toggle=btn('',()=>reveal(menu.hidden),'runList');
  const activeName=node('span',null,'runStage'),counter=node('span',null,'runCount');
  const clock=node('time',null,'runTime'),meter=node('span',null,'runMeter');
  const current=btn('',()=>pick(primary),'runCurrent');
  const copy=node('span',null,'runCopy'),reason=node('span',null,'runReason');
  const reviewLabel=node('span',null,'reviewLabel'),paused=spanIcon('pause');
  reviewLabel.append(spanIcon('inspect'),node('span','Проверить'));
  paused.classList.add('runPause');
  const sequence=s=>s.batchSize>1?s.batchPosition+' / '+s.batchSize:s.pass>1?'№ '+s.pass:'';
  const requestId=s=>s.batch||s.root||s.id;
  const purpose=s=>s.note?.replace(/^(Проверить|Жду подтверждения)\s*·\s*/u,'').replace(/^Проверьте фрагменты перед отправкой в GPT$/u,'Сводка по источникам')||'ChatGPT';
  const stop=act('stop','Остановить запрос',()=>cancel(primary),'stopRun');
  const head=node('div',null,'runHead'),headline=node('span'),all=node('div',null,'runRows');
  const dismiss=act('close','Скрыть список поиска',()=>reveal(false),'foldRun');
  const screen=node('div',null,'runAnnounce');
  screen.setAttribute('role','status');screen.setAttribute('aria-live','polite');
  menu.setAttribute('aria-label','Поиски проекта');menu.id='runMenu';
  toggle.setAttribute('aria-controls',menu.id);toggle.setAttribute('aria-label','Все поиски проекта');
  toggle.dataset.hint='Ход запросов';toggle.setAttribute('aria-expanded','false');
  copy.append(activeName,reason);
  toggle.append(meter,paused,counter);current.append(copy,clock,reviewLabel);bar.append(toggle,current,stop);
  head.append(headline,dismiss);menu.append(head,all);dock.append(bar,menu,screen);
  dock.hidden=menu.hidden=true;
  compose.append(dock);
  const books=new Map(),pending=new Map(),rows=new Map();
  let owner='',generation=0,serial=0,timer=0,elapsed=0,running=false,next=0,primary=null,alerts=0;
  const set=(el,t)=>{t=String(t??'');if(el.textContent!==t)el.textContent=t;};
  const book=id=>{if(!books.has(id))books.set(id,new Map());return books.get(id);};
  const active=()=>[...book(owner).values()].filter(s=>!s.done);
  const seconds=s=>{
    let n=Math.max(0,Math.floor((s.done?s.finishTime||s.ms||0:Date.now()-Date.parse(s.created))/1000));
    return Math.floor(n/60)+':'+String(n%60).padStart(2,'0');
  };
  const count=n=>n+' '+(n%100>10&&n%100<15?'запросов':n%10===1?'запрос':n%10>=2&&n%10<=4?'запроса':'запросов');
  function note(s,short=false){
    if(s.cancel)return 'Останавливаю…';
    if(s.stage==='consent')return ['Нужно подтверждение',sequence(s),purpose(s)].filter(Boolean).join(' · ');
    if(s.done){
      if(s.stage==='failed')return 'Вернуть текст';
      if(s.stage==='stopped')return 'Остановлено';
      if(s.stage!=='ready')return 'Запрос прерван';
      if(s.webIssue&&!s.links)return 'Проверить веб-поиск';
      if(s.links)return 'Ссылок · '+s.links;
      return s.note==='Готово с замечаниями'?'Нужна проверка':'Открыть ответ';
    }
    const position=s.position?' · № '+s.position:'';
    if(s.stage==='waiting')return (sequence(s)?sequence(s)+' · ':'')+(s.previous&&!s.position?'Жду предыдущий ответ':'В очереди')+position;
    const queue={semantic_wait:'Поиск по смыслу',summary_wait:'Сводка',gpt_wait:'GPT',web_wait:'Интернет'};
    if(queue[s.stage])return queue[s.stage]+' · в очереди'+position;
    if(s.position)return 'В очереди'+position;
    const pass=sequence(s)?'Проход '+sequence(s)+' · ':'';
    return pass+(short?({search:'Поиск по тексту',semantic:'Поиск по смыслу',parts:'Разбор вопроса',summary:'Подготовка сводки',prepare:'Подготовка',gpt:'Сводка GPT'})[s.stage]||s.note:s.note);
  }
  function tick(){
    if(dock.hidden||document.hidden)return;
    if(primary)set(clock,seconds(primary));
    if(!menu.hidden)for(const item of rows.values())set(item.time,seconds(item.status));
  }
  function reveal(on){
    menu.hidden=!on;toggle.setAttribute('aria-expanded',String(on));
    dock.classList.toggle('isOpen',on);
    if(on){paint();if(view.dataset.nav==='keys')all.querySelector('button')?.focus({preventScroll:true});}
    else {if(menu.contains(document.activeElement))toggle.focus({preventScroll:true});paint();}
  }
  async function pick(s){
    if(!s)return;
    reveal(false);
    if(s.stage==='consent')return review(s.id);
    if(s.stage==='failed'){s.recover();book(owner).delete(s.id);paint();return;}
    if(s.local)return;
    s.ack=true;select(s.id);paint();
  }
  async function cancel(s){
    if(!s||s.done||s.local||s.cancel)return;
    s.cancel=true;paint();
    try{await api('stop',{id:s.id});}
    catch(e){s.cancel=false;if(!/уже завершён/i.test(e.message))notice(e.message);}
    schedule(15);
  }
  function rowFor(s){
    let item=rows.get(s.id);
    if(!item){
      const el=node('div',null,'runRow'),label=node('b'),time=node('time',null,'runTime');
      const text=node('span',null,'runDetail'),line=node('span',null,'runLine');
      const read=btn('',()=>pick(item.status),'runRead');
      const map=act('network','На полотне',()=>{reveal(false);return locate(item.status);},'runLocate');
      const end=act('stop','Остановить запрос',()=>cancel(item.status),'runStop');
      read.append(label,text,line);el.append(read,time,map,end);el.dataset.job=s.id;
      item={status:s,el,read,label,time,text,line,end,map};rows.set(s.id,item);
    }
    item.status=s;
    const {el,label,text,line,end,map,read}=item;
    set(label,s.title);set(text,note(s));
    read.dataset.hint=s.title;
    read.setAttribute('aria-label',s.title+' · '+note(s));read.disabled=!!s.local&&!s.done;
    el.dataset.stage=s.stage;el.classList.toggle('finished',!!s.done);
    end.hidden=s.done||!!s.local;end.disabled=!!s.cancel;map.hidden=!!s.local;
    end.setAttribute('aria-label','Остановить · '+s.title);
    map.setAttribute('aria-label','Показать на полотне · '+s.title);
    line.style.setProperty('--fraction',String((s.progress||0)/100));
    line.setAttribute('role','progressbar');line.setAttribute('aria-label',note(s));
    line.setAttribute('aria-valuenow',String(s.progress||0));
    return el;
  }
  function paint(){
    const list=[...book(owner).values()],work=list.filter(s=>!s.done),ready=list.filter(s=>s.done);
    const watching=focus();
    const choose=(a,b)=>Number(b.id===watching)-Number(a.id===watching);
    const waiting=work.filter(s=>s.stage==='consent').sort(choose);
    const processing=work.filter(s=>s.stage!=='waiting'||!s.previous).sort(choose);
    primary=waiting[0]||processing[0]||work[0]||
      ready.find(s=>s.stage==='failed')||ready.filter(s=>!s.ack&&Date.now()-s.end<15000).at(-1)||(!menu.hidden&&ready.at(-1));
    clearInterval(elapsed);elapsed=0;
    if(!primary){dock.hidden=true;return;}
    const s=primary;
    dock.hidden=false;
    const amount=new Set(work.map(requestId)).size,multiple=amount>1,pausedForReview=s.stage==='consent';
    const title=s.title||'Поиск',brief=note(s,multiple||view.clientWidth<520);
    const summary=multiple?count(amount)+' · '+brief:brief;
    set(counter,amount);counter.hidden=!multiple;
    toggle.setAttribute('aria-label','Все поиски проекта'+(multiple?' · '+summary:''));
    set(activeName,pausedForReview?['Пауза',sequence(s),'ChatGPT'].filter(Boolean).join(' · '):brief);
    set(screen,summary);set(headline,work.length?'В работе · '+amount:'Поиски завершены');
    set(reason,pausedForReview?purpose(s)+(multiple?' · '+title:''):'');
    if(pausedForReview&&bar.dataset.stage!=='consent'){
      AtlasPrint.animate(bar,[{opacity:.65,translate:'0 5px'},{opacity:1,translate:'0 0'}],{duration:285});
    }
    dock.classList.toggle('awaitsReview',pausedForReview);
    bar.dataset.stage=s.stage;bar.classList.toggle('finished',!!s.done);
    reason.hidden=reviewLabel.hidden=!pausedForReview;
    clock.hidden=meter.hidden=pausedForReview;paused.toggleAttribute('hidden',!pausedForReview);
    current.setAttribute('aria-label',(pausedForReview?'Проверить перед отправкой в ChatGPT · ':'')+summary+' · '+title);
    current.dataset.hint=(pausedForReview?'Проверить или продолжить без GPT':'Открыть')+' · '+title;
    current.disabled=!!s.local&&!s.done;
    meter.style.setProperty('--done',(s.progress||1)+'%');
    meter.setAttribute('role','progressbar');meter.setAttribute('aria-valuenow',String(s.progress||0));
    meter.setAttribute('aria-label',s.note||summary);
    stop.hidden=s.done||!!s.local;stop.disabled=!!s.cancel;
    stop.dataset.hint=(s.batchSize>1?'Остановить серию':'Остановить')+' · '+title;stop.setAttribute('aria-label',stop.dataset.hint);
    if(!menu.hidden){
      const keys=new Set(list.map(t=>t.id));
      for(const [id,x] of rows)if(!keys.has(id)){x.el.remove();rows.delete(id);}
      let before=all.firstChild;
      for(const state of list.slice().reverse()){
        const el=rowFor(state);
        if(el!==before)all.insertBefore(el,before);
        before=el.nextSibling;
      }
    }
    tick();
    if(work.length)elapsed=setInterval(tick,500);
  }
  function schedule(ms=0){
    clearTimeout(timer);
    if(running){next=Date.now()+ms;return;}
    timer=setTimeout(poll,ms);
  }
  function merge(values){
    const items=book(owner),events=[];
    for(const item of values){
      const old=items.get(item.id);
      if(old&&!old.local&&(old.done&&!item.done||old.revision>item.revision||old.ms>item.ms&&!item.done&&old.revision===item.revision))continue;
      if(!old&&item.done)continue;
      const seen=old||{};
      if(item.done&&!seen.done){
        item.end=Date.now();item.finishTime=(item.ms||0)+(item.queueMs||0);
        if(item.id===focus()&&!item.webIssue)item.ack=true;
      }
      const fresh=!old||item.stage!==seen.stage||item.done!==seen.done||item.revision!==seen.revision;
      if(fresh)events.push({...item,structure:!old||seen.revision!==item.revision||item.done!==seen.done});
      Object.assign(seen,item);items.set(item.id,seen);
    }
    for(const [k,s] of items)if(items.size>60&&s.done&&!s.recover)items.delete(k);
    paint();if(events.length)changed(events);
  }
  async function poll(){
    clearTimeout(timer);
    if(!owner||running)return;
    const ticket=generation,pr=owner;
    running=true;next=0;
    try{
      const ids=active().filter(x=>!x.local).map(x=>x.id);
      const r=await api('activity',{project:pr,ids});
      if(ticket!==generation)return;
      alerts=0;merge(r.jobs);
    }catch(e){
      if(ticket===generation&&++alerts===2)notice('Ожидаю локальную службу. Запросы сохранены.');
    }finally{
      running=false;
      const open=active(),fresh=open.some(x=>!x.local&&Date.now()-Date.parse(x.created)<1500);
      const pace=!open.length?10000:fresh?130:430;
      schedule(next?Math.max(0,next-Date.now()):ticket!==generation?5:alerts?2500:document.hidden?3500:pace);
    }
  }
  function adopt(id){
    if(owner===id)return;
    generation++;owner=id;rows.clear();all.replaceChildren();
    reveal(false);schedule(0);
  }
  function start(pr,title,recover){
    const id='incoming'+(++serial),items=book(pr),rec={id,project:pr,local:true,title,stage:'send',created:new Date().toISOString(),done:false,progress:1,note:'Принимаю запрос'};
    items.set(id,rec);if(owner===pr)paint();
    return {
      update(note){rec.note=note;if(owner===pr)paint();},
      fail(restored){items.delete(id);if(!restored)items.set(id,{...rec,stage:'failed',done:true,end:Date.now(),recover});if(owner===pr)paint();},
      accept(s){
        const jobs=s.scheduled?.length?[s,...s.scheduled.slice(1).map(t=>({...t,title:s.title,progress:0,note:'Ожидает предыдущий ответ'}))]:[s];
        const entries=[...items];items.clear();
        for(const [key,x] of entries){
          if(key===id)for(const job of jobs){
            const seen=entries.find(([id])=>id===job.id)?.[1];
            items.set(job.id,seen||{...job});
          }
          else items.set(key,x);
        }
        if(owner===pr){paint();schedule(0);}
      }
    };
  }
  function track(s){
    if(s.project!==owner)return;
    if(s.done&&!book(owner).has(s.id))return;
    const t={...s};delete t.result;delete t.series;delete t.scheduled;
    merge([t]);if(!s.done)schedule(0);
  }
  function acknowledge(id){
    const s=book(owner).get(id);if(s?.done)s.ack=true;
    paint();
  }
  document.addEventListener('pointerdown',e=>{
    if(!menu.hidden&&!dock.contains(e.target))reveal(false);
  },true);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)schedule(0);});
  return {adopt,start,track,acknowledge,refresh:()=>schedule(0),repaint:paint,
    get busy(){return active().length>0;},get open(){return !menu.hidden;},hide(){if(!menu.hidden)reveal(false);}};
};
