// A dependent Code Mode operation can start after all previous promises have settled.
// Compare live and retained events using the same public view protocol.
import test from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
const root = path.resolve(import.meta.dirname,'../plugins/native-code-mode/native-releases');
const [name] = await readdir(root);
const load = f => import(pathToFileURL(path.join(root,name,f)));
const {latestExecutionViews} = await load('native-latest-view.mjs');
const {executionViewScope} = await load('native-raw-view.mjs');
function bench(){
  const store = new Map();
  const retained = {
    getViewWave(scope,key){return structuredClone(store.get(scope+key))},
    putViewWave(scope,key,rank,batch,previous){
      const last=store.get(scope+key);
      if(last && last.revision !== previous)return false;
      store.set(scope+key,structuredClone(batch));return true;
    }
  };
  const view = latestExecutionViews(retained);
  const threadId=randomUUID(), scope=executionViewScope({threadId});
  let seq=0, key;
  const calls=[];
  function start(title,options={},tool='js',cell='item_one'){
    const id=++seq, callId='exec-'+randomUUID();
    const info={threadId,itemId:cell,callId};
    const args={title,output_format:'raw',...options};
    view.begin({method:'tools/call',id,params:{name:tool,arguments:args,_meta:info}},[scope,Date.now()+id]);
    calls.push({title,id,callId});
    return (text,job,failed=false)=>{
      const result={content:[{type:'text',text}],...(job && {structuredContent:job}),...(failed && {isError:true})};
      const wire=Buffer.from(JSON.stringify({jsonrpc:'2.0',id,result})+'\n');
      const res=JSON.parse(view.finish(id,wire)).result;
      assert.deepEqual(res.content,result.content);
      assert.deepEqual(res.structuredContent,job);
      assert.equal(!!res.isError,failed);
      const own=res._meta?.['native-execution/failure-watch'];
      if(!key){assert.match(own,/^[a-f\d]{48}$/);key=own}
      return res._meta;
    };
  }
  async function events(live=false,thread=threadId){
    const api=live?view:latestExecutionViews(retained);
    const meta=(await api.read({params:{arguments:{key,failureAfter:0,failureWaitMs:1},_meta:{threadId:thread}}}))._meta;
    const value=meta['native-execution/view-wave'];
    return [...(value.previousFailures??[]),value.failure].filter(Boolean);
  }
  return {start,events,calls,store};
}
const chain = () => {
  const h=bench(), id=randomUUID();
  h.start('Набор',{code:'native_send([12,17,19])',language:'python'})('sizes');
  h.start('Сумма',{code:'nativeSend(48)',language:'bun'})('total');
  h.start('Добавить резерв',{code:'$NativeExport = 50',language:'powershell'})('run',{state:'running',job_id:id});
  h.start('Дождаться',{job_id:id,wait_ms:500},'exec_wait')('adjusted',{state:'completed',job_id:id});
  h.start('Вывести итог',{code:'nodeRepl.write("50")'})('50');
  return h;
};
test('Пятая операция после ожидания присутствует в живом и вновь открытом чате',async()=>{
  const h=chain(),live=await h.events(true),saved=await h.events();
  assert.equal(live.at(-1)?.title,'Вывести итог');
  assert.deepEqual(saved.map(r=>r.title),live.map(r=>r.title));
  const finals=saved.filter(r=>r.result_id===h.calls.at(-1).callId);
  assert.equal(finals.length,1);assert.equal(finals[0].result.content[0].text,'50');
  assert.equal(finals[0].latestSaved,true);
  assert.deepEqual(await h.events(false,randomUUID()),[]);
});
test('Две обычные зависимые операции сохраняют порядок, уникальные ID и одинаковые заголовки',async()=>{
  const h=bench();
  for(let n=0;n<3;n++)h.start('Сверить строку',{code:'nodeRepl.write('+n+')'})(String(n));
  const rows=await h.events();
  assert.deepEqual(rows.map(z=>z.result_id),h.calls.slice(1).map(z=>z.callId));
  assert.deepEqual(rows.map(z=>z.result.content[0].text),['1','2']);
});
test('Именованная проверка незавершённого процесса видна, пустой опрос не дублирует вкладки',async()=>{
  const h=bench(), job_id=randomUUID(),job={job_id,state:'running'};
  h.start('Начать',{code:'pass',language:'python'})('begin',job);
  h.start('Проверить состояние',{job_id,wait_ms:0},'exec_wait')('running',job);
  for(let i=0;i<10;i++)h.start(undefined,{job_id,wait_ms:0},'exec_wait')('running',job);
  const rows=await h.events();
  assert.deepEqual(rows.map(z=>z.title),['Проверить состояние']);
  assert.equal(rows[0].result.structuredContent.state,'running');
  assert.equal(rows[0].settledJob,undefined);
});
test('Соседние ячейки остаются разными пакетами',async()=>{
  const h=bench();
  h.start('Первая',{code:'1'})('1');
  const second=h.start('Вторая',{code:'2'},'js','item_two')('2');
  assert.deepEqual(await h.events(),[]);
  assert.deepEqual(second['native-execution/latest-batch'].titles,['Первая','Вторая']);
});
test('Одновременные результаты не превращаются в последовательные дубли',async()=>{
  const h=bench(),first=h.start('Первая',{code:'1'}),second=h.start('Вторая',{code:'2'});
  const received=second('2');
  first('1');
  assert.equal(received['native-execution/latest-batch'].titles.length,2);
  assert.deepEqual(await h.events(),[]);
});
test('История событий остаётся ограниченной при длинной цепочке',async()=>{
  const h=bench();
  for(let i=0;i<85;i++)h.start('Вызов '+i,{code:'nodeRepl.write('+i+')'})('x'.repeat(16000));
  const rows=await h.events();
  assert(rows.length>0 && rows.length<=32);
  assert.equal(rows.at(-1).title,'Вызов 84');
  assert.equal(h.store.size,1);
  assert(Buffer.byteLength(JSON.stringify(rows))<=100*1024);
});
test('Дополнительный длинный результат сохраняет точный указатель, исходник не обрезается',async()=>{
  const h=bench();
  h.start('Начало',{code:'1'})('1');
  const body='Ш'.repeat(40000)+'END';
  h.start('Итог',{code:'2'})(body);
  const rows=await h.events();
  assert.equal(rows.length,1);
  assert.equal(rows[0].result_id,h.calls[1].callId);
  assert(rows[0].partial||rows[0].recordedOnly);
  assert(Buffer.byteLength(JSON.stringify(rows))<=48*1024);
});
const {readRecordedToolActivity}=await load('native-code-mode-chat-records.mjs');
test('Старый журнал восстанавливает точные ссылки, а не текст совпавшего заголовка', async()=>{
  const thread=randomUUID(),cell='item_38',watch='f'.repeat(48);
  function item(title,meta={}){
    const command={type:'McpToolCall',id:'exec-'+randomUUID(),server:'native_js',tool:'js',
      arguments:{code:'1',title},status:'completed',result:{content:[{type:'text',text:'private output'}],
        _meta:{'native-execution/code-mode-parent':cell,...meta}}};
    return {row:{type:'event_msg',payload:{type:'item_completed',thread_id:thread,item:command}}};
  }
  const batch={current:0,parts:[0],states:['report'],companions:[],titles:['Набор']};
  const owner=item('Набор',{'native-execution/failure-watch':watch,'native-execution/latest-batch':batch});
  const first=item('Чтение'),other=item('Чтение'),foreign=item('Чтение',{'native-execution/code-mode-parent':'another'});
  const wrongThread=item('Чтение');
  wrongThread.row.payload.thread_id=randomUUID();
  const opts={cellWindow:{itemId:cell,callId:'call',complete:true},waitWatchKey:watch};
  const lines=[other,wrongThread,foreign,first,owner,item('Раньше')];
  const read=async(q=opts)=> (await readRecordedToolActivity(lines,thread,0,1,q)).recoveredBranches??[];
  const refs=await read();
  assert.deepEqual(refs.map(r=>r.id),[first,other].map(r=>r.row.payload.item.id));
  assert(refs.every(r=>r.afterAnchor && !r.failed));
  assert(!JSON.stringify(refs).includes('private output'));
  assert.deepEqual(await read({...opts,waitWatchKey:'a'.repeat(48)}),[]);
  assert.deepEqual(await read({...opts,cellWindow:{...opts.cellWindow,complete:false}}),[]);
  batch.tracksContinuations=true;assert.deepEqual(await read(),[]);
  delete batch.tracksContinuations;batch.key='f'.repeat(48);
  assert.deepEqual(await read(),[]);
  delete batch.key;lines.unshift(structuredClone(owner));
  assert.deepEqual(await read(),[]);
});
