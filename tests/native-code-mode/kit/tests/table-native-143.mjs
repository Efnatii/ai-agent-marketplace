const results=await Promise.allSettled([
  tools.mcp__native_js__js({title:"Проверить повторы",op:"table.check",inputs:{source:{path:FILE_ZERO},key:"Код",duplicate_columns:["Количество"]},output_format:"raw",yield_after_ms:15000}),
  tools.mcp__native_js__js({title:"Сверить версии",op:"table.diff",inputs:{before:{path:FILE_ONE},after:{path:FILE_TWO},key:"Код"},output_format:"raw",yield_after_ms:15000})
]);
const [a,b]=results.map(r=>{
  if(r.status!=="fulfilled")throw r.reason;
  const x=r.value.structuredContent;
  if(r.value.isError||x?.exit_code!==0)throw Error(x?.job_id&&["queued","running"].includes(x?.state)?"Время ожидания в измерении истекло. Выполнение не подтверждено.":r.value.content?.[0]?.text);
  return JSON.parse(x.stdout.text);
});
const dict=rs=>Object.fromEntries(rs.map(v=>[v.Код,v.Количество]));
const duplicates=Object.fromEntries(a.issues.map(v=>[v.key[0],v.rows.map(i=>a.duplicate_rows[i].Количество)]));
const changes=Object.fromEntries(b.changed.map(v=>[v.key[0],[v.fields.Количество.before,v.fields.Количество.after]]));
text(JSON.stringify({duplicates,changes,added:dict(b.added),removed:dict(b.removed)}));
