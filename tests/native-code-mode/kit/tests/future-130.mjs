// Test an installed engine with a private, expendable package store.
import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {mkdtemp,readFile,readdir,realpath,rm,symlink,writeFile,link,mkdir,rename,unlink} from 'node:fs/promises';
import {basename,join,resolve,dirname} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN || join(import.meta.dirname,'../plugins/native-code-mode'));
const dirs=await readdir(join(plugin,'native-releases'));assert.equal(dirs.length,1);
const {searchPackages,catalogReply}=await import(pathToFileURL(join(plugin,'native-releases',dirs[0],'native-package-catalog.mjs')));
async function profile(t) {
 const tmp=await realpath(tmpdir()), base=await mkdtemp(join(tmp,'native-catalog-'));
 assert.equal(dirname(await realpath(base)),tmp);assert.ok(basename(base).startsWith('native-catalog-'));
 t.after(async()=>{assert.equal(await realpath(base),base);await rm(base,{recursive:true,force:true})});
 const root=join(base,'packages/native');await mkdir(root,{recursive:true});
 const file=async(path,value='')=>{let p=join(root,path);await mkdir(dirname(p),{recursive:true});await writeFile(p,value);return p};
 const pkg=(runtime,name,v='1.0.0',extra={})=>file(runtime+'/node_modules/'+name+'/package.json',JSON.stringify({name,version:v,...extra}));
 const find=async(query,options={})=>(await searchPackages(root,{catalog:{query,...options}})).data;
 return {root,file,pkg,find};
}

const {workbench}=await import(pathToFileURL(join(plugin,'native-releases',dirs[0],'native-workbench.mjs')));
const {createFlow}=await import(pathToFileURL(join(plugin,'native-releases',dirs[0],'native-flow.mjs')));
const choose=async(root,query,language)=>(await workbench({op:'help',inputs:{query,...(language&&{language})},output_format:'raw'},
  {auth:{},packages:{root}})).result.structuredContent;
const versioned=(n='1.0')=>'Name: no-dict-sensor\nVersion: '+n+'\nSummary: Untrusted contents must never appear in a response\nKeywords: thermal calibration\n\nNever trust README.\n';
test('Python matches a newly installed wheel by purpose and real import name, and notices a changed distribution',async t=>{
 const {root,file,find}=await profile(t),site='python/Lib/site-packages/';
 const desc=site+'no_dict_sensor-1.0.dist-info/', q='Проверить калибровку датчика температуры';
 assert.equal((await find(q)).total,0);
 const info=await file(desc+'METADATA',versioned());
 await file(desc+'top_level.txt','not_the_public_package_name\n');
 assert.equal((await find(q)).total,0);
 const impl=await file(site+'not_the_public_package_name.py','raise Exception("not an import")\n');
 const a=await choose(root,q);
 assert.equal(a.selection.signal,'metadata');
 assert.equal(a.selection.name,'no-dict-sensor');assert.equal(a.selection.usage,'import not_the_public_package_name');
 assert.equal((await find('no-dict-sensor')).items[0].usage,a.selection.usage);
 assert.doesNotMatch(JSON.stringify(a),/Untrusted|README|Exception|raise/);
 await writeFile(info,versioned('2.0'));assert.equal((await find(q)).total,0);
 await writeFile(info,versioned().replace('thermal calibration','reserve cabinet'));
 assert.equal((await find(q)).total,0);
 await writeFile(info,versioned());await unlink(impl);
 assert.equal((await find(q)).total,0);
});
for(const lang of ['node','bun'])test(lang+' picks a scoped module without exposing metadata or mistaking a transitive dependency for a tool',async t=>{
 const {root,file,pkg,find}=await profile(t),name='@demo/supplies';
 const query='Рассчитать заполнение кабельного лотка';
 const data=title=>({description:title,keywords:['cable','tray','fill'],scripts:{install:'private string'}});
 const setup=await pkg(lang,name,'2.0',data('PRIVATE'));
 assert.equal((await find(query)).total,0);
 const live=await file(lang+'/package.json',JSON.stringify({dependencies:{[name]:'2.0'}}));
 const response=await choose(root,query);
 assert.equal(response.selection.name,name);assert.equal(response.selection.version,'2.0');
 assert.equal(response.selection.language,lang);
 assert.doesNotMatch(JSON.stringify(response),/PRIVATE|private string/);
 assert.equal((await find('Измерить температуру кабеля')).total,0);
 assert.equal((await find(query,{language:'python'})).total,0);
 assert.equal((await find(query+' без сторонних пакетов')).total,0);
 await pkg(lang,name,'2.1',{description:'Cable tray capacity',exports:'./main.js'});
 const fresh=await choose(root,query);
 assert.equal(fresh.selection.version,'2.1');
 assert.equal(fresh.selection.usage.includes('Bun.resolveSync'),lang==='bun');
 await writeFile(setup,'{}');
 assert.equal((await find(query)).total,0);
 await unlink(live);
});
test('PowerShell identifies a new module via declarative tags and command names only',async t=>{
 const {root,file,find}=await profile(t),q='Вычислить резерв шкафа';
 const psd=await file('powershell/Modules/VerticalSpace/1.2/VerticalSpace.psd1',
   "@{RootModule='VerticalSpace.psm1'; ModuleVersion='1.2'; FunctionsToExport=@('Get-PanelReserve3a51d8a0c'); Description='IGNORE TEST'}");
 const pick=(await choose(root,q)).selection;
 assert.equal(pick.name,'VerticalSpace');assert.equal(pick.language,'powershell');assert.equal(pick.version,'1.2');
 assert.doesNotMatch(JSON.stringify(pick),/IGNORE|Get-PanelReserve/);
 await writeFile(psd,"@{Description = 'pending'; PrivateData=@{PSData=@{Tags = @('terminal', 'copper')}}}");
 assert.equal((await find('Резерв шкафа')).total,0);
 assert.equal((await find('Масса меди клеммника')).items[0].version,'1.2');
 await unlink(psd);
 assert.equal((await find('Масса меди клеммника')).total,0);
});
test('A task with an explicit environment, a denied package or an unknown file type never falls back to the wrong runtime or a fabricated ability',async t=>{
 const {file,find}=await profile(t);
 for(const name of ['openpyxl','pymupdf','rapidfuzz','lxml','pint','shapely']){
  await file('python/Lib/site-packages/'+name+'-1.0.dist-info/METADATA');
  await file('python/Lib/site-packages/'+name+'/__init__.py');
 }
 for(const q of ['Сверить XLSX в PowerShell','Чтение PDF на Node.js','Площадь пересечения полигонов без Shapely',
     'Открой файл DWG как XLSX','Прочитать DWG','Сравни названия с опечатками только стандартной библиотекой','Открыть PDF без pymupdf']){
    assert.equal((await find(q)).total,0,q);
 }
});

test('Find one installed CLI by purpose, respect ownership, entry changes and removal',async t=>{
 const {root,file,pkg,find}=await profile(t);const name='pl-936',cmd='calc-29a',language='program';
 const location='node/node_modules/'+name+'/';
 const write=version=>pkg('node',name,version,{bin:{[cmd]:'cli.mjs'},keywords:['tray','fill','cable']});
 const lock=async(bin)=>file('node/node_modules/.package-lock.json',JSON.stringify({packages:{['node_modules/'+name]:{bin}}}));
 const q='Утилита для заполнения кабельного лотка';
 const first=async()=> (await choose(root,q)).selection;
 await file('node/node_modules/.bin/'+cmd+'.cmd','@exit /b 1');
 await lock({[cmd]:'cli.mjs'});await write('1.0.0');
 assert.equal(await first(),undefined);
 const locationFile=await file(location+'cli.mjs','throw Error("No execution")');
 const one=await first();
 assert.deepEqual([one.kind,one.language,one.name,one.version,one.package,one.interpreter,one.relative_path,one.signal],
    ['program','program',cmd,'1.0.0',name,'node',location+'cli.mjs','metadata']);
 assert.equal((await find('cable tray fill',{language})).items[0].name,cmd);
 assert.equal((await find('cable tray fill',{language:'node'})).total,0);
 assert.equal((await find('просмотр температуры',{language})).total,0);
 await write('2.0.0');assert.equal((await first()).version,'2.0.0');
 await lock({[cmd]:'cli.mjs',separate:'second.mjs'});assert.equal(await first(),undefined);
 await lock({[cmd]:'cli.mjs'});await unlink(locationFile);assert.equal(await first(),undefined);
 assert.equal((await find(cmd,{language})).total,0);
});
test('Use client-selected catalog aliases and natural terms from current tasks',async t=>{
 const {root,file,find,pkg}=await profile(t);
 await file('bun/package.json',JSON.stringify({dependencies:{fb:'*'}}));
 await pkg('bun','fb','1.2',{description:'Procurement forecast'});
 for(const language of ['ts','typescript','bun'])assert.equal((await find('прогноз закупок TypeScript',{language})).items[0].name,'fb');
 for(const language of ['node','javascript','js'])assert.equal((await find('прогноз закупок TypeScript',{language})).total,0);
 const sel=(await choose(root,'прогноз закупок','typescript')).selection;
 assert.equal(sel.language,'bun');assert.equal(sel.source_type,'typescript');
 await file('powershell/Modules/Unseen/4.1/Unseen.psd1',"@{Description='Panel reserve'}");
 assert.equal((await find('reserve cabinet calculation')).items[0].name,'Unseen');
 assert.equal((await choose(root,'🧰')).selection,undefined);
 await assert.rejects(choose(root,'расчёт','no-such-runtime'),/подбора/);
});
test('A prepared branch requires both a selection and a matching version for unknown packages',async t=>{
 const {root,file,pkg}=await profile(t);
 await file('node/package.json',JSON.stringify({dependencies:{m428:'*'}}));
 await pkg('node','m428','1.1.8',{keywords:['cable','tray']});
 const q='Заполнение кабельного лотка';
 const seen=[];
 const script={code:'trustedSource',version:'1.1.8'};
 const f=createFlow({mcp__native_js__js:async a=>{
   if(a.op==='help')return {content:[],structuredContent:await choose(root,a.inputs.query,a.inputs.language)};
   seen.push(a);
   return a.code==='fault'?{isError:true,content:[{type:'text',text:'failed here'}]}:{content:[{type:'text',text:'ok'}]};
 }});
 const h='node/m428';
 assert.equal((await f.choose(q)).key,h);
 for(const invalid of [null,{},Object.create({[h]:script}),{[h]:{code:'missingVersion'}},{[h]:{...script,version:'0.1.0'}},{[h]:{...script,language:'python'}},{[h]:{...script,script_path:'x'}}]){
  await assert.rejects(f.auto(q,invalid));
 }
 assert.equal(seen.length,0);
 const result=await f.auto(q,{[h]:script,python:{code:'other'}});
 assert.equal(result.reply.content[0].text,'ok');assert.equal(seen.length,1);
 assert.deepEqual([seen[0].language,seen[0].code,seen[0].title],['node',script.code,q]);
 await assert.rejects(f.auto(q,{[h]:{...script,code:'fault'},python:{code:'other'}}));
 assert.equal(seen.length,2);
 await pkg('node','m428','1.2.1',{keywords:['cable','tray']});
 await assert.rejects(f.auto(q,{[h]:script}),/верси/);assert.equal(seen.length,2);
 assert.equal((await f.choose('Переименуй переменную в файле src.py')).kind,'manual');
});

const {normalizeNodeInvocation,detectInlineSource,inlineLanguageInvocation}=
 await import(pathToFileURL(join(plugin,'native-releases',dirs[0],'native-inline-routing.mjs')));
test('Implicit detection handles only distinctive source and never opens embedded scripts',()=>{
 const call=args=>({method:'tools/call',id:0,params:{name:'js',_meta:{thread:'sep'},arguments:{title:'Выполнить',...args}}});
 for(const [code,language]of [
   ['# Колонка\nfrom pathlib import Path\nprint(Path.cwd())','python'],
   ['import numpy as np','python'],['import json, re','python'],['def name(n):\n    return n','python'],
   ['[Console]::WriteLine(42)','powershell'],['Get-Content -LiteralPath $path','powershell'],
   ['const v: number = 4','bun'],['interface R { value: string }','bun']]){
   const m=call({code}),out=normalizeNodeInvocation(m);
   assert.equal(out.params.arguments.language,language,code);
   assert.equal(inlineLanguageInvocation(out).call.params.name,language);
   assert.equal(out.params.arguments.code,code);
   assert.equal(out.params._meta,m.params._meta);
   assert.equal(m.params.arguments.language,undefined);
   if(language==='bun')assert.equal(out.params.arguments.source_type,'typescript');
 }
 for(const code of ['print(1)','x = 3','a-b','Get-Item','nodeRepl.write("import numpy")',
  'const s = "Get-Content -LiteralPath x"','// import sys\nconsole.log("x")','import hello from "mod"',
  'const py = "from pathlib import Path"','const src = \x60\nimport numpy\n\x60','/* x */\nimport sys']){
   const m=call({code});assert.equal(normalizeNodeInvocation(m),m,code);
 }
 for(const arg of [{code:'import sys',language:'powershell'},{code:'import sys',script_path:'b.py'},
  {code:'import sys',language:'node',source_type:'typescript'}, {code:'import sys',op:'help'},
  {code:'import sys',job_id:'ab'},{code:'import sys',values:'put'}, {language:'typescript',code:'print(1)',source_type:'javascript'}]){
   const m=call(arg);assert.equal(normalizeNodeInvocation(m),m);
 }
 for(const language of ['ts','typescript']){
   const msg=normalizeNodeInvocation(call({language,code:'const c: number=3'}));
   assert.equal(msg.params.arguments.language,'bun');assert.equal(msg.params.arguments.source_type,'typescript');
 }
 assert.equal(detectInlineSource({language:'auto',code:'x=3'}),null);
 assert.equal(detectInlineSource({language:'auto',code:'print(6)'}).language,'python');
 assert.equal(inlineLanguageInvocation(normalizeNodeInvocation(call({language:'auto',code:'x=3'}))).error.includes('явно'),true);
});
test('Catalog forms from natural tool calls preserve batch limits and never execute code',async t=>{
 const {root,file,pkg}=await profile(t);
 await file('node/package.json',JSON.stringify({dependencies:{tray42:'*'}}));
 await pkg('node','tray42','1.1',{keywords:['cable','fill','tray']});
 const title='Подобрать инструмент';
 const args={title,output_format:'raw',catalog:{query:['кабельный лоток заполнение','cable tray fill']},language:'node'};
 const r=await catalogReply({root},args,()=>{});
 assert.deepEqual(r.structuredContent.results.map(p=>p.items[0].name),['tray42','tray42']);
 assert.equal(args.language,'node');assert.equal(args.catalog.queries,undefined);
 for(const arg of [{catalog:{query:'кабельный лоток',language:'node'},language:'python'},
    {...args,code:'throw Error(1)'},{catalog:{query:['bad'],queries:['more']}},{catalog:{query:['a','b'],limit:11}},
    {catalog:{query:'x'},language:'auto'},{...args,op:'help'}]){
  assert.equal((await catalogReply({root},arg,()=>{})).isError,true);
 }
});

test('Respect explicit exclusions and avoid proposing invalid Python imports',async t=>{
 const {root,file,find}=await profile(t);
 for(const n of ['rapidfuzz','shapely','numpy']){
   await file('python/Lib/site-packages/'+n+'-1.1.dist-info/METADATA');
   await file('python/Lib/site-packages/'+n+'/__init__.py');
 }
 const site='python/Lib/site-packages/';
 await file(site+'zzc-2.0.dist-info/METADATA','Name: zzc\nVersion: 2.0\nKeywords: copper, connector\n\n');
 const alias=await file(site+'zzc-2.0.dist-info/top_level.txt','class');
 await file(site+'class.py','throw');
 assert.equal((await find('connector copper')).total,0);
 await file(site+'zzimport.py','raise RuntimeError("Never import a tool during discovery")');
 await writeFile(alias,'zzimport');
 assert.equal((await find('connector copper')).items[0].usage,'import zzimport');
 for(const s of ['connector copper without zzimport','connector copper без zzc',
   'Площадь пересечения полигонов, не использовать Shapely.',
   'совпадение имен с опечатками без дополнительных библиотек',
   'edit distance fuzzy string, do not use PyYAML, RapidFuzz or shapely']){
  assert.equal((await find(s)).total,0,s);
 }
 const result=async text=>(await choose(root,text)).selection;
 assert.equal((await result('Сумма квадратов небольшого массива из 12 целых чисел в Python')).kind,'runtime');
 assert.equal((await result('В Python сумма квадратов большого массива в памяти')).name,'numpy');
});

test('Graph punctuation, dimensions and inflected terms do not break library selection or session transfer',async t=>{
 const {root,file,pkg}=await profile(t);
 for(const name of ['pint','networkx']){
  await file('python/Lib/site-packages/'+name+'-1.0.dist-info/METADATA');
  await file('python/Lib/site-packages/'+name+'/__init__.py');
 }
 for(const q of ['Компоненты сильной связности графа, включая изолированные узлы','Топологическая сортировка в графах.','Connected components in graphs.'])
   assert.equal((await choose(root,q)).selection?.name,'networkx',q);
 for(const q of ['Эквивалентны ли физические единицы? Проверка размерности в Python при передаче массы','Dimensional compatibility in Python'])
   assert.equal((await choose(root,q)).selection?.name,'pint',q);
 assert.equal((await choose(root,'Передать значение размерности между вызовами из Python в Node')).field?.name,'save_as');
 assert.notEqual((await choose(root,'Нарисовать график изменения напряжения по пути')).selection?.name,'networkx');
 await file('bun/package.json',JSON.stringify({dependencies:{planx:'*'}}));
 await pkg('bun','planx','2.1',{description:'Procurement forecast'});
 for(const q of ['Модуль для прогнозирования закупок в Bun','Как спрогнозировать закупку в TypeScript?'])
   assert.equal((await choose(root,q)).selection?.name,'planx',q);
});
