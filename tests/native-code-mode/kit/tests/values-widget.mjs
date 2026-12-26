/** Drive real MCP commands and the shipped UI, including the notification-only error path. */
import assert from 'node:assert/strict';
import {join} from 'node:path';
export function start(){
  return {title:'Сохранить позиции для расчёта',values:'put',inputs:{заказ:{цены:[17,42,31,84],пометка:'private-value-777'},скидка:3},output_format:'raw'};
}
export async function check({page,guest,good,output,run,report,save,hash}){
  const version=good.structuredContent.versions.заказ;
  const selected={name:'заказ',version,path:['цены'],start:1,count:2};
  async function snap(key,expect,options={}) {
    await guest.waitForFunction(s=>document.body.innerText.includes(s),expect,{timeout:5500}).catch(()=>{});
    await page.waitForTimeout(320);
    const item=await guest.evaluate(()=>({
      tabs:[...document.querySelectorAll('.batch-chip')].map(t=>({title:t.textContent.trim(),failed:t.hasAttribute('data-failed')})),
      text:document.body.innerText.slice(0,2500),
      boxes:[...document.querySelectorAll('pre')].map(n=>n.textContent.trim()),
      failed:!!document.querySelector('figure[data-failed],.output-fold[data-failed]'),
      toggles:document.querySelectorAll('.output-disclosure:not([hidden])').length,
      clipped:[...document.querySelectorAll('pre code')].filter(x=>x.clientHeight>0&&x.scrollHeight>x.clientHeight+1).length,
      height:document.documentElement.scrollHeight,width:document.documentElement.scrollWidth,
      windowWidth:innerWidth,windowHeight:innerHeight}));
    const sizes=await page.evaluate(()=>window.sizes.splice(0));
    const png=await page.locator('iframe').screenshot({path:join(output,key+'.png'),timeout:6000});
    report.observations.push({key,...item,sizes,sha256:hash(png)});
    await save();
    assert(item.text.includes(expect),key+' missing '+expect+' '+item.text.slice(-320));
    assert.equal(item.failed,!!options.failed,key+' wrong colour');
    assert(!item.text.includes('private-value-777')&&!item.text.includes('"structuredContent"'),key+' leaked source');
    assert(!item.text.includes('Нет вывода.')&&!item.text.includes('Инструмент не вернул'),key+' misleading empty result');
    assert(item.width<=item.windowWidth+1&&item.height<=item.windowHeight+1,key+' overflow');
    if(options.json){
      assert(item.text.includes('элементы 2–3 из 4'));
      assert.equal(item.toggles,0,key+' unnecessary fold');
      assert.equal(item.clipped,0,key+' clipped selection');
      const matches=item.boxes.filter(v=>v.startsWith('{'));
      assert.equal(matches.length,1,key+' selection count');
      assert.deepEqual(JSON.parse(matches[0]),options.json);
    }
    if(options.control)assert(!item.text.includes('Код ·'),key+' invented source');
    assert(sizes.length<=10,key+' repeated resize');
    return item;
  }
  const present=async input=>{
    const result=await run(input);
    assert(!result.isError,JSON.stringify(result.content).slice(0,300));
    assert(result._meta?.ui?.resourceUri,'presentation missing · '+input.title);
    await page.evaluate(({input,result})=>window.present({input,result}),{input,result});
    report.hostResults++;
    return result;
  };
  await snap('01-put','Сохранено «заказ»',{control:true});
  for(const [i,output_format]of ['raw','report','raw_view'].entries()){
    await present({values:'read',title:'Сверить две цены · '+output_format,load_parts:{выборка:selected},output_format});
    await snap('0'+(i+2)+'-'+output_format,'выборка',{json:{выборка:[42,31]},control:true});
  }
  const task=await present({title:'Сложить выбранные цены',language:'python',code:'print(sum(native_values["цены"]))',
      load_parts:{цены:selected},yield_after_ms:12000,output_format:'raw'});
  const tab=await snap('05-exec','73');
  assert.equal(tab.boxes.filter(v=>v.includes('print(sum(')).length,1);
  const captured=await present({title:'Передать результат без повторного чтения',values:'capture',job_id:task.structuredContent.job_id,
      stream:'stdout',save_as:'итог',output_format:'raw'});
  await snap('06-capture','stdout',{control:true});
  await present({title:'Показать версии в чате',values:'list',output_format:'report'});
  await snap('07-list','«скидка»',{control:true});
  await present({title:'Удалить временный итог',values:'drop',save_as:'итог',if_version:captured.structuredContent.versions.итог,output_format:'raw'});
  await snap('08-drop','Удалено значение',{control:true});
  const denied=await run({title:'Проверить устаревшую версию',values:'read',load_parts:{выборка:{...selected,version:version+5}},output_format:'raw'});
  assert(denied.isError);
  await snap('09-stale','текущая',{control:true,failed:true});
  assert.equal(report.hostResults,8);
  assert.deepEqual(report.errors,[]);
}
