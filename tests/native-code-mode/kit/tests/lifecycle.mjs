import {test} from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
const releases=path.resolve(import.meta.dirname,'../plugins/native-code-mode/native-releases');
const [version]=await readdir(releases);
const load=name=>import(pathToFileURL(path.join(releases,version,name+'.mjs')));
const {latestExecutionViews}=await load('native-latest-view');
const {executionViewScope}=await load('native-raw-view');
const {refusedBeforeExecution}=await load('native-node-supervisor');
const {IDLE_MS}=await load('native-language-sessions');
const {residentCapacity,CONNECTION_CAPACITY}=await load('native-language-sessions');
test('Warm sessions are separate from job slots and respect memory pressure',()=>{
  const GiB=1024**3;
  assert.equal(CONNECTION_CAPACITY,32);
  assert.equal(residentCapacity(38*GiB,11*GiB),76);
  for (const free of [NaN,0,2*GiB,3*GiB])assert.equal(residentCapacity(38*GiB,free),32);
  assert.equal(residentCapacity(16*GiB,8*GiB),32);
});
const {createValueStore}=await load('native-shared-values');
const {encodeValue, decodeValue, bindNativeExchange}=await load('native-value-codec');
test('Typed exchange rejects ambiguity, accessors, hidden data and invalid frames',()=>{
  const self={};self.item=self;
  let touched=0;
  for(const v of [self,NaN,Infinity,Number.MAX_SAFE_INTEGER+1,()=>0,/x/,new Map(),new Date(),[,,1],'\ud800',{get x(){++touched;}},Object.defineProperty({},'x',{value:1})])
    assert.throws(()=>encodeValue(v));
  assert.equal(touched,0);
  for(const v of [{t:'s',v:'/w=='},{t:'y',v:'Ab'},{t:'b',v:1},{t:'i',v:'01'},{t:'f',v:'1e999'},{t:'n',source:'lost'},{t:'o',v:Array(2).fill({k:'',v:{t:'n'}})}])
    assert.throws(()=>decodeValue(v));
  assert(Object.is(decodeValue(encodeValue(-0)),-0));
  assert.equal(decodeValue(encodeValue(2n**224n)),2n**224n);
  assert.throws(()=>encodeValue(Array(8192).fill(null)));
  assert.throws(()=>encodeValue(Array.from({length:21}).reduce(q=>[q],0)));
  assert.throws(()=>encodeValue(Buffer.alloc(196608)));
});
test('A published value is immutable to consumers, has a version and a bounded lifetime',()=>{
  const store=createValueStore(),scope='scopeA',user='agent';
  const put=store.prepare(scope,user,{save_as:'x'}),race=store.prepare(scope,user,{save_as:'x'});
  const bind=bindNativeExchange(put.frame);
  bind.nativeSend({x:Buffer.from([7])});
  assert.throws(()=>bind.nativeSend(2));
  const {saved}=put.finish(bind.exported());
  assert.throws(()=>race.finish(encodeValue(2)));
  const read=()=>bindNativeExchange(store.prepare(scope,user,{load_values:['x']}).frame).nativeValues.x.x;
  read()[0]=42;
  assert.equal(read()[0],7);
  assert.throws(()=>store.prepare('other','child',{load_values:['x']}));
  const pending=store.prepare(scope,user,{save_as:'x',if_version:saved.version});
  store.authorize('new-authority',user);
  assert.throws(()=>pending.finish(encodeValue(5)));
  assert.throws(read);
  assert.deepEqual(store.metadata(scope,{values:'list'}).data.values,[]);
});
test('Exchange quotas reject excess data without dropping earlier entries or leaking values',()=>{
  const s=createValueStore();
  const fill=(name,value)=>s.prepare('a','t',{save_as:name}).finish(encodeValue(value));
  const mark=fill('a',Buffer.alloc(145000));
  fill('b',Buffer.alloc(145000));
  assert.throws(()=>s.prepare('a','t',{load_values:['a','b']}));
  for(let i=2;i<128;i++)fill('v'+i,i);
  assert.throws(()=>fill('overflow',999));
  const items=s.metadata('a',{values:'list'}).data.values;
  assert.equal(items.length,128);
  assert(items.every(v=>!Object.hasOwn(v,'value')));
  assert.throws(()=>s.metadata('a',{values:'drop',save_as:'a',if_version:1000}));
  s.metadata('a',{values:'drop',save_as:'a',if_version:mark.saved.version});
  fill('new',3);
  assert.throws(()=>s.prepare('a','t',{load_values:['a']}));
});
test('Срок бездействия и отказ REPL до исполнения',()=>{
  assert.equal(IDLE_MS,300000);
  const result={isError:true,content:[{type:'text',text:'Kernel state was reset after inactivity. This code was not executed. Reinitialize your imports, variables, and browser handles, then retry.'}],_meta:{'codex/telemetry':{error_code:'execution_reset'}}};
  const wire=r=>Buffer.from(JSON.stringify({jsonrpc:'2.0',id:3,result:r}));
  assert.equal(refusedBeforeExecution(wire(result)),true);
  for(const one of [{...result,_meta:{}},{...result,isError:false},{...result,content:[...result.content,{type:'text',text:'42'}]},{...result,structuredContent:{a:1}},{...result,content:[{type:'text',text:'timeout'}]}])
    assert.equal(refusedBeforeExecution(wire(one)),false);
});
for(const [name,first,second]of [['отдельные вызовы',null,null],['разные ячейки','first','second'],['одна ячейка','cell','cell'],['прямая ошибка после ячейки','first',null],['ошибка ячейки после прямого вызова',null,'second']]){
  test('Ожидание, ошибка и восстановление вкладок · '+name,async()=>{
    const saved=new Map();
    const retention={getViewWave:(s,k)=>saved.get(s+k),putViewWave(s,k,rank,value){saved.set(s+k,structuredClone(value));return true}};
    const view=latestExecutionViews(retention);
    const threadId=randomUUID(),meta={threadId},scope=executionViewScope(meta);
    function run(id,cell,failed=false,rpc=false){
      const args={title:failed?'Проверить отказ '+id:'Проверить успешное чтение '+id,code:'print('+id+')'};
      const _meta={threadId,callId:'exec-'+randomUUID(),...(cell&&{itemId:cell})};
      view.begin({method:'tools/call',id,params:{name:'python',arguments:args,_meta}},[scope,Date.now()+id]);
      const result={content:[{type:'text',text:failed?'Запуск недоступен '+id:'Выполнено '+id}],isError:failed};
      const message={id,jsonrpc:'2.0',...(rpc?{error:{code:-32001,message:'Отклонено '+id}}:{result})};
      const bytes=Buffer.from(JSON.stringify(message)+'\n');
      const response=JSON.parse(view.finish(id,bytes));
      if(rpc)assert.deepEqual(response.error,message.error);
      else assert.equal(response.result.isError,failed);
      return response.result?._meta;
    }
    const original=run(1,first);
    const key=original['native-execution/failure-watch'];
    assert.match(key,/^[a-f0-9]{48}$/);
    const events=async(who,thread=threadId)=> (await who.read({params:{arguments:{key,failureAfter:0},_meta:{threadId:thread}}}))._meta['native-execution/view-wave'];
    const subscribed=events(view);
    run(2,second,true);
    const update=await subscribed;
    assert.equal(update.failure.result.content[0].text,'Запуск недоступен 2');
    assert.equal(update.failure.result.isError,true);
    run(3,second,true,true);
    const after=latestExecutionViews(retention);
    const replay=await events(after);
    assert.equal(replay.previousFailures?.length,1);
    assert.equal(replay.failure.result.content[0].text,'Отклонено 3');
    assert.equal(replay.failure.result.isError,true);
    assert.deepEqual(await events(after,randomUUID()),{closed:true});
    const next=run(4,'end')['native-execution/latest-batch'];
    assert.equal(next.states.filter(x=>x==='error').length,2);
    assert.equal(next.companions.filter(x=>x.result?.isError).length,2);
    assert.equal(next.states[next.current],'report');
  });
}
