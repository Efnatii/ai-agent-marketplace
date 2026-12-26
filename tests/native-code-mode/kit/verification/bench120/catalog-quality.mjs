import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {performance} from 'node:perf_hooks';
const [target,root,tag,type='single']=process.argv.slice(2);
assert(/^[a-z0-9-]+$/.test(tag));
const hash=b=>createHash('sha256').update(b).digest('hex');
const file=path.resolve(target,'native-package-catalog.mjs');
const api=await import(pathToFileURL(file).href);
const casesText=await fs.readFile(path.resolve(import.meta.dirname,tag.startsWith('other-')?'catalog-other.json':'catalog-scenarios.json'),'utf8');
const cases=JSON.parse(casesText),samples=[],levels=[];
const check=(spec,res,invalid=false)=>{
  const answer=res?.items?.map(x=>x.name)??[];
  const rank=answer.findIndex(n=>spec.expected.includes(n));
  const ok=spec.invalid?invalid:!invalid&&(spec.expected.length?rank>=0:res?.total===0);
  samples.push({q:spec.q,expected:spec.expected,answer,ok,rank:rank+1,total:res?.total,invalid});
};
const start=performance.now();
for(let i=0;i<cases.length;){
  const length=type==='single'||cases[i].invalid?1:Math.min(6,cases.length-i,...cases.slice(i,i+6).map((x,k)=>x.invalid?k:6));
  const rows=cases.slice(i,i+length),t=performance.now();
  const catalog=length===1?{query:rows[0].q,limit:3}:{queries:rows.map(v=>v.q),limit:3};
  const res=await api.catalogReply({root},{title:'Подобрать библиотеку',catalog,output_format:'raw'},()=>{});
  if(!rows[0].invalid)assert(!res.isError,res.content[0].text);
  if(length===1)check(rows[0],res.structuredContent,!!res.isError);
  else {
     assert.equal(res.structuredContent.results.length,rows.length);
     rows.forEach((r,n)=>check(r,res.structuredContent.results[n]));
  }
  levels.push({calls:length,ms:performance.now()-t,received:Buffer.byteLength(JSON.stringify(res))});
  i+=length;
}
const report={module:hash(await fs.readFile(file)),input:hash(casesText),engine:process.versions.node,type,
  attempted:samples.length,passed:samples.filter(x=>x.ok).length,ms:performance.now()-start,wire:levels.reduce((n,r)=>n+r.received,0),samples,levels};
await fs.writeFile(path.join(import.meta.dirname,tag+'.json'),JSON.stringify(report,null,2),{flag:'wx'});
console.log(JSON.stringify({attempts:report.attempted,passed:report.passed,calls:levels.length,ms:report.ms,wire:report.wire,miss:samples.flatMap((r,k)=>r.ok?[]:[k+1])}));
