// The quota fast path must leave exactly the same ciphertext rows as the
// slow policy for each transaction, including after a different writer.
import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync,StatementSync} from 'node:sqlite';
import {createHash} from 'node:crypto';
import {mkdtempSync,realpathSync,readdirSync,unlinkSync,rmdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {resolve,dirname,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const root=resolve(process.env.NATIVE_TEST_PLUGIN??join(import.meta.dirname,'../plugins/native-code-mode'),'native-releases');
const [release]=readdirSync(root);
const {retainedOutput}=await import(pathToFileURL(join(root,release,'native-retained-output.mjs')));
const scopes=Array.from({length:12},(_,k)=>createHash('sha256').update(String(k)).digest('hex'));
const cap=24*1024*1024;
const day=86400000;
function temp(t){
  const base=realpathSync(tmpdir());
  const dir=mkdtempSync(join(base,'native-sources-'));
  const file=join(dir,'retained-code-v1.sqlite');
  let now=Date.now();
  const dbs=[];
  const open=()=>{
    const cache=retainedOutput(dir,()=>now,{reuseMs:10000});
    dbs.push(cache);
    return cache;
  };
  function sql(task){
    const db=new DatabaseSync(file);
    try{return task(db);}finally{db.close();}
  }
  function rows(){
    return sql(db=>db.prepare('SELECT seq,scope,expires,length(info)+length(body) AS bytes FROM source_versions ORDER BY seq').all());
  }
  const advance=inc=>now+=inc;
  t.after(()=>{
    for(const cache of dbs)cache.close();
    assert.equal(dirname(realpathSync(dir)),base);
    for(const f of readdirSync(dir)) {
      assert.match(f,/^retained-code-v1\.sqlite(?:-(?:journal|wal|shm))?$/);
      unlinkSync(join(dir,f));
    }
    rmdirSync(dir);
  });
  return {open,rows,sql,advance,now:()=>now};
}
function batch(client,owner,lo,n,size=64){
  const ok=client.sourceTransaction(scopes[owner],true,db=>{
    for(let i=lo;i<lo+n;i++) {
      const key='src'+i;
      db.put({ref:key,branch:key,title:'версия '+i},{ref:key,code:'a'.repeat(typeof size==='function'?size(i):size)});
    }
    return true;
  });
  assert.equal(ok,true);
}
const get=(db,owner,id)=>db.sourceTransaction(scopes[owner],false,t=>t.get('src'+id));
function compare(actual,expected){
  assert.deepEqual(actual.map(row=>row.seq),expected);
  assert(actual.length<=2048 && actual.reduce((s,i)=>s+i.bytes,0)<=cap);
  for(const scope of new Set(actual.map(r=>r.scope)))assert(actual.filter(x=>x.scope===scope).length<=256);
}

test('fast path skips byte scans only while the physical bound suffices',t=>{
  const {open,rows,sql}=temp(t),a=open(),b=open();
  let totals=0;
  const get=StatementSync.prototype.get;
  StatementSync.prototype.get=function(...args){
    if(/sum\(length\(body\)\+length\(info\)\)/i.test(this.sourceSQL))totals++;
    return Reflect.apply(get,this,args);
  };
  try {
    for(let k=0;k<8;k++)batch(k%2?a:b,k,256*k,256);
    batch(a,0,2048,5);
    batch(b,8,2053,13);
    batch(a,9,2066,7);
    assert.equal(totals,0);
    const current=rows();
    compare(current,Array.from({length:2048},(_,i)=>26+i));
    const objects=sql(db=>db.prepare("SELECT name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' ORDER BY name").all());
    assert.deepEqual(objects.map(x=>x.name),['source_alias_scope','source_alias_target','source_branch','source_expiry','source_heat','source_keys','source_losses','source_names','source_scope','source_versions']);
  } finally {StatementSync.prototype.get=get;}
});

test('per-owner eviction is independent of global order and oldest among different owners',t=>{
  const {open,rows}=temp(t),a=open(),b=open();
  const expected=new Map();
  for(let k=0;k<9;k++) {
    const count=k===8?64:256;
    batch(k%2?a:b,k,k*256,count);
    for(let i=0;i<count;i++)expected.set(k*256+i+1,k);
  }
  for(let i=0;i<64;i++)expected.delete(i+1);
  let seq=2112;
  for(const owner of [1,8,2,0,8,1,2,7,8,4,5,0]){
    const writer=seq%2?a:b;
    batch(writer,owner,seq,1);
    expected.set(++seq,owner);
    const owned=[...expected.keys()].filter(n=>expected.get(n)===owner);
    if(owned.length>256)expected.delete(owned[0]);
    if(expected.size>2048)expected.delete(expected.keys().next().value);
    compare(rows(),[...expected.keys()]);
    assert.equal(get(writer,owner,seq-1).ref,'src'+(seq-1));
    assert.equal(get(writer,(owner+1)%9,seq-1),undefined);
  }
});

test('near 24 MiB use the exact BLOB lengths and keep the maximal newest suffix',t=>{
  const {open,rows,sql,advance}=temp(t),a=open(),b=open();
  const lengths=[];
  let bytes=0;
  for(let i=0;i<34;i++){
    const n=782000+(i%3)*10273;
    batch(i%2?a:b,i%3,i,1,n);
    const actual=rows();
    const last=actual.at(-1);
    assert(last.bytes>=n);
    lengths.push(last);bytes+=last.bytes;
    while(bytes>cap)bytes-=lengths.shift().bytes;
    compare(actual,lengths.map(x=>x.seq));
    assert(last.seq===i+1);
  }
  assert(lengths.length<34);
  const logical=sql(db=>db.prepare('PRAGMA main.page_count').get().page_count*db.prepare('PRAGMA page_size').get().page_size);
  assert(logical>cap);
  advance(7*day);
  assert.equal(get(a,0,33),undefined);
  batch(b,0,34,1,33);
  compare(rows(),[35]);
  assert.equal(get(a,0,34).code,'a'.repeat(33));
});

test('the exact 24 MiB boundary and a one-byte overflow retain the expected prefix',t=>{
  const {open,rows}=temp(t),a=open();
  batch(a,0,100,1,0);
  const overhead=rows()[0].bytes;
  // All refs and labels in this loop have the same UTF-8 length.
  const width=cap/16-overhead;
  batch(a,0,101,15,width);
  batch(a,1,116,1,width-overhead);
  const full=rows();
  assert.equal(full.reduce((n,x)=>n+x.bytes,0),cap);
  compare(full,Array.from({length:17},(_,i)=>i+1));
  batch(a,1,117,1,1);
  const clipped=rows();
  compare(clipped,Array.from({length:16},(_,i)=>i+3));
});

test('rollback, expiry, a second writer, and a locked database do not publish phantom rows',t=>{
  const {open,rows,sql,advance}=temp(t),a=open(),b=open();
  batch(a,1,1,20);advance(day);batch(b,2,30,10);
  const before=rows();
  assert.equal(a.sourceTransaction(scopes[1],true,db=>{
    db.put({ref:'partial',branch:'partial'},{ref:'partial',code:'ignored'});
    throw Error('transaction interrupted');
  }),undefined);
  assert.deepEqual(rows(),before);
  sql(db=>{
    db.exec('BEGIN IMMEDIATE');
    try {assert.equal(b.sourceTransaction(scopes[1],true,()=>true),undefined);}
    finally {db.exec('ROLLBACK');}
  });
  assert.deepEqual(rows(),before);
  advance(6*day);
  batch(a,2,80,1);
  compare(rows(),Array.from({length:11},(_,i)=>21+i));
  assert.equal(get(b,1,1),undefined);
  assert.equal(get(b,2,80).ref,'src80');
});
