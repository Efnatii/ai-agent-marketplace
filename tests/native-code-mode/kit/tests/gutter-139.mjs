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

async function check(page,name,width,theme,zoom) {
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
  const result=await guest.evaluate(async zoom=>{
    if (Math.abs(window.devicePixelRatio-zoom) > .001) throw Error("Scale not applied");
    const values=[];
    for(let i=0;i<12;i++){
      await new Promise(requestAnimationFrame);
      values.push(document.documentElement.scrollHeight);
    }
    const row=document.querySelector('.source-row[data-gutter]');
    const panel=row.closest('code');
    const attr=getComputedStyle(row,'::before');
    const scale=Number(getComputedStyle(document.documentElement).zoom)||1;
    const ctx=document.createElement('canvas').getContext('2d');
    ctx.font=[attr.fontStyle,attr.fontWeight,attr.fontSize,attr.fontFamily].join(' ');
    const legend=String(row.dataset.gutter),length=ctx.measureText(legend).width;
    const start=row.getBoundingClientRect().left+scale*(parseFloat(attr.left)+parseFloat(attr.width)-length);
    let limit=0;
    for(let el=row.parentElement;el;el=el.parentElement){
      const css=getComputedStyle(el);
      if(/clip|hidden|scroll|auto/.test(css.overflowX))limit=Math.max(limit,el.getBoundingClientRect().left);
    }
    const rail=row.closest('.output-fold-preview');
    return {scale,number:Number(row.dataset.number),left:Math.round((start-limit)*zoom*100)/100,
      rail:!!rail,folded:!!rail?.hasAttribute('data-folded'),overflow:document.documentElement.scrollWidth-innerWidth,
      stable:new Set(values.slice(-4)).size===1,
      lines:panel.querySelectorAll('.source-row').length,tokens:panel.querySelectorAll('[class*="hljs-"]').length};
  },zoom);
  const png=await page.screenshot({clip:{x:0,y:0,width,height:154}});
  const screenshot=name+'-'+width+'-'+zoom+'.png';
  await writeFile(join(out,screenshot),png);
  data.cases.push({name,width,theme,zoom,capture:digest(file),screenshot,sha:digest(png),...result});
}
try{
 for(const zoom of [.8,1,1.25,1.5]){
 const page=await browser.newPage({viewport:{width:1320,height:1040},deviceScaleFactor:zoom});
 page.on('pageerror',e=>data.errors.push(e.message.slice(0,160)));
 await page.route('**/*',r=>r.abort());
 for(const pixels of [342,728,976]){
    const width=Math.round(pixels/zoom);
    await check(page,'multiple_report-node',width,width===342?'light':'dark',zoom);
 }
 await page.close();
 }
}finally{await browser.close()}
const clipped=data.cases.filter(t=>t.left<-.25).length;
const valid=data.cases.every(t=>t.stable&&t.overflow===0&&t.lines&&t.number===1&&t.tokens>0);
console.log({clipped,valid,example:data.cases[5].left,folded:data.cases.filter(t=>t.folded).length});
await writeFile(join(out,'geometry.json'),JSON.stringify({...data,clipped,valid},null,2));
assert(valid&&!data.errors.length);
if(process.argv[7]!=='before')assert.equal(clipped,0);
