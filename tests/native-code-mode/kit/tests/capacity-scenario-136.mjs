// Standalone synthetic pressure fixture. This cannot target a profile or an existing user's store.
// No copied jobs. The first job, archive and wave are real authenticated sentinels.
// All other seed blobs are opaque placeholders with the observed logical sizes.
import {readdirSync,mkdirSync,existsSync,realpathSync,readFileSync,statSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {resolve,join,dirname,basename} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const [step,folder,pluginArg,st,isFull]=process.argv.slice(2);
const t=Number(st),hard=isFull==='hard',hour=3600000,day=24*hour;
assert(Number.isSafeInteger(t)&&Math.abs(t-Date.now())<day);
assert(['incident','hard'].includes(isFull));
const session=resolve(folder);
assert.equal(realpathSync(session),session);
assert.equal(dirname(session),resolve(import.meta.dirname,'../work'));
assert.match(basename(session),/^pressure136-[a-z0-9]+$/);
assert.equal(readFileSync(join(session,'synthetic-only'),'ascii'),String(t));
const dir=join(session,'home','code-mode','native-tmp');
if(step==='seed'){
 assert(!existsSync(dir));mkdirSync(dir,{recursive:true});
}
assert.equal(realpathSync(dir),dir);
const plugin=resolve(pluginArg),[tag,...etc]=readdirSync(join(plugin,'native-releases'));
assert.equal(etc.length,0);assert.match(tag,/^native-[0-9a-f]{16}$/);
const {retainedOutput}=await import(pathToFileURL(join(plugin,'native-releases',tag,'native-retained-output.mjs')));
const scope='a'.repeat(64),other='b'.repeat(64),id='11111111-3333-4111-8111-000000000000',key='c'.repeat(48),wave='d'.repeat(32);
const oldTitle='Последний просмотр до нагрузки',bundle={revision:4,titles:[oldTitle,'Ранее дочитан вывод'],parts:[7,8]};
const short=Buffer.from('Предыдущий результат · 42'),long=Buffer.alloc(39000,71);
const config=[
 ['output','outputs',64,hard?67108864:319701],
 ['archive','archive_pages',10698,hard?134217728:134196513],
 ['view-wave','latest_waves',701,hard?4194304:4193660]
];
function use(store,fn){
 const path=join(dir,'retained-'+store+'-v1.sqlite');
 assert.equal(realpathSync(path),path);assert.equal(statSync(path).nlink,1);
 const d=new DatabaseSync(path);
 try{return fn(d)}finally{d.close()}
}
const stats=()=>config.map(([store,table])=>[store,use(store,d=>d.prepare('select count(*) as n,sum(length(body)) as bytes from '+table).get())]);
function hasSentinels(h){
 assert.deepEqual(h.get('job',scope,id).blocks[0],short);
 assert.equal(h.get('job',other,id),undefined);
 assert.equal(h.getJobArchive(scope,id).metadata.label,'before');
 assert.equal(h.getJobArchive(other,id),undefined);
 const piece=Buffer.alloc(26);
 assert.equal(h.readJobArchiveRange(scope,id,'stdout',32755,piece,t+day),piece.length);
 assert.deepEqual(piece,long.subarray(32755,32781));
 assert.deepEqual(h.getViewWave(wave,key),bundle);
 assert.equal(h.getViewWave('e'.repeat(32),key),undefined);
}
if(step==='seed'){
 const h=retainedOutput(dir,()=>t);
 assert(h.put('job',scope,id,t+hour,{label:'before'},[short,Buffer.alloc(0)]));
 assert(h.putJobArchive(scope,id,t+day,{label:'before'},[long,Buffer.alloc(0)]));
 assert(h.putViewWave(wave,key,t,bundle));h.close();
 const before=stats();
 for(const [i,[store,table,number,bytes]]of config.entries()){
   use(store,d=>{
     const {n,bytes:used}=before[i][1],entries=number-n,size=bytes-used;
     assert(entries>0&&size>entries);
     d.exec('BEGIN IMMEDIATE');
     try{
       // Simulate a populated legacy cache even if the seeding version is newer.
       if(store==='view-wave'&&d.prepare("select name from sqlite_master where name='wave_leases'").get())d.exec('DELETE FROM wave_leases');
       const insert=d.prepare('INSERT INTO '+table+' VALUES('+ (i===1?'?,?,?,':'?,?,')+'zeroblob(?))');
       for(let k=0;k<entries;k++){
         const name=k.toString(16).padStart(64,'0');
         const len=Math.floor(size/entries)+(k<size%entries?1:0);
         if(i===1)insert.run(name,k<3256?0:1,t+day,len);
         else insert.run(name,i===0?t+hour:t-2*day,len);
       }
       d.exec('COMMIT');
     }catch(e){d.exec('ROLLBACK');throw e}
   });
 }
 const measured=stats();
 for(const [i,[,,n,bytes]]of config.entries())assert.deepEqual({...measured[i][1]},{n,bytes});
 console.log(JSON.stringify({measured,tag}));
}else if(step==='read'||step==='expire'){
 const h=retainedOutput(dir);
 hasSentinels(h);
 const fresh='7'.repeat(32),titles=['Проверить таблицу','Получить итог работы'];
 const value={parts:[1,2],revision:3,titles,companions:[{index:0,text:'z'.repeat(2048)}]};
 const ok=h.putViewWave(fresh,key,t+1,value);
 h.close();
 const reopened=retainedOutput(dir);
 hasSentinels(reopened);
 if(ok)assert.deepEqual(reopened.getViewWave(fresh,key),value);
 reopened.close();
 const filled=stats();
 if(step==='read')console.log(JSON.stringify({ok,filled,oldOutput:true,oldArchive:true,oldTabs:true}));
 else{
   assert(ok);
   const later=t+day+600000;
   const expired=retainedOutput(dir,()=>later);
   assert.equal(expired.get('job',scope,id),undefined);
   assert.equal(expired.getJobArchive(scope,id),undefined);
   assert(expired.put('job',scope,id,later+hour,{label:'new'},[short,Buffer.alloc(0)]));
   assert(expired.putJobArchive(scope,id,later+day,{label:'new'},[long,Buffer.alloc(0)]));
   assert.equal(expired.getJobArchive(scope,id).metadata.label,'new');
   assert.deepEqual(expired.getViewWave(wave,key),bundle);
   expired.close();
   const released=stats();
   assert.equal(released[0][1].n,1);assert.equal(released[1][1].n,3);
   console.log(JSON.stringify({ok,filled,oldOutput:true,oldArchive:true,oldTabs:true,released}));
 }
}else throw Error('Unknown step');
