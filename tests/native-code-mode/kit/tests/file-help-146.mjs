// The questions are inert examples. Both modes call real op:help on the supplied engine.
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {resolve, join} from 'node:path';
import {pathToFileURL} from 'node:url';
const [root,libs,out,mode='verify']=process.argv.slice(2);
const {workbench}=await import(pathToFileURL(join(resolve(root),'native-workbench.mjs')));
const cases=JSON.parse(await readFile(new URL('file-help-146.json',import.meta.url)));
const ctx={codexHome:resolve(libs,'../..'),auth:{cwd:resolve('.'),thread:'test',state:{},launcher:'local',sessionScope:'trial'},packages:{root:resolve(libs)}};
const ask=async inputs=>{
 const v=await workbench({op:'help',inputs,title:'Подобрать способ работы с файлом',output_format:'raw'},ctx);
 assert(!v.params&&!v.result.isError);
 return v.result.structuredContent;
};
function describe(x) {
 if(x.hostTool)return x.hostTool;
 const s=x.selection;
 if (x.proposal) return 'proposal';
 if (s?.kind==='runtime'&&s.check==='doctor'&&s.file===true&&s.preflight?.op==='doctor'&&s.preflight.language===s.language&&!s.launch)return s.language;
 if (s?.op==='query'&&s.launch?.op==='query')return 'query';
 if (s)return 'other:'+s.kind;
 if(x.field?.name==='code'&&x.field?.sourceText&&x.field.hint.includes('как текст'))return 'text';
 if(x.field?.name==='script_path')return 'script_path';
 return 'ambiguous';
}
assert(new Set(cases.map(a=>a[0])).size===cases.length);
const rows=[];
for(let i=0;i<cases.length;i+=6){
  const part=cases.slice(i,i+6);
  const batch=await ask({queries:part.map(a=>a[0])});
  assert.equal(batch.results.length,part.length);
  for(const [j,[query,expected]] of part.entries()){
    const single=await ask({query});
    const one=describe(single), many=describe(batch.results[j]);
    const hint=single.field?.hint??single.input??'';
    const direct=expected==='text'?hint.includes('как текст'):['ambiguous','query','apply_patch'].includes(expected)||hint.includes('script_path');
    const ok=one===expected&&many===expected&&direct;
    rows.push({query,expected,one,many,direct,ok});
  }
}
const errors=rows.filter(a=>!a.ok);
console.log(JSON.stringify({checked:rows.length,errors:errors.length,sample:errors.slice(0,6)}));
await writeFile(out,JSON.stringify(rows,null,1)+'\n',{flag:'wx'});
if(mode==='verify')assert.equal(errors.length,0);
