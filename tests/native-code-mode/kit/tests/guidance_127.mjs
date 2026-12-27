// The first six tasks reproduce the field comparison. Keep opposite actions in this list.
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {readdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
export const examples = [
  ["document.read","Прочитай из текущей папки документ sample.xlsx, извлеки его содержимое для анализа."],
  ["table.diff","Сравни два списка по ключу item и найди изменения количества. До [{\"item\":\"QF1\",\"qty\":0},{\"item\":\"KM2\",\"qty\":3}]. После [{\"item\":\"KM2\",\"qty\":3},{\"item\":\"QF1\",\"qty\":4}]."],
  ["recipe.search","Найди сохранённый рецепт по фразе «сумму ведомости». Ничего не запускай."],
  ["table.check","Проверь как таблицу [{\"item\":\"QF1\",\"qty\":0},{\"item\":\"KM2\",\"qty\":0}]. Нужно две строки, уникальные item и контрольная сумма qty равна нулю. Ноль допустим."],
  ["catalog","Поищи среди установленных библиотек по запросу «OCR». Пока ничего не устанавливай."],
  ["profile","Покажи статистику времени и расхода вызовов нынешнего подключения."],
  ["recipe.search","Найди сохраненный рецепт для проверки ведомости"],
  ["recipe.search","Поищи записанный рецепт по названию"],
  ["recipe.search","Покажи список сохранённых рецептов"],
  ["recipe.search","Find a saved recipe by name"],
  ["recipe.save","Сохрани новый рецепт расчёта"],
  ["recipe.save","Записать рецепт в хранилище"],
  ["recipe.save","Save a recipe"],
  ["recipe.test","Проверь сохранённый рецепт на контрольных примерах"],
  ["recipe.run","Выполни сохранённый рецепт"],
  ["recipe.run","Run a saved recipe"],
  ["recipe.resume","Возобнови сохранённый рецепт"],
  ["recipe.plan","Покажи план сохранённого рецепта"],
  ["recipe.export","Экспортируй сохранённый рецепт"],
  ["recipe.import","Импортировать пакет рецепта"],
  ["table.check","Проверь уникальность строк таблицы"],
  ["table.check","Найди дубликаты в строках таблицы"],
  ["table.check","В таблице должны быть уникальные артикулы и нулевой итог"],
  ["table.check","Проверь строки таблицы, в них возможны пропуски"],
  ["table.check","Check table rows for duplicate keys"],
  ["table.page","Открой строки таблицы по ссылке ref"],
  ["table.page","Покажи следующие 10 строк сохранённой таблицы"],
  ["table.page","Read table rows by ref"],
  ["table.diff","Сравни две таблицы по ключу item"],
  ["table.diff","Сравнить строки таблиц по уникальному ключу"],
  ["table.write","Сохранить таблицу в Parquet"],
  ["document.read","Прочитай файл report.xlsx"],
  ["document.read","Извлеки данные из документа PDF"],
  ["document.read","Прочти таблицу из файла ведомость.xlsx"],
  ["document.read","Read the file bill.xlsx"],
  ["profile","Покажи статистику вызовов подключения"],
  ["profile","Сколько времени ушло на вызовы?"],
  ["profile","Оцени задержки вызовов и расход токенов"],
  ["profile","Затраты времени на вызовы"],
  ["profile","Профиль вызовов за этот сеанс"],
  ["profile","Show call latency and token usage"],
  ["kit","Пакет зависимых вызовов в Code Mode"],
  ["kit","Построить граф вызовов Code Mode"],
  ["view","Показать график времени в виджете"],
  ["code_mode","Отправить два параллельных запроса MCP"],
  ["service_mcp","Получить запись через сервис MCP"],
  ["index.search","Найди строку в индексе проекта"],
  ["apply_patch","Замени строку в файле расчёта calc.py"]
];
export async function evaluate(root,queries=examples){
 const [name,...other]=await readdir(join(root,'native-releases'));
 assert(name&&!other.length);
 const {workbench}=await import(pathToFileURL(join(root,'native-releases',name,'native-workbench.mjs')));
 const deny=new Proxy({}, {get(){throw Error('No execution or project data during help lookup')}});
 const rows=[];
 for(const [expected,query]of queries){
  const {result}=await workbench({op:'help',inputs:{query},output_format:'raw',title:'Подобрать действие'},{auth:deny,activity:deny,session:deny});
  assert(!result.isError);
  const value=result.structuredContent;
  assert.deepEqual(JSON.parse(result.content[0].text),value);
  const choices=[value.route,value.hostTool,value.field?.name,...Object.keys(value.operations??{})].filter(Boolean);
  rows.push({expected,query,first:choices[0]??null,rank:choices.indexOf(expected)+1,choices});
 }
 return rows;
}
if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url)
 process.stdout.write(JSON.stringify(await evaluate(resolve(process.argv[2]))));
