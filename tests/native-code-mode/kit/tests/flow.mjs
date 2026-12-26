import test from 'node:test';
import assert from 'node:assert/strict';
import {readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
const root=path.resolve(process.env.NATIVE_TEST_PLUGIN||path.join(import.meta.dirname,'../plugins/native-code-mode'),'native-releases');
const [dir]=await readdir(root);
const {createFlow}=await import(pathToFileURL(path.join(root,dir,'native-flow.mjs')));
const gate=()=>{let resolve;let promise=new Promise(r=>{resolve=r});return {resolve,promise}};
const wait=n=>new Promise(r=>setTimeout(r,n));
const fake=async()=>({content:[],structuredContent:{id:12}});
test('DAG · dependents start before unrelated siblings finish, irrespective of order',async()=>{
  const q=gate(),events=[],c=createFlow({});
  const got=await c.run({
    read:{deps:['id'],run:({id})=>{events.push('read');q.resolve();return id+1}},
    slow:async()=>{await Promise.race([q.promise,wait(100)]);events.push('slow')},
    id:()=>41,other:{deps:['slow','read'],run:({read})=>read+1}
  });
  assert(got.ok);assert.deepEqual(events,['read','slow']);assert.equal(got.results.other,43);
});
test('Parallel branches retain errors, skip dependent writes, reject invalid plans before effects',async()=>{
  let writes=0;const err={isError:true,content:[{type:'text',text:'oops'},{type:'image',data:'AA=='}]};
  const c=createFlow({bad:async()=>err});
  const r=await c.run({x:(_,q)=>q.call('bad'),keep:()=>19,save:{deps:['x'],run:()=>writes++}});
  assert(!r.ok);assert.equal(r.results.keep,19);assert.equal(r.errors.x.reply,err);assert.equal(r.status.save,'skipped');
  await assert.rejects(c.run({x:()=>writes++,y:{deps:['y'],run:()=>0}}),/Цикл/);
  await assert.rejects(c.run({x:()=>writes++,y:{deps:['notfound'],run:()=>0}}));
  await assert.rejects(c.run({x:{run:()=>writes++,write:true,pure:true,version:1}}));
  assert.equal(writes,0);
});
test('A checkpoint survives a new client only when the inputs, implementation and scope match',async()=>{
  const cache=new Map();let runs=0,last=0;
  const make=(v,err=false)=>({a:{pure:true,version:v,run:()=>{runs++;return [v]}},
    b:{deps:['a'],pure:true,version:1,run:({a})=>{last++;return a[0]+1}},
    c:{deps:['b'],run:({b})=>{if(err)throw Error('stop');return b*2}}});
  const opt={checkpoint:{get:id=>cache.get(id),put:(id,k,x)=>cache.set(id,x)},scope:'chat:A',environment:'v1'};
  assert(!(await createFlow({}).run(make(12,true),opt)).ok);
  const copy=await createFlow({}).run(make(12),opt);assert.equal(copy.results.c,26);
  assert.equal(copy.trace.filter(x=>x.reused).length,2);assert.equal(runs,1);assert.equal(last,1);
  assert.equal((await createFlow({}).run(make(13),opt)).results.c,28);
  await createFlow({}).run(make(13),{...opt,scope:'chat:B'});assert.equal(runs,3);assert.equal(last,3);
});
test('Machine limits, per-MCP ceilings and actual widths',async()=>{
  const f=createFlow({});assert.equal(f.capacity({freeMB:128}).workers,1);
  assert.equal(f.capacity({freeMB:9999,diskBusy:1}).disk,1);
  let max=0,n=0;
  const x=await f.run(Object.fromEntries(Array.from({length:12},(_,i)=>[i,{resource:'cad',run:async()=>{max=Math.max(max,++n);await wait(4);n--;return i}}])),{limits:{cad:2}});
  assert(x.ok);assert.equal(max,2);
});
test('Schema detection, explicit idempotence, coalescing, usage counters and read validity',async()=>{
  let calls=0,discovered=0;
  const name='mcp__shop__find';
  const f=createFlow({tool_search:async p=>{discovered++;return {tools:[{name,description:'catalog'}]}},[name]:async()=>{calls++;await wait(3);return fake()}},{catalog:[{name}]});
  assert.equal(f.map()[0].status,'listed');await f.discover(name);assert.equal(f.map()[0].status,'available');
  const read=()=>f.call(name,{a:[1,2]},{readOnly:true,version:'v1'});
  await Promise.all([read(),read()]);await read();assert.equal(calls,1);
  await f.call(name);await f.call(name);assert.equal(calls,3);assert.equal(discovered,1);
  assert.equal(f.map()[0].status,'verified');assert.equal(f.profile().model,null);
  assert.deepEqual(f.profile({input_tokens:12,secret:'x'}).model,{input_tokens:12});
  assert.equal(f.profile().counts.coalesced,1);
});
test('Pagination verifies total, completeness and duplicates, preserves original media',async()=>{
  const f=createFlow({});
  const get=async(_,n)=>({structuredContent:{rows:[n],next_cursor:n===10?null:n+1},content:[{type:'image',data:'AA=='}]});
  const x=await f.pages(get,{expected:11,key:v=>v});
  assert.equal(x.rows[10],10);assert.equal(x.originals[10].content[0].type,'image');
  await assert.rejects(f.pages(get,{expected:12}));await assert.rejects(f.pages(get,{key:()=>1}));
  await assert.rejects(f.pages(async()=>({rows:[],next_cursor:0})),/курсор/);
  await assert.rejects(f.pages(async()=>({rows:[]})),/признака/);
});
test('Typed adapters reject malformed meshes and retain objects, errors and image blocks',()=>{
  const f=createFlow({});
  assert.deepEqual(f.adapt({structuredContent:[{a:2},{b:3}]},'table').columns,['a','b']);
  assert.throws(()=>f.adapt({structuredContent:{vertices:[[0,0,0]],faces:[[0,1,2]]}},'geometry'));
  assert.equal(f.adapt({content:[{type:'image',data:'AA=='}]},'media').length,1);
  assert.throws(()=>f.adapt({error:'bad'},'value'));
});
test('Wait for original job, never relaunch, detect broken byte windows',async()=>{
  const seen=[];let job_id='123';const flow=createFlow({mcp__native_js__js:async a=>{
    seen.push(a);
    if(a.stream)return {content:[{type:'resource_link',name:'stdout',uri:'data:application/json;base64,'+Buffer.from(JSON.stringify({offset:1,bytes:2,next_offset:null,base64:'AQI='})).toString('base64')}]};
    return {structuredContent:{state:a.job_id?'completed':'running',job_id}};
  }});
  await flow.native({code:'1'});assert.equal(seen.length,2);assert.equal(seen[1].job_id,job_id);assert(!seen[1].code);
  await assert.rejects(flow.stream(job_id),/диапазон/);
});
