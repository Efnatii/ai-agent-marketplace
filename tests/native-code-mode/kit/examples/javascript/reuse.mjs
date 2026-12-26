// Одна формула на несколько заказов. Независимые вызовы разделены по очередям.
import {randomUUID} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {connect} from './client.mjs';
import {checked, finish} from './pipeline.mjs';

const formula='print(sum(native_values["цены"]) * native_values["тираж"])';
async function number(call, request) {
  const result=await finish(call, await call({...request,output_format:'raw'}));
  const data=result.structuredContent;
  const value=data?.stdout?.text?.trim();
  if (data?.state!=='completed' || data.exit_code!==0 || !/^-?\d+$/u.test(value??'') ||
      !Number.isSafeInteger(Number(value))) throw Object.assign(Error('Ожидалось точное целое число'),{result});
  return Number(value);
}
export function runAgain(call,ref,prices,quantity,session) {
  return number(call, {
    title:'Рассчитать заказ на '+quantity+' экземпляров',
    edit:{action:'rerun',ref},
    inputs:{цены:prices,тираж:quantity},session_id:session
  });
}
export async function orders(call) {
  const name='заказ-'+randomUUID().replaceAll('-','').slice(0,10);
  const initial=await number(call,{
    title:'Рассчитать первый заказ',language:'python',code:formula,
    code_ref:name,inputs:{цены:[10,20,30],тираж:3}
  });
  const found=checked(await call({
    title:'Найти сохранённую формулу',edit:{action:'history',query:name+' тираж',limit:2},
    output_format:'raw'
  }));
  const items=found.structuredContent.items;
  if (items.length!==1 || items[0].ref!==name || items[0].version!==1) throw Error('Неоднозначный расчёт');
  const {ref,version}=items[0];
  const runs=await Promise.allSettled([
    runAgain(call,ref,[10,20,30],4,'north'),
    runAgain(call,ref,[8,13,21],2,'south')
  ]);
  const errors=runs.filter(v=>v.status==='rejected').map(v=>v.reason);
  if (errors.length) throw new AggregateError(errors,'Часть расчётов не удалась');
  return {initial,repeat:runs.map(v=>v.value),version};
}
if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  if (process.argv.length!==3) throw Error('node reuse.mjs PROFILE');
  const {client,call}=await connect(process.argv[2]);
  try { console.log(JSON.stringify(await orders(call))) } finally { await client.close() }
}
