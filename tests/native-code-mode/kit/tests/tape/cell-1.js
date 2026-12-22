const inputs = [
    {title:"Проверить версию выгрузки", code:"const releaseCheck = {version: 26, status: 'ok'};\nnodeRepl.write(JSON.stringify(releaseCheck));"},
    {title:"Сверить строки ведомости", language:"python", code:'import json\nprint(json.dumps({"rows": 17, "tag": "sum7", "ok": True}))'},
    {title:"Проверить значение допуска", language:"powershell", code:"$sample = @{limit=45; unit='s'}\n$sample | ConvertTo-Json -Compress"},
    {title:"Уточнить число страниц", language:"bun", source_type:"typescript", code:'const pageCount: number = 5;\nconsole.log(JSON.stringify({pages:pageCount}));'}
];
const report = await Promise.allSettled(inputs.map(params => tools.mcp__native_js__js({...params,output_format:"raw_view",result_language:"json",...(params.language ? {mode:"isolated",yield_after_ms:15000}: {})})));
const observed = report.map((row,i)=>{
    if (row.status !== 'fulfilled') return {language:inputs[i].language, failure:String(row.reason)};
    const reply=row.value;
    const blocks=reply.content.filter(v=>v.type==='text').map(v=>v.text);
    return {language:inputs[i].language || "node", ok:!reply.isError && blocks.length===2,blocks};
});
text(JSON.stringify({probe:"sources370",observed}));
