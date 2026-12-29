// Compare guidance, never execute a file given in a lookup.
import assert from 'node:assert/strict';
import test from 'node:test';
import { join, resolve } from 'node:path';
import { readdir } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
const root=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const engines=join(root,'native-releases');
const [tag,...others]=await readdir(engines);
assert.equal(others.length,0);
const {workbench}=await import(pathToFileURL(join(engines,tag,'native-workbench.mjs')));
const ask=async inputs=>(await workbench({title:'Подобрать способ работы с файлом',op:'help',inputs,output_format:'raw'},
  {auth:{},packages:{root}})).result.structuredContent;

const files=[
 ['feed.jl','julia'],['matrix.R','r'],['analyse.rs','rust'],['net.lua','lua'],['logic.c','c'],
 ['power.cpp','cpp'],['points.csx','csharp'],['score.wat','wasm'],['queries.sql','sql'],
 ['sample.js','path'],['capacity.ts','path'],['new.py','path'],['prices.ps1','path'],
 ['нагрузка.m в MATLAB','matlab'],['потери.m в Octave','octave']
];
const input=files.map(([f,lang])=>['Запусти готовый расчёт из файла '+f+' без изменения исходника',lang]);
input.push(['Только прочитай файл feed.jl как текст без запуска','read'],['Запусти файл curve.m','ask'],
 ['Проверь файл analyse.rs без выполнения','read']);
const patterns=[
 f=>'Выполни файл '+f+', не меняя исходник',
 f=>'Запусти '+f+' без правок в исходном файле',
 f=>'Без изменения файлов запусти '+f,
 f=>'Выполни '+f+' без редактирования исходного кода',
 f=>'Не изменяя файл, запусти '+f,
 f=>'Run '+f+' without changing the source',
 f=>'Execute '+f+' without modifying the original file',
 f=>'Run '+f+' without editing the script',
 f=>'Run '+f+' and do not modify the source file',
];
const variants=patterns.flatMap(fn=>files.map(([file,lang])=>[fn(file.replace(' в ',' in ')),lang]));
const guards=files.flatMap(([file])=>[
 ['Не запускай '+file+' без изменения исходника','answer'],
 ['Не меняя исходник, прочитай '+file+' как текст','read'],
 ['Покажи содержимое '+file+' без запуска','read'],
 ['Inspect '+file+' without executing the file','read'],
 ['Do not run '+file+' or modify the original file','answer'],
 ['Do not run '+file+' without editing the source','answer'],
 ['Run '+file+' without changing the source but do not execute it','read'],
]);
const mixed=[
 ['Проверь только текст файла entry.rs, не компилируй его','read'],
 ['Покажи содержимое notes.sql, не выполняй запросы','read'],
 ['Выполни запрос из costs.sql без изменения исходника','query'],
 ['Без изменения исходника запусти C:\\Платы\\меры.CXX','cpp'],
 ['Run sample.cc without editing the original script','cpp'],
 ['Выполни файл «свет.замер.jl» без изменения исходного файла','julia'],
 ['Выполни расчёт из source.R, не изменяя исходный код','r'],
 ['Запусти файл app.tsx без изменения исходника','path'],
 ['Выполни файл с данными.mts без правок в исходном файле','path'],
 ['Запусти файл расчёт.cts без изменения исходника','path'],
 ['Запусти файл test.m, не меняя файл','ask'],
 ['Без правок в исходном файле запусти путь/метод.m','ask'],
 ['Измени строку 22 в файле probe.jl и выполни его','patch'],
 ['Найди архив X.cpp.zip без изменения исходника','noRun'],
 ['Выполни расчёт без изменения источников, не запускай main.jl','read'],
 ['Run sample.rs without Rust','noRun'],['Run prog.jl without Julia','noRun'],
 ['Без Julia выполни calc.jl без изменения исходника','noRun'],
 ['Выполни без установки самого Rust программу из main.rs','noRun'],
 ['Запусти a.jl или r.R без изменения исходника','noRun'],
 ['Выполни расчёт по исходным данным из папки js.jl/параметры.csv','noRun'],
 ['Run main.rs.bak without modifying the original file','noRun'],
 ['Проверь файл input.sql без выполнения','read'],['Run analysis.py.bak without modifying the original file','noRun'],
 ['Run C:\\src.py\\notes.csv without changing the source','noRun'],
 ['Run check.jl without changing the source and without Julia','noRun'],
 ['Run check.jl without changing the source or executing it','read'],
 ['Не меняя файл data.csv, выполни модель из расчёт.jl','julia'],
 ['Сравни содержимое двух файлов a.c и b.c без их изменения','noRun'],
 ['Прочитай файл test.lua без изменений','read'],
 ['Run read.lua without changing the source','lua'],
 ['Run compare.cpp without editing the file','cpp'],
 ['Run install.jl without editing the source','julia'],
 ['Execute python.rs without changing the original','rust'],
 ['Выполни файл прочитать.csx без изменения исходника','csharp'],
 ['Run archive.sql.zip without editing the file','noRun'],
 ['Выполни файл script.ts.bak без правок в исходном файле','noRun'],
 ['Run module.py?copy without editing the file','noRun'],
 ['Run module.py#copy without changing the script','noRun'],
 ['Покажи файл run.rs','read'],
 ['Не компилируй исходник module.c, только покажи текст','read'],
 ['Сравни исходники main.c и output.c без их запуска','noRun']
];
const review=[
  ["Выполни модель в calc.jl без изменений","julia"],
  ["Вычисли результат из catalog.lua, не изменяй его","lua"],
  ["Запусти feeder.rs без правок","rust"],
  ["Выполни оценку из sample.R, исходник не трогай","r"],
  ["Запусти roots.jl без переписывания","julia"],
  ["Выполни оценку из sample.R, не трогая оригинал","r"],
  ["Выполни расчёт из смета.csx, не трогай исходный файл","csharp"],
  ["Run sample.r without edits","r"],
  ["Run test.c without touching the source file","c"],
  ["Запусти power.cpp и не меняй ничего в коде","cpp"],
  ["Пересчитай готовую модель из файла test.jl без изменений исходника","julia"],
  ["Запусти без изменения исходного файла verify.wat","wasm"],
  ["Посчитай по скрипту calc.jl оставив исходники как есть","julia"],
  ["Run code.c with no source edits","c"],
  ["Read only the file inputs.rs","read"],
  ["Открой скрипт test.py и покажи, что он выведет без запуска","read"],
  ["Покажи код скрипта sample.py, не выполняя его","read"],
  ["Нужно запустить уже имеющийся task.R без правок кода","r"],
  ["Выполни run.sql не изменяя файл","sql"],
  ["Выполни отчёт report.sql не изменяя исходник","sql"],
  ["Запусти sample.R без редактирования файла","r"],
  ["Исполни файл C:\\Папка\\input.c, без правок в нём","c"],
  ["Выполни скрипт edit.rs без изменений","rust"],
  ["Запусти файл catalog.lua как есть","lua"],
  ["Run a file called save_source.c without editing the source","c"],
  ["Проверь файл с именем job_id.rs без выполнения","read"],
  ["Только просмотри скрипт edit.py без выполнения","read"],
  ["Do not change the source and never run check.r","read"],
  ["Пересчитай ведомость по новым ценам без изменений исходника","noRun"],
  ["Выполни сверку строк таблицы без изменения исходника","noRun"],
  ["Выполни скрипт sample.tsx, не переписывая его","path"],
  ["Покажи файл matlab.m без выполнения","read"],
];
export const cases=[...input,...variants,...guards,...mixed,...review];
const classify=x=>{
 const pick=x.selection,field=x.field;
 if(x.route==='answer'&&!pick&&!field&&!x.hostTool&&!x.proposal&&!Object.keys(x.operations??{}).length)return 'answer';
 if(field?.sourceText)return 'read';
 if(field?.name==='language'&&field.hint.includes('.m'))return 'ask';
 if((x.hostTool?.name??x.hostTool)==='apply_patch')return 'patch';
 if(field?.name==='script_path')return 'path';
 if(pick?.op==='query')return 'query';
 if(pick?.kind==='runtime'){
   if(!pick.file||pick.check!=='doctor'||pick.preflight?.language!==pick.language||pick.launch)return 'otherRuntime';
   return pick.language;
 }
 if(pick?.launch&&'language'in pick.launch)return 'otherRuntime';
 return 'other';
};
const good=(actual,need)=>need==='noRun'?['read','ask','other','patch'].includes(actual):actual===need;
export async function measure(){
 const results=[];
 for(let i=0;i<cases.length;i+=12){
   const batch=cases.slice(i,i+12);
   const reply=await ask({queries:batch.map(r=>r[0])});
   assert.equal(reply.results.length,batch.length);
   for(const [k,[query,want]]of batch.entries()){
     const single=await ask({query});
     const grouped=reply.results[k];
     const a=classify(single), b=classify(grouped);
     results.push({query,want,actual:a,batch:b,pass:a===b&&good(a,want)});
   }
 }
 return results;
}
if(process.argv[2]==='snapshot')console.log(JSON.stringify(await measure()));
else if(process.argv[2]==='summary'){
 const r=await measure();console.log(r.filter(x=>x.pass).length,'/',r.length);
 console.log(r.filter((x,i)=>!x.pass&&(i<18||i>=258||i%15===3)).map(x=>[x.query,x.want,x.actual,x.batch]));
}else{
 const data=await measure();
 for(const [i,v]of data.entries())test('file intent '+(i+1)+' · '+v.query,()=>assert.ok(v.pass,JSON.stringify(v)));
}
