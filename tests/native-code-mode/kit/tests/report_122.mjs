// Launch in a separate headless browser, with no request to an external server.
import {createRequire} from 'node:module';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const [playwright,engine,out,...reports]=process.argv.slice(2);
assert(reports.length===1||reports.length===2);
const {chromium}=createRequire(import.meta.url)(path.resolve(playwright));
const sha=async f=>createHash('sha256').update(await readFile(f)).digest('hex');
const browser=await chromium.launch({executablePath:path.resolve(engine),headless:true,chromiumSandbox:true});
const audit={version:'1.0.22',browser:browser.version(),reports:{}};
try{
 await mkdir(out,{recursive:true});
 for(const [id,file] of reports.entries()){
  const label=id?'desktop':'public',issues=[],net=[],captures={},visited=new Set(),shown=new Set();
  const here=pathToFileURL(path.resolve(file)).href;
  const page=await browser.newPage({viewport:{width:1360,height:910},deviceScaleFactor:1,reducedMotion:'reduce',serviceWorkers:'block'});
  page.setDefaultTimeout(5000);
  page.on('pageerror',e=>issues.push(e.message));
  page.on('console',m=>{if(m.type()==='error')issues.push(m.text().slice(0,200))});
  await page.route(/.*/,rt=>{const url=rt.request().url();if(url===here||url.startsWith('data:'))return rt.continue();net.push(url.slice(0,100));return rt.abort()});
  await page.goto(here);assert.deepEqual(issues,[]);
  const click=(group,key)=>page.locator('#'+group+' [data-key="'+key+'"]').click();
  const keys=group=>page.locator('#'+group+' [data-key]').evaluateAll(nodes=>nodes.map(el=>el.dataset.key));
  async function screen(k){
   await page.evaluate(()=>window.scrollTo(0,0));
   let p=path.join(out,label+'-'+k+'.png');
   await page.screenshot({path:p,animations:'disabled'});captures[k]=await sha(p)
  }
  async function fit(k){
   const {w,x,str}=await page.evaluate(()=>({w:innerWidth,x:document.documentElement.scrollWidth,str:document.body.innerText}));
   assert(x<=w+1,k+' layout '+x+' > '+w);
   assert.doesNotMatch(str,/(^|\s)(NaN|undefined|null|Infinity)(\s|%|$)/,k)
  }
  const pages=await keys('nav');assert.deepEqual(pages,['home','compare','desktop','features','release']);
  for(const k of pages){
   await click('nav',k);assert(await page.locator('#'+k).isVisible());await fit(k);await screen(k)
  }
  await click('nav','home');await page.locator('[data-go="docs"]').click();
  assert.equal(await page.locator('#routes [aria-pressed=true]').getAttribute('data-key'),'manual');
  assert.equal(await page.locator('#usage').isVisible(),false);
  await click('nav','home');await page.locator('#cards button').first().click();
  assert.equal(await page.locator('#tasks [aria-pressed=true]').getAttribute('data-key'),'kns');
  for(const task of await keys('tasks')){
   await click('tasks',task);
   for(const arm of await keys('routes')){
    await click('routes',arm);
    for(const phase of await keys('stages')){
     await click('stages',phase);
     const key=(task==='docs'?arm:arm+'.'+task)+'.'+phase;
     assert.equal(await page.locator('#usage').isVisible(),task!=='docs');
     if(task!=='docs'){
      assert.equal(await page.locator('#counts tbody tr').count(),6);
      if(task==='pages'&&arm==='release_route'){
       if(!await page.locator('#counts').isVisible())await page.locator('#usage summary').click();
       assert.match(await page.locator('#counts tbody tr').last().innerText(),/600 → 386/);
      }
     }
     await fit(key);assert.equal(await page.locator('#diffs .dot').count(),20);
     await page.locator('#diffs .dot').last().focus();assert.match(await page.locator('#hint').innerText(),/Пара 20/);
     await page.locator('#observations summary').click();assert(await page.locator('#raw').isVisible());
     assert.equal(await page.locator('#raw tbody tr').count(),20);
     const correct=await page.evaluate(key=>{
      const [m,source]=fields[key],tr=[...document.querySelectorAll('#raw tbody tr')];
      const tidy=s=>s.replace(/\s+/g,' ');
      return tr.every((r,i)=>{
       const a=source[i],v=[...r.cells].map(c=>tidy(c.innerText));
       return v[0]===String(i+1)&&v[2]===tidy(num(a[2],2))&&v[3]===tidy(num(a[3],2))&&v[4]===a[4]+' → '+a[5]&&v[5]===a[6]+' → '+a[7]
      })&&document.getElementById('verdict').classList.contains('good')===Boolean(m.threshold&&m.consistent!==false)
     },key);
     assert(correct,key);visited.add(key)
    }
   }
  }
  assert.equal(visited.size,36);
  await click('nav','desktop');
  assert.equal(await page.locator('#chats tbody tr').count(),24);
  assert.equal(await page.locator('#gallery').isVisible(),Boolean(id));
  if(id){
   for(const c of await keys('categories')){
    await click('categories',c);
    const count=await page.locator('#shotpick option').count();assert(count>0);
    for(let i=0;i<count;i++){
     await page.selectOption('#shotpick',String(i));
     const ref=await page.locator('#shot').evaluate(async el=>{await el.decode();return [el.alt,el.naturalWidth,el.naturalHeight,el.currentSrc.startsWith('data:image/png;base64,')]});
     assert(ref[1]>250&&ref[2]>150&&ref[3]&&ref[0],JSON.stringify(ref));shown.add(c+'-'+i)
    }
   }
   assert.equal(shown.size,49);await click('categories',0);await page.locator('#zoom').click();
   await page.keyboard.press('ArrowRight');assert.equal(await page.locator('#shotpick').inputValue(),'1');
   await page.locator('#big').evaluate(el=>el.decode());await screen('zoom');
   await page.keyboard.press('ArrowLeft');assert.equal(await page.locator('#shotpick').inputValue(),'0');
   await page.keyboard.press('Escape');assert.equal(await page.locator('#modal').isVisible(),false)
  }
  await click('nav','features');
  const chapters=page.locator('#functions .chapter');
  assert.equal(await chapters.count(),46);assert.equal(await page.locator('#commands .cmd').count(),22);
  let union=0;for(const k of (await keys('groups')).slice(1)){await click('groups',k);union+=await chapters.count()}
  assert.equal(union,46);await page.locator('#clear').click();
  await page.fill('#find','DuckDB');assert(await chapters.count()>0);await page.fill('#find','$native-install');
  assert.equal(await page.locator('#commands .cmd').count(),1);await page.locator('#clear').click();
  await page.setViewportSize({width:360,height:800});
  for(const k of pages){await click('nav',k);await fit(k+'/360');await screen('phone-'+k)}
  assert.deepEqual(issues,[]);assert.deepEqual(net,[]);
  audit.reports[label]={sha256:await sha(file),pages:pages.length,combinations:visited.size,rows:visited.size*20,shots:shown.size,features:union,commands:22,errors:issues,network:net,captures};
  await page.close()
 }
}finally{await browser.close()}
await writeFile(path.join(out,'report.json'),JSON.stringify(audit,null,2)+'\n');
console.log(Object.entries(audit.reports).map(([k,v])=>[k,v.combinations,v.rows,v.shots,Object.keys(v.captures).length]));
