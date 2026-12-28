// Browser acceptance with unchanged replies captured by the same scripts in all three output formats.
// Neither replayed code nor any command from the ledger is executed by this page.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFile,readdir,mkdir,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const [inputDir,out,modulePath,executablePath]=process.argv.slice(2);
const root=resolve(process.argv[6]||process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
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
  // Older clients also label a replayed Node.js input "node". Exercise both
  // names on the same bytes without changing the stored tool response.
  if(name==='multiple_raw-node'&&revision)revision.language='node';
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

  await guest.waitForFunction(()=>document.querySelector('main pre,.source-rows'),null,{timeout:2600});
  const info=await guest.evaluate(async()=>{
    const heights=[];
    for(let i=0;i<10;i++){await new Promise(requestAnimationFrame);heights.push(Math.ceil(document.body.getBoundingClientRect().height));}
    const panel=document.querySelector('.source-rows')||document.querySelector('figure .output-lines');
    if(!panel)throw Error('no panel '+document.body.innerText.slice(0,90));
    const field=panel.closest('figure');
    const rows=[...panel.querySelectorAll('.source-row')].map(x=>({n:Number(x.dataset.number),c:x.dataset.change||'keep',text:x.textContent}));
    const copy=()=>{
      const sel=window.getSelection();sel.selectAllChildren(panel);
      const dt=new DataTransfer(),e=new ClipboardEvent('copy',{bubbles:true,cancelable:true,clipboardData:dt});
      panel.dispatchEvent(e);const clip=e.defaultPrevented?dt.getData('text/plain'):sel.toString();sel.removeAllRanges();return clip;
    };
    const first=copy();
    const button=field.querySelector('.source-switch');
    button?.click();
    const second=copy();
    button?.click();
    const tokens=[...panel.querySelectorAll('[class*="hljs-"]')];
    return {heights,scheme:getComputedStyle(document.documentElement).colorScheme,first,second,rows,caption:field.querySelector('figcaption')?.textContent,
      text:panel.textContent,button:!!button,overflow:document.documentElement.scrollWidth-window.innerWidth,
      languages:[...document.querySelectorAll('code[data-language]')].map(x=>x.dataset.language),
      visible:!!field.offsetHeight,tokens:tokens.length,colors:new Set(tokens.map(x=>getComputedStyle(x).color)).size,
      injection:!!field.querySelector('img,script,svg'),rails:field.closest('.output-fold')?.querySelectorAll('.output-disclosure:not([hidden])').length,
      output:document.body.innerText.slice(-130),inner:[...document.querySelectorAll('pre')].some(x=>x.scrollWidth>x.clientWidth+2)};
  });
  const current=info.rows.length?info.rows.filter(x=>x.c!=='remove').map(x=>x.text).join(''):info.text;
  const changes=revision.hunks?.length??0;
  const size=await page.evaluate(()=>window.heights);
  const expectedRows=value.expected.split(/\r?\n/).length;
  const structure=name.endsWith('-node')&&name.startsWith('multiple_')?
    (current.match(/^\s*"project\d+": "C:\/Projects\//gm)??[]).length===21&&
      current.split('\n').every(row=>row.length<115)&&info.colors>=2:
    name.endsWith('-python')&&name.startsWith('multiple_')?
      current.includes('\n    a = json.loads(engine);\n    last = sum(')&&
      current.includes('\n    for r in a[-4:]:\n        print(')&&current.includes('\n    return last'):
    name.endsWith('-typescript')&&name.startsWith('multiple_')?
      current.includes('}\nconsole.log('):true;
  const checks={
    structure,
    theme:info.scheme===theme,
    stable:new Set(info.heights.slice(-6)).size===1&&new Set(size.slice(-20)).size<=4,
    exactCopy:info.first===value.expected&&info.second===value.expected,
    safe:info.visible&&!info.injection&&(info.rails??0)<=1,
    noOverflow:info.overflow<=1&&!info.inner,
    formatted:current.includes('\n')&&current!==value.expected,
    sameChars:current.replace(/\s+/gu,'')===value.expected.replace(/\s+/gu,''),
    numbered:info.rows.length>=expectedRows&&info.rows.every(r=>r.n>=1&&r.n<=expectedRows)&&
      info.rows.filter(r=>r.c!=='remove').every((r,i)=>r.n===i+1),
    syntax:info.tokens>0,
    diff:changes===0||info.button&&info.rows.some(x=>x.c==='remove')&&info.rows.some(x=>x.c==='add'),
    output:info.output.includes(changes===0?'42':'48')
  };
  const image=name+'-'+width+'-'+theme+'.png';
  const shot=await page.screenshot({path:join(out,image),clip:{x:0,y:0,width,height:Math.max(1,Math.min(info.heights.at(-1)+8,900))}});
  data.cases.push({name,width,theme,capture:digest(file),screenshot:{file:image,digest:digest(shot)},
    height:info.heights.at(-1),language:revision.language,lines:current.split('\n').length,tokens:info.tokens,colors:info.colors,
    calls:await page.evaluate(()=>window.requested),checks,ok:Object.values(checks).every(Boolean)});
  if(!data.cases.at(-1).ok)await writeFile(join(out,image+'.json'),JSON.stringify(info));
}
try{
 const page=await browser.newPage({viewport:{width:1000,height:920}});
 page.on('pageerror',e=>data.errors.push(e.message.slice(0,170)));
 await page.route('**/*',r=>r.abort());
 const sizes=process.argv[7]==='quick'?[[728,'dark']]:[[728,'dark'],[342,'light'],[976,'dark']];
 for(const [width,theme] of sizes)for(const file of names.sort())try{
   await check(page,file.slice(0,-5),width,theme);
 }catch(e){data.errors.push([file,width,e.message.slice(0,180)])}
}finally{await browser.close()}
const groups={};
for(const c of data.cases)for(const [k,v]of Object.entries(c.checks))groups[k]=(groups[k]||0)+Number(v);
const summary={total:data.cases.length,pass:data.cases.filter(x=>x.ok).length,groups,errors:data.errors.length};
await writeFile(join(out,'results.json'),JSON.stringify({...data,summary},null,2));
console.log(JSON.stringify(summary),data.errors.slice(0,1));
if(data.errors.length||summary.pass<summary.total)process.exitCode=1;
