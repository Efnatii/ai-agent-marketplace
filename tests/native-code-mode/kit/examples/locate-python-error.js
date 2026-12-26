// Ячейка Code Mode. Перехватываем отказ ровно одного запуска, без повтора.
if (typeof tools.tool_search === 'function') {
  await tools.tool_search({query:'native_js js language python powershell bun code script_path',limit:1});
}
const code='price = None\nif price is None: raise ValueError("Цена не заполнена")';
const native = tools.mcp__native_js__js;
const result = await native({language:'python', code, title:'Проверить цену перед расчётом',output_format:'raw',yield_after_ms:14000});
const source = result.structuredContent;
if(!result.isError && !source?.exit_code) throw Error('Ожидали отказ, получили '+String(source?.state));
const trace = source?.stderr?.text || result.content?.filter(o=>o.type==='text').map(o=>o.text).join('\n') || '';
const failure = trace.match(/ValueError:\s*Цена не заполнена/u)?.[0];
const line = Number([...trace.matchAll(/File "[^"]+", line (\d+)/g)].at(-1)?.[1]);
if(!failure || !line || line>code.split('\n').length) throw Error('При расчёте произошла другая ошибка · '+trace.slice(-350));
const marked=await native({
  op:'view', title:'Найти причину отказа в исходнике', output_format:'raw', yield_after_ms:14000,
  inputs:{kind:'error',title:'Проверка цены',data:{code,line,message:failure}}
});
const details = marked.structuredContent;
const view = details?.stdout?.text ? JSON.parse(details.stdout.text) : details;
const shown=view?.kind==='error' && !marked.isError;
text({ok:shown && line===2,calculation:'blocked',message:failure,line,shown});
