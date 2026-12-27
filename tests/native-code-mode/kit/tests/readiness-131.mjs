// Installed state, an available distribution and permission to run it are separate.
import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {mkdtemp,mkdir,realpath,readdir,readFile,writeFile,rm,rename} from 'node:fs/promises';
import {basename,dirname,join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const plug=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...rest]=await readdir(join(plug,'native-releases'));
assert.equal(rest.length,0);
const url=name=>pathToFileURL(join(plug,'native-releases',tag,name));
const {workbench}=await import(url('native-workbench.mjs'));
const {createFlow}=await import(url('native-flow.mjs'));
const {searchPackages,catalogReply}=await import(url('native-package-catalog.mjs'));
const source=join(plug,'packages/native/analysis');
const lock=JSON.parse(await readFile(join(source,'analysis.lock.json')));
const tree=JSON.parse(await readFile(join(source,'package-lock.json.lock')));
const title='Проверить доступность средства';
async function clean(t){
 const parent=await realpath(tmpdir());
 const root=await mkdtemp(join(parent,'native-offers-'));
 assert.equal(dirname(root),parent);
 t.after(async()=>{
   assert.equal(await realpath(root),root);
   assert.ok(basename(root).startsWith('native-offers-'));
   await rm(root,{recursive:true,force:true});
 });
 const lookup=async(query,language,opts={})=>{
  const arg={op:'help',title,inputs:{query,...(language?{language}:{})},output_format:'raw',...opts};
  return (await workbench(arg,{packages:{root},auth:{}})).result;
 };
 const help=async(...args)=>(await lookup(...args)).structuredContent;
 const cat=async(query,language,opts={})=>(await searchPackages(root,{catalog:{query,language,...opts}})).data;
 const put=async(name,obj)=>{
   const p=join(root,name);
   await mkdir(dirname(p),{recursive:true});
   await writeFile(p,JSON.stringify(obj));
 };
 return {root,lookup,help,cat,put};
}
const probes=[
 ['python','openpyxl','Сохранить стили и формулы в XLSX'],
 ['node','papaparse','Проверить разделители CSV с переносами внутри кавычек'],
 ['typescript','decimal.js','Десятичное округление денежных сумм'],
 ['powershell','ImportExcel','Узнать имена листов Excel'],
 ['python','networkx','Кратчайший путь и компоненты связности графа'],
 ['python','rapidfuzz','Подобрать названия позиций с опечаткой'],
 ['node','@babel/parser','Синтаксическое дерево JavaScript с JSX'],
 ['powershell','powershell-yaml','Разобрать вложенные поля YAML']
];
for(const [language,name,q]of probes){
 test('Неустановленный инструмент имеет проверяемую версию в описи · '+name,async t=>{
  const {root,lookup,help,cat}=await clean(t);
  const h=await help(q,language);
  assert.equal(h.selection,undefined);
  const x=h.proposal;
  assert.equal(x?.kind,'install');assert.equal(x.state,'not_found');
  assert.equal(x.language,language==='typescript'?'bun':language);
  assert.equal(x.name,name);assert.equal(x.skill,'$native-install');
  assert.equal(x.source,'distribution-lock');
  assert.deepEqual(x.next,{catalog:{query:name,language:x.language,manager:true}});
  assert.deepEqual(Object.keys(x.next),['catalog']);
  if(language==='typescript')assert.equal(x.source_type,'typescript');
  const record=language==='python'?lock.python[name]:language==='powershell'?lock.powershell[name]:tree.packages['node_modules/'+name];
  assert.equal(x.version,record.version);
  assert.equal(x.integrity,record.integrity??'sha256:'+record.sha256);
  const a=await cat(name,language);
  assert.deepEqual(a.items,[]);assert.equal(a.total,0);assert.equal(a.next_offset,null);
  assert.equal(a.proposal.name,x.name);assert.equal(a.proposal.version,x.version);
  const body=await lookup(q,language,{output_format:'report'});
  assert.match(body.content[0].text,/В каталоге совпадений нет/);
  assert.ok(body.content[0].text.includes(name));
  assert.match(body.content[0].text,/manager=true/u);
  assert.doesNotMatch(body.content[0].text,/[{}]/u);
  assert.equal(body.structuredContent,undefined);
  assert.deepEqual(await readdir(root),[]);
 });
}
test('Пустой каталог, запреты, системные сценарии и неизвестные имена ничего не устанавливают',async t=>{
 const {root,help,cat}=await clean(t);
 for(const q of ['без внешних библиотек разобрать CSV','CSV parser without dependencies',
  'Обработать XLSX без установки','Проверить формулы XLSX, не устанавливай модули',
  'Python XLSX, установка запрещена','extract CSV, installed only','no installs, parse CSV',
  'Python XLSX без openpyxl и xlsxwriter, только установленные','Стили XLSX, не ставить модули',
  'PDF только встроенными средствами','Разобрать DWG вместе с XLSX','Данные https://example.org/openpyxl',
  'file:./rapidfuzz','openpyxlxx','нужна библиотека harmless-nonexistent-213419','сумма двух целых чисел']){
   assert.equal((await help(q)).proposal,undefined,q);
   assert.equal((await cat(q)).proposal,undefined,q);
 }
 assert.equal((await cat('',undefined)).proposal,undefined);
 assert.equal((await cat('CSV','program')).proposal,undefined);
 assert.equal((await cat('openpyxl','powershell')).proposal,undefined);
 assert.equal((await cat('openpyxl','python',{offset:1})).proposal,undefined);
 assert.equal((await cat('CSV','node')).proposal.name,'papaparse');
 assert.deepEqual(await readdir(root),[]);
});
test('Справка принимает однозначный язык как фильтр, конфликт и смешанный код отвергаются',async t=>{
 const {help}=await clean(t);
 const q='decimal.js версия';
 assert.equal((await help(q,undefined,{language:'bun'})).proposal.language,'bun');
 assert.equal((await help(q,'bun',{language:'typescript'})).proposal.name,'decimal.js');
 await assert.rejects(help(q,'python',{language:'bun'}));
 await assert.rejects(help(q,'python',{language:'python',code:'print(21)'}));
 await assert.rejects(help(q,undefined,{language:'auto'}));
 await assert.rejects(help(q,'python',{language:'python',job_id:'123'}));
 await assert.rejects(help(q,'python',{language:'python',op:'doctor'}));
});
test('Несовпадения и предложения не замещают найденный объект в пакетном поиске',async t=>{
 const {root,put}=await clean(t);
 await put('node/package.json',{dependencies:{papaparse:'5.7.2'}});
 await put('node/node_modules/papaparse/package.json',{name:'papaparse',version:'5.7.2'});
 const result=await catalogReply({root},{title,catalog:{queries:['papaparse','decimal.js','zzzwxyz'],language:'node'},output_format:'raw'},()=>{});
 const [a,b,c]=result.structuredContent.results;
 assert.equal(a.items[0].version,'5.7.2');assert.equal(a.proposal,undefined);
 assert.equal(b.proposal.name,'decimal.js');assert.equal(b.total,0);
 assert.deepEqual(c.items,[]);assert.equal(c.proposal,undefined);
 assert.equal(b.manager,undefined);
});
test('Нельзя получить менеджер подменой файла',async t=>{
 const {root,put,cat}=await clean(t);
 await put('packages.mjs',{text:'invalid'});
 await assert.rejects(cat('openpyxl','python',{manager:true}),/отличается/);
 const response=await catalogReply({root},{title,catalog:{query:'openpyxl'}},()=>{throw Error('denied')});
 assert.ok(response.isError);assert.equal(response.structuredContent,undefined);
});
test('Подбор в Code Mode не даёт полномочия на установку и различает удаление и повторный импорт',async t=>{
 const {root,help,put}=await clean(t);
 let runs=0;
 const f=createFlow({mcp__native_js__js:async a=>{
  if(a.op==='help')return {content:[],structuredContent:await help(a.inputs.query,a.inputs.language)};
  runs++;return {content:[{type:'text',text:'ok'}]};
 }});
 const q='Разобрать CSV с заголовками в Node';
 const choice=await f.choose(q);
 assert.equal(choice.kind,'install');assert.equal(choice.name,'papaparse');assert.equal(choice.key,undefined);
 const branches={'node/papaparse':{code:'trusted',version:'5.7.2'},install:{code:'not allowed'},undefined:{code:'not allowed'}};
 await assert.rejects(f.auto(q,branches));assert.equal(runs,0);
 await put('node/package.json',{dependencies:{papaparse:'5.7.2'}});
 const spec='node/node_modules/papaparse/package.json';
 await put(spec,{name:'papaparse',version:'5.7.2',scripts:{install:'not a command'}});
 assert.equal((await f.auto(q,branches)).choice.key,'node/papaparse');
 assert.equal(runs,1);
 await put(spec,{name:'papaparse',version:'5.7.3'});
 await assert.rejects(f.auto(q,branches),/верси/);
 await rename(join(root,spec),join(root,'parked.json'));
 assert.equal((await f.choose(q)).kind,'install');assert.equal(runs,1);
});
test('Отпечаток и версия переносимой библиотеки Code Mode совпадают с исполняемым кодом',async()=>{
 const expected=(await readFile(url('flow.sha256'),'utf8')).trim();
 const actual=createHash('sha256').update('('+createFlow.toString()+')').digest('hex');
 assert.equal(actual,expected);
});

const {normalizeNodeInvocation}=await import(url('native-inline-routing.mjs'));
const catRequest=(args,name='js')=>({method:'tools/call',id:73,params:{name,arguments:args,_meta:{progressToken:109}}});
test('Поисковые запросы, записанные разными способами, сохраняют фильтр и идентификатор',async t=>{
 const {root}=await clean(t);
 const catalog={query:'openpyxl',language:'python',manager:true};
 const options={title,output_format:'raw',language:'python'};
 const expected=catRequest({...options,catalog});
 await writeFile(join(root,'packages.mjs'),await readFile(join(plug,'packages/native/packages.mjs')));
 for(const arg of [{op:'catalog',inputs:catalog},{op:'catalog',catalog},{inputs:{catalog}},{op:'catalog',inputs:{catalog}}]){
  const req=normalizeNodeInvocation(catRequest({...options,...arg}));
  assert.deepEqual(req,expected);
  const {data,text}=await searchPackages(root,req.params.arguments);
  assert.equal(data.manager,join(root,'packages.mjs'));
  assert.equal(data.proposal.name,'openpyxl');
  assert.equal(data.proposal.next,undefined);
  assert.match(text,/script_path/);assert.doesNotMatch(text,/manager=true/);
 }
});
test('При неоднозначных параметрах поиск не замещает другую операцию',async t=>{
 const {root}=await clean(t);
 const catalog={query:'openpyxl',language:'python'};
 for(const extra of [{code:'bad()'},{script_path:'a.py'},{job_id:'other'},{values:{}},{edit:{}},{inputs:{query:'a'}},{op:'help'},{op:'profile'}]){
   const req=catRequest({title,op:'catalog',catalog,...extra});
   assert.equal(normalizeNodeInvocation(req),req);
   await assert.rejects(searchPackages(root,req.params.arguments));
 }
 for(const req of [catRequest({title,op:'catalog',catalog},'exec_wait'),catRequest({title,inputs:{catalog,foo:1}}),
     catRequest({title,inputs:{catalog:{manager:true}}}),catRequest({title,op:'catalog',inputs:null})])
   assert.equal(normalizeNodeInvocation(req),req);
 const mixed=normalizeNodeInvocation(catRequest({title,op:'catalog',catalog,language:'node'}));
 await assert.rejects(searchPackages(root,mixed.params.arguments),/одну среду/);
 const foreign=normalizeNodeInvocation(catRequest({title,op:'catalog',inputs:{catalog:{...catalog,code:'bad()'}}}));
 await assert.rejects(searchPackages(root,foreign.params.arguments),/Передайте объект catalog/);
 assert.deepEqual(await readdir(root),[]);
});

function availableFlow(mode){
 const actions=[];
 let ready=false;
 const digest='a'.repeat(64);
 const approved=Object.freeze({language:'python',name:'openpyxl',version:'3.1.5',integrity:'sha256:'+digest,archive:'C:\\Offline Folder\\book.whl'});
 const {archive,...ref}=approved;
 const proposal={kind:'install',source:'distribution-lock',state:'not_found',...ref};
 const manager='C:\\Native\\packages.mjs';
 const flow=createFlow({mcp__native_js__js:async args=>{
   actions.push(args);
   const ok=structuredContent=>({content:[],structuredContent});
   if(args.op==='help')return ok(ready?{selection:{kind:'library',...ref}}:{proposal});
   if(args.catalog){
     const pin=mode==='stale'?{...proposal,version:'0.0.0'}:proposal;
     return ok({items:[],total:0,proposal:pin,manager:mode==='other'?'C:\\tmp\\other.mjs':manager});
   }
   if(args.code){
     assert.equal(args.language,'node');
     assert.equal(args.mode,'isolated');
     assert.match(args.code,/createReadStream/);
     return ok({state:'completed',exit_code:0,stdout:{text:mode==='different'?'b'.repeat(64):digest}});
   }
   assert.deepEqual(args.args,['add','python',approved.archive]);
   assert.equal(args.mode,'isolated');
   assert.equal(args.script_path,manager);
   assert.ok(!Object.hasOwn(args,'language'));
   if(mode==='denied')return ok({state:'failed',exit_code:13,error:'denied'});
   if(mode!=='absent')ready=true;
   return ok({state:'completed',exit_code:0});
 }});
 return {approved,flow,actions};
}
test('Подбор до установки и одна установка при двух одновременных запросах',async()=>{
 const {flow,actions,approved}=availableFlow();
 const q='Стили XLSX';
 const only=await flow.ensure(q);
 assert.equal(only.installed,false);assert.equal(only.choice.kind,'install');
 assert.equal(actions.length,1);
 const outcomes=await Promise.all([flow.ensure(q,{approved}),flow.ensure(q,{approved})]);
 for(const x of outcomes)assert.equal(x.choice.key,'python/openpyxl');
 const again=await flow.ensure(q,{approved});
 assert.equal(again.installed,false);assert.equal(again.choice.key,'python/openpyxl');
 for(const k of ['code','catalog','script_path'])assert.equal(actions.filter(x=>x[k]).length,1);
});
test('Разрешение привязано к конкретному архиву, версии и среде',async()=>{
 const {flow,actions,approved}=availableFlow();
 for(const diff of [{name:'other'},{version:'3'},{language:'node'},{integrity:'bad'},{archive:'https://domain.invalid/a.whl'},
    {archive:'C:\\..\\test.whl'},{archive:'\\\\server\\p.whl'},{archive:'x.whl'},{archive:'C:\\d\\a.tgz'},{archive:'C:\\d:x.whl'}])
    await assert.rejects(flow.ensure('q',{approved:{...approved,...diff}}),/не совпадают/);
 assert.equal(actions.some(x=>x.catalog||x.script_path||x.code),false);
});
for(const [mode,writes] of [['different',0],['other',0],['stale',0],['absent',1],['denied',1]]){
 test('Отказ останавливает установку без автоматического повтора · '+mode,async()=>{
   const {flow,actions,approved}=availableFlow(mode);
   await assert.rejects(flow.ensure('q',{approved}));
   assert.equal(actions.filter(x=>x.script_path).length,writes);
 });
}
