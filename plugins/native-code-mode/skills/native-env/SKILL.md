---
name: native-env
description: >-
  Для выбора окружения, повторного использования переменных в сеансе и передачи значения между Node.js, Python, PowerShell и Bun.
---

# Выбрать среду

Для локальной проверки языка в Code Mode вызывай `tools.mcp__native_js__js`.

Проверь нужную среду короткой ячейкой `native_js.js` с `title`. В Python проверь `sys.executable`, в PowerShell — `$PSVersionTable.PSVersion`, в Bun — `Bun.version`, в Node REPL — `nodeRepl.write(nodeRepl.cwd)`. Для версии исполняемого Node.js используй `mode:"isolated"` с `console.log(process.version)`. Глобальный `process` недоступен в штатном REPL. Для виртуальной среды проекта передай `interpreter` как абсолютный путь к python.exe. Воспользуйся именем `session_id`, сохраняя язык, папку и интерпретатор. Для независимых параллельных расчётов выбери разные имена.

Для обмена передай `save_as:"rows"` и один раз вызови `native_send(rows)` в Python, `nativeSend(rows)` в Node или Bun либо присвой `$NativeExport = $rows` в PowerShell. Дождись завершения и проверь квитанцию. Во втором вызове передай `load_values:["rows"]` и прочитай `native_values["rows"]`, `nativeValues.rows` или `$NativeValues["rows"]` соответственно. Сравни тип и значение. Для списка имён используй `values:"list"`. Замена требует проверенной версии и `if_version`.

Переменные живут в ядре, сохранённые значения — в текущем подключении. После переподключения восстанавливай из файла или исходного сервиса. Не сбрасывай чужие сеансы и не выдавай имена переменных одного чата за доступные в другом.
