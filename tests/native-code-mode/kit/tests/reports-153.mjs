// Native report boundaries. All payloads are synthetic. Never contact a live profile.
import assert from 'node:assert/strict';
import {readdir,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const plugin=resolve(process.argv[2]||process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...others]=await readdir(join(plugin,'native-releases'));
assert.equal(others.length,0);
const {createFlow}=await import(pathToFileURL(join(plugin,'native-releases',tag,'native-flow.mjs')));
const name='mcp__native_js__js_read_report';
const one=(kind,obj)=>({content:[{type:'resource_link',name:'native-js-'+kind+'.json',uri:'data:application/json;base64,'+Buffer.from(JSON.stringify(obj)).toString('base64')}]});
const original={isError:true,structuredContent:{id:0},content:[{type:'text',text:'ошибка 🌍'},{type:'image',mimeType:'image/png',data:'AA=='}]};
const s=JSON.stringify(original),id='report-'+'1'.repeat(32),base={report_id:id,offset:0,block:0};
const m={...base,format:'native-result-json-v1',bytes:Buffer.byteLength(s),sha256:createHash('sha256').update(s).digest('hex')};
const ref=one('report-reference',m),n=s.indexOf('🌍')+2,bytes=Buffer.byteLength(s.slice(0,n));
const pages=[{text:s.slice(0,n),offset:0,next_offset:bytes},{text:s.slice(n),offset:bytes,next_offset:null}].map(r=>({block:0,blocks:1,total:m.bytes,sha256:m.sha256,format:m.format,...r}));
function testkit(rows=pages){
 const calls=[];
 const f=createFlow({[name]:async a=>{
   assert.equal(a.delivery,'link');assert.equal(a.preview,false);assert.equal(a.output_format,'raw');
   assert.equal(a.report_id,id);const p=rows[calls.length];calls.push(a);
   return p?.isError?p:one('report-page',p);
 }},{catalog:[{name}]});
 return {f,calls};
}
const results=[];
async function test(label,fn){
 const id='R'+String(results.length+1).padStart(2,'0');
 try{await fn();results.push({id,refs:[117,122,123,149,160],label,ok:true})}
 catch(e){results.push({id,refs:[117,122,123,149,160],label,ok:false,why:e.message.slice(0,180)})}
}
await test('Архив возвращает исходную ошибку, текст, медиа и нулевой идентификатор',async()=>{
 const {f,calls}=testkit();
 const got=await f.report(ref);
 assert.deepEqual(got,{bytes:m.bytes,result:original,sha256:m.sha256,pages:2});
 assert.deepEqual(calls.map(a=>a.offset),[0,bytes]);
 assert.throws(()=>f.check(got.result),/ошибка/);
});
await test('Готовые текстовые блоки не требуют чтения страницы',async()=>{
 const {f,calls}=testkit();
 const texts=['','а','0','🌍'];
 assert.deepEqual(await f.report(one('original',{texts})),{texts,bytes:7,pages:0});
 await assert.rejects(f.report(one('original',{texts}),{maxBytes:6}));
 assert.equal(calls.length,0);
});
await test('В старом формате курсор относится к своему блоку',async()=>{
 const {f,calls}=testkit([{block:0,blocks:2,text:'а',offset:0,next_offset:1},{block:0,blocks:2,text:'б',offset:1,next_offset:null},{block:1,blocks:2,text:'🌍',offset:0,next_offset:null}]);
 assert.deepEqual(await f.report(one('original-reference',base)),{texts:['аб','🌍'],bytes:8,pages:3});
 assert.deepEqual(calls.map(a=>[a.block,a.offset]),[[0,0],[0,1],[1,0]]);
});
for(const [label,a,b] of [
 ['Малая квота проверяется до первого запроса',ref,{maxBytes:m.bytes-1}],
 ['Нулевая квота страниц отклоняется заранее',ref,{maxPages:0}],
 ['Не использовать текст как ссылку на архив',{content:[{type:'text',text:id}]}],
 ['Не открывать внешнюю ссылку',{content:[{type:'resource_link',name:'native-js-report-reference.json',uri:'https://invalid.invalid'}]}],
 ['Не путать неполное описание архива со старым текстовым форматом',one('report-reference',base)],
 ['Отклонить ссылку на неизвестную версию',one('report-reference',{...m,format:'v9'})],
 ['Обрыв до начала чтения',one('report-reference',{...m,offset:4})],
 ['Отвергнуть подмену номера отчёта идентификатором процесса',one('report-reference',{...m,report_id:'job-123'})]
])await test(label,async()=>{
 const {f,calls}=testkit();
 await assert.rejects(f.report(a,b));assert.equal(calls.length,0);
});
for(const [label,delta] of [
 ['Пропущен следующий курсор',{next_offset:undefined}],
 ['Повтор курсора',{next_offset:0}],
 ['Завершение до последнего байта',{next_offset:null}],
 ['Пропущено начало',{offset:1}],
 ['Подмена блока',{block:1}],
 ['Подмена числа частей',{blocks:2}],
 ['Изменён размер',{total:m.bytes+1}],
 ['Изменена контрольная сумма в описании страницы',{sha256:'a'.repeat(64)}],
 ['Разрыв по границе UTF-8',{next_offset:n}],
 ['Пустая промежуточная часть',{text:''}],
 ['Ошибка MCP не превращается в пустой текст',{isError:true,content:[{type:'text',text:'Ошибка файла'}]}]
])await test(label,async()=>{
 const {f,calls}=testkit([{...pages[0],...delta},pages[1]]);
 await assert.rejects(f.report(ref));assert.equal(calls.length,1);
});
await test('Ограничение числа вызовов не допускает скрытого продолжения',async()=>{
 const {f,calls}=testkit();
 await assert.rejects(f.report(ref,{maxPages:1}));assert.equal(calls.length,1);
});
const failed=results.filter(r=>!r.ok);
if(process.argv[3])await writeFile(process.argv[3],JSON.stringify({results},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({total:results.length,failed}));
if(failed.length)process.exitCode=1;
