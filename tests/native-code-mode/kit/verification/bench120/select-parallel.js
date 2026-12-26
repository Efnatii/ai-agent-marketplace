// @exec: {"yield_time_ms":60000}
if(typeof tools.tool_search==='function') await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
const names=["write-excel-file","unified","mathjs","ml-matrix","prettier","highlight.js","postcss"];
const queries=false ? [{queries:names}] : names.map(query=>({query}));
const requests=queries.map(q=>({title:q.query?"Определить режим "+q.query:"Определить режим семи модулей",catalog:{language:"node",...q,limit:1},output_format:"raw"}));
const all=await Promise.allSettled(requests.map(request=>tools.mcp__native_js__js(request)));
const answers=all.map((r,i)=>{
  if(r.status!=="fulfilled")throw new Error(String(r.reason));
  if(r.value.isError||!r.value.structuredContent)throw new Error(String(r.value.content?.[0]?.text));
  return r.value.structuredContent;
});
const rows=false ? answers[0].results : answers;
const chosen=rows.map(({items},i)=>{
 const x=items[0]; if(x?.name!==names[i]||x?.mode!=="isolated")throw new Error(JSON.stringify([i,x,names[i]]));
 return [x.name,x.version,x.mode];
});
const size=xs=>xs.reduce((n,x)=>n+unescape(encodeURIComponent(JSON.stringify(x))).length,0);
text(JSON.stringify({chosen,tx:size(requests),rx:size(answers)}));