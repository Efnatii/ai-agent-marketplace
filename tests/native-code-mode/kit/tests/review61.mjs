// Offline player. Only the plugin's resources/read response is used as an iframe.
// Recordings come from the dedicated profile in cards61.py. No live host APIs.
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import assert from 'node:assert/strict';

const [work,modulePath,exe,version]=process.argv.slice(2);
const digest=s=>createHash('sha256').update(s).digest('hex');
const dir=join(work,'review61');
const html=await readFile(join(dir,'page.html'),'utf8');
const events=JSON.parse(await readFile(join(dir,'events.json'),'utf8'));
const labels={single:'Обычный вывод',empty:'Без вывода',good:'Параллельный пакет',show:'Ошибка кода',
    media:'Изображение',tail:'Дочитать результат','kept-31':'История вызовов',restore:'Запуск недоступен'};
const recordings=Object.fromEntries(Object.keys(labels).map(k=>[k,events[k]]));
function sanitize(value){
    if(Array.isArray(value))return value.map(sanitize);
    if(value && typeof value==='object')return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,sanitize(v)]));
    if(typeof value==='string')return value
        .replace(/[A-Za-z]:[\\/]Users[\\/][^\\/\s]+(?:[\\/]Documents[\\/]Codex[\\/]Native-Code-Mode[\\/]work[\\/]release61)?/gi,'C:/demo')
        .replace(/\b[a-f0-9]{48}\b/g,s=>digest('offline'+s).slice(0,48));
    return value;
}
function host(){
    const {labels,records,resource}=JSON.parse(document.getElementById('events').textContent);
    const main=document.querySelector('main'),nav=document.querySelector('nav');
    const title=document.querySelector('h1');
    window.log=[];
    window.frameSizes=[];
    let frame,item;
    const send=data=>frame.contentWindow.postMessage({jsonrpc:'2.0',...data},'*');
    const render=key=>{
        if(!Object.hasOwn(records,key))return;
        item=records[key];
        window.currentKey=key;
        for(const el of nav.children)el.setAttribute('aria-current',String(el.dataset.key===key));
        title.textContent=labels[key];
        window.renderStart=performance.now();
        window.frameSizes=[];
        if(frame)frame.remove();
        frame=document.createElement('iframe');
        frame.title='Native';
        frame.setAttribute('sandbox','allow-scripts');
        frame.srcdoc=resource;
        main.appendChild(frame);
    };
    window.addEventListener('message',({data,source})=>{
        if(source!==frame?.contentWindow||data?.jsonrpc!=='2.0')return;
        if(data.method==='ui/initialize')send({id:data.id,result:{hostContext:{theme:'dark'},hostCapabilities:{}}});
        if(data.method==='ui/notifications/initialized'){
            send({method:'ui/notifications/tool-input',params:{arguments:item.input}});
            send({method:'ui/notifications/tool-result',params:item.result});
        }
        if(data.method==='ui/notifications/size-changed'){
            const h=data.params.height;
            if(Number.isFinite(h)&&h>=0&&h<=100000){
                frame.height=String(Math.ceil(h));
                window.frameSizes.push([Math.round(performance.now()-window.renderStart),h]);
            }
        }
        if(data.method==='tools/call'){
            const {name,arguments:args}=data.params;
            const b=item.result._meta['native-execution/latest-batch'];
            const r=name==='native_view_wave'&&b?.tabKey&&args?.key===b.tabKey&&Object.hasOwn(item.stored||{},args.part)?item.stored[args.part]:null;
            window.log.push([window.currentKey,name,Boolean(r)]);
            if(r)send({id:data.id,result:r});
            else send({id:data.id,error:{code:-32601,message:'В автономном просмотре доступны сохранённые данные этой проверки.'}});
        }
    });
    for(const [key,label] of Object.entries(labels)){
        const e=document.createElement('button');
        e.textContent=label;e.dataset.key=key;
        e.onclick=()=>{location.hash=key};
        nav.appendChild(e);
    }
    window.addEventListener('hashchange',()=>render(location.hash.slice(1)));
    render(Object.hasOwn(labels,location.hash.slice(1))?location.hash.slice(1):'good');
}
const packet=JSON.stringify({labels,records:sanitize(recordings),resource:html}).replace(/</g,'\\u003c');
assert(!/Users[\\/]+(?!demo)/i.test(JSON.stringify(sanitize(recordings))));
const page='<!DOCTYPE html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+
'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data: blob:; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; frame-src \'self\' about:; font-src data:">'+
'<title>Native '+version+' · Проверка карточек</title><style>'+
'body{margin:0;background:#1f1f1f;color:#ebebed;font:14px/1.55 "Segoe UI",sans-serif;display:grid;grid-template-columns:214px minmax(0,1fr);min-height:100vh}'+
'aside{background:#191919;padding:28px 12px;box-sizing:border-box}header{padding:0 10px 28px;font-weight:600}header span{background:#262432;color:#b6a8f6;border-radius:5px;padding:2px 6px;margin-right:8px}'+
'nav{display:grid;gap:3px}button{border:0;background:none;color:#bdbdbf;font:inherit;cursor:pointer;padding:7px 11px;text-align:left;border-radius:7px}'+
'button[aria-current=true]{background:#343436;color:white}button:hover{background:#303032}main{padding:27px clamp(16px,4vw,64px);max-width:960px;min-width:0}h1{font-size:18px;margin:0 0 26px;font-weight:600}'+
'iframe{border:0;display:block;width:100%;min-height:100px}footer{margin:28px 10px 0;color:#98989e;font-size:12px}'+
'@media(max-width:670px){body{display:block}aside{padding:14px}header{padding-bottom:10px}nav{display:flex;overflow:auto;white-space:nowrap}footer{display:none}}'+
'</style><aside><header><span>&lt;/&gt;</span>Native '+version+'</header><nav></nav><footer>Записанные вызовы MCP<br>Автономный просмотр</footer></aside><main><h1></h1></main>'+
'<script type="application/json" id="events">'+packet+'</script><script>('+host.toString()+')()</script></html>';
const target=resolve(dir,'Native-Cards-'+version+'.html');
await writeFile(target,page);
const report={resource:digest(html),review:digest(page),scenes:{},errors:[]};
const {chromium}=createRequire(import.meta.url)(modulePath);
const browser=await chromium.launch({executablePath:exe,headless:true,chromiumSandbox:true,
    args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
try{
    const {pathToFileURL}=await import('node:url');
    const p=await browser.newPage({viewport:{width:1130,height:800},colorScheme:'dark',locale:'ru'});
    p.on('pageerror',e=>report.errors.push(e.message.slice(0,150)));
    p.on('console',m=>{if(m.type()==='error'&&report.errors.length<5)report.errors.push(m.text().slice(0,140))});
    await p.route('**/*',r=>r.request().url().startsWith('file:')?r.continue():r.abort());
    await p.goto(pathToFileURL(target).href+'#single');
    const visible=async(frame)=>frame.evaluate(()=>({
        texts:[...document.querySelectorAll('.batch-tab')].map(el=>el.innerText.trim().slice(0,75)),
        captions:[...document.querySelectorAll('figcaption')].map(el=>el.textContent.slice(0,75)),
        body:document.body.innerText.slice(0,260),images:[...document.images].filter(i=>i.naturalWidth).length
    }));
    for(const k of Object.keys(labels)){
        if(k!=='single')await p.evaluate(k=>{location.hash=k},k);
        await p.waitForFunction(k=>window.currentKey===k&&window.frameSizes.length>0,k,{timeout:4000});
        const frame=p.frames().find(f=>f.parentFrame());
        await frame.waitForFunction(()=>document.body.innerText.trim().length>0,null,{timeout:5000});
        await p.waitForTimeout(240);
        const state=await visible(frame);
        console.log(k,state.texts.length,state.images,state.body.replace(/\s+/g,' ').slice(0,115));
        const sizes=await p.evaluate(()=>window.frameSizes);
        const b=events[k].result._meta['native-execution/latest-batch'];
        assert.equal(await p.locator('iframe').count(),1);
        assert.equal(state.texts.length,b.titles.length,k+' tab count');
        report.scenes[k]={event:events[k].call,cell:events[k].parent,service_ms:events[k].ms,
            height_messages:sizes,tab_count:b.titles.length,frame_count:1,images:state.images};
        assert(state.texts.some(t=>t.includes(b.titles[b.current].slice(0,9))),k+' active title');
        const proofs={single:'42',empty:'factor',good:'total',show:'К-61',tail:'42','kept-31':'32'};
        if(proofs[k])assert((await frame.locator('body').innerText()).includes(proofs[k]),k+' body');
        if(k==='media')assert(state.images>0);
        await p.screenshot({path:join(dir,k+'.png')});
        if(k==='good'||k==='kept-31'){
            const n=k==='good'?b.titles.indexOf('Отклонить пустую строку'):0;
            assert(n>=0);
            await frame.locator('.batch-tab').nth(n).evaluate(e=>e.click());
            const expected=k==='good'?'В строке 6 нет количества':'Проверить запись ';
            await frame.waitForFunction(s=>document.body.innerText.includes(s),expected,{timeout:3500});
            await p.waitForTimeout(180);
            const switched=await visible(frame);
            console.log('selected',k,switched.body.replace(/\s+/g,' ').slice(-116));
            if(k==='kept-31'){
                assert((await p.evaluate(()=>window.log)).some(([scene,,found])=>scene==='kept-31'&&found));
                assert((await frame.locator('body').innerText()).includes('nodeRepl.write'));
            }
            report.scenes[k].selected=b.titles[n];
            await p.screenshot({path:join(dir,k+'-selected.png')});
        }
    }
    assert.deepEqual(report.errors,[]);
    await writeFile(join(dir,'visual-61.json'),JSON.stringify(report,null,2)+'\n');
    console.log('verified',Object.keys(report.scenes).length,report.review);
} catch(e){console.error(report.errors.slice(0,4));throw e}finally{await browser.close()}
