// Isolated regression for the renderer inside both embedded Code Mode panels.
// Expose a test seam inside the in-memory module, never in the delivered HTML.
import {createHash} from 'node:crypto'
import {createRequire} from 'node:module'
import {readFile,writeFile} from 'node:fs/promises'
import {join} from 'node:path'
import {pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'
const [pw,exe,engine,out,mode='accept']=process.argv.slice(2)
const sha=bytes=>createHash('sha256').update(bytes).digest('hex')
const {nativeViewPage}=await import(pathToFileURL(join(engine,'native-raw-view.mjs')))
const {chromium}=createRequire(import.meta.url)(pw)
const browser=await chromium.launch({executablePath:exe,headless:true,chromiumSandbox:true,
 args:['--disable-background-networking','--disable-component-update','--disable-sync','--no-first-run']})
const report={version:browser.version(),script:sha(await readFile(import.meta.filename)),engine:sha(await readFile(join(engine,'native-settings-ui.js'))),cases:[],requests:[],errors:[]}
try{
 for(const kind of ['code_mode','settings']){
  const html=await nativeViewPage(kind)
  assert.equal(html.split('<script type="module">').length,2)
  const start=html.indexOf('<script type="module">')
  const end=html.indexOf('</script>',start)
  assert(end>start)
  const source=html.slice(0,end)+'\nwindow.renderSavedParts=cellOutput;\n'+html.slice(end)
  for(const supported of [true,false]){
   const page=await browser.newPage({viewport:{width:736,height:800},colorScheme:'dark',locale:'ru-RU'})
   page.on('pageerror',e=>report.errors.push(e.message.slice(0,220)))
   await page.route('**/*',request=>{report.requests.push(sha(request.request().url()));return request.abort()})
   await page.setContent('<body></body>')
   await page.evaluate(({source,supported})=>{
    const frame=document.createElement('iframe')
    const emit=q=>frame.contentWindow.postMessage({jsonrpc:'2.0',...q},'*')
    window.files=[]
    addEventListener('message',({data:q,source:from})=>{
     if(from!==frame.contentWindow)return
     if(q.method==='ui/initialize')emit({id:q.id,result:{hostCapabilities:supported?{experimental:{'openai/files':{}}}:{},hostContext:{theme:'dark'}}})
     if(q.method==='ui/notifications/initialized')window.ready=true
     if(q.method==='openai/files/open'){
      window.files.push(q.params.path)
      emit({id:q.id,result:{}})
     }
    })
    frame.srcdoc=source;frame.width=710;frame.height=770;document.body.append(frame)
   },{source,supported})
   await page.waitForFunction(()=>window.ready,null,{timeout:6000})
   const frame=page.frames()[1]
   const result=await frame.evaluate(async()=>{
    const pane=document.createElement('section')
    document.body.prepend(pane)
    const raster=document.createElement('canvas')
    raster.width=144;raster.height=88
    raster.getContext('2d').fillRect(0,0,84,22)
    const src=raster.toDataURL('image/png')
    const fileA='file:///C:/fixtures/'+encodeURIComponent('Схема А.png')
    const fileB='file:///C:/fixtures/'+encodeURIComponent('Схема Б.png')
    const view=fileUri=>[{type:'text',text:'Схема ',label:'Ссылка на ресурс',fileUri},
      {type:'text',text:'КНС',append:true},{type:'image',fileUri,src}]
    const selector='.image-preview', action='.image-file-action'
    const select=s=>pane.querySelector(s)
    const canOpen=()=>select(selector)?.ariaLabel==='Открыть файл-источник в Codex'
    const render=window.renderSavedParts
    render(pane,view(fileA),false)
    const old=select(selector), oldLink=select(action)
    const enabled=canOpen(), link=!!oldLink
    const info=pane.querySelector('details')
    if(info)info.open=true
    const intact=pane.textContent.includes('Схема КНС')
    const idle=window.parent.files.length
    render(pane,view(fileA),false)
    const reused=select(selector)===old&&select(action)===oldLink
    render(pane,view(fileB),false)
    const changed=old!==select(selector)&&(!oldLink||oldLink!==select(action))
    if(canOpen())select(selector).click()
    select(action)?.click()
    const invalid=['file://server/share/p.png','https://host/a.png','file:///C:/a/../p.png','file:///C:/a%5Cfile.png','file:///C:/CON.png','file:///C:/a%2Fb.png','file:///C:/p.svg','file:///C:/p.png?x','file:///C:/a.png.exe','file:///C:/p%00.png','file:///C:/p%xx.png']
    const rejected=invalid.map(uri=>{render(pane,view(uri),false);return !canOpen()&&!select(action)}).filter(Boolean).length
    const raw=src.split(',')[1]
    let reads=0
    const reader={source:'archive',async read({block,offset}){
     if(block!==0||offset!==1)throw Error('cursor')
     reads++
     return {source:'archive',parts:[{type:'archive_media_chunk',data:raw}]}
    }}
    render(pane,[{type:'archive_media',mediaType:'image',length:raw.length,block:0,mimeType:'image/png',fileUri:fileA}],false,reader)
    const lazy=reads===0
    select('details').open=true
    for(let k=0;k<20&&!select(selector);k++)await new Promise(r=>setTimeout(r,12))
    const archive=canOpen()
    if(!select(selector))throw Error('Не получено архивное изображение')
    if(archive)select(selector).click()
    render(pane,[{type:'image',src}],false)
    const fallback=select(selector)?.ariaLabel==='Увеличить изображение'
    const note={type:'text',label:'Ссылка на ресурс',fileUri:fileA,text:'Схема А\n'+fileA+'\nСводная проверка'}
    const address={type:'text',label:'Ресурс',text:fileA}
    const rasterPart={type:'image',fileUri:fileA,src}
    render(pane,[address,rasterPart,note],false)
    const once=pane.textContent.split(fileA).length===2
    const noClip=!select(selector).closest('details,.output-fold')
    const full=pane.textContent.includes('Сводная проверка')&&pane.querySelectorAll(selector).length===1
    render(pane,[address,rasterPart,{...note,fileUri:fileB,text:'Схема Б\n'+fileB}],false)
    const distinct=pane.textContent.includes(fileA)&&pane.textContent.includes(fileB)
    render(pane,[{type:'text',text:'строка\n'.repeat(300)},rasterPart],false)
    const oneRail=pane.querySelectorAll('.output-disclosure').length===1&&!select(selector).closest('.output-fold')
    render(pane,[],false)
    return {enabled,link,intact,idle,reused,changed,invalid:invalid.length,rejected,lazy,reads,archive,fallback,once,noClip,full,distinct,oneRail}
   })
   await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))))
   const files=await page.evaluate(()=>window.files)
   const expected=supported?['Б','Б','А'].map(c=>'C:\\fixtures\\Схема '+c+'.png'):[]
   const ok=result.idle===0&&result.enabled===supported&&result.link===supported&&result.intact&&result.reused&&result.changed&&
    result.invalid===result.rejected&&result.lazy&&result.reads===1&&result.archive===supported&&result.fallback&&
    result.once&&result.noClip&&result.full&&result.distinct&&result.oneRail&&JSON.stringify(files)===JSON.stringify(expected)
   report.cases.push({kind,host:supported,html:sha(html),...result,files,ok})
   await page.close()
  }
 }
 report.ok=!report.errors.length&&!report.requests.length&&report.cases.length===4&&report.cases.every(c=>c.ok)
}finally{
 await browser.close()
 await writeFile(out,JSON.stringify(report,null,2)+'\n',{flag:'wx'})
}
console.log(report.cases.map(c=>[c.kind,c.host,c.enabled,c.files.length,c.changed,c.ok].join(' ')).join('\n'),report.errors)
if(mode==='before')assert(!report.ok&&report.cases.filter(c=>c.host).every(c=>!c.link&&!c.enabled&&c.archive))
else assert(report.ok)
