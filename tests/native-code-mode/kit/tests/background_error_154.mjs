/** A running receipt owns a single widget. Deliver a later failure through that widget only. */
import assert from 'node:assert/strict';
import {join} from 'node:path';

export function start(){
  return {title:'Проверить сохранение расчёта',language:'python',session_id:'settle',
    yield_after_ms:5,output_format:'raw',
    code:'from time import sleep\ncount=globals().get("count",0)+1\nsleep(0.45)\nraise ValueError("E73")'};
}

export async function check({page,guest,good,output,run,report,save,hash}){
  const launch=good.structuredContent;
  assert.equal(launch?.state,'running');
  assert(launch.job_id);
  const failure=await run({title:'Дождаться результата расчёта',job_id:launch.job_id,wait_ms:12000,output_format:'raw'});
  assert.equal(failure.isError,true);
  assert.equal(failure.structuredContent.job_id,launch.job_id);
  assert.match(failure.structuredContent.stderr.text,/ValueError: E73/);
  const receipt=await run({title:'Открыть ошибку без повтора',show_error:true});
  assert(!receipt.isError);
  assert(!receipt._meta?.ui);
  assert.match(receipt.content[0].text,/уже передана/);
  report.singleDelivery=true;
  const status=()=>guest.evaluate(()=>({
    tabs:[...document.querySelectorAll('.batch-chip')].map(t=>({
      selected:!!t.querySelector('[aria-selected="true"]'),failed:t.hasAttribute('data-failed'),title:t.innerText.trim()})),
    errorFields:document.querySelectorAll('figure[data-failed],.output-fold[data-failed]').length,
    empty:[...document.querySelectorAll('figure[data-failed] pre')].filter(x=>!x.textContent.trim()).length,
    visible:document.body.innerText.includes('ValueError: E73'),label:document.body.innerText.includes('Ошибка'),
    title:document.body.innerText.slice(0,94)
  }));
  await guest.waitForFunction(()=>document.body.innerText.includes('ValueError: E73'),null,{timeout:7500}).catch(()=>{});
  const final=await status();
  const png=await page.locator('iframe').screenshot({path:join(output,'settled.png'),timeout:4200});
  report.observations.push({...final,key:'settled',sha256:hash(png)});
  await save();
  assert(final.visible && final.label && final.errorFields>0 && !final.empty);
  // One execution, two distinct calls (launch and explicit wait), one mounted widget.
  // Reading an already delivered error must not add a third tab.
  assert.equal(final.tabs.length,2);
  assert(final.tabs.every(tab=>tab.failed));
  assert(final.tabs[0].title.startsWith('Проверить сохранение расчёта'));
  assert(final.tabs[1].title.startsWith('Дождаться результата расчёта'));
  assert.deepEqual(final.tabs.map(t=>t.selected),[false,true]);
  assert(final.tabs.some(t=>t.failed&&t.selected));
  assert.equal(report.hostResults,1);
  assert.deepEqual(report.errors,[]);
  const counter=await run({title:'Сверить число исполнений',language:'python',session_id:'settle',code:'print(count)',output_format:'raw',yield_after_ms:8000});
  assert.equal(counter.structuredContent.stdout.text.trim(),'1');
  report.executions=1;
}
