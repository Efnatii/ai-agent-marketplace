/** Use the same MCP, isolation and host protocol as the live error test. */
import assert from 'node:assert/strict';
import {join} from 'node:path';
import {randomUUID} from 'node:crypto';
export function start(){
  return {title:'Посчитать первую партию',language:'python',code:'print(sum(native_values["цены"]) * native_values["количество"])',
    inputs:{'цены':[10,20,30],'количество':3},code_ref:'партия-'+randomUUID().slice(0,10),output_format:'report',yield_after_ms:9500};
}
export async function check({page,guest,args,output,run,report,save,hash}){
  const snap=async (key,part,fail=false)=>{
    await guest.waitForFunction(({part,fail})=>document.body.innerText.includes(part)&&
      (!fail||document.querySelector('figure[data-failed],.output-fold[data-failed]')),{part,fail},{timeout:5400}).catch(()=>{});
    await page.waitForTimeout(175);
    const item=await guest.evaluate(()=>({
      tabs:[...document.querySelectorAll('.batch-chip')].map(t=>({title:t.textContent.trim(),failed:t.hasAttribute('data-failed')})),
      text:document.body.innerText.slice(0,1300),boxes:[...document.querySelectorAll('pre')].map(e=>e.textContent.trim()),
      failed:!!document.querySelector('figure[data-failed],.output-fold[data-failed]'),
      width:document.documentElement.scrollWidth,windowWidth:innerWidth,
      height:document.documentElement.scrollHeight,windowHeight:innerHeight}));
    const png=await page.locator('iframe').screenshot({path:join(output,key+'.png'),timeout:4500});
    report.observations.push({key,...item,sha256:hash(png)});
    await save();
    assert(item.text.includes(part),key+' missing result '+part);
    assert.equal(item.failed,fail,key+' wrong error flag');
    assert(item.width<=item.windowWidth+1,key+' horizontal overflow');
    if(key==='01-start'||key==='02-rerun') {
      assert.equal(item.boxes.filter(v=>v.includes('print(sum(')).length,1,key+' source missing/duplicated');
      assert.equal(item.boxes.filter(v=>v===part).length,1,key+' output missing/duplicated');
    }
  };
  await snap('01-start','180');
  const present=async input=>{
    const result=await run(input);
    assert(!result.isError,JSON.stringify(result.content).slice(0,300));
    await page.evaluate(({input,result})=>window.present({input,result}),{input,result});
    report.hostResults++;
  };
  await present({title:'Посчитать повторную партию',edit:{action:'rerun',ref:args.code_ref},
      inputs:{'цены':[10,20,30],'количество':4},output_format:'report',yield_after_ms:9500});
  await snap('02-rerun','240');
  await present({title:'Найти расчёт по названию входа',edit:{action:'history',query:args.code_ref+' количество',limit:2},output_format:'report'});
  await snap('03-history',args.code_ref);
  const denied=await run({title:'Проверить версию остатка',language:'python',code:'print("never-dispatched")',
    load_versions:{'остаток':9},output_format:'report',yield_after_ms:9500});
  assert(denied.isError);
  await snap('04-missing','остаток',true);
  assert.equal(report.hostResults,3);
  assert.deepEqual(report.errors,[]);
}
