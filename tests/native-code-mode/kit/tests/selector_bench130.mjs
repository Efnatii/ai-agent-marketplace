// Paired, offline lookup latency. The caller supplies two plugin directories
// and a single package store. No external models, scripts or Desktop timings.
import {performance} from 'node:perf_hooks';
import {createHash} from 'node:crypto';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {readFile,readdir,writeFile,realpath} from 'node:fs/promises';
import {join} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const hash=b=>createHash('sha256').update(b).digest('hex');
const read=async f=>JSON.parse(await readFile(f,'utf8'));
const tasks=(await read(new URL('./selection-cases-130.json',import.meta.url))).filter(x=>!/^@[a-zA-Z_]+(?:\.|$)/.test(x[1]));
const script=fileURLToPath(import.meta.url);
const [arg,base,store,final]=process.argv.slice(2);
async function get(plugin){
 const path=await realpath(plugin),dir=join(path,'native-releases');
 const [engine,...rest]=await readdir(dir);
 assert(!rest.length&&/^native-[a-f0-9]{16}$/.test(engine));
 const {workbench}=await import(pathToFileURL(join(dir,engine,'native-workbench.mjs')));
 const version=(await read(join(path,'plugin.json'))).version;
 const packages={root:await realpath(store)};
 const lookup=async i=>{
  const [query,expect,lang]=tasks[i];
  const r=await workbench({op:'help',title:'Выбрать инструмент',inputs:{query},output_format:'raw'},{packages,auth:{}});
  const s=r.result.structuredContent.selection;
  assert.equal(s?.kind,'library',query);assert(expect.split(' ').includes(s.name)&&(!lang||lang===s.language),query);
  return [s.language,s.name,s.version];
 };
 return {lookup,engine,version};
}
async function measure({lookup,engine,version},n,kind){
 const order=Array.from({length:tasks.length},(_,i)=>(i+7*n)%tasks.length);
 const labels=[],times=[];
 const start=performance.now();
 for(const idx of order){
  const t=performance.now();
  labels.push(await lookup(idx));
  times.push(+(performance.now()-t).toFixed(3));
 }
 return {version,engine,kind,digest:hash(JSON.stringify(labels)),ms:+(performance.now()-start).toFixed(3),times};
}
if(arg==='--worker'){
 console.log(JSON.stringify(await measure(await get(base),+final,'fresh')));
}else{
 const names=[arg,base],prepared=[];
 for(const p of names){
  const query=await get(p);
  await measure(query,0,'warmup');
  prepared.push(query);
 }
 const run=promisify(execFile),pairs=[];
 for(let i=0;i<20;i++){
  const order=i%2===0?[0,1]:[1,0];
  const kind=[0,3].includes(i%4)?'fresh':'warm';
  const results=[];
  for(const side of order){
   let row;
   if(kind==='fresh'){
    const t=performance.now();
    const {stdout}=await run(process.execPath,[script,'--worker',names[side],store,String(i)],{windowsHide:true,shell:false,timeout:40000});
    row=JSON.parse(stdout);row.process_ms=+(performance.now()-t).toFixed(3);
   }else row=await measure(prepared[side],i,kind);
   results[side]=row;
  }
  assert.equal(results[0].digest,results[1].digest,'Different answer sets in pair '+i);
  pairs.push({i,order,kind,results});
 }
 const median=x=>{x=[...x].sort((a,b)=>a-b);return (x[x.length/2]+x[x.length/2-1])/2};
 const p90=x=>[...x].sort((a,b)=>a-b)[Math.ceil(x.length*.9)-1];
 const delta=pair=>1-pair.results[1].ms/pair.results[0].ms;
 // Deterministic resampling of paired relative differences within each start type.
 let seed=27903;
 const groups=['fresh','warm'].map(k=>pairs.filter(p=>p.kind===k));
 const sample=g=>g.map(()=>delta(g[Math.floor(((seed=Math.imul(1664525,seed)+1013904223>>>0)/4294967296)*g.length)]));
 const stratified=Array.from({length:10000},()=>median(groups.flatMap(sample))).sort((a,b)=>a-b);
 const byStart=groups.map(g=>{
  const t=s=>g.map(p=>p.results[s].ms);
  const resample=Array.from({length:10000},()=>median(sample(g))).sort((a,b)=>a-b);
  return {kind:g[0].kind,medians_ms:[median(t(0)),median(t(1))],p90_ms:[p90(t(0)),p90(t(1))],pairedMedian:median(g.map(delta)),interval:[resample[249],resample[9749]]};
 });
 const ci=Array.from({length:10000},()=>median(sample(pairs))).sort((a,b)=>a-b);
 const times=side=>pairs.map(i=>i.results[side].ms);
 const summary={medians_ms:[median(times(0)),median(times(1))],p90_ms:[p90(times(0)),p90(times(1))],
  pairedMedian:median(pairs.map(delta)),interval:[ci[249],ci[9749]],byStart,stratified:[stratified[249],stratified[9749]],wins:pairs.filter(p=>delta(p)>0).length};
 await writeFile(final,JSON.stringify({method:'sequential workbench help',cli:process.version,script:hash(await readFile(script)),inference:false,desktop:false,
    count:tasks.length,cases:hash(JSON.stringify(tasks)),summary,pairs},null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify(summary));
}
