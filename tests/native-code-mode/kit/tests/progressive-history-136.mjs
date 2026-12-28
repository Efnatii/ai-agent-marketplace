// Verification with byte instrumentation. Never load the user's profile.
import assert from 'node:assert/strict';
import test from 'node:test';
import {appendFileSync,readFileSync,writeFileSync,rmSync,renameSync,realpathSync} from 'node:fs';
import fs from 'node:fs/promises';
import {syncBuiltinESMExports} from 'node:module';
import {basename,dirname} from 'node:path';
import {tmpdir} from 'node:os';
const {open}=fs;
let bytes=0;
fs.open=async(...args)=>{
 const f=await open(...args),read=f.read.bind(f);
 f.read=async(...a)=>{const p=await read(...a);bytes+=p.bytesRead;return p;};
 return f;
};
syncBuiltinESMExports();
const {makeHistory,read}=await import('./history-fixture-135.mjs');
const M=1024*1024;
function prepare(t){
 const f=makeHistory([{args:{code:'answer+1'},title:'Контрольная строка'}]);
 t.after(()=>{
  assert.equal(dirname(f.base),realpathSync(tmpdir()));
  assert.match(basename(f.base),/^native-135-/);
  assert.equal(realpathSync(f.base),f.base);
  rmSync(f.base,{recursive:true,force:true});
 });
 const data=readFileSync(f.file,'utf8');
 const head=data.slice(0,data.indexOf('\n')+1),body=data.slice(head.length);
 const locations=new Map();
 let n=Buffer.byteLength(head);
 const id=i=>'item_'+String(i).padStart(20,'0');
 const write=b=>{appendFileSync(f.file,b);n+=Buffer.byteLength(b);};
 const pad=size=>{
   write('{"timestamp":"2026-12-27T23:03:00.007Z","type":"compacted","payload":"');
   const slab=Buffer.alloc(M,97);
   for(let i=0;i<size;i++)write(slab);
   write('"}\n');
 };
 function cell(i){
  locations.set(i,n);
  write(body.replaceAll(f.parent,id(i)).replaceAll('call_7a6ab3c8d2','call_'+i));
 }
 async function lookup(i,opt={}){
  const r=await read(f.base,f.tid,{linkedItem:id(i),...opt});
  assert.equal(r?.cell,locations.get(i));
  assert.equal(r?.calls?.entries[0].title,'Контрольная строка');
  return r.cell;
 }
 function reset(){writeFileSync(f.file,head);n=Buffer.byteLength(head);}
 reset();cell(1);pad(34);cell(2);pad(30);cell(3);pad(7);cell(4);
 return {...f,cell,lookup,reset,locations,pad,write,id};
}
test('Find the newest call without a full index. Resume toward older calls after appends',async(t)=>{
 const f=prepare(t);
 const n0=bytes;
 await f.lookup(4);
 assert.ok(bytes-n0<5*M,bytes-n0);
 const n1=bytes;
 await f.lookup(3);
 assert.ok(bytes-n1<14*M,bytes-n1);
 f.cell(5);await f.lookup(5);await f.lookup(2);
 f.cell(6);
 const together=await Promise.all([f.lookup(1),f.lookup(6),f.lookup(4),f.lookup(3)]);
 assert.equal(new Set(together).size,4);
 const n2=bytes;
 await f.lookup(2);
 assert.ok(bytes-n2<2*M,bytes-n2);
});
test('Append after partial JSONL, missing ID, journal truncation and file replacement',async(t)=>{
 const f=prepare(t);
 const missing=()=>read(f.base,f.tid,{linkedItem:f.id(7)});
 await f.lookup(4);
 f.write('{"type":"example","text":"abc');
 const miss=async()=>{try{assert.equal((await missing())?.cell,undefined);}catch(e){assert.match(e.message,/not found|не найден|отсутствует|Нет записи|нет в журнале|unavailable|нет связи|недоступн|Unknown|не удалось|No matching/i)}};
 await miss();f.write('"}\n');f.cell(7);
 await f.lookup(7);await f.lookup(1);
 f.reset();f.cell(4);await f.lookup(4);
 renameSync(f.file,f.file+'.old');
 f.reset();f.pad(34);f.cell(1);f.cell(7);
 await f.lookup(7);await f.lookup(1);
});
test('A wrong timestamp is only a hint. IDs remain authoritative',async t=>{
 const f=prepare(t);
 await f.lookup(3,{startedAt:Date.parse('2026-12-27T23:03:00.004Z')});
 await f.lookup(1,{startedAt:Date.parse('2026-12-30T00:00:00.001Z')});
 await f.lookup(4,{startedAt:Date.parse('2026-12-26T12:00:00.001Z')});
});
