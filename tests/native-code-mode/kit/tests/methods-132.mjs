// Metadata can resolve a task, not replace an explicit Native operation.
import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {mkdtemp,mkdir,realpath,readdir,readFile,writeFile,rm,rename} from 'node:fs/promises';
import {basename,dirname,join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const plug=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...rest]=await readdir(join(plug,'native-releases'));
assert.equal(rest.length,0);
const url=name=>pathToFileURL(join(plug,'native-releases',tag,name));
const {workbench}=await import(url('native-workbench.mjs'));
const {searchPackages,catalogReply}=await import(url('native-package-catalog.mjs'));
const title='Проверить доступность средства';
async function clean(t){
 const parent=await realpath(tmpdir());
 const root=await mkdtemp(join(parent,'native-methods-'));
 assert.equal(dirname(root),parent);
 t.after(async()=>{
   assert.equal(await realpath(root),root);
   assert.ok(basename(root).startsWith('native-methods-'));
   await rm(root,{recursive:true,force:true});
 });
 const lookup=async(query,language,opts={})=>{
  const arg={op:'help',title,inputs:{query,...(language?{language}:{})},output_format:'raw',...opts};
  return (await workbench(arg,{packages:{root},auth:{}})).result;
 };
 const help=async(...args)=>(await lookup(...args)).structuredContent;
 const cat=async(query,language,opts={})=>(await searchPackages(root,{catalog:{query,language,...opts}})).data;
 const put=async(name,obj)=>{
   const p=join(root,name);
   await mkdir(dirname(p),{recursive:true});
   await writeFile(p,JSON.stringify(obj));
 };
 return {root,lookup,help,cat,put};
}
import {randomBytes} from 'node:crypto';
const tasks=JSON.parse(await readFile(new URL('./tasks-132.json',import.meta.url)));
const rootNames=['node','bun','python','powershell'];
async function setup(t){
  const s=await clean(t);
  const names=Object.fromEntries(rootNames.map(k=>[k,'new'+randomBytes(7).toString('hex')]));
  const put=async(name,body)=>{
    const file=join(s.root,name); await mkdir(dirname(file),{recursive:true}); await writeFile(file,body);
  };
  for(const language of ['node','bun']){
    const name=names[language];
    await s.put(language+'/package.json',{dependencies:{[name]:'1.0.0'}});
    const tags=language==='node'?{keywords:['cable','fill','tray']}:{description:'Procurement forecast with stock and lead time'};
    await s.put(language+'/node_modules/'+name+'/package.json',{name,version:'1.0.0',main:'module.js',...tags});
    await put(language+'/node_modules/'+name+'/module.js','throw Error("Catalog imported an untrusted module")');
  }
  const site='python/Lib/site-packages/',py=names.python,ps=names.powershell;
  await put(site+py+'-1.0.0.dist-info/METADATA','Metadata-Version: 2.1\nName: '+py+'\nVersion: 1.0.0\nKeywords: sensor,thermal,calibration\n\n');
  await put(site+py+'-1.0.0.dist-info/top_level.txt','calibrate\n');
  await put(site+'calibrate.py','raise RuntimeError("Catalog imported an untrusted module")');
  await put('powershell/Modules/'+ps+'/1.0.0/'+ps+'.psd1',"@{FunctionsToExport=@('Get-PanelReserve')}");
  return {...s,names};
}
for(const row of tasks)test('Запрос по методике · '+row.key,async t=>{
 const {names,help}=await setup(t);
 const m=await help(row.query);
 assert.equal(m.selection?.name,names[row.lang],JSON.stringify(m.selection));
 assert.equal(m.selection.kind,'library');
 assert.equal(m.selection.language,row.lang);
 assert.equal(m.selection.signal,'metadata');
 assert.equal(m.selection.version,'1.0.0');
 if(row.lang==='python')assert.equal(m.selection.usage,'import calibrate');
 if(row.lang==='bun'&&row.languageSpecified)assert.equal(m.selection.source_type,'typescript');
 assert.equal(m.proposal,undefined);
});
const keep=[
 ['Показать историю версий объекта расчёта заполнения кабельного лотка в Node.js','object.list'],
 ['Восстановить сохранённую контрольную точку для калибровки датчика температуры в Python','checkpoint.get'],
 ['Открыть рецепт прогноза закупок в TypeScript и показать его версию','recipe.search'],
 ['Найти в индексе проекта слова «резерв шкафа» через PowerShell','index.search'],
 ['Проверить таблицу на дубли и пропуски по ключу «заполнение кабельного лотка»','table.check'],
 ['Прочитать страницы PDF с калибровкой датчика температуры','document.read'],
 ['object.info','object.info'],
 ['В Python проверь калибровку датчика температуры без внешних библиотек и покажи версию методики','python']
];
for(const [query,want] of keep)test('Явная команда · '+want,async t=>{
 const {help}=await setup(t);
 const r=await help(query);
 assert.equal(r.selection?.op??r.selection?.language??Object.keys(r.operations)[0],want);
 assert.equal(r.proposal,undefined);
});
test('Без библиотеки выбор не создаёт установку из свободного описания',async t=>{
 const {root,help}=await clean(t);
 for(const row of tasks){
   const m=await help(row.query);
   assert.equal(m.proposal,undefined);
   assert.notEqual(m.selection?.kind,'library');
 }
 assert.deepEqual(await readdir(root),[]);
});
test('Неверная среда или исключённое имя не дают рекомендацию',async t=>{
 const {help,names}=await setup(t);
 const q=tasks[0].query;
 for(const m of [await help(q,'powershell'),await help(q+' Без '+names.node)]){
   assert.notEqual(m.selection?.name,names.node);
   assert.equal(m.proposal,undefined);
 }
});
test('Одного общего слова в описании недостаточно',async t=>{
 const {help}=await setup(t);
 const m=await help('Для датчика положения в Python опиши версию расчёта по входам.');
 assert.notEqual(m.selection?.kind,'library');
 assert.equal(m.proposal,undefined);
});
const independent=[
  [
    "node",
    "В Node.js проверь в ведомости заполнение кабельного лотка на всех трассах. Добавь номер версии сверки."
  ],
  [
    "bun",
    "Сделай прогноз закупок по остаткам на неделю. Сохрани версии для ежемесячной сверки, работай на TypeScript."
  ],
  [
    "python",
    "В Python сверь ведомость и калибровку датчика температуры на контрольных точках."
  ],
  [
    "powershell",
    "Сверь резерв шкафа с ведомостью проекта в PowerShell и покажи итог."
  ]
];
for(const [lang,query]of independent)test('Выбор по содержанию без подсказки о методике · '+lang,async t=>{
  const {help,names}=await setup(t);
  const r=await help(query);
  assert.equal(r.selection?.name,names[lang],JSON.stringify(r.selection));
  assert.equal(r.selection?.signal,'metadata');
});
test('Прямое чтение истории имеет приоритет перед совпадением по описанию',async t=>{
  const {help}=await setup(t);
  assert.equal((await help('Покажи историю версий расчёта калибровки датчика температуры в Python')).selection?.op,'object.list');
  assert.equal((await help('Прочитай объект с результатами калибровки датчика температуры.')).selection?.op,'object.read');
  assert.equal((await help('Сохрани контрольную точку с расчётом прогноза закупок для TypeScript.')).selection?.op,'checkpoint.put');
});
test('Язык и версия алгоритма не являются запросом компилятора',async t=>{
 const {help}=await clean(t);
 const tsc=await help('Проверь версию компилятора TypeScript');
 assert.equal(tsc.proposal?.name,'typescript');
 const alg=await help(tasks[1].query);
 assert.equal(alg.proposal,undefined);
 assert.equal(alg.selection?.kind,'runtime');
 assert.equal(alg.selection?.source_type,'typescript');
});
