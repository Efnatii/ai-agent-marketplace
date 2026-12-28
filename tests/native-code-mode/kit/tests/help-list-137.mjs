import {test} from 'node:test';
import assert from 'node:assert/strict';
import {promises as fs} from 'node:fs';
import {basename,dirname,join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
const base=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...rest]=await fs.readdir(join(base,'native-releases'));
assert.equal(rest.length,0);
const entry=name=>import(pathToFileURL(join(base,'native-releases',tag,name)));
const {workbench}=await entry('native-workbench.mjs');
const app=JSON.parse(await fs.readFile(join(base,'plugin.json'),'utf8'));
const title='Подобрать средства по задачам';
const original='кратчайший путь граф, PSScriptAnalyzer запрет алиасов, Node windows-1251, Bun TypeScript ZIP в памяти';
const queries=original.split(', ');
const want=['networkx','PSScriptAnalyzer','iconv-lite','fflate'];
const call=async(root,inputs,extra={})=>(await workbench({op:'help',inputs,title,output_format:'raw',...extra},{packages:{root},auth:{}})).result;
const lookup=async(root,inputs)=>(await call(root,inputs)).structuredContent;
async function temporary(t,full=true){
 const top=await fs.realpath(tmpdir()),root=await fs.mkdtemp(join(top,'native-list-'));
 assert.equal(dirname(await fs.realpath(root)),top);
 t.after(async()=>{
  assert.equal(await fs.realpath(root),root);
  assert.ok(basename(root).startsWith('native-list-')&&dirname(root)===top);
  await fs.rm(root,{recursive:true,force:true});
 });
 async function file(name,data=''){
   const p=join(root,name);
   assert.equal(p.slice(0,root.length),root);
   await fs.mkdir(dirname(p),{recursive:true});
   await fs.writeFile(p,data,{flag:'wx'});
 }
 const add=(lang,name,v='1.0.0')=>file(lang+'/node_modules/'+name+'/package.json',JSON.stringify({name,version:v}));
 if(full){
  for(const name of ['networkx','openpyxl','rapidfuzz']){
    await file('python/Lib/site-packages/'+name+'-2.0.dist-info/METADATA','Name: '+name+'\nVersion: 2.0\n');
    await file('python/Lib/site-packages/'+name+'/__init__.py',"raise RuntimeError('Discovery must not import packages')");
  }
  for(const l of ['node','bun'])for(const n of ['decimal.js','fflate','iconv-lite','papaparse','ajv'])await add(l,n);
  await file('powershell/Modules/PSScriptAnalyzer/1.25.0/PSScriptAnalyzer.psd1');
 }
 return {root,file,add};
}
test('01 · a compound intent from a real agent keeps the primary decision and supplies all four results',async t=>{
 const {root}=await temporary(t);
 const data=await lookup(root,{query:original});
 assert.equal(data.version,app.version);
 assert.equal(data.separated,true);
 assert.equal(data.selection.name,'PSScriptAnalyzer');
 assert.deepEqual(data.results.map(r=>r.selection.name),want);
 assert.deepEqual(data.results.map(r=>r.selection.language),['python','powershell','node','bun']);
 assert.equal(data.results.at(-1).selection.source_type,'typescript');
});
test('02 · an explicit list and four individual lookups resolve to the same installed metadata',async t=>{
 const {root}=await temporary(t);
 const input=Object.freeze({queries:Object.freeze(queries.slice())});
 const many=await lookup(root,input);
 assert.equal(many.selection,undefined);
 for(const [i,query]of queries.entries()){
  assert.deepEqual(many.results[i].selection,(await lookup(root,{query})).selection);
  assert.equal(many.results[i].selection.name,want[i]);
 }
});
test('03 · maximum twelve, duplicate inputs, and a language per row',async t=>{
 const {root}=await temporary(t);
 const source=Array.from({length:12},(_,n)=>({language:['node','bun','ts'][n%3],query:'Распаковать ZIP в памяти'}));
 const data=await lookup(root,{queries:source});
 assert.equal(data.results.length,12);
 data.results.forEach(({selection:s},i)=>{
  assert.equal(s.name,'fflate');
  assert.equal(s.language,i%3?'bun':'node');
  assert.equal(s.source_type,i%3===2?'typescript':undefined);
 });
});
test('04 · no inferred splitting for exclusions, ordinary prose, alternative tools or a filtered task',async t=>{
 const {root}=await temporary(t);
 for(const v of [
  {query:'Найти кратчайший путь, проверить соединения, сохранить таблицу'},
  {query:original,language:'bun'},{query:'Без Python, '+original},{query:'только Node, '+original},
  {query:'Использовать Node или Bun, '+original},{query:'Кодировка Node, Bun ZIP, 1,35'},
  {query:'A, B, C, D'},{query:'Bun распаковать ZIP в памяти, Node Windows-1251'},
  {query:'CLI --arg "Node windows-1251, Bun zip в памяти, кратчайший путь граф"'},
  {query:'Управление правами, Node: путь C:\\tmp, Bun в памяти'},
  {query:'Шаги '+original+', затем Node граф'}
 ])assert.equal((await lookup(root,v)).results,undefined,v.query);
});
test('05 · a runtime excluded in prose cannot become the recommendation',async t=>{
 const {root}=await temporary(t);
 const items=['Не использовать Python, проверить связность без библиотек','Не используй Node для расчёта без библиотек','Do not use Bun, avoid libraries'];
 const d=await lookup(root,{queries:items});
 d.results.forEach((row,i)=>assert.notEqual(row.selection?.language,['python','node','bun'][i]));
});
test('06 · missing module, restored module and mixed choices remain distinct',async t=>{
 const {root,add}=await temporary(t,false);
 const inputs={queries:[{query:'распаковать ZIP в памяти',language:'bun'},'table.diff','Выполнить вычисление Julia','zxwqy-882-xxwq']};
 const before=await lookup(root,inputs);
 assert.equal(before.results[0].selection,undefined);
 assert.equal(before.results[0].proposal?.name,'fflate');
 assert.ok(before.results[1].operations?.['table.diff']);
 assert.equal(before.results[2].selection?.language,'julia');
 assert.equal(before.results[3].found,false);
 const check=await lookup(root,{queries:['missing values in the table']});
 assert.equal(check.results[0].selection?.op??Object.keys(check.results[0].operations)[0],'table.check');
 await add('bun','fflate','3.2.1');
 const now=await lookup(root,inputs);
 assert.equal(now.results[0].proposal,undefined);
 assert.equal(now.results[0].selection?.version,'3.2.1');
 assert.deepEqual(now.results.slice(1),before.results.slice(1));
});
test('07 · report and raw_view keep the title and one numbered block per task',async t=>{
 const {root}=await temporary(t);
 for(const output_format of ['report','raw_view']){
  const reply=await call(root,{queries},{output_format});
  assert.equal(reply._meta['native-execution/title'],title);
  assert.equal(reply.structuredContent,undefined);
  const body=reply.content[0].text;
  assert.equal(reply.content.length,1);
  assert.deepEqual([...body.matchAll(/^(\d+)\. /gm)].map(v=>v[1]),['1','2','3','4']);
  for(const word of want)assert.ok(body.includes(word));
  assert.doesNotMatch(body,/structuredContent|undefined|\[object Object\]/);
 }
});
test('08 · reject malformed input, mixed execution and oversized batches before the first scan',async t=>{
 const {root}=await temporary(t);
 const original=fs.readdir;let scans=0;
 fs.readdir=async(...args)=>{scans++;return original(...args)};
 try{
  for(const value of [[],null,'query',Array(2),[{}],['a',{query:null}],[1],[' '],['1\n2'],['а'.repeat(257)],['a'.repeat(2),{query:'test',language:'invalid'}],Array(13).fill('X'),[{query:'ok',code:'test'}],[{query:'q',language:[]}],[{query:'q',topic:'table'}]]){
   await assert.rejects(call(root,{queries:value}));
  }
  for(const p of [{query:'1'},{action:'table.check'},{language:'bun'},{budget:12},{nativeLabControl:'test'}])await assert.rejects(call(root,{queries,...p}));
  for(const p of [{code:'print(1)'},{language:'python'},{script_path:'test.py'},{catalog:{query:'foo'}}])await assert.rejects(call(root,{queries},p));
  assert.equal(scans,0);
 } finally{fs.readdir=original}
});
test('09 · actual directory reads do not multiply with a dozen requests',async t=>{
 const {root}=await temporary(t);
 const original=fs.readdir;const scans=new Map();
 fs.readdir=async(p,...args)=>{scans.set(String(p),1+(scans.get(String(p))||0));return original(p,...args)};
 try{
  const res=await lookup(root,{queries:[...queries,...queries,...queries]});
  assert.equal(res.results.length,12);
  assert.ok(scans.size>=4);
  for(const path of ['node/node_modules','bun/node_modules','python/Lib/site-packages','powershell/Modules'])
    assert.equal(scans.get(join(root,path)),1,path);
 }finally{fs.readdir=original}
});
test('10 · service calls and ordinary file edits keep their native route',async t=>{
 const {root}=await temporary(t);
 const queries=['Исправить две строки файла через apply_patch','Вызвать один инструмент сервиса MCP','Параллельно прочитать данные из двух MCP','Запустить файл report.py через script_path','Дождаться задачи по job_id'];
 const reply=await lookup(root,{queries});
 assert.equal(reply.results[0].hostTool,'apply_patch');
 assert.equal(reply.results[1].route,'service_mcp');
 assert.equal(reply.results[2].route,'code_mode');
 assert.equal(reply.results[3].field.name,'script_path');
 assert.equal(reply.results[4].field.name,'job_id');
 for(const [i,query] of queries.entries()){
  const single=await lookup(root,{query});
  const k=['hostTool','route','field','selection'].find(f=>single[f]);
  assert.ok(k,query);
  assert.deepEqual(reply.results[i][k],single[k],query);
 }
});
test('11 · no reclassification of zip codes, encrypted archives, gzip or OS names',async t=>{
 const {root}=await temporary(t);
 const samples=['Bun почтовый индекс ZIP','Node zip code','Bun распаковка ZIP с паролем','Node unzip encrypted ZIP','Node gzip в памяти','Node Windows 11','Bun gzip archives'];
 const list=await lookup(root,{queries:samples});
 assert.ok(!list.results.some(x=>['fflate','iconv-lite'].includes(x.selection?.name)));
});
test('12 · no leaking a package preference between unrelated simultaneous lookups',async t=>{
 const left=await temporary(t),right=await temporary(t,false);
 const items=[{query:'Bun TypeScript ZIP в памяти'},'Выполнить программу C#','table.check'];
 const replies=await Promise.all([left,right,left,right].map(({root})=>lookup(root,{queries:items})));
 assert.deepEqual(replies.map(v=>!!v.results[0].selection?.version),[true,false,true,false]);
});
