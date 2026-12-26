// Exercise the installed engine using only the built-in Node test runner.
import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {randomUUID,createHash} from 'node:crypto';
import {mkdtemp,readdir,realpath,open,rm} from 'node:fs/promises';
import {Readable} from 'node:stream';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
import {setTimeout as sleep} from 'node:timers/promises';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN || join(import.meta.dirname,'../plugins/native-code-mode'));
const dirs=await readdir(join(plugin,'native-releases'));
assert.equal(dirs.length,1);
const load=name=>import(pathToFileURL(join(plugin,'native-releases',dirs[0],'native-'+name+'.mjs')));
const {observeJobs,waitForJobs}=await load('job-observation');
const {inlineJobOperation}=await load('inline-routing');
const {createArchiveWriter}=await load('archive-writer');
const {createStreamStore}=await load('stream-store');
const {recordedNativePage}=await load('code-mode-native-pages');
const {retainedOutput}=await load('retained-output');
const {prepareRevision}=await load('source-edits');
const {isNativeJobStart}=await load('code-mode-chat-records');
const scope='f'.repeat(64),other='b'.repeat(64);
const sha=x=>createHash('sha256').update(x).digest('hex');
async function using(t){
  const base=await realpath(tmpdir());
  const dir=await mkdtemp(join(base,'native-obs-'));
  const store=retainedOutput(dir);
  t.after(async()=>{store.close();await rm(dir,{recursive:true,force:true});});
  return {store,dir};
}
test('any and all observe the same live promises with one shared deadline',async()=>{
  const left=Promise.withResolvers(),right=Promise.withResolvers();
  const list=[left.promise,right.promise];
  const first=waitForJobs(list,1500);
  let settled=false;
  const both=waitForJobs(list,1500,'all').then(ok=>{settled=ok;return ok});
  right.resolve(); assert.equal(await first,true);
  assert.equal(settled,false);
  assert.equal(await waitForJobs([left.promise],5),false);
  left.resolve(); assert.equal(await both,true);
  assert.equal(await waitForJobs([],1),true);
});
test('10,000 cancelled observers retain only one completion listener on each job',async()=>{
  const p=Promise.withResolvers();
  let n=0;
  const job={then(...args){n++;return p.promise.then(...args)}};
  for(let i=0;i<10000;i++) {
    const ctrl=new AbortController();
    const result=waitForJobs([job],15000,'any',ctrl.signal);
    ctrl.abort();assert.equal(await result,false);
  }
  assert.equal(n,1);
  const final=waitForJobs([job],200);
  p.resolve();assert(await final);
});
test('a mixed result preserves order and every branch but no payload or command',async()=>{
  const job_ids=Array.from({length:5},()=>randomUUID());
  const states=['failed','completed','running','unknown'];
  const table=new Map(states.map((state,i)=>[job_ids[i],{state,exit_code:i===0?9:i===1?0:null,source:'SECRET',args:['SECRET'],stdout:'SECRET'}]));
  const out=await observeJobs({job_ids,output_format:'raw'},id=>table.get(id),x=>x);
  assert(!JSON.stringify(out).includes('SECRET'));
  assert.equal(out.isError,true);
  assert.deepEqual(out.structuredContent.jobs.map(x=>x.job_id),job_ids);
  assert.deepEqual(out.structuredContent.jobs.map(x=>x.state),[...states,'unavailable']);
  assert.equal(out.structuredContent.failed,1);assert.equal(out.structuredContent.unknown,2);
  assert.equal(out.structuredContent.pending,1);assert.equal(out.structuredContent.succeeded,1);
  assert.equal(out.structuredContent.jobs[0].exit_code,9);
});
test('controls are unambiguously routed even when launch fields are present',()=>{
  for (const key of ['job_ids','wait_for','limit_bytes','tail_bytes']) {
    const data={code:'must not run',[key]:true};
    assert.equal(inlineJobOperation(data),key.endsWith('_bytes')?'exec_output':'exec_wait');
    assert.throws(()=>prepareRevision(null,'x',{...data,code_ref:'test'}),/Не смешивайте/);
  }
  for (const action of ['find','diff']) assert(!isNativeJobStart({server:'native_js',tool:'js',arguments:{edit:{action},language:'python'}}));
});
test('recorded ranges require the requested tail, exact limit and consistent total',()=>{
  const input=Buffer.from('АБВ\n🚀\nlast');
  const check=(args,offset,size)=>{
    const item={server:'native_js',tool:'exec_output',arguments:{job_id:randomUUID(),stream:'stdout',...args}};
    const data={offset,bytes:input.length,next_offset:offset+size===input.length?null:offset+size,sha256:sha(input),
      base64:input.subarray(offset,offset+size).toString('base64')};
    const uri='data:application/json;base64,'+Buffer.from(JSON.stringify(data)).toString('base64');
    return recordedNativePage({...item,result:{content:[{type:'resource_link',name:'stdout',uri}]}},'completed').range;
  };
  const n=input.length;
  assert.equal(check({tail_bytes:4},n-4,4).data.toString(),'last');
  assert.equal(check({tail_bytes:32},0,n).total,n);
  assert.equal(check({tail_bytes:5},n-4,4),undefined);
  assert.equal(check({tail_bytes:4,offset:0},n-4,4),undefined);
  assert(!check({tail_bytes:4},0,4));
  assert(!check({limit_bytes:7},0,5));
  assert.equal(check({limit_bytes:3,offset:1},1,3).end,4);
  assert.equal(check({limit_bytes:7,offset:n-1},n-1,1).end,n);
});
test('short streams grow predictably, notify once and keep no 12 KB slab per message',async()=>{
  const seen=[];
  const s=createStreamStore(null,12000,{},n=>{seen.push(n);return n>=5});
  const input=Buffer.from('AB');
  await s.capture('stdout',Readable.from([input,input,input,input]));
  assert.deepEqual(seen,[2,4,6]);
  input.fill(0);assert.equal(s.handles.stdout.toString(),'ABABABAB');
  assert(s.handles.stdout.buffer.byteLength<=128);
  await s.close();
});
test('streamed job rollbacks preserve earlier grants and never accept holes',async t=>{
  const {store}=await using(t);
  const data=Buffer.alloc(32768,42),time=Date.now()+30000;
  const meta={streams:{stdout:{bytes:data.length},stderr:{bytes:0}}};
  const good=randomUUID();
  assert(store.putJobPages(scope,good,time,meta,[['stdout',0,data]]));
  for (const parts of [[],[['stdout',1,data]],[['stdout',0,data.subarray(0,15)]],[['bad',0,data]],[['stdout',0,data],['stdout',0,data]]]) {
    const id=randomUUID();
    assert.equal(store.putJobPages(scope,id,time,meta,parts),false);
    assert(!store.getJobArchive(scope,id));
    assert(store.getJobArchive(scope,good));
  }
  assert(!store.getJobArchive(other,good));
});
test('concurrent writer verifies both hash and byte count; scratch handles remain owned',async t=>{
  const {store,dir}=await using(t),writer=createArchiveWriter(dir);
  const file=await open(join(dir,'capture.bin'),'wx+');
  try {
    const body=Buffer.alloc(1024*1024+71,36),err=Buffer.from('stderr\n');
    await file.writeFile(body);
    const meta={streams:{stdout:{bytes:body.length,sha256:sha(body)},stderr:{bytes:err.length,sha256:sha(err)}}};
    const job=()=>({scope,id:randomUUID(),handles:{stdout:file,stderr:err}});
    const ok=job(),good=job(),bad=job(),truncated=job(),expires=Date.now()+40000;
    const wrong=structuredClone(meta);wrong.streams.stdout.sha256=sha(err);
    const missing=structuredClone(meta);missing.streams.stdout.bytes+=1;
    const run=(j,m)=>writer.write(j,expires,m,new Set());
    assert.equal(writer.warm(12),false);
    assert.equal(writer.warm(body.length),true);
    assert.deepEqual(await Promise.all([run(ok,meta),run(bad,wrong),run(truncated,missing),run(good,meta)]),[true,false,false,true]);
    assert(!store.getJobArchive(scope,bad.id)); assert(!store.getJobArchive(scope,truncated.id));
    for(const j of [ok,good]) {
      assert.equal(store.getJobArchive(scope,j.id).metadata.streams.stdout.sha256,sha(body));
      const buf=Buffer.alloc(125);
      assert.equal(store.readJobArchiveRange(scope,j.id,'stdout',32760,buf,expires),125);
      assert.deepEqual(buf,body.subarray(32760,32760+125));
      assert.equal(store.readJobArchiveRange(other,j.id,'stdout',32760,buf,expires),0);
    }
    assert.equal((await file.stat()).size,body.length);
    await sleep(2000);
    assert.equal(await run(job(),meta),true);
    const unavailable=createArchiveWriter(dir,()=>{throw new Error('no worker')});
    assert.equal(unavailable.write(job(),expires,meta,new Set()),undefined);
    await unavailable.close();
  } finally {await writer.close();await file.close()}
});
test('find returns bounded, literal Unicode rows with a resumable cursor and original line numbers',async t=>{
  const {store}=await using(t);
  const code='start\r\n😀.*\nfoo\r.* two\n'+'😀'.repeat(305)+'.*'+'x'.repeat(300);
  const ref='formula';
  prepareRevision(store,scope,{code_ref:ref,code});
  const find=(opts={},owner=scope)=>prepareRevision(store,owner,{edit:{action:'find',ref,query:'.*',...opts}}).control.data;
  const a=find({limit:1});
  assert.equal(a.matches[0].line,2);assert.equal(a.matches[0].column,3);
  assert.equal(a.next_start,4);assert.equal(a.matches[0].text,'😀.*');
  const b=find({start:a.next_start});assert(!b.next_start);
  assert.deepEqual(b.matches.map(x=>x.line),[4,5]);
  const s=b.matches[1];assert(s.skip>0&&s.more>0&&s.text.length<=194&&s.text.isWellFormed());
  assert.equal(s.text.slice(s.column-s.skip-1,s.column-s.skip+1),'.*');
  assert.equal(find({query:'absent'}).matches.length,0);
  assert.throws(()=>find({},other));
  for (const bad of [{query:''},{query:'\n'},{limit:21},{start:0},{end:7},{run:false}])assert.throws(()=>find(bad));
  assert.equal(prepareRevision(store,scope,{edit:{action:'show',ref,start:2,end:4}}).control.data.code,'😀.*\nfoo\r.* two\n');
});
test('diff uses the immutable parent and child coordinates through inserts, edits and rollback',async t=>{
  const {store}=await using(t);
  const req=(args,owner=scope)=>prepareRevision(store,owner,args);
  const diff=(ref,more={})=>req({edit:{action:'diff',ref,...more}}).control.data;
  req({code_ref:'a',code:'one\ntwo\nthree\nfour\n'});
  req({code_ref:'b',edit:{ref:'a',run:false,changes:[{start:1,end:0,text:'zero'},{start:3,text:'X\nY'},{start:4,text:null}]}});
  const expected=[['+',1,'zero'],['-',3,'three'],['+',4,'X'],['+',5,'Y'],['-',4,'four']];
  const unpack=x=>x.changes.map(r=>[r.kind,r.line,r.text]);
  assert.deepEqual(unpack(diff('b')),expected);
  const p=diff('b',{limit:2});
  assert.deepEqual([...unpack(p),...unpack(diff('b',{start:p.next_start}))],expected);
  assert.throws(()=>diff('b',{start:7}));assert.throws(()=>diff('a'));
  assert.throws(()=>req({edit:{ref:'b',action:'diff'}},other));
  req({code_ref:'c',edit:{ref:'b',action:'fork'}});
  assert.deepEqual(diff('c').changes,[]);
  req({code_ref:'d',edit:{ref:'b',action:'rollback'}});
  assert(diff('d').changes.length);
  assert.equal(req({edit:{ref:'d',action:'show'}}).control.data.code,'one\ntwo\nthree\nfour\n');
});

test('a single medium job yields before opening the transaction and preserves both streams',async t=>{
  const {store,dir}=await using(t);
  let workers=0;
  const writer=createArchiveWriter(dir,()=>{workers++;throw Error('unexpected worker')},store);
  try {
    const body=Buffer.alloc(2*1024*1024+271,128),err=Buffer.from('привет');
    const id=randomUUID(),expires=Date.now()+50000;
    const meta={streams:{stdout:{bytes:body.length,sha256:sha(body)},stderr:{bytes:err.length,sha256:sha(err)}}};
    const job={scope,id,handles:{stdout:body,stderr:err}};
    assert.equal(writer.warm(body.length),false);
    const op=writer.write(job,expires,meta,new Set());
    await new Promise(resolve=>setImmediate(resolve));
    assert(!store.getJobArchive(scope,id)); // no partially readable job
    assert.equal(await op,true);assert.equal(workers,0);
    const got=Buffer.alloc(err.length);
    assert.equal(store.readJobArchiveRange(scope,id,'stderr',0,got,expires),err.length);
    assert.deepEqual(got,err);
    const bad={...job,id:randomUUID()};
    const wrong=structuredClone(meta);wrong.streams.stderr.sha256=sha(body);
    assert.equal(await writer.write(bad,expires,wrong,new Set()),false);
    assert(!store.getJobArchive(scope,bad.id));
    assert.equal(workers,0);
  } finally { await writer.close() }
});

test('overlapping medium writes do not stage unbounded encrypted copies on the main thread',async t=>{
  const {store,dir}=await using(t);
  const writer=createArchiveWriter(dir,undefined,store);
  try {
    const body=Buffer.alloc(1536*1024+511,42),err=Buffer.alloc(0);
    const expires=Date.now()+50000;
    const meta={streams:{stdout:{bytes:body.length,sha256:sha(body)},stderr:{bytes:0,sha256:sha(err)}}};
    const jobs=Array.from({length:3},()=>({scope,id:randomUUID(),handles:{stdout:body,stderr:err}}));
    const saved=await Promise.all(jobs.map(j=>writer.write(j,expires,meta,new Set())));
    assert.deepEqual(saved,[true,true,true]);
    for(const job of jobs)assert.equal(store.getJobArchive(scope,job.id).metadata.streams.stdout.sha256,sha(body));
  }finally{await writer.close()}
});
