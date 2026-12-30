// Build a standalone, no-network MCP Apps replay. Only the view payload is public.
import assert from 'node:assert/strict';
import {readFile, readdir, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const [folder,old,out]=process.argv.slice(2);
const names={diff:'Сравнение',error:'Ошибка',table:'Таблица',sql:'SQL',json:'JSON',gallery:'Галерея',pdf:'PDF',timeline:'Время',mesh:'Геометрия',trace:'Источники'};
const pages={},samples={},digests={};
for(const [version,plugin] of [['1.0.56',join(import.meta.dirname,'../plugins/native-code-mode')],['1.0.55',old]]){
    const [engine,...others]=await readdir(join(plugin,'native-releases'));
    assert(!others.length);
    assert.equal(JSON.parse(await readFile(join(plugin,'plugin.json'),'utf8')).version,version);
    const {nativeViewPage}=await import(pathToFileURL(join(plugin,'native-releases',engine,'native-raw-view.mjs')));
    const page=await nativeViewPage('raw','javascript',{compiled:true});
    const hash=createHash('sha256').update(page).digest('hex');
    pages[version]=Buffer.from(page).toString('base64');
    digests[version]=hash;
}
for(const k of Object.keys(names)){
    const sample=JSON.parse(await readFile(join(folder,'views-0-'+k+'.json'),'utf8'));
    const view=sample.result._meta['native-execution/workbench'].view;
    assert.equal(view.kind,k);
    if(k==='pdf')view.data.path='Схема.pdf';
    if(k==='gallery')for(const picture of view.data.images)picture.path=picture.name;
    assert(!/(?:\b[A-Z]:[\\/]|Users[\\/]|sk-proj-|Bearer |token=)/i.test(JSON.stringify(view)));
    samples[k]=view;
}
const data=JSON.stringify({names,pages,samples,digests}).replaceAll('<','\\u003c');
const doc=`<!doctype html><html lang="ru"><meta charset="utf-8"><title>Native · Карточки 1.0.56</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data: blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-src 'self' about: blob:; connect-src 'none'; base-uri 'none'; form-action 'none'">
<style>
:root{color-scheme:dark;font:14px/1.45 system-ui,sans-serif;color:#f0f0f0;background:#1e1e1e}
body{margin:0 auto;padding:clamp(14px,4vw,48px);max-width:1060px}
header,nav,.actions{display:flex;align-items:center;flex-wrap:wrap;gap:6px}header{justify-content:space-between;padding-bottom:18px}
strong{font-size:17px;font-weight:600}small,footer{font-size:12px;color:#b8b8bc}
button,select{font:inherit;border:none;padding:6px 12px;border-radius:7px;color:#c9c9ce;background:#2b2b2d;cursor:pointer}
button:hover,select:hover{background:#3a3a3f;color:white}button[aria-pressed=true]{background:#403952;color:#e3d7ff}
select{font-size:13px}nav{padding-bottom:15px;border-bottom:1px solid #353538}
iframe{display:block;max-width:100%;margin:32px auto;border:0;background:transparent;overflow:hidden}
footer{padding-top:14px;border-top:1px solid #353538}details{margin-top:12px}summary{cursor:pointer}pre{font:13px/1.6 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;tab-size:4}a{color:#c6b3fe}
@media(max-width:600px){button{font-size:13px;padding:5px 9px}iframe{margin:20px auto}}
</style>
<header><div><strong>Native</strong>　<small>Карточки вызовов</small></div>
<div class="actions"><select id="version" aria-label="Версия"><option>1.0.56</option><option>1.0.55</option></select>
<select id="width" aria-label="Ширина"><option value="736">736 px</option><option value="362">362 px</option><option value="1024">1024 px</option></select></div></header>
<nav aria-label="Вид карточки"></nav><main></main>
<footer><div id="note"></div><details><summary>Данные примера и сборка</summary><pre></pre></details></footer>
<script id="items" type="application/json">${data}</script>
<script>
const q=s=>document.querySelector(s),D=JSON.parse(q('#items').textContent),version=q('#version'),size=q('#width');
let frame,selected='diff',ready=false,rank=0;
const send=msg=>frame.contentWindow.postMessage({jsonrpc:'2.0',...msg},'*');
const show=()=>{
    if(!ready)return;
    const view=D.samples[selected],title=view.title;
    const meta={'native-execution/workbench':{op:'view',view},'native-execution/title':title,'native-execution/view-rank':++rank};
    send({method:'ui/notifications/tool-input',params:{arguments:{op:'view',title,inputs:{kind:selected}}}});
    send({method:'ui/notifications/tool-result',params:{_meta:meta,content:[{type:'text',text:title}]}});
    for(const b of q('nav').children)b.setAttribute('aria-pressed',b.dataset.kind===selected);
    q('pre').textContent='SHA-256  '+D.digests[version.value]+'\\n\\n'+JSON.stringify(view,(k,v)=>k==='uri'?'Встроенное изображение':v,4);
    q('#note').textContent=(['error','diff'].includes(selected)?'В исходнике два пробела. Переключите версию, чтобы сравнить отступы. ':'')+'Здесь работает встроенный виджет Native с записанными данными App Server. Повторные запуски и доступ к файлам отключены.';
};
const init=()=>{
    ready=false;rank=0;
    frame=document.createElement('iframe');
    frame.title='Виджет Native '+version.value;
    frame.sandbox='allow-scripts';
    frame.width=size.value;frame.height=220;
    frame.srcdoc=new TextDecoder().decode(Uint8Array.from(atob(D.pages[version.value]),c=>c.charCodeAt(0)));
    q('main').replaceChildren(frame);
};
window.addEventListener('message',({source,data})=>{
    if(source!==frame.contentWindow||!data)return;
    if(data.method==='ui/initialize')send({id:data.id,result:{hostContext:{theme:'dark'},hostCapabilities:{}}});
    else if(data.method==='ui/notifications/initialized'){ready=true;show()}
    else if(data.method==='ui/notifications/size-changed'){
        const h=Number(data.params?.height);
        if(h>0&&h<5000&&Math.abs(h-Number(frame.height))>=1)frame.height=Math.ceil(h);
    }else if(data.id!=null)send({id:data.id,error:{code:-32601,message:'Доступен только просмотр.'}});
});
for(const [kind,label] of Object.entries(D.names)){
    const b=document.createElement('button');b.type='button';b.textContent=label;b.dataset.kind=kind;
    b.onclick=()=>{if(selected!==kind){selected=kind;show()}};
    q('nav').append(b);
}
version.onchange=init;size.onchange=()=>{frame.width=size.value};
init();
</script></html>`;
await writeFile(out,doc,{flag:'wx'});
console.log(JSON.stringify({bytes:Buffer.byteLength(doc),digests}));
