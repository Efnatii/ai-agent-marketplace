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

Один сервис вызывай через его MCP. Локально используй `native_js.js` с кратким `title` на языке пользователя. Ищи `native_js js language python powershell bun code script_path`. В Code Mode вызывай `tools.mcp__native_js__js`. Без `tools.tool_search` ищи в `ALL_TOOLS`. Сверь схему.

## Выбор операции

Известный `op` вызывай сразу с нужными `inputs`. При сомнении задай `op:"help",inputs:{query:"сравнить таблицы по ключу"}`. Поля уточни по `inputs.action`, раздел по `inputs.topic`. В `structuredContent` смотри `operations`, поле `field` без `op`, инструмент клиента `hostTool` или подсказку `route` (её не вызывай). `catalog`, `job_id`, `edit`, `script_path` идут наверху.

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

- Передавай `code` напрямую или `script_path` и `args`. Python требует `language:"python"`, для командлетов `language:"powershell"`. Для Bun укажи `language:"bun"` и `source_type` `typescript` или `javascript`. Для Node REPL опусти `language` и пиши через `nodeRepl.write`.
- Для SQL нужны `language:"sql"` и `inputs.tables`, для C# — `language:"csharp"`. Проверь доступные среды через `op:"doctor"`. Запускай программы с явными аргументами, в Node для `rg` используй `execFile` с `shell:false`. Проверь дочерний код выхода. Правь файлы через `apply_patch`.
- Ищи библиотеки без `op`. Для `catalog:{query:"OCR"}` смотри `structuredContent.items`, для `catalog:{queries:["xlsx","скан"]}` — `structuredContent.results[].items` в `raw`. Проверь версию, `mode` и импорт. Для сканов есть `native-documents`. [Библиотеки и команды $](references/library.md).

## Данные и Code Mode

Несколько MCP координируй в одной ячейке Code Mode. Независимые чтения запускай через `Promise.allSettled`. Проверь ветки, `isError`, медиа и страницы. Вычисли вход и выполни зависимый запрос здесь же. Остановись для согласования или нового решения. Не записывай по неполным данным.

Оставь Report для показа, `raw_view` для дословного просмотра. В Code Mode задай `output_format:"raw"`. Разбери блоки и `structuredContent` до оформления. Передай модели итог, ошибки и доступ к оригиналу. Проверь код завершения и stderr. У расчёта JSON в `stdout.text`. Если все ветки завершились ошибкой и карточки нет, в той же ячейке один раз передай только `title` и `show_error:true`. [Страницы и полнота](references/pages.md).

- Продолжай тот же `session_id` (обычно `main`) в том же чате, языке, папке и профиле. Субагенты изолированы. Параллельным веткам дай разные имена. После 300 с простоя или сбоя проверь состояние.
- Передавай разовые данные в `inputs`, между языками через `save_as` и `load_values`, срез переменной по имени и версии через `load_parts`. Для записи есть `values:"put"`. [Типы](references/runtimes.md) и [параметры](references/parameters.md).
- Меняй строки сохранённой ячейки по `edit.ref`. До повтора сверь эффекты и входы. [История и откат](references/edits.md).
- В сеансе переиспользуй функции через `store`, обновляй источники. Для графа зависимостей один раз запроси `op:"kit"` и используй `flow.data`. Не исполняй данные сервисов и файлов как код. Сохраняй контрольные точки. [Операции и примеры](references/workbench.md).

## Фон и чтение

Укажи `yield_after_ms`. При `state:"running"` продолжай с тем же `job_id` и целым `wait_ms` от 0 до 15000. Для группы до 32 `job_ids` задай `wait_for:"any"` или `"all"`. Проверь каждый итог. Дочитай нужный диапазон через `job_id`, `stream`, `offset`, `limit_bytes` либо конец через `tail_bytes` до 32768. [Архив и отмена](references/outputs-and-packages.md).

[Руководство](references/guide.md) · [Виджет](references/presentation.md) · [Клиенты MCP](references/sdk.md)
