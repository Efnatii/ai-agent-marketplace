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

В Code Mode вызывай `tools.mcp__native_js__js` (`native_js.js`). Каждый `title` кратко описывает действие и объект на языке пользователя, до 80 знаков. У сервиса используй его MCP, при правке файла — `apply_patch`. Терминал — по просьбе или без Native.

## Сначала выбери способ

1. Две таблицы с проверкой ключей обеих → `op:"table.diff",inputs:{before,after,key:"Артикул",audit:true}`. Проверь `ok`, `key_audit` и `issues`. Одна таблица → `op:"table.check",inputs:{source,key:"Артикул",duplicate_columns:["Количество"]}`. [Сверка строк](../native-compare/SKILL.md).
2. Для поиска пакета или [среды проекта](../native-find/SKILL.md) начни с `op:"help",inputs:{project:true,query:"задача"}` без кода. Вне рабочей папки укажи абсолютный путь вместо true. Для проверки импорта и версии передай `selection.launch` с собственным кодом, включая найденный `interpreter`. Python запускай напрямую, без обёртки JS.
3. Для выбора метода и первого импорта вне проекта используй `op:"help",inputs:{query:"задача и формат"}`. До 12 вопросов → `inputs.queries`, проверь каждый `results[i]`. Проверь `selection`, `field`, `hostTool` и `route`. Укажи `script_path` при `selection.file`. Для дополнительных языков проверь `selection.preflight`. Нет пакета → проверь `proposal`, версию и разрешение на [установку](../native-install/SKILL.md) через `catalog.manager`. Метаданные не исполняй.

## Выполнение и обмен

- Готовый файл → `script_path:"audit.py",args:["за май"]` без обёртки JS. Для `.m` укажи MATLAB или Octave. Разовый код передай в `code`, используй отступы и переносы строк.
- Выполнить и сохранить → `code_ref:"calc",save_source:"tools/calc.py"`. Исправить и запустить → `edit:{ref:"calc",changes:[{start:2,text:"print(q * 8)"}]}` и тот же путь. Проверь `source_file.ok`. Для новых входов → `edit:{ref,action:"rerun"}`. При ошибке проверь эффекты и `structuredContent.source_revision.ref`. [Версии](references/edits.md).
- Сохраняй чат, папку, профиль, язык и `session_id`. По умолчанию сеанс `main`. Параллельные ветки разделяй именами. Субагенты изолированы. После 300 с простоя или сбоя проверь состояние.
- `inputs` → `nativeValues` в JS, `native_values` в Python, `$NativeValues` в PS. Для `save_as` отправь значение через `nativeSend` в Node и Bun, `native_send` в Python. Проверь `transfer.saved`, передай `load_values`. [Обмен и версии](../native-env/SKILL.md).
- Фон → `yield_after_ms`, для Node REPL → `yield_time_ms` и `functions.wait`. При `running` жди тот же `job_id`. Для долгой работы используй `wait_total_ms` до 300000, если поле есть в схеме. Для короткого ожидания и старого подключения — `wait_ms` 0–15000. До 32 `job_ids` с `wait_for:"any"` или `"all"`. [Дочитывание](references/outputs-and-packages.md) → `job_id,stream,offset`.

## Среды и операции

| Задача | Что применить |
| --- | --- |
| Страница таблицы, SQL | `table.page` с `ref,start,limit`, `query` или `language:"sql"` с `inputs.tables` |
| PDF, правки, проверка | `document.read`, `document.diff`, `document.verify` |
| Ведомости, поиск и связи | `engineering.check`, `index.search`, `index.source`, `index.impact` |
| Суммы, пересчёт, первоисточник | `calc.total`, `calc.update`, `object.trace` |
| Повтор расчёта | `recipe.search`, `recipe.plan`, `recipe.resume` |
| Версия и использование | `op:"profile"` без кода → `connection.active`, `connection.installed`, `usage` |

- Графы → `language:"python"` с NetworkX. Точные суммы → decimal.js со строковыми входами. Командлеты и PSScriptAnalyzer → `language:"powershell"`. TypeScript → `language:"bun",source_type:"typescript"`.
- В Node REPL (`language:"node"`) используй `await import()` и `nodeRepl.write`. Для Git и rg — `execFile` с аргументами и `shell:false`. Для отдельного процесса — `mode:"isolated"` и `console.log`.
- C, C++, C#, Rust, R, Julia, MATLAB, Octave, Lua и WAT → `op:"doctor"`, `inputs.languages`. [Среды и примеры](references/runtimes.md).

В Code Mode группируй независимые действия через `Promise.allSettled`, проверяй ветки до зависимого шага. Повтор → `store`, `load` или [набор для пакетов](references/workbench.md) через `op:"kit"`. В Native нет `tools`.

Для показа — Report, дословно — `raw_view`, для обработки — `output_format:"raw"`. Сверяй `isError`, `structuredContent`, код выхода, stderr и медиа. Для известного формата укажи `result_language`. Передай итог и ссылку на оригинал. Если все ветки упали, покажи ошибку один раз через `js` с `title` и `show_error:true`.

[Параметры](references/parameters.md) · [Библиотеки](references/library.md) · [Страницы](references/pages.md) · [Виджет](references/presentation.md) · [Клиенты MCP](references/sdk.md) · [Руководство](references/guide.md)
