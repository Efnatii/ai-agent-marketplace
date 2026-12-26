// Supply an isolated installed MCP profile and the example folder with the pinned SDK.
import assert from 'node:assert/strict';
import {join,resolve}from'node:path';
import {pathToFileURL}from'node:url';
import {createHash}from'node:crypto';
const [home,folder]=process.argv.slice(2);
const js=n=>import(pathToFileURL(join(resolve(folder),n+'.mjs')));
const {connect}=await js('client');
const {finish}=await js('pipeline');
const {data,pin,part}=await js('data');
const {client,call}=await connect(home);
try{
  const d=data(call);
  const p=await d.put({sheet:{values:[9,11,24,8]},fee:7});
  const chosen=part(p.sheet,['values'],{start:1,count:2});
  const selected=await d.read({rows:chosen,fee:p.fee});
  assert.deepEqual(selected,{rows:[11,24],fee:7});
  const execute=async args=>finish(call,await call({output_format:'raw',...args}));
  const first=await execute({title:'Посчитать строки с надбавкой',language:'python',code_ref:'clientCalc',
    code:'print(sum(native_values["rows"])+native_values["fee"],end="")',load_parts:{rows:chosen,fee:p.fee}});
  const {pin:raw,source:proof}=await d.capture(first,'saved');
  assert.equal(proof.bytes,2);
  assert.equal(proof.sha256,createHash('sha256').update('42').digest('hex'));
  const answer=await execute({title:'Прочитать два байта',language:'python',code:'print(int(native_values["v"])*2)',
    load_parts:{v:part(raw,[],{start:0,count:2})}});
  assert.equal(Number(answer.structuredContent.stdout.text),84);
  const {fee:q}=await d.put({fee:9},{replace:p.fee});
  let stale=0;
  for(const f of [()=>d.read({f:p.fee}),()=>d.put({fee:5},{replace:p.fee}),()=>d.drop(p.fee)]){
    await assert.rejects(f,e=>e.result?.isError===true);stale++;
  }
  assert.deepEqual(await d.read({f:q}),{f:9});
  const again=await execute({title:'Повторить расчёт с новой надбавкой',edit:{action:'rerun',ref:'clientCalc'},load_parts:{rows:chosen,fee:q}});
  assert.equal(Number(again.structuredContent.stdout.text),44);
  assert.equal(again.structuredContent.source_revision.version,1);
  let invalid=0;
  for(const fn of [()=>pin('x',true),()=>part(q,[],{start:0}),()=>part(q,[-1]),()=>part(q,[],{start:1,count:2**53})]){
    assert.throws(fn,TypeError);invalid++;
  }
  for(const value of [q,p.sheet,raw])await d.drop(value);
  const status=await call({title:'Проверить освобождение данных',values:'list',output_format:'raw'});
  assert.deepEqual(status.structuredContent.values,[]);
  console.log(JSON.stringify({stale,invalid,selected,bytes:proof.bytes,sha256:proof.sha256,doubled:84,repeat:44,remaining:0}));
}finally{await client.close()}
