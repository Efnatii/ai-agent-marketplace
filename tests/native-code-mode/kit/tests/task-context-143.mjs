// A choice is advice. This test never evaluates any of the query strings.
import assert from 'node:assert/strict';
import {writeFile,readFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const [directory,root,target,mode='baseline']=process.argv.slice(2);
const {workbench}=await import(pathToFileURL(join(resolve(directory),'native-workbench.mjs')));
const ctx={auth:{},packages:{root:resolve(root)}};
const file=process.argv[6]==='holdout'?'holdout-cases-143.json':'selection-cases-143.json';
const matrix=JSON.parse(await readFile(new URL(file,import.meta.url),'utf8'));
const query=async inputs=>{
  const value=(await workbench({title:'Выбрать средство',op:'help',output_format:'raw',inputs},ctx)).result;
  assert(!value.isError);return value.structuredContent;
};
const raw=s=>s?.selection?.op??s?.selection?.name??s?.selection?.language??s?.field?.name??s?.proposal?.name??s?.hostTool?.name??s?.route??null;
const results=[];
for(let left=0;left<matrix.length;left+=10){
 const part=matrix.slice(left,left+10);
 const queries=part.map(([, ,query,language])=>({query,...(language&&{language})}));
 const batch=await query({queries});
 assert.equal(batch.results.length,queries.length);
 for(const [i,[kind,expected]]of part.entries()){
   const s=await query(queries[i]), b=batch.results[i];
   const single=raw(s),group=raw(b);
   const ok=v=>expected==='abstain'?!(v?.selection?.check==='doctor'||v?.selection?.op==='query'):
      expected.startsWith('!')?raw(v)!==expected.slice(1):raw(v)===expected;
   const pick=s.selection||{};
   const preflight=pick.check==='doctor'?pick.preflight:undefined;
   const passed=single===group&&ok(s)&&ok(b);
   results.push({id:left+i,kind,expected,single,group,language:pick.language,preflight,passed});
   if(mode==='verify'&&kind==='source'&&expected!=='query'){
      for(const obj of [s,b]) {
        assert.equal(obj.selection?.kind,'runtime',queries[i].query);
        assert.equal(obj.selection.language,expected);
        assert.equal(obj.selection.check,'doctor');
        assert.deepEqual(obj.selection.preflight,{op:'doctor',language:expected});
        assert(!obj.selection.launch);
      }
   }
 }
}
const unique=new Set(matrix.map(a=>JSON.stringify(a.slice(2))));
assert.equal(unique.size,matrix.length);
const errors=results.filter(t=>!t.passed);
await writeFile(target,JSON.stringify(results,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({cases:results.length,ok:results.length-errors.length,issues:errors.map(r=>[r.id,r.single,r.group!==r.single?r.group:''])}));
if(mode==='verify')assert.equal(errors.length,0);
