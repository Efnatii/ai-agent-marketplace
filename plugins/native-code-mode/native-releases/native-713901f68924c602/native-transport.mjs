// Keep the client's stdio alive if a worker exits. This layer may replay
// acknowledged protocol state, never a tool invocation or a tool result.
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {fileURLToPath} from 'node:url';
import {randomUUID} from 'node:crypto';
import {once} from 'node:events';

const hasId=m=>typeof m?.id==='number'||typeof m?.id==='string';
const encode=m=>JSON.stringify(m)+'\n';
const greeting=m=>m.method==='initialize'||m.method==='server/discover';
const opening=m=>m.method==='codex/connection/open';
const closing=m=>m.method==='codex/connection/close';
const notice='Подключение Native восстановлено. Проверьте состояние среды и результат прерванной операции. Код автоматически не повторялся.';
const validAck=(m,method)=>!m.error&&m.result!=null&&typeof m.result==='object'&&!Array.isArray(m.result)&&
  !m.result.isError && m.result.ok!==false && m.result.accepted!==false &&
  (method==='codex/connection/open' || (m.result.capabilities && typeof m.result.capabilities==='object' &&
    !Array.isArray(m.result.capabilities) && (method!=='server/discover'||m.result.resultType==='complete')));
function accurate(key,value,context){
  return typeof value==='number' && context?.source && String(value)!==context.source &&
    typeof JSON.rawJSON==='function'?JSON.rawJSON(context.source):value;
}

export function transport({start,emit,maxLanes=4,external=false,timeout=15000}) {
  const channel=randomUUID();
  const pending=new Map(),clients=new Map(),lanes=new Set(),serverIds=new Map();
  let hello,initialized,stopped=false;
  function newLane(){
    const lane={generation:0,clients:new Set(),leases:new Map(),id:randomUUID(),recent:[],observed:false};
    lanes.add(lane);
    return lane;
  }
  const primary=newLane();
  function select(m) {
    if(m.method==='notifications/cancelled')return pending.get(m.params?.requestId)?.lane;
    const meta=m.params?._meta;
    const lease=opening(m)||closing(m)?m.params?.leaseId:meta?.['codex/connectionLease'];
    // Untrusted external metadata is checked by native-agent-worker. It cannot
    // allocate more workers or select another security context.
    const key=external?null:typeof lease==='string'&&lease?'l:'+lease:
      m.method==='tools/call'&&typeof meta?.threadId==='string'&&!meta['codex/connectionLease']?'t:'+meta.threadId:null;
    if(!key||key.length>512||!hello)return primary;
    if(clients.has(key))return clients.get(key);
    if(closing(m)||key.startsWith('l:')&&!opening(m))return primary;
    // The first lease uses the warm worker. Keep the number of additional
    // workers bounded. After that the original per-chat pool multiplexes them.
    const slot=[...lanes].find(l=>!l.clients.size&&!l.retiring)||
      (lanes.size<maxLanes?newLane():primary);
    if(clients.size<1024){clients.set(key,slot);slot.clients.add(key)}
    return slot;
  }
  const fail=(id,method,issued)=>{
    if(method!=='tools/call'){
      emit(encode({jsonrpc:'2.0',id,error:{code:-32603,message:'Не удалось подтвердить подключение Native.'}}));
      return;
    }
    const text=issued?'Связь с рабочим процессом Native прервана. Выполнение не подтверждено. Перед повтором проверьте результат и изменения.':
      'Рабочий процесс Native ещё не восстановлен. Код не отправлялся. Проверьте op:"profile".';
    emit(encode({jsonrpc:'2.0',id,result:{isError:true,content:[{type:'text',text}],
      structuredContent:{state:'interrupted',dispatched:issued,replayed:false},
      _meta:{'native-execution/interrupted':{dispatched:issued,replayed:false}}}}));
  };
  function lost(link){
    if(link.dead)return;
    link.dead=true;
    const lane=link.lane;
    if(lane.link===link)lane.link=undefined;
    if(link.verify){clearTimeout(link.verify.timer);link.verify.reject(Error('Worker closed'));link.verify=null}
    for(const [id,p] of pending)if(p.link===link){
      pending.delete(id);
      if(!stopped&&!p.cancelled)fail(id,p.method,true);
    }
    for(const [id,s] of serverIds)if(s.link===link)serverIds.delete(id);
    if(lane.observed)lane.warning=true;
  }
  const send=(link,m,line)=>{
    if(link.dead||link.child.exitCode!=null||!link.child.stdin.writable)throw Error('Worker offline');
    return link.child.stdin.write(line===undefined?encode(m):line+'\n');
  };
  function verify(link,m) {
    const id='native-reconnect-'+randomUUID();
    return new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(Error('Handshake timed out')),timeout);
      timer.unref?.();
      link.verify={id,resolve,reject,timer,method:m.method};
      try{send(link,{...m,id})}catch(error){clearTimeout(timer);link.verify=null;reject(error)}
    });
  }
  function handle(link,line) {
    if(link.dead||stopped||!line.trim())return;
    let m;
    try{m=JSON.parse(line)}catch{
      // A corrupt reply has no reliable ID. Complete all pending calls as
      // unconfirmed and retire this worker instead of leaving callers hanging.
      lost(link);stopChild(link);return;
    }
    if(!m||m.jsonrpc!=='2.0')return;
    const lane=link.lane;
    if(m.method){
      if(hasId(m)){
        if(serverIds.size>=256)return;
        const id='native-server-'+randomUUID();
        serverIds.set(id,{id:m.id,link});emit(encode({...m,id}));
      }else emit(line+'\n');
      return;
    }
    if(!hasId(m))return;
    const v=link.verify;
    if(v&&m.id===v.id){
      clearTimeout(v.timer);link.verify=null;
      if(validAck(m,v.method))v.resolve();else v.reject(Error('Handshake rejected'));
      return;
    }
    const p=pending.get(m.id);
    if(!p||p.link!==link)return;
    pending.delete(m.id);
    if(p.cancelled)return;
    if(p.protocol&&validAck(m,p.method)){
      if(greeting(p.protocol))hello=p.protocol;
      if(opening(p.protocol)&&!p.revoked)lane.leases.set(p.protocol.params.leaseId,p.protocol);
    }
    if(p.method==='tools/call'&&m.result&&typeof m.result==='object'){
      lane.observed=true;
      if(lane.warning||p.profile)m=JSON.parse(line,accurate);
      let changed=false;
      if(p.profile&&m.result.structuredContent?.connection){
        m.result.structuredContent.connection.transport={
          id:channel,worker:lane.id,generation:lane.generation,restarts:lane.generation-1,
          ...(external?{}:{pid:link.child.pid}),replayed:false,
        };
        changed=true;
      }
      if(lane.warning){
        const recovery={reason:'bridge',replayed:false,message:notice};
        m.result._meta={...m.result._meta,'native-execution/transport':recovery};
        if(m.result.structuredContent)m.result.structuredContent.transport_recovery=recovery;
        if(!p.raw&&Array.isArray(m.result.content))m.result.content.push({type:'text',text:notice});
        lane.warning=false;changed=true;
      }
      if(changed){emit(encode(m));return}
    }
    emit(line+'\n');
  }
  function stopChild(link){
    if(link.closed)return;
    try{link.child.stdin.end()}catch{}
    const timer=setTimeout(()=>{if(!link.closed)link.child.kill()},3500);
    timer.unref?.();
  }
  async function connect(lane,initial) {
    if(lane.link&&!lane.link.dead)return lane.link;
    const t=Date.now();
    lane.recent=lane.recent.filter(at=>t-at<30000);
    if(lane.recent.length>=4)throw Error('Repeated startup failure');
    lane.recent.push(t);
    const child=start();
    const link=lane.link={lane,child,dead:false};
    lane.generation++;
    const lines=createInterface({input:child.stdout,crlfDelay:Infinity});
    lines.on('line',line=>handle(link,line));
    const broken=()=>{lost(link);stopChild(link)};
    child.once('error',broken);
    lines.on('error',broken);
    child.stdout.on('error',broken);
    child.stdin.on('error',broken);
    child.once('close',()=>{link.closed=true;lost(link)});
    // A worker may close its output while one of its child processes is still
    // draining. Never leave unanswered calls waiting for all descendants.
    lines.once('close',broken);
    if(!initial&&hello){
      try{
        await verify(link,hello);
        if(initialized)send(link,initialized);
        for(const packet of lane.leases.values())await verify(link,packet);
      }catch(error){broken();throw error}
    }
    return link;
  }
  // Called in input order. Only handshakes and pipe backpressure block the
  // writer; independent program executions can remain in flight concurrently.
  async function forward(m,line){
    if(stopped||!m||m.jsonrpc!=='2.0')return;
    if(!m.method){
      const entry=serverIds.get(m.id);
      if(entry){serverIds.delete(m.id);try{send(entry.link,{...m,id:entry.id})}catch{}}
      return;
    }
    const lane=select(m);
    if(!lane)return;
    if(closing(m)){
      const id=m.params?.leaseId,key='l:'+id;
      lane.leases.delete(id);
      if(clients.get(key)===lane){clients.delete(key);lane.clients.delete(key)}
      for(const p of pending.values())if(p.lane===lane&&p.protocol?.params?.leaseId===id)p.revoked=true;
      if(!lane.link&&!hasId(m))return;
    }
    if(m.method==='notifications/cancelled'){
      const record=pending.get(m.params?.requestId);
      if(record)pending.delete(m.params.requestId);
      if(!lane.link)return;
    }
    if(hasId(m)&&pending.has(m.id))return;
    let link;
    try{
      link=await connect(lane,greeting(m));
      if(m.method==='notifications/initialized')initialized=m;
      if(hasId(m)){
        const a=m.params?.arguments;
        pending.set(m.id,{method:m.method,lane,link,profile:m.params?.name==='js'&&a?.op==='profile',
          raw:a?.output_format==='raw',protocol:greeting(m)||opening(m)?m:undefined});
      }
      if(!send(link,m,line))await once(link.child.stdin,'drain',{signal:AbortSignal.timeout(timeout)});
    }catch{
      if(link){
        lost(link);stopChild(link);
      }else if(hasId(m))fail(m.id,m.method,false);
    }
  }
  function end(){
    if(stopped)return;
    stopped=true;
    for(const lane of lanes)if(lane.link)stopChild(lane.link);
    pending.clear();serverIds.clear();clients.clear();
  }
  return {forward,end,pause(value){for(const lane of lanes)lane.link?.child.stdout[value?'pause':'resume']()}};
}

export async function serve(entry){
  if(process.platform!=='win32'||process.arch!=='x64'||Number(process.versions.node.split('.')[0])<22||process.argv.length!==2)
    throw Error('Native требует Windows x64 и Node.js 22 или новее без дополнительных аргументов.');
  const filename=fileURLToPath(new URL(entry,import.meta.url));
  const guard=transport({external:entry==='native-agent-worker.mjs',
    start:()=>spawn(process.execPath,['--max-semi-space-size=8',filename],{
      windowsHide:true,stdio:['pipe','pipe','inherit'],shell:false}),
    emit:line=>{if(!process.stdout.write(line))guard.pause(true)}});
  const input=createInterface({input:process.stdin,crlfDelay:Infinity});
  const exit=()=>{guard.end();input.close();process.stdin.destroy()};
  process.stdout.on('drain',()=>guard.pause(false));
  process.stdout.on('error',exit);
  process.once('SIGTERM',exit);
  try{
    for await(const line of input){
      if(!line.trim())continue;
      let msg;
      try{msg=JSON.parse(line)}catch{continue}
      await guard.forward(msg,line);
    }
  }finally{guard.end()}
}
