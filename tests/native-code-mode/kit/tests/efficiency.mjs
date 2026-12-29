// Native 1.0.15. No model, MCP host, desktop or production profile needed.
import assert from 'node:assert/strict';
import test from 'node:test';
import os from 'node:os';
import path from 'node:path';
import {mkdtemp,readdir,rm,link,unlink,writeFile} from 'node:fs/promises';
import {setTimeout as delay} from 'node:timers/promises';
import {pathToFileURL} from 'node:url';
import {randomUUID} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
const root=path.resolve(process.env.NATIVE_TEST_PLUGIN||path.join(import.meta.dirname,'../plugins/native-code-mode'));
const dirs=await readdir(path.join(root,'native-releases'));
assert.equal(dirs.length,1);
const mod=name=>import(pathToFileURL(path.join(root,'native-releases',dirs[0],name+'.mjs')));
const {createLanguageSessions}=await mod('native-language-sessions');
const {retainedOutput}=await mod('native-retained-output');
const {codeBlock,codeFromRawRevision,formatJsonLayout,outputLanguage}=await mod('native-raw-view');
const {powerShellFileDiagnostic}=await mod('native-execution');
const {usesNativeWidgets,localRuntimeInfo}=await mod('agent-permissions');
const owner='1'.repeat(64);
const other='2'.repeat(64);
const session=[owner,'python',String.raw`C:\Tools\python.exe`,String.raw`C:\Work`,'one'];
const allocate=()=>createLanguageSessions(()=>{throw Error('Unexpected kernel startup')});
test('admission is FIFO even if late preparation would finish first',async()=>{
  const s=allocate();
  const accepted=[];
  const submitted=Array.from({length:64},async(_,i)=>{
    const release=await s.acquireDispatch(...session);
    try{
      if(!i)await delay(15);
      accepted.push(i);
      if(i===5)throw Error('preparation failed');
    }finally{release()}
  });
  const resolved=await Promise.allSettled(submitted);
  assert.equal(resolved.filter(x=>x.status==='rejected').length,1);
  assert.equal(resolved[5].reason.message,'preparation failed');
  assert.deepEqual(accepted,Array.from({length:64},(_,i)=>i));
});
test('a pending dispatch does not block a separate thread, language, environment, folder or session',async()=>{
  const s=allocate();
  const release=await s.acquireDispatch(...session);
  const observed=[];
  const take=(args,i)=>s.acquireDispatch(...args).then(done=>{observed.push(i);done()});
  const same=take(session.with(2,session[2].replace('C:', 'c:')),6);
  await Promise.all([other,'bun','Other.exe','Other','two'].map((value,i)=>take(session.with(i,value),i)));
  assert.deepEqual(observed,[0,1,2,3,4]);
  release();await same;
  assert.equal(observed.at(-1),6);
});
test('a stale release callback cannot clear its successor',async()=>{
  const s=allocate();
  const first=await s.acquireDispatch(...session);
  const middle=s.acquireDispatch(...session);
  first();
  const second=await middle;
  first();
  let entered=false;
  const next=s.acquireDispatch(...session).then(exit=>{entered=true;exit()});
  await delay(1);
  assert.equal(entered,false);
  second();await next;
  assert(entered);
});
test('only the explicitly linked source of this RAW result can back a revision',()=>{
  for(const language of ['javascript','typescript','python','powershell','bun','r','c','rust','sql']){
    for(const code of ['','print(42)','\uFEFFтекст\r\n','name="🚀"\n\n','\x60\x60\x60\x60\n1\n\x60\x60\x60\x60','a\r']){
      const raw={source:codeBlock(code,language)};
      const ref={language,from_raw:true,units:code.length};
      assert.equal(codeFromRawRevision(ref,raw),code);
      assert.equal(codeFromRawRevision(ref,{...raw,source:raw.source+'x'}),undefined);
      assert.equal(codeFromRawRevision({...ref,language:'other'},raw),undefined);
      assert.equal(codeFromRawRevision({...ref,units:-1},raw),undefined);
      assert.equal(codeFromRawRevision({...ref,from_raw:false},raw),undefined);
      assert.equal(codeFromRawRevision(ref,{output:raw.source}),undefined);
    }
  }
});
test('record layout preserves long numbers, duplicate keys, escapes and quoted symbols',()=>{
  const record=String.raw`{"m":3.1400,"m":9111222333444555666,"m":"\u263a","q":"x,[] {} \"","e":2.100e+3}`;
  const data='['+Array(1300).fill(record).join(',')+']';
  for(const json of [data,'{"rows":'+data+',"more":{"id":1}}']){
    const formatted=formatJsonLayout(json,json.length*3,json.length*3,false,true);
    const tokens=x=>x.match(/"(?:[^"\\]|\\.)*"|[^\s]/gu);
    assert.deepEqual(tokens(formatted),tokens(json));
    assert.equal(formatted.split('\n').filter(v=>v.includes('3.1400')).length,1300);
    const preview=formatJsonLayout(json,json.length*3,1024,false,true);
    assert(formatted.startsWith(preview) && preview.length<formatted.length);
    assert.equal(outputLanguage(json),'json');
    assert.equal(formatJsonLayout(json),json);
  }
  for(const source of ['{"k":1','x=12','[1,invalid]','['.repeat(65)+'1'+']'.repeat(65)])
    assert.equal(formatJsonLayout(source,2000,2000,false,true),source);
});
test('PowerShell diagnostic needs an exact, localized first-line match',()=>{
  for(const text of ['Requested registry access is not allowed.','Запрошенный доступ к реестру запрещён.'])
    assert.equal(powerShellFileDiagnostic('\x1b[31m'+text+'\x1b[0m\r\nstack').code,'powershell_registry_access');
  for(const text of ['AuthorizationManager check failed.', 'Ошибка при проверке AuthorizationManager.'])
    assert.equal(powerShellFileDiagnostic(text).code,'powershell_authorization_check');
  for(const text of [null,'','other\nAuthorizationManager check failed.','AuthorizationManager check failed again','тест'])
    assert.equal(powerShellFileDiagnostic(text),undefined);
});
test('default transport keeps host widgets and uses the advertised live limits',()=>{
  assert.equal(usesNativeWidgets(),true);
  const info=localRuntimeInfo(['python','bun'],111,123000);
  assert.deepEqual([info.widgets,info.permissions,info.routes,info.maxWaitMs,info.sessionIdleSeconds],
    [true,'host',['python','bun'],111,123]);
});
async function fixture(run){
  const root=await mkdtemp(path.join(os.tmpdir(),'native-output-test-'));
  let now=120000;
  const open=()=>retainedOutput(root,()=>now,{reuseMs:40});
  const store=open();
  try{await run(store,root,path.join(root,'retained-output-v1.sqlite'),amount=>now+=amount,open)}
  finally{store.close();await rm(root,{recursive:true,force:true})}
}
const write=(store,k,options)=>store.put('job',owner,k,180000,{value:42},[Buffer.from('тест')],options);
test('cached SQLite connections preserve scope, expiry and cold reopening',()=>fixture(async(store,root,file,advance,open)=>{
  const key=randomUUID();
  assert(write(store,key));
  assert(!write(store,key));
  assert.equal(store.get('job',other,key),undefined);
  assert.equal(store.get('job',owner,key).blocks[0].toString(),'тест');
  await delay(55);
  assert.equal(store.get('job',owner,key).metadata.value,42);
  store.close();
  const reopened=open();
  try{
    assert.equal(reopened.get('job',owner,key).metadata.value,42);
    advance(60000);
    assert.equal(reopened.get('job',owner,key),undefined);
  }finally{reopened.close()}
}));
test('warm handles still validate file identity and SQLite sidecars before use',()=>fixture(async(store,root,file)=>{
  const key=randomUUID();
  assert(write(store,key));
  const alias=path.join(root,'another-name');
  await link(file,alias);
  try{assert.equal(store.get('job',owner,key),undefined)}finally{await unlink(alias)}
  assert.equal(store.get('job',owner,key).metadata.value,42);
  await writeFile(alias,'');
  const journal=file+'-journal';
  await link(alias,journal);
  try{assert.equal(write(store,randomUUID()),false)}finally{await unlink(journal)}
  assert.equal(store.get('job',owner,key).metadata.value,42);
}));
test('a write lock is visible to the caller and a subsequent write succeeds',()=>fixture(async(store,root,file)=>{
  assert(write(store,randomUUID()));
  const second=new DatabaseSync(file);
  const busyStores=new Set();
  const k=randomUUID();
  try{
    second.exec('BEGIN IMMEDIATE;');
    assert(!write(store,k,{busyStores}));
    assert(busyStores.has('output'));
    assert(!write(store,k,{busyStores}));
    second.exec('ROLLBACK;');
    assert(write(store,k,{busyStores}));
    assert.equal(store.get('job',owner,k).metadata.value,42);
  }finally{second.close()}
}));
test('a failed edit transaction has no partial version and never poisons the following edit',()=>fixture(async store=>{
  const info={branch:'b',ref:'r1'};
  const v={code:'x=1'};
  const read=scope=>store.sourceTransaction(scope,false,api=>api.get('r1'));
  assert.equal(store.sourceTransaction(owner,true,api=>{api.put(info,v);throw Error('stop')}),undefined);
  assert.equal(read(owner),undefined);
  assert.equal(store.sourceTransaction(owner,true,api=>{api.put(info,v);return true}),true);
  assert.deepEqual(read(owner),v);
  assert.equal(read(other),undefined);
}));
