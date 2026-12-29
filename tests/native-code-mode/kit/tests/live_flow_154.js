// Body for the stock Code Mode executor. Inputs are local fixture identifiers.
const name='mcp__native_js__js',assert=(v,n)=>{if(!v)throw Error(n)};
const init=await tools.mcp__native_js__js({title:'Загрузить проверенную библиотеку рабочего выпуска',op:'kit',output_format:'raw'});
const kit=init.structuredContent;
assert(!init.isError && kit?.version===plan.version && kit.sha256===plan.digest,'unverified kit');
const make=eval(kit.script),create=()=>make(tools,{catalog:()=>ALL_TOOLS,resources:kit.resources});
const results={};
async function test(key,fn){
  if(!plan.tests.includes(key))return;
  try{results[key]={value:await fn(create())}}
  catch(e){results[key]={error:String(e.message||e).slice(0,210)}}
}
await test('choice',async f=>{
  const listed=f.map('native_js').filter(x=>x.name===name);
  const exact=await f.discover(name,true);
  const profile=f.check(await f.call(name,{op:'profile',title:'Сверить версию подключения',output_format:'raw'}));
  const value=f.adapt(profile,'value');
  const choices=await f.choose(['Сравнить две таблицы и проверить уникальность ключей','Какая библиотека проверяет версии semver в Node.js?']);
  const pick=choices[0], inputs={before:[{id:0,qty:1},{id:0,qty:2}],after:[{id:1,qty:3}],key:'id'};
  const audit=await f.auto(pick,{'op/table.diff':{inputs},python:{code:"raise RuntimeError('unexpected')"}},{title:'Обнаружить дубликат ключа на первой стороне'});
  const available=await f.ensure('Проверить номер версии через semver',{language:'node'});
  const before=f.profile();f.clear();
  let refused=false;
  try{await f.auto(pick,{'op/table.diff':{inputs}})}catch{refused=true}
  return {listed:listed.length,found:exact.name===name,profile:value?.version??value?.connection?.version??!!value,
    key:pick.key,n:choices.length,audit:audit.value?.ok,issues:audit.value?.issues?.length,installed:available.installed,
    choice:available.choice?.kind,refused,before:before.tools,after:f.profile().tools,model:before.model}
});
await test('denied',async f=>{
  try{
    await f.data('calc.update',{name:'denied'+plan.id,key:'id',formulas:{total:'qty * price'},sums:['total'],source:[{id:1,qty:7,price:11}]},{title:'Проверить отказ записи вне разрешённого проекта'});
  }catch(err){
    const message=String(err.message||err);
    return {refused:true,diagnosis:message.includes('PermissionError'),action:message.includes('inputs.storage')};
  }
  throw Error('Unexpected access to the isolated default store');
});
await test('pages',async f=>{
  const args={storage:plan.storage,name:'invoice'+plan.id,key:'id',formulas:{total:'qty * price'},sums:['total']};
  const source=Array.from({length:9},(_,i)=>({id:i+1,qty:i+1,price:13}));
  const a=await f.data('calc.update',{...args,source},{title:'Сохранить исходный расчёт девяти позиций'});
  const b=await f.data('calc.update',{...args,if_version:a.version,changes:[{id:9,qty:10}]},{title:'Исправить количество только последней позиции'});
  const read=(version,start)=>f.data('calc.page',{name:args.name,storage:args.storage,version,start,limit:4},{title:'Сверить строки расчёта от '+(start+1)});
  const seen=[];
  const page=await f.pages(async offset=>{seen.push(offset);return read(b.version,offset)},
    {first:0,expected:9,next:q=>q.next,key:r=>r.id,checkPage:r=>r.version===b.version&&r.total===9});
  const table=f.adapt({structuredContent:page},'table');
  const independent=table.rows.reduce((sum,r)=>sum+Number(r.total),0);
  const report=await f.run({stale:()=>read(a.version,0),forbidden:{deps:['stale'],run:()=>1},independent:()=>independent});
  return {original:Number(a.totals.total),updated:Number(b.totals.total),reused:b.reused_rows,computed:b.calculated_rows,
    pages:page.pages,parts:seen,rows:page.count,last:table.rows.at(-1).id,total:independent,complete:page.complete,
    independent:report.results.independent,status:report.status,err:String(report.errors.stale?.message||'').trim().split('\n').at(-1).trim().slice(-108)}
});
await test('stream',async f=>{
  const a=await f.native({title:'Создать поток с границей внутри символа',language:'python',code:'import sys\nsys.stdout.write("a" + "Ж" * 18000 + "END")\n',
    mode:'isolated',yield_after_ms:1});
  const item=a.structuredContent;
  const bytes=await f.stream(item.job_id,'stdout',{title:'Собрать байты потока с контролем смещений',maxBytes:40000});
  let correct=bytes.data[0]===97;
  for(let i=1;i<=36000;i++)correct=correct&&bytes.data[i]===(i%2?208:150);
  return {pages:bytes.pages,bytes:bytes.bytes,digest:bytes.sha256,correct,tail:Array.from(bytes.data.slice(-3)),state:item.state,exit:item.exit_code}
});
await test('checkpoint',async f=>{
  let executions=0;
  const probe=async flow=>{
    const steps={price:{version:'q17-p89',pure:true,verify:value=>value===1513,run:()=>{executions++;return 17*89}},
      qty:()=>17,average:{deps:['price','qty'],run:({price,qty})=>price/qty}};
    return flow.run(steps,{checkpoint:flow.checkpoint('approved'+plan.id,{storage:plan.storage}),scope:plan.id,environment:plan.version})
  };
  const a=await probe(f),b=await probe(create());
  return {ok:[a.ok,b.ok],value:b.results.average,executions,reused:b.trace.some(x=>x.reused===true),
    cold:f.capacity({freeMB:380,cpus:6,diskFreeMB:700}),warm:f.capacity({freeMB:4096,cpus:6,diskFreeMB:12000})}
});
await test('recipe',async f=>{
  const id='verify'+plan.id;
  const source={storage:plan.storage,name:id,steps:[{id:'rate',op:'binding',name:'price',inputs:{$param:'qty'},fixture:979}],
    tests:[{params:{qty:11},expected:979}]};
  const saved=await f.data('recipe.save',source,{title:'Сохранить рецепт с проверяемой внешней привязкой'});
  const got=await f.data('recipe.plan',{ref:id,storage:plan.storage},{title:'Получить договорённую версию рецепта'});
  let calls=0;
  const binding=async qty=>{calls++;const out=await f.native({language:'python',title:'Проверить реальную привязку на другом количестве',
    inputs:{qty},code:'print(native_values["qty"] * 89)'});return Number(out.structuredContent.stdout.text.trim())};
  const reply=await f.recipe(got,{qty:17},{price:binding},{hash:saved.hash});
  let changed=false;try{await f.recipe(got,{qty:20},{price:binding},{hash:'changed'})}catch{changed=true}
  return {ok:reply.ok,value:reply.results.rate,testCount:got.tests,calls,changed,hashMatches:saved.hash===got.ref.hash}
});
await test('edit',async f=>{
  const ref='price'+plan.id,code='quantity = 17\nprice = 83\ntotal = quantity * price\nprint(total)';
  const a=await f.native({title:'Получить исходную сумму',language:'python',code,code_ref:ref});
  const buf=a.structuredContent;
  const b=await f.native({title:'Исправить цену и сохранить именно второй исходник',edit:{ref,changes:[{start:2,text:'price = 89'}]},save_source:plan.path,yield_after_ms:1});
  const d=b.structuredContent;
  return {a:Number(buf.stdout.text),b:Number(d.stdout.text),ref:buf.source_revision.ref===ref,
    versions:[buf.source_revision.version,d.source_revision.version],saved:d.source_file?.state,ok:d.source_file?.ok,sha:d.source_file?.sha256}
});
await test('advice',async f=>{
  const choices=await f.choose([
    "Проверь активную версию Native в этом чате, ничего не меняй",
    "Найди несовместимые имена Python в папке проекта, не импортируя их",
    "Сохрани только проверенную вторую версию уже выполненной ячейки в расчёт.py без повторного запуска",
    "В исходнике предыдущей ячейки замени одну строку, пока не запускай",
    "Fork the saved cell without running its code",
    "Show the source of the last Native cell without executing anything",
    "Перечисли сохранённые переменные подключения, без значений",
    "Выгрузи только сохранённое значение по имени и версии",
    "Не записывай скрипт, посчитай 23 * 17 устно",
    "Покажи вкладки настроек Native"
]);
  const [version,diagnose,exportCell,edit,fork,show,list,read,answer,settings]=choices;
  const operations=[version.key,diagnose.key];
  const steps=choices.slice(2).map(c=>[c.kind,c.hint,c.action??null,c.run??null]);
  const blocked=[];
  for(const choice of choices.slice(2)){
    let denied=false;
    try{await f.auto(choice,{[choice.hint]:{},'op/object.put':{},python:{code:'raise AssertionError()'}})}
    catch(e){denied=/Нет разрешённой ветки/u.test(e.message)}
    blocked.push(denied)
  }
  for(const [pick,key,inputs]of [[version,'op/profile',{limit:1}],[diagnose,'op/doctor',{language:'node'}]]){
    let refused=false;
    try{await f.auto(pick,{[key]:{inputs}})}catch(e){refused=/историю вызовов|имён проекта/u.test(e.message)}
    blocked.push(refused)
  }
  const touches=[version.launch?.inputs?.limit,diagnose.launch?.inputs?.language];
  const a=await f.auto(version,{'op/profile':{}},{title:'Проверить только версию без истории'});
  const b=await f.auto(diagnose,{'op/doctor':{}},{title:'Сверить имена файлов Python без импорта'});
  const profile=a.value,doc=b.value;
  return {operations,steps,blocked,touches,
    version:profile.connection?.active?.version,diagnosed:Object.keys(doc.languages??{}),
    hints:[exportCell.detail.includes('save_source'),edit.detail.includes('run:false'),fork.detail.includes('fork'),show.detail.includes('show'),list.detail.includes('list'),read.detail.includes('load_versions'),answer.hint==='answer',settings.detail.includes('native_settings')],
    versionOnly:profile.recent?.length??null,ran:doc.runs_code}
});
await test('references',async f=>{
  const ref='guard'+plan.id;
  const request=args=>tools.mcp__native_js__js({...args,output_format:'raw'});
  const start=await f.native({language:'python',code_ref:ref,code:"print(17*83)",title:'Сохранить исходник для проверки отказов'});
  const edit={ref,changes:[{start:1,text:'print(99)'}]};
  const bad=await request({title:'Убедиться в отказе подмены рабочей папки',edit,cwd:plan.storage});
  const invalid=await request({title:'Проверить несовместимые параметры просмотра',edit:{ref,action:'show'},mode:'session'});
  const message=r=>r.content.map(t=>t.text??'').join(' ');
  const fork=await f.native({title:'Ответвить исходник без исполнения',edit:{ref,action:'fork',run:false},code_ref:ref+'B'});
  const preview=await f.native({title:'Показать первую строку исходной ветки',edit:{ref,action:'show',start:1,end:1}});
  const shown=message(preview);
  return {a:Number(start.structuredContent.stdout.text),refusal:[!!bad.isError,!!invalid.isError],
    inherited:message(bad).includes('cwd')&&message(bad).includes('interpreter'),
    incompatible:message(invalid).includes('не запускает код'),source:shown.includes('17*83')&&!shown.includes('99)'),
    forked:!fork.isError&&!fork.structuredContent?.job_id}
});
text(JSON.stringify(results))
