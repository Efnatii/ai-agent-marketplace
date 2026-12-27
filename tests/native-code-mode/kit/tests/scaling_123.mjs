// Exercise the same document and RPC notifications as lab_views. Width + DPR emulate
// page zoom. This does not claim that the host OS or a user's zoom setting changed.
import assert from 'node:assert/strict';
import {join} from 'node:path';
import {writeFile} from 'node:fs/promises';
export async function checkScale({page,theme,q,ui,report,fixturesByKind,show,click,summary,mode,idle,out}){
  let rank=1000;
  const cases=['table','pdf','gallery','timeline','mesh','sql','diff','error','trace','source','json','index.source','index.search','edit','query'];
  const cdp=await page.context().newCDPSession(page);
  const before=mode==='scale-before';
  const sample=mode==='scale-sample-source';
  const dims=async(base,z)=>{
    const width=Math.floor(base*100/z);
    await cdp.send('Emulation.setDeviceMetricsOverride',{mobile:false,width,height:Math.max(680,Math.ceil(94000/z)),deviceScaleFactor:z/100});
    await page.evaluate(width=>document.querySelector('iframe').width=width,width);
    // A same-task resize can expose the new innerWidth before the renderer's
    // reflow and the frame's size notification have both completed.
    try{
      await ui.waitForFunction(([w,d])=>Math.abs(document.body.getBoundingClientRect().width-w)<=1&&Math.abs(devicePixelRatio-d)<.001,[width,z/100]);
    }catch(error){
      const host=await page.evaluate(()=>({scrollY,innerWidth,innerHeight,dpr:devicePixelRatio,
        frame:document.querySelector('iframe').getBoundingClientRect().toJSON(),reports:window.sizes.slice(-3)}));
      const child=await ui.evaluate(()=>({innerWidth,innerHeight,hidden:document.hidden,focus:document.hasFocus(),
        cw:document.documentElement.clientWidth,dpr:devicePixelRatio,inline:document.body.style.inlineSize,
        box:document.body.getBoundingClientRect().toJSON()}));
      report.errors.push(['resize-timeout',{theme,base,z,width,host,child}]);throw error;
    }
    await idle();
    return width;
  };
  const snap=async name=>{
    // Locator screenshots sometimes restore the original viewport and DPR.
    // Capture the compositor directly and verify that no settings changed.
    const shape=()=>ui.evaluate(()=>[innerWidth,innerHeight,devicePixelRatio]);
    const [width,height,dpr]=await shape();
    const {data}=await cdp.send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,
      clip:{x:0,y:0,width,height,scale:1}});
    const png=Buffer.from(data,'base64');
    assert(Math.abs(png.readUInt32BE(16)-Math.round(width*dpr))<=2,'capture scale');
    await writeFile(join(out,name+'.png'),png);
    assert.deepEqual(await shape(),[width,height,dpr]);
  };
  const key=(selector,key)=>q(selector).first().press(key);
  const geometry=()=>ui.evaluate(()=>{
    const el=document.documentElement;
    const inside=(e,s)=>e.closest(s)!=null;
    const inputs=[...document.querySelectorAll('.native-lab :is(button,summary,select,textarea,input,[role=button],[tabindex]),.output-disclosure')];
    const violations=[],clipped=[];
    const trimmed=v=>String(v).slice(0,80);
    let checked=0;
    for(const e of inputs){
      if(!e.checkVisibility()||e.closest('[hidden]'))continue;
      const r=e.getBoundingClientRect(),desc=trimmed(e.getAttribute('aria-label')||e.className||e.tagName);
      if(r.width<=0||r.height<=0)continue;
      checked++;
      if((r.right>innerWidth+1||r.left< -1)&&!inside(e,'.lab-grid'))violations.push(desc);
      if(r.width<12||r.height<12)clipped.push(desc+' '+r.width+'×'+r.height);
      if(e.tagName==='BUTTON'&&!e.disabled&&!inside(e,'.lab-grid')){
        const under=document.elementFromPoint((r.left+r.right)/2,(r.top+r.bottom)/2);
        if(!under||!e.contains(under))clipped.push(desc+' covered');
      }
    }
    const main=document.querySelector('main');
    const active=document.querySelector('.batch-tab[aria-selected=true]');
    const r=active?.getBoundingClientRect();
    const table=document.querySelector('.lab-grid');
    const picture=document.querySelector('.lab-picture img');
    return {width:innerWidth,dpr:devicePixelRatio,over:el.scrollWidth-innerWidth,
      body:document.body.offsetHeight,viewport:innerHeight,clip:Math.ceil((main??document.body).getBoundingClientRect().bottom)-innerHeight,
      selected:r?Math.min(innerWidth,r.right)-Math.max(0,r.left):null,checked,violations,clipped,
      horizontalTable:table?table.scrollWidth>table.clientWidth:null,
      media:picture?Math.round(picture.getBoundingClientRect().width):null};
  });
  if(mode==='scale-transitions'){
    // Reproduce the live query view at 100 → 125%, plus rapid changes while editing.
    // Every step updates the host and the iframe. There is no forced resize in the guest.
    const send=async(base,z)=>{
      const width=Math.floor(base*100/z);
      await cdp.send('Emulation.setDeviceMetricsOverride',{mobile:false,width,height:Math.max(680,Math.ceil(94000/z)),deviceScaleFactor:z/100});
      await page.evaluate(w=>document.querySelector('iframe').width=w,width);
    };
    await ui.evaluate(()=>{
      window.changes=[];
      window.addEventListener('resize',()=>window.changes.push([innerWidth,innerHeight,document.body.style.inlineSize,performance.now()]));
    });
    for(const base of [736,384]){
      for(const k of ['query','edit']){
        await dims(base,100);await show(k,rank++);await summary('Дополнительно');
        let field;
        if(k==='query')await summary('Время и расход');
        else{
          await summary('Версии и правка');
          field=q('.lab-editor textarea[aria-label="Исходный код"]');
          await field.fill('print("Проверка фокуса и ширины")');
        }
        await idle();
        for(let i=0;i<3;i++){
          for(const z of [125,100,125,200,80,100]){
            const started=performance.now();
            if(i===2)for(const scale of [150,80,175,100])await send(base,scale);
            const width=await dims(base,z);
            const row=await geometry();
            await idle();
            const next=await geometry();
            const focus=!field||await field.evaluate(e=>e===document.activeElement&&e.value==='print("Проверка фокуса и ширины")');
            const ok=focus && row.over<=1 && next.over<=1 && row.clip<=1 && next.clip<=1 &&
              row.body===next.body && row.viewport===next.viewport && row.width===width && Math.abs(row.dpr-z/100)<.001;
            report.results.push({theme,base,k,z,burst:i===2,focus,ok,height:next.body,width:row.width,ms:Math.round(performance.now()-started)});
            if(!ok)report.errors.push([theme,base,k,z,row,next,focus]);
          }
        }
      }
    }
    (report.transitions??=[]).push({theme,events:await ui.evaluate(()=>window.changes.length)});
    await cdp.detach();return;
  }
  const casesToRun=sample?['table','pdf','gallery','timeline','edit','query']:cases;
  for(const base of [736,384]){
    for(const z of (sample?[100,200]:[80,100,125,150,175,200])){
      const width=await dims(base,z);
      for(const k of casesToRun){
        const id=[theme,base,z,k].join('-');
        try{
          await show(k,rank++);
          if(k==='edit'){
            await summary('Дополнительно');await summary('Версии и правка');
            const source=q('.lab-editor textarea[aria-label="Исходный код"]');
            await source.fill('a = 40\nb = 3\nprint(a + b)');
            await key('.lab-editor [aria-label="Проверить"]','Enter');
            const payload=JSON.parse(await q('.lab-editor textarea[readonly]').inputValue());
            assert.deepEqual(payload.edit.changes,[{start:2,end:2,text:'b = 3'}]);
            if(!before){
              assert(await q('.lab-add .hljs-number').count()>=1);
              assert(!(await q('.lab-editor textarea[readonly]').isVisible()));
              await key('.lab-version summary','Enter');
              assert(await q('.lab-version code').isVisible());
              assert.equal(await q('.lab-version code').innerText(),payload.edit.ref);
              await key('.lab-version summary','Enter');
              await summary('Команда Native');assert(await q('.lab-editor textarea[readonly]').isVisible());
              await source.fill('print(42)');assert(!(await q('.lab-editor textarea[readonly]').isVisible()));
              await source.fill('a = 40\nb = 3\nprint(a + b)');
              await key('.lab-editor [aria-label="Проверить"]','Enter');
            }
          }else if(k==='query'){
            await summary('Дополнительно');await summary('Время и расход');
          }else if(k==='timeline'){
            await key('.lab-track[data-phase=error]','Enter');assert.match(await q('.lab-selected').innerText(),/Нет ключа/);
          }else if(k==='json'){
            await summary('Результат');await click('.lab-tree button');
            assert.match(await q('.lab-tree').first().innerText(),/44 ·/);
          }else if(k==='table'){
            if(!before){
              await key('.lab-counter','Enter');await q('.lab-jump').fill('1000001');await key('.lab-jump','Enter');
              assert.match(await q('.lab-table-wrap .lab-alert').innerText(),/номер строки/);
              await q('.lab-jump').fill('1000000');await key('.lab-jump','Enter');
            }else await key('.lab-slider','End');
            await ui.waitForFunction(()=>document.querySelector('.lab-grid')?.textContent?.includes('1999998'));
            assert.equal(await q('.lab-grid tbody tr').count(),12);
            if(!before){
              assert(!(await q('.lab-jump').isVisible()));
              assert.match((await q('.lab-counter').innerText()).replace(/\s/g,''),/999989–1000000/);
            }
          }else if(k==='mesh'){
            const content=()=>q('canvas').last().evaluate(x=>x.toDataURL());
            const orig=await content();await key('canvas','ArrowLeft');await idle();assert.notEqual(orig,await content());
          }else if(k==='pdf'||k==='gallery'){
            await q('.lab-picture img').evaluate(el=>el.decode());
            const old=await geometry();
            await key('.lab-picture','Enter');await idle();
            const updated=await geometry();
            assert.equal(await q('.lab-full').count(),1);
            if(!before){
              assert(updated.media>old.media+1||updated.body>old.body+1,'Image did not grow '+old.media+'→'+updated.media);
              const arrows=await q('.native-lab .lab-arrow:visible').evaluateAll(all=>all.map(el=>el.getBoundingClientRect().top));
              assert.equal(arrows.length,2);
              assert.equal(arrows[0],arrows[1],'Navigation must stay on a single row');
              if(await q('.lab-magnified').count()){
                const paper=q('.lab-picture img'),x=await paper.evaluate(el=>el.getBoundingClientRect().left);
                await key('.lab-picture','Shift+ArrowRight');
                assert(await paper.evaluate(el=>el.getBoundingClientRect().left)<x);
              }
            }
            await key('.lab-picture',k==='pdf'?'ArrowLeft':'ArrowRight');await idle();
            assert.match(await q('.lab-count').first().innerText(),k==='pdf'?/1 из 2/:/2 из 2/);
            if(!before){await key('.lab-picture','Escape');assert.equal(await q('.lab-full').count(),0)}
          }else if(k.startsWith('index.')){
            await key('.lab-open-location','Enter');await idle();
            assert(await q('.lab-focus').first().isVisible());
          }
          await idle();
          const row=await geometry();
          await idle();
          const again=await geometry();
          const stats=await page.evaluate(()=>({sizes:window.sizes.slice(-6)}));
          const failures=[];
          if(row.width!==width||Math.abs(row.dpr-z/100)>.001)failures.push('metrics');
          if(row.over>1||row.violations.length)failures.push('overflow');
          if(row.clipped.length||row.clip>1)failures.push('clip');
          if(row.selected!=null&&row.selected<24)failures.push('tab');
          if(row.viewport!==again.viewport||row.body!==again.body)failures.push('jitter');
          if(!before&&k!=='edit'&&!(await q('.lab-caption').count()))failures.push('caption');
          if(failures.length)report.errors.push([id,failures.join(','),row]);
          report.results.push({id,k,theme,base,z,...row,stable:row.body===again.body&&row.viewport===again.viewport,...stats});
          if(mode==='scale-atlas'){
            const privateText=await ui.evaluate(()=>/(?:[a-z]:[\\/]users|[\\/]home[\\/]|github_pat_|api[_-]?key|Bearer\s|sk-(?:or|proj)-)/i.test(document.body.innerText));
            if(privateText)(report.privateFrames??=[]).push(id);
            await snap(id);
          }else if((failures.length&&report.errors.length<=4)||([80,200].includes(z)&&['table','timeline','edit','gallery','query','index.search'].includes(k)&&base===(z===80?736:384)))await snap(id);
        }catch(err){
          report.errors.push([id,String(err).slice(0,210)]);
          if(report.errors.length<=4)await snap('failed-'+id).catch(()=>{});
        }
      }
    }
    // Resize a live, expanded instance both ways. Keep the user's text and focus.
    await show('edit',rank++);
    await summary('Дополнительно');await summary('Версии и правка');
    const source=q('.lab-editor textarea[aria-label="Исходный код"]');
    const input='engine_code = "'+'А'.repeat(255)+'"\nprint(engine_code)';
    await source.fill(input);await idle();
    const frames=[];
    for(const z of [100,200,80,175,100]){
      await dims(base,z);await idle();
      const g=await geometry();
      assert.equal(await source.inputValue(),input);
      assert(await source.evaluate(el=>el===document.activeElement));
      frames.push({z,width:g.width,dpr:g.dpr,over:g.over,height:g.body,clip:g.clip});
    }
    (report.resize??=[]).push({theme,base,frames});
    if(frames.some(g=>g.over>1||g.clip>1)||frames.at(-1).height!==frames[0].height)report.errors.push([theme,base,'resize',frames]);
  }
  await cdp.detach();
}
