// Open local files in an independent offscreen browser. No OS keyboard or mouse.
import {createRequire} from 'node:module';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const [pw,exe,out,publicFile,privateFile]=process.argv.slice(2);
const {chromium}=createRequire(import.meta.url)(pw);
const sha=b=>createHash('sha256').update(b).digest('hex');
const browser=await chromium.launch({headless:true,executablePath:exe,args:['--no-first-run','--disable-background-networking','--disable-extensions']});
try{
 await mkdir(out,{recursive:true});
 for(const [name,file] of [['release',publicFile],['local',privateFile]]){
  if(!file)continue;
  const p=await browser.newPage({viewport:{width:1260,height:832},offline:true,serviceWorkers:'block'});
  const errors=[],net=[],states=[],caps={},screens=[];
  p.on('pageerror',e=>errors.push(String(e)));
  p.on('request',r=>{if(!/^(?:file:|data:)/.test(r.url()))net.push(r.url().split(':')[0])});
  await p.goto(pathToFileURL(file).href,{waitUntil:'load'});
  const check=async kind=>{
   const r=await p.evaluate(async name=>{
    if(!$('widget').hidden){
     await $('shot').decode();
     if($('dimensions').textContent!=='PNG '+$('shot').naturalWidth+' × '+$('shot').naturalHeight)throw Error('Неверный размер '+name)
    }
    const nodes=[...document.querySelectorAll('select,button,td,th,input,h2,p,code')].filter(e=>e.getClientRects().length);
    const defects=nodes.filter(e=>{const b=e.getBoundingClientRect();return b.right>innerWidth+1||b.x< -1||e.scrollWidth>e.clientWidth+1}).map(e=>e.id||e.tagName+' '+e.textContent.slice(0,30));
    return {name,w:innerWidth,over:document.documentElement.scrollWidth-innerWidth,defects};
   },kind);
   states.push(r);
  };
  const pick=async (id,k)=>p.locator('#'+id+' [data-key="'+k+'"]').click({timeout:3000});
  const shoot=async k=>{let b=await p.screenshot({path:join(out,name+'-'+k+'.png')});screens.push([k,sha(b)])};
  await check('table');await shoot('table');
  const ids=await p.evaluate(async()=>{
   const seen=new Set();
   for(let mode of $('color').children)for(let size of $('size').children)for(let level of $('zoom').children){
    mode.click();size.click();level.click();
    for(let k of Object.keys(labels)){
     $('scene').value=k;$('scene').dispatchEvent(new Event('change'));await $('shot').decode();
     if($('dimensions').textContent!=='PNG '+$('shot').naturalWidth+' × '+$('shot').naturalHeight)throw Error('Подпись '+current());
     let u=current();if(!$('shot').src.endsWith(pics[u])||!$('shot').naturalWidth||$('shot').naturalWidth!==Math.round(Math.floor(Number(w)*100/Number(scale))*Number(scale)/100))throw Error(u);
     seen.add(u);
     if(!$('previous').hidden){
      $('previous').click();await $('shot').decode();if(!$('shot').src.endsWith(pics['old-'+u]))throw Error('Old '+u);
      seen.add('old-'+u);$('previous').click();await $('shot').decode()
     }
    }
   }
   if(local){
    $('nav').querySelector('[data-key="app"]').click();
    for(let m of $('screen').children){m.click();for(let id of [...$('desktopchoice').options].map(o=>o.value)){
     $('desktopchoice').value=id;$('desktopchoice').dispatchEvent(new Event('change'));
     await $('shot').decode();let k=group+'-'+id;if($('dimensions').textContent!=='PNG '+$('shot').naturalWidth+' × '+$('shot').naturalHeight||!$('shot').src.endsWith(pics[k])||!$('shot').naturalWidth)throw Error(k);seen.add(k)
    }}
   }
   if(seen.size!==keys.length)throw Error('Пропущены снимки '+keys.filter(k=>!seen.has(k)).join(','));
   return seen.size
  });
  assert.equal(ids,name==='local'?421:360);caps.frames=ids;
  await pick('nav','view');await pick('color','dark');await pick('zoom','100');await pick('size','736');
  await pick('scenes','gallery');await p.locator('#open').click();
  assert(await p.locator('dialog').isVisible());
  await p.locator('#fit').click();assert(await p.locator('#stage.fit').isVisible());
  await p.keyboard.press('Escape');assert(!(await p.locator('dialog').isVisible()));caps.zoom=true;
  await pick('nav','guide');
  const count=await p.evaluate(()=>{
   for(let b of $('cmd').children){b.click();const k=b.dataset.key;if($('name').textContent!=='$'+k||!$('skilltext').textContent.includes('$'+k))throw Error(k)}
   for(let o of $('op').options){$('op').value=o.value;$('op').dispatchEvent(new Event('change'));if(JSON.parse($('ophelp').textContent).inputs.action!==o.value||!$('optext').textContent)throw Error(o.value)}
   return [$('cmd').children.length,$('op').options.length]
  });
  assert.deepEqual(count,[22,46]);[caps.skills,caps.operations]=count;
  await p.locator('#filter').fill('сравнить');assert((await p.locator('#cmd button').count())>0);
  await p.locator('#filter').fill('');await pick('cmd','native-execution');
  await shoot('guide');
  for(let width of [1280,920,736,384,320,256]){
   await p.setViewportSize({width,height:840});
   for(const k of name==='local'?['app','view','guide','stats']:['view','guide','stats']){
    await pick('nav',k);if(k==='view')await pick('zoom',width<=384?'200':'100');
    await check(k);
    if(width===384||width===1280)await shoot(k+width)
   }
  }
  const result={browser:browser.version(),sha:sha(await readFile(file)),caps,errors,net,states,screens:Object.fromEntries(screens)};
  await writeFile(join(out,name+'.json'),JSON.stringify(result,null,2)+'\n');
  await p.close();let bad=states.filter(x=>x.over||x.defects.length);
  console.log(name,JSON.stringify({bad,errors,net,caps}));
  if(bad.length||errors.length||net.length)process.exitCode=1;
 }
}finally{await browser.close()}
