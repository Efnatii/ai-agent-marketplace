// The controlled transport checks lifecycle and ownership only. Run
// project_batch153.py for the independent, real sandbox/metadata path.
import {strict as assert} from 'node:assert';
import {test} from 'node:test';
import {EventEmitter,once} from 'node:events';
import {PassThrough} from 'node:stream';
import {setTimeout as delay} from 'node:timers/promises';
import {readdir} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const plugin=process.env.NATIVE_TEST_PLUGIN||process.argv[import.meta.filename.endsWith('.mjs')?2:1]||path.resolve(import.meta.dirname,'../plugins/native-code-mode');
const dir=path.join(plugin,'native-releases'),[tag]=await readdir(dir);
const {nativeExecution}=await import(pathToFileURL(path.join(dir,tag,'native-execution.mjs')));
const auth={state:{permissionProfile:{type:'managed'},sandboxCwd:process.cwd()},launcher:process.execPath,
  cwd:process.cwd(),thread:'one',scope:'full',sessionScope:'alpha'};
const packet={root:'test',queries:[{query:'abc'}]};
function transport(){
  const children=[];
  const service=nativeExecution({configured:{js:process.execPath},launch(cmd,argv,opts){
    assert.equal(argv[0],'sandbox');
    assert.ok(argv.includes('--sandbox-state-json'));
    assert.equal(opts.shell,false);
    const child=new EventEmitter();
    children.push(child);
    child.argv=argv; child.seen=[];
    for(const n of ['stdin','stdout','stderr'])child[n]=new PassThrough();
    child.persistent=argv.at(-1)==='--metadata-session';
    child.reply=(v,split=0)=>{
      const buf=Buffer.from(JSON.stringify(v)+'\n');
      if(split)child.stdout.write(buf.subarray(0,split));
      child.stdout.write(buf.subarray(split));
      if(!child.persistent)child.emit('close',0);
    };
    child.stdin.on('data',b=>{child.seen.push(JSON.parse(b));child.emit('request')});
    child.stdin.once('finish',()=>{child.ended=true;child.emit('close',0)});
    return child;
  }});
  async function until(ok){
    for(let i=0;i<300&&!ok();i++)await delay(5);
    assert.ok(ok());
  }
  async function answer(owner,out){
    const n=children.reduce((a,c)=>a+c.seen.length,0);
    const task=service.inspectEnvironment(owner,packet);
    await until(()=>children.reduce((a,c)=>a+c.seen.length,0)>n);
    children.at(-1).reply(out,3);
    return task;
  }
  return {children,service,answer,until};
}
test('Every call sends a fresh request, even for the same directory. Split UTF-8 remains intact.',async()=>{
  const {service,children,answer}=transport();
  try{
    assert.equal(await answer(auth,'Смета'),'Смета');
    assert.equal(await answer(structuredClone(auth),'Изменение'),'Изменение');
    assert.equal(children.length,1);
    assert.deepEqual(children[0].seen,[packet,packet]);
  }finally{await service.close()}
  assert.ok(children.every(c=>c.ended));
});
test('Thread, session, authority, effective rights, launcher and working directory have independent reader lifetimes',async()=>{
  const {service,children,answer}=transport();
  try{
    let a=auth;
    for(const change of [{},{thread:'other'},{sessionScope:'beta'},{scope:'different'},
        {state:{permissionProfile:{type:'managed',revision:2}}},{launcher:process.execPath+'.other'},{cwd:path.dirname(process.cwd())+'/other'}]){
      a={...a,...change};
      await answer(a,'ok');
    }
    assert.equal(children.length,7);
    assert.equal(children.filter(c=>c.ended).length,6);
  }finally{await service.close()}
});
test('Simultaneous lookups never mix replies. Separate source and write paths are never kept alive.',async()=>{
  const {service,children,until}=transport();
  try{
    const first=service.inspectEnvironment(auth,packet);
    await until(()=>children[0]?.seen.length);
    const second=service.inspectEnvironment(auth,{...packet,root:'another'});
    await until(()=>children[1]?.seen.length);
    assert.ok(children[0].persistent&&!children[1].persistent);
    children[1].reply('b'); children[0].reply('a');
    assert.deepEqual(await Promise.all([first,second]),['a','b']);
    for(const name of ['readSourceFile','writeSourceFile']){
      const old=children.length;
      const t=service[name](auth,{});
      await until(()=>children[old]?.seen.length);
      assert.ok(!children[old].persistent); children[old].reply({ok:true}); await t;
    }
  }finally{await service.close()}
});
test('Denial is returned exactly once. Invalid frames retire the reader and are never replayed.',async()=>{
  const {service,children,answer,until}=transport();
  try{
    await assert.rejects(answer(auth,null));
    assert.equal(children.length,1);
    const request=service.inspectEnvironment(auth,packet);
    await until(()=>children[0].seen.length===2);
    children[0].stdout.write('{}\n{}\n');
    await assert.rejects(request);
    assert.equal(children.length,1);
    assert.equal(await answer(auth,'ok'),'ok');
    assert.equal(children.length,2);
    assert.equal(children[1].seen.length,1);
  }finally{await service.close()}
});
test('Oversized requests have no side effects. Oversized responses cannot spill into another query.',async()=>{
  const {service,children,answer,until}=transport();
  try{
    await assert.rejects(service.inspectEnvironment(auth,{root:'z'.repeat(49154)}));
    assert.equal(children.length,0);
    const task=service.inspectEnvironment(auth,packet);
    await until(()=>children[0]?.seen.length);
    children[0].stdout.write(Buffer.alloc(66000));
    await assert.rejects(task);
    assert.equal(await answer(auth,'ready'),'ready');
  }finally{await service.close()}
});
test('Idle reader closes and a new call gets its own process',async t=>{
  t.mock.timers.enable({apis:['setTimeout']});
  const {service,children,answer}=transport();
  try{
    await answer(auth,'ok');
    t.mock.timers.tick(7999);
    assert.equal(children[0].ended,undefined);
    const retired=once(children[0],'close');
    t.mock.timers.tick(1);
    await retired;
    assert.equal(children[0].ended,true);
    await answer(auth,'ok');
    assert.equal(children.length,2);
  }finally{await service.close()}
});

test('Simple requests may skip package ranking, but exclusions, explicit paths and ambiguous languages cannot',async()=>{
  const {recommend}=await import(pathToFileURL(path.join(dir,tag,'native-operation-help.mjs')));
  const common=new Map([
    ['PowerShell Get-Item','powershell'],['pwsh Test-Path','powershell'],['Выполнить Python','python'],
    ['TypeScript','bun'],['Run JavaScript in Bun','bun'],['JavaScript in Node.js','node']
  ]);
  for(const [query,language]of common){
    const value=recommend({},{query});
    assert.equal(value.runtime?.language,language,query);
    assert.equal(value.runtime.source_type,query==='TypeScript'?'typescript':undefined);
  }
  for(const query of ['не запускай Python','PowerShell Read-Only','Python или Node','Run foo.ts',
     'Прочитать x.py как текст','Python, установи пакет','Поясни, что такое PowerShell','PowerShell Get-Item с ошибкой',
     'PowerShell Get-Help -Full','TypeScript in Node','sample: Node.js','node.js из архива']){
    assert.equal(recommend({},{query}).runtime,undefined,query);
  }
  assert.equal(recommend({},{query:'Python',language:'node'}).runtime,undefined);
  assert.equal(recommend({},{query:'Только объясни, как запустить R'}).route.route,'answer');
});

