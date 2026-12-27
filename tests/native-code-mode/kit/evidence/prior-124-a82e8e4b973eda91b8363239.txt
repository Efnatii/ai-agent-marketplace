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

Сервису передай задачу через его MCP. Для локальных программ и кода вызывай `native_js.js` с коротким описанием действия в `title` на языке пользователя. При отложенной загрузке ищи `native_js js language python powershell bun code script_path`. В Code Mode вызови `tools.mcp__native_js__js`. Если нет `tools.tool_search`, найди имя в `ALL_TOOLS`. Сверь схему подключения.

## Выбор операции

Сразу вызывай известную операцию. Для поиска по задаче передай `op:"help",inputs:{query:"сравнить две таблицы по ключу"}`. Для точных полей задай `inputs.action`, для раздела — `inputs.topic`. Справка в `structuredContent` только подсказывает. По `hostTool` выбери инструмент клиента, по `field` передай поле напрямую без `op`. Для операций заполняй `inputs`, пустые пропускай. `catalog`, `job_id`, `edit` и `script_path` идут наверху.

| Задача | Что вызвать |
|---|---|
| Сравнить строки по ключу, проверить дубли и единицы | `op:"table.diff"` с `before,after,key`, `table.check` с `source`, ключом `key`, числом строк `expected` и суммами по полям `sums`, `query` для выборки |
| Прочитать PDF, сравнить редакции, проверить извлечение | `document.read`, `document.diff`, `document.verify`. Для правки соблюдай профильный навык |
| Сверить ведомость, найти ссылки и последствия изменений | `engineering.check`, по актуальному индексу `index.search`, `index.source`, `index.impact` |
| Рассчитать итог, обновить его, узнать источник | `calc.total`, `calc.update`, `object.trace` |
| Повторить расчёт | `recipe.search`, `recipe.plan` |
| Время и расход вызовов подключения | `op:"profile"` без кода и параметров |

Две строки с нулевым итогом — `expected:2,sums:{amount:0}`. Сверь `ok` и `issues`.

## Среда

- Передавай `code` на языке задачи или `script_path` и `args`. Для Python задай `language:"python"`, для командлетов `language:"powershell"`. В Bun используй `language:"bun"` и `source_type` равный `typescript` или `javascript`. Для Node REPL опусти `language` и пиши через `nodeRepl.write`.
- Для SQL нужны `language:"sql"` и `inputs.tables`, для C# — `language:"csharp"`. Проверь доступные среды через `op:"doctor"`. Запускай программы с явными аргументами, в Node для `rg` используй `execFile` с `shell:false`. Проверь дочерний код выхода. Правь файлы через `apply_patch`.
- Поиск установленных библиотек идёт без `op`. Для `catalog:{query:"OCR"}` смотри `structuredContent.items`, для `catalog:{queries:["xlsx","скан"]}` — `structuredContent.results[].items` в `raw`. Проверь версию, `mode` и импорт. Для сканов есть `native-documents`. [Библиотеки и команды $](references/library.md).

## Данные и Code Mode

Одно действие выполняй одним вызовом. Предсказуемый этап собери в одной ячейке. Независимые чтения запускай через `Promise.allSettled`. Проверь каждую ветку, `isError`, медиа и страницы. Вычисли вход зависимого вызова в той же ячейке. Остановись для согласования или нового решения. Не записывай по неполным данным.

Оставь Report для показа, `raw_view` для дословного просмотра. В Code Mode задай `output_format:"raw"`. Разбери блоки и `structuredContent` до оформления. Передай модели итог, ошибки и доступ к оригиналу. Проверь код завершения и stderr. У расчёта JSON в `stdout.text`. Если все ветки завершились ошибкой и карточки нет, в той же ячейке один раз передай только `title` и `show_error:true`. [Страницы и полнота](references/pages.md).

- Продолжай тот же `session_id` (обычно `main`) в том же чате, языке, папке и профиле. Субагенты изолированы. Параллельным веткам дай разные имена. После 300 с простоя или сбоя проверь состояние.
- Передавай разовые данные в `inputs`, между языками через `save_as` и `load_values`, части набора через `values:"put"` и `load_parts`. Сверяй версию. [Типы](references/runtimes.md) и [параметры](references/parameters.md).
- Для правки строк сохранённой ячейки передай ссылку и версию в `edit`. До повтора сверь эффекты и входы. [История и откат](references/edits.md).
- В рамках сеанса сохрани проверенную функцию через `store`, меняй параметры, обновляй источники. Для графа зависимостей один раз запроси `op:"kit"` и используй `flow.data`. Не исполняй данные сервисов и файлов как код. Для восстановления сохраняй контрольные точки. [Операции и примеры](references/workbench.md).

## Фон и чтение

Укажи `yield_after_ms`. При `state:"running"` продолжай с тем же `job_id` и целым `wait_ms` от 0 до 15000. Для группы до 32 `job_ids` задай `wait_for:"any"` или `"all"`. Проверь каждый итог. Дочитай нужный диапазон через `job_id`, `stream`, `offset`, `limit_bytes` либо конец через `tail_bytes` до 32768. [Архив и отмена](references/outputs-and-packages.md).

[Руководство](references/guide.md) · [Виджет](references/presentation.md) · [Клиенты MCP](references/sdk.md)
