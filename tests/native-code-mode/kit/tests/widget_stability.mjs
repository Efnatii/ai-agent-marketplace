// Real MCP Apps iframe, real markup and browser. Host mirrors size notifications.
// The displayed PowerShell is inert. No program from a recording is executed.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { createRequire } from 'node:module';
import { readFile, readdir, mkdir, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
const [out, modulePath, exe, mode='full'] = process.argv.slice(2);
assert(out && ['probe','full','source'].includes(mode));
const plugin = resolve(process.env.NATIVE_TEST_PLUGIN || join(import.meta.dirname,'../plugins/native-code-mode'));
const [rel,...unexpected] = await readdir(join(plugin,'native-releases'));
assert.equal(unexpected.length,0);
const {nativeViewPage,codeBlock} = await import(pathToFileURL(join(plugin,'native-releases',rel,'native-raw-view.mjs')));
const markup = await nativeViewPage('raw','javascript',{compiled:mode!=='source'});
const {chromium} = createRequire(import.meta.url)(modulePath || 'playwright-core');
const hash = data => createHash('sha256').update(data).digest('hex');
const version = JSON.parse(await readFile(join(plugin,'plugin.json'))).version;
const report = {version,rel,sha256:hash(markup),mode,errors:[],observations:[]};
const input = '\n$c = Get-NetTCPConnection -LocalPort 18771 -State Listen -ErrorAction SilentlyContinue\n' +
 '$c | ForEach-Object {\n  $p=Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue\n' +
 '  [pscustomobject]@{Pid=$_.OwningProcess;Process=$p.ProcessName;Path=$p.Path}\n} | Format-List\n';
const output = '\r\n\r\nPid     : 34424\r\nProcess : pythonw\r\nPath    : C:\\Tools\\Python\\pythonw.exe\r\n\r\n\r\n\r\n';
const title='Проверка процесса панели';
function message(text, rank, code=input){
  return {input:{title,language:'powershell',code},result:{
    content:[{type:'text',text:codeBlock(code,'powershell')},{type:'text',text}],
    _meta:{'native-execution/title':title,'native-execution/view-rank':rank,
           'native-execution/output':{text,language:'text'}}}};
}
await mkdir(out,{recursive:true});
const browser=await chromium.launch({headless:true,chromiumSandbox:true,executablePath:exe||undefined,
  args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
report.browser=browser.version();
try {
  const page=await browser.newPage({viewport:{width:1000,height:820},locale:'ru-RU',colorScheme:'dark'});
  page.on('pageerror',e=>report.errors.push(e.message));
  await page.route('**/*',r=>r.abort());
  await page.setContent('<style>body {margin:0; background:#202020}iframe {border:0;display:block}</style>');
  await page.evaluate(html=>{
    const frame=document.createElement('iframe');
    frame.width=736;frame.height=300;
    const send=fields=>frame.contentWindow.postMessage({jsonrpc:'2.0',...fields},'*');
    window.present=({input,result})=>{
      send({method:'ui/notifications/tool-input',params:{arguments:input}});
      send({method:'ui/notifications/tool-result',params:result});
    };
    window.sizes=[];
    window.addEventListener('message',({data,source})=>{
      if (source!==frame.contentWindow) return;
      if (data.method==='ui/initialize')send({id:data.id,result:{hostContext:{theme:'dark'},hostCapabilities:{}}});
      if (data.method==='ui/notifications/initialized')window.ready=true;
      if (data.method==='ui/notifications/size-changed'){
        window.sizes.push(data.params.height);
        frame.height=data.params.height;
      }
    });
    frame.srcdoc=html;
    document.body.appendChild(frame);
  },markup);
  await page.waitForFunction(()=>window.ready,null,{timeout:4000});
  const guest=page.frames()[1];
  const sample=async (frames=20)=>page.evaluate(async count=>{
    const rows=[];
    for(let i=0;i<count;i++){
      await new Promise(requestAnimationFrame);
      const iframe=document.querySelector('iframe');
      const doc=iframe.contentDocument;
      const panel=[...doc.querySelectorAll('.output-fold-preview')].find(x=>x.querySelector('figcaption')?.textContent.startsWith('Вывод'));
      const c=panel?.querySelector('code');
      if(!c)continue;
      const row=[Math.ceil(doc.body.getBoundingClientRect().height),
        Math.round(panel.getBoundingClientRect().height),c.scrollHeight,c.clientHeight,
        Number(panel.hasAttribute('data-folded')),Number(!panel.querySelector('button').hidden),+iframe.height];
      if(!rows.length||String(row)!==String(rows.at(-1).v))rows.push({i,v:row});
    }
    return {rows,sizes:window.sizes.splice(0)};
  },frames);
  let rank=Date.now();
  async function show(key,text,code=input,frames=20){
    const args=message(text,++rank,code);
    await page.evaluate(x=>window.present(x),args);
    await guest.waitForFunction(t=>[...document.querySelectorAll('pre code')].some(el=>el.textContent.replaceAll('\r','')===t),text.replaceAll('\r',''),{timeout:3000});
    await page.evaluate(()=>window.sizes.splice(0));
    const s=await sample(frames);
    const stable=s.rows.length>0 && s.rows.filter(x=>x.i>=5).length===0 && s.sizes.length<=2;
    const obs={key,stable,...s};
    report.observations.push(obs);
    if(!stable)report.errors.push(key+' unstable');
    return obs;
  }
  const first=await show('powershell',output,input,55);
  // The last layout of a burst can supersede the observer's sample before
  // the host gets it. A new header belongs to the parent, never to the panel.
  const frameRace=await page.evaluate(async()=>{
    const iframe=document.querySelector('iframe'), doc=iframe.contentDocument;
    const raf=()=>new Promise(resolve=>iframe.contentWindow.requestAnimationFrame(resolve));
    const before=iframe.getBoundingClientRect();
    const marker=doc.querySelector('pre code'), line=marker.getBoundingClientRect().top;
    const sample=doc.createElement('div');
    sample.style.height='72px';
    window.sizes.length=0;
    await raf();
    doc.body.append(sample);
    await raf();
    sample.remove();
    for(let i=0;i<5;i++) await raf();
    const stale=window.sizes.splice(0);
    const externalHeader=document.createElement('section');
    externalHeader.style.height='37px';
    document.body.prepend(externalHeader);
    for(let i=0;i<4;i++)await raf();
    const after=iframe.getBoundingClientRect();
    const metric={stale,parentDelta:after.top-before.top,heightDelta:after.height-before.height,
      contentDelta:marker.getBoundingClientRect().top-line,hostResize:window.sizes.splice(0)};
    externalHeader.remove();
    return metric;
  });
  report.frameRace=frameRace;
  assert.deepEqual(frameRace,{stale:[],parentDelta:37,heightDelta:0,contentDelta:0,hostResize:[]});
  await page.screenshot({path:join(out,'powershell.png'),clip:{x:0,y:0,width:736,height:450}});
  for(const n of [5,6,7,8,9]){
    await show('trailing-'+n,output.trimEnd()+'\r\n'.repeat(n-4));
  }
  await show('plain-lines',Array.from({length:8},(_,i)=>'line '+i).join('\n'));
  await show('short','OK');
  if(mode!=='probe'){
    const action=async (area,expand) => {
      const before=await guest.evaluate(({area,expand})=>{
        const field=[...document.querySelectorAll('.output-fold-preview')].find(p=>p.querySelector('figcaption')?.textContent.startsWith(area));
        const [button,...other]=field?.querySelectorAll(':scope > .output-disclosure:not([hidden])')??[];
        if (!button || other.length || button.getAttribute('aria-expanded')===String(expand))throw Error('Unexpected controls: '+area);
        const code=field.querySelector('code');
        const height=field.offsetHeight;
        const content=code.textContent;
        button.click();
        return {content,height};
      },{area,expand});
      const state=await sample(12);
      const after=await guest.evaluate(area=>{
        const field=[...document.querySelectorAll('.output-fold-preview')].find(p=>p.querySelector('figcaption')?.textContent.startsWith(area));
        return {content:field.querySelector('code').textContent,height:field.offsetHeight,
          expanded:field.querySelector('button').getAttribute('aria-expanded')};
      },area);
      assert.equal(after.expanded,String(expand));
      assert.equal(hash(before.content),hash(after.content));
      assert(expand ? before.height<after.height : before.height>after.height);
      assert(state.sizes.length<=2 && !state.rows.some(r=>r.i>=5));
      return {from:before.height,to:after.height,hostChanges:state.sizes.length,textSha:hash(after.content)};
    };
    report.actions=[];
    for(const width of [736,340,512,940]){
      await page.locator('iframe').evaluate((el,w)=>el.width=w,width);
      await page.waitForFunction(w=>document.querySelector('iframe').contentDocument.body.offsetWidth===w,width);
      const longCode=input+'\n'.repeat(19);
      await show('width-'+width,'#'+width+' '+output,longCode,20);
      const check={width};
      for (const area of ['Код','Вывод']){
        const open=await action(area,true);
        const close=await action(area,false);
        assert.equal(open.from,close.to);
        assert.equal(open.to,close.from);
        check[area]={open,close};
      }
      report.actions.push(check);
    }
    for(const [name,value] of [['blank','\n'.repeat(12)],['lf','до\n\nпосле\n'+'\n'.repeat(8)],
        ['wrap','строка '.repeat(140)],['tab','A\tB\n'.repeat(19)],['wide','🌐'.repeat(400)+'\n\n']]){
      await show(name,value,input,20);
    }
    const parked=await page.evaluate(async ()=>{
      const iframe=document.querySelector('iframe');
      const count=()=>iframe.contentDocument.querySelectorAll('.output-fold').length;
      const initial=count();
      for(let i=0;i<5;i++){
        iframe.style.display='none';
        await new Promise(r=>setTimeout(r,65));
        iframe.style.display='';
        await new Promise(r=>setTimeout(r,120));
      }
      return {initial,after:count(),sizes:window.sizes.splice(0)};
    });
    report.parked=parked;
    assert.equal(parked.initial,parked.after);
    assert(parked.sizes.length<=1);
    const final=await sample(60);
    assert.equal(final.rows.length,1);
    assert.equal(final.sizes.length,0);
    report.idle={frames:60,sizeChanges:final.sizes.length};
  }
} catch(e) {report.errors.push(e.stack.slice(0,800));}
finally {
  await browser.close();
  await writeFile(join(out,'stability.json'),JSON.stringify(report,null,2));
  console.log(report.version,report.rel,report.browser);
  console.log(report.observations.length+' cases, '+(report.actions?.length||0)+' widths, '+report.errors.length+' errors');
  for(const {key,rows,sizes,stable} of report.observations)if(!stable||key==='powershell')
    console.log(key,stable?'stable':'unstable','transitions',rows.length-1,'reported',sizes.length,'states',JSON.stringify(rows.slice(0,3)));
  if(report.errors.length) {console.error(report.errors.join('\n'));process.exitCode=1;}
}
