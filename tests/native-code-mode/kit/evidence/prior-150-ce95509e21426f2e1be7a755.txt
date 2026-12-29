---
name: native-compare
description: >-
  Сверка ведомостей, смет и таблиц по ключу. Готовые table.check для дублей и table.diff для изменений, включая строки из запроса. Сравнение документов и исходников Native.
---

# Сравнить версии

Вход Native — `native_js.js`. В Code Mode используй `tools.mcp__native_js__js`. В `title` укажи суть действия.

Если строки уже даны, передай их в `inputs` как массивы. Для дублей и сравнения двух независимых ведомостей используй два вызова в одной ячейке Code Mode. Ключ может быть именем столбца или списком имён.

```javascript
const checks = await Promise.allSettled([
  tools.mcp__native_js__js({
    title: "Проверить повторные позиции",
    op: "table.check",
    inputs: {source: rows, key: "Код", duplicate_columns: ["Количество"]},
    output_format: "raw"
  }),
  tools.mcp__native_js__js({
    title: "Сверить количества двух версий",
    op: "table.diff",
    inputs: {before, after, key: "Код"},
    output_format: "raw"
  })
])
for (const r of checks) {
  if (r.status === "rejected") text(String(r.reason))
  else if (r.value.isError) text(r.value.content)
  else text(r.value.structuredContent?.stdout?.text ?? r.value.content)
}
```

В `issues[].rows` номера идут от единицы. По ним выбери значения из `duplicate_rows`. Каждая строка там встречается один раз. Пропущенное поле отсутствует, явный `null` и ноль сохраняются. Когда нужны только номера, опусти `duplicate_columns`. Если сравниваешь те же данные, сначала устрани неоднозначность ключей.

Для документов задай `op:"document.diff"`, для таблиц — `op:"table.diff"`. Передай `inputs.before`, `after`, `key`. Укажи устойчивое поле, проверь повторы и пустые ключи. В таблице сравни результат по `changed[].fields`, добавленные и удалённые строки. При наличии только текстовых абзацев совпадение `suggestion` требует сверки.

Для сравнения исходников Native используй `edit.action:"diff"` и точные ссылки на версии после проверки текущей схемы. В виджете «Версии и правка» сравни доступные исходники и результаты. Для изменения отдельных строк нумерация начинается с единицы.
