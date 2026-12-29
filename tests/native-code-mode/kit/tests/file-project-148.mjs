import assert from "node:assert/strict";
import {test} from "node:test";
import {readdir} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {resolve,join} from "node:path";
const root=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const releases=join(root,'native-releases');
const [tag,...rest]=await readdir(releases);
assert.equal(rest.length,0);
const {workbench}=await import(pathToFileURL(join(releases,tag,'native-workbench.mjs')));
const cases=[
 ['Покажи файл report.sql без выполнения','read'],
 ['Только прочитай user.py без запуска','read'],
 ['Запусти программу solver.m','ask'],
 ['Запусти calc.py.bak без изменения исходника','path'],
 ['Запусти test.jl без изменений исходника','julia'],
 ['Выполни файл test.ts без правок','file'],
];
function fixture(){
 const seen=[];
 const ask=async inputs=>(await workbench({title:'Выбрать среди зависимостей',op:'help',output_format:'raw',inputs},{
   auth:{cwd:'C:\\Station',state:{permissionProfile:{type:'disabled'}}},packages:{root},
   inspectEnvironment:async(_,request)=>{
     seen.push(...request.queries.map(v=>v.query));
     return {root:request.root,environments:[{language:'node',modules:'node_modules'}],
       matches:request.queries.map(()=>({language:'node',usage:'trusted in tests only',name:'local-match',version:'1.0.0'}))};
   }
 })).result.structuredContent;
 return {ask,seen};
}
function verify(item,kind){
 assert.notEqual(item.selection?.kind,'library',JSON.stringify(item));
 if(kind==='read')assert.equal(item.field.sourceText,true);
 if(kind==='ask')assert.match(item.field.hint,/\.m/u);
 if(kind==='path')assert.ok(item.field.pathRequired);
 if(kind==='julia')assert.equal(item.selection.language,'julia');
 if(kind==='file')assert.equal(item.field.name,'script_path');
}
for(const [query,kind]of cases)for(const explicit of [false,true]){
 test((explicit?'explicit':'implicit')+' · '+query,async()=>{
  const {ask,seen}=fixture();
  const result=await ask({query,...(explicit?{project:true}:{})});
  verify(result,kind);
  if(!explicit)assert.deepEqual(seen,[]);
 });
}
test('Batch inspects only the actual project dependency', async()=>{
 const {ask,seen}=fixture();
 const search='Найди локальный модуль для сборки щитов по метаданным';
 const queries=[...cases.map(([query])=>({query,project:true})),{query:search,project:true}];
 const result=await ask({queries});
 assert.equal(result.results.length,queries.length);
 cases.forEach(([,kind],i)=>verify(result.results[i],kind));
 assert.deepEqual(seen,[search]);
 assert.equal(result.results.at(-1).selection.name,'local-match');
});
