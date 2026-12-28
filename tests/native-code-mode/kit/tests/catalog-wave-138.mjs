// Exercise the live registry and the dispatch boundaries. This does not
// install packages, import packages in a project, or open user projects.
import assert from 'node:assert/strict';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import * as prepared from './search-tasks-138.mjs';
import * as held from './search-independent-138.mjs';
const [engine,root]=process.argv.slice(2);
const {workbench}=await import(pathToFileURL(join(engine,'native-workbench.mjs')));
const auth={thread:'T',sessionScope:'S',cwd:import.meta.dirname,state:{permissionProfile:{type:'disabled'}}};
const find=async (inputs,access=auth,inspectEnvironment)=>{
  const args={title:'Поиск средств',op:'help',inputs,output_format:'raw'};
  const {result}=await workbench(args,{auth:access,packages:{root},inspectEnvironment});
  return result.structuredContent;
};
const queries=[prepared,held].flatMap(({samples,controls})=>[
  ...samples.map(([,query,language])=>({query,...(language?{language}:{})})),
  ...controls.map(([query])=>({query}))
]);
const serial=[];
for(const q of queries)serial.push(await find(q));
const shared=await Promise.allSettled(queries.map(q=>find(q)));
for(const [i,r] of shared.entries()){
  assert.equal(r.status,'fulfilled','failed '+i+' '+r.reason?.message);
  assert.deepEqual(r.value,serial[i],'different answer for request '+i);
}
const calls=[];
let epoch=1;
const inspect=async (who,{root,queries})=>{
  calls.push({root,scope:who.sessionScope,thread:who.thread,size:queries.length});
  if(queries.some(item=>item.query.includes('bad-request')))throw Error('Read rejected');
  return {root,environments:[{language:'node',modules:join(root,'node_modules')}],
    matches:queries.map(({query})=>({language:'node',name:'case-'+query,version:'1.0.'+epoch,
      usage:'Test observation only'}))};
};
const local=(n,scope='S',thread='T',project=true)=>find(
  {project,query:'catalog-probe-'+n},{...auth,sessionScope:scope,thread},inspect);
const all=await Promise.all([
  ...Array.from({length:28},(_,i)=>local(i)),local(28,'B'),local(29,'S','child'),
  local(30,'S','T',join(import.meta.dirname,'alternate')),
]);
assert.deepEqual(calls.filter(x=>x.scope==='S'&&x.thread==='T'&&x.root===auth.cwd).map(x=>x.size),[12,12,4]);
assert.equal(calls.length,6);
assert(all.every((v,i)=>v.selection?.name==='case-catalog-probe-'+i&&v.selection.version==='1.0.1'));
assert.notEqual(all[0].project.environments[0],all[1].project.environments[0]);
epoch++;
assert.equal((await local(0)).selection.version,'1.0.2');
const mixed=await Promise.allSettled([local(1),local('bad-request'),local(7)]);
assert.deepEqual(mixed.map(v=>v.status),['fulfilled','rejected','fulfilled']);
assert.match(mixed[1].reason.message,/Read rejected/);
assert.equal(mixed[2].value.selection.name,'case-catalog-probe-7');
const managed={...auth,state:{permissionProfile:{type:'managed'}}};
const start=calls.length;
await Promise.all([1,2].map(i=>find({project:true,query:'catalog-access-'+i},managed,inspect)));
assert.equal(calls.length-start,2);
console.log(JSON.stringify({equal:shared.length,project:all.length,reads:6,maxPerRead:12,
  changedAfterAwait:true,isolatedFailure:true,managedCalls:2}));
