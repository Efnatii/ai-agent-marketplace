import assert from 'node:assert/strict';
import {readFile,readdir} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const [fixture,root,dest]=process.argv.slice(2);
const base=path.resolve(import.meta.dirname,'../plugins/native-code-mode/native-releases');
const [key]=await readdir(base);
const {nativeTables}=await import(pathToFileURL(path.join(base,key,'native-data.mjs')).href);
const data=nativeTables(root);
const refs=JSON.parse(await readFile(fixture,'utf8'));
for(const item of refs){
  const x=await data.open(item);assert.equal(x.total,10003);
  const r=await x.page({start:9999,count:5,columns:['i','title','price']});
  assert.equal(r.rows.length,4);assert.equal(r.next,null);
  assert.equal(r.rows[3].title,'E7 · линия 10002');assert.equal(String(r.rows[3].i),'10002');
  assert.equal(r.rows[1].price,null);assert.equal(r.rows[3].price,10002.125);
  const a=await x.page({start:0,count:5});assert.equal(a.next,5);
  await assert.rejects(data.open({...item,ref:{...item.ref,hash:'0'.repeat(64)}}));
}
const y=await data.saveArrow(dest,{codes:new Int32Array([0,4,18]),text:['минимум','Проверка',null]});
assert.equal(y.rows,3);await assert.rejects(data.saveArrow(dest,{a:[1]}));
console.log(JSON.stringify({engine:process.versions.bun?'Bun':'Node',read:refs.map(i=>i.kind),written:y}));
