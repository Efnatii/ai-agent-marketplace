// Static report test, real Chromium in a new headless context. No user browser.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {resolve,join} from 'node:path';
import {writeFile,mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const [pw,chrome,dir,...urls]=process.argv.slice(2);
const {chromium}=createRequire(import.meta.url)(resolve(pw));
const b=await chromium.launch({executablePath:chrome,headless:true,args:['--disable-background-networking']});
await mkdir(dir,{recursive:true});
const counter={browser:b.version(),paths:0,measurements:0,scenes:0,shots:0,errors:[],external:[]};
try{
 for(const [id,url] of urls.entries())for(const [width,height,colorScheme]of [[1360,915,'light'],[375,815,'dark'],[812,846,'light']]){
  const p=await b.newPage({viewport:{width,height},colorScheme,locale:'ru-RU',offline:true});
  p.on('pageerror',e=>counter.errors.push(String(e).slice(0,200)));
  p.on('request',req=>{if(/^https?:/.test(req.url()))counter.external.push(req.url().slice(0,60))});
  await p.goto(pathToFileURL(resolve(url)).href);
  await p.waitForFunction(()=>document.querySelectorAll('#nav button').length>=4,null,{timeout:4200});
  let name=id+'-'+width;
  async function check(label,screenshot=false){
   const r=await p.evaluate(()=>({excess:document.documentElement.scrollWidth-innerWidth,err:/undefined|NaN|Infinity|%REPORT_DATA%/.test(document.body.innerText),visible:[...document.querySelectorAll('main>section')].filter(s=>!s.hidden).length}));
   if(r.excess>0||r.err||r.visible!==1)counter.errors.push([name,label,r]);
   if(screenshot)await p.screenshot({path:join(dir,name+'-'+label+'.png'),fullPage:false});
   counter.scenes++;
  }
  async function run(code){return p.evaluate(code)}
  await check('home',true);
  await run(()=>go('compare'));
  await p.waitForTimeout(100);
  await check('compare',true);
  const x=await run(()=>{
    let count=0,errors=[];
    const chk=()=>{
       let e=document.documentElement.scrollWidth-innerWidth,body=document.body.innerText;
       if(e>0||/undefined|NaN|Infinity/.test(body)||!document.querySelector('#values tbody tr'))errors.push([choice,start,route,e]);
       count++;
    };
    by('observations').open=true;
    for(const k in tasks){
      choice=k;
      if(k==='docs')for(const a of ['full','manual'])for(const s of ['first','changed']){stage=s;army=a;change();chk()}
      else if(k==='connection'||k==='calculation'){change();chk()}
      else for(const method of ['release_route','identical_route','pilot_route','before_explicit'])for(const s of ['all','cold','warm']){route=method;start=s;change();chk()}
    }
    by('observations').open=false;
    return {count,errors};
  });
  assert.equal(x.count,54);counter.measurements+=x.count;counter.errors.push(...x.errors);
  await run(()=>go('checks'));await p.waitForTimeout(70);await check('checks');
  await run(()=>go('commands'));await p.waitForTimeout(70);assert.equal(await p.locator('.cmd').count(),22);
  await run(()=>fillCommands('new'));assert.equal(await p.locator('.cmd').count(),12);
  await check('commands',true);
  await run(()=>fillCommands('old'));assert.equal(await p.locator('.cmd').count(),10);
  if(await run(()=>D.shots.length>0)){
   await run(()=>go('frames'));await p.waitForTimeout(100);
   const v=await run(async()=>{
    const seen=new Set(),fails=[];
    for(const [k,gallery]of galleries.entries()){
     selectedSet=k;
     for(const [i,[ref]]of gallery[1].entries()){
      frameIndex=i;setFrame();await by('shot').decode();
      if(by('shot').naturalWidth!==1280||by('shot').naturalHeight!==820||by('shotTitle').textContent!==gallery[1][i][1]||document.documentElement.scrollWidth>innerWidth)fails.push(ref);
      seen.add(ref);
     }
    }
    selectedSet=0;frameIndex=0;setFrame();by('next').click();by('prev').click();by('shot').click();await by('large').decode();
    if(!by('zoom').open)fails.push('zoom');
    by('unzoom').click();
    return {n:seen.size,fails};
   });
   assert.equal(v.n,31);counter.shots+=v.n;counter.errors.push(...v.fails);
   await check('frames',true);
  }
  await p.close();counter.paths++;
 }
}finally{await b.close();await writeFile(join(dir,'report.json'),JSON.stringify(counter,null,2));console.log(JSON.stringify(counter).slice(0,860))}
assert.equal(counter.errors.length,0);assert.equal(counter.external.length,0);
