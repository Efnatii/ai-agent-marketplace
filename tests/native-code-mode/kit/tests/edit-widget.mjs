// Browser acceptance with unchanged replies captured by line_edits.py.
// Neither replayed code nor any command from the ledger is executed by this page.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFile,readdir,mkdir,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const [inputDir,out,modulePath,executablePath]=process.argv.slice(2);
const root=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [entry]=await readdir(join(root,'native-releases'));
const {nativeViewPage}=await import(pathToFileURL(join(root,'native-releases',entry,'native-raw-view.mjs')));
const html=await nativeViewPage('raw','javascript',{compiled:true});
const {chromium}=createRequire(import.meta.url)(modulePath||'playwright-core');
const digest=x=>createHash('sha256').update(x).digest('hex');
const key='native-execution/revision';
const data={engine:entry,widget:digest(html),errors:[],cases:[]};
await mkdir(out);
const browser=await chromium.launch({executablePath,headless:true,chromiumSandbox:true,
  args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
const names=(await readdir(inputDir)).filter(x=>x.endsWith('.json')&&x!=='results.json'&&!x.endsWith('-base.json'));
async function check(page,name,width,theme) {
  const file=await readFile(join(inputDir,name+'.json'));
  const value=JSON.parse(file);
  const revision=value.result._meta[key];
  assert(revision,name+' has no revision');
  await page.setContent('<style>body{margin:0;background:'+(theme==='dark'?'#202020':'#fff')+'}iframe{border:0;display:block}</style>');
  await page.evaluate(({html,width,theme})=>{
    const frame=document.createElement('iframe');
    frame.width=width;frame.height=150;
    const send=p=>frame.contentWindow.postMessage({jsonrpc:'2.0',...p},'*');
    window.sendResult=({input,result})=>{
      send({method:'ui/notifications/tool-input',params:{arguments:input}});
      send({method:'ui/notifications/tool-result',params:result});
    };
    window.heights=[];window.ready=false;window.requested=[];
    window.onmessage=({data,source})=>{
      if(source!==frame.contentWindow)return;
      if(data.method==='ui/initialize')send({id:data.id,result:{hostContext:{theme},hostCapabilities:{}}});
      if(data.method==='ui/notifications/initialized')window.ready=true;
      if(data.method==='ui/notifications/size-changed') {
        frame.height=data.params.height;
        window.heights.push(data.params.height);
      }
      if(data.method==='tools/call')window.requested.push(data.params.name);
    };
    frame.srcdoc=html;
    document.body.appendChild(frame);
  },{html,width,theme});
  await page.waitForFunction(()=>window.ready,null,{timeout:3500});
  await page.evaluate(data=>window.sendResult(data),value);
  const guest=page.frames()[1];
  await guest.waitForFunction(()=>document.querySelector('.source-rows,main pre'),null,{timeout:2200});
  const info=await guest.evaluate(async()=>{
    const heights=[];
    for(let i=0;i<9;i++){await new Promise(requestAnimationFrame);heights.push(Math.round(document.body.getBoundingClientRect().height));}
    const panel=document.querySelector('.source-rows');
    const outer=panel?.closest('figure');
    const section=panel?.closest('.output-fold');
    const row=r=>({s:r.textContent,n:Number(r.dataset.number),kind:r.dataset.change,marks:getComputedStyle(r,'::before').content,display:getComputedStyle(r).display,
      bg:getComputedStyle(r).backgroundColor,tokens:[...r.querySelectorAll('[class*="hljs-"]')].map(x=>[x.className,x.textContent,getComputedStyle(x).color])});
    const spans=()=>[...(panel?.querySelectorAll('.source-row')??[])].map(row);
    const current=spans();
    const toggle=outer?.querySelector('.source-switch');
    toggle?.click();
    const clean=spans().filter(x=>x.display!=='none').map(x=>x.s).join('');
    toggle?.click();
    return {heights,clean,rows:current,caption:outer?.querySelector('figcaption')?.textContent,
     lang:panel?.closest('code').dataset.language,overflow:document.documentElement.scrollWidth-window.innerWidth,
     injection:!!outer?.querySelector('img,script,svg'),rails:section?.querySelectorAll('.output-disclosure:not([hidden])').length,
     output:document.body.innerText.slice(-260),visible:!!outer?.offsetHeight,numberOfCodes:document.querySelectorAll('.source-rows').length};
  });
  const image=name+'-'+width+'-'+theme+'.png';
  const clip={x:0,y:0,width,height:Math.max(1,Math.min(info.heights.at(-1)+7,900))};
  const shot=await page.screenshot({path:join(out,image),clip});
  const record={name,width,theme,capture:digest(file),screenshot:{file:image,digest:digest(shot)},
    height:info.heights.at(-1),language:info.lang,rows:info.rows.length,rails:info.rails,caption:info.caption,
    tokens:info.rows.reduce((n,row)=>n+row.tokens.length,0),
    calls:await page.evaluate(()=>window.requested),ok:false};
  data.cases.push(record);
  assert(info.visible&&info.numberOfCodes===1,JSON.stringify([info.numberOfCodes,info.output]));
  assert.equal(info.lang,revision.language);
  assert(info.overflow<=1&&info.rails<=1&&!info.injection);
  assert.equal(new Set(info.heights.slice(-5)).size,1);
  const changes=revision.hunks??[];
  const adds=changes.reduce((n,x)=>n+x.add,0);
  const removals=changes.reduce((n,x)=>n+x.remove.length,0);
  const shown=info.rows.filter(x=>x.kind!=='remove');
  const rawSource = value.result._meta?.['native-execution/raw']?.source;
  const body = revision.from_raw ? rawSource : value.result.content[0].text;
  const expected = revision.code ?? value.input.code ?? body.match(/^(\x60{3,})[^\n]+\n([\s\S]*?)\n\1/)?.[2];
  assert.equal(typeof expected,'string',name+' must have a complete independent source');
  // No system clipboard and no hardware keyboard. Dispatch the real copy
  // handler in the guest so a regression cannot turn a diff into a script.
  const copied=await guest.evaluate(async expand=>{
    const panel=()=>document.querySelector('.source-rows');
    const open=()=>panel().closest('.output-fold').querySelector('.output-disclosure').click();
    if (expand) {open();await new Promise(requestAnimationFrame);await new Promise(requestAnimationFrame);}
    const selection=document.getSelection();
    const copy=()=>{
      selection.selectAllChildren(panel());
      const data=new DataTransfer();
      const event=new ClipboardEvent('copy',{bubbles:true,cancelable:true,clipboardData:data});
      panel().dispatchEvent(event);
      selection.removeAllRanges();
      return event.defaultPrevented?data.getData('text/plain'):null;
    };
    const withDiff=copy();
    const toggle=panel().closest('figure').querySelector('.source-switch');
    toggle?.click();
    const withoutDiff=copy();
    toggle?.click();
    if (expand) {open();await new Promise(requestAnimationFrame);}
    return {withDiff,withoutDiff};
  },expected?.length>6200);
  assert.equal(copied.withDiff,expected,name+' copied source from marked view');
  assert.equal(copied.withoutDiff,expected,name+' copied source from clean view');
  record.copiedExact=true;
  if (expected?.length>6200) {
    const full=await guest.evaluate(async()=>{
      const select=()=>document.querySelector('.source-rows').closest('.output-fold');
      select().querySelector('.output-disclosure').click();
      await new Promise(requestAnimationFrame);await new Promise(requestAnimationFrame);
      const rows=[...select().querySelectorAll('.source-row')];
      const r={code:rows.filter(x=>x.dataset.change!=='remove').map(x=>x.textContent).join(''),
        changes:rows.filter(x=>x.dataset.change).length,rails:select().querySelectorAll('.output-disclosure:not([hidden])').length};
      select().querySelector('.output-disclosure').click();
      return r;
    });
    assert.equal(full.code,expected);
    assert.equal(full.changes,adds+removals);
    assert.equal(full.rails,1);
  } else {
    assert.equal(info.rows.filter(x=>x.kind==='remove').length,removals);
    assert.equal(info.rows.filter(x=>x.kind==='add').length,adds);
    assert.equal(info.clean,expected);
    assert.equal(shown.map(x=>x.s).join(''),expected);
    assert.deepEqual(shown.map(x=>x.n),shown.map((_,i)=>i+(revision.start??1)));
  }
  const changed=info.rows.filter(r=>r.kind);
  for(const row of changed) {
    const [r,g]=row.bg.match(/\d+/g)?.map(Number)??[];
    assert(row.kind==='remove'?r>g:g>r,row.bg);
    assert(row.marks.includes(row.kind==='remove'?'−':'+'));
  }
  if (name.startsWith('multiline_')) {
    for(const r of changed) {
      assert(r.tokens.some(([t,s])=>t.includes('hljs-string')&&s.includes(':')),JSON.stringify(r.tokens));
      assert(!r.tokens.some(([t])=>t.includes('hljs-keyword')));
    }
  }
  if (name.startsWith('typescript_')) {
    for(const r of changed) assert(r.tokens.some(([t,s])=>t.includes('keyword')&&s==='const'),JSON.stringify(r.tokens));
  }
  if (name.startsWith('powershell_')) {
    for(const r of changed) assert(r.tokens.some(([t])=>t.includes('variable')),JSON.stringify(r.tokens));
  }
  record.ok=true;
}
try {
 data.browser=browser.version();
 const page=await browser.newPage({viewport:{width:900,height:950},colorScheme:'dark',locale:'ru-RU'});
 page.on('pageerror',error=>data.errors.push({page:error.message}));
 await page.route('**/*',r=>r.abort());
 for(const [width,theme,samples]of [[736,'dark',names],[338,'light',names]]) {
   await page.emulateMedia({colorScheme:theme});
   for(const file of samples){
     const name=file.replace(/\.json$/,'');
     try{await check(page,name,width,theme);}
     catch(e){data.errors.push({name,width,message:e.message.slice(0,290),at:e.stack.split('\n').find(x=>x.includes('edit-widget.mjs'))});}
   }
 }
} finally {
 await browser.close();
 await writeFile(join(out,'visual.json'),JSON.stringify(data,null,2));
}
console.log('Проверены',data.cases.filter(x=>x.ok).length,'ошибок',data.errors.length);
if(data.errors.length){console.log(data.errors.slice(0,3));process.exitCode=1;}
