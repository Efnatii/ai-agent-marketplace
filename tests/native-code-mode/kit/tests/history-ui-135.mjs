// Run the released, compiled iframe, with an offline MCP Apps message host.
// The only allowed read comes from the same chat's archived bytes.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {mkdirSync,writeFileSync,readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import {fixture,read,nativeViewPage,plugin} from './history-fixture-135.mjs';

const [pw,exe,out,home,mode='all']=process.argv.slice(2);
const {chromium}=createRequire(import.meta.url)(pw||'playwright-core');
const markup=await nativeViewPage('raw','javascript',{compiled:true});
const interrupt=mode==='interrupt';
const {base,tid,item}=fixture(home||undefined,interrupt);
const sha=text=>createHash('sha256').update(text).digest('hex');
const title=item.arguments.title, parent=item.result._meta['native-execution/code-mode-parent'];
const version=JSON.parse(readFileSync(join(plugin,'plugin.json'))).version;
const result={version,kind:home?'saved':'fixture',markup:sha(markup),network:[],errors:[],views:[]};
mkdirSync(out,{recursive:true});
const browser=await chromium.launch({headless:true,chromiumSandbox:true,executablePath:exe||undefined,
  args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
result.browser=browser.version();
let page,frame;
const checkSize=async()=>frame.evaluate(async()=>{
  const tick=()=>new Promise(resolve=>requestAnimationFrame(resolve));
  await tick(); await tick();
  const dims=[];
  for(let n=0;n<9;n++){await tick();dims.push(Math.floor(document.body.getBoundingClientRect().height))}
  const inView=x=>x.getClientRects().length>0 && x.getBoundingClientRect().height>0;
  const tables=[...document.querySelectorAll('.lab-grid table')].filter(inView);
  const heads=[...document.querySelectorAll('li summary')].filter(inView);
  return {tables:tables.length,rows:tables.flatMap(t=>[...t.querySelectorAll('tbody tr')].map(r=>r.cells[0]?.textContent)),
    summaries:heads.length,height:dims.at(-1),jitter:Math.max(...dims)-Math.min(...dims),overflow:document.documentElement.scrollWidth-innerWidth,
    rails:[...document.querySelectorAll('.recorded-read-result .output-fold')].filter(inView).length};
});
const click=async loc=>{await loc.first().waitFor({state:'visible',timeout:4500});await loc.first().evaluate(el=>el.click())};
try{
 for (const [width,scale] of (mode==='one'||interrupt?[[736,1]]:[[360,1],[595,1.25],[736,1],[736,1.5],[1060,1],[490,2]])){
  const taps=[];
  let releaseRead;
  const firstRead=new Promise(resolve=>{releaseRead=resolve;});
  const sample={width,scale,taps,states:[]};result.views.push(sample);
  page=await browser.newPage({viewport:{width,height:940},locale:'ru-RU',deviceScaleFactor:scale,colorScheme:'dark'});
  page.setDefaultTimeout(4600);
  page.on('pageerror',e=>result.errors.push(e.message));
  await page.route('**/*',r=>{result.network.push(r.request().resourceType());return r.abort()});
  await page.exposeFunction('loadSaved',async p=>{
    try{
      assert.equal(p.name,'native_code_mode_cell');
      const args=p.arguments;
      assert.equal(args.item_id,parent);
      const readArgs={cell:args.cell,linkedItem:args.item_id,offset:args.offset,startedAt:args.started_at,before:args.before,
        savedArchives:args.saved_archives,readResult:args.read_result,cellOutput:args.cell_output};
      taps.push(args.read_result?'disclosure':args.cell_output?'output':'cell');
      if (interrupt && args.read_result && taps.filter(t=>t==='disclosure').length===1) await firstRead;
      const page=await read(base,tid,readArgs);
      assert.ok(page);
      if(interrupt && page.result?.presentation?.savedViewRef) {
        const ref=page.result.presentation.savedViewRef;
        assert.ok(ref.size>60*1024 && ref.size<82*1024);
        sample.bytes=ref.size;
        sample.pieces=Math.ceil(ref.size/(36*1024));
      }
      if(interrupt && page.result?.savedChunk?.offset>0 && !sample.injected) {
        sample.injected=true;
        return {isError:true,content:[{type:'text',text:'Смоделирован обрыв части таблицы'}]};
      }
      return {content:[],_meta:{'native-execution/code-mode-cell':page}};
    }catch(e){result.errors.push(String(e.message).slice(0,144));return {isError:true,content:[{type:'text',text:'Ошибка проверки'}]} }
  });
  await page.setContent('<style>body{margin:0;background:#202020}iframe{border:0;display:block;width:100%}</style>');
  await page.evaluate(({html,payload})=>{
    const iframe=document.createElement('iframe');iframe.height=440;
    const send=body=>iframe.contentWindow.postMessage({jsonrpc:'2.0',...body},'*');
    window.addEventListener('message',async ({source,data:m})=>{
      if(source!==iframe.contentWindow)return;
      if(m.method==='ui/initialize')send({id:m.id,result:{hostContext:{theme:'dark'},hostCapabilities:{}}});
      if(m.method==='ui/notifications/initialized'){
        send({method:'ui/notifications/tool-input',params:{arguments:payload.arguments}});
        send({method:'ui/notifications/tool-result',params:payload.result});
      }
      if(m.method==='ui/notifications/size-changed')iframe.height=m.params.height;
      if(m.method==='tools/call')send({id:m.id,result:await window.loadSaved(m.params)});
    });
    iframe.srcdoc=html;document.body.append(iframe);
  },{html:markup,payload:item});
  await page.waitForFunction(()=>Boolean(document.querySelector('iframe')?.contentDocument?.querySelector('.batch-group-code')));
  frame=page.frames()[1];
  const snap=async name=>{
    const row=await checkSize();sample.states.push({name,...row});
    if((width===736&&scale===1)||name==='last'){
      const filename='history-'+width+'-'+scale+'-'+name+'.png';
      const file=join(out,filename);
      await page.locator('iframe').screenshot({path:file,animations:'disabled'});
      row.image=filename;
      sample.states.at(-1).image=filename;
      sample.states.at(-1).sha=sha(readFileSync(file));
    }
    assert.ok(row.overflow<=1,JSON.stringify(row));assert.equal(row.jitter,0);
    return row;
  };
  const native=await snap('native');
  assert.equal(native.tables,1);
  await click(frame.locator('.batch-group-code'));
  const li=frame.locator('li summary').filter({hasText:title});
  await li.first().waitFor({state:'visible'});
  const folded=await snap('summary');
  assert.equal(folded.tables,0);assert.equal(taps.filter(k=>k==='disclosure').length,0);
  await click(li);
  if(interrupt){
    const loading=frame.getByText('Читаю результат…',{exact:true});
    await loading.first().waitFor({state:'visible'});
    try {
      assert.equal(await frame.locator('li .code-mode-actions[hidden]:visible').count(),0);
      assert.equal(await frame.getByText('Повторить чтение',{exact:true}).isVisible(),false);
      sample.hiddenWhileReading=true;
    } finally { releaseRead(); }
    const retry=frame.getByText('Повторить чтение',{exact:true});
    await retry.first().waitFor({state:'visible'});
    assert.equal(sample.injected,true);
    const partial=await snap('interrupted');assert.equal(partial.tables,0);
    assert.ok(await frame.getByText('Не удалось прочитать таблицу целиком.',{exact:false}).first().isVisible());
    await click(retry);
  }
  const table=frame.locator('li .lab-grid table:visible');
  await table.waitFor({state:'visible'});
  const readRows=await snap('first');
  assert.equal(readRows.tables,1);assert.equal(readRows.rows[0],'QF1');
  await click(frame.locator('li .lab-tools button[title="Следующие строки"]:visible,li .lab-tools button[aria-label="Следующие строки"]:visible'));
  await frame.waitForFunction(()=>[...document.querySelectorAll('li td')].some(t=>t.textContent==='QF16'));
  const last=await snap('last');
  assert.equal(last.rows.at(-1),'QF16');
  assert.equal(new Set([...readRows.rows,...last.rows]).size,16);
  await click(li);
  const closed=await snap('closed');assert.equal(closed.tables,0);
  assert.equal(await frame.locator('li .lab-grid table').count(),0);
  await click(li);await table.waitFor({state:'visible'});
  const again=await snap('again');assert.equal(again.tables,1);
  await click(frame.locator('.batch-tab'));
  await frame.locator('.lab-grid table:visible').first().waitFor();
  const ret=await snap('return');assert.equal(ret.tables,1);
  assert.equal(ret.height,native.height);
  // The first attempt stops at the second piece. Both complete disclosures
  // then fetch one header plus exactly the number of chunks in the saved data.
  assert.equal(taps.filter(k=>k==='disclosure').length,interrupt?3+2*(1+sample.pieces):2);
  assert.equal(taps.filter(k=>k==='cell').length,1);
  assert.deepEqual(result.errors,[]);assert.deepEqual(result.network,[]);
  await page.close();
 }
 result.verified=true;
} catch(e){
 result.verified=false;
 result.issue=e.message.slice(0,352);
 if(frame && !frame.isDetached()) {
   result.diag=await frame.evaluate(()=>({text:document.body.innerText.slice(-316),
     buttons:[...document.querySelectorAll('button')].filter(b=>b.offsetHeight).slice(-14).map(b=>b.getAttribute('aria-label')||b.title||b.className)}));
   await page.screenshot({path:join(out,'issue.png'),fullPage:true}).catch(()=>{});
 }
 throw e;
}finally{
 writeFileSync(join(out,'report.json'),JSON.stringify(result,null,2));
 console.log(JSON.stringify({ok:result.verified,sizes:result.views.length,states:result.views.reduce((n,s)=>n+s.states.length,0),errors:result.errors.slice(0,2),issue:result.issue}));
 await browser.close();
}
