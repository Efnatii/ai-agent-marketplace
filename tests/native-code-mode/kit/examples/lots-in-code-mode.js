// @exec: {"yield_time_ms": 60000}
// Ячейка Code Mode. Позиции имеют вид [сколько нужно, сколько уже есть, цена за штуку в копейках].
// В следующем вызове используйте сохранённую ссылку, пример в docs/batches.md.
store("native.lots.formula",null);
const lots = load("native.lots.input") ?? [[7, 2, 110], [2, 4, 95], [8, 5, 101]];
if (!Array.isArray(lots) || !lots.length || lots.length > 1000)
  throw Error("Передайте от 1 до 1 000 позиций.");
if (typeof tools.tool_search === "function")
  await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
const name = "закупка-" + Date.now().toString(36);
const reply = await tools.mcp__native_js__js({
  title:"Проверить позиции и рассчитать закупку", language:"python",
  code_ref:name, output_format:"raw", inputs:{lots}, yield_after_ms:15000,
  code:[
    "import json",
    "def purchase(rows):",
    "    if not isinstance(rows, list) or not 1 <= len(rows) <= 1000:",
    "        raise ValueError('Ожидается от 1 до 1000 позиций')",
    "    amount = missing = 0",
    "    for i, row in enumerate(rows, 1):",
    "        if not isinstance(row, list) or len(row) != 3 or any(type(v) is not int or v < 0 or v > 10**9 for v in row):",
    "            raise ValueError(f'Позиция {i}. Нужны три целых числа от 0 до 10⁹')",
    "        need, stock, price = row",
    "        count = max(0, need-stock)",
    "        missing += count",
    "        amount += count*price",
    "    return dict(rows=len(rows), units=missing, kopecks=str(amount))",
    "print(json.dumps(purchase(native_values['lots'])))"
  ].join("\n")
});
const data = reply.structuredContent;
if (reply.isError || data?.state !== "completed" || data.exit_code !== 0) {
  // Не повторять запуск автоматически. У незавершённой операции есть job_id.
  text({state:data?.state,job_id:data?.job_id,reason:data?.stderr?.text || reply.content?.[0]?.text});
} else {
  const result = JSON.parse(data.stdout.text);
  const saved = data.source_revision;
  if (result.rows !== lots.length || saved?.ref !== name || saved.version !== 1)
    throw Error("Неполный расчёт или изменённая ссылка на формулу.");
  store("native.lots.formula",{action:"rerun",ref:saved.ref});
  text(JSON.stringify({...result,ref:saved.ref}));
}
