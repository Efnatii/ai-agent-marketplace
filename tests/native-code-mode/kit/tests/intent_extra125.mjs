import {readdir} from 'node:fs/promises';
import {resolve,join}from'node:path';
import{pathToFileURL}from'node:url';
import assert from 'node:assert/strict';
const base=resolve(process.argv[2]||process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'),'native-releases'),[name]=await readdir(base);
const {workbench}=await import(pathToFileURL(join(base,name,'native-workbench.mjs')));
const cases=[
 [
  "code_mode",
  "Запусти несколько параллельных вызовов MCP и передай ответ сервиса дальше"
 ],
 [
  "code_mode",
  "Прочитать данные двух внешних MCP и передать их в третью ячейку"
 ],
 [
  "service_mcp",
  "Получи по обозначению деталь через MCP системы КОМПАС"
 ],
 [
  "service_mcp",
  "Запросить у сервиса историю одной детали"
 ],
 [
  "service_mcp",
  "Получить у поставщика через MCP данные за два дня"
 ],
 [
  "profile",
  "Покажи время и расход вызовов этого подключения к MCP"
 ],
 [
  "job_id",
  "Дождись завершения всего одного запуска"
 ],
 [
  "job_id",
  "Ожидание запуска до четырех секунд"
 ],
 [
  "job_id",
  "Подожди 5 секунд завершение одной задачи"
 ],
 [
  "job_ids",
  "Дождись завершения шести фоновых заданий"
 ],
 [
  "job_ids",
  "Дождись 12 фоновых задач"
 ],
 [
  "job_ids",
  "Ожидание нескольких задач в группе"
 ],
 [
  "table.page",
  "Дай 5 строк таблицы по ссылке с позиции 25"
 ],
 [
  "table.write",
  "Запиши таблицу в xlsx"
 ],
 [
  "script_path",
  "Запусти мой файл C:/src/test.py, не изменяй его"
 ],
 [
  "script_path",
  "Запусти скрипт без редактирования файла"
 ],
 [
  "apply_patch",
  "Отредактируй код в файле test.py, не переписывая всё"
 ],
 [
  "apply_patch",
  "Исправь опечатку в README.md, не меняя формат"
 ],
 [
  "catalog",
  "Найди пакет Python для вычисления расстояния"
 ],
 [
  "python",
  "Посчитай сумму с помощью библиотеки Python"
 ],
 [
  "load_parts",
  "Читай срез массива из переменной"
 ],
 [
  "object.page",
  "Дочитай 80 байт начиная с 200 у версии объекта"
 ],
 [
  "object.put",
  "Записать новый объект из массива байтов"
 ],
 [
  "object.read",
  "Прочитать значение сохраненного объекта"
 ],
 [
  "save_as",
  "Запомни результат в именованной переменной для следующей ячейки"
 ],
 [
  "snapshot.save",
  "Сохрани снимок переменных для работы завтра"
 ],
 [
  "doctor",
  "Проверь доступность интерпретаторa Bun"
 ],
 [
  "recipe.search",
  "Покажи готовый рецепт переноса данных"
 ],
 [
  "document.read",
  "Извлеки текст PDF со статьёй про MCP"
 ],
 [
  "index.source",
  "Показать исходный документ из локального индекса MCP"
 ]
];
const rows=[];
for(const [expected,query]of cases){
 const a=await workbench({title:'Сопоставить задачу и выбор',op:'help',inputs:{query},output_format:'raw'},{});
 assert(!a.result.isError);
 const v=a.result.structuredContent;
 const value=v.route??v.hostTool??(v.field?.name==='language'?v.field.hint.match(/language:"(\w+)"/)?.[1]:v.field?.name)??Object.keys(v.operations)[0]??null;
 rows.push({expected,value,query});
}
console.log(JSON.stringify(rows));
assert.deepEqual(rows.filter(test=>test.expected!==test.value),[]);
