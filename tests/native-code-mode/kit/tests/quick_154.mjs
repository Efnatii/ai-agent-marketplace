// Separate a pure scalar task from a request that genuinely needs discovery.
import {readdir,readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const plugin=resolve(process.argv[2]||join(import.meta.dirname,'../plugins/native-code-mode'));
const [rel,...extra]=await readdir(join(plugin,'native-releases'));assert.equal(extra.length,0);
const src=join(plugin,'native-releases',rel);
const get=file=>import(pathToFileURL(join(src,file)));
const {workbench}=await get('native-workbench.mjs'),{recommend}=await get('native-operation-help.mjs');
const {chooseTask}=await get('native-task-choices.mjs');
const topics=(await workbench({op:'help',output_format:'raw',title:'Проверить набор функций'},{auth:{},packages:{root:plugin}})).result.structuredContent.operations;
const small=[
 ['Один раз посчитай длины строк на Python без файлов на диске','python'],
 ['Вычисли сумму целых чисел в памяти на Python','python'],
 ['Посчитай длины строк в памяти на TypeScript','bun'],
 ['Вычисли длину строки на JavaScript','node'],
 ['Вычисли среднее из массива на Bun','bun'],
 ['Посчитай количество элементов на PowerShell в памяти','powershell'],
 ['Compute string lengths in Python in memory','python'],
 ['Calculate the sum of integers in Node.js','node']
];
const need=[
 'Посчитай длины строк в CSV на Python',
 'Вычисли сумму денежных значений с decimal.js на Bun',
 'Вычисли длину строки в пользовательском модуле engineering-measure на Python',
 'Compute a string length in Python using python-Levenshtein',
 'Посчитай количество строк таблицы через pandas на Python',
 'Найди пакет для подсчёта количества символов в строке на Python',
 'Вычисли длины строк в книге на PowerShell с ImportExcel',
 'Compute the sum of values in Excel in Python using openpyxl'
];
const rows=[];
for(const [query,expected] of [...small,...need.map(q=>[q,'lookup'])]){
 const p={query},match=recommend(topics,p);
 const asked=[];
 const value=await chooseTask(plugin,p,match,topics,req=>{asked.push(req);return undefined});
 const detected=asked.length?'lookup':value?.language??value?.op??match.field?.name??'none';
 rows.push({query,expected,actual:detected,asked:asked.length,ok:detected===expected});
}
const result={engine:rel,rows};
const errors=rows.filter(x=>!x.ok);
if(process.argv[3])await writeFile(process.argv[3],JSON.stringify(result,null,2),{flag:'wx'});
console.log(JSON.stringify({n:rows.length,errors:errors.map(r=>[r.query,r.actual])}));
if(!process.argv[3])assert.equal(errors.length,0);
