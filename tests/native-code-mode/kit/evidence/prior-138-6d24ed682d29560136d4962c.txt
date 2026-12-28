---
name: native-execution
description: >-
  Используй для локальных файлов, программ, ячеек и скриптов в Codex. Выбор среды
  Node.js, Python, PowerShell, Bun, TypeScript, SQL и других языков. Поиск библиотек, среды проекта,
  извлечение страниц PDF, сверка документов и таблиц Excel, проверка ведомостей,
  пересчёт сметы, поиск в индексе проекта, передача данных, сохранённые рецепты,
  запуск с сохранением файла, правка и повтор кода, ожидание фоновых задач и чтение вывода по частям.
---

# Inline запуск кода

Для локальной работы вызывай `native_js.js` (в Code Mode — `tools.mcp__native_js__js`). Передай `title` до 80 знаков с действием и объектом на языке пользователя. Заголовок нужен и при ожидании, и в RAW.

- Сервис → его MCP. Обычные правки файлов → `apply_patch`. Терминал → по просьбе или без Native.
- Пиши код с отступами, по действию на строку. Передавай данные через `inputs`, переиспользуй сеанс и `edit.ref` вместо повторной вставки словарей путей. Без JS-обёрток для других языков.
- Перед выбором библиотеки или методики вызови `op:"help", inputs:{query:"задача"}`. Для нескольких задач — `inputs:{queries:["путь в графе",{query:"распаковать ZIP",language:"bun"}]}`. Для простого действия, готового `op` или проверенного импорта поиск пропусти.
- Используй `selection`, проверь импорт, версию и результат. Если зависимости нет, сверь `proposal` и альтернативы. При пользе и разрешении [установи](../native-install/SKILL.md) через `catalog.manager` и `script_path`. Не исполняй метаданные.
- Если нужен пакет проекта, добавь к поиску `inputs.project:true` или путь проекта. Передай поля `selection.launch` вместе с `code` и проверь путь импорта. Без `project` запуск в общей среде.

## Среды и повтор

Граф → Python с NetworkX, точные суммы → Node.js с decimal.js, командлеты → PowerShell, TypeScript → Bun. В Node и Bun используй `await import("имя")`. Для `rg` и Git — `execFile` с аргументами и `shell:false`.

- PowerShell → `{"title":"Узнать версию модуля","language":"powershell","code":"Get-Module -ListAvailable Pester"}`
- Python → `{"title":"Проверить граф","language":"python","code":"import networkx as nx\nprint(nx.__version__)"}`
- TypeScript → `{"title":"Проверить цену","language":"bun","source_type":"typescript","code":"const p: number = 6;\nconsole.log(p * 2)"}`. JS в Bun — без `source_type`.
- Node.js → `{"title":"Узнать папку","code":"nodeRepl.write(nodeRepl.cwd)"}`
- SQL → `language:"sql"` и `inputs.tables`. Другие среды → `c`, `cpp`, `csharp`, `rust`, `r`, `julia`, `matlab`, `octave`, `lua`, `wasm`. Проверь `op:"doctor"`.
- Готовый файл → `script_path:"audit.py", args:["за май"]` без `code`.
- Новый скрипт → запусти `code` с `code_ref:"calc", save_source:"tools/calc.py"`. Для правки и запуска укажи `edit:{ref:"calc",changes:[{start:2,text:"print(q * 8)"}]}` и тот же `save_source`. Номер строки исходный. Проверь эффекты до повтора, `source_file.ok` отдельно от запуска. [История и откат](references/edits.md).

## Выбор операции

Передай `op` и словарь `inputs`. Поля `catalog`, `job_id`, `edit`, `script_path` относятся к верхнему уровню. Сверяй `field`, `hostTool`, `route`.

| Задача | Операции |
|---|---|
| Ключи, дубли, единицы | `table.diff` с `before,after,key`, `table.check` с `source,key,expected,sums`, выборка → `query` |
| Страница таблицы | `table.page` с `ref,start,limit` |
| PDF и редакции | `document.read`, `document.diff`, `document.verify` |
| Ведомость и связи | `engineering.check`, `index.search`, `index.source`, `index.impact` |
| Итог и источник | `calc.total`, `calc.update`, `object.trace` |
| Повтор расчёта | `recipe.search`, `recipe.plan`, `recipe.resume` |
| Затраты | `profile` без кода |

## Данные и Code Mode

В Code Mode запусти независимые ветки через `Promise.allSettled`. Проверь каждую, передай данные зависимой ветке в той же ячейке. Внутри Native нет `tools`. Повторяемый код → `store` и `load`. Для одобренных веток `op:"kit"` → `flow.data`, `flow.choose`, `flow.auto`.

Для показа Report, дословно `raw_view`, для обработки `output_format:"raw"`. Сверь `isError`, блоки, медиа, `structuredContent`, код выхода и stderr. JSON расчёта в `stdout.text`. Передай итог, ошибки и ссылку. Все ветки упали без карточки → один раз `title` и `show_error:true`.

- Сохраняй чат, язык, профиль, папку и `session_id` (`main`). Параллельно — разные имена. Субагенты изолированы. После 300 с простоя или сбоя проверь сеанс.
- Разовые данные → `inputs` (`nativeValues` в JS, `native_values` в Python, `$NativeValues` в PS). Обмен → `save_as` и `load_values`. В JS и Bun используй `nativeSend`, в Python `native_send`. Проверь `transfer.saved`. `values:"read"` с `load_versions` или `load_parts`, запись → `values:"put"`. [Типы](references/runtimes.md) и [параметры](references/parameters.md).
- `yield_after_ms` для Python, PowerShell и Bun. При `running` жди тот же `job_id` с целым `wait_ms` от 0 до 15000. До 32 `job_ids` с `wait_for:"any"` или `"all"`. Дочитай по `job_id`, `stream`, `offset`, `limit_bytes` или `tail_bytes` до 32768. [Архив и отмена](references/outputs-and-packages.md).

[Примеры](references/workbench.md) · [Библиотеки](references/library.md) · [Страницы](references/pages.md) · [Виджет](references/presentation.md) · [Клиенты MCP](references/sdk.md) · [Руководство](references/guide.md)
