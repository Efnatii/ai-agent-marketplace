import {samples,controls} from './search-independent-138.mjs';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
import assert from 'node:assert/strict';
const [engine,root,strict]=process.argv.slice(2);
assert(path.isAbsolute(root)&&path.isAbsolute(engine));
const {workbench}=await import(pathToFileURL(path.join(engine,'native-workbench.mjs')));
const list=samples.map(([names,query,language])=>({names:names.toLowerCase().split(' '),query,language}));
list.push(...controls.map(([query,deny])=>({query,deny})));
const rows=[];
for(let i=0;i<list.length;i+=10) {
 const tasks=list.slice(i,i+10);
 const queries=tasks.map(({query,language})=>language?{query,language}:query);
 const start=performance.now();
 const {result:r}=await workbench({op:'help',title:'Выбор локальных средств',inputs:{queries},output_format:'raw'},{packages:{root}});
 const duration=performance.now()-start;
 const all=r.structuredContent.results;
 assert.equal(all.length,tasks.length);
 for(const [k,v] of all.entries()) {
   const {names,language,deny}=tasks[k];
   const x=v.selection;
   const id=x?.name?.toLowerCase();
   const ok=deny?(!id||deny!=='*'&&id!==deny):
     !!(x?.kind==='library'&&x.usage&&x.version&&names.includes(id)&&(!language||x.language===language));
   rows.push({id:i+k,ok,kind:x?.kind||v.proposal?.kind||'none',actual:id??x?.op??v.field?.name??v.proposal?.name,
     runtime:x?.language,version:x?.version,signal:x?.signal,...(k===0&&{batchMs:duration})});
 }
}
const missed=rows.filter(r=>!r.ok&&r.id<samples.length),undesired=rows.filter(r=>!r.ok&&r.id>=samples.length);
console.log(JSON.stringify({requests:samples.length,hits:samples.length-missed.length,controls:controls.length,undesired:undesired.length,rows}));
if(strict==='strict')assert(!missed.length&&!undesired.length,JSON.stringify(missed.concat(undesired)));
