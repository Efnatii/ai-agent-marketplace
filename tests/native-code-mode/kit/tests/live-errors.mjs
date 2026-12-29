/** Real stdio → resource → isolated Chromium. The host posts a single success and cannot forward later tool errors. */
import assert from 'node:assert/strict';
import {randomUUID,createHash}from'node:crypto';
import {createInterface}from'node:readline';
import {readFile,writeFile,mkdir,realpath}from'node:fs/promises';
import {join,resolve}from'node:path';
import {createRequire}from'node:module';
import {spawn}from'node:child_process';
const [pluginArg,homeArg,workspaceArg,pw,exe,outputArg]=process.argv.slice(2);
assert(outputArg && process.platform==='win32');
const [plugin,home,work]=await Promise.all([pluginArg,homeArg,workspaceArg].map(x=>realpath(x)));
const output=resolve(outputArg);
await mkdir(output,{recursive:true});
const read=async (p)=>JSON.parse((await readFile(p,'utf8')).replace(/^\uFEFF/,''));
const version=(await read(join(plugin,'plugin.json'))).version;
const {chromium}=createRequire(import.meta.url)(pw);
const hash=x=>createHash('sha256').update(x).digest('hex');
assert.deepEqual(await read(join(home,'native-agent-profile.json')),{policy:'workspace-read-v1'});
const node=(await read(join(home,'packages/native/runtimes.json'))).node;
const preserve=/^(path|systemroot|windir|systemdrive|userprofile|username|homedrive|homepath|localappdata|appdata|temp|tmp|programfiles(?:\(x86\))?|programw6432|programdata|pathext|processor_architecture|number_of_processors|lang|lc_all|comspec)$/i;
const env={...Object.fromEntries(Object.entries(process.env).filter(([k])=>preserve.test(k))),NATIVE_AGENT_HOME:home,NATIVE_WORKSPACE:work};
const mcp=spawn(node,[join(plugin,'agent.mjs')],{cwd:work,env,windowsHide:true,shell:false,stdio:['pipe','pipe','pipe']});
const waiting=new Map();let next=0,stderr='',browser;
mcp.stderr.on('data',chunk=>{stderr=(stderr+chunk).slice(-480)});
const exit=new Promise(res=>mcp.once('exit',code=>{for(const {reject}of waiting.values())reject(Error('MCP stopped '+code));res(code)}));
createInterface({input:mcp.stdout}).on('line',str=>{
  const {id,result,error}=JSON.parse(str);
  const h=waiting.get(id);if(!h)return;waiting.delete(id);
  error?h.reject(Error(error.message)):h.resolve(result);
});
function rpc(method,params,notify=false){
  const id=notify?undefined:++next;
  const msg=JSON.stringify({method,id,jsonrpc:'2.0',params})+'\n';
  if(notify){mcp.stdin.write(msg);return}
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>{waiting.delete(id);reject(Error('timeout '+method))},58000);
    waiting.set(id,{resolve:x=>{clearTimeout(timer);resolve(x)},reject:e=>{clearTimeout(timer);reject(e)}});
    mcp.stdin.write(msg);
  });
}
const run=args=>rpc('tools/call',{name:'js',arguments:args});
const report={version,source:'stdio agent.mjs + Chromium iframe, official plugin resource, local host protocol',hostResults:0,watch:[],errors:[],observations:[],success:false};
const save=()=>writeFile(join(output,'result.json'),JSON.stringify(report,null,2)+'\n');
try{
  await rpc('initialize',{protocolVersion:'2025-06-18',capabilities:{},clientInfo:{name:'native-acceptance',version:'1'}});
  rpc('notifications/initialized',{},true);
  const reuse=process.argv.includes('--background')?await import('./background_error_154.mjs'):
    process.argv.includes('--observations')?await import('./observations-widget.mjs'):
    process.argv.includes('--values')?await import('./values-widget.mjs'):
    process.argv.includes('--reuse')?await import('./reuse-widget.mjs'):null;
  const args=reuse?reuse.start():{title:'Получить контрольное значение',language:'python',code:'print(42)',output_format:'report',yield_after_ms:9500};
  const good=await run(args);
  assert(!good.isError,'Initial call failed '+good.content?.[0]?.text?.slice(0,160));
  const uri=good._meta?.ui?.resourceUri;
  assert(uri&&good._meta['native-execution/failure-watch'],'Initial result with no failure watch. Keys '+Object.keys(good._meta??{}).join(','));
  const markup=(await rpc('resources/read',{uri})).contents[0].text;
  report.resourceSha256=hash(markup);
  browser=await chromium.launch({headless:true,chromiumSandbox:true,executablePath:exe,
    args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
  report.browser=browser.version();
  const page=await browser.newPage({viewport:{width:780,height:640},locale:'ru-RU',colorScheme:'dark'});
  await page.route('**/*',r=>r.abort());
  page.on('pageerror',e=>report.errors.push(e.message));
  await page.exposeFunction('nativeHost',async ({name,arguments:args})=>{
    assert(['native_view_wave','native_view_archive','native_code_mode_cell','native_code_mode_history'].includes(name),name);
    const record={name,after:args.failureAfter};report.watch.push(record);
    const result=await rpc('tools/call',{name,arguments:args});
    const update=result?._meta?.['native-execution/view-wave'];
    record.error=!!result.isError;
    record.revision=update?.failure?.revision;
    return result;
  });
  await page.setContent('<style>body{margin:0;background:#202020;padding:12px}iframe{border:0;display:block}</style>');
  await page.evaluate(html=>{
    const frame=document.createElement('iframe');
    frame.width=748;frame.height=300;
    const send=fields=>frame.contentWindow.postMessage({jsonrpc:'2.0',...fields},'*');
    window.present=({input,result})=>{
      send({method:'ui/notifications/tool-input',params:{arguments:input}});
      send({method:'ui/notifications/tool-result',params:result});
    };
    window.sizes=[];
    window.addEventListener('message',async({data,source})=>{
      if(source!==frame.contentWindow)return;
      if(data.method==='ui/initialize')send({id:data.id,result:{hostContext:{theme:'dark'},hostCapabilities:{serverTools:{}}}});
      if(data.method==='ui/notifications/initialized')window.ready=true;
      if(data.method==='ui/notifications/size-changed'){
        window.sizes.push(data.params.height);frame.height=data.params.height;
      }
      if(data.method==='tools/call'){
        try{send({id:data.id,result:await window.nativeHost(data.params)})}catch(e){send({id:data.id,error:{message:e.message,code:-32000}})}
      }
    });
    frame.srcdoc=html;document.body.appendChild(frame);
  },markup);
  await page.waitForFunction(()=>window.ready,null,{timeout:5000});
  await page.evaluate(({input,result})=>window.present({input,result}),{input:args,result:good});
  report.hostResults++;
  const guest=page.frames()[1];
  async function snap(key,count){
    const snapshot=()=>guest.evaluate(()=>({tabs:[...document.querySelectorAll('.batch-chip')].map(t=>({failed:t.hasAttribute('data-failed'),selected:!!t.querySelector('[aria-selected="true"]'),title:t.innerText.trim(),color:getComputedStyle(t).color})),errorFields:document.querySelectorAll('figure[data-failed],.output-fold[data-failed]').length,
      empty:[...document.querySelectorAll('figure[data-failed] pre')].filter(x=>!x.textContent.trim()).length,
      content:document.body.innerText.slice(0,580)}));
    const deadline=Date.now()+4500;let item;
    do{item=await snapshot();if(item.tabs.filter(t=>t.failed).length===count&&item.content.includes(count?'Ошибка':'42'))break;
      await page.waitForTimeout(100)}while(Date.now()<deadline);
    await page.waitForTimeout(175);
    item=await snapshot();report.observations.push({key,...item});
    const png=await page.locator('iframe').screenshot({path:join(output,key+'.png'),timeout:3500});
    report.observations.at(-1).sha256=hash(png);
    await save();
    if(!count)assert(item.content.includes('42'));
    if(count){
      assert.equal(item.tabs.filter(t=>t.failed).length,count,key);
      assert(item.tabs.some(t=>t.failed&&t.selected));
      assert(item.errorFields>0&&item.empty===0);
    }
  }
  if(reuse){
    await reuse.check({page,guest,args,good,output,run,report,save,hash});
  }else{
  await snap('01-success',0);
  const trials=[
    ['02-timeout',{title:'Прервать скрипт по времени',language:'python',mode:'isolated',code:'import time\ntime.sleep(6)',timeout_ms:1350,yield_after_ms:4200}],
    ['03-unknown',{title:'Дождаться отсутствующего запуска',job_id:randomUUID(),wait_ms:5}],
    ['04-stderr',{title:'Показать диагностику Python',language:'python',mode:'isolated',code:'raise ValueError("Маркер события 319")',yield_after_ms:9000}],
    ['05-no-stderr',{title:'Показать код завершения 7',language:'python',mode:'isolated',code:'raise SystemExit(7)',yield_after_ms:9000}]
  ];
  for(const [i,[key,params]]of trials.entries()){
    const t=Date.now();
    const r=await run({...params,output_format:'report'});
    assert(r.isError===true,key+' isError missing: '+r.content?.[0]?.text?.slice(0,100));
    await snap(key,i+1);
    report.observations.at(-1).durationMs=Date.now()-t;
  }
  assert.equal(report.hostResults,1);assert.equal(report.errors.length,0);
  assert.deepEqual(report.watch.map(e=>e.revision).filter(Boolean),[1,2,3,4]);
  }
  report.success=true;
} catch(e){report.exception=e.message;throw e}
finally{
  if(browser) await browser.close();
  mcp.stdin.end();await exit;
  if(stderr)report.stderr=stderr;
  await save();
  console.log(report.success,report.hostResults,report.watch.length,report.observations.map(t=>[t.key,t.tabs.length]),report.exception??'');
}
