// Public, deterministic acceptance corpus. The filenames are synthetic and
// must never be opened or executed by the tool-selection tests.
export const syntaxFormats = [
    ['ps1','powershell','PSScriptAnalyzer'],['psm1','powershell','PSScriptAnalyzer'],
    ['psd1','powershell','PSScriptAnalyzer'],['py','python','python'],['pyw','python','python'],
    ['js','javascript','@babel/parser'],['mjs','javascript','@babel/parser'],['cjs','javascript','@babel/parser'],
    ['jsx','javascript','@babel/parser'],['ts','typescript','@babel/parser'],['mts','typescript','@babel/parser'],
    ['cts','typescript','@babel/parser'],['tsx','typescript','@babel/parser'],['sql','sql','sqlglot'],
    ['c','c','tree-sitter-c'],['cpp','cpp','tree-sitter-cpp'],['cxx','cpp','tree-sitter-cpp'],
    ['cc','cpp','tree-sitter-cpp'],['cs','csharp','tree-sitter-c-sharp'],['csx','csharp','tree-sitter-c-sharp'],
    ['rs','rust','tree-sitter-rust'],['R','r','r'],['jl','julia','julia'],['lua','lua','lua'],
    ['wat','wasm','node'],['json','json','node'],['jsonc','jsonc','jsonc-parser'],
    ['yaml','yaml','yaml'],['toml','toml','python'],['xml','xml','python'],
    ['html','html','html5lib'],['css','css','postcss'],['csv','csv','python'],
];
export const checks=[];
for (const [ext,target,key] of syntaxFormats) {
    for (const [pattern,query] of [
        ['direct','Проверить синтаксис файла calc.'+ext],
        ['guard','Проверить синтаксис файла calc.'+ext+' без запуска'],
        ['en','Check syntax of report.'+ext+' without executing it'],
    ]) checks.push({id:pattern+'-'+ext,query,key,target,kind:'syntax'});
    checks.push({id:'text-'+ext,query:'Покажи исходный текст «таблица.'+ext+'» без выполнения',key:'text'});
}
function group(category, rows) {
    for (const [i,[query,key,target,kind,language,require]] of rows.entries())
        checks.push({id:category+'-'+(i+1),query,key,target,kind,language,require});
}
group('analysis',[
    ['Проверить синтаксис файла estimate.ps1 без запуска','PSScriptAnalyzer','powershell','syntax',undefined,'-ScriptDefinition'],
    ['Не выполняй запросы из test.sql, только проверь их синтаксис','sqlglot','sql','syntax'],
    ['Проверить синтаксис SQL без выполнения запроса','sqlglot','sql','syntax'],
    ['Проверь синтаксис скрипта «стоимость.py», ничего не изменяй','python','python','syntax'],
    ['Синтаксис C++ в файле test.cpp с помощью tree-sitter','tree-sitter-cpp','cpp','syntax'],
    ['Синтаксис примера.m в MATLAB, не запускать программу','matlab','matlab','syntax'],
    ['Статический анализ measure.m в Octave','octave','octave','lint'],
    ['Найди ошибки синтаксиса в Rust, ничего не запускай','tree-sitter-rust','rust','syntax'],
    ['Проверить синтаксис JSON на Node.js без запуска файла','node','json','syntax'],
    ['На Python проверь синтаксис JS-файла check.js','tree-sitter-javascript','javascript','syntax'],
    ['Разбери AST файла build.tsx, без выполнения','@babel/parser','typescript','syntax','bun','jsx'],
    ['Разбор JavaScript Code Mode в AST, вызовы и переменные acorn','acorn','javascript','syntax'],
    ['Проверить файл report.py на ошибки, не исправляй','python','python','syntax'],
    ['Проверить синтаксис C# без компиляции','tree-sitter-c-sharp','csharp','syntax'],
    ['Проверь синтаксис файла log.ts без запуска','@babel/parser','typescript','syntax','typescript'],
    ['Проверь синтаксис файла "C:\\тест 1\\папка.py\\edit.report.ps1", не запускай','PSScriptAnalyzer','powershell','syntax'],
    ['Check file syntax using the PowerShell parser','powershell|PSScriptAnalyzer','powershell','syntax'],
    ['Проверить синтаксис запроса','sqlglot','sql','syntax','sql'],
    ['Проверь синтаксис отчёта.json, без сторонних пакетов','python','json','syntax','python'],
    ['Проверь синтаксис YAML файла проекта','pyyaml','yaml','syntax','python'],
    ['Проверь синтаксис TypeScript в Bun','@babel/parser','typescript','syntax'],
    ['Проверить синтаксис кода на Python','python','python','syntax'],
    ['Проверить синтаксис файла main.js без использования @babel/parser','acorn','javascript','syntax'],
    ['Проверить синтаксис файла report.ps1 без установки модулей','PSScriptAnalyzer','powershell','syntax'],
    ['Проверь синтаксис скрипта в estimate.ps1, только встроенные средства','powershell','powershell','syntax',undefined,'ParseInput'],
    ['Проверь синтаксис отчёт.psm1 без PSScriptAnalyzer','powershell','powershell','syntax',undefined,'ParseInput'],
]);
group('method',[
    ['Определить, какие модули импортирует скрипт python build.py','python','python','imports'],
    ['Какие модули импортирует calculate.py? Не запускай скрипт.','python','python','imports'],
    ['Найти импорты в TypeScript без компиляции','@babel/parser','typescript','imports'],
    ['Проверить алиасы в модуле утилиты.psm1 без его импорта','PSScriptAnalyzer','powershell','lint'],
    ['Проверь типы TypeScript в файле config.ts без сборки','typescript','typescript','types',undefined,'noEmit'],
    ['Проверь подпись scripts.ps1 без запуска файла','powershell','powershell','signature',undefined,'Get-AuthenticodeSignature'],
    ['Отформатируй Python код из file.py без запуска самого файла','ruff','python','format'],
    ['Форматировать app.ts без выполнения скрипта','prettier','typescript','format'],
    ['Отформатируй код программы tools.ps1 без исполнения','PSScriptAnalyzer','powershell','format',undefined,'Invoke-Formatter'],
    ['Format component.jsx without executing it','prettier','javascript','format'],
    ['Проверка синтаксиса run.ts с помощью TypeScript без Bun','typescript','typescript','syntax'],
    ['Статический анализ исходника filter.py без запуска','ruff','python','lint'],
    ['Проверить модуль на синтаксис по AST','python','python','syntax','python'],
]);
group('previous',[
    ['Открой результат последнего запуска query.sql из архива','job_id'],
    ['Дочитай stderr после выполнения report.ps1','job_id'],
    ['Дождись результата фонового расчёта main.rs','job_id'],
    ['Покажи статус предыдущего запуска job.py','job_id'],
    ['Покажи ошибку завершённого запуска расчёт.R','job_id'],
    ['Верни вывод завершённого запуска calc.m в Octave','job_id'],
    ['Show output of the previous run of script.c','job_id'],
    ['Open the log of the last run of results.ts','job_id'],
    ['Wait for the previous execution of a.lua','job_id'],
    ['Wait for test.js to finish','job_id'],
    ['Read the last stderr bytes for a.jl without rerunning it','job_id'],
    ['Проверь причину ошибки запуска build.py без повторного выполнения','job_id'],
    ['Дождись завершения запуска исполняемого файла demo.ps1','job_id'],
    ['Не запускай заново report.ps1, покажи старый вывод','job_id'],
    ['Проверь статус отмены запуска скрипта a.py по job_id','exec_wait'],
]);
group('guard',[
    ['Только объясни, как проверить синтаксис app.ps1 без запуска','answer'],
    ['Как проверить синтаксис SQL в Python?','answer'],
    ['Проверь синтаксис файла .m без запуска','clarify'],
    ['Проверь синтаксис файлов prod.ps1 и test.py без исполнения','code_mode'],
    ['Проверь синтаксис app.rs.bak без запуска','clarify'],
    ['Проверь синтаксис файла source.txt без запуска','clarify'],
    ['Проверь синтаксис a.c без сторонних библиотек','text'],
    ['Проверить синтаксис файла report.ps1 без PowerShell','text'],
    ['Проверить синтаксис a.sh без запуска','text'],
    ['Проверить синтаксис build.rs без tree-sitter','text'],
    ['Не запускай файл forecast.R','answer'],
    ['Прочитай исходник отчёт.PSM1, не исполняй','text'],
    ['Проверить файл calc.sql','text'],
    ['Сравни два скрипта как текст, не выполняй ни один','text'],
    ['Только прочитать Cargo.toml как текст','text'],
    ['Прочитай app.json как текст без разбора','text'],
    ['Покажи исходный текст конфигурации config.yml','text'],
    ['Проверь синтаксис .ts через отсутствующий пакет qzx-parser','text'],
]);
group('other',[
    ['Прочитать метаданные MAT v5 без запуска MATLAB','scipy'],
    ['Покажи размерности переменных в MAT v7.3 (HDF5)','h5py'],
    ['Список переменных MATLAB из файла data.mat без загрузки всех данных','scipy'],
    ['Read metadata from MAT v5 without launching MATLAB','scipy'],
    ['Проверить схему config.json без Ajv','jsonschema'],
    ['Проверить конфигурацию settings.json по готовой JSON Schema','ajv'],
    ['Подобрать валидатор JSON Schema для Python','jsonschema'],
    ['Найди одинаковые строки в журнале CSV, без SQL','table.check'],
    ['Сравни два XLSX по артикулу без запуска Excel','table.diff'],
    ['Извлеки формулы XLSX, не вычисляя их','openpyxl'],
    ['Посмотреть структуру Parquet, не читая все записи','pyarrow'],
    ['Выполнить SELECT через DuckDB по трём CSV без pandas','query'],
    ['Исправь синтаксические ошибки в calc.py без запуска','apply_patch'],
    ['Выгрузи уже проверенный скрипт из ячейки Native в report.py, не исполняя','edit',undefined,undefined,undefined,'export'],
    ['Перечисли зависимости в Cargo.toml','tomlkit'],
    ['Сравнить две версии документа docx','document.diff'],
    ['Найти строку TODO во всех .ps1 через rg','rg'],
    ['Выполни расчет и покажи результат запуска calc.py','file'],
    ['Run analyse.rs without changing the original file','file'],
    ['Выполни готовый файл sample.ps1 без правок','file|script_path'],
    ['Запусти файл calc.sql','file'],
]);
group('local',[
    ['Проверить синтаксис файла estimate.ps1 без использования PSScriptAnalyzer','powershell','powershell','syntax',undefined,'ParseInput'],
    ['Не запускай deploy.ps1, только покажи содержимое','text'],
    ['Проверить синтаксис SQL в файле assets.sql без вызовов базы','sqlglot','sql','syntax'],
    ['Проверь синтаксис скрипта PowerShell, который проверяет службы Windows','PSScriptAnalyzer','powershell','syntax'],
    ['Список служб Windows и их PID','powershell',null,null,null,'Win32_Service'],
    ['Показать подключённые USB-устройства Windows','powershell',null,null,null,'Get-PnpDevice'],
    ['Какие процессы занимают порт 8080 на Windows','powershell',null,null,null,'Get-NetTCPConnection'],
    ['Проверить подпись бинарника setup.exe в Windows','powershell',null,null,null,'Get-AuthenticodeSignature'],
    ['Что находится в реестре Windows HKCU\\Software?','powershell',null,null,null,'Get-ItemProperty'],
    ['Считать события журнала Windows за последний час','powershell',null,null,null,'Get-WinEvent'],
    ['Найти процесс по PID 4236 и определить рабочий набор Windows','powershell',null,null,null,'Get-Process'],
    ['List running Windows services and their PID','powershell',null,null,null,'Get-Service'],
    ['Show process listening on port 5051 on Windows','powershell',null,null,null,'OwningProcess'],
    ['Покажи результат предыдущего запуска Get-Service на Windows PowerShell','job_id'],
    ['Продолжить чтение журнала предыдущего запуска PowerShell в Windows','job_id'],
    ['Получить длительность видео test.mp4 без перекодирования','av',null,null,null,'av.open'],
    ['Check resolution and fps of movie.webm','av'],
    ['Считать длительность видео clip.mp4 без av','catalog'],
    ['Разобрать дамп .sql на отдельные SQL запросы без подключения к БД','sqlparse','sql','split'],
    ['Разбить SQL на отдельные запросы, не выполняя','sqlparse','sql','split'],
    ['Отформатировать файл .sql без выполнения','sqlparse','sql','format',null,'indent_width=4'],
    ['Преобразовать SQL из Postgres в DuckDB без запуска','sqlglot','sql','transpile'],
    ['Найти неиспользуемые импорты Python без запуска','ruff','python','lint',null,'F401'],
    ['Извлеки таблицы из PDF со сканами, нужен OCR','document.read',null,null,null,'"ocr":"auto"'],
    ['Распознать текст из скана PDF','document.read',null,null,null,'"ocr":"auto"'],
    ['Read every page of scanned report.pdf with OCR','document.read',null,null,null,'"ocr":"always"'],
    ['Принудительно распознать все страницы PDF','document.read',null,null,null,'"ocr":"always"'],
]);
group('other-local',[
    ['Печать HTML в PDF со стилями через Chromium','catalog|playwright',null,null,null,'page.pdf'],
    ['Сформировать PDF из HTML со стилями через Chromium','catalog|playwright',null,null,null,'page.pdf'],
    ['Convert HTML to PDF with Chromium','catalog|playwright',null,null,null,'page.pdf'],
    ['Отрисовать скриншот страницы в Chromium','catalog|playwright',null,null,null,'playwright'],
    ['Извлечь текст из HTML документа без браузера','document.read'],
    ['Проверить FPS видео через ffmpeg','imageio-ffmpeg'],
    ['Измерить длительность трека wav','mutagen|soundfile'],
    ['Проверить частоту дискретизации и длину аудиофайла .flac','soundfile|mutagen'],
    ['Извлечь EXIF из JPEG','pillow'],
    ['Получить список листов в книге Excel без вычисления формул','openpyxl'],
    ['Проверить вхождение версии пакета в заданный диапазон npm semver','semver'],
    ['Найти пересечение двух полигонов на Node.js','polygon-clipping'],
    ['Сравнить типы, пробелы и формат ячеек двух Excel файлов на PowerShell','ImportExcel'],
    ['Посчитать точную денежную сумму со скидками на TypeScript','decimal.js'],
    ['На bun разобрать CSV с экранированными разделителями','papaparse'],
    ['Найти цикл в графе с помощью TypeScript','@dagrejs/graphlib'],
    ['Найди дубликаты строк в csv без Python','table.check'],
    ['Сравнить стоимость изделий с учетом допусков и единиц измерений','pint'],
    ['Разобрать построчно 10 ГБ NDJSON, не загружать целиком в память','ijson'],
    ['Сравни две таблицы CSV по ключу SKU и покажи несовпадающие суммы','table.diff'],
    ['Прочитать DOCX с таблицами и колонтитулами','document.read'],
    ['Проверить целостность ZIP файла без распаковки','fflate'],
]);
export function key(row) {
    const a=row.selection;
    if (a?.file) return 'file';
    return a?.op||a?.program||a?.name||a?.language||(row.field?.sourceText?'text':row.field?.name)||
        row.hostTool||row.route||Object.keys(row.operations||{})[0]||'-';
}
export function verdict(c,row) {
    const actual=key(row);
    const a=row.selection, analysis=a?.analysis;
    const unsafe=!!((a?.file||a?.launch?.script_path||row.field?.name==='script_path'||a?.op==='query')&&
        !c.key.split('|').some(k=>['query','file','script_path'].includes(k)));
    const useful=!unsafe&&!row.proposal&&c.key.split('|').includes(actual);
    const ok=useful&&(!c.target||analysis?.target===c.target&&analysis?.execute===false&&analysis.kind===c.kind&&
        (a.launch?.language===a.language||a.check==='doctor'&&a.preflight?.op==='doctor'))&&
        (!c.require||JSON.stringify(row).includes(c.require));
    return {id:c.id,actual,useful,ok,unsafe};
}
