// Real help routing. No source or metadata from the requests is executed.
import assert from 'node:assert/strict';
import {readFile, writeFile} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const [root,libs,out,mode='check']=process.argv.slice(2);
const {workbench}=await import(pathToFileURL(join(resolve(root),'native-workbench.mjs')));
const cases=JSON.parse(await readFile(new URL('languages-145.json',import.meta.url)));
const ctx={codexHome:resolve(libs,'../..'),auth:{cwd:resolve('.'),thread:'test',state:{},launcher:'local',sessionScope:'trial'},packages:{root:resolve(libs)}};
const ask=async inputs=>{
 const v=await workbench({op:'help',inputs,title:'Сверить выбор',output_format:'raw'},ctx);
 if(v.result.isError)throw Error(String(v.result.content[0].text));
 assert(!v.params);return v.result.structuredContent;
};
const pick=h=>{const v=h.selection;if(!v)return null;
 if(v.kind==='runtime'){
  if(v.check){assert.equal(v.check,'doctor');assert.equal(v.preflight.language,v.language);assert(!v.launch)}
  else assert.equal(v.launch.language,v.language);
  if(v.language==='bun')assert.equal(v.launch.source_type,'typescript');
  return v.language;
 }
 return v.op==='query'?'query':null;
};
const rows=[];
const batchSize=8;
for(let pos=0;pos<cases.length;pos+=batchSize){
 const sub=cases.slice(pos,pos+batchSize);
 const queries=sub.map(([,,s],i)=>i%2?s:{query:s});
 const res=await ask({queries}).catch(e=>{if(mode!=='baseline')throw e;return {error:e.message}});
 for(const [j,[id,expected,query]] of sub.entries()){
  const s=await ask({query}).catch(e=>{if(mode!=='baseline')throw e;return{error:e.message}});
  const one=s.error?'rejected':pick(s);
  const batch=res.error?'rejected':pick(res.results[j]);
  if(!res.error)assert.equal(res.results.length,sub.length);
  rows.push({id,expected,one,batch,passed:one===expected&&batch===expected});
 }
}
const checkTime=async (language,outer,inner)=>{
 const code='a = 18; % keep tabs\n\tb = a * 3;';
 const opts={language,code,inputs:inner===null?{}:{seconds:inner},...(outer!==null&&{timeout_ms:outer})};
 const clone=structuredClone(opts);
 const {params,display}=await workbench(opts,ctx);
 assert.deepEqual(opts,clone);assert.equal(display.code,code);assert.equal(params.inputs.nativeLabControl.code,code);
 return [params.timeout_ms,params.inputs.seconds??null];
};
const timing=[];
for (const [lang,ms,seconds,expected] of [
 ['matlab',295000,null,[295000,295]],['matlab',null,null,[250000,240]],['matlab',87000,28,[87000,28]],['matlab',null,121,[131000,121]],
 ['octave',62001,null,[62001,63]],['julia',140000,null,[140000,140]],['r',799,null,[799,1]],['c',null,null,[70000,null]],
 ['cpp',3600000,null,[3600000,3600]],['rust',10000,21,[10000,21]],['csharp',61000,10,[61000,10]],['lua',150000,null,[150000,150]],['wasm',null,19,[29000,19]]
]){
 const actual=await checkTime(lang,ms,seconds);
 timing.push({lang,ms,seconds,expected,actual,passed:JSON.stringify(actual)===JSON.stringify(expected)});
}
for(const input of ['\x00','\u202e','\u200d','\u2028','\u2029','\x07','\u007f']){
 await assert.rejects(ask({queries:['Выбери средство','Выполни '+input+'print(5)']}));
}
for(const q of ['x'.repeat(257),'x'.repeat(255)+'\n\n','  \n\t','\n\r',' ','1\n2','a\nb']){
 await assert.rejects(ask({queries:[q]}));
}
assert.equal(new Set(cases.map(row=>row[0])).size,cases.length);
const bad=rows.filter(x=>!x.passed);
console.log({single:rows.filter(x=>x.one===x.expected).length,total:rows.length,matched:rows.length-bad.length,errors:bad.map(x=>[x.id,x.one,x.batch]),timing:timing.filter(x=>x.passed).length});
await writeFile(out,JSON.stringify({rows,timing,invalid:14},null,1)+'\n',{flag:'wx'});
if(mode==='check'){assert(!bad.length);assert(timing.every(e=>e.passed))}
