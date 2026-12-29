// Connection-local, permission-scoped counts only. Never store source/argv, tokens or responses.
import os from 'node:os';
import {statfs} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {topics,sourceActions,nativeScriptLanguage,guestLanguage,extraLanguages} from './native-inline-routing.mjs';
// Bound keys to the public vocabulary. Inputs, prompts, executable paths and
// catalog metadata are never stored as metric labels.
const knownLanguages=new Set(['node','python','powershell','bun',...extraLanguages]);
const bump=(counts,key)=>{counts[key]=(counts[key]??0)+1};
const newUsage=()=>({routes:{},operations:{},languages:{},edits:{},lookups:{},pending_waits:0,extended_waits:0,
  discovery:{calls:0,request_bytes:0,response_bytes:0,failed:0}});
function submitted(name,a){
  if(name==='js_read_report')return {route:'page'};
  if(name==='exec_session_reset'||name==='js_reset')return {route:'reset'};
  if(typeof a.op==='string'){
    if(a.op==='help'||a.op==='kit')return {route:'lookup',detail:a.op};
    return Object.hasOwn(topics,a.op)?{route:'operation',detail:a.op}:{route:'unknown'};
  }
  if(a.job_id||a.job_ids)return {route:a.stream?'page':a.action==='cancel'?'cancel':'wait',extended:a.wait_total_ms!=null};
  if(a.values)return {route:'data'};
  if(a.catalog)return {route:'lookup',detail:'catalog'};
  if(a.edit)return {route:'edit',detail:sourceActions.includes(a.edit.action)?a.edit.action:a.edit.action==null?'apply':'unknown'};

  if(typeof a.code!=='string'&&typeof a.script_path!=='string')return {route:'control'};
  let lang=a.language??nativeScriptLanguage(a.script_path)??guestLanguage(a.script_path)??(name==='js'?'node':name);
  if(['typescript','ts'].includes(lang))lang='bun';
  if(['javascript','js'].includes(lang))lang='node';
  return {route:a.script_path?'script':'inline',language:knownLanguages.has(lang)?lang:'unknown'};
}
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
    if(!['js','js_reset','exec_job','exec_wait','exec_output','python','powershell','bun','js_read_report','exec_session_reset','js_add_node_module_dir','native_code_mode_view','native_settings'].includes(name)||!a)return;
    if(a.op==='profile')return;
    const submittedCall=submitted(name,a);
    const kind=submittedCall.route==='cancel'?'cancel':submittedCall.route==='reset'?'reset':
      name==='js_read_report'?'page':typeof a.op==='string'?(Object.hasOwn(topics,a.op)?a.op:'unknown'):a.stream?'page':a.job_id||a.job_ids?'wait':a.values?'data':
      a.catalog?'catalog':a.edit?'edit':a.script_path?'script':name;
    const tag=kind==='script'?'script':kind==='wait'?'wait':kind==='page'?'page':
      typeof a.code==='string'&&a.code.length>48?'source':
      ['query','table.page','index.search','document.read','object.read','index.source'].includes(kind)?'read':null;
    const fingerprint=tag ? hash(JSON.stringify([tag,name,a.op,a.language,a.session_id,a.cwd,a.code,a.script_path,
      a.args,a.job_id,a.job_ids,a.stream,a.offset,a.tail_bytes,a.limit_bytes,a.inputs,a.load_values,a.load_versions,
      a.project,a.interpreter,a.mode,a.source_type,a.load_parts,a.report_id,a.action,a.wait_ms,a.wait_total_ms,a.wait_for,
      a.preview,a.delivery,a.output_format,a.save_as,a.save_source,a.if_version])):undefined;
    const p={scope,start:clock(),size,kind,submittedCall,
      lang:submittedCall.language??(a.job_id||a.job_ids?'job':'native'),fingerprint};
    if(pending.size>=512)pending.delete(pending.keys().next().value);
    p.tag=tag;
    pending.set(m.id,p);
  }
  function finish(id,data,result){
    const p=pending.get(id);if(!p)return;
    pending.delete(id);
    const s=scopes.get(p.scope)??{calls:0,received:0,sent:0,repeat:0,waits:0,errors:0,history:[],seen:new Set(),patterns:{},idle_waits:0,usage:newUsage()};
    scopes.delete(p.scope);scopes.set(p.scope,s);
    if(scopes.size>64)scopes.delete(scopes.keys().next().value);
    const {route,detail,language,extended}=p.submittedCall;
    const usage=s.usage;
    bump(usage.routes,route);
    if(language)bump(usage.languages,language);
    if(route==='operation')bump(usage.operations,detail);
    if(route==='edit')bump(usage.edits,detail);
    if(route==='lookup')bump(usage.lookups,detail);
    if(extended)usage.extended_waits++;
    // Preserve the historical counters. Help and kit did not contribute to
    // tool_calls and are intentionally shown separately in the breakdown.
    const state=result?.structuredContent?.state;
    const failed=!!(result?.isError||result?._meta?.['native-execution/is-error']||
      ['failed','error','timeout','timed_out','cancelled','canceled'].includes(state)||
      (state==='completed'&&Number(result.structuredContent?.exit_code)));
    const replyBytes=typeof data==='string'?Buffer.byteLength(data):data?.length??0;
    if(p.kind==='help'||p.kind==='kit'){
      const d=usage.discovery;
      d.calls++;d.request_bytes+=p.size;d.response_bytes+=replyBytes;d.failed+=Number(failed);
      return;
    }
    if(route==='reset'&&!failed)s.seen.clear();
    const repeat=p.fingerprint&&s.seen.has(p.fingerprint);
    if(p.fingerprint){s.seen.add(p.fingerprint);if(s.seen.size>128)s.seen.delete(s.seen.values().next().value)}
    const isWait=p.kind==='wait';
    const repeatIdle=isWait&&!!repeat&&state==='running'&&clock()-p.start<1000;
    if(repeat)s.patterns[p.tag]=(s.patterns[p.tag]||0)+1;
    if(repeatIdle)s.idle_waits++;
    if(route==='wait'&&state==='running')usage.pending_waits++;
    const item={operation:p.kind,language:p.lang,ms:snap(clock()-p.start),request_bytes:p.size,
      response_bytes:replyBytes,
      ...(repeat&&{repeated:true,pattern:p.tag}),...(repeatIdle&&{short_pending_wait:true}),
      ...(failed&&{failed:true}),
      ...result?._meta?.['native-execution/session-timing']};
    s.calls++;s.received+=item.request_bytes;s.sent+=item.response_bytes;
    s.repeat+=Number(!!repeat);s.errors+=Number(!!item.failed);s.waits+=Number(p.kind==='wait');
    s.history.push(item);if(s.history.length>64)s.history.shift();
  }
  function get(scope,n=12){
    const s=scopes.get(scope);
    return {usage:s?structuredClone(s.usage):newUsage(),
      tool_calls:s?.calls??0,request_bytes:s?.received??0,response_bytes:s?.sent??0,
      failed:s?.errors??0,waits:s?.waits??0,repetitions:s?.repeat??0,
      repeated_by_type:{...s?.patterns},short_pending_waits:s?.idle_waits??0,
      recent:n===0?[]:structuredClone(s?.history.slice(-Math.min(64,Math.max(1,Number(n)||12)))??[]),model:null,
      resources:{cpus:os.availableParallelism(),freeMB:Math.floor(Math.min(os.freemem(),process.availableMemory?.()??Infinity)/1048576)}};
  }
  return {begin,finish,get};
}
