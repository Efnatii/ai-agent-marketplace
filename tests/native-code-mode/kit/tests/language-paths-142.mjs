import {test} from 'node:test';
import assert from 'node:assert/strict';
import {join,resolve} from 'node:path';
import {readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const root=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const releases=join(root,'native-releases');
const [tag,...rest]=await readdir(releases);
assert.equal(rest.length,0);
const entry=x=>import(pathToFileURL(join(releases,tag,x)));
const {workbench}=await entry('native-workbench.mjs');
const {extraLanguages}=await entry('native-inline-routing.mjs');
const help=async(query,language,extra={})=>(await workbench({title:'Подобрать метод',op:'help',output_format:'raw',inputs:{query,...(language!==undefined?{language}:{})},...extra},{auth:{},packages:{root}})).result;
const choose=async(...args)=>(await help(...args)).structuredContent;

import {mkdtempSync} from "node:fs";
import {tmpdir} from "node:os";
const {prepareRevision}=await entry('native-source-edits.mjs');
const {retainedOutput}=await entry('native-retained-output.mjs');
const wanted=[
  ["Выполнить декодер регистров в файле decode.c","c"],
  ["Собрать и проверить сигналы в panel.cpp","cpp"],
  ["Выполнить расчёт стоимости в cost.csx","csharp"],
  ["Проверить итератор измерений в measure.rs","rust"],
  ["Выполнить код калибровки из script.R","r"],
  ["Вычислить собственные значения в spectrum.jl","julia"],
  ["В MATLAB выполнить разложение fft из signal.m","matlab"],
  ["В GNU Octave проверить solve.m","octave"],
  ["Вычислить маску тревог из alarms.lua","lua"],
  ["Вычислить функцию popcnt из signals.wat","wasm"],
  ["Выполнить WAT модуль и посчитать активные биты маски","wasm"],
  ["Run a WebAssembly module with export main","wasm"],
  ["Выполнить скрипт расчёта в «каталог с пробелом/ток.данные.jl»","julia"],
  ["Compile control.cc, run all checks","cpp"],
  ["Скомпилируй C:\\Платы\\MAIN.CXX","cpp"],
  ["Проверь расчёт из суммы.r","r"],
  ["Run script analysis.R","r"],
  ["Execute C:\\firmware\\unit.RS","rust"],
  ["Проверить результат в журнале.csx","csharp"],
  ["Выполнить модуль Lua","lua"],
  ["Run C++20 calculation","cpp"],
  ["Выполни калибровку скриптом shift.R без сети","r"],
  ["Выполни расчёт «Проект/скорость.rs» без записи файлов","rust"],
  ["Без установки пакетов выполни скрипт compute.jl","julia"],
  ["Calculate totals from tests/prices.csx","csharp"],
  ["Run a script from lab/fit.R without network access","r"],
  ["Compute the spectrum from transform.jl","julia"]
];
const negative=[
 "Открой исходный код файла old.rs как текст",
 "Не запускать расчёт из project.jl",
 "Read the source code of path/to/fft.c",
 "Проверить размер файла test.csx",
 "Сравнить файлы before.c и after.cpp",
 "Run either code.r or code.jl",
 "Run C:\\lib.rs\\sample.txt",
 "Проверить цифровую подпись solve.cpp.zip",
 "Проверить расчёт у папки src.R/inputs",
 "Проверить файл записей в файле data.csv",
 "Без Rust выполнить проверку sample.rs",
 "Выполнить поиск файла в каталоге samples.jl",
 "Выполнить компиляцию C:/tmp.c/thing.txt",
 "Вычислить результат после миграции из solution.cpp в Rust",
 "Выполнить solve.m",
 "Найти модуль Lua в каталоге пакетов",
 "В Python прочитать sample.R и проверить текст",
 "Запуск кода parser.rs через PowerShell",
 "Вычислить ток в журнале main.c.bak",
 "Выполни анализ в таблице температуры °C и сопротивления R",
 "Run without loading model.jl",
 "Дождаться запуска job_id для task.c",
 "Собрать данные из отчёта отчёт.r.csv",
 "Перенеси код из source.jl в R",
 "Найди библиотеку для разбора модулей WAT",
 "List the installed packages for the Julia module",
 "Run script analysis.rmd",
 "Выполнить скрипт verify.py для Octave",
 "Запусти через script_path скрипт MATLAB",
 "Сохранить результат вычисления в output.rs",
 "Migrate code from C++ to Julia",
 "Find the code in a directory calc.lua/data",
 "Run model.jl without Julia",
 "Не запускай функцию popcnt из signals.wat",
 "Сравнить исходные тексты a.cpp и b.cpp",
 "Check the signature of archive.cpp.zip"
];
export async function snapshot() {
 const items=[...wanted,...negative.map(q=>[q,null])], rows=[];
 for(let i=0;i<items.length;i+=12) {
   const group=items.slice(i,i+12);
   const r=await help(undefined,undefined,{inputs:{queries:group.map(v=>v[0])}});
   assert.equal(r.structuredContent.results.length,group.length);
   for(const [j,[query,expected]]of group.entries()){
     const single=await choose(query);
     const batch=r.structuredContent.results[j];
     const pick=row=>row.selection?.kind==='runtime'&&row.selection?.check==='doctor'?row.selection.language:null;
     const a=pick(single),b=pick(batch);
     rows.push({query,expected,actual:a,batch:b,ok:a===expected&&b===expected&&(!expected||(!single.selection?.launch&&!batch.selection?.launch))});
   }
 }
 return rows;
}
if(process.argv[2]==='snapshot') {
 console.log(JSON.stringify(await snapshot()));
} else {
 for (const row of await snapshot())test('language hint · '+row.query,()=>assert.equal(row.ok,true,JSON.stringify(row)));
 test('An explicit environment, the SQL operator and the native file control take priority',async()=>{
   assert.equal((await choose('Выполнить model.jl','r')).selection.language,'r');
   assert.equal((await choose('Выполнить запрос из totals.sql')).selection?.op,'query');
   assert.equal((await choose('Запустить скрипт main.py с описанием в calc.rs')).field?.name,'script_path');
 });
 const cache=retainedOutput(mkdtempSync(join(tmpdir(),'ncm142-history-')),()=>Date.now());
 const request=args=>prepareRevision(cache,'e'.repeat(64),args);
 for(const language of ['python','node','bun','powershell'])test('The running edit accepts the identical language only · '+language,()=>{
   const ref='rev_'+language, code_ref=ref+'_child';
   request({code_ref:ref,language,code:'v1'});
   const fix={edit:{ref,changes:[{start:1,text:'v2'}]},code_ref};
   for(const mismatch of [language==='python'?'node':'python','auto','bad',null,[]])
     assert.throws(()=>request({...fix,language:mismatch}),/не выполнялся/);
   assert.throws(()=>request({...fix,language,interpreter:'tool'}),/не выполнялся/);
   assert.throws(()=>request({edit:{ref,action:'show'},language}),/не выполнялся/);
   const result=request({...fix,language});
   assert.equal(result.args.language,language);
   assert.equal(result.revision.version,2);
   assert.equal(result.args.code,'v2');
   assert.equal(request({edit:{ref:code_ref,action:'rerun'},language}).args.language,language);
   assert.throws(()=>request({...fix,language}),/изменилась/);
 });
}
