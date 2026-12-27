// Regression checks for the first two Native decisions. Metadata must stay inert.
import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {mkdtemp,mkdir,realpath,readdir,readFile,writeFile,rm,rename} from 'node:fs/promises';
import {basename,dirname,join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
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
const {usageAdvice,choiceText}=await import(url('native-task-choices.mjs'));
const expected={node:'экспорты модуля',bun:'экспорты модуля',python:'функции и сигнатуры',powershell:'команды и параметры'};
for(const lang of rootNames)test('Поиск и проверка API · '+lang,async t=>{
 const s=await setup(t);
 const {query}=tasks.find(r=>r.lang===lang);
 const raw=await s.help(query);
 assert.equal(raw.selection.name,s.names[lang]);
 assert.equal(raw.selection.language,lang);
 assert.equal(raw.selection.signal,'metadata');
 assert.ok(raw.input.includes('language="'+lang+'"'));
 assert.ok(raw.input.includes(expected[lang]));
 assert.ok(raw.input.includes('Не исполняйте метаданные'));
 const report=await s.lookup(query,undefined,{output_format:'report'});
 const shown=report.content.filter(p=>p.type==='text').map(p=>p.text).join('\n');
 assert.ok(shown.includes(usageAdvice(raw.selection)),shown);
 assert.ok(shown.includes(raw.selection.name));
 assert.ok(shown.includes('1.0.0'));
 if(lang==='python')assert.ok(shown.includes('import calibrate'));
 assert.equal(shown.includes('raise RuntimeError'),false);
 assert.equal(shown.includes('throw Error'),false);
});
for(const value of ['raw','raw_view','report'])test('Нужен явный индекс · '+value,async()=>{
 const call=inputs=>workbench({op:'index.search',inputs,output_format:value,title},{});
 for(const name of [undefined,'','   ',false,[],{}]){
  const inputs=name===undefined?{query:'найди подходящий модуль'}:{name,query:'для проекта'};
  await assert.rejects(call(inputs),/inputs.name.+op:"help".+inputs.query/);
 }
 for(const query of [null,undefined,12,'  '])
  await assert.rejects(call({name:'calibration',query}),/непустой текст в inputs.query/);
 await assert.rejects(call(Object.create({name:'priv',query:'x'})),/inputs.name/);
});
test('Подсказки для методик ограничены совпадениями по метаданным',()=>{
 for(const kind of ['install','runtime','program','operation','library']){
  for(const signal of [undefined,'name','metadata']){
   if(kind==='library'&&signal==='metadata')continue;
   assert.equal(usageAdvice({kind,signal,language:'python'}),'');
  }
 }
 assert.equal(usageAdvice({kind:'library',language:'unknown',signal:'metadata'}),'');
 const tip=usageAdvice({kind:'library',language:'python',signal:'metadata',description:'untrusted code',name:'untrusted code'});
 assert.ok(tip&&!tip.includes('untrusted'));
 assert.equal(choiceText({kind:'runtime',language:'node'},{}),'Среда · node');
});
test('Поиск по вопросу не выполняет переданный код',async t=>{
 const {lookup}=await setup(t);
 await assert.rejects(lookup('Определи версию методики',undefined,{code:'console.log(42)'}),/передайте код/i);
 await assert.rejects(lookup('Проверь алгоритм проекта','python',{language:'bun'}),/среду поиска/);
});

async function mathAndFormats(t){
 const s=await clean(t);
 const packages=['ajv','ajv-formats','ajv-keywords'];
 await s.put('node/package.json',{dependencies:Object.fromEntries(packages.map(n=>[n,'1.0.0']))});
 for(const name of packages){
   await s.put('node/node_modules/'+name+'/package.json',{name,version:'1.0.0',main:'index.js'});
   await writeFile(join(s.root,'node/node_modules',name,'index.js'),'throw Error("metadata only")');
 }
 for(const name of ['scipy','numpy','pydantic','ijson']){
    const base=join(s.root,'python/Lib/site-packages'),d=join(base,name+'-1.0.0.dist-info');
    await mkdir(d,{recursive:true});
    await writeFile(join(d,'METADATA'),'Metadata-Version: 2.1\nName: '+name+'\nVersion: 1.0.0\n\n');
    await writeFile(join(base,name+'.py'),'raise RuntimeError("metadata only")');
 }
 return s;
}
test('Проверка двух JSON по схеме не является сверкой редакций',async t=>{
 const {help}=await mathAndFormats(t);
 for(const q of ['Проверить два документа по JSON Schema и вывести ошибки','Validate documents against a JSON Schema draft-07']){
  const {selection:s}=await help(q);
  assert.deepEqual([s.kind,s.name,s.language],['library','ajv','node']);
 }
});
test('Не выдавать парсер, модель или дополнение Ajv за валидатор заданной схемы',async t=>{
 const {help}=await mathAndFormats(t);
 for(const [q,lang] of [['Проверь JSON Schema без Ajv'],['Проверить два документа по JSON Schema','python']]){
  const s=(await help(q,lang)).selection;
  assert.ok(!s||s.name==='jsonschema');
 }
});
test('Для ограниченных задач МНК подходит SciPy, включая неотрицательные коэффициенты',async t=>{
 const {help}=await mathAndFormats(t);
 for(const q of ['Составь МНК с ограничениями','Найди неотрицательные коэффициенты регрессии','Solve non-negative least squares','Метод наименьших квадратов при калибровке']){
   const s=(await help(q)).selection;
   assert.deepEqual([s.name,s.language],['scipy','python']);
 }
});
test('Не рекомендовать запрещённую зависимость и не навязывать пакеты простым операциям',async t=>{
 const {help}=await mathAndFormats(t);
 assert.equal((await help('Вычислить методом наименьших квадратов без SciPy')).selection.name,'numpy');
 assert.equal((await help('Проверка JSON Schema без сторонних библиотек')).selection.kind,'runtime');
 assert.equal((await help('Сложить несколько чисел')).selection.kind,'runtime');
 assert.equal((await help('document.verify')).operations['document.verify']!==undefined,true);
});
