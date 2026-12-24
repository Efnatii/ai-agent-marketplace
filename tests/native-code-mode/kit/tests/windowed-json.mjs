// Offline, only the packaged HTML is loaded. No interaction with a desktop.
import assert from 'node:assert/strict';
import {readFile,readdir,mkdir,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
const [playwright,chrome,directory]=process.argv.slice(2);
const root=path.resolve(process.env.NATIVE_TEST_PLUGIN || path.join(import.meta.dirname,'../plugins/native-code-mode'));
const [engine]=await readdir(path.join(root,'native-releases'));
const {nativeViewPage,codeBlock}=await import(pathToFileURL(path.join(root,'native-releases',engine,'native-raw-view.mjs')));
const hash=b=>createHash('sha256').update(b).digest('hex');
const html=await nativeViewPage('raw','javascript',{compiled:true});
const dir=path.resolve(directory);
await mkdir(dir,{recursive:true});
const {chromium}=createRequire(import.meta.url)(playwright || 'playwright-core');
const br=await chromium.launch({executablePath:chrome||undefined,headless:true,chromiumSandbox:true,
  args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
const report={engine,html:hash(html),browser:br.version(),cases:[],errors:[],requests:0};
const code='print(json.dumps(rows, ensure_ascii=False))';
try {
  for (const width of [360,736,1060]) {
    const page=await br.newPage({viewport:{width,height:710},deviceScaleFactor:1,offline:true,locale:'ru-RU'});
    page.on('pageerror',e=>report.errors.push(String(e).slice(0,100)));
    await page.route('**/*',r=>{report.requests++;return r.abort()});
    await page.setContent('<style>body{margin:0;background:#202020}iframe{border:0;display:block}</style>');
    await page.evaluate(async ({width,html})=>{
      const frame=document.createElement('iframe');
      frame.width=width;
      frame.height=300;
      const init=Promise.withResolvers();
      const send=packet=>frame.contentWindow.postMessage({jsonrpc:'2.0',...packet},'*');
      const events=[];
      window.addEventListener('message',({source,data})=>{
        if (source!==frame.contentWindow) return;
        if (data.method==='ui/initialize') send({id:data.id,result:{hostContext:{theme:'dark'},hostCapabilities:{}}});
        if (data.method==='ui/notifications/initialized') init.resolve();
        if (data.method==='ui/notifications/size-changed') {
          frame.height=data.params.height;
          events.push(data.params.height);
        }
      });
      frame.srcdoc=html;
      document.body.append(frame);
      await init.promise;
      const doc=frame.contentDocument;
      const raf=()=>new Promise(requestAnimationFrame);
      window.exercise=async ({input,result,position,original})=>{
        if (input) {
          send({method:'ui/notifications/tool-input',params:{arguments:input}});
          send({method:'ui/notifications/tool-result',params:result});
          for(let i=0;i<12;i++)await raf();
        }
        const panel=[...doc.querySelectorAll('.output-fold-preview')].find(e=>e.querySelector('figcaption')?.textContent.startsWith('Вывод'));
        const button=panel.querySelector('.output-disclosure');
        const paint=async(n=6)=>{for(let i=0;i<n;i++)await raf()};
        if(position==='open'||position==='close') {
          button.click();
          await paint();
        }
        if (typeof position==='number') {
          scrollTo(0,position*(document.documentElement.scrollHeight-innerHeight));
          await paint();
        }
        const root=panel.querySelector('code');
        const top=frame.getBoundingClientRect().top;
        const visible=e=>{
          const b=e.getBoundingClientRect();
          return b.bottom+top>0 && b.top+top<innerHeight && b.width>0 && b.height>0;
        };
        const tokens=[...root.querySelectorAll('[class^=hljs-]')];
        const range=doc.createRange();
        range.selectNodeContents(root);
        const text=range.toString();
        const length=text.length;
        let identical=false;
        try { identical=JSON.stringify(JSON.parse(text))===original; }catch{}
        const sample=events.length;
        await paint(8);
        return {position,length,identical,lines:text.split('\n').length,visible:tokens.filter(visible).length,nodes:root.querySelectorAll('*').length,
          chunks:root.querySelectorAll('native-json-part').length,overflow:doc.documentElement.scrollWidth>innerWidth,
          controls:panel.querySelectorAll('button.output-disclosure:not([hidden])').length,
          height:Number(frame.height),scroll:scrollY,changes:events.length-sample,htmlNodes:root.querySelectorAll('img,script').length};
      };
    },{width,html});
    let rank=Date.now();
    for (const count of [1300,2600]) {
      const text=JSON.stringify(Array.from({length:count},(_,id)=>({id,part:'Ряд 🔬 <img src=x> '+id,qty:id%8,ok:true})));
      const input={title:'Сверить строки ведомости',language:'python',code};
      const result={content:[{type:'text',text:codeBlock(code,'python')},{type:'text',text}],
        _meta:{'native-execution/title':input.title,'native-execution/view-rank':++rank,'native-execution/output':{text,language:'json'}}};
      const record={width,count,chars:text.length,points:[]};
      report.cases.push(record);
      for(const position of ['open',0,.5,1,0,'close','open',1,0,'close']) {
        const step=await page.evaluate(x=>window.exercise(x),{position,original:text,...(!record.points.length&&{input,result})});
        record.points.push(step);
        if (position===.5 && count===2600) {
          const png=await page.screenshot({path:path.join(dir,'middle-'+width+'.png')});
          step.screenshot=hash(png);
        }
        assert(step.controls===1 && !step.htmlNodes && !step.overflow && step.changes===0,JSON.stringify(step));
        if(position==='close')assert.equal(step.chunks,0);
        else {
          assert(step.identical && step.nodes<3500 && step.visible>0 && step.chunks>0,JSON.stringify(step));
          assert.equal(step.lines,count+2);
          assert.equal(step.height,record.points[0].height);
        }
      }
      console.log(width,count,record.points.length,'steps',Math.max(...record.points.map(p=>p.nodes)),'nodes');
    }
    await page.close();
  }
  assert.equal(report.errors.length,0);
  assert.equal(report.requests,0);
  report.passed=true;
} finally {
  await br.close();
  await writeFile(path.join(dir,'windowed.json'),JSON.stringify(report));
}
