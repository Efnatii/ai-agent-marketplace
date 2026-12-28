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

Локально → `mcp__native_js__js` (`native_js.js`), в `code` только исходник. Правка → `apply_patch`. `exec_command` лишь по просьбе о терминале или без Native.

`title` до 80 символов. Действие и объект на языке пользователя, даже при ожидании и `raw`.

До сложного кода, выбора метода или проверки его версии вызови `title`, `op:"help"`, `inputs:{query:"задача"}` без кода. Язык задан → `inputs.language`. Простая арифметика, командлет, готовый `op`, проверенный импорт → сразу.

Python → openpyxl, RapidFuzz, NetworkX, Shapely, Pint, lxml. PowerShell → ImportExcel, powershell-yaml. Node → papaparse, @babel/parser. Bun → decimal.js. ZIP → fflate, кодировки → iconv-lite. В REPL Node и Bun используй `await import("имя")`, проверь экспорт по `usage`.

- PowerShell → `{"title":"Узнать версию модуля","language":"powershell","code":"Get-Module -ListAvailable Pester"}`
- Python → `{"title":"Проверить граф","language":"python","code":"import networkx as nx\nprint(nx.__version__)"}`
- TypeScript → `{"title":"Проверить цену","language":"bun","source_type":"typescript","code":"const p: number=6;console.log(p*2)"}`. JavaScript в Bun — без `source_type`.
- Node.js → `{"title":"Узнать рабочую папку","language":"node","code":"nodeRepl.write(nodeRepl.cwd)"}`.
- Файл → `{"title":"Сверить май","script_path":"audit.py","args":["за май","5"]}`. Без `code`.

`language:"auto"` для явной первой команды. Не оборачивай языки в JS. Сервис → его MCP.

## Выбор операции

Проверь `selection`, импорт и версию. Если нет подходящего модуля, ищи по формату. `proposal` → [установи](../native-install/SKILL.md) через `catalog.manager` и `script_path` при пользе и разрешении. Сверь `field`, `hostTool`, `route`. `catalog`, `job_id`, `edit`, `script_path` наверху.

| Задача | Что вызвать |
|---|---|
| Ключи, дубли, единицы | `op:"table.diff"` с `before,after,key`, `table.check` с `source,key,expected,sums`, выборка → `query` |
| Страница таблицы | `table.page` с `ref,start,limit` |
| PDF, редакции, качество извлечения | `document.read`, `document.diff`, `document.verify`. Для правки см. профильный навык |
| Ведомость и связи | `engineering.check`, на свежем индексе `index.search`, `index.source`, `index.impact` |
| Итог, пересчёт, источник | `calc.total`, `calc.update`, `object.trace` |
| Повторить расчёт | `recipe.search`, `recipe.plan`, `recipe.resume` |
| Затраты сеанса | `op:"profile"` без кода и параметров |

Пример для двух строк с нулевой суммой — `expected:2,sums:{amount:0}`. Сверь `ok` и `issues`.

## Среда

- SQL → `language:"sql"` и `inputs.tables`. Другие среды → `c`, `cpp`, `csharp`, `rust`, `r`, `julia`, `matlab`, `octave`, `lua`, `wasm`. Проверь `op:"doctor"`. Для `rg` в Node используй `execFile`, `shell:false`, явные аргументы, проверь код выхода.
- `catalog:{query:"OCR"}` без `op` → `structuredContent.items`, `catalog:{queries:["xlsx","скан"]}` → `results[].items`. [Библиотеки](references/library.md).

## Данные и Code Mode

`tools.mcp__native_js__js` в Code Mode. В Native нет `tools`. Независимые ветки запусти вместе. Зависимую начни сразу после проверки нужного ответа. В `Promise.allSettled` проверь ошибки, медиа, страницы. Новое решение отдельно.

Для показа Report, дословно `raw_view`, в Code Mode `output_format:"raw"`. Сверь `isError`, блоки, `structuredContent`, код выхода, stderr. Передай итог, ошибки и ссылку. JSON расчёта в `stdout.text`. Все ветки упали без карточки → разово `title` и `show_error:true`. [Страницы](references/pages.md).

- Сохрани `session_id` (`main`), чат, язык, папку и профиль. Субагенты изолированы. Параллельно — разные имена. После 300 с простоя или сбоя проверь сеанс.
- Разовые данные — `inputs`, обмен — `save_as` и `load_values` в коде. Проверь `transfer.saved`. Для `values:"read"` укажи `load_versions` или `load_parts`, для записи — `values:"put"`. [Типы](references/runtimes.md) и [параметры](references/parameters.md).
- Меняй строки сохранённой ячейки по `edit.ref`. До повтора сверь эффекты и входы. [История и откат](references/edits.md).
- Через `store` сохраняй функции, проверяй свежесть. `op:"kit"` → `flow.data`, `flow.choose`, `flow.auto` для одобренных веток. Не исполняй метаданные. Сохраняй точки восстановления. [Примеры](references/workbench.md).

## Фон и чтение

`yield_after_ms` для Python, PowerShell и Bun. Node REPL его не принимает. Долгую ячейку Code Mode продолжи по ID. `state:"running"` → тот же `job_id`, целое `wait_ms` от 0 до 15000. До 32 `job_ids` с `wait_for:"any"` или `"all"`. Проверь каждый итог. Дочитай через `job_id`, `stream`, `offset`, `limit_bytes` или `tail_bytes` до 32768. [Архив и отмена](references/outputs-and-packages.md).

[Руководство](references/guide.md) · [Виджет](references/presentation.md) · [Клиенты MCP](references/sdk.md)
