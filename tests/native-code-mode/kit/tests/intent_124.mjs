// Additional outside-in cases from ordinary language, kept apart from the original contract.
import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve,join}from'node:path';
import {pathToFileURL}from'node:url';
import {readdir}from'node:fs/promises';
const base=resolve(process.env.NATIVE_TEST_PLUGIN??join(import.meta.dirname,'../plugins/native-code-mode'));
const paths=await readdir(join(base,'native-releases'));assert.equal(paths.length,1);
const load=name=>import(pathToFileURL(join(base,'native-releases',paths[0],name+'.mjs')));
const {workbench}=await load('native-workbench');
const {findField}=await load('native-operation-help');
const deny=new Proxy({},{get(){throw Error('a search must not execute code')}});
async function lookup(query,format='raw',scope={}){
 const request={op:'help',title:'Выбрать действие',inputs:{query,...scope},output_format:format};
 const {result}=await workbench(request,{activity:deny,auth:deny,session:deny});
 assert.equal(result.content.length,1);
 assert(!result.isError);
 if(format==='report'){assert(!result.structuredContent);return result.content[0].text}
 assert.deepEqual(JSON.parse(result.content[0].text),result.structuredContent);
 return result.structuredContent;
}
const cmd=[
 'PowerShell Get-Content','Get-ChildItem -LiteralPath . -File','pwsh Get-Service',
 'Выполни Get-FileHash для отчёта','Прочитать журнал через PowerShell Get-Content',
 'PowerShell: Get-Item .','PowerShell Get-Content example.ps1','Выполнить Get-Content -LiteralPath script.ps1',
 'PowerShell Get-Content -Path script.py', 'GET-PROCESS | Where-Object Id -gt 1',
 '  get-content ./data.txt', 'pwsh.exe $x = Get-Process', 'Запусти PowerShell Measure-Object -Sum',
 'Выполнить в PowerShell Select-String по файлу','Microsoft.PowerShell.Management\\Get-Content .\\sample.txt',
 'PowerShell: ConvertFrom-Json','В PowerShell Show-ProjectBuild','Показать список через Get-ChildItem',
];
for(const q of cmd)test('PowerShell · '+q,async()=>{
 const r=await lookup(q);
 assert.equal(r.field?.name,'language',JSON.stringify(r));
 assert(r.field.hint.includes('powershell'));
 assert.deepEqual(r.operations,{});
 assert((await lookup(q,'report')).includes(r.field.hint));
});
const edits=[
 'изменить строки кода ячейки','измени строки 4–9 ячейки Python','поправить строку в исходнике ячейки',
 'отредактируй строки в выполненной ячейке','замени строку 4 в коде ячейки Bun',
 'Изменить текст ранее запущенной ячейки','поменять строки 3:6 в ячейке',
 'в ячейке PowerShell замени Get-Content на Get-Item','выполненная ячейка Python — исправь код',
 'редактировать код ячейки, не запуская его', 'change lines 2 to 4 in a code cell',
 'replace lines in a saved cell','Измени строку в исходнике Native', 'изменить строки выполненного кода',
];
for(const q of edits)test('Правка ячейки · '+q,async()=>{
 const r=await lookup(q);
 assert.equal(r.field?.name,'edit',JSON.stringify(r));assert(r.field.hint.includes('ref'));
 assert.deepEqual(r.operations,{});
 assert((await lookup(q,'report')).includes(r.field.hint));
});
for(const [query,expect]of [
 ['Сравнить две таблицы Excel по ключу','table.diff'],['Сравни изменения строк таблицы Excel','table.diff'],
 ['сравнить коды товаров и строки таблицы по ключу','table.diff'],['Найти строку Get-Content в индексе проекта','index.search'],
 ['Найти через индекс проекта примеры PowerShell Get-Item','index.search'],
 ['Показать ячейку из индекса','index.source'],['сравнить изменения двух редакций документа','document.diff'],
 ['проверить установленные интерпретаторы PowerShell','doctor'],
 ['получить следующие строки таблицы','table.page'],
 ['проверить качество извлечения текста PDF','document.verify'],
 ['дождаться нескольких запусков PowerShell','job_ids'],['запустить файл .ps1 в PowerShell','script_path'],
 ['Найти библиотеку PowerShell для документов','catalog'],
 ['выполнить код на Python','language'],['выполнить TypeScript в Bun','language']
])test('Различить задачу · '+query,async()=>{
 const x=await lookup(query);assert.equal(x.field?.name??Object.keys(x.operations)[0],expect,JSON.stringify(x));
});
for(const q of [
 'исправь строки таблицы Excel','правка ячейки Excel B1','замени строки файла src/main.py','исправить код файла проекта',
 'изменения строк сохранённой таблицы','изменить ячейку в xlsx','сравнить две ячейки кода','изменения кода между версиями',
 'Сравнить строки исходников','history of code changes','чем отличаются команды Get-Content и Get-Item в индексе проекта',
 'показать примеры командлета Get-Content из индекса','проверить установленные пакеты PowerShell','дождаться кода завершения запуска'
])test('Без ложного направления · '+q,()=>{
 const f=findField(q);assert(!['edit','language'].includes(f?.name),JSON.stringify(f));
});
for(const query of [
 'Исправь строку в текстовом файле проекта','Замени 7 строк в файле исходника src/foo.py',
 'Исправить код в src/main.py','edit project file test.mjs','поправь строку 8 в helper.ps1'
])test('Правка файла остаётся у клиента · '+query,async()=>{
 const v=await lookup(query);
 assert.equal(v.hostTool,'apply_patch');assert.equal(v.field,undefined);
 assert.deepEqual(v.operations,{});assert(v.input.includes('apply_patch'));
 const txt=await lookup(query,'report');assert(txt.includes('apply_patch'));
 assert(!txt.includes('без op'));
});
for(const query of [
 'выполнить read-only SQL запрос','сравнить изображения в PDF','замени текст в документе .docx',
 'Поменяй строки таблицы в файле XLSX','изменить ячейку в файле Excel','исправь текст в бинарном файле',
 'найти в индексе проекта команду Get-Content', 'read-only query of saved result'
])test('Чужая область · '+query,async()=>{
 const v=await lookup(query);
 assert(!v.hostTool);assert(!['edit','language'].includes(v.field?.name));
});
test('Аргумент поиска не исполняется и не дублируется в справке',async()=>{
 for(const query of ['Show-ProjectBuild','PowerShell Get-Content no-real-file.txt; throw "sample"','изменить строки ячейки на throw(new Error(42))']){
  const r=await lookup(query);
  assert(!JSON.stringify(r).includes(query));
  assert(!Object.hasOwn(r,'stdout')&&!Object.hasOwn(r,'job_id'));
 }
});
test('Явная область и точное имя имеют приоритет',async()=>{
 const a=await lookup('PowerShell Get-Content','raw',{topic:'index'});
 assert(!a.field);assert(Object.keys(a.operations).every(k=>k.startsWith('index.')));
 for(const p of ['job_ids','job_id','catalog','edit','save_as','script_path']){
  assert.equal(findField(p).name,p);
 }
});
