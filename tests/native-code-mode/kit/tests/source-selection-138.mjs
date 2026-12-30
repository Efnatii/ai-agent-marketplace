import {test} from 'node:test';
import assert from 'node:assert/strict';
import {join,resolve} from 'node:path';
import {readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const root=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...extra]=await readdir(join(root,'native-releases'));
assert.equal(extra.length,0);
const entry=x=>import(pathToFileURL(join(root,'native-releases',tag,x)));
const {workbench}=await entry('native-workbench.mjs');
const {findField}=await entry('native-operation-help.mjs');
const context={packages:{root},auth:{cwd:'C:\\works',state:{permissionProfile:{type:'disabled'}}}};
const builtin="Проверить единицы в таблице по ключу";
const ask=async(inputs,format='raw',inspectEnvironment)=>(
  await workbench({op:'help',inputs,output_format:format,title:'Выбор действия'},{...context,inspectEnvironment})
).result;
for(const s of ['Сохрани исходник','запишите код в каталог','записать скрипт','выполнить код с сохранением файла','экспорт исходника','Save script','запись исходного кода на диск']){
 test('Сохранение · '+s,()=>assert.equal(findField(s)?.name,'save_source'));
}
for(const s of ['скрипт по записям журнала','скрипт со списком записей','запись датчиков в скрипте','читай сохранённый скрипт','скрипт без сохранения','не записывай код','saved script','script to export results','скрипт записи данных']){
 test('Без экспорта · '+s,()=>assert.notEqual(findField(s)?.name,'save_source'));
}
for(const [lang,query] of [['lua','Запустить мой скрипт со списком записей'],['octave','Выполнить скрипт из сохранённых записей'],['rust','Запустить сохранённый скрипт']]){
 test('Выбор языка · '+lang,async()=>{
  const v=await ask({query,language:lang});
  assert.equal(v.structuredContent.selection.language,lang);
  assert.equal(v.structuredContent.field,undefined);
 });
}
for(const format of ['raw','report','raw_view']){
 test('Уже определён способ · '+format,async()=>{
    let scans=0;
    const read=async()=>{scans++;throw Error('Лишняя проверка')};
    const first=await ask({query:builtin},format,read);
    const plain=await ask({query:builtin,project:false},format,read);
    assert.deepEqual(first,plain);
    assert.equal(scans,0);
    if(format==='raw')assert.equal(first.structuredContent.selection.op,'table.check');
    else assert.ok(!first.structuredContent);
 });
}
test('Смешанный пакет сначала проверяет библиотеку проекта один раз',async()=>{
 let n=0;
 const v=await ask({queries:[builtin,'exceljs']},'raw',async(a,r)=>{
   n++;
   assert.equal(r.queries.length,2);
   return {root:a.cwd,environments:[{language:'node',modules:'C:\\works\\node_modules'}],matches:[
    {language:'node',name:'wrong',usage:'wrong'},
    {language:'node',name:'exceljs',version:'1.0.0',usage:'import("exceljs")'}
   ]};
 });
 assert.equal(n,1);
 assert.equal(v.structuredContent.results[0].selection.op,'table.check');
 assert.equal(v.structuredContent.results[1].selection.environment,'project');
});
test('Явный запрос среды сохраняется для встроенного действия',async()=>{
 let n=0;
 const v=await ask({query:builtin,project:true},'raw',async(a,request)=>{
    n++;
    assert.equal(request.root,a.cwd);
    assert.deepEqual(request.queries,[],'a built-in action requires the environment only');
    return {root:a.cwd,environments:[],matches:request.queries.map(()=>null)};
 });
 assert.equal(n,1);
 assert.equal(v.structuredContent.selection.op,'table.check');
 assert.equal(v.structuredContent.project.root,context.auth.cwd);
});
test('В управляемом профиле нет автоматического просмотра',async()=>{
 let observed=false;
 const {result}=await workbench({op:'help',inputs:{query:'yaml'},output_format:'raw'},{
  ...context,auth:{cwd:'C:\\works',state:{permissionProfile:{type:'managed'}}},
  inspectEnvironment(){observed=true;}
 });
 assert.equal(observed,false);
 assert.ok(result.structuredContent);
});
