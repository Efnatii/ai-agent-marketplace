// Prove that the runtime-only shortcut cannot hide a new library or a project.
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
import {syncBuiltinESMExports} from 'node:module';
import fsp from 'node:fs/promises';
const [engine,root]=process.argv.slice(2);
const hooks=['stat','lstat','realpath','open','readFile','readdir','access'];
let count=0,probes=0;
const snapshots=hooks.map(n=>[n,fsp[n]]);
try{
 for(const [n,fn]of snapshots)fsp[n]=function(...args){count++;return fn.apply(this,args)};
 syncBuiltinESMExports();
 const {workbench}=await import(pathToFileURL(join(engine,'native-workbench.mjs')));
 const {taskPlan,preferNative}=await import(pathToFileURL(join(engine,'native-task-choices.mjs')));
 const ctx={packages:{root},auth:{cwd:engine,state:{permissionProfile:{type:'disabled'}}},
   async inspectEnvironment(auth,input){probes++;return {root:input.root,environments:[],matches:input.queries.map(()=>null)}}};
 async function run(inputs){
  const {result}=await workbench({op:'help',title:'Проверить тип запроса',output_format:'raw',inputs},ctx);
  assert.ok(!result.isError);
  return result.structuredContent;
 }
 const queries=['PowerShell Get-Content','выполнить TypeScript в Bun','Измени строку 7 текстового файла проекта','Параллельно прочитать данные из двух MCP'];
 // Warm up imports of the routing code itself. No package has been asked for.
 await run({queries});count=0;probes=0;
 const rows=(await run({queries})).results;
 assert.equal(rows[0].selection.language,'powershell');
 assert.deepEqual(rows[1].selection.launch,{language:'bun',source_type:'typescript'});
 assert.equal(rows[2].hostTool,'apply_patch');assert.equal(rows[3].route,'code_mode');
 assert.equal(count,0);assert.equal(probes,0);
 for(const [s,language] of [['Вычислить 2+2 используя Python','python'],['Execute JavaScript in Node.js','node'],['Запусти код в Bun','bun'],['Выполни код на PowerShell','powershell']]){
   assert.equal((await run({query:s})).selection?.language,language,s);
 }
 assert.equal(count,0);assert.equal(probes,0);
 for (const q of ['Execute JavaScript in Node.js with custom-tray','Выполнить TypeScript в Bun расчёт с модулем X','Выполни Python через fastgrid']){
   const decision=preferNative(taskPlan(q),null,{});
   assert.notEqual(decision?.kind,'runtime',q);
 }
 await run({queries:[{project:true,query:'выполнить TypeScript в Bun'}]});
 assert.ok(probes>0);
 const before=count;
 await run({query:'Проверить TypeScript на ошибки типов'});
 assert.ok(count>before);
 console.log(JSON.stringify({direct:8,unnecessaryReads:0,unnecessaryProbes:0,libraryLookup:true,projectLookup:true,unknownModules:3}));
}finally{for(const [n,v]of snapshots)fsp[n]=v;syncBuiltinESMExports()}

