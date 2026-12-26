// Offline reader acceptance. Playwright drives an isolated headless instance only.
import {createRequire}from'node:module';
import {readFile,writeFile,mkdir}from'node:fs/promises';
import {join,resolve}from'node:path';
import {pathToFileURL}from'node:url';
import {createHash}from'node:crypto';
import assert from'node:assert/strict';
const [doc,out,pw,exe]=process.argv.slice(2),{chromium}=createRequire(import.meta.url)(pw);
await mkdir(out,{recursive:true});
const sha=b=>createHash('sha256').update(b).digest('hex');
const d={html:sha(await readFile(doc)),source:sha(await readFile(new URL(import.meta.url))),requests:[],errors:[],cases:[]};
const browser=await chromium.launch({headless:true,chromiumSandbox:true,executablePath:exe,args:['--disable-background-networking','--no-default-browser-check','--disable-sync']});
try{
 d.browser=browser.version();
 for (const [width,height] of [[1366,820],[935,720],[390,844]]){
  const ctx=await browser.newContext({viewport:{width,height},acceptDownloads:false,offline:true});
  const page=await ctx.newPage();
  const c={width,height,shots:{},frames:0,commands:0,stats:0,checks:0};
  d.cases.push(c);
  await page.addInitScript(()=>{Object.defineProperty(navigator,"clipboard",{value:{writeText:async str=>{window.copied=str}}})});
  page.setDefaultTimeout(4500);
  page.on('pageerror',e=>d.errors.push(e.message));
  page.on('request',r=>{if(!/^(?:file:|data:)/.test(r.url()))d.requests.push(new URL(r.url()).protocol)});
  await page.goto(pathToFileURL(resolve(doc)).href);
  const l=css=>page.locator(css);
  const nav=name=>l('[data-nav="'+name+'"]').click();
  const press=async (loc)=>loc.click({timeout:3000});
  const fit=async name=>{
   const excess=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
   assert(excess<=0,name+' overflow '+excess);c.checks++;
  };
  const shot=async tag=>{
   await fit(tag);
   const blob=await page.screenshot({path:join(out,width+'-'+tag+'.png'),animations:'disabled'});
   c.shots[tag]=sha(blob);
  };
  assert.equal(await l('.cmds button').count(),10);
  await shot('commands');
  for (const button of await l('.cmds button').all()){
   await press(button);
   const name=await button.getAttribute('data-key');
   assert.equal(await l('.eyebrow').textContent(),'$native-'+name);
   await press(l('.copy'));
   assert((await page.evaluate(()=>window.copied)).startsWith('$native-'+name));
   await fit(name);
   c.commands++;
  }
  await nav('catalog');
  const q=l('input'),pick=l('select').first(),filter=l('select').last();
  await q.fill('openpyxl');assert.equal((await l('.card h2').textContent()).toLowerCase(),'openpyxl');
  await q.fill('step');assert((await l('.book').innerText()).toLowerCase().includes('ocp'));
  await q.fill('decimal.js');await pick.selectOption('node');
  assert.equal(await l('.card h2').innerText(),'decimal.js');
  await q.fill('');await filter.selectOption('isolated');
  assert.equal(await l('.book button').count(),7);
  await shot('library');
  await filter.selectOption('all');await pick.selectOption('bun');await q.fill('file-type');
  assert.match(await l('.card').innerText(),/Bun.resolveSync/);
  await pick.selectOption('powershell');await q.fill('importexcel');
  assert.match(await l('.card').innerText(),/Import-Module/);
  await pick.selectOption('python');await q.fill('no-pack-123-never');assert.equal(await l('.book button').count(),0);
  await q.fill('');
  await press(l('.page button').last());assert.match(await l('.page span').innerText(),/^2 /);
  await nav('screens');
  for(const group of ['Codex App','Вызовы','Оформление']){
   await press(page.getByRole('button',{name:group,exact:true}).first());
   for(const btn of await l('.gallery .list button').all()){
    await press(btn);
    const name=await btn.innerText(),picture=l('.gallery img');
    assert.equal(await picture.getAttribute('alt'),name);
    assert(await picture.evaluate(async el=>{await el.decode();return el.naturalWidth===Number(el.getAttribute('width'))}));
    await fit('img '+name);
    c.frames++;
    if(c.frames===3||c.frames===9)await shot('screen-'+c.frames);
   }
  }
  assert.equal(c.frames,28);
  await press(l('.gallery .frame'));
  assert(await l('dialog').isVisible());
  const standard=await l('#full').evaluate(im=>im.clientWidth);
  await press(l('#full'));
  assert((await l('#full').evaluate(im=>im.clientWidth))>standard);
  assert(await l('#imagearea').evaluate(el=>el.scrollWidth>el.clientWidth));
  await page.keyboard.press('ArrowRight');assert.match(await l('dialog #caption').innerText(),/1 \/ 28$/);
  await page.keyboard.press('ArrowLeft');assert.match(await l('dialog #caption').innerText(),/28 \/ 28$/);
  await page.keyboard.press('Escape');assert(!await l('dialog').isVisible());
  await nav('stats');
  for(const b of await l('.stats button').all()){await press(b);await fit('stats');assert(await l('table').isVisible());c.stats++}
  await press(l('[data-k="archive"]'));assert.match(await l('.card .tag').innerText(),/Превышен/);await shot('archive');
  await nav('choices');await q.fill('openpyxl');assert.equal((await l('.card h2').innerText()).toLowerCase(),'openpyxl');
  await press(l('.card button'));assert.equal(await q.inputValue(),'openpyxl');
  await fit('crosslink');
  assert.equal(await page.evaluate(()=>location.hash),'#catalog');
  await ctx.close();
 }
 assert(!d.errors.length&&!d.requests.length);
 d.ok=true;
} catch(e) {console.error(e.message.slice(0,245));throw e}
finally{
 await browser.close();
 await writeFile(join(out,'proof.json'),JSON.stringify(d,null,2));
 console.log(JSON.stringify(d.cases.map(({width,frames,commands,stats,checks})=>({width,frames,commands,stats,checks}))));
}
