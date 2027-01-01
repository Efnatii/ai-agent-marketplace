// Render the shipped MCP pages. All data and clipboard permissions are synthetic.
import {strict as assert} from 'node:assert';
import {writeFileSync,mkdirSync,readFileSync,realpathSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {base,home,connection,template,load,engine} from './rules-fixtures.mjs';
const {nativeViewPage} = await load('raw-view');
const [modulePath,executablePath] = process.argv.slice(2);
const {chromium} = createRequire(import.meta.url)(modulePath || 'playwright');
const out=join(base,'build','recheck61','rules61-ui');
mkdirSync(out,{recursive:true});
assert.equal(realpathSync(out),out);
const raw=await nativeViewPage('raw','javascript',{compiled:true});
const panel=await nativeViewPage('settings');
const digest=text=>createHash('sha256').update(text).digest('hex');
const browser=await chromium.launch({executablePath:executablePath||undefined,headless:true,chromiumSandbox:true,
  args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
const report={engine,raw:digest(raw),panel:digest(panel),chromium:browser.version(),errors:[],scenes:[]};
async function mount(html,width,theme) {
  const page=await browser.newPage({viewport:{width:width+32,height:980},colorScheme:theme,locale:'ru-RU'});
  page.setDefaultTimeout(4000);
  page.on('pageerror',err=>report.errors.push(err.message));
  await page.route('**/*',r=>r.abort());
  await page.setContent('<style>body{margin:16px;background:'+(theme==='dark'?'#202020':'#fff')+'}iframe{display:block;border:0}</style>');
  await page.evaluate(({html,width,theme})=>{
    const f=document.createElement('iframe');
    f.width=width;
    f.height=480;
    window.sizes=[];
    const send=data=>f.contentWindow.postMessage({jsonrpc:'2.0',...data},'*');
    window.show=({input,result})=>{
      send({method:'ui/notifications/tool-input',params:{arguments:input}});
      send({method:'ui/notifications/tool-result',params:result});
    };
    window.addEventListener('message',({data,source})=>{
      if(source!==f.contentWindow)return;
      if(data.method==='ui/initialize')send({id:data.id,result:{hostContext:{theme},hostCapabilities:{}}});
      if(data.method==='ui/notifications/initialized')window.ready=true;
      if(data.method==='ui/notifications/size-changed'){
        f.height=data.params.height;
        window.sizes.push(data.params.height);
      }
    });
    f.srcdoc=html;
    document.body.appendChild(f);
  },{html,width,theme});
  await page.waitForFunction(()=>window.ready,null,{timeout:5000});
  const guest=page.frames()[1];
  async function snapshot(id,limit=800) {
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(done)))));
    const frame=await guest.evaluate(async()=>{
      const states=[];
      for(let i=0;i<8;i++){
        await new Promise(requestAnimationFrame);
        states.push(Math.ceil(document.body.getBoundingClientRect().height));
      }
      return {delta:Math.max(...states)-Math.min(...states),height:states.at(-1),overflow:document.documentElement.scrollWidth-document.documentElement.clientWidth};
    });
    assert.equal(frame.delta,0,id+' unstable');
    assert.equal(frame.overflow,0,id+' overflow');
    const filename=id+'-'+width+'.png';
    const png=await page.screenshot({clip:{x:0,y:0,width:width+32,height:Math.min(limit,frame.height+32)},path:join(out,filename)});
    report.scenes.push({id,width,theme,...frame,filename,sha256:digest(png)});
  }
  return {page,guest,snapshot,show:data=>page.evaluate(data=>window.show(data),data)};
}
try {
  for(const [width,theme] of [[736,'dark'],[344,'light']]){
    const f=home();
    try {
      const conn=connection(f.dir);
      const {page,guest,show,snapshot}=await mount(raw,width,theme);
      try {
        const first=conn.call();
        await show(first);
        const note=guest.locator('#native-rules-note');
        await note.waitFor({state:'visible'});
        await guest.locator('main').getByText('42',{exact:true}).first().waitFor();
        await snapshot('first');
        await note.locator('summary').press('Enter');
        assert(await note.locator('p').isVisible());
        assert.match(await note.innerText(),/\$native-settings/);
        await snapshot('notice');
        await show(conn.call({output:'43'}));
        await guest.locator('main').getByText('43',{exact:true}).first().waitFor();
        await note.waitFor({state:'hidden'});
        await snapshot('next');
      } finally {await page.close();}
      const m=await mount(panel,width,theme);
      try {
        const rules=m.guest.locator('#native-agents');
        await m.show({input:{},result:conn.panel()});
        await rules.waitFor({state:'visible'});
        const summary=rules.locator('summary');
        assert.match(await summary.innerText(),/Добавить/);
        assert.equal(await m.guest.locator('#native-status').innerText(),'');
        assert(await m.guest.locator('#native-chat-context').isVisible());
        await m.snapshot('settings',420);
        await summary.press('Enter');
        assert.equal(await m.guest.locator('#native-agents-block').textContent(),template);
        await m.snapshot('preview');
        await m.guest.evaluate(()=>Object.defineProperty(navigator,'clipboard',{value:{writeText:async()=>{throw Error('disabled')}}}));
        await m.guest.locator('#native-agents-copy').press('Enter');
        await m.guest.locator('#native-agents-copy-status').getByText(/выделен/).waitFor();
        assert.equal(await m.guest.evaluate(()=>String(window.getSelection())),template);
        await m.guest.evaluate(()=>Object.defineProperty(navigator.clipboard,'writeText',{value:async s=>window.mockCopy=s}));
        await m.guest.locator('#native-agents-copy').press('Enter');
        assert.equal(await m.guest.evaluate(()=>window.mockCopy),template);
        await summary.press('Enter');
        const userFile=join(f.dir,'AGENTS.md');
        const sentinel='SYNTHETIC_TEXT_NOT_FOR_HTML';
        writeFileSync(userFile,sentinel+'\n'+template);
        await m.show({input:{},result:conn.panel()});
        await m.guest.waitForFunction(()=>document.querySelector('#native-agents summary').textContent.includes('актуальны'));
        assert(!(await m.guest.locator('body').textContent()).includes(sentinel));
        assert.equal(readFileSync(userFile,'utf8'),sentinel+'\n'+template);
        await m.snapshot('current',410);
        writeFileSync(userFile,template.replace('Маршрут','Правка'));
        await m.show({input:{},result:conn.panel()});
        await m.guest.waitForFunction(()=>document.querySelector('#native-agents summary').textContent.includes('Сверить'));
        assert.equal(readFileSync(userFile,'utf8'),template.replace('Маршрут','Правка'));
        await m.snapshot('review',410);
      } finally {await m.page.close();}
    } finally {f.close();}
  }
  assert.deepEqual(report.errors,[]);
  console.log(JSON.stringify({scenes:report.scenes.length,errors:report.errors,chromium:report.chromium}));
} catch(error) {
  console.error(JSON.stringify({errors:report.errors.slice(-3),last:report.scenes.at(-1)}));
  throw error;
} finally {
  await browser.close();
  writeFileSync(join(out,'report.json'),JSON.stringify(report,null,2)+'\n');
}
