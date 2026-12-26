// Browser host for deterministic replay. No desktop focus, external data, or LLM.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {join,resolve} from 'node:path';
import {readFile,readdir,mkdir,writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const [folder,out,pw,exe,mode='compiled']=process.argv.slice(2);
const plugin=resolve(folder);
const [engine,...others]=await readdir(join(plugin,'native-releases'));
assert(!others.length && out);
const {nativeViewPage,codeBlock}=await import(pathToFileURL(join(plugin,'native-releases',engine,'native-raw-view.mjs')));
const html=await nativeViewPage('raw','javascript',{compiled:mode!=='source'});
const sha=value=>createHash('sha256').update(value).digest('hex');
const version=JSON.parse(await readFile(join(plugin,'plugin.json'))).version;
const report={version,engine,mode,source:'Chromium, packaged widget and local MCP Apps message fixture',sha256:sha(html),errors:[],shots:[]};
const base=mode==='baseline';
const {chromium}=createRequire(import.meta.url)(pw);
await mkdir(out,{recursive:true});
const browser=await chromium.launch({headless:true,chromiumSandbox:true,executablePath:exe,
  args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
const sleep=n=>new Promise(done=>setTimeout(done,n));
const save=()=>writeFile(join(out,'panel.json'),JSON.stringify(report,null,2)+'\n');
try {
 const page=await browser.newPage({viewport:{width:940,height:812},locale:'ru-RU',colorScheme:'dark'});
 page.on('pageerror',e=>report.errors.push(e.message));
 await page.route('**/*',r=>r.abort());
 await page.setContent('<style>body{margin:0;background:#202020}iframe{border:0;display:block}</style>');
 await page.evaluate(html=>{
   const f=document.createElement('iframe');f.width=718;f.height=360;
   window.frame=f;window.calls=[];window.sizes=[];window.hits=0;
   const send=x=>f.contentWindow.postMessage({jsonrpc:'2.0',...x},'*');
   window.emit=(result,input={})=>{
     send({method:'ui/notifications/tool-input',params:{arguments:input}});
     send({method:'ui/notifications/tool-result',params:result});
   };
   window.addEventListener('message',({data,source})=>{
     if(source!==f.contentWindow)return;
     if(data.method==='ui/initialize')send({id:data.id,result:{hostContext:{theme:'dark'},hostCapabilities:{serverTools:{}}}});
     if(data.method==='ui/notifications/initialized')window.ready=true;
     if(data.method==='ui/notifications/size-changed'){
        window.sizes.push(data.params.height);f.height=data.params.height;
     }
     if(data.method==='tools/call'){
       const {name,arguments:args}=data.params;
       window.calls.push([name,args.part]);
       if(name!=='native_view_wave'|| !Number.isInteger(args.part))return;
       const v=args.part;
       const text='Партия '+v+'\n'+Array.from({length:8},(_,i)=>'Строка '+(i+1)+' · годна').join('\n');
       const companion={version:v,input:{code:'print('+v+')',language:'python',output_format:'raw'},
          result:{content:[{type:'text',text}],_meta:{'native-execution/output':{text,language:'text'}}}};
       setTimeout(()=>send({id:data.id,result:{_meta:{'native-execution/view-wave':{companion}}}}),75);
     }
   });
   f.srcdoc=html;document.body.appendChild(f);
 },html);
 await page.waitForFunction(()=>window.ready,null,{timeout:5000});
 const guest=page.frames()[1];
 const wait=t=>guest.waitForFunction(t=>document.body.innerText.includes(t),t,{timeout:3000});
 const grab=async name=>{
   await sleep(95);
   const metrics=await guest.evaluate(()=>({titles:[...document.querySelectorAll('.batch-tab')].map(x=>x.title),
     controls:[...document.querySelectorAll('.output-disclosure:not([hidden])')].filter(x=>x.getBoundingClientRect().height>0).length,
     height:Math.ceil(document.body.getBoundingClientRect().height),width:innerWidth,overflow:document.body.scrollWidth>innerWidth+1,
     captions:[...document.querySelectorAll('figcaption')].map(n=>n.textContent),
     visible:document.body.innerText.slice(-165)}));
   report.shots.push({name,...metrics,sha256:sha(await page.locator('iframe').screenshot({path:join(out,name+'.png'),timeout:3200}))});
   await save();assert(!metrics.overflow,name);
 };
 let rank=Date.now(),wave=rank;
 const send=async({title='Проверка',code='print("Принято")',language='python',text='Принято',format,meta={},content}={})=>{
   ++rank;
   const response={content:content??[{type:'text',text:codeBlock(code,language)},{type:'text',text}],
     _meta:{'native-execution/title':title,'native-execution/view-rank':rank,'native-execution/output':{text,language:format},...meta}};
   await page.evaluate(([x,args])=>window.emit(x,args),[response,{code,title,language}]);
 };
 const waveCase=async (key,rev=101,parts=[1,2,3])=>send({title:'Проверить остаток',text:'Задание принято\n'+'Сверка выполнена\n'.repeat(6)+'Итого 12',
   meta:{'native-execution/latest-batch':{waveId:wave,parts,titles:['Выбрать позиции','Сверить количество','Проверить остаток'],
   states:['report','report','report'],current:2,currentVersion:103,companions:[],tabKey:key,deferredParts:[rev,102,null]}}});
 const choose=async(i,expected)=>{
   await guest.evaluate(i=>document.querySelectorAll('.batch-tab')[i].click(),i);
   await wait(expected);await sleep(55);
 };
 await waveCase('a'.repeat(48));
 await wait('Итого 12');await grab('01-current');
 await page.evaluate(()=>window.sizes.splice(0));
 for(let i=0;i<5;i++){
   await choose(0,'Партия 101');await choose(1,'Партия 102');
 }
 await grab('02-reused');
 const read=()=>page.evaluate(()=>({requests:window.calls.splice(0),heights:window.sizes.splice(0)}));
 report.reuse=await read();await save();
 if(!base){
   assert.equal(report.reuse.requests.length,2);
   assert(!report.reuse.heights.some(n=>n<122),'panel collapsed to a loading label');
 }
 await choose(2,'Итого 12');
 await waveCase('a'.repeat(48),104);
 await sleep(100);await choose(0,'Партия 104');
 await waveCase('b'.repeat(48),104);
 await sleep(190);await choose(0,'Партия 104');
 report.changed=await read();
 if(!base)assert.deepEqual(report.changed.requests.map(x=>x[1]),[104,104]);
 // While a reader is looking at a later tab, dismissing a different one
 // should leave the selected button focused and the keyboard route intact.
 await choose(2,'Итого 12');
 report.focus=await guest.evaluate(()=>{
   const tabs=document.querySelectorAll('.batch-tab');
   tabs[2].focus({preventScroll:true});document.querySelector('.batch-close').click();
   return {selected:document.querySelector('.batch-tab[aria-selected=true]')?.title,focused:document.activeElement.title};
 });
 if(!base)assert.equal(report.focus.focused,report.focus.selected);
 const views=[
 ['03-powershell','Проверить команду Windows',"& 'C:/Tools/env/python.exe' -X utf8 -u C:\\Work\\demo-project\\run-pins-test.py --input sample.txt",'powershell','Проверено 42 файла'],
 ['04-mixed','Проверить подпись и номер сборки','print(state, version, sep="\\n")','python','{"status":"Valid","path":"C:\\\\Apps\\\\tool.exe"}\n1.5.28'],
 ['05-ansi','Проверить результат тестов','console.log(summary);','javascript','\x1b[32m6 passed\x1b[0m, \x1b[33m18 deselected\x1b[0m in 27.62s'],
 ['06-matlab','Прочитать отчёт расчёта','console.log(log);','javascript','---TOP LEVEL---\nwork="РЩР 6"\nmatlabVersion="25.2"\nsimulinkVersion={"Name":"Simulink","Version":"25.2"}\nmain='],
 ['07-yaml','Проверить состав профиля','print(open("plan.yaml").read())','python','name: native\nmatrix:\n  - windows\n  - local\n'],
 ['08-ts','Проверить типы и ответ','const options: {limit: number} = {limit: 12};','typescript','{"line":1,"flag":true,"total":9007199254740993}'],
 ['09-http','Проверить заголовки ответа','print(response)','python','HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 11\r\n\r\n{"ok":true}'],
 ['10-log','Сопоставить вывод потока','print(log_line)','python','2026-12-26T13:15:00Z INFO item=17\n2026-12-26T13:15:01Z WARN item=18\n2026-12-26T13:15:02Z ERROR item=19'],
 ['11-json','Прочитать набор записей','console.log(rows);','javascript','{"итог":42,"метка":"<script>throw 1</script>"}\n{"итог":43,"метка":"ok"}'],
 ['12-prose','Открыть пояснение','print(summary)','python','HTTP можно проверить отдельно. ERROR всего лишь часть примера.'],
 ['13-multi','Проверить вывод двух процессов','print(done)','python','[INFO] Проверены кабели\nСтрока 1\n[17] 42\nПодпись готова'],
 ];
 for (const [name,title,code,language,text] of views){
    await send({title,code,language,text}); await wait(title);await grab(name);
    const tokens=await guest.evaluate(()=>[...document.querySelectorAll('pre code')].map(box=>({text:box.textContent,
      tokens:[...box.querySelectorAll('span[class^=hljs-],span[class*=ansi-]')].slice(0,32).map(s=>[s.className,s.textContent.slice(0,90)])})));
    report.shots.at(-1).tokens=tokens;assert.equal(tokens[0].text,code);
    assert(!report.errors.length);
    if(!base){
      const content=tokens.at(-1);
      const has=(key,value)=>content.tokens.some(([cl,t])=>cl===key && t===value);
      if(name==='03-powershell')assert.deepEqual(tokens[0].tokens.filter(([a])=>a==='hljs-literal').map(([,x])=>x),['-X','-u','--input']);
      if(name==='04-mixed')assert(has('hljs-attr','"status"') && content.text.includes('1.5.28'));
      if(name==='05-ansi')assert(has('ansi-green','6 passed')&&has('ansi-yellow','18 deselected')&&!content.text.includes('\x1b'));
      if(name==='06-matlab'||name==='12-prose')assert.equal(report.shots.at(-1).captions.at(-1),'Вывод · text');
      if(name==='07-yaml')assert(has('hljs-attr','matrix:'));
      if(name==='08-ts')assert(has('hljs-number','9007199254740993'));
      if(name==='09-http')assert(has('hljs-attr','Content-Type:') && has('hljs-attr','"ok"'));
      if(name==='10-log')assert(has('ansi-cyan','INFO')&&has('ansi-yellow','WARN')&&has('ansi-red','ERROR'));
      if(name==='11-json')assert(has('hljs-string','"<script>throw 1</script>"'));
      if(name==='13-multi')assert(content.text.endsWith('Подпись готова'));
    }
 }
 await save();
 console.log(JSON.stringify({version,engine,reuse:report.reuse,changed:report.changed,focus:report.focus,views:report.shots.map(s=>[s.name,s.captions.at(-1)])}));
}finally{await save();await browser.close()}
