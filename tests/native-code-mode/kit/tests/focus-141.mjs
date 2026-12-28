// Run against both release trees. Caller supplies only trusted test projects.
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
import {writeFile} from 'node:fs/promises';
const [engine,root,first,second,out,mode]=process.argv.slice(2);
const {workbench}=await import(pathToFileURL(join(engine,'native-workbench.mjs')));
const {inspectProject}=await import(pathToFileURL(join(engine,'native-project-inspect.mjs')));
const ctx={packages:{root},auth:{cwd:first,state:{permissionProfile:{type:'disabled'}}},inspectEnvironment:(auth,inputs)=>inspectProject(inputs)};
const cases=[
 ['table.check','Проверь ведомость по ключу Код и выведи оба количества для повторяющихся кодов'],
 ['table.check','Найти повторы в спецификации по артикулу и показать цены'],
 ['table.check','В ведомости повторяется обозначение, нужны значения по строкам'],
 ['table.check','Дубли в перечне по коду, показать столбец «Объём»'],
 ['table.check','Отобрать повторные позиции в реестре по номеру'],
 ['table.check','Report the quantities for repeated SKUs in this spreadsheet'],
 ['table.diff','Сравни отдельно две версии ведомости по коду и покажи только изменения'],
 ['table.diff','Сопоставь две версии перечня по ключу и покажи изменённые строки'],
 ['table.diff','Что поменялось в двух реестрах по артикулу?'],
 ['table.diff','Reconcile these two lists by key, report changed quantities'],
 ['index.impact','Какие записи в индексе проекта затронет изменение зависимостей?'],
 ['index.impact','Показать зависимости в индексе по изменённому тегу'],
 ['node','Вычислить выражение на Node.js'],
 ['bun','Выполнить код TypeScript'],
 ['panel-series-x40','импортировать зависимость panel-series-x40 и вызвать capacity в проекте Node.js','node',first],
 ['panel-series-x40','Загрузить библиотеку panel-series-x40 в TypeScript','typescript',second],
 ['panel-series-x40','Показать версию зависимости panel-series-x40 из проекта','node',first],
 ['panel-series-x40','Используй модуль panel-series-x40 из node_modules','node',second],
 ['panel-series-x40','panel-series-x40','node',first],
 ['panel-series-x40','panel-series-x40','typescript',second],
 ['table.diff','Сравнить две ведомости по ключу',undefined,second],
 ['table.check','Проверь три строки таблицы на дубликаты по номеру',undefined,first],
 ['!index.impact','Узнать версию зависимости локального модуля в Node.js','node',first],
 ['!index.impact','Показать версию пакета my-local-panel установленного в проекте Node.js','node',first],
 ['!table.diff','Сравни два проекта по зависимости panel-series-x40','node',first],
 ['!table.check','Покажи повтор запуска прошлого скрипта'],
 ['!table.check','Поищи повторяющиеся блоки текста в письме'],
 ['!table.diff','Найти опечатки в артикулах старой и новой ведомости по коду'],
 ['!table.check','Проверить номер страницы в документе'],
 ['!table.diff','compare two versions of a library by semver in TypeScript']
];
const answer=[];
const get=async inputs=>(await workbench({op:'help',title:'Выбрать метод',inputs,output_format:'raw'},ctx)).result.structuredContent;
function choice(r) {
 const s=r.selection;
 return {key:s?.name??s?.op??s?.language??r.field?.name??r.hostTool?.name??r.hostTool??r.route??r.proposal?.kind??'none',
   environment:s?.environment,version:s?.version,language:s?.language,project:s?.launch?.project};
}
for(let i=0;i<cases.length;i+=10){
  const group=cases.slice(i,i+10);
  const queries=group.map(([,query,language,project])=>({query,...(language&&{language}),...(project&&{project})}));
  const batch=await get({queries});
  assert.equal(batch.results.length,queries.length);
  for(const [n,[expected,query,language,project]]of group.entries()){
    const single=await get(queries[n]), a=choice(single), b=choice(batch.results[n]);
    const accepts=c=>expected.startsWith('!')?c.key!==expected.slice(1):
      (c.key===expected&&(expected!=='panel-series-x40'||c.environment==='project'&&
        c.version===(project===first?'2.0.1':'7.0.3')&&c.project===project&&c.language===(language==='typescript'?'bun':language)));
    const ok=accepts(a)&&accepts(b)&&a.key===b.key;
    answer.push({query,expected,actual:a.key,batch:b.key,ok,version:a.version,language:a.language});
  }
}
const errors=answer.filter(r=>!r.ok);
await writeFile(out,JSON.stringify(answer,null,2)+'\n',{flag:'wx'});
console.log(answer.length-errors.length,'/',answer.length,errors.map(r=>[answer.indexOf(r)+1,r.actual,r.batch]));
if(mode==='verify')assert.deepEqual(errors,[]);
