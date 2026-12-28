// Compare identical list operations. Never read or run a script from the recorded history.
import { readFileSync } from 'node:fs';
import { join,resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import assert from 'node:assert/strict';
import { performance } from 'node:perf_hooks';
const [modulePath,home,phase] = process.argv.slice(2);
assert.ok(['cold','warm'].includes(phase));
const index=JSON.parse(readFileSync(join(home,'index.json'),'utf8'));
const {readCodeModeHistory:read}=await import(pathToFileURL(resolve(modulePath)));
async function scan(){
 let sessions=0,cells=0,shown=0,linked=0;
 const start=performance.now();
 for(const {thread,calls} of Object.values(index)){
   sessions++;
   const was=shown;
   let before;
   for(let pages=0;pages<100;pages++){
     const page=await read(home,thread,{before});
     for(const {cell} of page.cells){
       cells++;
       let prior;
       for(let p=0;p<100;p++){
         const {cellCalls:items}=await read(home,thread,{cell,view:'cell_calls',before:prior});
         assert.equal(items.state,'available');
         shown+=items.entries.length;
         linked+=items.entries.filter(e=>Number.isSafeInteger(e.invocation)).length;
         if(items.before===undefined)break;
         assert.ok(prior===undefined||items.before<prior);
         prior=items.before;
       }
     }
     if(page.before===undefined)break;
     assert.ok(before===undefined||page.before<before);
     before=page.before;
   }
   assert.equal(shown-was,calls.length);
 }
 return {ms:performance.now()-start,sessions,cells,shown,linked};
}
if(phase==='warm')await scan();
console.log(JSON.stringify(await scan()));
