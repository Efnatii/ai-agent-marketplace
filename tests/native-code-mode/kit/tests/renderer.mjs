// Read the actual DOM and use its own controls in the dedicated Win+Tab instance.
// No application scripts, UI resources or state stores are replaced.
import {assert,call,evaluate,readJson,observeMountedWidgets,run,attempt,profile,proof,rendererErrors,
  inspectedSessions,socket,delay,join,writeFile} from './renderer-base.mjs';
import {mkdir} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {exerciseFields} from './viewer-controls.mjs';
const cases=await readJson("targets.json");
const scenarioName = id => id.replace(/^v\d+-/u, '');
const specialPanel = id => ['prefs','code-mode','cold-view'].includes(scenarioName(id));
const plan=await readJson("plan-"+attempt+".json");
const dir=join(run,"frames-"+attempt);
await mkdir(dir);
const audit={pid:proof.pid,desktop:proof.desktop,app:proof.appSha256,attempt,profile:profile.candidate,scenes:[],exceptions:rendererErrors};
async function finishWelcomeWithoutFocus(){
  if(audit.welcome)return;
  const status=()=>evaluate(()=>({
    focused:document.hasFocus(),reduced:matchMedia('(prefers-reduced-motion: reduce)').matches,
    splash:!!document.querySelector('canvas[data-renderer-status]')&&!document.body.innerText.trim()
  }));
  const initial=await status();
  if(initial.focused || initial.reduced || !initial.splash)return;
  // The first-run animation otherwise waits for foreground focus. Change only
  // the test page media query while the welcome animation is on the screen.
  try{
    await call('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
    for(let i=0;i<25;i++){
      await delay(160);
      const current=await status();
      if(current.focused)throw Error('Test window gained focus');
      if(!current.splash)break;
    }
  }finally{
    await call('Emulation.setEmulatedMedia',{features:[]});
    const restored=await status();
    audit.welcome={initial,restored};
    assert.equal(restored.reduced,initial.reduced);
  }
}
let observe;
const started=Date.now();
const watch=setInterval(()=>{if(existsSync(join(run,'stop-'+attempt))){socket.close();process.exitCode=2;clearInterval(watch);}},95);
const capture=async (name,sid) => {
  const shot=await call('Page.captureScreenshot',{format:'png',fromSurface:true,captureBeyondViewport:false},sid);
  await writeFile(join(dir,name+'.png'),Buffer.from(shot.data,'base64'));
};
// Physical pixels of the visible stock client. Do not recast the guest's HTML into a second layout.
async function capturePanel(name){
  const measured=await evaluate(()=>{
    if(document.hasFocus())throw Error('Focus moved into the audit window');
    const all=[...document.querySelectorAll('iframe,webview')].filter(e=>e.getClientRects().length&&
       (e.tagName==='WEBVIEW'||/Native|Code Mode/i.test(e.title)));
    const r=all.at(-1)?.getBoundingClientRect();
    if(!r||r.width<140||r.height<16)return null;
    const top=Math.max(87,Math.floor(r.y)-39);
    const left=Math.max(0,Math.floor(r.x)-6),right=Math.min(innerWidth,Math.ceil(r.right)+6);
    const limit=Math.min(innerHeight-10,...[...document.querySelectorAll('[contenteditable=true]')]
      .filter(e=>e.getClientRects().length&&e.getBoundingClientRect().top>innerHeight*.5).map(e=>e.getBoundingClientRect().top-25));
    const bottom=Math.min(Math.floor(limit),Math.ceil(r.bottom)+7);
    if(bottom-top<44)return null;
    return {visible:all.length,full:r.bottom<=limit&&r.top>=top,guestHeight:r.height,guestWidth:r.width,
      clip:{x:left,y:top,width:right-left,height:bottom-top,scale:1}};
  });
  if(!measured)return null;
  // Keep the entire compositor frame. CDP clip scales certain embedded guest
  // surfaces relative to the host. A CSS viewport can show a pixel-exact
  // region of the original full screenshot without a second capture.
  return measured;
}
async function beginMotion(){
  const response=await call('Runtime.evaluate',{expression:'('+function(){
    const log=[],longTasks=[],gaps=[];
    let active=true,frames=0,previous,lastTick,maxGap=0,t0=performance.now(),peak=0,cost=0;
    const listener=new PerformanceObserver(entries=>{
      for(const item of entries.getEntries())longTasks.push([Math.round(item.startTime-t0),Math.round(item.duration)]);
    });
    if(PerformanceObserver.supportedEntryTypes.includes('longtask'))listener.observe({type:'longtask'});
    const step=t=>{
      if(!active)return;
      const start=performance.now();
      const rects=[...document.querySelectorAll('iframe,webview')]
        .filter(el=>el.tagName==='WEBVIEW'||/Native|Code Mode/i.test(el.title))
        .map(e=>e.getBoundingClientRect()).filter(r=>r.width>0&&r.height>0)
        .map(r=>[r.x,r.y,r.width,r.height].map(n=>Math.round(n*4)/4));
      peak=Math.max(peak,rects.length);
      if(lastTick!==undefined){
        const step=t-lastTick;
        maxGap=Math.max(maxGap,step);
        if(step>=40&&gaps.length<300)gaps.push({start:Math.round(lastTick-t0),end:Math.round(t-t0),ms:Math.round(step),
          before:log.at(-1)?.rects?.length??0,after:rects.length});
      }
      lastTick=t;
      ++frames;
      const key=JSON.stringify(rects);
      if(previous!==key){log.push({t:Math.round(t-t0),rects});previous=key}
      cost+=performance.now()-start;
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
    return {stop(){active=false;listener.disconnect();return {frames,peak,maxGap,gaps,log,cost,longTasks,ms:performance.now()-t0}}};
  }.toString()+')()'});
  assert(response.result?.objectId);
  return response.result.objectId;
}
async function endMotion(objectId){
  const state=await call('Runtime.callFunctionOn',{objectId,functionDeclaration:'function(){return this.stop()}',returnByValue:true});
  await call('Runtime.releaseObject',{objectId});
  return state.result.value;
}
const views=()=>evaluate(()=>{
  if(document.hasFocus())throw Error('The isolated renderer gained focus.');
  const frames=[...document.querySelectorAll('iframe,webview')].filter(e=>e.tagName==='WEBVIEW'||/Native|Code Mode/i.test(e.title));
  const prompt=document.body.innerText.match(/(?:Вы сказали|You said):\s*([^\n\r]+)/iu)?.[1]?.trim();
  return {url:location.pathname,prompt,frame:frames.map(e=>{let b=e.getBoundingClientRect();return [e.title,b.x,b.y,b.width,b.height]}),
      buttons:[...document.querySelectorAll('button')].map(e=>e.innerText?.trim()).filter(t=>t&&/Native|Сохранить|Отмена|Показать ещё|Провери|Дочитать|Настройки|Code Mode/.test(t)).slice(-22),
      baseline:document.body.innerText.slice(-410),width:innerWidth,height:innerHeight};
});
async function setupDisposableAccount(){
  const action=await evaluate(()=>{
    if(document.hasFocus())throw Error('The isolated window gained focus.');
    const body=document.body.innerText;
    if(!body || document.querySelector('[data-thread-id]'))return;
    const controls=[...document.querySelectorAll('button,label,input,[role=radio],[role=checkbox],a')].filter(x=>x.getClientRects().length);
    const press=(button,step)=>{
      if(!button || button.disabled || button.getAttribute('aria-disabled')==='true')return;
      button.click();
      return step;
    };
    const find=pattern=>controls.find(x=>pattern.test((x.innerText||x.getAttribute('aria-label')||'').trim()));
    // The second page keeps the transcript of the first question on screen.
    // Only act on visible controls of the disposable onboarding flow.
    if(/Пропустить настройку\?|Skip setup\?/i.test(body)){
      return press(find(/^(Перейти в ChatGPT|Go to ChatGPT|Skip setup|Go to Codex)$/i),'confirm-skip-onboarding');
    }
    if(!/Недавние|Recent chats/i.test(body)){
      const skip=find(/^(Пропустить|Пропустить этот шаг|Не сейчас|Skip|Skip this step|Not now)$/i);
      if(skip&&!skip.disabled&&skip.getAttribute('aria-disabled')!=='true')return press(skip,'skip-optional');
    }
    if(/Что лучше всего описывает вашу работу|best describes your work/i.test(body)){
      const personalized=controls.find(x=>(x.type==='checkbox' || x.getAttribute('role')==='checkbox') &&
        (x.checked || x.getAttribute('aria-checked')==='true' || x.getAttribute('data-state')==='checked'));
      if(personalized)return press(personalized,'disable-suggestions');
      const next=find(/^(Продолжить|Continue)$/);
      if(next&&!next.disabled&&next.getAttribute('aria-disabled')!=='true')return press(next,'confirm-test-role');
      return press(find(/^(Разработка|Engineering|Software development)$/i),'test-role-development');
    }
  });
  if(action)(audit.onboarding??=[]).push(action);
}
async function open({thread,title}) {
  for(let i=0;i<260;i++){
    if(i===24 || i===50)await finishWelcomeWithoutFocus();
    if(i>12&&i%3===0&&!audit.scenes[0].open&&(audit.onboarding?.length||0)<8)await setupDisposableAccount();
    const used=await evaluate(({thread,title,retry})=>{
      if(document.hasFocus())throw Error('The isolated renderer gained focus.');
      const nodes=[...document.querySelectorAll('[data-thread-id],a[href]')];
      const byId=nodes.find(e=>e.getAttribute('data-thread-id')===thread||e.getAttribute('href')?.endsWith('/'+thread));
      const labels=[...document.querySelectorAll('div,span')].filter(e=>!e.childElementCount&&e.getClientRects().length&&
        e.innerText?.trim()===title&&e.getBoundingClientRect().left<355);
      const target=byId||labels.at(0);
      const button=target?.closest('a,button,[role=button],[tabindex]')||byId;
      if(button?.getClientRects().length){
        button.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});
        button.click();return {text:button.innerText?.trim().slice(0,100),byId:!!byId};
      }
      if(retry>2 && retry%4===0){
        const bottom=[...document.querySelectorAll('div,nav')].filter(e=>{
          const r=e.getBoundingClientRect();
          return r.width>115&&r.right<300&&r.left<80&&r.height>165&&
            ['auto','scroll'].includes(getComputedStyle(e).overflowY)&&e.scrollHeight>e.clientHeight+30;
        })[0];
        if(bottom)bottom.scrollTop=bottom.scrollHeight;
        const more=[...document.querySelectorAll('button,[role=button],a,span')].find(e=>
          e.getBoundingClientRect().right<292 && e.getClientRects().length &&
          /^(Показать (?:ещ[её]|больше)(?: чатов)?|Загрузить ещ[её]|Show more|Load more)$/iu.test(e.innerText?.trim()||e.getAttribute('aria-label')||''));
        if(more)more.click();
      }
      return null;
    },{thread,title,retry:i});
    if(used)return used;
    if([18,80,150,230].includes(i)) {
      await capture('sidebar-loading-'+i);
      const state=await views();
      state.ready=await evaluate(()=>({
        state:document.readyState,visibility:document.visibilityState,
        controls:[...document.querySelectorAll('button,[role=button]')].filter(e=>e.getClientRects().length)
          .map(e=>[e.innerText?.slice(0,50),e.disabled,e.getAttribute('aria-disabled')]).slice(0,22),
        nodes:document.querySelectorAll('*').length,
        tree:[...document.querySelectorAll('body *')].slice(0,45).map(e=>[e.tagName,e.id,e.getAttribute('class')?.slice(0,110),e.getAttribute('role')]),
        pending:[...document.querySelectorAll('[aria-busy=true],[role=progressbar],[role=status]')].map(el=>el.getAttribute('aria-label')),
        resources:performance.getEntriesByType('resource').slice(-10).map(e=>[new URL(e.name,location.href).pathname.slice(0,80),Math.round(e.duration)]),
      }));
      state.sidebar=await evaluate(()=>[...document.querySelectorAll('button,[role=button],a,div,span')].filter(e=>
        e.getBoundingClientRect().right<300&&e.getClientRects().length&&!e.childElementCount&&
        (e.innerText?.trim()||e.getAttribute('aria-label'))).map(e=>(e.innerText||e.getAttribute('aria-label'))?.trim()?.slice(0,70)).slice(-30));
      const {targetInfos}=await call('Target.getTargets');
      state.pages=targetInfos.filter(t=>t.type==='page').map(t=>[t.title,t.url.split('?')[0].slice(0,120)]);
      await writeFile(join(dir,'screen-'+i+'.json'),JSON.stringify(state));
      if(i>=80&&state.baseline&&!state.baseline.includes('Недавн')&&/начать|продолжить|добро пожаловать|sign in|welcome/iu.test(state.baseline))throw Error('Первичная настройка профиля');
    }
    await delay(350);
  }
  throw Error('Нет строки чата '+title);
}
async function detach(ctx) {
  if(ctx?.sessionId) {inspectedSessions.delete(ctx.sessionId);await call('Target.detachFromTarget',{sessionId:ctx.sessionId}).catch(()=>{});}
}
async function findCtx(frame,scene) {
  const tgts=await call('Target.getTargets');
  const ids=tgts.targetInfos.filter(t=>['iframe','webview'].includes(t.type)).map(t=>t.targetId);
  for (const id of [...ids,undefined]) {
    let sid,keep=false;
    try {
      if(id)({sessionId:sid}=await call('Target.attachToTarget',{targetId:id,flatten:true}));
      const frames=[(await call('Page.getFrameTree',{},sid)).frameTree];
      for(const here of frames){
        frames.push(...(here.childFrames??[]));
        if(!sid && !here.frame.parentId)continue;
        try{
          const {executionContextId}=await call('Page.createIsolatedWorld',{frameId:here.frame.id,worldName:'Native public DOM check'},sid);
          const ctx={sessionId:sid,contextId:executionContextId};
          const result=await evaluate(()=>({widget:!!document.querySelector('.batch-bar,[data-native-settings],#native-code-history-list,.output-fold, .call-disclosure,.image-preview'),
            labels:[...document.querySelectorAll('[role=tab]')].map(e=>e.getAttribute('aria-label')||e.title||e.innerText),
            ready:document.readyState,width:innerWidth,height:innerHeight,visibility:document.visibilityState,
            title:document.title.slice(0,86),blurb:document.body?.innerText.slice(0,80)}),null,ctx);
          if(!result.widget&&!result.blurb)continue;
          const label=frame[0].replace(/^.*?MCP\s*/iu,'');
          const fits=result.labels.some(t=>t===label||t.startsWith(label+' ·'));
          scene.inspect??={};
          scene.inspect[here.frame.id]={...result,matches:fits,expected:label};
          const special=specialPanel(scene.name);
          if(result.ready==='complete'&&result.visibility==='visible'&&result.width>0&&result.height>0&&
              (fits||(special&&result.labels.length===0&&
                (result.title===label||/Native|Code Mode/iu.test(result.title+' '+result.blurb))))){
            scene.matched={frame:here.frame.id,owner:label,visibility:result.visibility,byCaption:fits};
            keep=true;
            if(sid){inspectedSessions.add(sid);await call('Runtime.enable',{},sid);}
            return ctx;
          }
        }catch{}
      }
    }catch{}finally{if(sid&&!keep)await detach({sessionId:sid});}
  }
}
function inspect() {
  const visible=e=>e?.getClientRects().length>0;
  const array=(s,d=document)=>[...d.querySelectorAll(s)].filter(visible);
  const tabs=array('[role=tab]').map(e=>({label:e.getAttribute('aria-label')||e.title||e.innerText,selected:e.getAttribute('aria-selected')==='true',
    failure:!!e.closest('[data-failed]'),color:getComputedStyle(e).color}));
  const fields=array('.output-fold').map(e=>{
    const body=e.querySelector(':scope>.output-fold-preview>.output-fold-body');
    const control=e.querySelector(':scope>.output-fold-preview>.output-disclosure');
    const rect=e.getBoundingClientRect();
    const text=body?.innerText??e.innerText;
    const c=control?.getBoundingClientRect();
    return {name:e.firstElementChild?.innerText?.split('\n')[0].slice(0,96),opened:control?.getAttribute('aria-expanded'),bar:visible(control),
      barWidth:c?.width,barHeight:c?.height,top:rect.top,height:rect.height,width:rect.width,
      ownControls:array(':scope>.output-fold-preview>.output-disclosure',e).length,overflow:body?body.scrollWidth-body.clientWidth:0,
      textSize:text.length,start:text.slice(0,240),end:text.slice(-96),
      classes:[...new Set(array('span',e).map(el=>el.className).filter(Boolean))].slice(0,24),
      langs:[...new Set(array('code',e).map(el=>el.className).filter(Boolean))]};
  });
  const bar=document.querySelector('.batch-bar');
  let tabStrip=bar?{width:bar.clientWidth,scrollWidth:bar.scrollWidth,x:bar.scrollLeft,scrollBar:getComputedStyle(bar).scrollbarWidth,overflow:getComputedStyle(bar).overflowX}:null;
  return {tabs,fields,tabStrip,visibility:document.visibilityState,details:array('summary').map(e=>e.innerText?.slice(0,85)),images:array('img').map(e=>[e.naturalWidth,e.naturalHeight,e.alt?.slice(0,32)]),
    text:document.body.innerText.slice(0,920),lang:document.documentElement.lang,view:document.documentElement.dataset.nativeView, width:innerWidth,height:innerHeight,total:document.documentElement.scrollHeight};
}
async function center(){
  return evaluate(()=>{
    if(document.hasFocus()) throw Error('Unexpected foreground for a test window.');
    const f=[...document.querySelectorAll("iframe,webview")].find(e=>e.getClientRects().length&&(e.tagName==='WEBVIEW'||/Native|Code Mode/i.test(e.title)));
    if(!f)return;
    const r=f.getBoundingClientRect();
    let sc=f.parentElement;
    while(sc&&!(sc.scrollHeight>sc.clientHeight+1&&['scroll','auto'].includes(getComputedStyle(sc).overflowY)))sc=sc.parentElement;
    if(sc&&(r.top<60||r.bottom>innerHeight-115))sc.scrollTop+=r.top-sc.getBoundingClientRect().top-50;
  });
}
async function exerciseHistory(scene,all=false,prefixOnly=false){
  const {ops}=await readJson(scene.source);
  const captions=[...new Set(ops.filter(e=>e.type==='mcpToolCall').map(e=>e.arguments?.title).filter(Boolean))];
  const control=async(kind,label)=>evaluate(({kind,label,captions})=>{
    if(document.hasFocus())throw Error('Focus moved into the audit window.');
    const root=document;
    const elms=[...root.querySelectorAll('button,[role=button],summary,[tabindex],span,div')].filter(e=>{
      if(!e.getClientRects().length)return false;
      const b=e.getBoundingClientRect();
      return b.left>300&&b.width>8&&b.height<90;
    });
    const controls=elms.map(e=>({label:e.innerText?.trim(),node:e.closest('button,[role=button],summary')||e.closest('[tabindex]')})).filter(r=>r.node);
    const groups=[...root.querySelectorAll('div[class*="group/activity-header"]')].filter(e=>e.getClientRects().length);
    const visible=groups.map(row=>({label:row.innerText.trim(),row,node:row.querySelector('button[aria-expanded],[role=button][aria-expanded],summary')||row})).filter(row=>captions.includes(row.label));
    if(kind==='labels')return {titles:[...new Set(visible.map(e=>e.label))],
      headers:groups.map(e=>({label:e.innerText.trim().slice(0,120),control:e.querySelector('button[aria-expanded]')?.getAttribute('aria-expanded')})).slice(0,140),
      controls:[...new Set(controls.filter(z=>z.label&&z.label.length<88).map(r=>r.label))].slice(0,30)};
    const hit=kind==='open'?controls.find(e=>e.node.matches('button,[role=button],summary')&&/^(Время работы|Worked for|Использов[а-я]+ интеграци|Used .*integration)/iu.test(e.label)):
      visible.filter(e=>e.label===label).at(-1);
    if(!hit)return null;
    hit.node.scrollIntoView({block:'center',behavior:'instant'});
    if(hit.node.getBoundingClientRect().height>122)return null;
    const text=hit.label;
    hit.node.click();
    return text;
  },{kind,label,captions});
  const h=scene.history={calls:captions.length,states:[]};
  h.group=await control('open');
  await delay(910);
  h.nested=await evaluate(()=>{
    if(document.hasFocus())throw Error('Focus moved into the audit window.');
    const subgroups=[...document.querySelectorAll('div[class*="group/activity-header"]')].filter(e=>
      e.getClientRects().length&&e.getBoundingClientRect().left>300&&
      /^(Использовал[аи]? интеграци|Used .*Native)/iu.test(e.innerText?.trim())&&/Native/i.test(e.innerText));
    const debug=[];
    const signature=e=>({tag:e.tagName,role:e.getAttribute('role'),expanded:e.getAttribute('aria-expanded'),tab:e.tabIndex,
      className:e.className?.toString()?.slice(0,125),rect:[e.getBoundingClientRect().width,e.getBoundingClientRect().height]});
    const branches=[...document.querySelectorAll('span')].filter(e=>e.getClientRects().length&&e.getBoundingClientRect().left>300&&
      /^(Использовал[аи]? интеграци|Used .*Native)/iu.test(e.innerText?.trim())&&/Native/i.test(e.innerText))
      .filter(e=>!e.querySelector('span')||e.querySelector('span').innerText!==e.innerText);
    for (const root of branches.slice(0,2)){
      const path=[];let elm=root;
      for(let d=0;d<14&&elm;d++,elm=elm.parentElement){
        const row=signature(elm);
        path.push({...row,actions:[...elm.querySelectorAll('button,[role=button],summary')].slice(0,4).map(signature)});
        if(row.rect[1]>148)break;
      }
      debug.push({branch:path});
    }
    for (const q of subgroups){
      const b=q.querySelector('button[aria-expanded="false"]');
      debug.push({text:q.innerText.slice(0,120),interactive:!!b});
      if(b)b.click();
    }
    return debug;
  });
  if(h.nested)await delay(600);
  h.rows=await control('labels');
  await capture(scene.prefix+'-history');
  const available=h.rows.titles;
  const subset=prefixOnly?available.filter(x=>available.some(q=>q!==x&&q.startsWith(x))):
    all||scenarioName(scene.name)==='follow'?available:[...new Set([available[0],available[Math.floor(available.length/2)],available.at(-1)])].filter(Boolean);
  for(const [j,label] of subset.entries()){
    const before=await views();
    const clicked=await control('pick',label);if(!clicked)break;
    await delay(670);const opened=await views();
    const describe=()=>evaluate(label=>{
      const whole=document.body.innerText;
      const rows=[...document.querySelectorAll('div[class*="group/activity-header"]')].filter(e=>e.getClientRects().length&&e.innerText.trim()===label);
      const row=rows.at(-1);
      const expanded=row?.querySelector('button[aria-expanded]')?.getAttribute('aria-expanded');
      const i=whole.split('\n').findIndex(line=>line.trim()===label);
      return {bytes:whole.length,frames:[...document.querySelectorAll('iframe,webview')].filter(e=>e.getClientRects().length).length,
        aria:expanded,matched:rows.length,near:i<0?'':whole.split('\n').slice(i+1,i+39).join('\n').slice(0,650),text:whole.split('\n').filter(t=>t.length>1).slice(-43)};
    },label);
    const details=await describe();await capture(scene.prefix+'-history-detail-'+j);
    const closed=await control('pick',label);await delay(540);const after=await describe();
    await capture(scene.prefix+'-history-return-'+j);
    h.states.push({label,clicked,closed,before:before.frame.length,during:opened.frame.length,details,after});
  }
}
async function visit(id,name,options){
  const task=cases[name],prefix=String(id).padStart(2,'0')+'-'+name;
  assert(task);
  const scene={prefix,name,thread:task.thread,source:task.proof,openedAt:Date.now()-started,samples:[],tabs:[]};
  audit.scenes.push(scene);
  let ctx,watchMotion;
  try {
    watchMotion=await beginMotion();
    scene.open=await open(task);
    const start=Date.now();
    let coherent=0;
    for(let i=0;Date.now()-start<39000;i++){
      const v=await views();
      const last=scene.samples.at(-1);
      if(!last||JSON.stringify(last.f)!==JSON.stringify(v.frame)||last.url!==v.url)
        scene.samples.push({t:Date.now()-start,url:v.url,f:v.frame});
      const visible=v.frame.filter(f=>f[3]>0&&f[4]>38);
      if((!task.widgets||task.probe&&task.states.includes('failed'))&&v.prompt===task.title&&Date.now()-start>8500&&!visible.length) {
        scene.nonWidget=v;
        await capture(prefix+'-row');
        scene.historyButton=await evaluate(()=>{
          if(document.hasFocus())throw Error('Focus moved to test window');
          const button=[...document.querySelectorAll('button,[role=button],summary')].find(e=>e.getClientRects().length&&/^(Время работы|Worked for|Использов[а-я]+ интеграци|Used .*integration)/iu.test(e.innerText?.trim()));
          if(button){button.click();return button.innerText?.slice(0,98);}
        });
        await delay(460);scene.row=await views();await capture(prefix+'-expanded');
        scene.detailTitle=await evaluate(title=>{
          if(document.hasFocus())throw Error('Foreground changed');
          const label=[...document.querySelectorAll('button,[role=button],summary,span,div')].find(e=>!e.childElementCount&&e.getClientRects().length&&
            e.getBoundingClientRect().left>282&&e.innerText?.trim()===title);
          const control=label?.closest('button,[role=button],summary,[tabindex]');
          if(control){control.click();return control.innerText?.trim().slice(0,87);}
        },scene.row.baseline.match(/Время работы: [^\n]+\n([^\n]+)/u)?.[1]);
        await delay(420);scene.errorDetail=await views();await capture(prefix+'-detail');
        scene.finished=Date.now()-started;return;
      }
      if(visible.length>0&&(v.url.includes(task.thread)||v.prompt===task.title)) {
        ++coherent;
        if(coherent>=2 && (ctx=await findCtx(visible.at(-1),scene)))break;
      }else coherent=0;
      if(i===16)await capture(prefix+'-loading');
      await delay(i<26?135:420);
    }
    scene.loaded=Date.now()-start;
    scene.host=await views();
    if(!ctx)throw Error('Виджет не появился для '+task.title);
    await delay(460);
    scene.initial=await evaluate(inspect,null,ctx);
    for(let i=0;i<80&&(!scene.initial.tabs.length||!scene.initial.fields.length)&&!specialPanel(name);i++){
      await delay(125);scene.initial=await evaluate(inspect,null,ctx);
    }
    if (scenarioName(name)==='padded'){
      scene.steady=await evaluate(async()=>{
        const first=performance.now();
        const lines=[];
        let frames=0,previous=null,text;
        while(performance.now()-first<2650){
          await new Promise(requestAnimationFrame);
          if(document.visibilityState!=='visible')throw Error('Test card is not visible');
          const output=[...document.querySelectorAll('.output-fold-preview')].find(p=>p.querySelector('figcaption')?.textContent.startsWith('Вывод'));
          const code=output?.querySelector('code');
          if(!code)throw Error('Missing PowerShell output');
          text=code.textContent;
          const rect=output.getBoundingClientRect();
          const values=[document.body.offsetHeight,rect.y,rect.height,
            output.querySelectorAll(':scope > .output-disclosure:not([hidden])').length];
          const signature=values.join('/');
          if(previous!==signature)lines.push({at:Math.round(performance.now()-first),values});
          previous=signature;
          ++frames;
        }
        return {frames,lines,rows:text.split('\n').length,process:text.includes('pythonw'),tail:text.match(/[\r\n]+$/)?.[0].length||0};
      },null,ctx);
      assert(scene.steady.process && scene.steady.tail>=2 && scene.steady.frames>=10,'Incomplete Format-List sample');
      assert.equal(scene.steady.lines.length,1,'PowerShell output changed height while idle');
    } else await delay(options.motion?2400:450);
    scene.motion=await endMotion(watchMotion);watchMotion=undefined;
    await capture(prefix+'-open');
    await center();await delay(220);
    await capture(prefix+'-window');
    scene.crop=await capturePanel(prefix+'-window');
    if(options.history)await exerciseHistory(scene,options.allHistory,options.prefixHistory);
    if(options.all&&specialPanel(name)&&!scene.initial.tabs.length){
      scene.panel=await evaluate(()=>({title:document.title,sections:[...document.querySelectorAll('summary')].map(e=>e.innerText?.trim()).filter(Boolean),
        selectors:[...document.querySelectorAll('select')].filter(s=>s.getClientRects().length).map(s=>({id:s.id,items:[...s.options].map(o=>[o.value,o.text]),current:s.value}))}),null,ctx);
    }
    if(options.all){
      const size=scene.initial.tabs.length;
      for(let j=0;j<size;j++){
        const ok=await evaluate(index=>{
          const el=[...document.querySelectorAll('[role=tab]')].filter(e=>e.getClientRects().length)[index];
          if(!el||document.visibilityState!=='visible')return false;
          el.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});el.click();return true;
        },j,ctx);
        if(!ok)throw Error('Скрытая или потерянная вкладка '+j);
        await delay(330);
        let snap=await evaluate(inspect,null,ctx);
        for(let i=0;i<16 && (!snap.tabs[j]?.selected||/загрузка|получаю|открываю|Загружаем/iu.test(snap.text));i++){
          await delay(200);snap=await evaluate(inspect,null,ctx);
        }
        assert(snap.visibility==='visible'&&snap.tabs[j]?.selected,'Вкладка не активна '+j);
        await center();await delay(125);
        const file=prefix+'-'+String(j).padStart(2,'0');
        await capture(file);
        const crop=await capturePanel(file);
        if(ctx.sessionId)await capture(file+'-inner',ctx.sessionId).catch(()=>{});
        scene.tabs.push({j,file,crop,...snap});
        if(options.deep)await exerciseFields({scene,file,j,tab:scene.tabs.at(-1),ctx,inspect,evaluate,views,center,capture,delay});
      }
    }
    scene.last=await views();
    scene.finished=Date.now()-started;
  }finally{if(watchMotion)scene.motion=await endMotion(watchMotion).catch(()=>null);await detach(ctx);}
}
try {
  inspectedSessions.add(undefined);
  await call('Runtime.enable');
  await call('Log.enable');
  // The first-run Activity tip may overlap the toolbar. Dismiss only its
  // ordinary close control in this isolated, non-foreground test window.
  audit.tip=await evaluate(()=>{
    if(document.hasFocus())throw Error('Focus moved to test window');
    let node=[...document.querySelectorAll('div,span,strong,p,h2,h3')].find(el=>
      !el.childElementCount&&el.getClientRects().length&&el.innerText?.trim()==='Посмотреть активность');
    for(let i=0;i<5&&node;i++,node=node.parentElement){
      const buttons=[...node.querySelectorAll('button')].filter(e=>e.getClientRects().length);
      if(buttons.length===1&&node.innerText?.includes('непрочитанные')&&node.innerText?.length<180&&
        /Закрыть|Close|Dismiss|Скрыть/iu.test(buttons[0].ariaLabel||buttons[0].title||'')){
        buttons[0].click();return 'dismissed';
      }
    }
    return 'absent or no recognized control';
  });
  observe=await observeMountedWidgets();
  for(let k=0;k<plan.scenes.length;k++){
    const scenario=plan.scenes[k];
    await visit(k,scenario,plan);
    await writeFile(join(dir,'partial.json'),JSON.stringify(audit));
  }
}catch(e){
  audit.error=String(e?.stack||e).slice(0,520);
  audit.state=await views().catch(()=>null);
  await capture('failure').catch(()=>{});
  process.exitCode=1;
}finally{
  if(observe){
    const val=await call('Runtime.callFunctionOn',{objectId:observe,functionDeclaration:'function(){return this.finish()}',returnByValue:true}).catch(()=>null);
    audit.mounts=val?.result?.value;
  }
  audit.finished=Date.now()-started;
  await writeFile(join(dir,'renderer.json'),JSON.stringify(audit,null,2));
  if(!audit.error)await writeFile(join(run,'desktop-launch-'+attempt+'.done'),'observed');
  clearInterval(watch);socket.close();
}
