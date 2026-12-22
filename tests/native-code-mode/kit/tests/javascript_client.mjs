// An independent Node MCP SDK client, with NO server policy or identity injected.
import {connect} from '../examples/javascript/client.mjs';
import {example,stage,finish,checked} from '../examples/javascript/pipeline.mjs';
import {readStream} from '../examples/javascript/read-stream.mjs';
import {readFile,writeFile,realpath} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import path from 'node:path';
import assert from 'node:assert/strict';
const [profile,label]=process.argv.slice(2);
const root=path.resolve(import.meta.dirname,'..');
const sha=x=>createHash('sha256').update(x).digest('hex');
const file=async name=>sha(await readFile(path.join(root,name)));
assert.equal(await realpath(profile),path.join(root,'work','Сторонний агент','Сеансы'));
assert.match(label,/^[a-z0-9-]+$/);
const log={test:await file('tests/javascript_client.mjs'),index:await file('inventory.json'),node:process.version,
  vendor:JSON.parse(await readFile(path.join(root,'examples/javascript/node_modules/@modelcontextprotocol/sdk/package.json'))).version,
  sdkLock:await file('examples/javascript/package-lock.json'),flow:await file('examples/javascript/pipeline.mjs'),
  reader:await file('examples/javascript/read-stream.mjs'),client:await file('examples/javascript/client.mjs'),cases:[],ok:false};
const pass=name=>log.cases.push(name);
const app=await connect(profile);
try{
  assert(log.index.startsWith(app.id));
  const tools=app.list.tools;
  assert.equal(tools.filter(k=>k.name==='js').length,1);
  pass('one launch tool via official SDK');
  const times=[];
  const request=async spec=>{
    const row={title:spec.title,at:performance.now()};
    times.push(row);
    const v=await app.call(spec);row.to=performance.now();
    return v;
  };
  const chain=await example(request);
  assert.equal(chain.sum,42);
  assert.equal(chain.batch.outcomes.length,3);
  assert(times.slice(0,3).every(t=>t.at<Math.min(...times.slice(0,3).map(v=>v.to))));
  assert(times.at(-1).at>=Math.max(...times.slice(0,-1).map(x=>x.to)));
  log.called=times.map(({title,at,to})=>[title,Math.round(at-times[0].at),Math.round(to-at)]);
  pass('three overlapping client requests, then dependent Node');
  const bad=await stage([()=>app.call({title:'Контроль отказа Python',language:'python',code:'raise ValueError("TEST-17")',output_format:'raw'}),
    ()=>app.call({title:'Успешная ветвь',language:'powershell',code:'Write-Output 19',output_format:'raw'})],
    ()=>{throw Error('must never enter this step')});
  assert.equal(bad.skipped,true);
  assert.deepEqual(bad.outcomes.map(z=>z.status),['rejected','fulfilled']);
  const rejected=bad.outcomes[0].reason.result;
  assert(rejected.isError);
  const state=rejected.structuredContent;
  if(state?.job_id && state.streams?.stderr?.bytes){
    const raw=await readStream(request,rejected,'stderr');
    assert(raw.includes('TEST-17'));
    pass('failed job retains the program stderr');
  }
  pass('partial failure retains the successful branch and prevents dependent work');
  const data=await finish(request,await request({language:'python',mode:'isolated',title:'Прочитать два потока',
    code:'import sys\nsys.stdout.buffer.write(("Э7·🔎\\r\\n"*19000+"ПОСЛЕДНЯЯ-42").encode())\nsys.stderr.buffer.write(("Предупреждение\\n"*3000).encode())',
    yield_after_ms:1,output_format:'raw'}));
  const expected=['Э7·🔎\r\n'.repeat(19000)+'ПОСЛЕДНЯЯ-42','Предупреждение\n'.repeat(3000)];
  const streams=await Promise.all(['stdout','stderr'].map(name=>readStream(app.call,data,name)));
  log.streams=streams.map((v,i)=>{assert.deepEqual(v,Buffer.from(expected[i]));return {bytes:v.length,sha:sha(v)}});
  pass('independent verified stdout and stderr including split UTF-8');
  await assert.rejects(readStream(app.call,data,'stdout',1024),/limit|Invalid receipt/);
  pass('reader limit is enforced');
  const fake={structuredContent:{job_id:'one',exit_code:0,state:'completed',streams:{stdout:{bytes:4,sha256:sha('abcd')}}}};
  const first={base64:'YWI=',offset:0,bytes:4,sha256:sha('abcd'),next_offset:2};
  const second={...first,base64:'Y2Q=',offset:2,next_offset:null};
  const chunk=info=>({type:'resource_link',name:'stdout',uri:'data:application/json;base64,'+Buffer.from(JSON.stringify(info)).toString('base64')});
  const withData=change=>async args=>({content:[chunk(args.offset?{...second,...change}:first)]});
  assert.equal((await readStream(withData({}),fake)).toString(),'abcd');
  pass('two valid pages');
  for(const [name,change]of Object.entries({skip:{offset:3},replay:{offset:0},job:{job_id:'someone'},origin:{stream:'stderr'},
    size:{bytes:3},checksum:{sha256:sha('x')},invalid:{base64:'\\uFFFD'},content:{base64:'YWQ='},short:{base64:'Yw=='},
    empty:{base64:''},stale:{next_offset:2},late:{next_offset:4}})){
    await assert.rejects(readStream(withData(change),fake));
    pass('reject '+name);
  }
  await assert.rejects(readStream(async()=>({content:[chunk(first),chunk(first)]}),fake));
  pass('reject duplicate resources');
  await assert.rejects(finish(async()=>fake,{content:[],structuredContent:{state:'unknown',job_id:'old'}}));
  pass('unknown status is not success');
  await assert.rejects(finish(async()=>({content:[],structuredContent:fake.structuredContent}),{content:[],structuredContent:{state:'running',job_id:'other'}}),/Job changed/);
  pass('reject switched job');
  assert.throws(()=>checked({content:[],isError:true}));
  pass('empty tool error is still an error');
  log.ok=true;
}finally{
  await app.client.close();
  await writeFile(path.join(root,'evidence','sdk-js-'+label+'.json'),JSON.stringify(log,null,2),{flag:'wx'});
  console.log(log.ok,log.cases.length,log.streams?.map(x=>x.bytes));
}
