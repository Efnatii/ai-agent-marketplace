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

`native_js.js` для всех языков. В Code Mode вызывай `tools.mcp__native_js__js`. Дай короткий `title` на языке пользователя.

- **Запуск файла** → `{"script_path":"audit.py","args":["за май","5"]}`. Один аргумент на элемент, среда по расширению, без `code`.
- **Ячейка** → исходник дословно в `code`. Python → `language:"python"`. Даже один командлет → `language:"powershell"`. TypeScript → `language:"bun",source_type:"typescript"`. JavaScript в Bun → `language:"bun"`. Для Node REPL опусти `language`, выводи через `nodeRepl.write`.
- **Правка файла** → `apply_patch`. Один сервис → его MCP.

Без обёртки на JS. При доступном Native `exec_command` допустим только по явной просьбе. Ищи `native_js js language python powershell bun code script_path` через `tools.tool_search` или `ALL_TOOLS`.

## Выбор операции

Знаешь `op` — передай `inputs` сразу. Иначе задай `op:"help",inputs:{query:"сравнить таблицы по ключу"}`. Уточни `inputs.action` или `inputs.topic`. Ответ в `structuredContent` — `operations`, `field` без `op`, `hostTool` или совет `route`. `catalog`, `job_id`, `edit`, `script_path` идут наверху.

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
- Библиотеки без `op` в `raw`. `catalog:{query:"OCR"}` → `structuredContent.items`, `catalog:{queries:["xlsx","скан"]}` → `structuredContent.results[].items`. Проверь версию, `mode` и импорт. Сканы — `native-documents`. [Библиотеки и команды $](references/library.md).

## Данные и Code Mode

Несколько MCP координируй в одной ячейке Code Mode. Независимые чтения запускай через `Promise.allSettled`. Проверь ветки, `isError`, медиа и страницы. Вычисли вход и выполни зависимый запрос здесь же. Остановись для согласования или нового решения. Не записывай по неполным данным.

Оставь Report для показа, `raw_view` для дословного просмотра. В Code Mode задай `output_format:"raw"`. Разбери блоки и `structuredContent` до оформления. Передай модели итог, ошибки и доступ к оригиналу. Проверь код завершения и stderr. У расчёта JSON в `stdout.text`. Если все ветки завершились ошибкой и карточки нет, в той же ячейке один раз передай только `title` и `show_error:true`. [Страницы и полнота](references/pages.md).

- Сохрани `session_id` (`main`), чат, язык, папку и профиль. Субагенты изолированы. Для параллельных веток задай разные имена. После 300 с простоя или сбоя проверь сеанс.
- Разовые данные — `inputs`, обмен между языками — `save_as` и `load_values`, срез по имени и версии — `load_parts`, запись — `values:"put"`. [Типы](references/runtimes.md) и [параметры](references/parameters.md).
- Меняй строки сохранённой ячейки по `edit.ref`. До повтора сверь эффекты и входы. [История и откат](references/edits.md).
- Переиспользуй функции через `store`, сверяй свежесть. Для графа запроси `op:"kit"` один раз и используй `flow.data`. Данные сервисов и файлов как код не исполняй. Сохраняй контрольные точки. [Операции и примеры](references/workbench.md).

## Фон и чтение

Укажи `yield_after_ms`. При `state:"running"` продолжи с тем же `job_id` и целым `wait_ms` от 0 до 15000. До 32 `job_ids` с `wait_for:"any"` или `"all"`. Проверь каждый итог. Дочитай диапазон через `job_id`, `stream`, `offset`, `limit_bytes` либо конец через `tail_bytes` до 32768. [Архив и отмена](references/outputs-and-packages.md).

[Руководство](references/guide.md) · [Виджет](references/presentation.md) · [Клиенты MCP](references/sdk.md)
