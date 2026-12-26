// No model. For a real MCP run pass an isolated install.py agent profile and a prepared SDK directory.
import assert from 'node:assert/strict';
import {randomUUID,createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {finish} from '../examples/javascript/pipeline.mjs';

const digest=async p=>createHash('sha256').update(await readFile(p)).digest('hex');
const uuid=randomUUID(),rev={ref:'fact',version:3,lines:11};
const start={content:[],structuredContent:{state:'running',job_id:uuid,source_revision:rev}};
const final=Object.freeze({content:[{type:'text',text:'42'},{type:'image',mimeType:'image/png',data:'AA=='}],
  structuredContent:Object.freeze({state:'completed',job_id:uuid,exit_code:0,transfer:{saved:{version:2}}}),_meta:{vendor:'ok'}});
const result={tests:[],live:[]};
let calls=0;
const ok=name=>result.tests.push(name);
const same=await finish(async q=>{
  assert.equal(q.job_id,uuid);assert.equal(q.output_format,'raw');assert.ok(q.wait_ms<=15000);
  if(++calls===1)return {content:[],structuredContent:{state:'stopping',job_id:uuid}};
  return final
},start);
assert.equal(calls,2);
assert.deepEqual(same.structuredContent.source_revision,rev);
assert.equal(same.content,final.content);assert.equal(same._meta,final._meta);
assert.equal(same.structuredContent.transfer,final.structuredContent.transfer);
assert.ok(!('source_revision' in final.structuredContent));ok('retain');
assert.equal(await finish(()=>assert.fail(),final),final);ok('immediate');
assert.equal(await finish(async()=>final,{content:[],structuredContent:{state:'running',job_id:uuid}}),final);ok('no-source');
for(const [name,delta,re]of [
  ['wrong-job',{job_id:randomUUID()},/Job changed/],
  ['wrong-version',{source_revision:{...rev,version:4}},/revision changed/],
  ['wrong-ref',{source_revision:{...rev,ref:'foreign'}},/revision changed/],
  ['wrong-lines',{source_revision:{...rev,lines:7}},/revision changed/],
  ['no-job',{job_id:undefined},/Job changed/],
]) {
  await assert.rejects(finish(async()=>({...final,structuredContent:{...final.structuredContent,...delta}}),start),re);
  ok(name)
}
await assert.rejects(finish(async()=>({...final,isError:true,structuredContent:{...final.structuredContent,state:'failed',exit_code:7}}),start),e=>{
  assert.equal(e.result.structuredContent.exit_code,7);assert.deepEqual(e.result.structuredContent.source_revision,rev);return true
});ok('failure');
await assert.rejects(finish(()=>assert.fail(),start,{limitMs:0}),e=>e.job===uuid);ok('timeout');
if(process.argv.length>2){
  assert.equal(process.argv.length,4);
  const lib=path.resolve(process.argv[3]);
  for(const source of ['client.mjs','pipeline.mjs']){
    assert.equal(await digest(path.join(lib,source)),await digest(new URL('../examples/javascript/'+source,import.meta.url)))
  }
  const {connect}=await import(pathToFileURL(path.join(lib,'client.mjs')).href);
  const {client,call}=await connect(process.argv[2]);
  try{
    const ref='js-'+randomUUID().slice(0,12);
    for(const amount of [21,43]){
      const request=amount===21?{language:'python',code_ref:ref,code:'import time\ntime.sleep(0.22)\nprint(native_values["amount"]*2)'}:
        {edit:{action:'rerun',ref}};
      const raw=await call({...request,inputs:{amount},title:'Сверить версию расчёта JavaScript',output_format:'raw',yield_after_ms:0});
      const sc=raw.structuredContent;
      assert.equal(sc.state,'running');assert.equal(sc.source_revision.ref,ref);
      let waits=0;
      const done=await finish(async args=>{assert.equal(args.job_id,sc.job_id);waits++;return call(args)},raw);
      const d=done.structuredContent;
      assert.equal(d.state,'completed');assert.equal(d.exit_code,0);
      assert.equal(d.source_revision.ref,ref);assert.equal(d.source_revision.version,1);
      assert.equal(d.stdout.text.trim(),String(amount*2));assert.ok(waits>0);
      result.live.push({waits,value:amount*2,version:d.source_revision.version})
    }
  }finally{await client.close()}
}
console.log(JSON.stringify(result));
