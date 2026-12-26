// Identical source revisions, identical readbacks and quotas. No working profile.
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {mkdtemp,realpath,readdir,rmdir,unlink,writeFile,readFile,copyFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
import {createHash} from 'node:crypto';
const [, ,label,oldRoot,newRoot,cycles='1',batch='60',shape='compact']=process.argv;
assert(['compact','large','fixture'].includes(shape));
const pairs=Number(cycles),steps=Number(batch);
assert(/^[\w-]{1,36}$/.test(label)&&Number.isSafeInteger(pairs)&&pairs>0&&pairs<=40&&Number.isSafeInteger(steps)&&steps>0&&steps<=256);
const base=await realpath(import.meta.dirname),tmp=await mkdtemp(path.join(base,'fresh-'));
const file='retained-code-v1.sqlite',seed=path.join(tmp,'seed.sqlite');
const digest=buf=>createHash('sha256').update(buf).digest('hex');
const engines={};
async function version(root,which) {
  const releases=path.join(root,'native-releases');
  const names=await readdir(releases);
  assert.equal(names.length,1);
  const src=path.join(releases,names[0],'native-retained-output.mjs');
  engines[which]={release:names[0],module:digest(await readFile(src))};
  return (await import(pathToFileURL(src))).retainedOutput;
}
const prev=await version(oldRoot,'old'),next=await version(newRoot,'new');
const diag=()=>{const db=new DatabaseSync(path.join(tmp,file));try{
  const counts=db.prepare('SELECT count(*) AS n, sum(length(body)+length(info)) AS bytes FROM source_versions').get();
  const rows=db.prepare('SELECT scope,count(*) as n FROM source_versions GROUP BY scope ORDER BY scope').all();
  return {...counts,scopes:rows.map(x=>x.n)};
}finally{db.close()}};
const owners=shape==='large'?8:45;
const keys=Array.from({length:owners+1},(_,i)=>digest('work-'+i));
const body='value=7\n'.repeat(shape==='large'?768:250); // generated code only
function push(store,n,k) {
  const ref='entry'+n,record={ref,branch:ref,language:'python',title:'Нормы по ведомости',version:1};
  const actual=store.sourceTransaction(keys[k],true,db=>{
    db.put(record,{...record,code:body+'print('+n+')\n'});return n;
  });
  assert.equal(actual,n);
}
function verify(store,expected,n,k) {
  const val=store.sourceTransaction(keys[k],false,db=>db.get('entry'+n)?.code??'');
  assert.equal(val,expected?body+'print('+n+')\n':'');
}
const cfg={reuseMs:15000},at=Date.now()-30000,clock=()=>at;
const metrics={mode:'sourceTransaction',engines,steps,rows:[],seed:null,ok:false};
const output=path.join(base,'history-'+label+'.json');
assert(!(await readdir(base)).includes(path.basename(output)));
async function remove() {
  assert.equal(path.dirname(await realpath(tmp)),base);
  for(const name of await readdir(tmp)) {
    assert.match(name,/^(?:retained-code-v1|seed)\.sqlite(?:-(?:journal|wal|shm))?$/);
    await unlink(path.join(tmp,name));
  }
}
try{
  const publisher=prev(tmp,clock,cfg);
  // Generate the same encrypted rows using the previous writer.
  let index=0;
  for(let k=0;k<owners;k++){
    const count=owners===8||k===0?256:40+Number(k<=32);
    const wrote=publisher.sourceTransaction(keys[k],true,db=>{
      for(let i=0;i<count;i++){
        const n=index++,ref='entry'+n;
        db.put({ref,branch:ref,version:1},{ref,branch:ref,version:1,code:body+'print('+n+')\n'});
      }
      return count;
    });
    assert.equal(wrote,count);
  }
  publisher.close();
  metrics.seed=diag();
  assert.equal(metrics.seed.n,2048);
  await copyFile(path.join(tmp,file),seed);
  metrics.shape=shape;
  const seeded=path.join(base,'history-seed-'+label+'.sqlite');
  if(shape==='fixture'){
    assert(!((await readdir(base)).includes(path.basename(seeded))));
    await copyFile(seed,seeded);
    metrics.sha256=digest(await readFile(seeded));
    metrics.expires=at+604800000;
  }
  async function run(method,scope){
    await copyFile(seed,path.join(tmp,file));
    const t=(method==='old'?prev:next)(tmp,clock,cfg);
    const times=[];
    try {
      const start=performance.now();
      for(let j=0;j<steps;j++){
        const before=performance.now();
        push(t,2048+j,scope);
        times.push(performance.now()-before);
      }
      const elapsed=performance.now()-start;
      verify(t,false,0,0);verify(t,true,2047,owners-1);
      verify(t,true,2048+steps-1,scope);
      verify(t,false,2048+steps-1,scope===0?owners:0);
      verify(t,false,steps-1,0);verify(t,true,steps,0);
      const info=diag();
      assert.equal(info.n,2048);
      assert(info.bytes<=24*1024*1024&&info.scopes.every(x=>x<=256));
      return {elapsed,times,info};
    } finally {t.close()}
  }
  for(let i=0;i<pairs;i++) {
    const order=i%2?['new','old']:['old','new'];
    for (const scope of (i%4<2?[0,owners]:[owners,0])){
      const pair={scope,order,i};
      for(const method of order)pair[method]=await run(method,scope);
      assert.deepEqual(pair.old.info,pair.new.info);
      metrics.rows.push(pair);
    }
  }
  metrics.ok=true;
  for(const mode of [0,owners]){
    const median=v=>v.sort((a,b)=>a-b)[Math.floor(v.length/2)];
    const hs=metrics.rows.filter(row=>row.scope===mode);
    console.log('scope',mode,'sessions',hs.length,'batch',steps,'median',...['old','new'].map(k=>median(hs.map(r=>r[k].elapsed)).toFixed(2)));
  }
} finally {
  await writeFile(output,JSON.stringify(metrics),{flag:'wx'});
  await remove();await rmdir(tmp);
}
