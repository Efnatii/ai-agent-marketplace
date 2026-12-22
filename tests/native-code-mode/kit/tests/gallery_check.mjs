// Load the distributed HTML as a file, with zero network access and real Chromium image decoding.
import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const [name,playwright,chrome,tag='final']=process.argv.slice(2);
assert.match(name||'',/^[a-z0-9-]+$/);assert.match(tag,/^[a-z0-9]+$/);
const base=path.resolve(import.meta.dirname,'..');
const require=createRequire(import.meta.url);
const {chromium}=require(playwright||'playwright-core');
const sha=x=>createHash('sha256').update(x).digest('hex');
const original=path.join(base,'artifacts','Native-Codex-App.html');
const storage=path.join(base,'work','gallery-'+name);
const manifest=JSON.parse(await fs.readFile(path.join(base,'evidence','gallery-'+tag+'.json'),'utf8'));
await fs.mkdir(storage);
const digest=sha(await fs.readFile(original));assert.equal(manifest.file,digest);
const evidence=path.join(base,'evidence','gallery-check-'+name+'.json');
const browser=await chromium.launch({executablePath:chrome||undefined,headless:true,chromiumSandbox:true,
  args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
const result={schema:1,file:digest,browser:browser.version(),failures:[],external:[],checks:[],ok:false};
try{
 const ctx=await browser.newContext({viewport:{width:1280,height:840},locale:'ru-RU',serviceWorkers:'block',reducedMotion:'reduce'});
 await ctx.route('**/*',async r=>{
    if(r.request().url()===pathToFileURL(original).href)return r.continue();
    result.external.push(r.request().url().slice(0,84));await r.abort()
 });
 const page=await ctx.newPage();
 page.on('pageerror',err=>result.failures.push(err.stack.slice(0,410)));
 await page.goto(pathToFileURL(original).href,{waitUntil:'load'});
 const validate=async (width,all)=>{
    await page.setViewportSize({width,height:840});
    const details=await page.evaluate(async({all})=>{
      const next=()=>new Promise(resolve=>requestAnimationFrame(resolve));
      const failures=[], ids=[],widths=[];
      const assert=(cond,key)=>{if(!cond)failures.push([key,current.id])};
      const fit=()=>document.documentElement.scrollWidth<=innerWidth+1;
      const shot=async()=>{
        const img=$('photo');
        await img.decode();await next();
        ids.push([current.id,img.dataset.key]);
        assert(img.naturalWidth===current.screen[0]&&img.naturalHeight===current.screen[1],'decode');
        assert(img.dataset.key===current.picture&&current.id===$('stage').dataset.shot,'matching ID');
        assert(fit(),'horizontal overflow');
        const rect=$('frame').getBoundingClientRect();
        assert(rect.width>40&&rect.height>10&&rect.right<=innerWidth+.01,'viewport');
        const clip=mode==='card'&&current.clip?current.clip:{width:current.screen[0],height:current.screen[1],x:0,y:0};
        const photo=img.getBoundingClientRect();
        const ratio=rect.width/clip.width;
        assert(Math.abs(rect.height-clip.height*ratio)<1,'aspect ratio');
        assert(Math.abs(rect.left-photo.left-clip.x*ratio)<1&&Math.abs(rect.top-photo.top-clip.y*ratio)<1,'crop offset');
        assert(Math.abs(photo.width-current.screen[0]*ratio)<1&&Math.abs(photo.height-current.screen[1]*ratio)<1,'scaled frame');
        widths.push(rect.width);
        $('layers').children[2].click();
        assert(!$('detail').hidden&&$('detail').querySelectorAll('details').length===groups[group].scenes[scene].ops.length+1&&fit(),'details');
        $('layers').children[1].click();await img.decode();
        assert($('frame').getBoundingClientRect().width>90&&fit(),'full window');
        const b=$('layers').children[0];if(!b.disabled)b.click();
      };
      if(all){
        for(let i=0;i<linear.length;i++){await shot();$('next').click()}
        assert(current.id===linear[0][4],'wrap');$('prev').click();assert(current.id===linear.at(-1)[4],'prev');$('next').click();
      }else{
        for(let i=0;i<groups.length;i++){
          $('tabs').children[i].click();
          for(let j=0;j<groups[i].scenes.length;j++){
            $('scenario').selectedIndex=j;$('scenario').dispatchEvent(new Event('change'));
            await shot();
          }
        }
      }
      $('docsTab').click();
      for(let i=0;i<$('docType').options.length;i++){
        $('docType').selectedIndex=i;$('docType').dispatchEvent(new Event('change'));
        assert($('doc').textContent===Object.values(db.text)[i]&&$('doc').textContent.length>80&&fit(),'markdown');
      }
      $('app').click();$('tabs').children[0].click();$('layers').children[0].click();
      await $('photo').decode();await next();
      return {ids,failures,docs:$('docType').options.length,minimum:Math.min(...widths),maximum:Math.max(...widths)};
    },{all});
    result.failures.push(...details.failures);
    const pairs=new Map(manifest.links.map(r=>[r.case,r.sha]));
    assert(details.ids.every(([id,digest])=>pairs.get(id)===digest));
    if(all)assert.equal(new Set(details.ids.map(z=>z[0])).size,manifest.screens);
    const png=await page.screenshot({path:path.join(storage,'app-'+width+'.png')});
    result.checks.push({width,count:details.ids.length,selectionHash:sha(JSON.stringify(details.ids)),docs:details.docs,widthRange:[details.minimum,details.maximum],picture:sha(png)});
 };
 for(const width of [1280,768,393]) await validate(width,true);
 await page.setViewportSize({width:1280,height:840});
 await page.evaluate(()=>{$('tabs').children[0].click();$('scenario').selectedIndex=1;$('scenario').dispatchEvent(new Event('change'));$('layers').children[2].click()});
 await page.screenshot({path:path.join(storage,'hidden.png')});
 await ctx.close();
 result.ok=!result.failures.length&&!result.external.length;
}finally{
 await browser.close();await fs.writeFile(evidence,JSON.stringify(result,null,2),{flag:'wx'});
 console.log(name,result.ok,result.checks.map(q=>[q.width,q.count]),result.failures.slice(0,6),result.external.length)
}
assert(result.ok);
