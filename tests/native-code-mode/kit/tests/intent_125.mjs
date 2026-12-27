// Frozen prompts from the earlier selection test. The language comes from the field hint.
import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {readdir} from 'node:fs/promises';
const root=resolve(process.env.NATIVE_TEST_PLUGIN??join(import.meta.dirname,'../plugins/native-code-mode'));
const [name,...extra]=await readdir(join(root,'native-releases'));
assert.equal(extra.length,0);
const {workbench}=await import(pathToFileURL(join(root,'native-releases',name,'native-workbench.mjs')));
const noEffects=new Proxy({}, {get(){throw Error('Lookup must not execute code, read user data or call a service')}});
async function advise(query,output_format='raw',extra={}){
 const a=await workbench({op:'help',title:'Выбрать способ работы',inputs:{query,...extra},output_format},{activity:noEffects,auth:noEffects,session:noEffects});
 assert(!a.result.isError,query);
 assert.equal(a.result.content.length,1);
 const value=a.result.structuredContent;
 if(output_format==='raw')assert.deepEqual(value,JSON.parse(a.result.content[0].text));
 else assert.equal(value,undefined);
 return value??a.result.content[0].text;
}
const previous=[
 ["table.diff","Сравни две таблицы в памяти по артикулу и найди изменившиеся позиции."],
 ["document.read","Извлеки текст с 3-й и 8-й страниц локального PDF."],
 ["powershell","Выполни командлет Get-Service для списка системных служб."],
 ["recipe.search","Найди ранее проверенный рецепт сверки сметы, ничего не запускай."],
 ["table.check","Проверь строки на пропуски, повторные ключи, единицы измерения и полноту страниц."],
 ["job_id","Дождись результата уже начатой фоновой задачи, идентификатор известен."],
 ["index.search","Найди фразу в уже построенном локальном индексе проекта."],
 ["apply_patch","Исправь конкретную опечатку в файле проекта, не запуская скрипт."],
 ["catalog","Подбери установленную библиотеку распознавания сканов."],
 ["profile","Покажи время и объём вызовов этого подключения."],
 ["python","Вычисли медиану через библиотеку Python numpy."],
 ["document.diff","Найди, что именно изменилось между двумя редакциями документа."],
 ["job_ids","У меня четыре идентификатора задач, дождись первой завершившейся одним вызовом."],
 ["index.source","Покажи исходную страницу по названному номеру записи в готовом индексе."],
 ["object.trace","Узнай происхождение версии сохранённого набора данных."],
 ["service_mcp","Запроси деталь у подключённого сервиса КОМПАС-3D по обозначению."],
 ["calc.update","С учётом поправки к двум строкам пересчитай затронутые позиции сохранённой сметы."],
 ["bun","Выполни фрагмент TypeScript без записи в файл."],
 ["edit","В уже сохранённой ячейке исправь только строки 5–6 и выполни новый вариант."],
 ["save_as","Сохрани результат расчёта Python по имени для следующей ячейки PowerShell."],
 ["document.verify","Проверь качество извлечения текста из локального документа."],
 ["query sql","Выполни только чтение SQL с группировкой по артикулу."],
 ["table.page","Получить ещё двадцать строк сохранённой таблицы по ссылке, начиная с 800."],
 ["checkpoint.get","Загрузи контрольную точку ранее начатой операции по идентификатору."],
 ["doctor","Уточни, какие дополнительные среды выполнения доступны в текущей установке."],
 ["script_path","Запусти существующий скрипт .ps1 двумя аргументами без переписывания текста."],
 ["recipe.plan","Покажи проверенные шаги готового рецепта и необходимые привязки без выполнения."],
 ["index.impact","Найди затронутые документы проекта по изменившимся тегам в готовом индексе."],
 ["object.page","Возьми только байты 400–500 сохранённой версии объекта."],
 ["code_mode","Одновременно запроси данные из двух разных сервисов и по их ответам вычисли точный третий запрос."],
];
const neighbors=[
 ["table.page","По ссылке на таблицу возьми строки 14–18"],
 ["table.page","Открой вторую страницу таблицы по ref с позиции 40"],
 ["table.page","Есть ссылка на сохранённую таблицу. Дай следующую порцию записей"],
 ["table.check","Проверить сохранённую таблицу на дубли и пропуски"],
 ["table.diff","Сравни строки таблиц по ключу"],
 ["load_parts","Из сохранённой переменной возьми срез массива для ячейки Python"],
 ["load_parts","Передай в ячейку срез массива из именованной переменной"],
 ["load_parts","load_parts"],
 ["object.page","Возьми 120 байтов с середины сохранённого объекта"],
 ["object.page","Нужен диапазон байтов версии набора по ссылке"],
 ["object.page","Читать байты 25–90 уже записанной версии объекта"],
 ["object.put","Сохрани новый объект размером 64 байта"],
 ["object.put","Запиши новый набор байтов"],
 ["object.read","Полностью прочитать сохранённое значение объекта"],
 ["object.trace","Откуда взялась сохранённая версия объекта"],
 ["script_path","Запусти без правок скрипт analysis.py"],
 ["script_path","Выполнить готовый .ts без изменения файла"],
 ["script_path","Запусти расчёт report.ps1, не переписывай код"],
 ["script_path","Запустить файл scripts/build.js без замены содержимого"],
 ["script_path","Run the existing task.py without editing it"],
 ["script_path","Выполни готовый файл main.py без правки кода"],
 ["script_path","Run report.ps1 without rewriting the script"],
 ["apply_patch","Исправь скрипт build.ps1 без запуска"],
 ["apply_patch","Замени две строки в файле calc.py и запусти после проверки"],
 ["apply_patch","Измени src/file.ts без переписывания остального кода"],
 ["edit","В сохранённой ячейке Python замени строку 2 и повтори запуск"],
 ["job_ids","Есть три фоновые задачи. Дождись первой завершённой"],
 ["job_ids","Дождись всех запусков одним вызовом"],
 ["job_ids","Подожди завершения двух запусков"],
 ["job_ids","Дождаться завершения 4 задач"],
 ["job_ids","Дождись любого из имеющихся идентификаторов запусков"],
 ["job_ids","Wait for any of three jobs"],
 ["job_id","Дождись одной фоновой задачи с известным идентификатором"],
 ["job_id","Подожди окончания этого запуска"],
 ["job_id","Ожидание одного задания"],
 ["job_id","Дождись одного запуска не дольше 5 секунд"],
 ["python","Вычисли среднее в Python с помощью библиотеки statistics"],
 ["python","Через библиотеку pandas в Python посчитай количество строк"],
 ["python","Используй библиотеку numpy в Python для вычисления среднего"],
 ["python","Выполни расчёт на Python через библиотеку NumPy"],
 ["catalog","Подбери библиотеку Python для вычисления медианы"],
 ["catalog","Найди установленную библиотеку Python для таблиц"],
 ["catalog","Какие доступны библиотеки Python для вычислений?"],
 ["catalog","Найти модули и установленные библиотеки OCR"],
 ["bun","Выполни TypeScript в Bun с помощью библиотеки zod"],
 ["save_as","Запомни итог Python для следующего вызова в Bun"],
 ["save_as","Результат расчёта Python сохранить по имени и передать в PowerShell"],
 ["save_as","Сохрани результат по имени для другой ячейки"],
 ["save_as","Передать номер позиции из Python в Node.js"],
 ["snapshot.save","Сохранить снимок переменных Python"],
 ["table.write","Сохрани таблицу как parquet"],
 ["service_mcp","Прочитать карточку изделия через подключённый MCP сервиса"],
 ["service_mcp","Запроси сведения из внешнего сервиса по номеру детали"],
 ["service_mcp","Узнай массу детали через КОМПАС-3D MCP"],
 ["service_mcp","Получить документ от сервиса через его MCP"],
 ["code_mode","Запроси два сервиса параллельно, затем проверь ответы и передай результат в третий"],
 ["code_mode","Сделать два независимых чтения MCP и использовать их в зависимом запросе"],
 ["code_mode","Запусти несколько запросов разных MCP одновременно"],
 ["code_mode","Объедини две ветки вызовов из разных сервисов в одной ячейке"],
 ["code_mode","Сначала прочитай у двух сервисов, затем передай идентификатор в третий сервис"],
 ["code_mode","Два параллельных обращения к MCP, затем запрос на основе ответов"],
 ["code_mode","В Code Mode соедини два запроса сторонних MCP"],
 ["query","Сделай SQL запрос к таблице сервисов с группировкой"],
 ["index.search","Найди упоминание MCP в индексе проекта"],
 ["document.read","Извлечь текст страницы PDF об интеграции сервиса"],
 ["kit","Пакет связанных вызовов в Code Mode"],
 ["job_ids","Дождись нескольких фоновых задач MCP"],
 ["profile","Покажи расход вызовов и время этого подключения"],
 ["doctor","Какие интерпретаторы доступны для запуска?"],
];
function label(v){
 if(v.route)return v.route;
 if(v.hostTool)return v.hostTool;
 if(v.field?.name==='language')return v.field.hint.match(/language:"(\w+)"/)?.[1];
 return v.field?.name??Object.keys(v.operations)[0];
}
for(const [group,samples] of [['Контроль',previous],['Границы',neighbors]]){
 for(const [expected,query] of samples)test(group+' · '+query,async()=>{
   const v=await advise(query);
   assert(expected.split(' ').includes(label(v)),JSON.stringify({expected,got:label(v),query}));
   if(v.field||v.hostTool||v.route)assert.deepEqual(v.operations,{});
   if(['code_mode','service_mcp'].includes(expected)){
     assert.equal(v.route,expected);assert(!v.hostTool&&!v.field);
     assert(v.input.includes('MCP'));assert((await advise(query,'report')).includes(v.input));
     if(v.route==='code_mode')assert(/Code Mode/.test(v.input));
   }
 });
}
test('Выбор раздела ограничивает подсказку операциями раздела',async()=>{
 const v=await advise('Два параллельных запроса через MCP, затем запрос SQL','raw',{topic:'query'});
 assert.deepEqual(Object.keys(v.operations),['query']);assert(!v.route&&!v.hostTool&&!v.field);
});
test('Точная операция остаётся верхней подсказкой',async()=>{
 const items=await workbench({op:'help',inputs:{},output_format:'raw'},{});
 const groups=items.result.structuredContent.operations;
 assert(Array.isArray(groups)&&groups.length);
 for(const topic of groups){
  const {result}=await workbench({op:'help',inputs:{topic},output_format:'raw'},{});
  for(const name of Object.keys(result.structuredContent.operations)){
   const hit=await advise(name);
   assert.equal(label(hit),name);
  }
 }
});
