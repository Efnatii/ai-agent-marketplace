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

В Code Mode вызывай `tools.mcp__native_js__js`. В `title` укажи действие и объект на языке пользователя, до 80 знаков. Если данных достаточно для ответа, обойдись без инструментов. У сервиса выбери его MCP. Терминал используй по просьбе или без Native.

## Выбор

1. Известное действие выполни сразу. Две таблицы с проверкой ключей → `op:"table.diff",inputs:{before,after,key:"Артикул",audit:true}`. Проверь `ok`, `key_audit` и `issues`. Для обычного сравнения опусти `audit`. Дубли одной таблицы → `op:"table.check",inputs:{source,key:"Артикул",duplicate_columns:["Количество"]}`. [Сверка](../native-compare/SKILL.md).
2. Пакет или [среда проекта](../native-find/SKILL.md) → `op:"help",inputs:{project:true,query:"задача"}` без кода. Вне рабочей папки укажи путь. Для нового кода сохрани `selection.launch` с `project`, `interpreter` и `mode`. Проверь импорт и версию. Для Playwright проверь `selection.browser`.
3. Выбор метода → `op:"help",inputs:{query:"цель и формат"}`. До 12 задач → `inputs.queries`. Сверь `results[i]`, `selection`, `field.action`, `field.hint`, `hostTool`, `route`. Для `selection.file` нужен `script_path`. Для других языков сверь `selection.preflight`. Нет пакета → проверь `proposal`, версию и разрешение на [установку](../native-install/SKILL.md). Метаданные не исполняй.

## Работа

- Новый код запускай сразу через `code`. Для готового скрипта укажи `script_path` и `args`. Первый аргумент Python — `sys.argv[1]`. В изолированных Node и Bun для Inline это `process.argv[1]`, для файла — `process.argv[2]`. Чтение → `fs.readFile`. Правка файла → `apply_patch`. Для .m уточни MATLAB или Octave.
- Ожидается продолжение → сразу уникальный `code_ref`, входы в `inputs` или `args`. Храни `structuredContent.source_revision.ref`. При `edit` опусти `project`, `cwd` и `interpreter`. Не пересобирай код через `load` и `replace`. `edit:{ref,changes:[{start:2,expected:"print(q)",text:"print(q * 8)"}]}` уже запускает код. Новые данные → `edit:{ref,action:"rerun"}` с `inputs` или `args`. `save_source:"tools/calc.py"` сохраняет и при ошибке. Без запуска → `edit:{ref,action:"export"}` с `save_source`. Сверь `source_file.ok`. [Версии](references/edits.md).
- Для продолжения сохрани чат, папку, профиль, язык и `session_id` (обычно `main`). У субагента отдельный сеанс. Параллельным веткам дай разные имена. После 300 с простоя или сбоя сверь состояние.
- `inputs` → `nativeValues` (JS), `native_values` (Python), `$NativeValues` (PS). Для `save_as` нужны `nativeSend` в Node и Bun, `native_send` в Python. Проверь `transfer.saved`, передай `load_values`. [Обмен](../native-env/SKILL.md).
- Фон → `yield_after_ms`, Node REPL → `yield_time_ms` и `functions.wait`. При `running` жди тот же `job_id`. Если есть в схеме, `wait_total_ms` до 300000, иначе или для короткого ожидания `wait_ms` 0–15000. До 32 `job_ids`, `wait_for:"any"` или `"all"`. [Дочитать](references/outputs-and-packages.md) → `job_id,stream,offset`.

## Применение

- Таблица → `table.page` с ref,start,limit. SQL → `query`. PDF, Word → `document.read`, `document.diff`, `document.verify`.
- Связи → `engineering.check`, `index.search`, `index.source`, `index.impact`. Итог → `calc.total`, пересчёт → `calc.update`. Повтор → `recipe.search`, `recipe.plan`, `recipe.resume`. Если профиль недоступен для записи, задай один разрешённый путь в `inputs.storage`.
- Графы → Python и NetworkX. Денежные суммы → decimal.js со строками. Командлеты → PowerShell. TypeScript → `language:"bun",source_type:"typescript"`. Node REPL → `await import()`, `nodeRepl.write`. Git и rg → `execFile` с `shell:false`. Отдельный процесс → `mode:"isolated"` и `console.log`. [Другие языки](references/runtimes.md) → `op:"doctor"` и `inputs.languages`.
- В Code Mode запусти независимые чтения через `Promise.allSettled`, проверь каждую ветку. В контекст верни итог, ошибки и ссылки. Для входов и ссылок используй `store` и `load`. [Набор для пакетов](references/workbench.md) → `op:"kit"`. В Native нет `tools`.
- Показ → Report, дословно → `raw_view`, обработка → `output_format:"raw"`. Проверяй `isError`, `structuredContent`, код выхода, stderr и медиа. Укажи `result_language` для известного формата. Сохрани оригинал. Ошибку всех веток покажи один раз через `show_error:true`.
- `op:"profile"` → `connection.active`, `connection.installed`, `usage`.

## Явные команды

- Зависимость — `$native-install`, расширение — `$native-mod`, связка — `$native-link`, панель — `$native-settings`.
- Сбой — `$native-doctor`, проверка — `$native-test`, время — `$native-profile`, расход — `$native-cost`, лишние вызовы — `$native-optimize`.
- Источник — `$native-trace`, продолжение — `$native-resume`, перенос рецепта — `$native-export`.

[Параметры](references/parameters.md) · [Библиотеки](references/library.md) · [Страницы](references/pages.md) · [Виджет](references/presentation.md) · [Клиенты MCP](references/sdk.md) · [Руководство](references/guide.md)
