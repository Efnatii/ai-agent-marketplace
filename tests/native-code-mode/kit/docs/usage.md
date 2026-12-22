# Рабочие сценарии

**Начните с результата, который предстоит получить.** Для файла проекта подойдёт штатная правка. Для модели КОМПАС используйте её MCP. Для вычислений или локального запуска есть Native. Если несколько ответов можно обработать по известному правилу, одну ячейку Code Mode удобно сделать владельцем всего этапа.

## От задания до инструмента

| Задание | Что выбрать | Что проверить |
|---|---|---|
| Найти места вызова метода в проекте | Node.js и `execFile` с `rg` | Рабочая папка, аргументы, код 0 или 1 для отсутствия совпадений |
| Обработать таблицу библиотекой проекта | Python с `interpreter` | Путь интерпретатора и версия библиотеки |
| Получить сведения о файле или процессе Windows | PowerShell | Достоверные поля объекта, при внешнем запуске ещё и `$LASTEXITCODE` |
| Посчитать показатели в TypeScript | Bun, `source_type: "typescript"` | Сохранение импортов внутри выбранного сеанса |
| Дочитать журнал через несколько секунд | Тот же `job_id`, затем `stream` и `offset` | Завершение, количество байтов и хеш потока |
| Вызвать другой MCP по ключу из результата | JavaScript в Code Mode | Ошибки каждой ветви, наличие ключа, единственность записи и актуальность источника |
| Перенести ручную правку в репозиторий | Штатный редактор или `apply_patch` | Дифф и целевые тесты |

В Codex имя MCP — `native_js`. У инструмента `js` публичный заголовок **Native**. Внутри Code Mode метод доступен как `tools.mcp__native_js__js`. Если у клиента отложенный поиск, выполните `tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1})` и проверьте имя и аргументы. В другом клиенте обратитесь к серверу `native_js` и инструменту `js` обычным вызовом `tools/call`.

## Четыре языка

Вызовы ниже показаны для ячейки Code Mode. Исходная программа передаётся в своей среде. Вызов встроенного Node REPL опускает поле `language`. Для других языков передайте исходный код в `code` или имя уже существующего скрипта в `script_path`.

```javascript
const run = tools.mcp__native_js__js;
const calls = [
  { title: "Сложить показания", code: "nodeRepl.write(String(19 + 23))" },
  { title: "Вычислить стоимость", language: "python", code: "from decimal import Decimal\nprint(Decimal('10.5') * 4)" },
  { title: "Сверить версию PowerShell", language: "powershell", code: "$PSVersionTable.PSVersion.ToString()" },
  { title: "Сверить итог в TypeScript", language: "bun", source_type: "typescript", code: "const total: number = 6 * 7; console.log(String(total))" }
];
const outcomes = await Promise.allSettled(calls.map(x => run(x)));
for (const [i, row] of outcomes.entries()) {
  if (row.status === "rejected") {
    text(calls[i].title + " — " + String(row.reason));
    continue;
  }
  const r = row.value;
  const summary = r.content.filter(b => b.type === "text").map(b => b.text).join("\n");
  text((r.isError ? "Ошибка · " : "") + calls[i].title + "\n" + summary);
}
```

Это пример коротких текстовых ответов в Report. При работе с бинарным вложением читайте блок соответствующего типа. Для программной обработки переходите к `raw` до вычисления ответа. В общем случае не нужно перепечатывать отчёт целиком. В [сценарии шести страниц](../tests/visual_cases.py) ячейка восстанавливает поток, а в ответ попадают счётчики, последняя запись и хеш.

## Как положить данные в нужную область

| Что сохраняется | Где | Когда исчезает |
|---|---|---|
| Локальная переменная ячейки Code Mode | Внутри одной ячейки | После её завершения |
| JSON-совместимые значения `store/load` | В том же сеансе Code Mode, если клиент предоставляет этот API | При смене сеанса. Перед повторным использованием проверьте значение. |
| Переменные и функции Native | В процессе соответствующего языка, чата и выбранного окружения | Сброс, завершение процесса, смена параметров среды, перезапуск или предельное время простоя |
| Печатный ответ, медиа, журнал | У клиента, в сохранённом результате или ограниченном архиве | Зависит от квот, срока хранения и привязки к профилю |
| Скрипт, модуль, данные проекта | В зарегистрированном источнике проекта | Согласно правилам хранения проекта |

Python, PowerShell и Bun с кодом без `cwd` и `interpreter` по умолчанию сохраняют состояние. Если указан хотя бы один из этих параметров, на **каждом** вызове передавайте `mode: "session"` для продолжения. Одинаковое имя переменной у двух разных чатов не передаёт её значение. В Bun JavaScript и TypeScript пользуются одним заданным сеансом. Одноимённая переменная в Node живёт отдельно. Файлы `script_path` всегда запускаются отдельно. Внешнему клиенту положено отдельное соединение на чат.

Две ячейки на одном языке можно разделить передачей данных через Code Mode. Исполните сначала одну, затем вторую.

```javascript
const r = await tools.mcp__native_js__js({
  title: "Сохранить расчёт стоимости", language: "python", mode: "session",
  code: "def cost(n):\n    return n * 7\nprint(cost(6))", output_format: "raw",
  yield_after_ms: 15000
});
const d = r.structuredContent;
if (r.isError || d?.state !== "completed" || d.exit_code !== 0)
  throw Error("Проверьте статус сохранённого запуска " + (d?.job_id ?? ""));
const quantity = Number(d.stdout.text.trim());
if (!Number.isSafeInteger(quantity) || quantity !== 42) throw Error("Неверная сумма");
store("order", {quantity});
text("Стоимость по ведомости — " + quantity);
```

```javascript
const order = load("order");
if (!Number.isSafeInteger(order?.quantity)) throw Error("Требуется исходная ведомость");
const r = await tools.mcp__native_js__js({
  title: "Сверить итог ведомости", language: "bun", source_type: "typescript",
  code: "const n: number = Number(process.argv[1]); console.log(String(n));",
  args: [String(order.quantity)], output_format: "raw", yield_after_ms: 15000
});
if (r.isError || r.structuredContent?.state !== "completed" ||
    r.structuredContent.exit_code !== 0) throw Error("Проверьте состояние запуска");
text("Подтверждённая сумма — " + r.structuredContent.stdout.text.trim());
```

Для повторного расчёта в том же Python достаточно `print(cost(7))`. В долговременном процессе храните исходник в модуле проекта. Для повторяемых операций с несколькими инструментами используйте проверяемую функцию с параметрами, фиксируйте версию и ожидаемую структуру ответа. Штатного переноса функций, дескрипторов файлов или процессов между чатами нет. Не выполняйте через `eval` текст, полученный из ответа инструмента. Установка расширения не создаёт общую запись с макросами всех пользователей.

## Команды и скрипты

Пример поиска из Node.js для папки проекта с установленным `rg`. `execFile` получает массив аргументов без промежуточного PowerShell. Если бинарника нет в PATH, передайте проверенный абсолютный путь из текущей поставки. Для поиска укажите конкретную папку проекта.

```javascript
const {execFile} = await import("node:child_process");
const {promisify} = await import("node:util");
const {resolve, parse} = await import("node:path");
const folder = nodeRepl.cwd;
if (!folder || resolve(folder) === parse(resolve(folder)).root)
  throw Error("Выберите отдельную папку проекта для поиска");
try {
  const x = await promisify(execFile)("rg",
    ["--threads", "2", "--max-filesize", "32M", "-n", "-F", "--", "function cost", folder],
    {cwd: folder, shell: false, windowsHide: true, timeout: 45000});
  nodeRepl.write(x.stdout);
} catch (e) {
  if (e.code === 1) nodeRepl.write("Совпадений нет");
  else throw e;
}
```

Выше код самой ячейки Node. Для передачи через JS API используйте его как поле `code`. Для готового файла подходят, например, `script_path: "tools/report.py"` и `args: ["--year", "2026"]`. Изменения исполняемого проекта вносите редактором. Для вызова Git остаются в силе правила проверки рабочего дерева и согласования потенциально необратимых действий.

## Библиотеки

В корне действующего профиля откройте [менеджер пакетов](../../../../plugins/native-code-mode/packages/native/README.md). Назначение `node`, `python`, `powershell` и `bun` выбирается отдельно. Зависимости одного проекта лучше закреплять в его окружении. Для Python с `interpreter` сверяйте `sys.executable` и `sys.prefix`.

```powershell
$homeNative = Join-Path $HOME '.codex\packages\native'
$manager = Join-Path $homeNative 'packages.mjs'
node $manager status
```

Для нестандартного профиля замените корень. Локальные форматы — `.tgz` для Node и Bun, `.whl` для Python, `.nupkg` для PowerShell. Приобретение библиотеки и её импорт проверяются раздельно. Windows может ограничивать чтение реестра и перечисление каталогов в отдельных песочницах. Смотрите [диагностику](troubleshooting.md).

## Когда полезен фон

Фоновый запуск Native имеет `job_id`. Живая ячейка Code Mode имеет выданный хостом `cell_id`. Ожидайте каждый объект соответствующим инструментом. Для продолжения уже запущенной ячейки используйте `functions.wait` с тем же идентификатором. Для Native передайте `job_id` в `js`. Сетевой таймаут сам по себе ничего не говорит об окончании процесса.

У `js` без исходника допустимы `{title, job_id, wait_ms}` и `{title, job_id, stream, offset}`. Не смешивайте эти наборы. `wait_ms` принимает целое число от 0 до 15000. Ноль означает проверку статуса без ожидания. При необходимости остановить свою задачу есть `exec_job` с `action: "cancel"`. Итог проверьте повторным чтением состояния. Для короткой задачи без независимой работы переход в фон обычно не нужен.

Практический пример внешнего приложения — [native_client.py](../examples/native_client.py). Он связывает два этапа, проверяет каждый ответ, сохраняет ошибку вместе с данными, использует исходный идентификатор и отдельно проверяет целостность потока.
