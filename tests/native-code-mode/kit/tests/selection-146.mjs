// Reproduce the desktop pin using the compiled MCP Apps client with a local host.
// Usage: node tests/selection-146.mjs PLUGIN PLAYWRIGHT CHROME [control]
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const [root,pw,exe,mode='fixed']=process.argv.slice(2);
assert(['fixed','control'].includes(mode));
const dir=resolve(root,'native-releases');
const [engine,...rest]=await readdir(dir);
assert(engine && !rest.length);
const {nativeViewPage,codeBlock}=await import(pathToFileURL(resolve(dir,engine,'native-raw-view.mjs')));
const html=await nativeViewPage('raw','javascript',{compiled:true});
const {chromium}=createRequire(import.meta.url)(pw || 'playwright-core');
const digest=s=>createHash('sha256').update(s).digest('hex');
const report={engine,mode,html:digest(html),errors:[],traffic:[],layouts:[]};
const browser=await chromium.launch({headless:true,chromiumSandbox:true,executablePath:exe||undefined,
  args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
const titles=['Сверить параметры','Подобрать библиотеки','Дождаться показаний','Проверить нагрузку QF5'];
function make(index,request=false){
  const title=titles[index],state=request?'Ошибка QF5':'Данные набора '+index;
  const input={language:'r',title,code:request?'stop("Ошибка QF5")':'print('+index+')'};
  const result={content:[{type:'text',text:codeBlock(input.code,'r')},{type:'text',text:state}],_meta:{
    'native-execution/title':title,'native-execution/view-rank':1798523070000+index,
    'native-execution/output':{text:state,language:'text'},
    ...(request&&{'native-execution/is-error':true,'native-execution/failed-input':input})}};
  return {input,result};
}
function message(n,explicit){
  const call=make(n,explicit),parts=Array.from({length:n+1},(_,i)=>i+10);
  call.result._meta['native-execution/latest-batch']={current:n,titles:titles.slice(0,n+1),waveId:1798523070000,
    parts,states:parts.map((_,i)=>explicit&&i===n?'error':'report'),
    companions:parts.slice(0,-1).map((part,i)=>({...make(i),index:i,version:part})),
    cellGroups:parts.map((_,i)=>({id:'item_1234567890000000000'+i,indices:[i],startedAt:1798523070000+i}))};
  return call;
}
try{
  report.browser=browser.version();
  for(const [width,scale]of [[360,1],[495,2],[587,1.25],[736,1],[736,1.25],[736,1.5],[1010,1],[1366,1.25]]){
    const context=await browser.newContext({viewport:{width,height:760},colorScheme:'dark',offline:true,deviceScaleFactor:scale});
    const page=await context.newPage();
    page.on('pageerror',e=>report.errors.push(e.message));
    await page.route('**/*',r=>{report.traffic.push(r.request().resourceType());return r.abort()});
    await page.setContent('<style>body{margin:0}iframe{display:block;border:0;width:100%}</style>');
    await page.evaluate(markup=>{
      const f=document.createElement('iframe');f.height=420;
      const send=data=>f.contentWindow.postMessage({jsonrpc:'2.0',...data},'*');
      window.show=({input,result})=>{
        send({method:'ui/notifications/tool-input',params:{arguments:input}});
        send({method:'ui/notifications/tool-result',params:result});
      };
      window.addEventListener('message',({data,source})=>{
        if(source!==f.contentWindow)return;
        if(data.method==='ui/initialize')send({id:data.id,result:{hostContext:{theme:'dark'},hostCapabilities:{}}});
        if(data.method==='ui/notifications/initialized')window.ready=true;
        if(data.method==='ui/notifications/size-changed')f.height=data.params.height;
        if(data.method==='tools/call')throw new Error('Unexpected tool request '+data.params.name);
      });
      f.srcdoc=markup;document.body.appendChild(f);
    },html);
    await page.waitForFunction(()=>window.ready,null,{timeout:4600});
    const frame=page.frames()[1];
    const layout={width,scale,steps:[]};report.layouts.push(layout);
    const check=async (name,index,n)=>{
      const state=await frame.evaluate(async()=>{
        const tick=()=>new Promise(r=>requestAnimationFrame(r));
        await tick();await tick();await tick();
        const sizes=[];
        for(let i=0;i<6;i++){await tick();sizes.push(document.body.offsetHeight)}
        const selected=[...document.querySelectorAll('[role=tab][aria-selected=true]')];
        return {title:selected[0]?.title,active:selected.length,count:document.querySelectorAll('.batch-chip').length,
          content:document.querySelector('.batch-panel')?.innerText,
          overflow:document.documentElement.scrollWidth-window.innerWidth,jitter:Math.max(...sizes)-Math.min(...sizes)};
      });
      assert.equal(state.active,1,name);
      assert.equal(state.title,titles[index],name);
      assert.equal(state.count,n,name);
      assert(state.content.includes(index===3?'QF5':'Данные набора '+index),name+': '+state.content);
      assert.equal(state.overflow,0,name);
      assert.equal(state.jitter,0,name);
      layout.steps.push({name,index,count:n,body:digest(state.content),overflow:state.overflow,jitter:state.jitter});
    };
    const deliver=async(n,explicit=false)=>{
      await page.evaluate(m=>window.show(m),message(n,explicit));
      await frame.waitForFunction(k=>document.querySelectorAll('.batch-chip').length===k,n+1,{timeout:3000});
    };
    const manual=idx=>frame.evaluate(s=>{
      const tab=[...document.querySelectorAll('[role=tab]')].find(t=>t.title===s);
      if(!tab)throw Error('No tab '+s);
      tab.click();
    },titles[idx]);
    await deliver(1);
    await check('latest',1,2);
    await manual(0);await manual(1);
    await deliver(2);
    await check('passive',1,3);
    await deliver(3,true);
    await check('explicit',mode==='fixed'?3:1,4);
    await manual(0);
    await deliver(3,true);
    await check('redelivery',0,4);
    await manual(3);
    await check('manual',3,4);
    await context.close();
  }
}finally{await browser.close()}
assert.deepEqual(report.errors,[]);
assert.deepEqual(report.traffic,[]);
process.stdout.write(JSON.stringify(report));
