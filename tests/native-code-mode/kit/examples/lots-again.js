// @exec: {"yield_time_ms": 60000}
// В той же сессии Code Mode. Вставьте свои новые позиции в lots.
const lots = [[5, 1, 100], [6, 6, 100], [4, 2, 75]];
const edit = load("native.lots.formula");
if (edit?.action !== "rerun" || !/^закупка-[a-z0-9]+$/u.test(edit.ref))
  throw Error("У этой сессии нет проверенной ссылки. Сначала сверьте формулу.");
const r = await tools.mcp__native_js__js({
  title:"Рассчитать следующую партию",edit:{action:"rerun",ref:edit.ref},
  inputs:{lots},output_format:"raw",yield_after_ms:15000
});
const d = r.structuredContent;
if (r.isError || d?.state !== "completed" || d.exit_code !== 0) {
  text(JSON.stringify({state:d?.state,job_id:d?.job_id,reason:d?.stderr?.text || r.content?.[0]?.text}));
} else {
  const result = JSON.parse(d.stdout.text);
  if (result.rows !== lots.length || d.source_revision?.ref !== edit.ref || d.source_revision.version !== 1)
    throw Error("Ответ не совпал с запросом.");
  text(JSON.stringify(result));
}
