// Render captured, local-only results from the App Server. Replay window pages
// only for the original request. No local command, CDP host or network is required.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {readFile,readdir,mkdir,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const [fixtures,out,pw,exe,mode='full']=process.argv.slice(2);
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [rel,...extra]=await readdir(join(plugin,'native-releases'));
assert(!extra.length);
const {nativeViewPage}=await import(pathToFileURL(join(plugin,'native-releases',rel,'native-raw-view.mjs')));
const scale=mode.startsWith('scale-');
const html=await nativeViewPage('raw','javascript',{compiled:!mode.endsWith('source')});
const {chromium}=createRequire(import.meta.url)(pw||'playwright-core');
const read=async id=>JSON.parse(await readFile(join(fixtures,id+'.json'),'utf8'));
const fixturesByKind=await read('examples'),end=await read('end'),asc=await read('asc'),sort=await read('sort'),page1=await read('page');
// The page endpoint only sends rows. Simulate a query that also has a file
// source and a plan. Open its lazy panels *after* leaving the initial page.
const late=fixturesByKind.table.result._meta['native-execution/workbench'].view.data;
late.plan='Projection QF1 by position';
late.inputs=[{path:'bill-for-late-open.xlsx',sheet:'Э7',table:'parts'}];
const highlights={};
for(const kind of ['index.source','index.search']){
  const v=fixturesByKind[kind].result._meta['native-execution/workbench'].view;
  highlights[v.locations.key]={};
  for(const i of v.locations.indices)highlights[v.locations.key][i]=await read(kind+i);
}
const report={version:JSON.parse(await readFile(join(plugin,'plugin.json'))).version,rel,html:createHash('sha256').update(html).digest('hex'),errors:[],results:[],requests:[]};
await mkdir(out,{recursive:true});
const br=await chromium.launch({headless:true,chromiumSandbox:true,executablePath:exe||undefined,
  args:['--disable-sync','--disable-background-networking','--disable-component-update','--no-default-browser-check']});
report.browser=br.version();
try{
  const ctx=await br.newContext({locale:'ru-RU',viewport:{width:1088,height:900}});
  await ctx.route('**/*',r=>{report.errors.push('Unexpected network');return r.abort()});
  for(const [width,theme]of(scale?[[736,'dark'],[736,'light']]:mode==='full'||mode==='source-lines'?[[736,'dark'],[362,'dark'],[1024,'light']]:[[736,'dark']])){
    const page=await ctx.newPage();page.setDefaultTimeout(3800);
    await page.emulateMedia({colorScheme:theme});
    page.on('pageerror',e=>report.errors.push(e.message));
    await page.setContent('<style>body{margin:0;background:'+(theme==='dark'?'#202020':'#fff')+'}iframe{display:block;border:0}</style>');
    await page.evaluate(({width,html,end,asc,sort,page1,theme,keys,highlights})=>{
      const f=document.createElement('iframe');f.width=width;f.height=300;
      window.calls=[];window.sizes=[];
      const send=fields=>f.contentWindow.postMessage({jsonrpc:'2.0',...fields},'*');
      window.present=({input,result},rank)=>{
        result._meta['native-execution/view-rank']=rank;
        send({method:'ui/notifications/tool-input',params:{arguments:input}});
        send({method:'ui/notifications/tool-result',params:result});
      };
      window.addEventListener('message',({data,source})=>{
        if(source!==f.contentWindow)return;
        const p=data.params;
        if(data.method==='ui/initialize')send({id:data.id,result:{hostContext:{theme},hostCapabilities:{}}});
        if(data.method==='ui/notifications/initialized')window.ready=true;
        if(data.method==='ui/notifications/size-changed'){f.height=p.height;window.sizes.push(p.height)}
        if(data.method==='tools/call'){
          const a=p.arguments;
          const key=p.name==='native_view_archive'&&a.workbench&&a.key;
          // A live subscription can only run against an App Server. Keep it
          // outstanding for this immutable snapshot and audit its frequency separately.
          if(p.name==='native_view_wave'&&typeof a.failureAfter==='number'&&a.key){
            window.calls.push([p.name,'subscription',true]);return;
          }
          const result=highlights[key]?.[a.offset]??(key===keys.pdf&&a.offset===0?page1:
            key===keys.table&&a.offset===999988&&!a.sort?end:
            key===keys.table&&a.offset===0&&a.sort==='qty'?(a.desc?sort:asc):null);
          window.calls.push([p.name,a.offset,!!result]);
          send({id:data.id,result:result||{isError:true,content:[{type:'text',text:'Недоступная область'}]}});
        }
      });
      f.srcdoc=html;document.body.appendChild(f);
    },{width,html,end,asc,sort,page1,theme,highlights,keys:Object.fromEntries(['pdf','table'].map(k=>[k,fixturesByKind[k].result._meta['native-execution/workbench'].view.key]))});
    await page.waitForFunction(()=>window.ready);
    const ui=page.frames()[1],q=s=>ui.locator(s);
    const idle=()=>ui.evaluate(async()=>{for(let i=0;i<6;i++)await new Promise(requestAnimationFrame)});
    const show=async(k,rank)=>{
      await page.evaluate(({it,rank})=>window.present(it,rank),{it:fixturesByKind[k],rank});
      await idle()
    };
    const click=sel=>q(sel).first().evaluate(el=>el.click());
    const summary=t=>ui.locator('summary').filter({hasText:t}).first().evaluate(el=>el.click());
    const snap=async name=>{await idle();return page.locator('iframe').screenshot({path:join(out,name+'-'+width+'.png'),animations:'disabled'})};
    if(mode.startsWith('source-lines')){
      const {checkLines}=await import('./source_cards_154.mjs');
      await checkLines({show,q,report,snap,fixturesByKind,theme,width});
      await page.close();continue;
    }
    if(mode.startsWith('focus')){
      const {checkFocus}=await import('./focus_123.mjs');
      await checkFocus({ui,show,q,click,report,idle});
      await page.close();continue;
    }
    if(scale){
      const {checkScale}=await import('./scaling_123.mjs');
      await checkScale({page,theme,q,ui,report,fixturesByKind,show,click,summary,mode,idle,out});
      report.requests.push(...await page.evaluate(()=>window.calls));
      await page.close();continue;
    }
    let rank=100;
    for(const k of ['table','pdf','gallery','timeline','mesh','sql','diff','error','trace','source','json','index.source','index.search','edit','query']){
      const start=performance.now();
      try{
        await show(k,rank++);
        if(k==='edit'||k==='query'){
          if(k==='edit'){
            await summary('Дополнительно');await summary('Версии и правка');
            const source=q('.lab-editor textarea[aria-label="Исходный код"]');
            await source.fill('a = 40\nb = 3\nprint(a + b)');
            await click('.lab-editor button[aria-label="Проверить"]');
            const payload=JSON.parse(await q('.lab-editor textarea[readonly]').inputValue());
            assert.deepEqual(payload.edit.changes,[{start:2,end:2,text:'b = 3'}]);
            assert.equal(payload.edit.action,'apply');assert(await q('.lab-editor .lab-add').count());
            await writeFile(join(out,'edit-request.json'),JSON.stringify(payload));
            assert(await source.evaluate(x=>x.clientWidth>.93*x.parentElement.clientWidth));
          }else{
            const text=await q('body').innerText();
            assert(text.includes('SELECT i')&&!text.includes('"columns"')&&text.includes('План DuckDB'));
          }
        }
        await idle();
        if(k.startsWith('index.'))assert(!(await q('body').innerText()).includes('"generation"'));
        const name=k==='query'?'sql':k.startsWith('index.')?'trace':k,sel=k==='edit'?'.lab-editor':'.native-lab[data-kind="'+name+'"]';
        const visible=await q(sel).isVisible();
        if(!visible)throw Error('Не показан '+name+' · '+(await q('body').innerText()).slice(0,146));
        await snap(k);
        if(k==='table'){
          assert.equal(await q('.lab-grid tbody tr').count(),12);
          await q('.lab-slider').evaluate(el=>{el.value=el.max;el.dispatchEvent(new Event('change'))});
          await ui.waitForFunction(()=>document.querySelector('.lab-grid')?.textContent?.includes('1999998'));
          await snap('table-last');
          const col='.lab-grid th:nth-child(2) button';
          await click(col);await idle();await click(col);await idle();
          assert.equal(await q('.lab-grid tbody tr').first().locator('td').last().innerText(),'1999998');
          assert.equal(await q('.lab-grid tbody tr').count(),12);
          await snap('table-sorted');
          await summary('План DuckDB');await idle();
          assert.match(await q('.lab-table-wrap').innerText(),/Projection QF1 by position/,'The original plan was discarded on page change');
          await summary('Источники');await idle();
          assert.match(await q('.lab-table-wrap').innerText(),/bill-for-late-open\.xlsx/,'The original source was discarded on sort');
          await snap('table-sorted-plan');
        }
        if(k==='pdf'||k==='gallery'){
          assert(await q('.lab-picture img').evaluate(im=>im.complete&&im.naturalWidth>0));
          if(k==='pdf')assert.equal(await q('.lab-mark').count(),1);
          await click('.lab-picture');assert(await q('.lab-picture.lab-full').count());
          const go='.native-lab[data-kind="'+k+'"] [aria-label="'+(k==='pdf'?'Назад':'Вперёд')+'"]';
          assert.equal(await q(go).count(),1);assert(await q(go).isVisible());assert(await q(go).isEnabled());
          await click(go);await idle();
          assert.match(await q('.lab-count').first().innerText(),k==='pdf'?/1 из 2/:/2 из 2/);
          await snap(k+'-next');
        }
        if(k.startsWith('index.')){
          await click('.lab-open-location');await idle();
          if(k==='index.source'){
            assert.match(await q('.lab-current').innerText(),/B2\*C2/);
          }else{
            assert.equal(await q('.lab-mark').count(),1);
            assert.match(await q('.lab-count').innerText(),/2 из 2/);
            await click('.lab-open-location');await idle();
            await q('.lab-open-location').nth(1).evaluate(e=>e.click());await idle();
            assert.match(await q('.lab-current').innerText(),/QF1/);
          }
          await snap(k+'-focus')
        }
        if(k==='mesh'){
          const canvas=q('canvas').last();const raw=()=>canvas.evaluate(el=>el.toDataURL());
          const a=await raw();await canvas.evaluate(el=>el.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowDown'})));await idle();
          assert.notEqual(await raw(),a);await snap('mesh-spin')
        }
        if(k==='timeline'){
          await click('.lab-track[data-phase="error"]');
          assert.match(await q('.lab-selected').innerText(),/Нет ключа/);await snap('event')
        }
        if(k==='sql'){await summary('План DuckDB');await idle();assert.match(await q('body').innerText(),/SEQ SCAN/);await snap('plan')}
        if(k==='error')assert.match(await q('.lab-error .lab-remove').innerText(),/qty/);
        if(k==='trace')assert.match(await q('.lab-sources').innerText(),/C12/);
        if(k==='diff'){assert(await q('.lab-add').count());assert(await q('.lab-remove').count())}
        if(k==='json'){
          await summary('Результат');await idle();
          assert.equal(await q('.lab-tree b').count(),0);
          await click('.lab-tree button');await idle();assert.match(await q('.lab-tree').first().innerText(),/44 ·/);
        }
        if(k==='query'){
          await summary('Дополнительно');await summary('Время и расход');await idle();
          assert(await q('.lab-metrics').isVisible());await snap('metrics')
        }
        const row=await ui.evaluate(()=>({h:document.body.offsetHeight,excess:document.documentElement.scrollWidth-window.innerWidth,elements:document.querySelectorAll('*').length}));
        assert(row.excess<=1,'Горизонтальное переполнение '+row.excess);
        assert(row.elements<1450,'Избыточные узлы '+row.elements);
        report.results.push({k,width,theme,...row,elapsed_ms:Math.round(performance.now()-start)});
      }catch(e){report.errors.push([k,width,String(e).slice(0,300)]);await snap('failed-'+k).catch(()=>{})}
    }
    const calls=await page.evaluate(()=>window.calls);
    assert(calls.filter(r=>r[1]==='subscription').length<=1);
    assert.equal(calls.filter(r=>r[0]==='native_view_archive').length,7);
    report.requests.push(...calls);
    await page.close();
  }
}finally{
  await br.close();
  await writeFile(join(out,'results.json'),JSON.stringify(report,null,2));
  console.log({scenes:report.results.length,errors:report.errors.length,first:report.errors.slice(0,3)});
}
assert.equal(report.errors.length,0);
assert(report.requests.every(v=>v[2]),JSON.stringify(report.requests));
