// A recommendation is only a proposed step. These examples never open input files.
import {strict as assert} from 'node:assert';
import {test} from 'node:test';
import {readdir} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...other]=await readdir(join(plugin,'native-releases'));
assert(!other.length);
const {workbench}=await import(pathToFileURL(join(plugin,'native-releases',tag,'native-workbench.mjs')));
const matrix=[
 [
  "Проверить различия и дубли ключей в двух таблицах CSV",
  "diff+"
 ],
 [
  "Сравнить две таблицы и проверить уникальность ключей",
  "diff+"
 ],
 [
  "Изменения и дубли в старой и новой таблицах",
  "diff+"
 ],
 [
  "Разница двух CSV по ID",
  "diff"
 ],
 [
  "Сверь обе ведомости по ключу, проверь дубли",
  "diff+"
 ],
 [
  "Различия двух Excel-файлов",
  "diff"
 ],
 [
  "Сверить счета в двух ведомостях",
  "diff"
 ],
 [
  "Сверить ключи в одной таблице на уникальность",
  "check"
 ],
 [
  "Сравнить две колонки CSV",
  "within"
 ],
 [
  "Найти дубли в CSV по ключу",
  "check"
 ],
 [
  "Сравнить 2 таблицы, найти дубли",
  "diff+"
 ],
 [
  "Compare two CSV files and flag duplicate keys",
  "diff+"
 ],
 [
  "Find differences in two tables by key including duplicate IDs",
  "diff+"
 ],
 [
  "Сравнить заказ.csv и отгрузка.csv, проверить пустые ключи",
  "diff+"
 ],
 [
  "Сравнить две версии спецификации без проверки дублей",
  "diff"
 ],
 [
  "Проверить обе таблицы на дубли без сравнения",
  "check"
 ],
 [
  "Сверить две ведомости по обозначению, найти повторяющиеся позиции",
  "diff+"
 ],
 [
  "Сравнить старую и новую спецификации, проверить повторы артикулов",
  "diff+"
 ],
 [
  "Сравнить две строки в одной таблице по ключу",
  "within"
 ],
 [
  "Compare two columns of one table by key",
  "within"
 ],
 [
  "SQL по двум таблицам CSV, вычислить итоги",
  "query"
 ],
 [
  "Сверить две таблицы без дублей",
  "diff"
 ],
 [
  "Сравни две таблицы по ключу ID, найди изменения и дубли",
  "diff+"
 ],
 [
  "Find duplicates in two tables without comparing them",
  "check"
 ],
 [
  "Сопоставить две версии Excel и найти пустые ID",
  "diff+"
 ],
 [
  "Проверить дубли в таблице по коду",
  "check"
 ]
];
const ask=async inputs=>{
  const r=(await workbench({title:'Подобрать способ сверки',op:'help',inputs,output_format:'raw'},{auth:{},packages:{root:plugin}})).result;
  assert(!r.isError);
  return r.structuredContent;
};
const classify=r=>{
  const s=r.selection??{},a=s.launch;
  if(s.op==='table.diff')return a?.inputs?.audit===true?'diff+':'diff';
  return s.op==='table.check'?'check':s.op??s.language??s.name??'none';
};
async function read(){
  const rows=[];
  for(let start=0;start<matrix.length;start+=12){
    const subset=matrix.slice(start,start+12);
    const group=await ask({queries:subset.map(([query])=>query)});
    assert.equal(group.results?.length,subset.length);
    for(const [i,[query,want]]of subset.entries()){
      const single=await ask({query}),batch=group.results[i];
      const seen=classify(single),grouped=classify(batch);
      const good=x=>want==='within'?!['diff','diff+'].includes(x):x===want;
      rows.push({query,want,seen,grouped,ok:good(seen)&&good(grouped),same:JSON.stringify(single.selection?.launch)===JSON.stringify(batch.selection?.launch)});
    }
  }
  return rows;
}
if(process.argv.includes('--measure')){
  process.stdout.write(JSON.stringify({tag,rows:await read()}));
}else{
  test('A direct lookup and a batched lookup agree on comparison scope and blank or repeated keys',async()=>{
    const rows=await read();
    assert.equal(rows.length,26);
    assert.deepEqual(rows.filter(x=>!x.ok||!x.same),[]);
  });
  test('Merge caller rows with the launch arguments without losing the audit or copying filenames',async()=>{
    const d=await ask({query:matrix[0][0]});
    const launch=d.selection?.launch;
    assert.deepEqual(launch,{op:'table.diff',inputs:{audit:true},yield_after_ms:15000});
    assert.match(d.input,/selection\.launch\.inputs/);
    const inputs={...launch.inputs,before:[{id:'QF1'}],after:[{id:'QF2'}],key:'id'};
    assert.equal(inputs.audit,true);
    assert.deepEqual(launch.inputs,{audit:true});
    assert.deepEqual((await ask({query:'Сравнить две таблицы по ключу'})).selection?.launch,{op:'table.diff'});
    assert.deepEqual((await ask({query:'Сверить две таблицы без проверки дублей'})).selection?.launch,{op:'table.diff'});
  });
  test('Leave explicit SQL, named source paths and typo matching to their original routes',async()=>{
    for(const q of ['Сопоставить похожие строки в двух CSV с опечатками','SQL по двум таблицам, группировка по коду','Выполни анализ таблиц в solver.jl']){
      const d=await ask({query:q});
      assert.notEqual(d.selection?.op,'table.diff',q);
    }
  });
}
