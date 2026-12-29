---
name: native-execution
description: >-
  Используй для локальных файлов, программ, ячеек и скриптов в Codex. Выбор среды
  Node.js, Python, PowerShell, Bun, TypeScript, SQL, C, C++, C#, Rust, R, Julia, MATLAB, Octave, Lua, WAT. Поиск библиотек, среды проекта,
  извлечение страниц PDF, сверка документов и таблиц Excel, проверка ведомостей,
  пересчёт сметы, поиск в индексе проекта, передача данных, сохранённые рецепты,
  запуск с сохранением файла, правка и повтор кода, ожидание фоновых задач и чтение вывода по частям.
---

# Inline запуск кода

В Code Mode вызывай `tools.mcp__native_js__js` (`native_js.js`). `title` — действие и объект на языке пользователя до 80 знаков.

- Сервис → его MCP. Обычные правки файлов → `apply_patch`. Терминал → по просьбе или без Native.
- По действию на строку с отступами. Данные → `inputs`. Язык выбирай для каждой ветки.
- Сначала готовый `op`. Для дублей и сверки массивов строк — [table.check и table.diff](../native-compare/SKILL.md). Простое действие или проверенный импорт → сразу. Подбор метода и первый импорт → `op:"help", inputs:{query:"задача"}`.
- Проверь импорт и версию. `proposal` требует проверки. С разрешения [установи](../native-install/SKILL.md) через `catalog.manager`. Метаданные не исполняй.
- Один поиск `inputs:{queries:["Проверить скрипт PowerShell",{query:"диапазон версий",language:"typescript",project:true}]}`. Сверь `results[i]`.
- К `selection.launch` добавь `title` и `inputs` для операции или `code` для среды. `project` — путь или `true`. [Поиск](../native-find/SKILL.md).
- Укажи имя файла или короткий признак кода (`fn main() { println!("ok"); }`). Для проверки пути добавь `title` к `selection.preflight`.

## Среды и повтор

Граф → NetworkX, точные суммы → decimal.js, командлеты → PowerShell, TypeScript → Bun. `rg` и Git в Node через `execFile` с аргументами и `shell:false`.

- PowerShell → `{"title":"Узнать версию модуля","language":"powershell","code":"Get-Module -ListAvailable Pester"}`
- Python → `{"title":"Проверить граф","language":"python","code":"import networkx as nx\nprint(nx.__version__)"}`
- TypeScript → `{"title":"Проверить цену","language":"bun","source_type":"typescript","code":"const p: number = 6;\nconsole.log(p * 2)"}`. JS в Bun — без `source_type`.
- Node.js → `{"title":"Узнать папку","code":"nodeRepl.write(nodeRepl.cwd)"}`. В REPL нет `process` и `node:process`. Импорт из проекта → `project`. Отдельный процесс → `mode:"isolated"` и `console.log`.
- Сохраняй язык исходника и зависимости проекта. Для новой задачи выбирай готовую операцию или библиотеку.
- SQL → `language:"sql"` и `inputs.tables`. Для C, C++, C#, Rust, R, Julia, MATLAB, Octave, Lua и WAT проверь среды одним `op:"doctor"` с `inputs.languages`. Передай `language` и проверенный `code` в [выбранную среду](references/runtimes.md). Отдельный запуск → `mode:"isolated"`.
- Готовый файл → `script_path:"audit.py", args:["за май"]` без `code`.
- Исполни `code` с `code_ref:"calc", save_source:"tools/calc.py"`. Правка и запуск → `edit:{ref:"calc",changes:[{start:2,text:"print(q * 8)"}]}` и тот же путь. Проверь `source_file.ok`. [История](references/edits.md).

- Ошибка RAW → `structuredContent.source_revision.ref`. Проверь эффекты до повтора. Новые данные → `edit:{ref,action:"rerun"}` с `inputs`. [Перенос](../native-env/SKILL.md).

## Выбор операции

Передай `op` и словарь `inputs`. Поля `catalog`, `job_id`, `edit`, `script_path` относятся к верхнему уровню. Сверяй `field`, `hostTool`, `route`.

| Задача | Операции |
|---|---|
| Ключи, дубли, единицы | `table.diff` с `before,after,key`, `table.check` с `source,key,duplicate_columns` или `expected,sums`, выборка → `query` |
| Страница таблицы | `table.page` с `ref,start,limit` |
| PDF и редакции | `document.read`, `document.diff`, `document.verify` |
| Ведомость и связи | `engineering.check`, `index.search`, `index.source`, `index.impact` |
| Итог и источник | `calc.total`, `calc.update`, `object.trace` |
| Повтор расчёта | `recipe.search`, `recipe.plan`, `recipe.resume` |
| Затраты | `profile` без кода |

## Данные и Code Mode

Code Mode → `Promise.allSettled`, проверь ветки, передай результат дальше. Повтор → `store`, `load`. В Native нет `tools`. [Пакетный выбор](references/workbench.md#передать-выбор-в-запуск) → `op:"kit"`.

Для показа Report, дословно `raw_view`, для обработки `output_format:"raw"`. Сверь `isError`, блоки, медиа, `structuredContent`, код выхода и stderr. JSON расчёта в `stdout.text`. Передай итог, ошибки и ссылку. Все ветки упали без карточки → один раз `title` и `show_error:true`.
- Для показа исходника укажи `result_language`, если известен. `edit` использует исходные номера строк.

- Сохраняй чат, язык, профиль, папку и `session_id` (`main`). Параллельно — разные имена. Субагенты изолированы. После 300 с простоя или сбоя проверь сеанс.
- Разовые данные → `inputs` (`nativeValues` в JS, `native_values` в Python, `$NativeValues` в PS). Обмен → `save_as` и `load_values`. В JS и Bun используй `nativeSend`, в Python `native_send`. Проверь `transfer.saved`. `values:"read"` с `load_versions` или `load_parts`, запись → `values:"put"`. [Типы](references/runtimes.md) и [параметры](references/parameters.md).
- Фон в Python, Bun, PowerShell → `yield_after_ms`. В Node REPL → `yield_time_ms` в Code Mode и `functions.wait`. При `running` жди тот же `job_id` с `wait_ms` 0–15000 до итога. Не подменяй работающий MATLAB другим языком. До 32 `job_ids`, `wait_for:"any"` или `"all"`. Дочитай по `job_id`, `stream`, `offset`. [Архив](references/outputs-and-packages.md).

[Примеры](references/workbench.md) · [Библиотеки](references/library.md) · [Страницы](references/pages.md) · [Виджет](references/presentation.md) · [Клиенты MCP](references/sdk.md) · [Руководство](references/guide.md)
