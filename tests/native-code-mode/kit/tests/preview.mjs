// Visual contract of the exact offline settings HTML. App rendering is measured separately.
import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const [name,playwright,chrome,scope='all']=process.argv.slice(2);
assert.match(name||'',/^[a-z0-9-]+$/);
const base=path.resolve(import.meta.dirname,'..');
const plugin=process.env.NATIVE_TEST_PLUGIN||path.join(base,'plugins/native-code-mode');
const require=createRequire(import.meta.url);
const {chromium}=require(playwright||'playwright-core');
const sha=x=>createHash('sha256').update(x).digest('hex');
const engine=(await fs.readdir(path.join(plugin,'native-releases')))[0];
const entry=path.join(plugin,'native-releases',engine,'native-raw-view.mjs');
const {nativeViewPage}=await import(pathToFileURL(entry));
const pageHtml=await nativeViewPage('settings','javascript',{compiled:true});
const storage=path.join(base,'work','preview-'+name);
await fs.mkdir(storage);
const evidence=path.join(base,'evidence','preview-'+name+'.json');
const browser=await chromium.launch({executablePath:chrome||undefined,headless:true,chromiumSandbox:true,
  args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
const result={schema:1,scope,engine,settings:sha(pageHtml),browser:browser.version(),failures:[],errors:[],external:[],presentation:{},frames:[],order:['theme','width','language','scenario','mode','layer','picture','w','h','folds','rails','tokenCount','imgCount','sha256']};
const unique=new Set();
let saved=0;
const record=(where,what)=>result.failures.push({where,what});
const pilot=scope==='pilot';
let finished=false;
try{
  for(const [colorScheme,width] of (pilot?[['dark',672]]:scope==='mobile'?[['dark',320],['light',400]]:
    [['dark',704],['light',704],['dark',393],['light',1024]])){
    const ctx=await browser.newContext({viewport:{width,height:820},colorScheme,locale:'ru-RU',serviceWorkers:'block',reducedMotion:'reduce'});
    await ctx.route('**/*',async r=>{result.external.push(r.request().url().slice(0,75));await r.abort()});
    const page=await ctx.newPage();
    page.on('pageerror',err=>{result.errors.push(err.stack.slice(0,350))});
    await page.setContent(pageHtml,{waitUntil:'load'});
    const catalog=await page.evaluate(()=>Object.fromEntries(['language','case','view'].map(s=>[s,[...document.querySelector('#native-'+s).options].map(o=>[o.value,o.textContent])])));
    result.catalog=catalog;
    const languages=catalog.language.map(v=>v[0]),cases=catalog.case.map(v=>v[0]),modes=catalog.view.map(v=>v[0]);
    assert(languages.length>=5&&cases.length>=15&&modes.length>=4);
    await page.evaluate(()=>document.fonts.ready);
    for(const lang of pilot?['python']:languages)for(const scenario of cases)for(const mode of pilot?['report']:modes){
      const ctxKey=[colorScheme,width,lang,scenario,mode];
      for(const layer of ['card','data']){
        const label=[...ctxKey,layer];
        const facts=await page.evaluate(async({lang,scenario,mode,layer})=>{
          // Set the three controls together. A single change invokes the same handler as a user selection.
          for(const [k,v]of Object.entries({language:lang,case:scenario,view:mode}))document.querySelector('#native-'+k).value=v;
          document.querySelector('#native-'+layer).click();
          const root=document.getElementById('native-call-content');
          const shown=e=>e.getClientRects().length>0;
          const all=(s,a=root)=>[...a.querySelectorAll(s)].filter(shown);
          const images=all('img');
          await Promise.all(images.map(i=>i.decode().catch(()=>{})));
          await new Promise(r=>requestAnimationFrame(()=>r()));
          const rect=root.getBoundingClientRect();
          const text=root.innerText;
          const fields=all('.output-fold');
          const rails=all('.output-disclosure');
          const failures=[];
          if(!text.trim()||rect.height<20)failures.push('empty');
          if(root.getAttribute('aria-label')!==(layer==='data'?'Данные вызова':'Предпросмотр карточки'))failures.push('wrong layer');
          if(all('button[aria-pressed=true]',document).filter(b=>b.id==='native-'+layer).length!==1)failures.push('wrong pressed option');
          if(document.documentElement.scrollWidth>innerWidth+1)failures.push('document width '+document.documentElement.scrollWidth);
          if(rect.right>innerWidth+1||rect.left<0||root.scrollWidth>root.clientWidth+1)failures.push('body width');
          if(fields.some(e=>all(':scope>.output-fold-preview>.output-disclosure',e).length>1))failures.push('duplicate disclosure');
          if(rails.some(e=>e.getBoundingClientRect().height>e.parentElement.getBoundingClientRect().height+1))failures.push('unbound disclosure');
          if(images.some(e=>!(e.complete&&e.naturalWidth>0)))failures.push('broken image');
          if(layer==='card'&&scenario==='image'&&!images.length)failures.push('missing image');
          if(layer==='card'&&!text.includes('Код'))failures.push('missing code');
          if(layer==='data'&&!text.includes('native_js/'))failures.push('missing arguments');
          if(/\u001b\[|\uFFFD/.test(text))failures.push('invalid control chars');
          if(layer==='data'&&mode!=='default'&&!text.includes('"output_format"'))failures.push('missing mode');
          return {text,fields:fields.length,rails:rails.length,colored:all('pre span').length,images:images.length,failures,
              clip:{x:Math.floor(rect.x),y:Math.floor(rect.y),width:Math.floor(rect.width),height:Math.min(Math.ceil(rect.bottom),document.documentElement.scrollHeight)-Math.floor(rect.y)}};
        },{lang,scenario,mode,layer});
        if(facts.failures.length)record(label,facts.failures);
        const box=facts.clip;
        if(!box.width||!box.height||box.height>24000){record(label,'invalid bounds');continue;}
        const png=await page.screenshot({clip:box,fullPage:true,animations:'disabled',caret:'hide'});
        assert.equal(png.readUInt32BE(16),box.width);
        assert.equal(png.readUInt32BE(20),box.height);
        const digest=sha(png);
        if(!unique.has(digest)){
          await fs.writeFile(path.join(storage,digest+'.png'),png,{flag:'wx'});
          unique.add(digest);
          saved+=png.length;
        }
        result.frames.push([...label,digest,box.width,box.height,facts.fields,facts.rails,facts.colored,facts.images,sha(facts.text)]);
        if(pilot)result.presentation[scenario+'-'+layer]=facts.text.slice(0,110);
      }
    }
    await ctx.close();
  }
  finished=true;
}finally{
  await browser.close();
  result.total=result.frames.length;
  result.pictures=unique.size;
  result.bytes=saved;
  result.accepted=finished&&result.total>0&&!result.failures.length&&!result.errors.length&&!result.external.length;
  await fs.writeFile(evidence,JSON.stringify(result),{flag:'wx'});
  console.log(name,result.total,result.pictures,result.bytes,'failures',result.failures.length,'exceptions',result.errors.length,'network',result.external.length);
  console.log(JSON.stringify([result.failures.slice(0,3),result.errors.slice(0,1)]));
}
if(!result.accepted)process.exitCode=1;
