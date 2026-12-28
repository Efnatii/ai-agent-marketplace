import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {randomUUID} from 'node:crypto';
import {join,dirname,basename,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {tmpdir} from 'node:os';
import {mkdtempSync,realpathSync,readdirSync,rmSync} from 'node:fs';

const plugin=resolve(process.env.NATIVE_TEST_PLUGIN || join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...extra]=readdirSync(join(plugin,'native-releases'));
assert.equal(extra.length,0);
const {retainedOutput}=await import(pathToFileURL(join(plugin,'native-releases',tag,'native-retained-output.mjs')));
const a='a'.repeat(64), b='b'.repeat(64);
function sandbox(t){
 const base=mkdtempSync(join(realpathSync(tmpdir()),'outputs136-'));
 const state={time:Date.now()},clock=()=>state.time;
 const stores=[],open=()=>{const h=retainedOutput(base,clock,{reuseMs:3000});stores.push(h);return h;};
 t.after(()=>{
   for(const h of stores) h.close();
   assert.equal(realpathSync(base),base); assert.equal(dirname(base),realpathSync(tmpdir()));
   assert.match(basename(base),/^outputs136-/);
   rmSync(base,{recursive:true,force:true});
 });
 return {open,state,file:join(base,'retained-output-v1.sqlite')};
}
test('1200 short results distributed across two clients survive reopen, expiry and collisions',t=>{
 const {state,open}=sandbox(t), x=open(), y=open(), ids=[];
 const exp=state.time+10000;
 for(let i=0;i<1200;i++){
   const key=randomUUID(), h=i%2?x:y;
   assert.equal(h.put('job',i%2?a:b,key,exp+i,{i},[Buffer.from('ёж'+i),Buffer.alloc(0)]),true,'short job '+i);
   ids.push(key);
 }
 assert.equal(x.put('job',a,ids[1],exp,{i:0}),false);
 assert.equal(y.get('job',b,ids[1]),undefined);
 x.close(); y.close();
 const z=open();
 for(let i=0;i<ids.length;i++){
   const out=z.get('job',i%2?a:b,ids[i]);
   assert.equal(out.metadata.i,i);assert.equal(out.blocks[0].toString(),'ёж'+i);
 }
 state.time=exp+599;
 assert.equal(z.put('job',b,ids[0],exp+3000,{i:2000}),true);
 assert.equal(z.get('job',a,ids[599]),undefined);
 assert.equal(z.get('job',b,ids[600]).metadata.i,600);
 assert.equal(z.get('job',b,ids[0]).metadata.i,2000);
});
test('cached usage notices a different writer, refuses overflow and replaces a pending job exactly once',t=>{
 const {open,state,file}=sandbox(t),x=open(),y=open(),expires=state.time+60000;
 const old=randomUUID(),pending=randomUUID();
 assert.equal(x.put('job',a,old,expires,{ok:true}),true);
 assert.equal(y.put('job',a,pending,expires,{record:'pending-job-v1',state:'running'}),true);
 const db=new DatabaseSync(file);
 try{
   db.exec('BEGIN IMMEDIATE');
   // Only capacity accounting is exercised with synthetic opaque rows.
   const insert=db.prepare('INSERT INTO outputs(name,expires,body) VALUES(?,?,?)');
   for(let i=0;i<8189;i++)insert.run(i.toString(16).padStart(64,'0'),state.time+500,Buffer.alloc(60));
   db.exec('COMMIT');
 }finally{db.close();}
 const tail=randomUUID();
 assert.equal(x.put('job',a,tail,expires,{ok:true}),true);
 assert.equal(y.put('job',b,randomUUID(),expires,{}),false);
 assert.equal(y.put('job',a,pending,expires,{done:true},[Buffer.from('last'),Buffer.alloc(0)],{replacePending:true}),true);
 assert.equal(x.put('job',a,pending,expires,{done:false},[Buffer.alloc(0),Buffer.alloc(0)],{replacePending:true}),false);
 assert.equal(x.get('job',a,pending).blocks[0].toString(),'last');
 assert.equal(x.get('job',a,old).metadata.ok,true);
 assert.equal(y.get('job',a,tail).metadata.ok,true);
 state.time+=500;
 assert.equal(x.put('job',b,randomUUID(),expires,{}),true);
 assert.equal(y.get('job',a,pending).metadata.done,true);
});
test('combined bytes still block a new write even before 64 entries',t=>{
 const {open,state,file}=sandbox(t),s=open(),key=randomUUID(),until=state.time+12000;
 assert.equal(s.put('job',a,key,until,{ok:true}),true);
 const db=new DatabaseSync(file);
 try{
   const insert=db.prepare('INSERT INTO outputs(name,expires,body) VALUES(?,?,zeroblob(?))');
   for(let i=0;i<4;i++)insert.run(String(i).padStart(64,'0'),until,16*1024*1024-512);
 }finally{db.close();}
 assert.equal(s.put('job',b,randomUUID(),until,{},[Buffer.alloc(4096)]),false);
 assert.equal(s.get('job',a,key).metadata.ok,true);
});
