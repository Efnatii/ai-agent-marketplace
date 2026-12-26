import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {randomUUID} from 'node:crypto';
import {mkdtemp,readdir,realpath,rmdir,unlink} from 'node:fs/promises';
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
const tables = file=>inspect(file,db=>db.prepare("SELECT name FROM sqlite_schema WHERE type='table' ORDER BY name").all().map(r=>r.name));
const healthy=file=>inspect(file,db=>assert.equal(db.prepare('PRAGMA quick_check').get().quick_check,'ok'));
test('first oversized original rolls back all pages and immediately accepts the corrected size',()=>fixture(({open,file,now})=>{
  const s=open(3000),id=makeId(),deadline=now()+60000;
  const path=file('report-original');
  // Payload alone fits the minimum. Additional pages and view provenance cannot fit.
  assert.equal(put(s,id,deadline,'report',Buffer.alloc(4*MiB-10000,97),scope,{source:'q'.repeat(20000)}),false);
  const initialTables=tables(path);
  assert.ok(put(s,id,deadline,'report','retry'), 'The very first retry must work on the same connection');
  assert.deepEqual(initialTables,[]);
  assert.equal(tally(path)[1],1);
  assert.equal(s.getArchive(scope,id,0).text,'retry');
  assert.equal(s.getArchive(other,id,0),undefined);
  healthy(path);
}));
test('truncated first write leaves no half-created store and retry restores exact bytes',()=>fixture(({open,file,now})=>{
  const s=open(),id=randomUUID(),until=now()+day;
  const pieces=[['stdout',0,Buffer.alloc(32768,49)],['stdout',32768,Buffer.from('A')],['stderr',0,Buffer.from('ё')]];
  const meta={streams:{stdout:{bytes:32769},stderr:{bytes:2}}};
  assert.equal(s.putJobPages(scope,id,until,meta,pieces.slice(0,-1)),false);
  assert.deepEqual(tables(file()),[]);
  assert.equal(s.putJobPages(scope,id,until,meta,pieces),true);
  const reader=open(0),buf=Buffer.alloc(2);
  assert.equal(reader.readJobArchiveRange(scope,id,'stdout',32767,buf,until),2);
  assert.equal(buf.toString(),'1A');
  assert.equal(reader.readJobArchiveRange(scope,id,'stderr',0,buf,until),2);
  assert.equal(buf.toString(),'ё');
  assert.equal(reader.readJobArchiveRange(other,id,'stderr',0,buf,until),0);
  assert.deepEqual(tables(file()),['archive_pages','archive_raw']);
  healthy(file());
}));
test('a setup failure on the second DDL statement releases the lock and preserves pre-existing data',()=>fixture(({open,file,now})=>{
  const s=open(),id=randomUUID(),until=now()+day,path=file(),blocks=[Buffer.from('first'),Buffer.alloc(0)];
  inspect(path,db=>db.exec("CREATE TABLE prior(value TEXT); INSERT INTO prior VALUES('keep'); CREATE INDEX archive_raw ON prior(value);"));
  assert.equal(s.putJobArchive(scope,id,until,{},blocks),false);
  assert.deepEqual(tables(path),['prior']);
  inspect(path,db=>{
    assert.equal(db.prepare('SELECT value FROM prior').get().value,'keep');
    db.exec('DROP INDEX archive_raw');
  });
  assert(s.putJobArchive(scope,id,until,{},blocks));
  assert.equal(tally(path)[1],1);
  healthy(path);
}));
