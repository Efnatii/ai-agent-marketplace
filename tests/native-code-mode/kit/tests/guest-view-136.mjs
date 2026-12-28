import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readdirSync,mkdtempSync,rmSync,realpathSync} from 'node:fs';
import {randomUUID,randomBytes} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import {join,resolve,dirname,basename} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
const root=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const parent=join(root,'native-releases'),[release,...extra]=readdirSync(parent);
assert.equal(extra.length,0);
const load=file=>import(pathToFileURL(join(parent,release,'native-'+file+'.mjs')));
const {workbench}=await load('workbench');
const {retainedOutput}=await load('retained-output');
const {latestExecutionViews}=await load('latest-view');
const {executionViewScope}=await load('raw-view');
const day=86400000;
function sandbox(t){
 const dir=mkdtempSync(join(realpathSync(tmpdir()),'wave136-'));
 const s={time:Date.now()},open=()=>retainedOutput(dir,()=>s.time,{reuseMs:100});
 const held=[];
 t.after(()=>{
  for(const h of held)h.close();
  assert.equal(realpathSync(dir),dir);assert.equal(dirname(dir),realpathSync(tmpdir()));
  assert.match(basename(dir),/^wave136-/);rmSync(dir,{recursive:true,force:true});
 });
 return {s,file:join(dir,'retained-view-wave-v1.sqlite'),open:()=>{const h=open();held.push(h);return h}};
}
test('only stateless guests use separate reusable dispatchers, never C# or explicit sessions',async()=>{
 const ctx={auth:{cwd:root,thread:randomUUID(),sessionScope:'x',state:{permissionProfile:{}}},codexHome:root};
 for(const language of ['julia','c','cpp','rust','r','octave','matlab','lua','wasm','csharp','sql']){
  for(const named of [false,true]){
    const {params}=await workbench({language,code:'example',title:'Испытать диспетчер',...(named?{session_id:'named'}:{})},ctx);
    const pooled=!named&&!['sql','csharp'].includes(language);
    assert.equal(params.session_id,named?'named':pooled?'auto':language==='sql'?'lab':'lab-csharp');
    assert.equal(!!params[Symbol.for('native-execution/guest-pool')],pooled);
    assert(!JSON.stringify(params).includes('native-execution/guest-pool'));
  }
 }
});
test('expiry at pressure, active lease protected, original schema and owner survive reopen',t=>{
 const {s,file,open}=sandbox(t),h=open(),a='a'.repeat(32),b='b'.repeat(32),k='f'.repeat(48);
 const v={revision:7,text:'text'};const now=s.time;
 assert(h.putViewWave(a,k,now,v));
 const db=new DatabaseSync(file);
 try{db.exec('DELETE FROM wave_leases')}finally{db.close()}
 assert(h.putViewWave(b,k,now+1,v));
 assert(!h.putViewWave(b,k,now,{revision:9}));
 assert(!h.putViewWave(b,k,now+1,{revision:8},6));
 assert(!h.putViewWave(b,'e'.repeat(48),now+1,{revision:8},7));
 assert(h.putViewWave(b,k,now+1,{revision:8},7));
 const batch={revision:1,parts:[1,2],text:'x'.repeat(47000)};
 for(let i=1;i<=89;i++)assert(h.putViewWave(i.toString(16).padStart(32,'0'),k,now+i,batch));
 const newcomer='1'.repeat(32);
 assert.equal(h.putViewWave(newcomer,k,now+94,batch),false);
 s.time+=day-1;
 assert.equal(h.putViewWave(newcomer,k,s.time,batch),false);
 assert(h.putViewWave(b,k,s.time,{revision:9}));
 s.time++;
 assert(h.putViewWave(newcomer,k,s.time,batch));h.close();
 const p=open();
 assert.deepEqual(p.getViewWave(newcomer,k),batch);
 assert.deepEqual(p.getViewWave(a,k),v);
 assert.deepEqual(p.getViewWave(b,k),{revision:9});
 assert.equal(p.getViewWave('1'.padStart(32,'0'),k),undefined);
 assert.equal(p.getViewWave(b,'1'.repeat(48)),undefined);
});
for(const blocked of [false,true])test('parallel widget loads its actual final tabs after settlement · '+(blocked?'busy database':'cold reopen'),async t=>{
 const {open}=sandbox(t);
 const backing=open(),storage=blocked?{putViewWave:()=>false,getViewWave:()=>undefined}:backing;
 const api=latestExecutionViews(storage);
 const meta={threadId:randomUUID(),itemId:'one-group'};
 const scope=executionViewScope(meta);
 function start(id){
   const _meta={...meta,callId:'exec-'+randomUUID()};
   api.begin({id,method:'tools/call',params:{name:'python',arguments:{title:'Проверить строку '+id,code:'print('+id+')'},_meta}},[scope,Date.now()+id]);
 }
 function end(id){
   const result={isError:false,content:[{type:'text',text:'Ответ '+id}]};
   return JSON.parse(api.finish(id,Buffer.from(JSON.stringify({id,jsonrpc:'2.0',result})+'\n'))).result._meta;
 }
 start(1);start(2);
 const widget=end(1);
 const key=widget['native-execution/latest-batch'].key;
 assert.match(key,/^[a-f0-9]{48}$/);
 end(2);
 await new Promise(r=>setImmediate(r));
 const reader=blocked?api:latestExecutionViews(open());
 const read=(k,m)=>reader.read({method:'tools/call',params:{name:'native_view_wave',arguments:{key:k},_meta:m}});
 const res=await read(key,meta);
 assert(!res.isError);
 const data=res._meta['native-execution/view-wave'];
 assert.deepEqual(data.titles,['Проверить строку 1','Проверить строку 2']);
 assert.equal(data.states.length,2);
 assert.equal((await read(key,{threadId:randomUUID()})).isError,true);
 assert.equal((await read(randomBytes(24).toString('hex'),meta)).isError,true);
 if(blocked){
   meta.itemId='next-group';
   start(3);start(4);
   const next=end(3)['native-execution/latest-batch'].key;
   end(4);await new Promise(r=>setImmediate(r));
   assert.notEqual(next,key);
   assert(!(await read(next,meta)).isError);
   assert((await read(key,meta)).isError);
 }
});
