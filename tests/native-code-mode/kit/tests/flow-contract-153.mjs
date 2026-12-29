// Real selector and real Code Mode factory. The edge records outbound calls,
// so a missing guard, redundant retry or lost argument is visible before a write.
import assert from 'node:assert/strict';
import {readdir,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const plugin=resolve(process.argv[2]||process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...others]=await readdir(join(plugin,'native-releases'));
assert.equal(others.length,0);
const src=name=>import(pathToFileURL(join(plugin,'native-releases',tag,'native-'+name+'.mjs')));
const {createFlow}=await src('flow');
const {workbench}=await src('workbench');
const name='mcp__native_js__js';
const schema={name,description:'Native',inputSchema:{properties:{wait_total_ms:{maximum:300000}}}};
const envelope=structuredContent=>({structuredContent,content:[]});
const help=async inputs=>(await workbench({title:'Выбрать действие',op:'help',inputs,output_format:'raw'},{packages:{root:plugin},auth:{}})).result;
const audited='Сравнить две таблицы и проверить уникальность ключей';
const simple='Сопоставить две таблицы по ID без проверки дублей';
const pair=()=>({before:[{id:0},{id:0}],after:[{id:1}],key:'id'});
function make(send,host={}){
  const calls=[];
  const f=createFlow({[name]:async a=>{
    calls.push(a);
    if(a.op==='help')return help(a.inputs);
    return send?send(a,calls):envelope({received:a.inputs});
  }},{catalog:[schema],...host});
  return {f,calls};
}
const results=[];
async function check(id,refs,label,run){
  if(process.argv[4]&&Number(id.slice(1))<Number(process.argv[4]))return;
  try{await run();results.push({id,refs,label,ok:true})}
  catch(e){results.push({id,refs,label,ok:false,why:String(e.message||e).slice(0,200)})}
}
await check('F01',[1,47],'Справка по catalog должна открываться, как остальные операции',async()=>{
  for(const key of ['action','topic']){
    const h=await help({[key]:'catalog'});
    assert.match(h.structuredContent.operations.catalog,/quer/);
  }
  const main=(await help({})).structuredContent;
  assert.equal(main.operations.filter(x=>x==='catalog').length,1);
  assert.deepEqual(Object.keys((await help({topic:'catalog',query:'catalog'})).structuredContent.operations),['catalog']);
  await assert.rejects(help({action:'unknown_action'}));
});
await check('F02',[10,157,159,163],'Поиск с проверкой ключей сохраняет audit и порог ожидания при исполнении',async()=>{
  const {f,calls}=make();
  const pick=await f.choose(audited);
  assert.equal(pick.launch.inputs.audit,true);
  const inputs=pair();
  const action=await f.auto(pick,{'op/table.diff':{inputs}});
  assert.equal(action.value.received.audit,true);
  assert.equal(calls[1].yield_after_ms,15000);
  assert(!('audit'in inputs));
  assert.equal(calls.length,2);
});
await check('F03',[10,157,159],'Не разрешать незаметно отменить аудит ключей аргументом ветки',async()=>{
  const {f,calls}=make();
  await assert.rejects(f.auto(audited,{'op/table.diff':{inputs:{...pair(),audit:false}}}));
  assert.equal(calls.length,1);
});
await check('F04',[10,157,159],'После подбора изменение копии launch не меняет сохранённый план',async()=>{
  const {f,calls}=make();
  const [picked]=await f.choose([audited]);
  picked.launch.inputs.audit=false;
  picked.launch.inputs.save='not-authorized';
  picked.op='table.write';
  const branch={'op/table.diff':{inputs:pair()}};
  const first=await f.auto(picked,branch);
  assert.deepEqual(first.value.received,{...pair(),audit:true});
  first.choice.launch.inputs.audit=false;
  const second=await f.auto(picked,branch);
  assert.deepEqual(second.value.received,{...pair(),audit:true});
  assert.equal(calls.length,3);
});
await check('F05',[10,157,159],'Если проверка ключей не запрошена, её не добавлять',async()=>{
  const {f,calls}=make();
  const {value}=await f.auto(simple,{'op/table.diff':{inputs:pair()}});
  assert.deepEqual(value.received,pair());
  assert.equal(calls.length,2);
});
await check('F06',[159,163],'Неверный тип inputs останавливает запуск до отправки',async()=>{
  const {f,calls}=make();
  const picked=await f.choose(audited);
  for(const inputs of [null,1,[],false,'file'])await assert.rejects(f.auto(picked,{'op/table.diff':{inputs}}));
  assert.equal(calls.length,1);
});
await check('F07',[108,162],'Один running без job_id нельзя принять за успешное завершение',async()=>{
  const {f,calls}=make(()=>envelope({state:'running'}));
  await assert.rejects(f.native({code:'x'}));
  assert.equal(calls.length,1);
});
await check('F08',[108,110,111,162],'Удержать тот же job_id и выполнить одно длинное ожидание при поддержке',async()=>{
  const {f,calls}=make(a=>envelope({state:a.job_id?'completed':'running',job_id:'one',exit_code:a.job_id?0:null}),{now:()=>1});
  await f.native({code:'x'},{timeout:65000});
  assert.equal(calls.length,2);assert.equal(calls[1].job_id,'one');
  assert.equal(calls[1].wait_total_ms,65000);assert(!('code'in calls[1]||'wait_ms'in calls[1]));
});
await check('F09',[108,110,162],'Неверное время ожидания не должно сначала запускать задачу',async()=>{
  const {f,calls}=make(()=>envelope({state:'running',job_id:'j'}));
  await assert.rejects(f.native({code:'x'},{timeout:-1}));
  assert.equal(calls.length,0);
});
await check('F10',[108,161,162],'Ожидание с тем же ID, но без состояния не подтверждает успех',async()=>{
  const {f,calls}=make(a=>envelope(a.job_id?{job_id:'one'}:{state:'running',job_id:'one'}));
  await assert.rejects(f.native({code:'x'}));assert.equal(calls.length,2);
});
await check('F11',[160,161,162],'Ошибку и таймаут нельзя считать ответом с данными',async()=>{
  const {f}=make();
  for(const state of ['failed','error','timeout','timed_out','canceled','cancelled'])
    assert.throws(()=>f.check(envelope({state})),state);
  assert.throws(()=>f.check(envelope({state:'completed',exit_code:1})));
  assert.throws(()=>f.check({isError:true,content:[]}));
  assert.equal(f.check(envelope({state:'completed',exit_code:0})).structuredContent.exit_code,0);
});
await check('F12',[157,159,172],'Копия выбора и выбор после clear не исполняются',async()=>{
  const {f,calls}=make(),x=await f.choose(audited);
  await assert.rejects(f.auto({...x},{'op/table.diff':{inputs:pair()}}));
  f.clear();await assert.rejects(f.auto(x,{'op/table.diff':{inputs:pair()}}));
  assert.equal(calls.length,1);
});
await check('F13',[160,171],'Две одновременные записи не должны склеиваться',async()=>{
  const {f,calls}=make();
  await Promise.all([f.call(name,{op:'object.put'}),f.call(name,{op:'object.put'})]);
  assert.equal(calls.length,2);
});
await check('F14',[160,171],'Одинаковые чтения с заданной версией используют одну копию, смена версии требует новую',async()=>{
  const {f,calls}=make(()=>envelope({values:[1]}));
  const read=version=>f.call(name,{op:'object.read'},{readOnly:true,version});
  const [a,b]=await Promise.all([read('b'),read('b')]);
  assert.equal(calls.length,1);a.structuredContent.values[0]=4;
  assert.equal((await read('b')).structuredContent.values[0],1);
  await read('c');assert.equal(calls.length,2);
  assert.equal(f.profile().counts.coalesced,1);assert.equal(f.profile().counts.reused,1);
});
await check('F15',[156,160],'После явного обновления нет обращения к исчезнувшему инструменту по старой схеме',async()=>{
  let found=true,effects=0;
  const m='mcp__service__read';
  const f=createFlow({tool_search:async()=>({tools:found?[{name:m}]:[]}),[m]:async()=>{effects++;return envelope({v:1})}});
  await f.discover(m);found=false;
  await assert.rejects(f.discover(m,true));await assert.rejects(f.call(m,{}));
  assert.equal(effects,0);
});
await check('F16',[164,168],'Разрыв страницы останавливает зависимый шаг, соседняя ветка завершается',async()=>{
  const {f}=make();let writes=0;
  const r=await f.run({read:()=>f.pages(async()=>({rows:[1]})),write:{deps:['read'],run:()=>writes++},ok:()=>7});
  assert(!r.ok);assert.equal(r.status.write,'skipped');assert.equal(r.results.ok,7);assert.equal(writes,0);
});
await check('F17',[164],'Агрегирование без удержания страниц не теряет последний результат и нулевой курсор',async()=>{
  const {f}=make();let last;
  const r=await f.pages(async cursor=>cursor===null?{next_cursor:0,rows:[]}:{next_cursor:null,rows:[42]},
    {keep:false,onPage:part=>{last=part.at(-1)},expected:1});
  assert.equal(last,42);assert.equal(r.pages,2);assert.deepEqual(r.rows,[]);assert.deepEqual(r.originals,[]);
});
await check('F18',[164],'Обработчик страницы не меняет число строк, полученных от источника',async()=>{
  const {f}=make();
  const r=await f.pages(async()=>({rows:[1,2],next_cursor:null}),{onPage:part=>part.splice(0),expected:2});
  assert.equal(r.count,2);assert.deepEqual(r.rows,[1,2]);
});
await check('F19',[168,170],'Некорректная привязка рецепта выявляется до запуска соседней записи',async()=>{
  const {f}=make();let effects=0;
  const spec={ref:{hash:'known'},steps:[{id:'one',op:'binding',name:'save'},{id:'two',op:'binding',name:'empty'}]};
  await assert.rejects(f.recipe(spec,{}, {save:()=>effects++,empty:{}}));
  assert.equal(effects,0);
});
await check('F20',[92,162,165],'Дочитывание разных срезов не принимает оборванный поток за полный',async()=>{
  const {f,calls}=make(a=>{
    const row={bytes:4,offset:a.offset,next_offset:a.offset?null:2,sha256:(a.offset?'b':'a').repeat(64),base64:'YWI='};
    return {content:[{type:'resource_link',name:'stdout',uri:'data:application/json;base64,'+Buffer.from(JSON.stringify(row)).toString('base64')}]};
  });
  await assert.rejects(f.stream('one'));assert.equal(calls.length,2);
});
await check('F21',[156,160,171],'Повторная проверка схемы сбрасывает сохранённый ответ прежней реализации',async()=>{
  let revision=1;
  const m='mcp__service__read',f=createFlow({tool_search:async()=>({tools:[{name:m,description:String(revision)}]}),[m]:async()=>envelope({revision})});
  const read=async()=>f.call(m,{},{readOnly:true,version:'input-v1'});
  assert.equal((await read()).structuredContent.revision,1);revision++;
  await f.discover(m,true);assert.equal((await read()).structuredContent.revision,2);
});
await check('F22',[159,162],'Название задачи с путём не попадает в автоматическую подпись поиска и выполнения',async()=>{
  const {f,calls}=make();
  await f.auto('Запусти C:/private/build.py',{python:{script_path:'C:/private/build.py'}});
  assert.equal(calls.length,2);assert(!calls.some(a=>a.title.includes('private')));
});
await check('F23',[157,159,62],'Проверка дополнительной среды прекращает подбор до запуска при её отсутствии',async()=>{
  const {f,calls}=make(()=>envelope({languages:{wasm:{state:'missing'}}}));
  await assert.rejects(f.auto('Выполнить файл sum.wat',{wasm:{script_path:'sum.wat'}}));
  assert.deepEqual(calls.map(a=>a.op),['help','doctor']);
});
await check('F24',[157,158],'Без разрешения ensure ограничивается рекомендацией, установщик не вызван',async()=>{
  const {f,calls}=make();
  const r=await f.ensure('Какой пакет для Excel');
  assert.equal(r.installed,false);assert.equal(calls.length,1);assert.equal(calls[0].op,'help');
});
await check('F25',[108,110,162],'Явная проверка состояния с нулевым ожиданием не превращается в ожидание результата',async()=>{
  const {f,calls}=make((a,r)=>envelope({state:r.length===1?'running':'completed',job_id:'one'}));
  const x=await f.native({job_id:'one',wait_ms:0});
  assert.equal(calls.length,1);assert.equal(x.structuredContent.state,'running');
});
await check('F26',[108,110,162],'Один ограниченный запрос состояния не продлевает срок по умолчанию',async()=>{
  const {f,calls}=make((a,r)=>envelope({state:r.length===1?'running':'completed',job_id:'one'}));
  await f.native({job_id:'one',wait_ms:12});
  assert.equal(calls.length,1);
});
await check('F27',[111,162],'Явное полное ожидание сохраняет старый режим и не запускает код повторно',async()=>{
  const {f,calls}=make((a,r)=>envelope({state:r.length===1?'running':'completed',job_id:'one'}));
  const x=await f.native({job_id:'one',wait_ms:12},{wait:true});
  assert.equal(x.structuredContent.state,'completed');assert.equal(calls.length,2);
  assert(!calls.some(a=>a.code||a.script_path));
});
await check('F28',[14,160],'Нельзя принять запись объекта за повторяемое чтение даже по ошибочному readOnly',async()=>{
  const {f,calls}=make();
  await assert.rejects(f.call(name,{op:'object.put',inputs:{value:1}},{readOnly:true,version:'v'}));
  assert.equal(calls.length,0);
});
await check('F29',[108,160],'Нельзя вернуть сохранённый статус изменяемой задачи вместо свежего',async()=>{
  const {f,calls}=make();
  await assert.rejects(f.call(name,{job_id:'job',wait_ms:0},{readOnly:true,version:'today'}));
  assert.equal(calls.length,0);
});
await check('F30',[12,168],'Ошибочный валидатор любого шага выявляется до первого действия графа',async()=>{
  const {f}=make();let before=0;
  await assert.rejects(f.run({first:()=>before++,next:{deps:['first'],verify:true,run:()=>1}}));
  assert.equal(before,0);
});
await check('F31',[109,112,162],'Ожидание группы с незавершённой веткой возвращает весь список, без опроса каждой задачи',async()=>{
  const jobs=[{job_id:'one',state:'completed'},{job_id:'two',state:'running'}];
  const {f,calls}=make(()=>envelope({state:'running',jobs}));
  assert.deepEqual((await f.native({job_ids:['one','two'],wait_for:'any'})).structuredContent.jobs,jobs);
  assert.equal(calls.length,1);
});
await check('F32',[164,168],'Неверные параметры чтения страниц проверяются до обращения к источнику',async()=>{
  const {f}=make();let sent=0;
  await assert.rejects(f.pages(async()=>{sent++;return {rows:[],next_cursor:null}},{expected:-1}));
  assert.equal(sent,0);
});
await check('F33',[164,168],'Неверный номер следующей страницы не должен запустить запись обработчика',async()=>{
  const {f}=make();let writes=0;
  await assert.rejects(f.pages(async()=>({rows:[1]}),{onPage:()=>writes++}));
  assert.equal(writes,0);
});
await check('F34',[164,168],'Лишняя страница при известном размере блокирует её обработку',async()=>{
  const {f}=make();let rows=0;
  await assert.rejects(f.pages(async()=>({rows:[1,2],next_cursor:null}),{expected:1,onPage:v=>rows+=v.length}));
  assert.equal(rows,0);
});
await check('F35',[108,162],'Нельзя принять результат постороннего задания на первом запросе по job_id',async()=>{
  const {f}=make(()=>envelope({job_id:'wrong',state:'completed'}));
  await assert.rejects(f.native({job_id:'wanted',wait_ms:0}));
});
await check('F36',[157,160,171],'Изменяемые состояния и запись не кэшируются, явная версия справки допускает повторное чтение',async()=>{
  const {f,calls}=make();
  for(const payload of [{op:'profile'},{op:'snapshot.load',inputs:{into_session:true}},{op:'query',inputs:{save:'table'}}])
    await assert.rejects(f.call(name,payload,{readOnly:true,version:'v'}));
  assert.equal(calls.length,0);
  const a={op:'help',inputs:{query:'справка'}},k={readOnly:true,version:'catalog-v1'};
  await f.call(name,a,k);await f.call(name,a,k);
  assert.equal(calls.length,1);
  await f.choose('Какие интерпретаторы доступны');await f.choose('Какие интерпретаторы доступны');
  assert.equal(calls.length,3);
});
await check('F37',[110,111,162],'Параметры ожидания вне допустимого диапазона запрещены до отправки',async()=>{
  const {f,calls}=make();
  for(const a of [{wait_ms:-1},{wait_ms:15001},{wait_ms:1.9},{wait_total_ms:0},{wait_total_ms:300001},{wait_ms:0,wait_total_ms:1}])
    await assert.rejects(f.native({job_id:'one',...a}));
  assert.equal(calls.length,0);
});
await check('F38',[160,171],'Уточнение схемы одной службы сохраняет версионное чтение другой',async()=>{
  let a=0,b=0;
  const f=createFlow({first:async()=>envelope({value:++a}),second:async()=>envelope({value:++b})});
  const read=k=>f.call(k,{}, {readOnly:true,version:'v'});
  await read('first');await read('second');await f.discover('first',true);
  await read('first');await read('second');
  assert.deepEqual([a,b],[2,1]);
});
await check('F39',[164,168],'Курсор, возвращающий на тот же лист, блокирует обработчик этой страницы',async()=>{
  const {f}=make();let writes=0;
  await assert.rejects(f.pages(async()=>({rows:[1],next_cursor:2}),{first:2,onPage:()=>writes++}),/курсор/);
  assert.equal(writes,0);
});
await check('F40',[156,157,159],'После явного переподключения выбор предыдущей схемы не должен запускать операцию',async()=>{
  const {f,calls}=make();
  const choice=await f.choose(audited);
  await f.discover(name,true);
  await assert.rejects(f.auto(choice,{'op/table.diff':{inputs:pair()}}));
  assert.equal(calls.length,1);
});
await check('F41',[160,67,68],'Выполнение произвольного скрипта не может притвориться версионным чтением',async()=>{
  const {f,calls}=make();
  for(const a of [{code:'x'},{script_path:'check.py'},{op:'snapshot.load',inputs:{into_session:true}},{op:'query',inputs:{sql:'select 1',save:'x'}}])
    await assert.rejects(f.call(name,a,{readOnly:true,version:'same'}));
  assert.equal(calls.length,0);
});
await check('F42',[160,79,80,82],'Сброс сеанса или изменение путей импорта нельзя объединять с чтениями',async()=>{
  for(const suffix of ['js_reset','js_add_node_module_dir','exec_session_reset']){
    const key='mcp__native_js__'+suffix;let calls=0;
    const f=createFlow({[key]:async()=>{calls++;return envelope({ok:true})}},{catalog:[{name:key}]});
    await assert.rejects(f.call(key,{}, {readOnly:true,version:'current'}));
    assert.equal(calls,0);
  }
});
await check('F43',[165,116,118],'Ошибку обработчика потока обнаружить до запроса первого байта',async()=>{
  const {f,calls}=make();
  for(const [id,stream,opt] of [[null,'stdout',{}],['one','other',{}],['one','stdout',{onPart:'x'}]])
    await assert.rejects(f.stream(id,stream,opt));
  assert.equal(calls.length,0);
});
const part=row=>({content:[{type:'resource_link',name:'stdout',uri:'data:application/json;base64,'+Buffer.from(JSON.stringify(row)).toString('base64')}]});
await check('F44',[165,116],'Повреждённая кодировка и отсутствие описи потока не могут выглядеть как пустой результат',async()=>{
  for(const v of [{base64:'',bytes:0},{base64:'?',bytes:0,sha256:'a'.repeat(64)},{base64:'YQ==',bytes:1,sha256:null}]){
    const {f}=make(()=>part({...v,next_offset:null,offset:0}));let delivered=0;
    await assert.rejects(f.stream('one','stdout',{onPart:()=>delivered++}));
    assert.equal(delivered,0);
  }
});
await check('F45',[165,116],'Пустой исходный поток с корректной описью читается одним действием',async()=>{
  const v={offset:0,next_offset:null,base64:'',bytes:0,sha256:'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'};
  const {f,calls}=make(()=>part(v));
  const a=await f.stream('one');
  assert.deepEqual([a.bytes,a.pages,a.data.length,calls.length],[0,1,0,1]);
});
await check('F46',[168,169],'Несовместимое хранилище не даёт запустить запись соседней ветки',async()=>{
  const {f}=make();let changed=0;
  await assert.rejects(f.run({write:()=>changed++,read:{pure:true,version:1,run:()=>2}},
    {scope:'test',environment:'1',checkpoint:{get(){}}}));
  assert.equal(changed,0);
});
await check('F47',[168,172],'Поздний результат старого графа не подменяет результат после clear',async()=>{
  const {f}=make();let count=0,release;
  const wait=new Promise(r=>release=r);
  const plan={step:{version:'1',pure:true,run:async()=>{count++;await wait;return count}}};
  const a=f.run(plan);assert.equal(count,1);
  f.clear();release();
  assert.equal((await a).results.step,1);
  assert.equal((await f.run(plan)).results.step,2);
});
await check('F48',[157,172],'Позднее решение из прошлой схемы не принимается после очистки',async()=>{
  let signal,release,writes=0;
  const started=new Promise(r=>signal=r),pending=new Promise(r=>release=r);
  const f=createFlow({[name]:async a=>{
    if(a.op==='help'){signal();await pending;return help(a.inputs)}
    writes++;return envelope({ok:true});
  }},{catalog:[schema]});
  const task=f.choose(audited);await started;f.clear();release();
  await assert.rejects(task);
  assert.equal(writes,0);
});
await check('F49',[110,111,162],'Срок опроса без номера задания не может быть частью нового запуска',async()=>{
  const {f,calls}=make();
  for(const wait of [{wait_ms:0},{wait_total_ms:1}])
    await assert.rejects(f.native({language:'python',code:'print(42)',...wait}));
  assert.equal(calls.length,0);
});
await check('F50',[160,168,45],'Чистый шаг не делает запись через клиент, даже без отметки write',async()=>{
  const {f,calls}=make();
  for(const [id,run]of Object.entries({
    one:(_,ctx)=>ctx.data('checkpoint.put',{id:'x',value:'v'}),
    two:(_,ctx)=>ctx.native({op:'object.put',inputs:{value:1}}),
    three:(_,ctx)=>ctx.call(name,{op:'table.write',inputs:{path:'x.csv'}}),
  })){
    const r=await f.run({[id]:{pure:true,version:1,run}});
    assert.equal(r.status[id],'failed');assert.equal(calls.length,0);
  }
});
await check('F51',[164,168],'Последний разрешённый лист с продолжением не передаётся как завершённый',async()=>{
  const {f}=make();let writes=0;
  await assert.rejects(f.pages(async()=>({rows:[42],next_cursor:1}),{max:1,onPage:()=>writes++}));
  assert.equal(writes,0);
});
await check('F52',[160,163,168],'Повторяемое чтение версии объекта в чистом шаге остаётся доступно',async()=>{
  const {f,calls}=make(()=>envelope({value:17}));
  const plan={read:{pure:true,version:'v1',run:(_,ctx)=>ctx.data('object.read',{id:'n',version:1})}};
  for(let n=0;n<2;n++)assert.equal((await f.run(plan)).results.read.value,17);
  assert.equal(calls.length,1);
});

// Usage counters must not change behaviour or send source text back to the agent.
const {activity}=await src('activity');
const log=()=>{
 const h=activity(()=>1);let num=0;
 return {record(a={},tool='js',s={state:'completed'},flag=false){
   const id=++num;
   h.begin({method:'tools/call',id,params:{name:tool,arguments:a}},'scope',80);
   h.finish(id,'a'.repeat(20),{structuredContent:s,isError:flag});
 },read:()=>h.get('scope')};
};
await check('F53',[110,115,116,121],'Отмена не тождественна ожиданию и повторно не учитывается как ожидание',async()=>{
 const l=log();l.record({job_id:'1',wait_ms:100},'exec_wait');l.record({job_id:'1',action:'cancel'},'exec_job');
 assert.equal(l.read().usage.routes.cancel,1);assert.equal(l.read().waits,1);
 const x=log();for(const a of [{wait_ms:12},{wait_ms:140},{wait_total_ms:13000}])x.record({job_id:'2',...a});
 assert.equal(x.read().repetitions,0);
});
await check('F54',[88,89,90,114],'Разные срезы одного массива и разные версии данных не являются дублями',async()=>{
 const l=log();
 for(const start of [0,100,200,200])l.record({language:'python',code:'print(native_values["batch"]) # private source: 1234567890',
    load_parts:{batch:{name:'factor',start,count:100}}});
 assert.equal(l.read().repetitions,1);assert.doesNotMatch(JSON.stringify(l.read()),/private|factor/);
});
await check('F55',[71,72,73,75,97],'Детектор повторов учитывает область проекта, интерпретатор и режим',async()=>{
 const l=log();
 for(const a of [{},{project:'A'},{project:'B'},{interpreter:'project/python'},{mode:'isolated'}])
  l.record({language:'python',code:'print("source crossing environments") # do not record contents',...a});
 assert.equal(l.read().repetitions,0);
});
await check('F56',[1,3,4,47,117],'Отдельно измерить стоимость help и kit, не скрывать запросы чтения отчёта и сброса',async()=>{
 const l=log();
 l.record({op:'help'});l.record({op:'kit'});l.record({op:'help'},'js',{},true);
 l.record({report_id:'private-id'},'js_read_report');l.record({language:'python'},'exec_session_reset');
 const stats=l.read();
 assert.equal(stats.tool_calls,2);assert.equal(stats.usage.routes.page,1);assert.equal(stats.usage.routes.reset,1);
 assert.equal(stats.usage.discovery.calls,3);assert.equal(stats.usage.discovery.response_bytes,60);
 assert.equal(stats.usage.discovery.failed,1);assert.equal(stats.request_bytes,160);
});
await check('F57',[4,78,110,111],'Оба варианта отмены и таймаута учитываются в числе отказов',async()=>{
 const l=log();
 for(const state of ['canceled','cancelled','timeout','timed_out','failed','error'])l.record({code:'bad'},'js',{state});
 assert.equal(l.read().failed,6);
});
await check('F58',[63,68,69,117],'Чтение одной страницы разными способами доставки не означает повтор передачи',async()=>{
 const l=log();
 for(const mode of [false,true,true])l.record({job_id:'7',stream:'stderr',preview:mode,limit_bytes:200});
 assert.equal(l.read().repetitions,1);
 const item=l.read().recent[0];item.operation='MUTATION';assert.notEqual(l.read().recent[0].operation,'MUTATION');
});
await check('F59',[4,49,63,82],'Сброс сеанса начинает новый ряд использования исходника, сохраняет общую статистику',async()=>{
 const l=log();const a={language:'python',code:'print(2*21) # reuse the same code after a restart in a different session'};
 l.record(a);l.record(a);l.record({language:'python'},'exec_session_reset');l.record(a);
 assert.equal(l.read().repetitions,1);assert.equal(l.read().tool_calls,4);
});
await check('F60',[163,171],'Лимит диагностики не теряет число вызовов и объём первых ответов',async()=>{
 const {f,calls}=make(()=>envelope({n:42}));
 let expected=0;
 for(let i=0;i<520;i++){
  const r=await f.native({code:'nodeRepl.write(42)'});
  expected+=Buffer.byteLength(JSON.stringify(r));
 }
 const stats=f.profile();
 assert.equal(calls.length,520);assert.equal(stats.tools,520);assert.equal(stats.response_bytes,expected);
 assert(stats.trace.length<=256);assert(stats.issues.length<=64);
 assert.equal(stats.omitted.trace,520-stats.trace.length);assert.equal(stats.omitted.issues,519-stats.issues.length);
 const summary=f.profile(null,{limit:0});
 assert.equal(summary.tools,520);assert.equal(summary.trace.length,0);assert.equal(summary.omitted.trace,520);
 assert(!JSON.stringify(stats).includes('nodeRepl.write'));
 f.clear();assert.equal(f.profile().tools,0);
});
await check('F61',[114,162,171,172],'После очистки поздний ответ не должен заносить исходник в новую историю',async()=>{
 let release;const pending=new Promise(resolve=>release=resolve);
 const {f}=make(async()=>{await pending;return envelope({state:'completed',exit_code:0})});
 const a={code:'nodeRepl.write(7)'};
 const first=f.native(a);await new Promise(r=>setImmediate(r));f.clear();release();await first;
 await f.native(a);assert.equal(f.profile().issues.length,0);
});
await check('F62',[154,160,171],'Два разных языка и два разных сеанса с одинаковыми строками не считать копиями',async()=>{
 const {f}=make(()=>envelope({value:2}));
 for(const [language,session_id] of [['python','one'],['python','two'],['r','one'],['python','two']])
   await f.native({code:'print(2)',language,session_id});
 assert.equal(f.profile().issues.filter(x=>x.kind==='repeated-source').length,1);
});
await check('F63',[114,160,171],'Завершение фонового запуска после смены поколения не должно опрашивать новый сеанс',async()=>{
 let release;const pending=new Promise(resolve=>release=resolve);
 const {f,calls}=make(async a=>{await pending;return envelope(a.job_id?{job_id:'old',state:'completed'}:{job_id:'old',state:'running'})});
 const first=f.native({code:'start()'});await new Promise(r=>setImmediate(r));f.clear();release();
 await assert.rejects(first);assert.equal(calls.length,1);
});
await check('F64',[148,156,160,171],'Нулевая версия допустима, null и пустая строка не ключ версии источника',async()=>{
 const {f,calls}=make(()=>envelope({v:2}));const a={op:'object.read',inputs:{ref:'x'}};
 await f.native(a,{readOnly:true,version:0});await f.native(a,{readOnly:true,version:0});
 for(const version of [null,'','   '])await assert.rejects(f.native(a,{readOnly:true,version}));
 assert.equal(calls.length,1);
});
await check('F65',[155,156,171,172],'Истёкшая схема не должна записать отказ в обновлённую карту',async()=>{
 let release;const pending=new Promise(r=>release=r);
 const f=createFlow({[name]:()=>envelope({}),tool_search:async()=>{await pending;return {tools:[]}}},{catalog:[schema]});
 const a=f.discover(name,true);await new Promise(r=>setImmediate(r));f.clear();release();
 await assert.rejects(a);assert.equal(f.map().find(x=>x.name===name).status,'listed');assert.equal(f.profile().trace.length,0);
});
await check('F66',[44,45,164,168],'Пустая версия вычисления отклоняется до побочного эффекта соседней ветки',async()=>{
 const {f}=make();let counter=0;
 await assert.rejects(f.run({start:()=>counter++,cached:{pure:true,version:null,run:()=>5}}));assert.equal(counter,0);
});
await check('F67',[165,171,172],'Поток разрезанного UTF-8 не должен скапливаться в профиле при обработке на месте',async()=>{
 const bytes=Buffer.from('АБВ😀');let trace=[];
 const {f}=make(a=>{const i=a.offset,n=Math.min(i+2,bytes.length);
  const p={offset:i,bytes:bytes.length,base64:bytes.subarray(i,n).toString('base64'),sha256:'f'.repeat(64),next_offset:n<bytes.length?n:null};
  return {content:[{type:'resource_link',name:'stdout',uri:'data:application/json;base64,'+Buffer.from(JSON.stringify(p)).toString('base64')}]};
 });
 const got=await f.stream('id','stdout',{onPart:b=>trace.push(Buffer.from(b))});
 assert.equal(got.data,undefined);assert.deepEqual(Buffer.concat(trace),bytes);assert.equal(got.pages,5);
});
await check('F68',[155,157,158,179],'Уже установленная совместимая библиотека не требует даже запроса менеджера',async()=>{
 let calls=0;const f=createFlow({[name]:async a=>{calls++;assert.equal(a.op,'help');return envelope({selection:{kind:'library',language:'node',name:'example',version:'2.4'}})}},{catalog:[schema]});
 const r=await f.ensure('использовать example',{approved:{name:'example',version:'2.4',language:'node'}});
 assert.equal(r.installed,false);assert.equal(calls,1);
});
await check('F69',[158,175,176],'Один одобренный пакет в двух одновременных ветках устанавливается ровно один раз',async()=>{
 const calls=[];let installed=false;
 const pin={name:'demo',version:'3.0',archive:'C:/in/demo.whl',language:'python',integrity:'sha256:'+'a'.repeat(64)};
 const proposal={...pin,state:'not_found',source:'distribution-lock',kind:'install'};
 const f=createFlow({[name]:async a=>{
  calls.push(a);
  if(a.op==='help')return envelope(installed?{selection:{kind:'library',name:'demo',language:'python',version:'3.0'}}:{proposal});
  if(a.catalog)return envelope({total:0,proposal,manager:'C:/native/packages.mjs'});
  if(a.script_path){installed=true;return envelope({state:'completed',exit_code:0})}
  if(a.code)return envelope({state:'completed',exit_code:0,stdout:{text:'a'.repeat(64)}});
  throw Error('Unexpected operation');
 }},{catalog:[schema]});
 const requests=await Promise.all([f.ensure('demo',{approved:pin}),f.ensure('demo',{approved:pin})]);
 assert.equal(calls.filter(x=>x.script_path).length,1);assert(requests.every(x=>x.choice.version==='3.0'));
});
await check('F70',[163,165,171],'Уже полученное полное тело с превышенным бюджетом не должно проникнуть в зависимый шаг',async()=>{
 const {f,calls}=make(()=>envelope({job_id:'calculation',state:'completed',stdout:{text:'{"message":"Слишком много"}'}}));
 await assert.rejects(f.data('document.read',{},{maxBytes:10}));assert.equal(calls.length,1);
});
await check('F71',[171,172,185],'Фальшивые счётчики токенов и отрицательная стоимость не должны выглядеть как измерение модели',async()=>{
 const {f}=make();
 assert.throws(()=>f.profile({model_calls:-2}));assert.throws(()=>f.profile({cost:NaN}));
 assert.throws(()=>f.profile({input_tokens:2.5}));assert.throws(()=>f.profile({currency:'рублей'}));
 const x=f.profile({model_calls:0,output_tokens:0,cost:0,currency:'RUB'});assert.equal(x.model.cost,0);
});
await check('F72',[147,161,168,172],'Параллельные чтения с одним ключом не дают соседу изменять чужой результат',async()=>{
 const {f,calls}=make(()=>envelope({items:[17]}));const a={op:'object.read',inputs:{ref:'x'}};
 const [x,y]=await Promise.all([f.native(a,{readOnly:true,version:1}),f.native(a,{readOnly:true,version:1})]);
 x.structuredContent.items[0]=100;assert.equal(y.structuredContent.items[0],17);assert.equal(calls.length,1);
});
const failed=results.filter(r=>!r.ok);
if(process.argv[3])await writeFile(process.argv[3],JSON.stringify({results},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({total:results.length,failed:failed.map(x=>[x.id,x.why.slice(0,95)])}));
if(failed.length&&!process.argv[3])process.exitCode=1;
