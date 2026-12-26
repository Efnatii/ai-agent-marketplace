// Bounded reads and batch status. Reuse the caller's existing MCP connection.
import {createHash} from 'node:crypto';
import {checked} from './pipeline.mjs';
const groups = {
  pending:['running','stopping'], succeeded:['completed','no_matches'],
  failed:['failed','error','timeout','cancelled'], unknown:['unknown','unavailable']
};
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
function requireValue(test,message) { if(!test)throw new Error('Native · '+message); }
export async function observe(call,ids,{wait_ms=0,wait_for='any'}={}) {
  requireValue(Array.isArray(ids)&&ids.length>0&&ids.length<=32&&ids.every(x=>typeof x==='string'&&uuid.test(x)),
    'Expected 1–32 job IDs from this connection');
  const job_ids=ids.map(id=>id.toLowerCase());
  requireValue(new Set(job_ids).size===ids.length,'Duplicate jobs');
  requireValue(Number.isInteger(wait_ms)&&wait_ms>=0&&wait_ms<=15000&&['any','all'].includes(wait_for),'Invalid wait options');
  const r=await call({job_ids,wait_ms,wait_for,output_format:'raw',title:'Проверить запуски'});
  const v=r.structuredContent, jobs=v?.jobs;
  if(!Array.isArray(jobs)) {checked(r);throw new Error('No status records')}
  requireValue(jobs.length===ids.length&&jobs.every((j,i)=>j.job_id===job_ids[i]),'Unexpected jobs or order');
  for(const [kind,states] of Object.entries(groups))
    requireValue(v[kind]===jobs.filter(job=>states.includes(job.state)).length,'Inconsistent status summary');
  requireValue(Object.keys(groups).reduce((n,k)=>n+v[k],0)===jobs.length,'Unknown status');
  requireValue(Boolean(r.isError)===Boolean(v.failed||v.unknown),'Inconsistent status flag');
  return r; // Mixed results include successful siblings and legitimately set isError.
}
const hash=b=>createHash('sha256').update(b).digest('hex');
function decode(s,max) {
  requireValue(typeof s==='string'&&s.length<=max,'Oversized or missing data');
  const raw=Buffer.from(s,'base64');
  requireValue(raw.toString('base64')===s,'Non-canonical base64');
  return raw;
}
// Omit offset to read the tail. A full receipt authenticates the entire stream,
// not an isolated slice. Use readStream for full SHA-256 verification.
export async function readWindow(call,terminal,{name='stdout',offset,length=1024}={}) {
  const d=terminal?.structuredContent, job_id=d?.job_id;
  requireValue(uuid.test(job_id)&&['completed','failed','cancelled','timeout'].includes(d.state)&&d.output_available!==false,'Expected accessible terminal job');
  requireValue(['stdout','stderr'].includes(name)&&Number.isInteger(length)&&length>=1&&length<=32768,'Invalid window');
  const {bytes,sha256}=d.streams?.[name]??{};
  requireValue(Number.isSafeInteger(bytes)&&bytes>=0&&/^[a-f0-9]{64}$/.test(sha256),'Invalid receipt');
  const tail=offset===undefined;
  if(tail)offset=Math.max(0,bytes-length);
  requireValue(Number.isSafeInteger(offset)&&offset>=0&&offset<=bytes,'Invalid offset');
  const raw=checked(await call({title:'Прочитать фрагмент '+name,job_id,stream:name,preview:false,
    output_format:'raw',...(tail?{tail_bytes:length}:{offset,limit_bytes:length})}));
  const links=raw.content.filter(x=>x.type==='resource_link'&&x.name===name);
  const prefix='data:application/json;base64,';
  requireValue(links.length===1&&links[0].uri?.startsWith(prefix),'Wrong resource');
  const info=JSON.parse(new TextDecoder('utf8',{fatal:true}).decode(decode(links[0].uri.slice(prefix.length),131072)));
  const end=Math.min(offset+length,bytes);
  requireValue(info.offset===offset&&info.next_offset===(end<bytes?end:null)&&info.bytes===bytes&&info.sha256===sha256,
    'Wrong receipt or boundaries');
  requireValue((info.job_id??job_id)===job_id&&(info.stream??name)===name,'Wrong stream');
  const body=decode(info.base64,43692);
  requireValue(body.length===end-offset,'Incomplete window');
  if(!offset&&end===bytes)requireValue(hash(body)===sha256,'SHA-256 mismatch');
  return {body,offset,raw};
}
export async function search(call,query='',{language,limit=6,offset=0,manager=false}={}) {
  const r=checked(await call({title:'Подобрать установленные пакеты',catalog:{query,limit,offset,manager,...(language?{language}:{})},output_format:'raw'}));
  const data=r.structuredContent, rows=data?.items;
  requireValue(Array.isArray(rows)&&data.offset===offset&&Number.isSafeInteger(data.total)&&data.total>=0,'Invalid catalog page');
  const count=Math.max(0,Math.min(limit,data.total-offset));
  requireValue(rows.length===count&&data.next_offset===(offset+count<data.total?offset+count:null),'Incomplete catalog page');
  if(language)requireValue(rows.every(row=>row.language===language),'Mixed package stores');
  return r;
}
