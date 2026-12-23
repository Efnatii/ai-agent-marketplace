const [pw,chrome,folder]=process.argv.slice(2);
if (!pw || !chrome || !folder || process.argv.length!==5) throw Error('Нужны playwright-core, путь к Chromium и новая папка для снимков');
const html=require('node:path').resolve(__dirname,'../kit/docs/source-viewer.html');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),{pathToFileURL}=require('node:url'),{chromium}=require(pw);
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const info={schema:1,source:sha(fs.readFileSync(html)),ok:false,errors:[],externalRequests:0,screens:{},viewports:[]};
if(!path.isAbsolute(folder)||fs.existsSync(folder))throw Error('Нужен абсолютный путь новой папки для испытания');
fs.mkdirSync(folder,{recursive:true});
const save=()=>fs.writeFileSync(path.join(folder,'source-check.json'),JSON.stringify(info,null,2),'utf8');
const makeCall=(argv,status='completed',meta={})=>({timestamp:"2026-12-23T12:18:43Z",type:'event_msg',payload:{type:'item_completed',item:{server:'native_js',tool:'js',status,arguments:argv,result:{_meta:meta,content:[{text:'NEVER_DISPLAY_OUTPUT'}]}}}});
const cell=code=>({timestamp:"2026-12-23T12:18:42Z",type:'response_item',payload:{type:'custom_tool_call',name:'exec',input:code,status:'completed'}});
const oldSrc='from pathlib import Path\r\n\r\n# Сверка расчёта 🔎\r\nqty = [12, 20, 10]\r\nprint(sum(qty))\r\n';
const sample=[cell('const rows = await Promise.allSettled(requests);\ntext(rows.length);'),
makeCall({title:'Сложить количество по трём строкам',language:'python',code:oldSrc}),
makeCall({title:'Проверить выходные данные',script_path:'C:\\Данные\\Сверка старого отчёта.ps1',language:'powershell'}),
makeCall({title:'Исправить сумму в строке 5',edit:{ref:'total',changes:[{start:5,text:'print(sum(qty) + 1)'}]}},'completed',{'native-execution/revision':{ref:'next',language:'python',code:oldSrc.replace('sum(qty)','sum(qty) + 1')}}),
makeCall({title:'Дождаться завершения расчёта',job_id:'example-job'}),
makeCall({title:'Получить количество позиций',language:'bun',source_type:'typescript',code:'const items: number[] = [12, 20, 10];\nconsole.log(items.length);'}),
makeCall({title:'Прочитать ведомость',language:'python',code:'from pathlib import Path\n\nsource = Path("ведомость.txt")\nrows = source.read_text(encoding="utf-8").splitlines()\nprint(len(rows))'})];
const data=a=>Buffer.from(a.map(v=>JSON.stringify(v)).join('\r\n')+'\r\n');
const url=pathToFileURL(html).href;
(async()=>{
 const browser=await chromium.launch({executablePath:chrome,headless:true,chromiumSandbox:true,args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-first-run','--disable-extensions']});
 try{
  const context=await browser.newContext({offline:true,locale:'ru-RU',acceptDownloads:true});
  const pg=await context.newPage();
  pg.setDefaultTimeout(5400);
  pg.on('request',req=>{if(!req.url().startsWith('file:'))info.externalRequests++});
  pg.on('pageerror',err=>info.errors.push(err.name));
  async function screenshot(name){const buf=await pg.screenshot({path:path.join(folder,name+'.png')});info.screens[name]=sha(buf)}
  await pg.goto(url);
  async function feed(buffer){
    await pg.setInputFiles('#file',{name:'rollout-пример.jsonl',mimeType:'application/x-ndjson',buffer});
    await pg.waitForFunction(()=>!busy&&handle&&cursor===0)
  }
  const resize=async(w,h,mode)=>{await pg.setViewportSize({width:w,height:h});await pg.emulateMedia({colorScheme:mode})};
  for(const [w,h,mode]of [[1280,844,'light'],[768,872,'dark'],[393,852,'dark']]){
    await resize(w,h,mode);await pg.evaluate(()=>scrollTo(0,0));
    assert(await pg.isVisible('#intro'));await screenshot(w+'-intro');
    await feed(data(sample));
    const state=await pg.evaluate(()=>{
     const summary={records:events.length,groups:{},overflow:false,output:false};
     for(const b of buttonSet){
      b.click();summary.groups[b.dataset.category]=rows.length;
      for(const btn of el('choices').querySelectorAll('button')){
       btn.click();if(document.documentElement.scrollWidth>innerWidth)summary.overflow=true;
       if(document.body.innerText.includes('NEVER_DISPLAY_OUTPUT'))summary.output=true
      }
     }
     buttonSet[0].click();select(5,false);window.scrollTo(0,0);
     return summary
    });
    assert.deepEqual(state,{records:7,groups:{all:7,cm:1,native:4,ref:2},overflow:false,output:false});
    assert.equal(await pg.textContent('#program'),oldSrc);
    assert(await pg.evaluate(()=>el('program').querySelectorAll('.hljs-keyword').length>=2&&el('program').querySelectorAll('.hljs-number').length===3));
    assert(await pg.evaluate(()=>events.find(x=>x.job)?.lang==='Состояние'));
    await screenshot(w+'-full');info.viewports.push({width:w,height:h,mode,...state});
    await pg.fill('#query','СТРОКАМ');
    assert.equal(await pg.locator('#choices button').count(),1);
    await pg.evaluate(()=>el('reset').click());
    assert(await pg.evaluate(()=>!handle&&events.length===0&&el('program').innerText===''));
  }
  await resize(1280,820,'dark');await feed(data(sample));
  const lexed=await pg.evaluate(()=>{
    const rows=[['PowerShell','$x = 42\r\nWrite-Output $x','.hljs-variable'],['JavaScript','const obj = {"x": 6};','.hljs-keyword'],['TypeScript','let h: number = 23;','.hljs-number'],['Python','import sys\r\nprint(5)','.hljs-keyword']];
    return rows.map(([lang,body,selector])=>{const node=document.createElement('pre');paintText(node,body,lang);return node.textContent===body&&!!node.querySelector(selector)})
  });
  assert(lexed.every(Boolean));info.highlight=lexed;
  const promise=pg.waitForEvent('download');await pg.evaluate(()=>{select(5,false);el('save').click()});
  const download=await promise,buf=fs.readFileSync(await download.path());
  assert.deepEqual(buf,Buffer.from(oldSrc));info.savedExact=sha(buf);await download.delete();
  const hostile='<img src="https://invalid.invalid" onerror="window.failed=42"><script>window.failed=1</script>';
  await feed(data([makeCall({title:hostile,language:'python',code:hostile},'failed'),makeCall({edit:{ref:'missing'}}),cell('const str = "x";\n'.repeat(810)+'💧')]));
  assert(await pg.evaluate(()=>!el('expand').hidden&&!window.failed));
  const flow=await pg.evaluate(async()=>{
   scrollTo(0,0);const y=el('viewer').getBoundingClientRect().top;
   el('expand').click();
   const delta=el('viewer').getBoundingClientRect().top-y;
   scrollTo(0,document.body.scrollHeight*.6);
   await new Promise(r=>requestAnimationFrame(()=>r()));
   const rect=el('expand').getBoundingClientRect(),icon=el('expand').querySelector('i').getBoundingClientRect();
   const under=document.elementFromPoint(rect.right-10,innerHeight/2);
   const accessible=el('expand').contains(under);
   const endpoint=el('program').textContent.endsWith('💧');
   el('expand').click();const restored=el('viewer').getBoundingClientRect().top>=0;
   select(1);const disabled=el('save').disabled&&el('copy').disabled&&el('program').hidden;
   select(2);const literal=el('program').textContent.startsWith('<img')&&!document.querySelector('#program img')&&!document.querySelector('#title img')&&!window.failed;
   return {delta,accessible,restored,icon:icon.top,endpoint,literal,disabled}
  });
  info.long=flow;save();assert(flow.accessible&&flow.restored&&flow.icon>=0&&flow.icon<200&&flow.delta===0&&flow.endpoint&&flow.literal&&flow.disabled);
  const n=86,segment=[];
  for(let i=0;i<n;i++)segment.push(makeCall({title:'Сцена '+i,language:'python',code:'# фрагмент '+i+'\r\n'+'x'.repeat(116311)+'\r\n# окончание 💧'}));
  await feed(data(segment));
  const bounded=await pg.evaluate(async()=>{
   const found=[],checks=[];
   for(let i=0;i<6;i++){
     found.push(...events.map(r=>Number(r.title.split(' ').at(-1))));
     checks.push(events.every(r=>r.body.endsWith('окончание 💧')));
     if(el('older').disabled)break;
     await openPart(cursor+1)
   }
   const pages=cursor+1;
   while(cursor>0)await openPart(cursor-1);
   return {found,checks,pages,returned:events[0]?.title}
  });
  assert.deepEqual(bounded.found,Array.from({length:n},(_,i)=>n-1-i));assert(bounded.checks.every(Boolean));assert.equal(bounded.returned,'Сцена 85');
  info.boundary={pages:bounded.pages,whole:n};
  const oversize=[cell('start'),makeCall({title:'длинное событие',code:'x'.repeat(4700000)}),cell('end')];
  await feed(data(oversize));
  const skip=await pg.evaluate(async()=>{
   let all=[],warn=false;
   for(let i=0;i<7;i++){
    all.push(...events.map(x=>x.body));
    warn||=el('log').textContent.includes('4 МиБ');
    if(el('older').disabled)break;
    await openPart(cursor+1)
   }
   return {all,warn}
  });
  assert.deepEqual(skip,{all:['end','start'],warn:true});
  info.skippedOversize=true;
  assert(!info.externalRequests&&!info.errors.length);
  info.ok=true;save();console.log('passed',info.boundary,info.long,info.large)
 }finally{await browser.close()}
})().catch(e=>{info.errors.push(e.name);save();console.error(e.name,String(e.stack).split('\n').filter(s=>s.includes('check_viewer')).join(' ').slice(-230));process.exitCode=1});
