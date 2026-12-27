---
name: native-execution
description: >-
  Используй для локальных файлов, программ, ячеек и скриптов в Codex. Выбор среды
  Node.js, Python, PowerShell, Bun, TypeScript, SQL и других языков. Поиск библиотек,
  извлечение страниц PDF, сверка документов и таблиц Excel, проверка ведомостей,
  пересчёт сметы, поиск в индексе проекта, передача данных, сохранённые рецепты,
  правка и повтор кода, ожидание фоновых задач и чтение вывода по частям.
---

# Inline запуск кода

Локальный код, чтение файлов, командлеты и поиск модулей выполняй через `mcp__native_js__js` (`native_js.js`) (Code Mode — `tools.mcp__native_js__js`). `exec_command` разрешён только при недоступности Native или по явной просьбе о терминале. `apply_patch` только для правки файла.

Начни с `title` до 80 символов на языке пользователя. Назови действие и объект даже для ожидания и `raw`.

Сохрани среду. Сначала готовый `op`, затем профильный пакет. Python — стили XLSX openpyxl, опечатки RapidFuzz, пути в графе NetworkX, геометрия Shapely, единицы Pint, XPath lxml. PowerShell — Get-ExcelSheetInfo (ImportExcel), ConvertFrom-Yaml (powershell-yaml). Node — CSV papaparse, AST @babel/parser. Bun — деньги decimal.js. Простое — встроенными функциями.

- PowerShell → `{"title":"Узнать версию модуля","language":"powershell","code":"Get-Module -ListAvailable Pester"}`
- Python → `{"title":"Проверить граф","language":"python","code":"import networkx as nx\nprint(nx.__version__)"}`
- TypeScript → `{"title":"Проверить цену","language":"bun","source_type":"typescript","code":"const p: number=6;console.log(p*2)"}`. JavaScript в Bun — без `source_type`.
- Node.js → `{"title":"Узнать рабочую папку","language":"node","code":"nodeRepl.write(nodeRepl.cwd)"}`.
- Файл → `{"title":"Сверить май","script_path":"audit.py","args":["за май","5"]}`. Без `code`.

Сохрани исходник. `language:"auto"` определяет явную первую команду. Не оборачивай языки в JS. Сервис → его MCP. Поиск — `native_js js script_path`.

## Выбор операции

Знакомый `op` → `inputs` без кода. Иначе `op:"help",inputs:{query:"кратчайший путь в графе"}`. В `structuredContent.selection` ищи op, язык и пакет. Сверь `operations`, `field`, `hostTool`, `route`. `catalog`, `job_id`, `edit`, `script_path` идут наверху.

| Задача | Что вызвать |
|---|---|
| Сравнить строки по ключу, проверить дубли и единицы | `op:"table.diff"` с `before,after,key`, `table.check` с `source`, ключом `key`, числом строк `expected` и суммами по полям `sums`, `query` для выборки |
| Страница сохранённой таблицы по ссылке | `table.page` с `ref,start,limit` |
| Прочитать PDF, сравнить редакции, проверить извлечение | `document.read`, `document.diff`, `document.verify`. Для правки соблюдай профильный навык |
| Сверить ведомость, найти ссылки и последствия изменений | `engineering.check`, по актуальному индексу `index.search`, `index.source`, `index.impact` |
| Рассчитать итог, обновить его, узнать источник | `calc.total`, `calc.update`, `object.trace` |
| Повторить расчёт | `recipe.search`, `recipe.plan`, `recipe.resume` |
| Время и расход вызовов подключения | `op:"profile"` без кода и параметров |

Две строки с нулевым итогом — `expected:2,sums:{amount:0}`. Сверь `ok` и `issues`.

## Среда

- SQL → `language:"sql"` и `inputs.tables`, C# → `language:"csharp"`. Проверка сред — `op:"doctor"`. Для `rg` в Node используй `execFile` с `shell:false`, явные аргументы и проверку кода выхода.
- Новый пакет ищи по задаче без `op`. `catalog:{query:"OCR"}` → `structuredContent.items`, `catalog:{queries:["xlsx","скан"]}` → `structuredContent.results[].items`. Сверь версию, `mode`, импорт и результат. [Библиотеки и $](references/library.md).

## Данные и Code Mode

Ячейка Code Mode → `Promise.allSettled`, проверка `isError`, медиа и страниц, зависимый запрос. При новом решении остановись.

Report для показа, `raw_view` для дословного просмотра. В Code Mode `output_format:"raw"`. Сначала проверь блоки, `structuredContent`, код выхода и stderr. Передай итог, ошибки и ссылку. У расчёта JSON в `stdout.text`. Все ветки упали и нет карточки → в этой ячейке передай один раз `title` и `show_error:true`. [Страницы](references/pages.md).

- Сохрани `session_id` (`main`), чат, язык, папку и профиль. Субагенты изолированы. Для параллельных веток задай разные имена. После 300 с простоя или сбоя проверь сеанс.
- Разовые данные — `inputs`, обмен между языками — `save_as` и `load_values`, срез по имени и версии — `load_parts`, запись — `values:"put"`. [Типы](references/runtimes.md) и [параметры](references/parameters.md).
- Меняй строки сохранённой ячейки по `edit.ref`. До повтора сверь эффекты и входы. [История и откат](references/edits.md).
- Через `store` сохраняй функции, проверяй свежесть. `op:"kit"` → `flow.data`, `flow.choose`, `flow.auto` для одобренных веток. Не исполняй метаданные. Сохраняй точки восстановления. [Примеры](references/workbench.md).

## Фон и чтение

Укажи `yield_after_ms`. При `state:"running"` продолжи с тем же `job_id` и целым `wait_ms` от 0 до 15000. До 32 `job_ids` с `wait_for:"any"` или `"all"`. Проверь каждый итог. Дочитай диапазон через `job_id`, `stream`, `offset`, `limit_bytes` либо конец через `tail_bytes` до 32768. [Архив и отмена](references/outputs-and-packages.md).

[Руководство](references/guide.md) · [Виджет](references/presentation.md) · [Клиенты MCP](references/sdk.md)
