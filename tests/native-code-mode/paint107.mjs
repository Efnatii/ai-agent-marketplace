// Inspect the browser DOM produced by installed UI data. No guest script edits.
import {createHash} from 'node:crypto'
import {createRequire} from 'node:module'
import {join,resolve} from 'node:path'
import {readFile,mkdir,writeFile} from 'node:fs/promises'
import {pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'
const [pw,exe,root,folder]=process.argv.slice(2)
const {chromium}=createRequire(import.meta.url)(pw)
const sha=b=>createHash('sha256').update(b).digest('hex')
const {codeBlock,nativeViewPage,outputLanguage}=await import(pathToFileURL(join(root,'native-raw-view.mjs')))
const ui=await nativeViewPage('raw','javascript',{compiled:true})
assert.equal(sha(ui),'570ac5fccc1d531e06f79e3117e12cee84954d06375e4029b83032b74e1a3d96')
await mkdir(folder,{recursive:true})
const sampleMixed='{"status":"Valid","signedByGoogle":true,"path":"C:\\\\Local\\\\tool.exe"}\n1.5.28'
const ansi='\x1b[32m.\x1b[0m\x1b[32m.\x1b[0m [100%]\n\x1b[32m\x1b[1m6 passed\x1b[0m, \x1b[33m18 deselected\x1b[0m in 27.66s'
const cases=[
 ['json','json','{"result":42,"name":"Помпа","flags":[true,false,null]}'],
 ['int64','json','{"n":12345678901234567890,"rate":2.80e-05}'],
 ['mixed','text + json',sampleMixed],
 ['jsonl','jsonl','{"a":2}\n{"b":3}'],
 ['path','text',String.raw`C:\Work\Е7\kit-regression\run-pins-acceptance.py`],
 ['unquoted','text',String.raw`& C:/Work/project-name/venv/Scripts/python.exe -X utf8 -u C:\temp\run-pins-acceptance.py`],
 ['ps','powershell',"Get-Process -Id $PID | Select-Object Name,Id"],
 ['js','javascript','const step = (total, n) => total + n;\nconsole.log(step(31, 11));'],
 ['ts','typescript','interface Stamp { rev: number }\nconst stamp: Stamp = {rev: 7}'],
 ['python','python','from pathlib import Path\nprint(Path("общее").name)'],
 ['diff','diff','diff --git a/ref b/ref\n--- a/ref\n+++ b/ref\n@@ -1 +1 @@\n-старая\n+новая'],
 ['toml','toml','[runtime]\nname = "Тест"\ncount = 42\nenabled = true'],
 ['log','text','---TOP LEVEL---\nwork="Двигатель"\nmatlabVersion="25.2 (R2025b)"\nsimulinkVersion={"Name":"Simulink","Version":"25.2"}\nmain='],
 ['ini','ini','[paths]\nmodule=core\nmode=local'],
 ['yaml','yaml','---\nroot:\n  ready: true\n  count: 4\n'],
 ['xml','xml','<?xml version="1.0"?><room><key>Э7</key><id>1</id></room>'],
 ['html','html','<!doctype html><html><body><h2>Акт</h2></body></html>'],
 ['md','markdown','# Протокол\n\n- Значение **готово**\n- Данные загружены'],
 ['csv','csv','code,value\na,12\nb,42'],
 ['tsv','tsv','город\tживёт\nМосква\ttrue'],
 ['sql','sql','SELECT id, name FROM devices WHERE id = 42;'],
 ['bash','bash','#!/usr/bin/env bash\nset -eu\nprintf "done"'],
 ['rust','rust','pub fn double(x: u32) -> u32 { x * 2 }'],
 ['go','go','package main\nfunc main() { println("ok") }'],
 ['git','git-log','* 417eb78 Ввод\n* 816febe Расчёт'],
 ['ansi','text',ansi],
 ['plain','text','Позиция Э7 · нет замечаний\nСекция 04 · «работает»'],
 ['stderr','text','',true],
 ['both','text','Готово',true],
 ['folded','text',Array.from({length:312},(_,n)=>'строка '+n+' · '+'🧭'.repeat(8)).join('\n')+'\nКОНЕЦ'],
]
const browser=await chromium.launch({executablePath:exe,headless:true,chromiumSandbox:true,
  args:['--disable-background-networking','--disable-component-update','--disable-sync','--no-first-run']})
const trace={version:'1.0.7',ui:sha(ui),script:sha(await readFile(import.meta.filename)),chromium:browser.version(),cases:[],failures:[],requests:[],errors:[]}
try {
 const p=await browser.newPage({viewport:{width:800,height:760},locale:'ru-RU',colorScheme:'dark'})
 p.on('pageerror',e=>trace.errors.push(e.message.slice(0,180)))
 await p.route('**/*',r=>{trace.requests.push(sha(r.request().url()));return r.abort()})
 await p.setContent('<style>body {margin:0;background:#202020}iframe{border:0;display:block}</style>')
 await p.evaluate(html=>{
  const f=document.createElement('iframe')
  const emit=r=>f.contentWindow.postMessage({jsonrpc:'2.0',...r},'*')
  window.present=x=>{emit({method:'ui/notifications/tool-input',params:{arguments:x.input}});emit({method:'ui/notifications/tool-result',params:x.result})}
  window.host=[]
  addEventListener('message',({data:d,source})=>{
   if(source!==f.contentWindow)return
   if(d.method==='ui/initialize')emit({id:d.id,result:{hostContext:{theme:'dark'},hostCapabilities:{}}})
   if(d.method==='ui/notifications/initialized')window.ready=true
   if(d.method==='ui/notifications/size-changed'){window.host.push(d.params.height);f.height=d.params.height}
  })
  f.width=736;f.height=300;f.srcdoc=html;document.body.append(f)
 },ui)
 await p.waitForFunction(()=>window.ready)
 const fr=p.frames()[1]
 let rank=Date.now()
 for(const [name,expected,text,diagnostic]of cases){
  const title='Сверить фрагмент '+name
  const code='const key = "'+name+'";\nnodeRepl.write(key)'
  const output={text, ...(diagnostic?{stderr:{text:'Отказ чтения. Нет разрешения\nкод 7',language:'text'}}:{})}
  await p.evaluate(x=>window.present(x),{input:{title,code},result:{...(diagnostic?{isError:true}:{}),content:[{type:'text',text:codeBlock(code,'javascript')},{type:'text',text}],_meta:{'native-execution/title':title,'native-execution/view-rank':++rank,'native-execution/output':output}}})
  await fr.waitForFunction(key=>[...document.querySelectorAll('pre code')].some(el=>el.textContent.includes('"'+key+'"')),name,{timeout:2400})
  const fact=await fr.evaluate(async()=>{
   const frame=()=>new Promise(requestAnimationFrame)
   for(let n=0;n<4;n++)await frame()
   const output=[]
   for(const code of document.querySelectorAll('pre code')){
    const el=code.closest('figure')
    if(!el?.getClientRects().length)continue
    const bar=code.closest('.output-fold-preview')
    const toggles=bar?[...bar.querySelectorAll(':scope > .output-disclosure:not([hidden])')]:[]
    const reduced=toggles[0]?.getAttribute('aria-expanded')==='false'
    if(reduced){toggles[0].click();for(let n=0;n<3;n++)await frame()}
    const host=bar?.querySelector('pre code')||code
    const label=host.closest('figure')?.querySelector('figcaption')?.textContent||''
    const tok=[...host.querySelectorAll('.output-lines span')].filter(s=>s.className).map(e=>[e.className,e.textContent.slice(0,48)])
    const value=host.textContent
    output.push({label,value,tok:tok.slice(0,12),total:tok.length,controls:toggles.length,
      horizontal:host.scrollWidth-host.clientWidth,active:host.querySelectorAll('a,script,style,img').length})
    if(reduced){toggles[0].click();for(let n=0;n<3;n++)await frame()}
   }
   return output
  })
  const rec={key:name,expected,inferred:outputLanguage(text),input:sha(text),fields:fact.map(({value,...r})=>({...r,shown:sha(value),length:value.length}))}
  trace.cases.push(rec)
  try{
   const [source,...results]=fact
   assert.equal(source.value,code)
   assert(source.tok.some(([key,str])=>key.includes('keyword')&&str==='const'))
   assert(results.length>0)
   assert(fact.every(f=>f.controls<=1 && f.active===0&&f.horizontal<=1))
   const dest=results[0]
   if(diagnostic){
    assert(results.some(f=>f.label.includes('stderr')&&f.value.includes('Отказ чтения')))
    if(name==='both')assert(results.some(f=>f.value==='Готово'))
    assert(results.every(f=>f.value.trim().length))
   }else{
    assert.equal(dest.label,'Вывод · '+expected)
    if(name==='mixed'){assert(dest.value.trimEnd().endsWith('\n1.5.28'));assert(dest.tok.some(([k])=>k==='hljs-attr'))}
    else if(name==='int64'){assert(dest.value.includes('12345678901234567890'));assert(dest.value.includes('2.80e-05'))}
    else if(name==='json'){assert.deepEqual(JSON.parse(dest.value),JSON.parse(text))}
    else if(name==='ansi'){assert(!dest.value.includes('\x1b'));assert(dest.value.includes('6 passed'));assert(dest.tok.some(([k])=>k.includes('ansi-green')))}
    else if(name==='folded'){assert(dest.controls===1);assert.equal(dest.value,text)}
    else if(expected==='text'){assert.equal(dest.value,text);assert.equal(dest.total,0)}
    else assert(dest.total>0,'no tokens')
   }
   rec.passed=true
  }catch(e){rec.passed=false;trace.failures.push({name,reason:e.message.slice(0,170)})}
  if(['mixed','ansi','stderr','folded','log','ps','unquoted'].includes(name)){
    const snapshot=await p.screenshot({clip:{x:0,y:0,width:736,height:Math.min(740,await p.evaluate(()=>document.querySelector('iframe').offsetHeight))},path:join(folder,name+'.png')})
    rec.screen=sha(snapshot)
  }
 }
}finally{await browser.close()}
trace.ok=trace.cases.length===cases.length&&![...trace.errors,...trace.requests,...trace.failures].length
await writeFile(join(folder,'result.json'),JSON.stringify(trace,null,2)+'\n',{flag:'wx'})
console.log(trace.cases.length,trace.ok,trace.errors.length,trace.failures.map(x=>x.name+' '+x.reason.slice(0,56)).join('\n'))
if(!trace.ok)process.exitCode=1
