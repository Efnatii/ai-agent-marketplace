import assert from 'node:assert/strict';
import {join} from 'node:path';
import {randomUUID} from 'node:crypto';
export function start() {
  return {title:'Рассчитать стоимость партии',language:'python',output_format:'raw',yield_after_ms:12000,
    code_ref:'price',code:'pieces = 7\nrate = 12\nprint(pieces * rate)'};
}
export async function check({page,guest,good,output,run,report,save,hash}) {
  const launch=async fields=>{
    const args={output_format:'raw',...fields};
    const r=await run(args);
    assert(!r.isError,JSON.stringify(r.content).slice(0,260));
    return [args,r];
  };
  const show=async fields=>{
    const [input,result]=await launch(fields);
    assert(result._meta?.ui?.resourceUri,'No view: '+input.title+' '+Object.keys(result._meta??{}));
    await page.evaluate(({input,result})=>window.present({input,result}),{input,result});
    report.hostResults++;
    return result;
  };
  const shot=async(key,value,failure=false)=>{
    await guest.waitForFunction(v=>document.body.innerText.includes(v),value,{timeout:3500}).catch(()=>{});
    await page.waitForTimeout(160);
    const item=await guest.evaluate(()=>({
      tabs:[...document.querySelectorAll('.batch-chip')].map(t=>({label:t.textContent.trim(),error:t.hasAttribute('data-failed')})),
      text:document.body.innerText.slice(0,1800),code:[...document.querySelectorAll('pre')].map(x=>x.textContent.slice(0,280)),
      failed:!!document.querySelector('figure[data-failed],.output-fold[data-failed]'),
      captions:[...document.querySelectorAll('figcaption')].map(x=>x.textContent),
      signals:[...document.querySelectorAll('.ansi-green,.ansi-red,.ansi-yellow')].map(x=>x.className),
      marks:[...document.querySelectorAll('.source-row mark')].map(x=>x.textContent),
      edits:[...document.querySelectorAll('[data-inspection] [data-change]')].map(x=>[x.dataset.change,x.dataset.number,x.querySelector('.hljs-number')?.textContent]),
      stripes:[...document.querySelectorAll('.output-disclosure:not([hidden])')].filter(x=>x.offsetHeight>0).length,
      width:innerWidth,overflow:document.body.scrollWidth>innerWidth+1
    }));
    report.observations.push({key,...item,sizes:await page.evaluate(()=>window.sizes.splice(0)),
      sha256:hash(await page.locator('iframe').screenshot({path:join(output,key+'.png'),timeout:4000}))});
    await save();assert(item.text.includes(value),key+': '+item.text.slice(-510));
    assert.equal(item.failed,failure,key+' colour');
    assert(!item.overflow);
    assert(!item.text.includes('Инструмент не вернул')&&!item.text.includes('Нет вывода.'));
    return item;
  };
  await shot('01-start','84');
  const b=await show({title:'Исправить тариф',code_ref:'priceB',edit:{ref:'price',changes:[{start:2,text:'rate = 19'}]},yield_after_ms:12000});
  await shot('02-edit','133');
  await show({title:'Найти использование тарифа',edit:{action:'find',ref:'priceB',query:'rate'}});
  const matches=await shot('03-find','Совпавшие строки');
  assert(matches.text.includes('print(pieces * rate)')&&!matches.text.includes('pieces = 7'));
  assert.deepEqual(matches.marks,['rate','rate']);
  await show({title:'Показать изменения тарифа',edit:{action:'diff',ref:'priceB'}});
  const diff=await shot('04-diff','rate = 12');
  assert(diff.text.includes('rate = 19')&&!diff.text.includes('pieces = 7'));
  assert.deepEqual(diff.edits,[['remove','2','12'],['add','2','19']]);
  const batch=[good.structuredContent.job_id,b.structuredContent.job_id];
  const launchResult=await show({title:'Дождаться двух расчётов',job_ids:batch,wait_ms:350,wait_for:'all'});
  assert.equal(launchResult.structuredContent.succeeded,2);
  const jobs=await shot('05-jobs','готово 2');
  assert.equal(jobs.signals.filter(x=>x==='ansi-green').length,2);
  assert.equal(jobs.captions[0],'Запуски · 2 · готово 2');
  const long=await show({title:'Обработать ведомость',language:'python',code:'import sys\nsys.stdout.buffer.write(b"log\\n"*10000 + "Проверено 42\\n".encode())',yield_after_ms:12000});
  await shot('06-output','log');
  const job_id=long.structuredContent.job_id;
  const tail=await show({title:'Прочитать итог ведомости',job_id,stream:'stdout',tail_bytes:Buffer.byteLength('Проверено 42\n'),output_format:'raw_view'});
  const pageRef=JSON.parse(Buffer.from(tail.content[0].uri.split(',')[1],'base64'));
  const end=await shot('07-tail','Проверено 42');
  assert(Buffer.from(pageRef.base64,'base64').equals(Buffer.from('Проверено 42\n')));
  assert.equal(pageRef.offset,40000);
  assert(end.stripes<=1);
  const error=await run({title:'Сопоставить завершённый и недоступный запуск',job_ids:[batch[1],randomUUID()],wait_ms:0,output_format:'raw'});
  assert.equal(error.isError,true);
  const failed=await shot('08-unavailable','недоступно',true);
  assert(failed.tabs.some(x=>x.error));
  await show({title:'Вывести прогресс PowerShell',language:'powershell',mode:'isolated',code:'Write-Progress -Activity "Чтение" -PercentComplete 40; Write-Output "Проверено"',output_format:'report',yield_after_ms:12000});
  const ps=await shot('09-progress','Проверено');
  assert(!ps.text.includes('<Objs'));
  await show({title:'Показать предупреждение среды',language:'python',code:'import sys\nprint("Результат: 42")\nprint("Уточните длину кабеля",file=sys.stderr)',output_format:'report',yield_after_ms:12000});
  const warn=await shot('10-stderr','Результат: 42');
  assert(warn.text.includes('Дополнительно'));
  await guest.evaluate(()=>document.querySelectorAll('details').forEach(n=>n.open=true));
  await page.waitForTimeout(180);
  await guest.evaluate(()=>document.querySelectorAll('details').forEach(n=>n.open=true));
  await shot('11-stderr-open','Уточните длину кабеля');
  assert.equal(report.errors.length,0);
}
