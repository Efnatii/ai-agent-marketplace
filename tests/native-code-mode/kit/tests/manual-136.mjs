// Test the exact public snippet. No imports or filesystem access from the example.
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import assert from 'node:assert/strict';
import {test} from 'node:test';
const doc=readFileSync(new URL('../docs/architecture-136.md',import.meta.url),'utf8').replaceAll('\r','');
const body=doc.split('```javascript\n').find(s=>s.startsWith('function inspectNative(')).split('\n```')[0];
const inspect=runInNewContext('('+body+')',Object.create(null),{timeout:300,contextCodeGeneration:{strings:false,wasm:false}});
for(const [state,code,action,error] of [
  ['running',null,'wait',false],['stopping',null,'cancel',false],
  ['completed',0,'wait',false],['no_matches',1,'wait',false],
  ['failed',1,'wait',true],['error',null,'wait',true],['timeout',null,'wait',true],
  ['cancelled',null,'cancel',false],['cancelled',null,'wait',true]
])test(action+' '+state,()=>{
  const job={state,exit_code:code,stdout:{text:'42'},stderr:'ошибка'};
  const result=inspect({structuredContent:job},action);
  assert.equal(result.error,error);assert.equal(result.data,job);
  assert.equal(result.busy,['running','stopping'].includes(state));
  assert.equal(result.stderr,'ошибка');assert.equal(result.stdout,'42');
  assert.equal(result.emptySearch,state==='no_matches');
  assert.equal(result.cancelled,state==='cancelled');
});
test('MCP error retains content blocks',()=>{
 const content=[{type:'text',text:'error'},{type:'image',mimeType:'image/png'}];
 const r=inspect({content,isError:true});
 assert.equal(r.error,true);assert.equal(r.blocks,content);assert.equal(r.stdout,undefined);
});
