// Public contracts only. Do not start a child process or a test session here.
import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {resolve,join} from 'node:path';
import {readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {randomUUID} from 'node:crypto';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...other]=await readdir(join(plugin,'native-releases'));
assert(!other.length);
const load=name=>import(pathToFileURL(join(plugin,'native-releases',tag,'native-'+name+'.mjs')));
const {addInlineLanguageOptions,topics,inlineJobOperation,normalizeNodeInvocation}=await load('inline-routing');
const {prepareProjectCall,resolveProjectPython}=await load('project');
const {workbench}=await load('workbench');
const {activity}=await load('activity');
const {executionTools,nativeExecution}=await load('execution');
const {createFlow}=await load('flow');
const {observeJobs}=await load('job-observation');
const {taskPlan}=await load('task-choices');
const {recommend}=await load('operation-help');
const args={title:'Выбрать действие',op:'help',output_format:'raw'};
const ask=async(inputs,additional={})=>(await workbench({...args,inputs},{auth:{},packages:{root:plugin},...additional})).result.structuredContent;
test('Tool discovery exposes the same 46 operations as dispatch and keeps the catalog alias',async()=>{
 const tool={inputSchema:{properties:{code:{},output_format:{description:''}},required:['code']}};
 addInlineLanguageOptions(tool,executionTools);
 const p=tool.inputSchema.properties;
 assert.equal(Object.keys(topics).length,46);
 assert.deepEqual(p.op.enum,[...Object.keys(topics),'catalog']);
 assert.equal(p.wait_ms.maximum,15000);
 assert.equal(p.wait_total_ms.minimum,1);
 assert.equal(p.wait_total_ms.maximum,300000);
 assert.ok(tool.description.split('Node.js only:')[0].length<2600);
 for(const name of Object.keys(topics)){
   const r=await ask({action:name});
   assert.deepEqual(r.operations,{[name]:topics[name]});
 }
});
const routes=[
 ['Анализ последствий изменения файла в индексе проекта','index.impact'],
 ['Какие документы нужно обновить после изменения исходного файла в индексе проекта?','index.impact'],
 ['Какие файлы зависят от изменённого файла?','index.impact'],
 ['Определить влияние правки исходника в проекте по индексу','index.impact'],
 ['Which project documents depend on the modified file?','index.impact'],
 ['Проследить происхождение числа до исходной строки в таблице','object.trace'],
 ['Показать из каких исходных строк получено число в расчёте','object.trace'],
 ['Найти одинаковые строки в Excel файле без учёта различий количества','table.check'],
 ['Проверить единицы, количества и итоги в двух ведомостях','table.check'],
 ['Вычитать страницы таблицы по идентификатору результата','table.page'],
 ['Сверить источники через engineering.check','engineering.check'],
 ['Узнать происхождение через object.trace','object.trace']
];
test('Single discovery agrees with an ordered batch for read-only analytical questions',async()=>{
 const replies=(await ask({queries:routes.map(r=>r[0])})).results;
 for(const [i,[query,op]] of routes.entries()){
   assert.equal((await ask({query})).selection?.op,op,query);
   assert.equal(replies[i].selection?.op,op,query);
 }
});
test('Changes still target the file or the previous revision, never an analysis based on a single word',()=>{
 for(const query of ['Отредактируй файл проекта с описанием последствий изменения','Измени исходный файл проекта и убери зависимость']){
   assert.equal(recommend(topics,{query}).hostTool?.name,'apply_patch',query);
 }
 for(const query of ['Проверить версию зависимостей модуля','Найти первоисточник строки в индексе проекта','Что за ошибка в исходном коде проекта','Что изменено в рецепте расчёта']){
   assert(!['object.trace','index.impact'].includes(recommend(topics,{query}).intent),query);
 }
});
test('Money versus formatting, floating point and unrelated totals',()=>{
 for(const query of ['Точные денежные расчёты','Точный денежный расчёт в TypeScript','Вычислить точную сумму денежных значений без ошибок двоичной арифметики','Exact monetary calculations without floating point']){
   assert.ok(taskPlan(query).scope.has('decimal.js'),query);
 }
 for(const query of ['Вычислить контрольную сумму файла','Сложить несколько чисел','Точный расчёт координат','Форматировать цену в рублях','Проверить десятичный разделитель']){
   assert(!taskPlan(query).scope.has('decimal.js'),query);
 }
});
const root='C:\\Projects\\Model';
const auth={cwd:root,state:{permissionProfile:{type:'disabled'}}};
const env=dir=>({language:'python',interpreter:root+'\\'+dir+'\\Scripts\\python.exe'});
const inspector=(...environments)=>async(_,q)=>({root:q.root,environments,matches:q.queries.map(()=>null)});
test('Project file and inline choose the same checked interpreter, including .runtime/python',async()=>{
 for(const dir of ['venv','env','.venv','.runtime\\python']){
   const py=env(dir), inspectEnvironment=inspector(py), query='Запустить готовый файл build.py без правок';
   for(const a of [{language:'python',code:'print(1)'},{script_path:'build.py'}]){
     const actual=await resolveProjectPython({...a,project:true},auth,inspectEnvironment);
     assert.equal(prepareProjectCall(actual,auth).interpreter,py.interpreter);
   }
   for(const inputs of [{project:true,query},{queries:[{project:root,query}]}]){
     const r=await ask(inputs,{auth,inspectEnvironment});
     const row=r.results?.[0]??r;
     assert.equal(row.field.name,'script_path');
     assert.equal(row.selection.file,true);
     assert.deepEqual(row.selection.launch,{language:'python',project:root,interpreter:py.interpreter});
   }
 }
});
test('An ambiguous or missing interpreter cannot fall through to shared Python',async()=>{
 const a={project:true,language:'python',code:'print(1)'};
 for(const options of [[],[env('env'),env('venv')],[env('..\\outside')]]){
   await assert.rejects(resolveProjectPython(a,auth,inspector(...options)));
   const row=await ask({query:'Выполнить файл test.py без правок',project:true},{auth,inspectEnvironment:inspector(...options)});
   assert.equal(row.selection,undefined);assert(row.projectError);
 }
 const priority=await resolveProjectPython(a,auth,inspector(env('env'),env('.venv')));
 assert.equal(priority.interpreter,env('.venv').interpreter);
 const pinned={...a,interpreter:env('env').interpreter};
 assert.equal(await resolveProjectPython(pinned,auth,()=>assert.fail()),pinned);
});
test('Code Mode file execution uses explicit matching branches and never evaluates metadata',async()=>{
 const calls=[];
 const f=createFlow({mcp__native_js__js:async a=>{
   if(a.op==='help')return {structuredContent:await ask(a.inputs)};
   if(a.op==='doctor')return {structuredContent:{languages:{julia:{state:'found'}}}};
   calls.push(a);return {structuredContent:{state:'completed',exit_code:0}};
 }});
 for(const [file,lang]of [['build.ts','bun'],['app.py','python'],['count.ps1','powershell'],['total.mjs','node'],['feed.jl','julia']]){
   const choice=await f.choose('Запустить готовый файл '+file+' без правок');
   assert.equal(choice.key,lang);assert.equal(choice.file,true);
   const id=calls.length;
   for(const bad of [{code:'wrong'},{script_path:file,code:'other'},{script_path:'data.txt'},{script_path:file,language:'node'}])
     await assert.rejects(f.auto(choice,{[lang]:bad}));
   assert.equal(calls.length,id);
   await f.auto(choice,{[lang]:{script_path:file,args:['two words']}});
   assert.equal(calls.length,id+1);assert.equal(calls.at(-1).script_path,file);
   assert.equal(calls.at(-1).language,lang);assert(!('code'in calls.at(-1)));
 }
});
test('The portable client only extends waits when the active server declares support',async()=>{
 for(const spec of [{description:'legacy'},{description:'wait_total_ms?: number'},{description:'extended',inputSchema:{properties:{wait_total_ms:{maximum:300000}}}}]){
   const calls=[],id=randomUUID(),name='mcp__native_js__js';
   const client=createFlow({[name]:async a=>{
     calls.push(a);return {structuredContent:{job_id:id,state:calls.length===1?'running':'completed',exit_code:calls.length===1?null:0}};
   }},{catalog:[{name,...spec}],now:()=>5});
   await client.native({language:'python',code:'print(1)'},{timeout:42000});
   assert.equal(calls.length,2);
   const wait=calls[1];assert.equal(wait.job_id,id);
   if(spec.description==='legacy'){assert.equal(wait.wait_ms,15000);assert(!('wait_total_ms'in wait));}
   else {assert.equal(wait.wait_total_ms,42000);assert(!('wait_ms'in wait));}
 }
});
test('Group subscription finishes on completion, observing or cancelling does not cancel jobs',async()=>{
 const id=randomUUID(),start=()=>{let finish;const done=new Promise(r=>finish=r);return {done,finish}};
 const job=start(),ctrl=new AbortController();
 const check=signal=>observeJobs({job_ids:[id],wait_total_ms:2000,output_format:'raw'},()=>job,j=>({state:j.finished?'completed':'running'}),signal);
 const aborted=check(ctrl.signal),survives=check();
 ctrl.abort();
 assert.equal((await aborted).structuredContent.pending,1);
 job.finished=true;job.finish();
 assert.equal((await survives).structuredContent.succeeded,1);
});
test('Invalid wait contracts do not authorize any program, with or without a group',async()=>{
 const engine=nativeExecution({});
 try{
  for(const payload of [{job_id:randomUUID(),wait_total_ms:1,wait_ms:1},{job_id:randomUUID(),wait_total_ms:300001},{job_id:randomUUID(),wait_total_ms:0},{job_ids:[randomUUID()],wait_total_ms:-1},{wait_total_ms:1000,code:'0'}]){
    assert.equal(inlineJobOperation(payload),'exec_wait');
    const r=await engine.call({method:'tools/call',id:1,params:{name:'exec_wait',arguments:payload}});
    assert.ok(r.isError);assert.match(r.content[0].text,/wait_total_ms|Код не запускался/);
  }
 }finally{await engine.close()}
});
test('Activity separates runtime, operation and help without logging input, across permission scopes',async()=>{
 const m=activity(()=>10);let i=0;
 for(const a of [{op:'help'},{op:'table.check'},{language:'python',code:'private'},{script_path:'hidden.ts'},{edit:{action:'rerun'}},{job_id:'redacted',wait_total_ms:15000}]){
   const msg=normalizeNodeInvocation({method:'tools/call',id:++i,params:{name:'js',arguments:a}});
   m.begin(msg,'first',50);m.finish(i,'{}',{structuredContent:{state:'running'}});
 }
 const initial=m.get('first');assert.equal(initial.tool_calls,5);
 assert.deepEqual(initial.usage.languages,{python:1,bun:1});
 assert.deepEqual(initial.usage.operations,{'table.check':1});
 assert.equal(initial.usage.lookups.help,1);assert.equal(initial.usage.edits.rerun,1);
 assert.equal(initial.usage.pending_waits,1);assert.equal(initial.usage.extended_waits,1);
 assert(!/private|hidden|redacted/.test(JSON.stringify(initial)));
 initial.usage.languages.python=400;
 assert.equal(m.get('first').usage.languages.python,1);assert.deepEqual(m.get('other').usage.languages,{});
});
