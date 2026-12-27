// Read and switch only named synthetic test chats in an already bound offscreen test renderer.
import {assert,call,evaluate,observeMountedWidgets,readJson,run,attempt,profile,proof,socket,delay,join,writeFile} from "./renderer-base.mjs"
const goals=await readJson("targets.json")
const control=await readJson("review-"+attempt+".json")
assert.equal(profile.codexHome,control.environment.CODEX_HOME)
assert.equal(profile.appExecutable,control.executable)
assert.equal(profile.candidate,"native-5a894a63a29a009b")
assert(Object.values(goals).every(x=>x.ok&&x.inventory===profile.archiveSHA256))
async function finish(id){
 const res=await call("Runtime.callFunctionOn",{objectId:id,functionDeclaration:"function(){return this.finish()}",returnByValue:true})
 await call("Runtime.releaseObject",{objectId:id})
 return res.result.value
}
const keys=["timeout","history","batch","history","empty","history","raw","history","table","history","title","history"]
const once=async(i)=>{
 const dst=goals[keys[i]]
 const observer=await observeMountedWidgets()
 try{
  const result=await evaluate(async goal=>{
   function guard(){
    if(document.hasFocus()||!document.body.innerText.includes('Локальный протокол приёмки')||[...document.querySelectorAll('[contenteditable=true]')].some(e=>e.getClientRects().length&&e.innerText.trim()))throw Error('Focus or draft or profile changed')
   }
   guard()
   const node=[...document.querySelectorAll('[data-thread-id],a[href]')].find(e=>e.getAttribute('data-thread-id')===goal.tid||e.getAttribute('href')?.endsWith('/'+goal.tid))
   const label=[...document.querySelectorAll('div,span')].find(e=>!e.childElementCount&&e.getClientRects().length&&e.innerText?.trim()===goal.name&&e.getBoundingClientRect().left<360)
   const b=(node||label)?.closest('a,button,[role=button],[tabindex]')||node
   if(!b||!b.getClientRects().length)throw Error('Test chat not visible')
   const started=performance.now(),points=[]
   b.click()
   let maxWidgets=0,prev=-10,t0=0,first=0,frames=0,overflow=0,firstCaption=''
   const sleep=()=>new Promise(r=>setTimeout(r,36))
   for(let j=0;j<175;j++){
    if(document.hasFocus())throw Error('Focus moved')
    const visible=[...document.querySelectorAll('webview,iframe')].filter(x=>x.clientWidth&&x.getClientRects().length)
    frames++;maxWidgets=Math.max(maxWidgets,visible.length)
    const w=visible.find(x=>goal.titles.some(y=>y&&x.title.endsWith(y)))
    const v=w?Math.round(w.getBoundingClientRect().height):0
    const elapsed=Math.round(performance.now()-started)
    if(v>1&&!first){first=elapsed;firstCaption=w.title.slice(0,110)}
    if(v!==prev){points.push([elapsed,v]);prev=v;t0=elapsed}
    overflow=Math.max(overflow,document.documentElement.scrollWidth-innerWidth)
    if(v>201&&elapsed-t0>820&&elapsed>1100)break
    await sleep()
   }
   guard()
   const each=points.map(p=>p[1]).filter(h=>h>201)
   const reverse=each.filter((h,i)=>i>0&&each[i-1]-h>2).length
   const stable=prev>201&&(performance.now()-started-t0>795)
   return {dpr:devicePixelRatio,maxWidgets,points,frames,stable,overflow,reverse,first,firstCaption,final:prev,elapsed:Math.round(performance.now()-started)}
  },dst)
  const mounts=await finish(observer)
  return {...result,key:keys[i],initial:mounts.initial,finalConnected:mounts.final,mounted:mounts.events.filter(x=>x.action==='mounted').length}
 }catch(e){await finish(observer).catch(()=>{});throw e}
}
try{
 const row=await once(Number(process.argv[5]))
 await writeFile(join(run,'return-'+process.argv[5]+'.json'),JSON.stringify(row),{flag:'wx'})
 console.log(JSON.stringify(row))
}finally{socket.close()}
