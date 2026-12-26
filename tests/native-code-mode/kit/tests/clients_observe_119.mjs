// Pass the isolated install.py agent profile and an SDK directory containing client.mjs.
import assert from 'node:assert/strict';
import {randomUUID,createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {readStream} from '../examples/javascript/read-stream.mjs';
import {finish} from '../examples/javascript/pipeline.mjs';
import {observe,readWindow,search} from '../examples/javascript/observe.mjs';
const [profile,sdk]=process.argv.slice(2);
const digest=b=>createHash('sha256').update(b).digest('hex');
for (const f of ['client.mjs','pipeline.mjs','package.json','package-lock.json'])
  assert.equal(digest(await readFile(path.resolve(sdk,f))),digest(await readFile(path.join(import.meta.dirname,'../examples/javascript',f))));
const {connect}=await import(pathToFileURL(path.resolve(sdk,'client.mjs')));
const {client,call}=await connect(profile);
try {
  const f=await search(call,'python.exe',{language:'program',manager:true});
  assert.equal(f.structuredContent.manager,path.resolve(profile,'packages/native/packages.mjs'));
  assert.ok(f.structuredContent.items.some(x=>x.name.toLowerCase()==='python.exe'));
  const code="import sys\nsys.stdout.buffer.write(bytes(range(256))*190)\nsys.stderr.buffer.write('итог'.encode())";
  const [a,b]=await Promise.all([code,'raise ValueError("учебная ошибка")'].map((s,i)=>call({
    title:i?'Проверить отказ':'Прочитать байты',language:'python',code:s,session_id:'t'+i,yield_after_ms:0,output_format:'raw'
  })));
  const ids=[a,b].map(r=>r.structuredContent.job_id);
  await observe(call,ids);
  ids.push(randomUUID());
  const view=await observe(call,ids,{wait_ms:15000,wait_for:'all'});
  const states=view.structuredContent.jobs.map(j=>j.state);
  assert.equal(view.isError,true);
  assert.deepEqual(states,['completed','failed','unavailable']);
  const terminal=await finish(call,a);
  const body=Buffer.from(Array.from({length:256*190},(_,i)=>i%256));
  assert.deepEqual(await readStream(call,terminal),body);
  let windows=0;
  for (const [offset,length]of [[0,1],[32,32768],[217,145],[32760,251],[body.length,16],[undefined,117]]){
    const piece=await readWindow(call,terminal,{offset,length});
    const begin=offset??body.length-length;
    assert.equal(piece.offset,begin);
    assert.deepEqual(piece.body,body.subarray(begin,begin+length));
    windows++;
  }
  assert.equal((await readWindow(call,terminal,{name:'stderr',length:512})).body.toString('utf8'),'итог');
  await assert.rejects(observe(call,[]));
  await assert.rejects(observe(call,[ids[0],ids[0]]));
  await assert.rejects(observe(call,Array(33).fill(ids[0])));
  const version=JSON.parse(await readFile(path.join(sdk,'node_modules/@modelcontextprotocol/sdk/package.json'),'utf8')).version;
  console.log(JSON.stringify({integration:'@modelcontextprotocol/sdk',version,windows:windows+1,states,sha256:digest(body),catalog:true,bytes:body.length}));
} finally {await client.close()}
