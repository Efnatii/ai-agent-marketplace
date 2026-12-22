const start=await tools.mcp__native_js__js({title:"Получить сумму ведомости",language:"python",mode:"isolated",yield_after_ms:0,output_format:"raw",code:"import time\ntime.sleep(1)\nprint('CONTROL-17')"});
const id=start.structuredContent?.job_id;
if (!id || start.isError) throw Error(start.content?.[0]?.text || 'job_id');
const done=await tools.mcp__native_js__js({title:"Дождаться суммы ведомости",job_id:id,wait_ms:10000});
const result=await tools.mcp__native_js__js({title:"Прочитать сумму ведомости",job_id:id,stream:"stdout"});
text(JSON.stringify({probe:"control370",id,ok:!done.isError && !result.isError,reported:result.content.some(x=>x.text?.includes('CONTROL-17'))}));
