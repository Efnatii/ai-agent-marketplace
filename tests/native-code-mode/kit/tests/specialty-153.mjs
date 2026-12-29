// Shared catalog and explicitly named engines. Exercise stated exclusions on the same data.
import {strict as assert} from 'node:assert';
import {readdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const [plugin,root,dest]=process.argv.slice(2);
const [tag,...others]=await readdir(path.join(plugin,'native-releases'));
assert.equal(others.length,0);
const {workbench}=await import(pathToFileURL(path.join(plugin,'native-releases',tag,'native-workbench.mjs')));
const cases=[
  ['ortools','ortools'],
  ['tesserocr','tesserocr'],
  ['Решить через OR-Tools CP-SAT целочисленную задачу','ortools'],
  ['Найти минимум стоимости с целочисленными переменными и линейными ограничениями','ortools'],
  ['Прочитать цифры через tesserocr','tesserocr'],
  ['Распознать скан через Tesseract','tesserocr'],
  ['Google OR-Tools для решения задачи с ограничениями','ortools'],
  ['Минимизировать стоимость c CP-SAT','ortools'],
  ['Скан с цифрами для Tesseract OCR','tesserocr'],
  ['Use Google OR-Tools to minimize an integer objective','ortools'],
  ['Extract scanned digits using Tesseract','tesserocr'],
  ['MILP with integer variables and constraints','ortools'],
  ['Прочитать скан без Tesseract',null],
  ['Найти целочисленный минимум без OR-Tools',null],
  ['OCR without Tesseract',null],
  ['CP-SAT without OR-Tools',null],
  ['Распознать скан без сторонних библиотек',null],
  ['Утилита CLI tesseract.exe, без обёрток',null],
  ['Проверить пакет tesseract.js',null],
  ['Решить через OR-Tools CP-SAT в Bun',null,'bun'],
  ['Объясни, что такое OR-Tools без вызовов',null],
  ['Запросить паспорт установки у Tesseract.js',null],
  ['Найти целочисленный минимум функции на отрезке без программирования',null],
  ['Расшифровать текст журнала приёмки',null]
];
async function ask(inputs){
  const r=await workbench({title:'Выбрать средство по назначению и ограничениям',op:'help',inputs,output_format:'raw'},
    {auth:{},packages:{root},inspectEnvironment:()=>{throw Error('unexpected inspection')}});
  assert(!r.result.isError);
  return r.result.structuredContent;
}
let results=[];
for(let i=0;i<cases.length;i+=8){
  let set=cases.slice(i,i+8);
  let queries=set.map(([query,_,language])=>({query,language:language??'python'}));
  let batch=await ask({queries});
  for(let j=0;j<set.length;j++){
    const [query,want]=set[j],one=await ask(queries[j]);
    const value=s=>s?.selection?.name??null;
    const got=value(one),many=value(batch.results[j]);
    // An alternative for the request excluding OR-Tools can be shown for approval.
    // No proposal or installation may be substituted for a positive hit.
    const suggestion=one.proposal?.name??null;
    const adviceOk=suggestion===(batch.results[j].proposal?.name??null)&&
      (suggestion===null||(query==='Найти целочисленный минимум без OR-Tools'&&suggestion==='scipy'));
    const ok=adviceOk&&got===many&&(want?got===want&&one.selection.language==='python'&&
      one.selection.version===(want==='ortools'?'9.15.6755':'2.13.0'):
      !['ortools','tesserocr'].includes(got));
    results.push({id:i+j+1,query,want,got,many,suggestion,ok,language:queries[j].language});
  }
}
await writeFile(dest,JSON.stringify({engine:tag,results},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(results.filter(x=>!x.ok).map(v=>[v.id,v.got,v.suggestion])));
