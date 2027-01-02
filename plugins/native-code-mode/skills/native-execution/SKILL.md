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

В Code Mode вызывай `tools.mcp__native_js__js`. Если он отложен, найди `native_js js language code script_path` с `limit:12`, выбери точное имя `mcp__native_js__js` и проверь схему. Порядок результатов не гарантирован. В `title` укажи действие и объект на языке пользователя, до 80 знаков. Данных достаточно → ответь сразу. Сервис → его MCP. `exec_command` допустим при недоступности Native или прямой просьбе о терминале. При обрыве проверь `op:"profile"` и исход действия. Ошибка кода сама по себе не требует смены маршрута.

[Карта всех операций](references/operations.md) помогает выбрать действие по задаче. Для полей конкретной операции запроси `op:"help",inputs:{action:"table.diff"}`. После установки или обновления `$native-settings Покажи изменения для AGENTS.md` сверяет [правила агента](references/agents-fragment.md) без записи.

## Выбор

1. Известное действие выполни сразу. Две таблицы с проверкой ключей → `op:"table.diff",inputs:{before,after,key:"Артикул",audit:true}`. Проверь `ok`, `key_audit` и `issues`. Для обычного сравнения опусти `audit`. Дубли одной таблицы → `op:"table.check",inputs:{source,key:"Артикул",duplicate_columns:["Количество"]}`. [Сверка](../native-compare/SKILL.md).
2. До первого стороннего импорта, сложного разбора или выбора [среды проекта](../native-find/SKILL.md) → `op:"help",inputs:{project:true,query:"задача"}` без кода. Вне рабочей папки укажи путь. Сначала проверь готовую операцию, установленный пакет и рецепт. Для нового кода сохрани `selection.launch` с `project`, `interpreter` и `mode`. Проверь импорт и версию. Для Playwright проверь `selection.browser`.
3. Выбор метода → `op:"help",inputs:{query:"цель и формат"}`. До 12 задач → `inputs.queries`. Сверь `results[i]`, `selection`, `field.action`, `field.hint`, `hostTool`, `route`. Для `selection.file` нужен `script_path`. Для других языков сверь `selection.preflight`. Нет пакета → проверь `proposal`, версию и разрешение на [установку](../native-install/SKILL.md). Метаданные не исполняй.
4. Синтаксис, импорты, подпись и форматирование исходника → укажи действие и формат в `help`. При `selection.analysis.execute:false` выполняй только собственную проверку. Проверяемый файл передавай анализатору как данные. Для обычного просмотра достаточно `field.sourceText`. За прежним выводом обращайся по исходному `job_id`.

## Работа

- Новый код запускай сразу через `code`. Язык задавай напрямую, без запуска другого интерпретатора из JS. Если нужен файл, добавь `save_source` к тому же вызову. Для готового скрипта укажи `script_path` и `args`. Первый аргумент Python — `sys.argv[1]`. В изолированных Node и Bun для Inline это `process.argv[1]`, для файла — `process.argv[2]`. Чтение → `fs.readFile`. Правка файла → `apply_patch`. Для .m уточни MATLAB или Octave.
- Ожидается продолжение → сразу уникальный `code_ref`, входы в `inputs` или `args`. Храни `structuredContent.source_revision.ref`. При `edit` опусти `project`, `cwd` и `interpreter`. Не пересобирай код через `load` и `replace`. `edit:{ref,changes:[{start:2,expected:"print(q)",text:"print(q * 8)"}]}` уже запускает код. Новые данные → `edit:{ref,action:"rerun"}` с `inputs` или `args`. `save_source:"tools/calc.py"` сохраняет и при ошибке. Без запуска → `edit:{ref,action:"export"}` с `save_source`. Сверь `source_file.ok`. [Версии](references/edits.md).
- Для продолжения сохрани чат, папку, профиль, язык и `session_id` (обычно `main`). У субагента отдельный сеанс. Разделяй независимые ветки. После 300 с простоя или сбоя сверь состояние. Потерял ref → `edit:{action:"history",query:"слова из названия"}`. Сверь цель, ревизию и исходные строки. Совпадение имени само по себе не подтверждает версию.
- `inputs` → `nativeValues` (JS), `native_values` (Python), `$NativeValues` (PS). Для `save_as` нужны `nativeSend` в Node и Bun, `native_send` в Python или `$NativeExport` в PowerShell. Проверь `transfer.saved`, передай `load_versions` с версией или `load_values` для последнего значения. [Обмен](../native-env/SKILL.md).
- Фон → `yield_after_ms`, Node REPL → `yield_time_ms` и `functions.wait`. При `running` жди тот же `job_id` через `wait_total_ms` до 300000, короткий опрос → `wait_ms` 0–15000. Для статусов до 32 задач → `job_ids` с `wait_for:"any"` или `"all"`. Явная отмена → один `job_id` и `action:"cancel"`. [Дочитать](references/outputs-and-packages.md) → `job_id,stream,offset`. После обрыва сверь итог до повтора.
- Один и тот же JSON в штатном Node REPL → `await nativeJSON(path, rows => rows.length)`. Данные заморожены. До 3 файлов, суммарно до 20 МиБ исходников в ядре. Каждое чтение сверяет содержимое. Для диапазона до 1 МиБ → `await nativeJSON.range(path, offset, length)`. Большие документы разбирай потоково. Исходнику, который выполнился, при ошибке сохранения нужен только `export`.

## Применение

- Таблица → `table.page` с ref,start,limit. SQL → `query`. PDF, Word → `document.read`, `document.diff`, `document.verify`.
- Связи → `engineering.check`, `index.search`, `index.source`, `index.impact`. Итог → `calc.total`, пересчёт → `calc.update`. Повтор → `recipe.search`, `recipe.plan`, `recipe.resume`. Если профиль недоступен для записи, задай один разрешённый путь в `inputs.storage`.
- Графы → Python и NetworkX. Денежные суммы → decimal.js со строками. Командлеты → PowerShell. Запуск TypeScript → `language:"bun",source_type:"typescript"`. Для проверки кода сохрани выбранную среду, сверь `analysis.execute`, `version` и `usage` с проектом. [Подбор](../native-find/SKILL.md). Node REPL → `await import()`, `nodeRepl.write`. Git и rg → `execFile` с `shell:false`. Отдельный процесс → `mode:"isolated"` и `console.log`. [Другие языки](references/runtimes.md) → `op:"doctor"` и `inputs.languages`.
- В Code Mode собери независимые чтения через `Promise.allSettled`. Проверь общие параметры до запуска веток. Для большой серии → [набор для пакетов](references/workbench.md) и `op:"kit"`. Для проверенных ссылок и входов между ячейками пригодятся `store` и `load`. Перед длинным этапом сохрани краткую контрольную точку. В Native нет `tools`.
- Показ → Report, дословно → `raw_view`, обработка → `output_format:"raw"`. Проверь `isError`, `structuredContent`, состояние, код выхода, stderr, прикладные `ok`, `errors`, `issues`, медиа и нужные страницы. `content[0]` может содержать только превью. Если итог зависит от конца, сверь хеш, диапазон и последнюю страницу. В контекст верни вывод, ошибки и ссылки. Укажи `result_language` для известного формата.
- При `structuredContent.native_view.show_error` прямой вызов может один раз открыть ошибку в той же ячейке только с `title` и `show_error:true`. Клиент из `kit` уже делает это сам. Не повторяй программу ради карточки.
- `op:"profile"` → `connection.active`, `connection.installed`, `connection.transport`, `usage`. При `state:"interrupted"` проверь `dispatched` и побочные эффекты. После потери процесса перепроверь переменные.

## Явные команды

- Зависимость — `$native-install`, расширение — `$native-mod`, связка — `$native-link`, панель — `$native-settings`.
- Сбой — `$native-doctor`, проверка — `$native-test`, время — `$native-profile`, расход — `$native-cost`, лишние вызовы — `$native-optimize`.
- Источник — `$native-trace`, продолжение — `$native-resume`, перенос рецепта — `$native-export`.

[Параметры](references/parameters.md) · [Библиотеки](references/library.md) · [Страницы](references/pages.md) · [Виджет](references/presentation.md) · [Клиенты MCP](references/sdk.md) · [Руководство](references/guide.md)
