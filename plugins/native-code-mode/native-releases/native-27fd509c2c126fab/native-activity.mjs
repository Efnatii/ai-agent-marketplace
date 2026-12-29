// Connection-local, permission-scoped counts only. Never store source/argv, tokens or responses.
import os from 'node:os';
import {statfs} from 'node:fs/promises';
import {createHash} from 'node:crypto';
const hash=s=>createHash('sha256').update(s).digest('hex').slice(0,24);
const snap=x=>Math.round(x*100)/100;
export async function diskBudget(dir){
  // Probe the data volume only on explicit diagnostics or dispatcher load.
  // Free space and probe latency are observations, not guessed bus utilization.
  const started=performance.now();
  try{
    const info=await statfs(dir);
    return {diskFreeMB:Math.floor(info.bavail*info.bsize/1048576),diskProbeMs:snap(performance.now()-started)};
  }catch{return {}}
}
export function activity(clock=()=>performance.now()){
  const pending=new Map(),scopes=new Map();
  function begin(m,scope,size){
    if(!scope||m.id==null||m.method!=='tools/call'||typeof m.params?.name!=='string')return;
    const {name,arguments:a}=m.params;
    if(!['js','js_reset','exec_job','exec_wait','exec_output','python','powershell','bun'].includes(name)||!a)return;
    const kind=typeof a.op==='string'?a.op:a.stream?'page':a.job_id||a.job_ids?'wait':a.values?'data':
      a.catalog?'catalog':a.edit?'edit':a.script_path?'script':name;
    if(['profile','help','kit'].includes(kind))return;
    const tag=kind==='script'?'script':kind==='wait'?'wait':kind==='page'?'page':
      typeof a.code==='string'&&a.code.length>48?'source':
      ['query','table.page','index.search','document.read','object.read','index.source'].includes(kind)?'read':null;
    const fingerprint=tag ? hash(JSON.stringify([tag,name,a.op,a.language,a.session_id,a.cwd,a.code,a.script_path,
      a.args,a.job_id,a.job_ids,a.stream,a.offset,a.tail_bytes,a.limit_bytes,a.inputs,a.load_values,a.load_versions])):undefined;
    const p={scope,start:clock(),size,kind,lang:typeof a.language==='string'?a.language:(a.op?'python':a.job_id||a.job_ids?'job':name),fingerprint};
    if(pending.size>=512)pending.delete(pending.keys().next().value);
    p.tag=tag;
    pending.set(m.id,p);
  }
  function finish(id,data,result){
    const p=pending.get(id);if(!p)return;
    pending.delete(id);
    const s=scopes.get(p.scope)??{calls:0,received:0,sent:0,repeat:0,waits:0,errors:0,history:[],seen:new Set(),patterns:{},idle_waits:0};
    scopes.delete(p.scope);scopes.set(p.scope,s);
    if(scopes.size>64)scopes.delete(scopes.keys().next().value);
    const repeat=p.fingerprint&&s.seen.has(p.fingerprint);
    if(p.fingerprint){s.seen.add(p.fingerprint);if(s.seen.size>128)s.seen.delete(s.seen.values().next().value)}
    const isWait=p.kind==='wait',state=result?.structuredContent?.state;
    const repeatIdle=isWait&&!!repeat&&state==='running'&&clock()-p.start<1000;
    if(repeat)s.patterns[p.tag]=(s.patterns[p.tag]||0)+1;
    if(repeatIdle)s.idle_waits++;
    const item={operation:p.kind,language:p.lang,ms:snap(clock()-p.start),request_bytes:p.size,
      response_bytes:typeof data==='string'?Buffer.byteLength(data):data?.length??0,
      ...(repeat&&{repeated:true,pattern:p.tag}),...(repeatIdle&&{short_pending_wait:true}),
      ...((result?.isError||result?._meta?.['native-execution/is-error']||['failed','timeout','cancelled'].includes(state)||
        (state==='completed'&&Number(result.structuredContent?.exit_code)))&&{failed:true}),
      ...result?._meta?.['native-execution/session-timing']};
    s.calls++;s.received+=item.request_bytes;s.sent+=item.response_bytes;
    s.repeat+=Number(!!repeat);s.errors+=Number(!!item.failed);s.waits+=Number(p.kind==='wait');
    s.history.push(item);if(s.history.length>64)s.history.shift();
  }
  function get(scope,n=12){
    const s=scopes.get(scope);
    return {tool_calls:s?.calls??0,request_bytes:s?.received??0,response_bytes:s?.sent??0,
      failed:s?.errors??0,waits:s?.waits??0,repetitions:s?.repeat??0,
      repeated_by_type:{...s?.patterns},short_pending_waits:s?.idle_waits??0,
      recent:s?.history.slice(-Math.min(64,Math.max(1,Number(n)||12)))??[],model:null,
      resources:{cpus:os.availableParallelism(),freeMB:Math.floor(Math.min(os.freemem(),process.availableMemory?.()??Infinity)/1048576)}};
  }
  return {begin,finish,get};
}
