import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {resolve,join} from 'node:path';
import {readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN??join(import.meta.dirname,'../plugins/native-code-mode'));
const releases=await readdir(join(plugin,'native-releases'));
assert.equal(releases.length,1);
const imp=async f=>import(pathToFileURL(join(plugin,'native-releases',releases[0],f+'.mjs')));
const {workbench}=await imp('native-workbench');
const {addInlineLanguageOptions}=await imp('native-inline-routing');
const {executionTools}=await imp('native-execution');
const inert=new Proxy({},{get(_t,name){throw Error('Lookup attempted to invoke '+String(name))}});
const explain=async (inputs={},mode='raw')=>{
  const args=Object.freeze({title:'Найти действие',op:'help',inputs:Object.freeze(inputs),output_format:mode});
  const {result}=await workbench(args,{activity:inert,auth:inert,session:inert});
  assert.equal(result.content.length,1);
  if(mode==='report'&&inputs.query){
    assert(!result.structuredContent);assert(!result.content[0].text.trimStart().startsWith('{'));
    return result.content[0].text;
  }
  const data=JSON.parse(result.content[0].text);
  if(mode==='raw')assert.deepEqual(result.structuredContent,data);
  return data;
};
test('help resolves every live section, exact op and field list using one source',async()=>{
  const index=await explain();
  assert(Array.isArray(index.operations));
  const all={};
  for(const topic of index.operations){
    const section=await explain({topic});
    for(const [name,fields] of Object.entries(section.operations)){
      assert.equal(name.split('.')[0],topic);
      assert.deepEqual((await explain({action:name})).operations,{[name]:fields});
      assert.deepEqual((await explain({query:name})).operations,{[name]:fields});
      all[name]=fields;
    }
  }
  assert.equal(Object.keys(all).length,47);assert.equal(Object.hasOwn(all,'language'),false);
});
const phrases=[
 ['catalog','показать каталог установленных программ'],
 ['help','открыть справку по операциям'],
 ['api','модули SDK для работы с таблицами'],
 ['kit','пакет зависимых вызовов в Code Mode'],
 ['kit','подготовить граф зависимостей для пакетного расчёта'],
 ['table.write','сохранить таблицу в Parquet'],
 ['calc.page','показать следующую страницу расчёта'],
 ['object.put','сохранить новый объект'],
 ['object.list','список версий объекта'],
 ['object.info','проверить хеш объекта'],
 ['object.read','прочитать значение объекта'],
 ['object.fork','создать ветку объекта'],
 ['object.restore','вернуть старую версию объекта'],
 ['snapshot.save','сохранить снимок переменных'],
 ['snapshot.watch','автоматически сохранять переменные Python'],
 ['snapshot.unwatch','прекратить отслеживание переменных'],
 ['index.update','обновить индекс проекта'],
 ['recipe.save','сохранить рецепт'],
 ['recipe.impact','какие зависимости у рецепта'],
 ['recipe.run','выполнить рецепт'],
 ['recipe.export','экспортировать рецепт'],
 ['recipe.import','импортировать пакет рецепта'],
 ['recipe.parameters','параметры рецепта'],
 ['checkpoint.put','записать контрольную точку'],
 ['view','показать график времени в виджете'],
 ['profile','расход текущего подключения и время вызовов'],
 ['doctor','проверить доступность сред и библиотек'],
 ['table.diff','сравнить две таблицы Excel по ключу артикула'],
 ['table.check','проверка единиц и пропусков в таблице поставщика'],
 ['document.read','вынуть текст из PDF по страницам'],
 ['document.diff','разница между редакциями документа Word'],
 ['document.verify','проверь качество распознавания документа'],
 ['query','запрос DuckDB SQL по CSV'],
 ['index.search','найти фразу по содержимому в индексе проекта'],
 ['index.source','показать ячейку из индекса'],
 ['index.impact','какие материалы проекта затронуты тегами'],
 ['recipe.test','тест рецепта'],
 ['recipe.search','найди готовый рецепт обработки'],
 ['recipe.resume','продолжить выполнение рецепта после обрыва'],
 ['recipe.plan','какие привязки и шаги у рецепта'],
 ['calc.total','разовая сумма сметы'],
 ['calc.update','пересчитать изменившиеся строки сметы'],
 ['profile','сколько времени и токенов ушло'],
 ['object.trace','откуда появились значения набора'],
 ['checkpoint.get','восстановить контрольную точку'],
 ['object.page','прочитать диапазон байтов объекта'],
 ['table.page','следующие строки сохранённой таблицы'],
 ['doctor','доступные интерпретаторы и среды'],
 ['snapshot.load','загрузить сохранённый снимок переменных'],
 ['engineering.check','сверить требования и позиции ведомости со спецификацией'],
 ['table.diff','compare spreadsheets by key'],
 ['document.read','extract PDF text'],
 ['profile','latency and token usage'],
 ['object.trace','dataset provenance'],
 ['index.impact','affected project sources'],
 ['recipe.plan','plan workflow steps']
];
test('each current operation has at least one task phrased without its id',async()=>{
  const expected=new Set();
  for(const topic of (await explain()).operations){
    for(const key of Object.keys((await explain({topic})).operations))expected.add(key);
  }
  assert.deepEqual(new Set(phrases.map(row=>row[0])),expected);
});
for(const [expected,query]of phrases)test('task: '+query,async()=>{
  const data=await explain({query});
  const candidates=Object.keys(data.operations);
  assert.equal(candidates[0],expected,JSON.stringify(candidates));
  assert(!data.field,JSON.stringify(data.field));
  assert.ok(candidates.length<=3);
  assert.ok(JSON.stringify(data).length<840);
  const report=await explain({query},'report');
  for(const [op,fields]of Object.entries(data.operations))assert(report.includes(op+' — '+fields));
  assert(report.includes(data.input));
});
for(const [field,query]of [
  ['catalog','найти пакет для сканов PDF'],['catalog','какие библиотеки работают со схемами'],
  ['catalog','какой инструмент установлен для работы с PDF'],
  ['job_ids','дождаться пакета фоновых задач'],
  ['language','выполнить командлеты PowerShell'],['language','выполнить исходный код Python'],
  ['language','запустить TypeScript в Bun'],['script_path','запустить файл отчёта .ps1'],
  ['code','искать через rg.exe в каталоге'],['code','проверить Git diff'],
  ['save_as','передать переменные между Python и Bun'],['language','выполнить inline скрипт на Python'],
  ['edit','исправь строки ячейки'],['job_id','дождись фонового запуска'],
  ['job_ids','дождись нескольких фоновых задач'],['catalog','установленные библиотеки чтения PDF'],
  ['save_as','передать данные между Python и Bun'],['script_path','запустить готовый скрипт']
])test('field: '+query,async()=>{
  const r=await explain({query});
  assert.equal(r.field?.name,field);assert.equal(Object.keys(r.operations).length,0);assert((await explain({query},'report')).includes(r.field.hint));
});
test('query validation, unsupported tasks, exact topic scoping and inert input',async()=>{
  for(const p of [{query:null},{query:''},{query:5},{query:'x'.repeat(257)},{query:'?',topic:'__proto__'},{query:'a',action:'table.page'}]){
    await assert.rejects(explain(p));
  }
  for(const query of ['__proto__','[](?://','constructor','XYZ12345notknown','(x+)+$'.repeat(31)]){
    assert.deepEqual((await explain({query})).operations,{});
  }
  const list=await explain({query:'сравнить документы',topic:'table'});
  assert.deepEqual(Object.keys(list.operations),['table.diff']);
  assert.equal(list.field,undefined);
  await assert.rejects(workbench({op:'help',code:'throw 42',inputs:{query:'x'}},{}));
});
test('shared entry describes the language, action and service boundaries',()=>{
  const input={name:'js',description:'',inputSchema:{type:'object',properties:{title:{},code:{},output_format:{description:''}},required:['code']}};
  addInlineLanguageOptions(input,executionTools);
  for(const key of ['Python','PowerShell','Bun','TypeScript','Node.js','PDF','Excel','таблиц','рецепт','inputs.query','apply_patch','service MCP','job_id','edit','script_path','sql','op doctor','raw','catalog']){
    assert(input.description.toLowerCase().includes(key.toLowerCase()),key);
  }
  assert(input.description.split('Node.js only:')[0].length<2600);
  assert(input.description.includes('op:"profile"'));
  assert(input.description.includes('catalog:{query:'));
  assert.match(input.inputSchema.properties.catalog.description,/items .+results\[\]\.items/);
});
