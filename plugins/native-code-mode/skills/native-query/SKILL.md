---
name: native-query
description: >-
  SQL и DuckDB над Excel, CSV, JSON, Parquet, Arrow и строками MCP.
---

# Запросить данные

Вход Native — `native_js.js`. В Code Mode используй `tools.mcp__native_js__js`. В `title` укажи суть действия.

Выбери `language:"sql"` для одного SELECT. Назови таблицы в `inputs.tables`. Разрешены строки, `{path,sheet}` и `{ref}` с версией и хешем. Передавай значения через `bind` и параметры SQL. Если отсутствует модуль, сообщи его имя и предложи `$native-install` с набором `tables`. Не повторяй запрос без изменения условий. Ниже пример проверки суммы.

```json
{"language":"sql","code":"SELECT sum(q * p) total FROM bill WHERE q >= ?","inputs":{"tables":{"bill":[{"q":2,"p":21}]},"bind":[0],"plan":true}}
```

Для хранения результата задай `save`, для больших таблиц — `format:"parquet"`. Следи за `total`, `next` и единицами измерения. Дочитывай строки через `table.page` либо покажи их через `view` с `kind:"table"` и полным `data.ref`.
