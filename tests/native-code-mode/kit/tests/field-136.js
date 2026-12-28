// Run in a stock Code Mode cell. Never execute source returned by an external service.
// Each test specifies the input language. The query does not name the package.
// Keep the first choice even when the follow-up exact search succeeds.
async function matchAndRun(input, expectedVersion) {
  const output = [];
  if(typeof tools.tool_search==='function'){
    const toolsFound=await tools.tool_search({query:'native_js js language python powershell bun code script_path',limit:1});
    if (!toolsFound.tools?.some(k=>k.name==='mcp__native_js__js')) throw Error('Native tool not found');
  }
  const native = a => tools.mcp__native_js__js({...a, output_format:'raw'});
  async function find(query,language) {
    const answer = await native({title:'Подобрать средство · '+query.slice(0,46),op:'help',inputs:{query,language}});
    const r = answer.structuredContent;
    if (answer.isError || !r || r.version!==expectedVersion) throw Error('Проверить подключение и версию Native');
    const s=r.selection;
    return {name:s?.name??s?.op??s?.language??null,kind:s?.kind??null,language:s?.language??null,version:s?.version??null};
  }
  for(const [id,[query,language,pkg,source,expected,extra]] of input) {
    const v={id,language,pkg,first:null,matched:false,actual:null,expected,ok:false,waits:0};
    output.push(v);
    try {
      const start=Date.now();
      v.first=await find(query,language);
      v.lookup=Date.now()-start;
      const matches=(p,name)=>p.kind==='library' && p.name?.toLowerCase()===name.toLowerCase() && p.language===language;
      v.matched=matches(v.first,pkg);
      if(!v.matched) v.explicit=await find('библиотека '+pkg,language);
      if(extra)v.extra=await find('библиотека '+extra,language);
      v.verified=matches(v.explicit??v.first,pkg) && (!extra||matches(v.extra,extra));
      // This independent operation is the reference calculation from the signed corpus.
      // A missed recommendation never becomes a successful automatic choice here.
      const begin=Date.now();
      let answer=await native({title:query.slice(0,67),language,code:source,session_id:'field136'+language,
                             ...(language==='node'?{}:{yield_after_ms:9000}),timeout_ms:55000});
      const id0=answer.structuredContent?.job_id;
      while(['running','stopping'].includes(answer.structuredContent?.state)&&v.waits<6) {
        if(!id0||id0!==answer.structuredContent.job_id)throw Error('Запуск изменился');
        v.waits++;
        answer=await native({title:'Дождаться · '+query.slice(0,43),job_id:id0,wait_ms:15000});
      }
      v.run=Date.now()-begin;
      const a=answer.structuredContent;
      const text=a?.stdout?.text??answer.content?.filter(x=>x.type==='text').map(x=>x.text).join('\n')??'';
      v.actual=text.trim().slice(-160);
      if (answer.isError||a?.exit_code||a?.state==='failed')throw Error((a?.stderr?.text||text).slice(-360));
      // The raw value is retained. A terminal SGR sequence around a boolean
      // in Bun changes its presentation only, never its computed value.
      const comparable=text.trim().replace(/\x1b\[[\d;]*m/g,'');
      v.ansi=comparable!==v.actual;
      v.ok=comparable===expected;
    } catch(e) {v.issue=String(e).slice(-360)}
  }
  return output;
}
