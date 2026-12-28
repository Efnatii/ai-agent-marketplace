// This diagnostic runs only in its own Node process. Record counts, never file names or contents.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {syncBuiltinESMExports} from 'node:module';
const {open,realpath,readdir}=fs;
const counts={opens:0,realpaths:0,readdirs:0,reads:0,bytes:0};
fs.open=async (...args)=>{
 const file=await open(...args);
 counts.opens++;
 const read=file.read.bind(file);
 file.read=async (...args)=>{
   const reply=await read(...args);
   counts.reads++; counts.bytes+=reply.bytesRead;
   return reply;
 };
 return file;
};
fs.realpath=async(...args)=>{counts.realpaths++;return realpath(...args)};
fs.readdir=async(...args)=>{counts.readdirs++;return readdir(...args)};
syncBuiltinESMExports();
import {pathToFileURL} from 'node:url';
import {join,basename,dirname,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {appendFileSync,readFileSync,realpathSync,writeFileSync,rmSync,statSync} from 'node:fs';
const [mode,root,phase]=process.argv.slice(2);
const M=1024*1024;
const {makeHistory}=await import('./history-fixture-135.mjs');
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
 return {base:f.base,tid:f.tid,id:id(3),cell:locations.get(3),bytes:n,source:f.file};
}

if(mode==='create'){
 const ctx=prepare({after:()=>{}});
 assert.equal(ctx.bytes,statSync(ctx.source).size);
 writeFileSync(join(ctx.base,'data-136.json'),JSON.stringify(ctx),{flag:'wx'});
 console.log(ctx.base);
}else{
 const dir=resolve(root);
 assert.equal(dir,realpathSync(dir));
 assert.match(basename(dir),/^native-135-[A-Za-z0-9]+$/);
 assert.equal(dirname(dir),realpathSync(tmpdir()));
 const data=JSON.parse(readFileSync(join(dir,'data-136.json'),'utf8'));
 assert.equal(data.base,dir);
 assert.equal(data.bytes,statSync(data.source).size);
 if(mode==='dispose'){
   // Only an explicitly created synthetic fixture is disposable.
   const files=await fs.readdir(dir);
   assert.deepEqual(files.sort(),['data-136.json','sessions','state_5.sqlite']);
   assert.deepEqual(await fs.readdir(join(dir,'sessions')),[basename(data.source)]);
   assert.equal(await fs.realpath(data.source),join(dir,'sessions',basename(data.source)));
   rmSync(dir,{recursive:true,force:true});
 }else{
   assert.ok(['warm','cold'].includes(phase));
   process.env.CODEX_SQLITE_HOME=dir;
   const {readCodeModeHistory:read}=await import(pathToFileURL(resolve(mode)));
   async function pass(){
     const before={...counts},start=performance.now();
     const m=await read(dir,data.tid,{linkedItem:data.id});
     const ms=performance.now()-start;
     assert.equal(m.cell,data.cell);
     assert.equal(m.calls.entries.length,1);
     assert.equal(m.calls.entries[0].title,'Контрольная строка');
     return {ms,bytes:counts.bytes-before.bytes,reads:counts.reads-before.reads,matched:true};
   }
   const first=await pass();
   const sample=phase==='warm'?await pass():first;
   console.log(JSON.stringify({size:data.bytes,phase,first,...sample}));
 }
}
