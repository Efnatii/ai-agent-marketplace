---
name: native-compare
description: >-
  Сверка ведомостей, смет и таблиц по ключу. Готовые table.check для дублей и table.diff для изменений, включая строки из запроса. Сравнение документов и исходников Native.
---

# Сравнить версии

Вход Native — `native_js.js`. В Code Mode используй `tools.mcp__native_js__js`. В `title` укажи суть действия.

Для сверки двух версий с одновременной проверкой ключей используй один вызов. Для CSV или Excel передай пути в `before` и `after`. Для уже полученных строк передай массивы объектов. Ключ — имя столбца или список имён.

Если `op:"help"` уже вернул `selection.launch`, дополни его через `inputs:{...selection.launch.inputs,before,after,key}`. Так сохраняется `audit:true`. Для сравнения столбцов внутри одного файла сначала прочти его схему и выбери запрос по строкам.

```javascript
const call = args => tools.mcp__native_js__js({...args, output_format: "raw"})
let r = await call({
  title: "Сверить изменения и ключи обеих ведомостей",
  op: "table.diff",
  inputs: {before, after, key: "Код", audit: true},
  yield_after_ms: 15000
})
const id = r.structuredContent?.job_id
if (r.structuredContent?.state === "running" && id)
  r = await call({title: "Дождаться сверки ведомостей", job_id: id, wait_total_ms: 60000})
const s = r.structuredContent
if (r.isError || s?.exit_code) throw Error(s?.stderr?.text || r.content[0]?.text)
if (s?.state === "running") text({job_id:id})
else if (id && (!s?.stdout?.text || s.stdout.truncated)) text({job_id:id,stream:"stdout"})
else {
  const d = id ? JSON.parse(s.stdout.text) : s
  text({keys:d.key_audit, issues:d.issues, original:d.original})
}
```

В `key_audit.before` и `after` видны число строк, разных непустых ключей, повторных и пустых строк. При `ok:false` найди в `issues` сторону, тип и номера строк от единицы. Неоднозначные записи не сопоставляются. При `ok:true` сверяй `key_audit.totals`, `changed[].fields`, `added` и `removed`. Для `filtered` проверь `original`. Продолжай ожидание по тому же идентификатору, пока результат не готов.

Для одной таблицы с проверкой количества, единиц, сумм или полей у дублей используй `op:"table.check", inputs:{source:rows,key:"Код",duplicate_columns:["Количество"]}`. Найди номера из `issues[].rows` в `duplicate_rows`. Пропущенное поле, `null` и ноль различаются.

Для документов используй `op:"document.diff"`, сопоставление текстовых абзацев по `suggestion` требует сверки.

Для сравнения исходников Native используй `edit.action:"diff"` и точные ссылки на версии после проверки текущей схемы. В виджете «Версии и правка» сравни доступные исходники и результаты. Для изменения отдельных строк нумерация начинается с единицы.
