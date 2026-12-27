// Check the arguments received by the host rather than the label printed in a response.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile,readdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const plugin=process.env.NATIVE_TEST_PLUGIN||path.resolve(import.meta.dirname,'../plugins/native-code-mode');
const base=path.join(plugin,'native-releases');
const [engine]=await readdir(base);
const file=name=>path.join(base,engine,name);
const open=name=>import(pathToFileURL(file(name+'.mjs')));
const {createFlow}=await open('native-flow');
const {addInlineLanguageOptions,normalizeNodeInvocation,inlineLanguageInvocation}=await open('native-inline-routing');
const {executionTools}=await open('native-execution');
const name='mcp__native_js__js';
const ok=()=>({content:[],structuredContent:{value:0}});
function harness(receiver=ok,host={},other={}){
  const events=[];
  const flow=createFlow({...other,[name]:async a=>{events.push(a);return receiver(a)}},host);
  return {events,flow};
}
test('Схема сохраняет сторонние требования и делает заголовок обязательным даже без исходного поля',()=>{
  for(const old of [{code:{},title:{type:'string',maxLength:77}},{code:{}}]){
    const tool={inputSchema:{properties:{...old,output_format:{description:''}},required:['code','trace']}};
    addInlineLanguageOptions(tool,executionTools);
    assert.deepEqual(tool.inputSchema.required,['title','trace']);
    const {title}=tool.inputSchema.properties;
    assert.equal(title.minLength,1);assert.equal(title.maxLength,old.title?.maxLength||80);
    assert(!RegExp(title.pattern).test('   '));assert(RegExp(title.pattern).test('Проверить цену'));
    assert(tool.description.indexOf('title')<120);
  }
});
for (const language of ['node','js','javascript']) {
  test('Node.js · сохранение параметров и прав '+language,async()=>{
    const args=Object.freeze({title:'Число заявок',code:'nodeRepl.write(7)',language,source_type:'javascript',inputs:{n:7},session_id:'a'});
    const msg=Object.freeze({method:'tools/call',id:0,params:Object.freeze({name:'js',arguments:args,_meta:{sessionId:'a'}})});
    const normalized=normalizeNodeInvocation(msg);
    assert.deepEqual(normalized.params.arguments,{title:args.title,code:args.code,inputs:{n:7},session_id:'a'});
    assert.equal(normalized.params._meta,msg.params._meta);
    assert.equal(inlineLanguageInvocation(normalized),undefined);
    assert.equal(args.language,language);
    for(const extension of ['js','mjs','cjs']){
      const file=normalizeNodeInvocation({...msg,params:{name:'js',arguments:{language,script_path:'check.'+extension,args:['two words']}}});
      assert.deepEqual(inlineLanguageInvocation(file),{runScript:true});
      assert.deepEqual(file.params.arguments.args,['two words']);
    }
    const {events,flow}=harness();
    await flow.call(name,{language,code:args.code});
    assert.match(events[0].title,/Node\.js/);
  });
}
test('Смешанные команды, ожидания, .py и чужие запросы не направляются на выполнение в Node',()=>{
  for (const extra of [{op:'help'},{catalog:{}},{values:'list'},{job_id:'one'},{job_ids:['one']},{wait_ms:5},{edit:{}},{stream:'stdout'},{script_path:'a.js'},{source_type:'typescript'},{language:'bun'},{language:'ToString'}]) {
    const m={id:1,method:'tools/call',params:{name:'js',arguments:{language:'node',code:'throw Error()',...extra}}};
    assert.equal(normalizeNodeInvocation(m),m);
  }
  for(const path of ['test.py','test.ps1','test.ts','test.json','no-extension']){
    const m={id:1,method:'tools/call',params:{name:'js',arguments:{script_path:path,language:'node'}}};
    assert.equal(normalizeNodeInvocation(m),m);
    assert(inlineLanguageInvocation(m).error);
  }
  for (const m of [{method:'tools/call',params:{name:'js',arguments:{language:'node',code:'0'}}},{id:1,method:'tools/call',params:{name:'another',arguments:{language:'node',code:'0'}}}])
    assert.equal(normalizeNodeInvocation(m),m);
});
test('Текст переносимого клиента идентичен установленному примеру',async()=>{
  const h=createHash('sha256').update('('+createFlow.toString()+')').digest('hex');
  assert.equal((await readFile(file('flow.sha256'),'utf8')).trim(),h);
  const doc=await readFile(path.join(plugin,'skills/native-execution/references/workbench.md'),'utf8');
  assert(doc.includes('const expectedHash = "'+h+'"'));
});
test('Явное описание не меняет исходный объект и остаётся у соответствующей ветки',async()=>{
  const {flow,events}=harness();
  const inputs=['Проверить артикулы','Найти недостающие строки','Сравнить цены'].map((title,i)=>Object.freeze({title,code:String(i)}));
  await Promise.all(inputs.map(a=>flow.native(a)));
  assert.deepEqual(events.sort((a,b)=>a.code-b.code),inputs.map(x=>({...x,output_format:'raw'})));
});
const cases=[
  [{code:'sensitiveData'},'Node.js'],[{language:'python',title:'Python'},'Python'],
  [{language:'bun',source_type:'typescript',title:'  '},'TypeScript'],[{language:'bun'},'JavaScript в Bun'],
  [{language:'powershell',title:'Native'},'PowerShell'],[{op:'document.read'},'Прочитать документ'],
  [{op:'table.check'},'Проверить строки'],[{script_path:'C:\\Hidden\\audit.py',args:['sensitiveData']},'audit.py'],
  [{script_path:'/Hidden/folder/report.ts'},'report.ts'],[{job_id:'one',stream:'stdout',offset:611},'611'],
  [{job_id:'two',stream:'stderr'},'ошибки'],[{job_ids:['a','b']},'группы запусков'],
  [{job_id:'q',wait_ms:0},'состояние'],[{values:'put'},'Сохранить данные'],[{catalog:{query:'sensitiveData'}},'каталоге'],
  [{edit:{action:'rerun'}},'Повторить запуск'],[{show_error:true},'причину сбоя']
];
for(const [input,part] of cases){
  test('До отправки · '+part,async()=>{
    const {flow,events}=harness();
    await flow.call(name,Object.freeze(input));
    const {title}=events[0];
    assert(title.includes(part)&&title.length<=80&&title.trim()!==part.split(' ').slice(-1)[0],title);
    assert.doesNotMatch(title,/Hidden|sensitiveData/);
  });
}
test('Сжатие пробелов и граница UTF-16 не разрывают суррогатную пару',async()=>{
  const {flow,events}=harness();
  await flow.native({title:'  Измерить\n'+'м'.repeat(70)+'🔎'.repeat(20)});
  const t=events[0].title;assert(t.startsWith('Измерить м')&&t.length===79&&!t.includes('\n'));
  assert.doesNotMatch(t,/[\uD800-\uDBFF]$/);
});
test('У ожидания своя подпись и нет повторного исполнения программы',async()=>{
  const {flow,events}=harness(a=>({structuredContent:{job_id:'123',state:a.job_id?'completed':'running'}}));
  await flow.native({code:'no_repeat()',title:'Собрать ведомость'});
  assert.equal(events.length,2);assert.equal(events[1].title,'Дождаться результата · Собрать ведомость');
  assert.equal(events[1].job_id,'123');assert(!events[1].code);
});
test('Запрос к стороннему MCP не получает полей Native',async()=>{
  const foreign=Object.freeze({term:'test'});
  const {flow}=harness(ok,{}, {other:async a=>{assert.equal(a,foreign);return ok()}});
  await flow.call('other',foreign);
});
test('Известный метод без повторного поиска, явное обновление схемы',async()=>{
  let found=0;
  const {flow}=harness(ok,{catalog:[{name,description:'already loaded'}]}, {tool_search:async()=>{found++;return {tools:[{name}]}}});
  await flow.native({code:'1'});assert.equal(found,0);
  await flow.discover(name,true);assert.equal(found,1);
});
test('Похожее название сброса никогда не подменяет исполнение',async()=>{
  const reset='mcp__native_js__exec_session_reset';const lookups=[];
  const {flow,events}=harness(ok,{}, {[reset]:async()=>assert.fail('wrong route'),tool_search:async q=>{
    lookups.push(q);return {tools:q.limit===1?[{name:reset}]:[{name:reset},{name}]};
  }});
  await flow.native({code:'x'});
  assert.equal(lookups[0].query,'native_js js script_path');
  assert.deepEqual(lookups.map(q=>q.limit),[1,8]);assert.equal(events.length,1);
});
test('Отсутствие нужного метода останавливает запуск до вызова',async()=>{
  const {flow,events}=harness(ok,{}, {tool_search:async()=>({tools:[{name:'mcp__native_js__exec_session_reset'}]})});
  await assert.rejects(flow.native({code:'x'}),/нет/);assert.equal(events.length,0);
});
test('Совпадающие чтения по-прежнему объединяются, разные команды разделены',async()=>{
  const {flow,events}=harness();
  const invoke=a=>flow.call(name,a,{readOnly:true,version:'v2'});
  await Promise.all([invoke({op:'table.page'}),invoke({op:'table.page'}),invoke({op:'table.check'})]);
  assert.equal(events.length,2);
  assert.deepEqual(new Set(events.map(a=>a.title)),new Set(['Прочитать страницу таблицы','Проверить строки таблицы']));
});
