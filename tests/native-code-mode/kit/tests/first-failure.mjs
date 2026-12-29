// The first result of an empty thread must stay an MCP failure. Its view is a read.
import test from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
const root=path.resolve(process.env.NATIVE_TEST_PLUGIN||path.join(import.meta.dirname,'../plugins/native-code-mode'),'native-releases');
const [name]=await readdir(root);
const load=f=>import(pathToFileURL(path.join(root,name,f)));
const {latestExecutionViews}=await load('native-latest-view.mjs');
const {executionViewScope,latestViewUri}=await load('native-raw-view.mjs');
function setup(){
  const threadId=randomUUID(), api=latestExecutionViews(undefined,undefined,m=>m.owner);
  const info={threadId,itemId:'cell_A',owner:'reader'};
  let seq=0;
  const message=(id,args,meta)=>({id,jsonrpc:'2.0',method:'tools/call',params:{name:'js',arguments:args,
    _meta:{...info,callId:'exec-'+randomUUID(),...meta}}});
  function start(title,meta={},props={}){
    const id=++seq;
    const msg=message(id,{title,code:'throw Error('+id+')',...props},meta);
    assert.equal(api.handles(msg),false);
    api.begin(msg,[executionViewScope(msg.params._meta),Date.now()+id]);
    return function finish(text,mode='error'){
      const packet={jsonrpc:'2.0',id};
      if(mode==='rpc')packet.error={code:-32001,message:text};
      else packet.result={isError:mode==='error',content:[{type:'text',text}],structuredContent:{reason:text}};
      const bytes=Buffer.from(JSON.stringify(packet)+'\n');
      const received=JSON.parse(api.finish(id,bytes));
      if(mode!=='ok')assert.deepEqual(received,packet,'The original response must be unchanged');
      return received.result;
    };
  }
  return {start,read(meta={},extras={}){
    const request=message(++seq,{title:'Прочитать ошибку',show_error:true,...extras},meta);
    assert.equal(api.handles(request),true);
    return api.read(request);
  }};
}
for(const [label,mode] of [['таймаут','error'],['запуск недоступен','error'],['сбой транспорта','rpc']]){
  test('Первый отказ · '+label,async()=>{
    const {start,read}=setup();
    assert.equal((await read()).isError,true);
    start('Вычислить проверочную сумму')(label,mode);
    for(const meta of [{threadId:randomUUID()},{itemId:'cell_B'},{owner:'changed'},{owner:null}]){
      const r=await read(meta);
      assert.equal(r.isError,true);assert(!JSON.stringify(r).includes(label));
    }
    for(const args of [{code:'throw 1'},{show_error:false},{edit:{action:'rerun'}},{job_id:randomUUID()}])
      assert.equal((await read({},args)).isError,true);
    const r=await read();
    assert(!r.isError);
    assert.equal(r._meta.ui.resourceUri,latestViewUri);
    assert.equal(r._meta['native-execution/live-preview'].content[0].text,label);
    assert.equal(r._meta['native-execution/is-error'],true);
    // Request 1 checked the empty panel. Request 2 was the only execution.
    assert.equal(r._meta['native-execution/failed-input'].code,'throw Error(2)');
    assert.deepEqual(r._meta['native-execution/latest-batch'].states,['error']);
    assert.equal(r._meta['native-execution/title'],'Вычислить проверочную сумму');
    assert.equal(r.content.length,1);
    assert(!JSON.stringify(r.content).includes(label));
    assert(!(await read())._meta,'A second read must not mount another widget');
    const next=start('Повторное действие',{itemId:'cell_B'})('34','ok');
    assert.deepEqual(next._meta['native-execution/latest-batch'].states,['error','report']);
    assert.equal(next._meta['openai/widgetSessionId'],r._meta['openai/widgetSessionId']);
  });
}
test('Два параллельных отказа остаются двумя вкладками после одного чтения',async()=>{
  const {start,read}=setup(),one=start('Счёт'),two=start('Сверка');
  two('Вторая');
  assert.equal((await read()).isError,true);
  one('Первая');
  const {_meta:m}=await read();
  const b=m['native-execution/latest-batch'];
  assert.deepEqual(b.titles,['Счёт','Сверка']);assert.equal(b.current,1);
  assert.deepEqual(b.states,['error','error']);
  assert.equal(b.companions[0].result.content[0].text,'Первая');
  assert.equal(m['native-execution/live-preview'].content[0].text,'Вторая');
});
test('Смешанный пакет получает только один виджет от успешной ветки',async()=>{
  const {start,read}=setup(),one=start('Счёт'),two=start('Сверка');
  two('Сбой');
  assert(one('ОК','ok')._meta.ui);
  assert(!(await read())._meta);
});
test('Права изменились между вызовами одной ячейки',async()=>{
  const {start,read}=setup();
  start('Прежнее',{owner:'another'})('Защищено');
  start('Следующее')('Недоступно');
  const r=await read();assert(r.isError);assert(!JSON.stringify(r).includes('Защищено'));
});

test('Первый отказ ожидания с неизвестным job_id имеет отдельную вкладку',async()=>{
  const {start,read}=setup();
  const id=randomUUID();
  start('Дождаться замера',{}, {job_id:id,wait_ms:0})('Запуск недоступен');
  const r=await read();
  assert.equal(r._meta['native-execution/title'],'Дождаться замера');
  assert.deepEqual(r._meta['native-execution/latest-batch'].states,['error']);
});

test('Новая ячейка после успешной · открыть последний отказ один раз без повтора программы',async()=>{
  const {start,read}=setup();
  const first=start('Сводка')('готово','ok');
  const next={itemId:'cell_B'};
  start('Ошибка R',next,{language:'r'})('QF5');
  assert((await read()).isError);
  assert((await read({...next,owner:'other'})).isError);
  const r=await read(next);
  assert(!r.isError);
  assert.equal(r._meta.ui.resourceUri,latestViewUri);
  assert.equal(r._meta['openai/widgetSessionId'],first._meta['openai/widgetSessionId']);
  assert.equal(r._meta['native-execution/is-error'],true);
  assert.equal(r._meta['native-execution/live-preview'].content[0].text,'QF5');
  const batch=r._meta['native-execution/latest-batch'];
  assert.deepEqual(batch.states,['report','error']);
  assert.equal(batch.current,1);
  assert(!(await read(next))._meta);
  const fresh={itemId:'cell_C'};
  start('Ещё один отказ',fresh)('QF6');
  const again=await read(fresh);
  assert.equal(again._meta['native-execution/live-preview'].content[0].text,'QF6');
  assert.equal(again._meta['native-execution/latest-batch'].current,2);
});
test('Смена прав между ячейками · не раскрывать журнал соседнего профиля',async()=>{
  const {start,read}=setup();
  start('Личный отчёт',{owner:'writer'})('Не передавать другому владельцу','ok');
  const meta={itemId:'cell_B'};
  start('Ошибка',meta)('не удалось');
  const r=await read(meta);
  assert(r.isError && !r._meta);
  assert(!JSON.stringify(r).includes('Не передавать'));
});
test('Одна успешная ветка новой ячейки уже владеет карточкой',async()=>{
  const {start,read}=setup();
  start('Ранее')('ОК','ok');
  const meta={itemId:'cell_B'};
  const a=start('Готово',meta), b=start('Ошибка',meta);
  assert(a('ОК','ok')._meta.ui);
  b('Нет данных');
  const r=await read(meta);
  assert(!r.isError && !r._meta);
});
test('Параллельные ошибки после отчёта · оба отказа остаются в группе',async()=>{
  const {start,read}=setup();
  start('Успех')('ОК','ok');
  const meta={itemId:'cell_B'};
  const a=start('Резерв',meta), b=start('Нагрузка',meta);
  b('Отказ 2');
  assert((await read(meta)).isError);
  a('Отказ 1');
  const r=await read(meta);
  assert(!r.isError && r._meta);
  const batch=r._meta['native-execution/latest-batch'];
  assert.deepEqual(batch.titles,['Успех','Резерв','Нагрузка']);
  assert.deepEqual(batch.states,['report','error','error']);
  assert.equal(batch.current,2);
  assert.equal(batch.companions.find(c=>c.index===1).result.content[0].text,'Отказ 1');
});
