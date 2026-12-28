// Format hints must respect the caller's language, excluded packages and ambiguous vocabulary.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {join,resolve} from 'node:path';
import {readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const root=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const versions=join(root,'native-releases');
const [only,...other]=await readdir(versions);
assert.equal(other.length,0);
const {taskPlan,taskScore}=await import(pathToFileURL(join(versions,only,'native-task-choices.mjs')));
const cases=[
  ['Распаковать ZIP в памяти и сверить файл комплектации внутри','bun','fflate'],
  ['Раскрыть файлы архива отчётов.zip','node','fflate'],
  ['Extract zip entries in memory','typescript','fflate'],
  ['Проверить содержимое ZIP в Node.js',undefined,'fflate'],
  ['Распаковать zip без fflate','node',''],
  ['Проверить почтовый индекс ZIP в архиве заказов','node',''],
  ['Extract US ZIP codes from this table','node',''],
  ['Determine ZIP code on a product package','bun',''],
  ['Разобрать ZIP64','node',''],
  ['Распаковать архив ZIP с паролем','node',''],
  ['Распаковать архив .7zip','node',''],
  ['Распаковать gzip в памяти','node',''],
  ['Сверить дату zip-файла и размер','node',''],
  ['Открыть архив ZIP с помощью Python','python',''],
  ['Преобразовать двоичное поле из Windows-1251 в текст UTF-8','node','iconv-lite'],
  ['Перекодировать CP866 в UTF-8','bun','iconv-lite'],
  ['Decode a Shift_JIS text file','typescript','iconv-lite'],
  ['Convert bytes from ISO-8859-15 to UTF-8','node','iconv-lite'],
  ['Декодировать текст KOI8-R','bun','iconv-lite'],
  ['Определить номер сборки Windows 11','node',''],
  ['Прочитать системное событие номер 1251','node',''],
  ['Получить текст из UTF-8','bun',''],
  ['Convert CP1251 bytes without iconv-lite','bun',''],
  ['Декодировать байты CP1251 средствами Python','python',''],
  ['Перекодировать Win1251 в PowerShell','powershell',''],
  ['Распаковать архив zip без внешних библиотек','bun','']
];
for(const [q,lang,expected]of cases)test(q,()=>{
  const plan=taskPlan(q,lang);
  const actual=['fflate','iconv-lite'].filter(n=>taskScore(plan,n,'import',true,0)>0);
  assert.deepEqual(actual,expected?[expected]:[]);
});
