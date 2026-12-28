// Node-only cost of one four-query batch. No agent startup or network.
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {writeFile} from 'node:fs/promises';
const [root,file,...arcs]=process.argv.slice(2);
const engines=await Promise.all(arcs.map(async(engine)=>{
 const load=name=>import(pathToFileURL(join(engine,name+'.mjs')));
 const [{workbench},{recommend},{taskPlan}]=await Promise.all(['native-workbench','native-operation-help','native-task-choices'].map(load));
 return {workbench,recommend,taskPlan};
}));
const queries=['PowerShell Get-Content','выполнить TypeScript в Bun','Измени строку 7 текстового файла проекта','Параллельно прочитать данные из двух MCP'];
const expected=['powershell','bun','apply_patch','code_mode'];
const input={op:'help',title:'Выбрать маршрут',inputs:{queries},output_format:'raw'};
const context={packages:{root}};
const repeats=32;
const fun={
 all:async e=>{
  const {result}=await e.workbench(input,context);
  return result.structuredContent.results.map(v=>v.selection?.language||v.route||v.hostTool);
 },
 terms:e=>queries.map(query=>e.recommend({},{query})),
 rank:e=>queries.slice(0,2).map(q=>e.taskPlan(q))
};
for (let e of engines)assert.deepEqual(await fun.all(e),expected);
const rows=[];
for(const [label,action] of Object.entries(fun)){
 const batches=[];
 for(let n=-2;n<20;n++){
  const times=[];
  for(let j=0;j<engines.length;j++){
   const pos=(j+Math.abs(n))%engines.length;
   const e=engines[pos];
   const start=performance.now();
   for(let i=0;i<repeats;i++)await action(e);
   times[pos]=Number(((performance.now()-start)*1000/repeats).toFixed(3));
  }
  if(n>=0)batches.push(times);
 }
 const ms=engines.map((_,pos)=>batches.map(b=>b[pos]).sort((a,b)=>a-b));
 rows.push({label,batches,median:ms.map(v=>+((v[9]+v[10])/2).toFixed(2)),p90:ms.map(v=>v[17])});
}
await writeFile(file,JSON.stringify({engines:arcs.map(v=>v.split(/[\\/]/).at(-1)),queries,repeats,rows,unit:'us'}),{flag:'wx'});
console.log(JSON.stringify(rows.map(({label,median,p90})=>({label,median,p90}))));
