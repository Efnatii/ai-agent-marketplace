---
name: native-env
description: >-
  Окружение проекта и его зависимости, изоляция версий, импорт из node_modules и .venv, обмен данными и повторное использование сеансов Node.js, Python, PowerShell и Bun.
---

# Выбрать среду

Для импорта в Node REPL укажи `project` с полным путём, опусти `cwd`. Вывод через `nodeRepl.write`. Глобальная переменная `process` и импорт `node:process` недоступны. Если нужен Node с рабочей папкой, используй `mode:"isolated"`, `cwd` и `console.log`. Значение `process.version` такого запуска относится к отдельному процессу.

Для локальной проверки языка в Code Mode вызывай `tools.mcp__native_js__js`.

Проверь окружения через `op:"help", inputs:{project:true}` в рабочей папке либо передай абсолютный путь вместо true. Для задачи укажи также `query`. Передай поля `selection.launch` вместе с собственным `code`. Сверь версию пакета и путь к его файлу.

Для Python без `interpreter` действует `.venv`. При поиске Native проверяет `.venv`, `venv`, `env` и `.runtime/python`. Передай `selection.launch` целиком, чтобы запустить Python именно с найденным пакетом. При нескольких совпадениях сверь версию. Для Node и Bun проверяется `node_modules`, для PowerShell — `Modules` и `powershell/Modules`. В Node REPL путь импорта отдельный, рабочая папка самого REPL сохраняется. Данные читай по абсолютному пути. Сеансы разных проектов не смешивай. Если ограничения мешают импорту, сохрани диагностику и продолжай разрешённую часть в пределах профиля.

Проверь нужную среду короткой ячейкой `native_js.js` с `title`. В Python проверь `sys.executable`, в PowerShell — `$PSVersionTable.PSVersion`, в Bun — `Bun.version`, в Node REPL — `nodeRepl.write(nodeRepl.cwd)`. Для версии исполняемого Node.js используй `mode:"isolated"` с `console.log(process.version)`. Глобальный `process` недоступен в штатном REPL. Для виртуальной среды проекта передай `interpreter` как абсолютный путь к python.exe. Воспользуйся именем `session_id`, сохраняя язык, папку и интерпретатор. Для независимых параллельных расчётов выбери разные имена.

Для обмена передай `save_as:"rows"` и один раз вызови `native_send(rows)` в Python, `nativeSend(rows)` в Node или Bun либо присвой `$NativeExport = $rows` в PowerShell. Дождись завершения и проверь квитанцию. Во втором вызове передай `load_values:["rows"]` и прочитай `native_values["rows"]`, `nativeValues.rows` или `$NativeValues["rows"]` соответственно. Сравни тип и значение. Для списка имён используй `values:"list"`. Замена требует проверенной версии и `if_version`.

Переменные живут в ядре, сохранённые значения — в текущем подключении. После переподключения восстанавливай из файла или исходного сервиса. Не сбрасывай чужие сеансы и не выдавай имена переменных одного чата за доступные в другом.
