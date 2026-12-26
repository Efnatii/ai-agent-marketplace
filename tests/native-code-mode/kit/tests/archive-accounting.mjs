// No production profile is accessed. Exercise all archive variants, including older SQLite writers.
import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync,StatementSync} from 'node:sqlite';
import {randomUUID} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {mkdtemp,readdir,realpath,rmdir,unlink} from 'node:fs/promises';
import {setTimeout as sleep} from 'node:timers/promises';
import {pathToFileURL} from 'node:url';
import os from 'node:os';
import path from 'node:path';

const plugin=path.resolve(process.env.NATIVE_TEST_PLUGIN ?? path.join(import.meta.dirname,'../plugins/native-code-mode'));
const versions=path.join(plugin,'native-releases');
const engines=await readdir(versions);
assert.equal(engines.length,1);
const url=pathToFileURL(path.join(versions,engines[0],'native-retained-output.mjs'));
const {retainedOutput}=await import(url.href);
const scope='a'.repeat(64), other='b'.repeat(64);
const viewer={thread:randomUUID(),key:'e'.repeat(48)};
const makeId=()=> 'report-'+randomUUID().replaceAll('-','');
const day=86400000, MiB=1024*1024;
function put(s,id,expires,mode='archive',bytes='пример',authority=scope,extra={}){
  return s.putArchive(authority,id,expires,Buffer.from(bytes),'Сверка','',viewer,
    {source:'print(42)',language:'python',historyOnly:mode==='history',original:mode==='report',...extra});
}
function inspect(file,fn){
  const db=new DatabaseSync(file,{allowExtension:false});
  try { return fn(db); } finally {db.close();}
}
function tally(file){
  return inspect(file,db=>Array.from(db.prepare('SELECT count(*),count(*) FILTER(WHERE offset=0),coalesce(sum(length(body)),0),(SELECT count(*) FROM archive_raw) FROM archive_pages').all()
    .flatMap(row=>Object.values(row))));
}
async function fixture(run){
  const tmp=await realpath(os.tmpdir());
  const dir=await mkdtemp(path.join(tmp,'native-accounting-'));
  const sessions=[];
  let time=Date.now();
  const open=(reuseMs=1500)=>{
    const store=retainedOutput(dir,()=>time,{reuseMs});
    sessions.push(store);
    return store;
  };
  const file=(kind='archive')=>path.join(dir,'retained-'+kind+'-v1.sqlite');
  try {
    await run({open,file,dir,now:()=>time,advance:n=>time+=n});
  } finally {
    for(const store of sessions)store.close();
    assert.equal(path.dirname(await realpath(dir)),tmp);
    for(const f of await readdir(dir)){
      assert.match(f,/^retained-[a-z-]+-v1\.sqlite(?:-(journal|shm|wal))?$/);
      await unlink(path.join(dir,f));
    }
    await rmdir(dir);
  }
}
test('one warm scan for 96 writes, no additional SQL state or schema',()=>fixture(({open,now,file})=>{
  const s=open(15000);
  let scans=0;
  const get=StatementSync.prototype.get;
  StatementSync.prototype.get=function(...args){
    if(/sum\(length\(body\)\)/i.test(this.sourceSQL))scans++;
    return Reflect.apply(get,this,args);
  };
  try{
    for(let i=0;i<96;i++)assert(put(s,makeId(),now()+day));
    assert.equal(scans,1);
  }finally{StatementSync.prototype.get=get;}
  const [pages,entries,,idx]=tally(file());
  assert.deepEqual([pages,entries,idx],[288,96,96]);
  const objects=inspect(file(),db=>db.prepare("SELECT name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' ORDER BY name").all());
  assert.deepEqual(objects.map(x=>x.name),['archive_pages','archive_raw']);
}));
test('a history at capacity counts entries, excluding grants, raw views and continuation pages',()=>fixture(({open,now,advance,file})=>{
  const s=open();
  const gone=makeId();
  assert(put(s,gone,now()+4,'history'));
  for(let i=1;i<16;i++)assert(put(s,makeId(),now()+12000,'history'));
  assert.equal(put(s,makeId(),now()+12455,'history'),false);
  const data=tally(file('history'));
  assert.deepEqual([data[0],data[1],data[3]],[48,16,16]);
  advance(4);
  assert(put(s,makeId(),now()+12000,'history'));
  assert.equal(s.getArchiveForCard(viewer.thread,viewer.key,gone,0),undefined);
  assert.equal(s.recentRaw(scope).length,16);
  assert.equal(s.recentRaw(other).length,0);
}));
test('a second owner on the same database cannot oversubscribe or see the other 15 records',()=>fixture(({open,now,advance,file})=>{
  const one=open(),two=open();
  const first=makeId();
  assert(put(one,first,now()+150,'history'));
  for(let i=1;i<16;i++)assert(put(two,makeId(),now()+500,'history','б',other));
  assert.equal(put(one,makeId(),now()+400,'history'),false);
  assert.equal(tally(file('history'))[1],16);
  assert.equal(two.getArchiveGrant(other,first),undefined);
  assert.equal(one.recentRaw(scope).length,1);
  advance(150);
  assert(put(two,makeId(),now()+500,'history','в',other));
  assert.equal(put(one,makeId(),now()+500,'history'),false);
  assert.equal(two.recentRaw(other).length,16);
}));
test('expiry of an earlier deadline added later and raw-index-only expiry both invalidate',()=>fixture(({open,now,file,advance})=>{
  const s=open();
  const a=makeId(),b=makeId();
  assert(put(s,a,now()+1500));assert(put(s,b,now()+40));
  advance(40);
  assert(put(s,makeId(),now()+1500));
  assert.equal(tally(file())[1],2);
  assert.equal(s.getArchive(scope,b,0),undefined);
  assert.equal(s.getArchive(scope,a,0).text,'пример');
  inspect(file(),db=>db.prepare('INSERT INTO archive_raw VALUES(?,?,?)').run('old','old',now()+20));
  assert(put(s,makeId(),now()+1500));
  assert.equal(tally(file())[3],4);
  advance(20);
  assert(put(s,makeId(),now()+1500));
  assert.equal(tally(file())[3],4);
}));
test('new child process fills remaining report quota, restores space and respects 16 KiB pages',()=>fixture(({open,now,file})=>{
  const s=open(),id=makeId(),body='a'.repeat(16383)+'я'.repeat(2000);
  assert(put(s,id,now()+36000,'report',body));
  const fp=file('report-original');
  const t=tally(fp);
  assert.deepEqual([t[0],t[1],t[3]],[4,1,1]);
  const first=s.getArchive(scope,id,0),last=s.getArchive(scope,id,first.next_offset);
  assert.equal(first.text+last.text,body);
  assert.equal(first.next_offset,16383);
  assert.equal(s.getArchive(other,id,0),undefined);
  const child=spawnSync(process.execPath,['--input-type=module','-e',[
    "import {DatabaseSync} from 'node:sqlite'",
    "const db=new DatabaseSync(process.argv[1])",
    "db.prepare(\"INSERT INTO archive_pages VALUES('external',0,?,zeroblob(?))\").run(+process.argv[2],+process.argv[3])",
    "db.close()"].join(';\n'),fp,String(now()+1000),String(4*MiB-t[2]-8000)],
    {windowsHide:true,shell:false,encoding:'utf8',timeout:8000});
  assert.equal(child.status,0,child.stderr);
  assert.equal(put(s,makeId(),now()+3000,'report'),false);
  assert.equal(tally(fp)[2],4*MiB-8000);
  inspect(fp,db=>db.exec("DELETE FROM archive_pages WHERE name='external'"));
  assert(put(s,makeId(),now()+3000,'report'));
  assert.equal(tally(fp)[1],2);
}));
test('rollback after an early page insert leaves the exact previous quota and can retry',()=>fixture(({open,now,file})=>{
  const s=open(),before=makeId(),failed=makeId();
  assert(put(s,before,now()+60000,'report','keep'));
  const fp=file('report-original');
  const t=tally(fp);
  inspect(fp,db=>db.prepare("INSERT INTO archive_pages VALUES('fill',0,?,zeroblob(?))").run(now()+30000,4*MiB-t[2]-22000));
  const prev=tally(fp);
  assert.equal(put(s,failed,now()+20000,'report','x'.repeat(9000),scope,{source:'a'.repeat(17000)}),false);
  assert.deepEqual(tally(fp),prev);
  assert.equal(s.getArchive(scope,failed,0),undefined);
  assert.equal(s.getArchive(scope,before,0).text,'keep');
  assert(put(s,failed,now()+20000,'report','retry'));
  assert.equal(s.getArchive(scope,failed,0).text,'retry');
  assert.equal(tally(fp)[1],prev[1]+1);
}));
test('per-stream ranges, card ownership, grants and zero-byte jobs count correctly',()=>fixture(({open,now,file})=>{
  const s=open(),id=randomUUID(),until=now()+day;
  const b1=Buffer.alloc(32768*2+17,5),b2=Buffer.alloc(32768+11,8);
  assert(s.putJobArchive(scope,id,until,{n:1},[b1,b2]));
  assert(s.putJobCard(viewer.thread,viewer.key,id,scope,until));
  assert(s.putJobArchive(scope,randomUUID(),until,{n:2},[Buffer.alloc(0),Buffer.alloc(0)]));
  assert.equal(s.getJobCard(viewer.thread,viewer.key,id),scope);
  assert.equal(s.getJobCard(viewer.thread,'6'.repeat(48),id),undefined);
  for(const [stream,ref] of [['stdout',b1],['stderr',b2]]){
    const target=Buffer.alloc(15);
    assert.equal(s.readJobArchiveRange(scope,id,stream,32761,target,until),15);
    assert.deepEqual(target,ref.subarray(32761,32776));
    assert.equal(s.readJobArchiveRange(other,id,stream,32761,target,until),0);
  }
  assert.equal(s.getJobArchive(scope,id).metadata.n,1);
  assert.equal(s.getJobArchive(other,id),undefined);
  assert.equal(tally(file())[1],2);
}));
test('concurrent lock, rollback and unique conflict leave the store reusable',()=>fixture(({open,now,file})=>{
  const s=open(),id=makeId(),next=makeId();
  assert(put(s,id,now()+10000));
  const before=tally(file());
  inspect(file(),db=>{
    db.exec('BEGIN IMMEDIATE');
    try{assert.equal(put(s,next,now()+10000),false);}finally{db.exec('ROLLBACK');}
  });
  assert.equal(put(s,id,now()+10000),false);
  assert.deepEqual(tally(file()),before);
  assert(put(s,next,now()+10000));
  assert.equal(tally(file())[1],2);
}));
test('a clean idle reopen and non-reused connections agree at the expiry boundary',()=>fixture(async({open,now,file,advance})=>{
  const a=open(10),id=makeId(),b=open(0);
  assert(put(a,id,now()+300));
  await sleep(45);
  assert.equal(b.getArchive(scope,id,0).text,'пример');
  assert(put(b,makeId(),now()+900));
  assert.equal(a.getArchive(scope,id,0).text,'пример');
  advance(300);
  assert.equal(a.getArchive(scope,id,0),undefined);
  assert(put(a,makeId(),now()+600));
  assert.equal(tally(file())[1],2);
}));
test('triggers that add extra local writes invalidate the total on that connection',()=>fixture(({open,now,file})=>{
  const s=open();
  assert(put(s,makeId(),now()+12000,'report'));
  const fp=file('report-original');
  const used=tally(fp)[2];
  inspect(fp,db=>db.exec("CREATE TRIGGER extras AFTER INSERT ON archive_raw WHEN NOT EXISTS (SELECT 1 FROM archive_pages WHERE name='local') BEGIN INSERT INTO archive_pages VALUES ('local',0,NEW.expires,zeroblob("+(4*MiB-used-8200)+")); END;"));
  assert(put(s,makeId(),now()+12000,'report'));
  assert.equal(put(s,makeId(),now()+12000,'report'),false);
  assert.equal(tally(fp)[1],3);
  assert(tally(fp)[2]<=4*MiB);
}));
test('disk I/O failure before commit preserves prior bytes and detects retry',()=>fixture(({open,now,file})=>{
  const s=open(),id=makeId(),next=makeId();
  assert(put(s,id,now()+4000,'report','retained'));
  const fp=file('report-original');
  const old=tally(fp);
  // SQLITE_FULL from SQLite itself with a deliberately tiny max_page_count in this process.
  const exec=DatabaseSync.prototype.exec;
  let full=false;
  DatabaseSync.prototype.exec=function(sql){
    if(sql==='BEGIN IMMEDIATE;')Reflect.apply(exec,this,['PRAGMA max_page_count=8']);
    return Reflect.apply(exec,this,[sql]);
  };
  const run=StatementSync.prototype.run;
  StatementSync.prototype.run=function(...args){
    try{return Reflect.apply(run,this,args);}catch(e){if((e.errcode&255)===13)full=true;throw e;}
  };
  try{assert.equal(put(s,next,now()+4000,'report','q'.repeat(100000)),false);}
  finally{DatabaseSync.prototype.exec=exec; StatementSync.prototype.run=run;}
  assert(full);
  assert.deepEqual(tally(fp),old);
  assert.equal(s.getArchive(scope,id,0).text,'retained');
  assert(put(s,next,now()+4000,'report','retry'));
  assert.equal(s.getArchive(scope,next,0).text,'retry');
}));
