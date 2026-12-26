// Optional observer, imports only in a dedicated child process. No SQL text, file paths or content are logged.
import {performance,monitorEventLoopDelay} from 'node:perf_hooks';
import {basename} from 'node:path';
import {writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
const report={cumulative:{},writes:[],ui:{},all:{}};
const out=new URL(import.meta.url).searchParams.get('observe')==='pressure'?'pressure-observer.json':basename(process.env.NATIVE_AGENT_HOME)==='fresh'?'fresh-observer.json':'observer.json';
const histogram=monitorEventLoopDelay({resolution:5});
histogram.enable();
const t0=performance.now();
const rows=report.cumulative;
const stats=()=>Object.fromEntries(Object.entries(rows).map(([k,s])=>[k,{count:s.count,ms:Math.round(s.ms*1000)/1000,max:Math.round(s.max*1000)/1000}]));
function add(k,t) {
  const d=performance.now()-t, r=rows[k]??={count:0,ms:0,max:0};
  r.count++; r.ms+=d;r.max=Math.max(r.max,d);
}
const api=process.getBuiltinModule('node:sqlite');
const db=api.DatabaseSync, sts=api.StatementSync;
class ReadTiming extends db {
  constructor(...args) {
    const at=performance.now();
    try{super(...args)}finally{add('open.'+basename(String(args[0])).replace('retained-','').replace('-v1.sqlite',''),at)}
  }
}
api.DatabaseSync=ReadTiming;
for(const [cls,keys]of [[db,['close','prepare','exec']],[sts,['get','run','all']]]){
  for(const key of keys){
    const prev=cls?.prototype?.[key];
    if(!prev)continue;
    cls.prototype[key]=function(...args){const start=performance.now();try{return Reflect.apply(prev,this,args)}finally{add(key,start)}}
  }
}
const original=process.stdout.write, stringify=JSON.stringify;
JSON.stringify=function(...args){const t=performance.now();try{return Reflect.apply(stringify,this,args)}finally{add('stringify',t)}};
let waiting;
report.drains=[];
process.stdout.on('drain',()=>{
 if(waiting!==undefined){report.drains.push(performance.now()-waiting);waiting=undefined}
});
process.stdout.write=function(data,...args){
  const bytes=Buffer.byteLength(data);
  const accepted=Reflect.apply(original,this,[data,...args]);
  if(!accepted)waiting??=performance.now();
  report.writes.push({at:+(performance.now()-t0).toFixed(3),ok:accepted,len:this.writableLength,bytes,counters:stats()});
  return accepted;
};
process.once('exit',()=>{
  report.all=stats();
  report.histogram={samples:histogram.count,p50:histogram.percentile(50)/1e6,p99:histogram.percentile(99)/1e6,max:histogram.max/1e6};
  writeFileSync(fileURLToPath(new URL(out,import.meta.url)),stringify(report));
});
