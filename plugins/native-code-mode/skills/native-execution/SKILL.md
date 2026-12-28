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

Вызывай `native_js.js`, в Code Mode — `tools.mcp__native_js__js`. В `title` укажи действие и объект на языке пользователя до 80 знаков, включая ожидание и RAW.

- Сервис → его MCP. Обычные правки файлов → `apply_patch`. Терминал → по просьбе или без Native.
- Пиши по действию на строку с отступами. Передавай данные в `inputs`. Повторно используй сеанс и `edit.ref`. Выбирай язык напрямую.
- Перед подбором инструмента или методики вызови `op:"help", inputs:{query:"задача"}` или `inputs:{queries:["путь в графе",{query:"распаковать ZIP",language:"bun"}]}`. Пропусти поиск для простого действия, готового `op` и проверенного импорта.
- Проверь `selection`, импорт, версию и результат. Если пакета нет, сравни `proposal` с альтернативами. С разрешения [установи](../native-install/SKILL.md) через `catalog.manager` и `script_path`. Метаданные не исполняй.
- Пример запроса без имени библиотеки — «Проверить диапазон версий пакета ^2.3.0 в TypeScript».
- Пакет проекта → `inputs.project:true` или путь. Передай `selection.launch` с `code`, проверь путь импорта. По умолчанию среда общая.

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

Code Mode → `Promise.allSettled` для независимых веток. Проверь каждую, передай результат следующей в той же ячейке. Повтор → `store`, `load`. В Native нет `tools`. Для одобренных веток `op:"kit"` → `flow.data`, `flow.choose`, `flow.auto`.

Для показа Report, дословно `raw_view`, для обработки `output_format:"raw"`. Сверь `isError`, блоки, медиа, `structuredContent`, код выхода и stderr. JSON расчёта в `stdout.text`. Передай итог, ошибки и ссылку. Все ветки упали без карточки → один раз `title` и `show_error:true`.
- Для показа исходника укажи `result_language`, если известен. `edit` использует исходные номера строк.

- Сохраняй чат, язык, профиль, папку и `session_id` (`main`). Параллельно — разные имена. Субагенты изолированы. После 300 с простоя или сбоя проверь сеанс.
- Разовые данные → `inputs` (`nativeValues` в JS, `native_values` в Python, `$NativeValues` в PS). Обмен → `save_as` и `load_values`. В JS и Bun используй `nativeSend`, в Python `native_send`. Проверь `transfer.saved`. `values:"read"` с `load_versions` или `load_parts`, запись → `values:"put"`. [Типы](references/runtimes.md) и [параметры](references/parameters.md).
- `yield_after_ms` для Python, PowerShell и Bun. При `running` жди тот же `job_id` с целым `wait_ms` от 0 до 15000. До 32 `job_ids` с `wait_for:"any"` или `"all"`. Дочитай по `job_id`, `stream`, `offset`, `limit_bytes` или `tail_bytes` до 32768. [Архив и отмена](references/outputs-and-packages.md).

[Примеры](references/workbench.md) · [Библиотеки](references/library.md) · [Страницы](references/pages.md) · [Виджет](references/presentation.md) · [Клиенты MCP](references/sdk.md) · [Руководство](references/guide.md)
