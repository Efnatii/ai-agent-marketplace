/** Check a local report, without network, foreground interaction or access to a real clipboard. */
import {createRequire} from 'node:module';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
import assert from 'node:assert/strict';
const [pw,exe,folder]=process.argv.slice(2),file=path.resolve(import.meta.dirname,'../docs/native-1.0.18.html');
const sha=body=>createHash('sha256').update(body).digest('hex');
const {chromium}=createRequire(import.meta.url)(pw);
await mkdir(folder);
const browser=await chromium.launch({headless:true,chromiumSandbox:true,executablePath:exe,args:['--disable-background-networking','--disable-component-update']});
const result={report:sha(await readFile(file)),source:sha(await readFile(import.meta.filename)),browser:browser.version(),screens:[],views:[],errors:[],ok:false};
try{
 const ctx=await browser.newContext({offline:true,locale:'ru-RU',reducedMotion:'reduce'});
 await ctx.addInitScript(()=>{Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{window.testCopy=t}}})});
 const p=await ctx.newPage();
 p.on('pageerror',e=>result.errors.push(String(e.message).slice(0,200)));
 p.on('request',r=>{if(!/^(file:|data:|blob:)/u.test(r.url()))result.errors.push('external request')});
 await p.goto(pathToFileURL(file).href);
 async function snap(name){
   const png=await p.screenshot({path:path.join(folder,name+'.png')});
   result.screens.push({name,sha256:sha(png)});
 }
 async function tab(name){
   await p.locator('nav [data-page="'+name+'"]').click();
   assert.equal(await p.locator('main>section:visible').getAttribute('id'),name);
 }
 async function width(){
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0,'Horizontal page overflow');
 }
 for (const w of [1440,980,390]){
   await p.setViewportSize({width:w,height:w===390?844:950});
   const info={width:w,loaded:0};
   result.views.push(info);
   await tab('compare');
   for (const split of ['warm','cold']){
     await p.locator('[data-split="'+split+'"]').click();
     const v=await p.locator('#metrics').textContent();
     assert.match(v,split==='warm'?/511 мс/u:/2\s589,1 мс/u);
     assert.equal(await p.locator('#plot rect').count(),20);
     await width();
     if(split==='warm')await snap(w+'-summary');
   }
   await p.locator('details summary').first().click();
   assert.equal(await p.locator('#ops tr').count(),14);
   await width();
   await p.locator('details summary').first().click();
   await tab('recipe');
   await p.locator('#copy').click();
   assert.equal(await p.evaluate(()=>window.testCopy),await p.locator('#recipeCode').textContent());
   await width();
   if(w===1440)await snap(w+'-recipe');
   await tab('gallery');
   const count=await p.locator('#group option').count();
   assert.equal(count,12);
   for(let i=0;i<count;i++){
     await p.locator('#group').selectOption(String(i));
     const n=await p.locator('#scene option').count();
     for(let j=0;j<n;j++){
       await p.locator('#scene').selectOption(String(j));
       const ok=await p.locator('#photo').evaluate(async e=>{await e.decode();return e.complete&&e.naturalWidth>100&&e.naturalHeight>0});
       assert(ok);info.loaded++;
       await width();
       if((i===0&&j===9)||(i===11&&j===3&&w===1440))await snap(w+'-view-'+i);
     }
   }
   assert.equal(info.loaded,92);
   await p.locator('#next').click();
   assert.equal(await p.locator('#scene').inputValue(),'0');
   await p.locator('#back').click();
   await p.locator('#viewer').click();
   assert(await p.locator('#large').isVisible());
   assert.equal(await p.locator('#full').evaluate(async e=>{await e.decode();return e.width}),748);
   await p.locator('#large button').click();
   assert.equal(await p.locator('#large').isVisible(),false);
   await tab('checks');
   await width();
   if(w===1440){
     await snap(w+'-evidence');
     const download=p.waitForEvent('download');
     await p.locator('#download').click();
     const saved=JSON.parse(await readFile(await (await download).path()));
     assert.equal(saved.pairs.rows.length,20);assert.deepEqual(saved.stats.calls.med,[45,41]);
     info.download=true;
   }
 }
 assert.deepEqual(result.errors,[]);
 result.ok=true;
 console.log('Report:',result.views,result.screens.length,'screens, external requests 0');
}finally{
 await browser.close();
 await writeFile(path.join(folder,'manifest.json'),JSON.stringify(result,null,2),{flag:'wx'});
}
