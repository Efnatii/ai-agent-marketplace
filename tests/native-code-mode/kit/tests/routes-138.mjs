import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
const [engine,root]=process.argv.slice(2);
const {workbench}=await import(pathToFileURL(join(engine,'native-workbench.mjs')));
const {useProjectReply}=await import(pathToFileURL(join(engine,'native-project.mjs')));
const cases=[
 ['save_source','save_source'],['Выполнить новый скрипт и сохранить исходник в файл после запуска','save_source'],
 ['Исправить строки в сохранённой ячейке и заново выполнить','edit'],['Сохранить скрипт в проверка.py','save_source'],
 ['export source without running again','save_source'],['сохрани код ячейки с ошибкой','save_source'],
 ['среды проекта','project'],['Как выбрать виртуальное окружение проекта?','project'],
 ['запусти готовый скрипт отчет.py','script_path'],['Исправь одну строку файла tools/a.ts','apply_patch'],
 ['сохранить результат выполнения ячейки по имени','save_as'],
 ['Сформировать QR как PNG с кодом оборудования на JavaScript','qrcode'],
 ['Сохрани проверенный скрипт TypeScript после запуска','save_source'],
 ['Форматировать TypeScript перед записью на диск','prettier'],
 ['сохранить таблицу в Excel','!save_source'],['без сохранения скрипта в файл','!save_source'],
 ['найти пакет по проекту','!project'],['не сохранять исходник','!save_source'],
 ['восстановить снимок всех переменных','!save_source'],
 ['название проекта','!project'],['Дочитать stderr, не повторять запуск','job_id']
];
const checks=[];
for(let i=0;i<cases.length;i+=8){
 const tasks=cases.slice(i,i+8);
 const {result:r}=await workbench({op:'help',title:'Выбрать метод',inputs:{queries:tasks.map(x=>x[0])},output_format:'raw'},{packages:{root}});
 assert.equal(r.structuredContent.results.length,tasks.length);
 for(let j=0;j<tasks.length;j++){
   const v=r.structuredContent.results[j],expected=tasks[j][1];
   const selected=v.hostTool?.name??v.hostTool??v.field?.name??v.selection?.name??v.selection?.op??null;
   checks.push({id:i+j,expected,selected,ok:expected[0]==='!'?selected!==expected.slice(1):selected===expected});
 }
}
for(const signal of ['metadata','spelling',null]){
 const selection={kind:'library',language:'python',name:'pint',usage:'import pint'};
 const data=useProjectReply({selection},{root:root,environments:[{language:'python',interpreter:'test'}],
    matches:[{name:'another',usage:'import another',language:'python',signal}]},{query:'pint'});
 assert.equal(data.selection.name,signal?'pint':'another');
}
console.log(JSON.stringify({checks,priority:3}));
if(!checks.every(x=>x.ok))process.exitCode=1;
