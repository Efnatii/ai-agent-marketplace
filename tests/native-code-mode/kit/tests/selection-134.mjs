// Metadata can resolve a task, not replace an explicit Native operation.
import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {mkdtemp,mkdir,realpath,readdir,readFile,writeFile,rm} from 'node:fs/promises';
import {basename,dirname,join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
const plug=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...rest]=await readdir(join(plug,'native-releases'));
assert.equal(rest.length,0);
const url=name=>pathToFileURL(join(plug,'native-releases',tag,name));
const {workbench}=await import(url('native-workbench.mjs'));
const {searchPackages}=await import(url('native-package-catalog.mjs'));
const title='Проверить доступность средства';
async function clean(t){
 const parent=await realpath(tmpdir());
 const root=await mkdtemp(join(parent,'native-selection-'));
 assert.equal(dirname(root),parent);
 t.after(async()=>{
   assert.equal(await realpath(root),root);
   assert.ok(basename(root).startsWith('native-selection-'));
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

const {taskPlan,environmentAdvice}=await import(url('native-task-choices.mjs'));
const {createValueStore}=await import(url('native-shared-values.mjs'));
const scenarios=JSON.parse(await readFile(new URL('./decimal-queries-134.json',import.meta.url)));
const money=scenarios.filter(([,want])=>want==='decimal.js');
test('Точные десятичные вычисления. Рекомендация не требует названия пакета',async t=>{
 const {put,help}=await clean(t);
 for(const [name,version] of [['decimal.js','10.6.0'],['typescript','5.9.3']])
   await put('bun/node_modules/'+name+'/package.json',{name,version,main:'index.js'});
 assert.equal(money.length,10);
 for(const [q,want,lang] of scenarios){
   const {selection:s,proposal}=await help(q,lang);
   assert.equal(s?.name??s?.language,want,q);
   assert.equal(s.language,lang);assert(!proposal);
   if(want==='decimal.js'){
     assert.equal(s.version,'10.6.0');assert.match(s.usage,/decimal\.js/);
     if(/TypeScript/i.test(q))assert.equal(s.source_type,'typescript');
   }
 }
});
test('Отсутствующая библиотека. Отдельное предложение и проверка после установки',async t=>{
 const {root,put,help,cat}=await clean(t);
 const result=await help(money[0][0],'bun');
 assert(!result.selection);
 assert.equal(result.proposal?.name,'decimal.js');
 assert.equal(result.proposal.language,'bun');
 assert.equal(result.proposal.source_type,'typescript');
 assert.ok(result.proposal.next.catalog.manager);
 assert.deepEqual(await readdir(root),[]);
 await writeFile(join(root,'packages.mjs'),await readFile(join(plug,'packages/native/packages.mjs')));
 const x=await cat('decimal.js','bun',{manager:true});
 assert.equal(x.total,0);assert.equal(x.manager,join(root,'packages.mjs'));
 assert(!x.proposal.next);assert.deepEqual(x.proposal.verify.catalog,{query:'decimal.js',language:'bun'});
 assert.match(x.proposal.verify.advice,/Bun.resolveSync/);
 assert.deepEqual(await readdir(root),['packages.mjs']);
 await put('bun/node_modules/decimal.js/package.json',{name:'decimal.js',version:'10.6.0',main:'decimal.js'});
 const found=await cat(x.proposal.verify.catalog.query,x.proposal.verify.catalog.language);
 assert.equal(found.total,1);assert(!found.proposal);
 const after=await help(money[0][0],'bun');
 assert.equal(after.selection?.version,'10.6.0');assert(!after.proposal);
 assert.match(after.input,/import.meta/);
});
test('Явное ограничение среды, установка запрещена либо назван путь',async t=>{
 const {help,put}=await clean(t);
 for (const suffix of [' без установки',' без decimal.js',' без сторонних библиотек',' https://example.invalid/decimal.js',' C:\\projects\\decimal.js'])
   assert.equal((await help(money[0][0]+suffix,'bun')).proposal,undefined,suffix);
 await put('bun/node_modules/decimal.js/package.json',{name:'decimal.js',version:'10.6.0'});
 for(const [q,lang] of [['Точная десятичная арифметика','python'],['Точная десятичная арифметика без decimal.js','bun'],['Точная десятичная арифметика без внешних библиотек','bun']]){
   const d=await help(q,lang);
   assert.notEqual(d.selection?.name,'decimal.js');assert.notEqual(d.proposal?.name,'decimal.js');
 }
});
test('Формат числа, проверка типов и простая сумма не вызывают установку decimal.js',()=>{
 for(const q of ['Форматирование десятичных знаков с точным разделителем','Преобразовать запись в десятичную систему счисления','decimal separator for price formatting','Исправить ошибки типов TypeScript в вычислении десятичной суммы','Сумма 5 целых чисел','Точное округление координат пикселей','Check decimal precision type-check in TypeScript'])
   assert(!taskPlan(q).scope.has('decimal.js'),q);
 for(const q of ['Округлить денежные суммы','Округление стоимости в смете','Округлить до копейки','точное округление','exact rounding of cents','Округлить дробные цены'])
   assert(taskPlan(q).scope.has('decimal.js'),q);
});
test('Подсказки версий и импорта зависят от среды и реально найденного пакета',async t=>{
 const {put,help}=await clean(t);
 await put('node/node_modules/papaparse/package.json',{name:'papaparse',version:'5.7.2',main:'papaparse.js'});
 const d=await help('papaparse','node');
 assert.equal(d.selection?.name,'papaparse');assert.match(d.input,/createRequire/);
 const ps={kind:'library',name:'ImportExcel',language:'powershell',version:'7.8.10'};
 assert.match(environmentAdvice(ps),/EPPlus\.dll/);
 for(const pick of [{...ps,kind:'runtime'},{...ps,name:'Other'},{...ps,version:undefined},{...ps,language:'python'}])assert.equal(environmentAdvice(pick),'');
});
for(const [language,script_path,call] of [
 ['python',undefined,'native_send(value)'],['node',undefined,'nativeSend(value)'],['bun',undefined,'nativeSend(value)'],
 ['powershell',undefined,'$NativeExport = $value'],['powershell','task.ps1','$global:NativeExport = $value']
]) test('Незаполненный save_as. Подсказка без повтора и без записи · '+language+(script_path?' script':''),()=>{
 const values=createValueStore(),args={language,save_as:'sample',...(script_path&&{script_path})};
 const p=values.prepare('scope','chat',args);
 assert.throws(()=>p.finish(),e=>e.message.includes(call)&&e.message.includes('transfer.saved')&&e.message.includes('Данные не изменены'));
 assert.doesNotThrow(()=>values.prepare('scope','chat',args));
 assert.throws(()=>values.prepare('scope','chat',{load_values:['sample']}));
});

const {attachJobOutputView,codeBlock,historyResultBytes}=await import(url('native-raw-view.mjs'));
test('В отказе Report нет служебной разметки. Код, диагностика, статус, ссылки и оригинал сохранены',()=>{
 for(const lang of ['powershell','python','typescript','javascript']){
  const code='throw "Нет позиции QF5"\n# '+String.fromCharCode(96).repeat(3)+'\nпример';
  const src=codeBlock(code,lang), diag='Нет позиции QF5\n\nСеанс · код 1';
  const receipt={type:'resource_link',uri:'native://test/receipt'};
  const out={isError:true,content:[{type:'text',text:src+'\n\n'+diag},receipt],_meta:{'scope':'test'}};
  const detail={stderr:{text:'Нет позиции QF5'}};
  attachJobOutputView(out,{combined:true,source:true},detail,'Сеанс','Проверить QF5');
  assert.equal(out.content[0].text,'Код · '+lang+'\n'+code+'\n\nОшибка\n'+diag);
  assert.equal(out.content[1],receipt);
  assert.equal(out.isError,true);assert.equal(out._meta.scope,'test');
  assert.equal(out._meta['native-execution/job-output'].sourceText,src);
  assert.equal(out._meta['native-execution/output'],detail);
  assert.equal(out._meta['native-execution/is-error'],true);
 }
});
test('Нет изменений RAW View, успеха, потока, длинного исходника и записи на границе размера',()=>{
 for(const [err,combined,source,size,tail] of [[true,false,true,7,5],[false,true,true,8,4],[true,true,false,3,8],[true,true,true,8200,6],[true,true,true,7600,54900]]){
  const s=codeBlock('x'.repeat(size),'python')+'\n\n'+'b'.repeat(tail);
  const v={isError:err,content:[{type:'text',text:s}]};
  attachJobOutputView(v,{combined,source},{status:'abc'},'test','Проверить границу');
  assert.equal(v.content[0].text,s);
  assert(Buffer.byteLength(JSON.stringify(v))<historyResultBytes);
 }
});
