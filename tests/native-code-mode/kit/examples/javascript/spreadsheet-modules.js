// @exec: {"yield_time_ms":60000}
if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
const names = ["write-excel-file", "unified", "mathjs", "ml-matrix", "prettier", "highlight.js", "postcss"];
const selected = await tools.mcp__native_js__js({
  title: "Проверить семь пакетов Node.js",
  catalog: {language:"node",queries:names,limit:1},
  output_format:"raw"
});
if (selected.isError) throw Error(selected.content?.[0]?.text || "Поиск не удался");
const modes = selected.structuredContent.results.map((result,i)=>{
  const hit=result.items[0];
  if(result.query!==names[i]||hit?.name!==names[i]||hit?.mode!=="isolated")throw Error(names[i]);
  return [hit.name, hit.version, hit.mode];
});
async function expect(args){
  let v=await tools.mcp__native_js__js({...args,output_format:"raw"});
  for(let i=0; i<5 && v.structuredContent?.state==="running";i++)v=await tools.mcp__native_js__js({title:"Получить итог проверки",job_id:v.structuredContent.job_id,wait_ms:15000,output_format:"raw"});
  if(v.isError||v.structuredContent?.exit_code)throw Error(v.structuredContent?.stderr?.text?.slice(-400)||v.content?.find(b=>b.type==="text")?.text.slice(-360));
  return v.structuredContent;
}
const reply=await expect({title:"Проверить запись XLSX, расчёт, Markdown и оформление кода",mode:modes[0][2],code:"import { Matrix } from \"ml-matrix\";\nimport { sqrt,round } from \"mathjs\";\nimport { default as create } from \"write-excel-file/node\";\nimport { readSheet } from \"read-excel-file/node\";\nimport {unified} from \"unified\";\nimport parse from \"remark-parse\";\nimport {default as highlight} from \"highlight.js\";\nimport {format} from \"prettier\";\nimport {default as postcss} from \"postcss\";\nconst count=new Matrix([[3,2]]).mmul(Matrix.columnVector([1,1])).get(0,0);\nconst price=round(sqrt(1764),2);\nconst file=await create([[\"Позиции\",\"Цена\"],[count,price]]).toBuffer();\nconst back=await readSheet(file);\nconst md=unified().use(parse).parse(\"# Контакторы\\n\\nПроверено 5 шт.\");\nconst c=postcss.parse(\".danger{color:#b44}\");\nconst code=await format(\"const n=42\",{parser:\"babel\"});\nconst res=highlight.highlight(code,{language:\"javascript\"}).value;\nconsole.log(JSON.stringify({count,price,bytes:file.length,back,title:md.children[0].children[0].value,css:c.first.first.value,js:code.trim(),keyword:res.includes(\"hljs-keyword\"),number:res.includes(\"hljs-number\")}));",yield_after_ms:15000});
text(JSON.stringify({modes,state:reply.state,exit:reply.exit_code,values:JSON.parse(reply.stdout.text)}));
