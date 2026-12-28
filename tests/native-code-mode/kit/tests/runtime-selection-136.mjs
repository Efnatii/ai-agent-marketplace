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
const cases={
  "sql": "Выбрать строки из таблицы с группировкой по артикулу",
  "csharp": "Программа C# с десятичным типом decimal для расчёта сумм",
  "cpp": "Компиляция C++ с std::vector",
  "rust": "Запуск фрагмента Rust с Vec",
  "julia": "Матрицы и собственные значения Julia",
  "r": "Статистическая модель в R",
  "matlab": "Прочитать массив измерений в MATLAB",
  "octave": "Расчёт матриц GNU Octave",
  "lua": "Прочитать таблицу Lua",
  "wasm": "Выполнить WebAssembly из WAT",
  "c": "Запуск C с заголовком stdio.h"
};
const help=async(query,language,extra={})=>(await workbench({title:'Подобрать метод',op:'help',output_format:'raw',inputs:{query,...(language!==undefined?{language}:{})},...extra},{auth:{},packages:{root}})).result;
const choose=async(...args)=>(await help(...args)).structuredContent;
test('All additional runtimes are covered',()=>assert.deepEqual(Object.keys(cases).sort(),[...extraLanguages].sort()));
for(const [language,query] of Object.entries(cases)){
 test(language+' accepts either selector without running the code',async()=>{
   const a=await choose(query,language);
   const b=await choose(query,undefined,{language});
   assert.equal(a.selection?.language,language);
   assert.equal(a.selection.kind,'runtime');
   assert.deepEqual(b,a);
   assert.equal(a.selection.check,'doctor');
   assert.equal(a.selection.version,undefined);
   assert.equal(a.proposal,undefined);
   const plain=await help(query,language,{output_format:'report'});
   assert.match(plain.content[0].text,/doctor/u);
 });
 if(language!=='sql')test(language+' can be identified by the task alone',async()=>{
   const a=await choose(query);
   assert.equal(a.selection?.language,language,JSON.stringify(a));
 });
}
test('SQL workflows retain the ready-made operation',async()=>{
 assert.equal((await choose('SQL запрос к данным таблицы CSV')).selection?.op,'query');
 assert.equal((await choose('Выполнить SQL SELECT по сохранённой таблице','sql')).selection?.language,'sql');
});
test('Language names are not block letters, units, drive letters or substrings',async()=>{
 for(const [q,bad] of [['Файл C:\\tmp\\foo.r','c'],['плата с маркировкой R 100 Ом','r'],['Javascript JSON','r'],['Calculate time in Octaves','octave'],['диск C и папки','c'],['раскрыть Rusty','rust'],['установить crate для Rust','rust'],['Перенос между Rust и Python','rust'],['построить график тока в C:/R/','c'],['Архив работ на Julia и в R','julia'],['перенести код c++ в Python','cpp'],['Без MATLAB посчитать массив','matlab']]){
    const s=(await choose(q)).selection; assert.notEqual(s?.language,bad,q);
 }
});
test('A service call or saved operation always keeps its route',async()=>{
 assert.equal((await choose('дождаться запуска job_id','rust')).field?.name,'job_id');
 assert.equal((await choose('query','sql')).selection,undefined);
 assert.equal((await choose('индексировать проект',undefined,{inputs:{action:'index.update'}})).operations['index.update']!==undefined,true);
});
test('Conflicting filters and source cannot be smuggled into a lookup',async()=>{
 await assert.rejects(choose('Проверить сумму','cpp',{language:'c'}));
 await assert.rejects(choose('Проверить сумму','cxx'));
 await assert.rejects(choose('Проверить сумму','lua',{code:'return 42'}));
});

test('Execution of additional-language scripts does not suggest a file type Native cannot dispatch',async()=>{
 for(const [query,want] of [['Запустить скрипт Octave с исходными данными','octave'],['Выполнить скрипт в R','r'],['Run a Lua script','lua'],['Выполнить скрипт MATLAB','matlab'],['Запусти скрипт из Octave','octave'],['Compile a C++ script','cpp']]){
  const r=await choose(query);
  assert.equal(r.selection?.language,want,query);
  assert.equal(r.selection.check,'doctor');
  assert.equal(r.field,undefined);
  assert.doesNotMatch(r.input,/script_path/);
 }
 const forced=await choose('Запустить мой скрипт со списком записей','lua');
 assert.equal(forced.selection?.language,'lua');
 assert.equal(forced.field,undefined);
});
test('Supported files and explicit controls survive neighboring runtime hints',async()=>{
 for(const query of ['Запустить скрипт verify.py для Octave','Выполнить скрипт Lua из calc.ps1','Run a MATLAB script with driver.ts','Запусти через script_path скрипт MATLAB','Run a script check.cjs for Julia']){
   const r=await choose(query);
   assert.equal(r.field?.name,'script_path',query);
   assert.notEqual(r.selection?.check,'doctor');
 }
 assert.equal((await choose('Выполнить скрипт в R и дождаться job_id')).field?.name,'job_id');
});
