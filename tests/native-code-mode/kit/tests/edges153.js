// @exec: {"yield_time_ms":60000}
const local=__DEFAULT__,answer=[];
const api='mcp__native_js__';
const action=async (title,args,tool='js')=>{
 const route=api+tool;
 if(typeof tools[route]!=='function')await tools.tool_search({query:'native_js '+tool,limit:3});
 const dedicated=['js_reset','js_add_node_module_dir','native_settings','native_code_mode_view'];
 let r=await tools[route](dedicated.includes(tool)?args:tool==='exec_session_reset'?{title,...args}:{title,output_format:'raw',...args});
 let attempts=0;
 while(tool==='js'&&r.structuredContent?.state==='running'&&!args.job_id&&!args.job_ids&&!args.yield_after_ms&&args.mode!=='detached'&&attempts++<2)
   r=await tools[api+'js']({title:'Дождаться · '+title,output_format:'raw',job_id:r.structuredContent.job_id,wait_total_ms:30000});
 return r;
};
const raw=async(...a)=>{
 const r=await action(...a),z=r?.structuredContent;
 if(r?.isError||z?.exit_code>0||z?.state==='failed')throw Error((z?.stderr?.text??r.content?.[0]?.text??'failed').slice(-180));
 return z;
};
const datum=async(op,inputs,title,session_id)=>{
 const a=await raw(title,{op,inputs,...(session_id&&{session_id})});
 return a?.stdout?JSON.parse(a.stdout.text):a;
};
const same=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
const record=(id,refs,label,got,want)=>answer.push({id,refs,label,ok:same(got,want),got,want});
const run=async(id,refs,label,want,fn)=>{
 try{record(id,refs,label,await fn(),want)}
 catch(e){answer.push({id,refs,label,ok:false,want,error:String(e.message??e).slice(0,164)})}
};
const output=x=>x.stdout.text.trim();
// SCENE snap
Сохранить независимо одноимённые снимки Python и загрузить только свежую версию
await run('S01',[14,16,22,23,24,25,50,74,77],'После остановки первого снимка сменится только второй',[true,2,3,12,17,true],async()=>{
 const common={session_id:'main',language:'python'};
 const first={storage:local.root+'/a',name:'result'},other={storage:local.root+'/b',name:'result'};
 await raw('Установить исходное количество',{...common,code:'qty=8'});
 for(const [k,p] of [first,other].entries())await datum('snapshot.watch',{...p,keys:['qty']},'Отслеживать количество · '+(k+1),'main');
 await raw('Пересчитать обе ведомости',{...common,code:'qty=12'});
 const stopped=await datum('snapshot.unwatch',first,'Остановить первый снимок','main');
 await raw('Пересчитать оставшуюся ведомость',{...common,code:'qty=17'});
 const end=await datum('snapshot.unwatch',other,'Остановить второй снимок','main');
 const results=[];
 for(const p of [first,other]){
    const obj=await datum('object.info',{storage:p.storage,ref:p.name},'Определить последнюю версию');
    const r=await datum('snapshot.load',{storage:p.storage,ref:obj.ref},'Восстановить сохранённую версию');
    results.push([obj.ref.version,r.values.qty]);
 }
 return [stopped.stopped,results[0][0],results[1][0],results[0][1],results[1][1],end.stopped];
});
// SCENE edit
Сохранить ошибочный расчёт, заменить одну строку и экспортировать исправленную версию
await run('S02',[97,98,99,104,105,107],'Сохранение после ошибки, выбор строки и экспорт без исполнения',[true,true,'21',true,1,true,true,true],async()=>{
 const p=local.root+'/calculation.py',begin='n=0\nprint(42//n)';
 const a=await action('Выполнить расчёт с нулевым делителем и сохранить исходник',{language:'python',code_ref:'try0',code:begin,save_source:p});
 const b=await raw('Исправить только знаменатель и повторить расчёт',{code_ref:'try1',edit:{ref:'try0',changes:[{start:1,end:1,text:'n=2'}]},save_source:p});
 const show=await raw('Сверить сохранённый текст',{edit:{action:'show',ref:'try1'}});
 const find=await raw('Найти деление в последней версии',{edit:{action:'find',query:'//',ref:'try1'}});
 const exp=await raw('Сохранить копию без запуска',{edit:{ref:'try1',action:'export'},save_source:local.root+'/copy.py'});
 const guard=await action('Не перезаписывать независимый файл',{edit:{ref:'try1',action:'export'},save_source:local.root+'/protected.py'});
 return [!!a.isError,a.structuredContent?.source_file?.ok,output(b),show.code===begin.replace('n=0','n=2'),find.matches.length,find.matches[0].line===2,!!exp.source_file?.ok||exp.ok===true,!!guard.isError||guard.structuredContent?.source_file?.ok===false];
});
// SCENE pass
Передать данные из Node в Bun, PowerShell и Python с контролем версий и отказом при потере данных
await run('S03',[48,49,50,51,83,84,85,86,87,88,89,92,93,95,96],'Передать ноль, пустую строку и ложь без преобразования, затем удалить только нужную версию',[true,true,true,true],async()=>{
 const value={n:0,flag:false,text:'',items:[null,0]};
 const z=await raw('Передать поля из Node.js',{language:'node',inputs:{data0:value},save_as:'fromJS',code:'nativeSend(nativeValues.data0)'});
 const b=await raw('Проверить типы и передать через TypeScript',{language:'bun',source_type:'typescript',load_versions:{fromJS:z.transfer.saved.version},save_as:'fromTS',code:'const obj: unknown = nativeValues.fromJS; nativeSend(obj);'});
 const ps=await raw('Пропустить поля через PowerShell',{language:'powershell',code:"$NativeExport=$NativeValues['fromTS']",load_values:['fromTS'],save_as:'fromPS'});
 const py=await raw('Сверить типы в Python',{language:'python',code:'z=native_values["fromPS"]\nassert z["flag"] is False and z["text"]=="" and z["items"]==[None,0] and type(z["n"]) is int\nnative_send(z)',load_values:['fromPS'],save_as:'fromPY'});
 const v=py.transfer.saved.version;
 const list=await raw('Проверить версии имеющихся переменных',{values:'list'});
 const r=await raw('Прочитать последнюю переменную',{values:'read',load_versions:{fromPY:v}});
 const drop=await raw('Удалить только свою версию',{values:'drop',save_as:'fromPY',if_version:v});
 const stale=await action('Отклонить повтор снятой ссылки',{values:'read',load_versions:{fromPY:v}});
 return [!!ps.transfer?.saved&&!!b.transfer?.saved,list.values.some(x=>x.name==='fromPY'),Object.keys(value).every(k=>same(value[k],r.values.fromPY[k])),!!stale.isError];
});
// SCENE stream
Не повторять запуск при передаче его потока и чтении последнего диапазона
await run('S04',[94,108,114,116,118,119,120,121,122,124],'Захват точных байтов и независимое чтение диапазона',[true,8,'ABCD1234','1234','BC'],async()=>{
 const j=await action('Запустить фоновый источник тестовых байтов',{language:'python',mode:'isolated',yield_after_ms:1,code:'import sys,time\ntime.sleep(0.4)\nsys.stdout.buffer.write(b"ABCD1234")'});
 const job_id=j.structuredContent.job_id;
 const done=await raw('Получить итог того же запуска',{job_id,wait_total_ms:30000},'exec_wait');
 const save=await raw('Передать восемь байтов без вывода в контекст',{values:'capture',save_as:'bytes53',job_id,stream:'stdout'});
 const got=await raw('Прочитать байты в новой ячейке',{language:'python',load_versions:{bytes53:save.versions.bytes53},code:'print(native_values["bytes53"].decode("ascii"))'});
 const read=async args=>{
   const r=await action('Сверить диапазон исходных байтов',{job_id,stream:'stdout',preview:false,...args},'exec_output');
   const block=r.content.find(x=>x.type==='resource_link'&&x.name==='stdout');
   if(!block)throw Error(r.content?.[0]?.text?.slice(0,120)??'Нет ссылки на поток');
   const chars=s=>String.fromCharCode(...Uint8Array.fromBase64(s));
   return chars(JSON.parse(chars(block.uri.split(',')[1])).base64);
 };
 return [done.state==='completed',save.source.bytes,output(got),await read({tail_bytes:4}),await read({offset:1,limit_bytes:2})];
});
// SCENE meta
Сверить информацию о подключении, среды, библиотеку пакетов и каталог
await run('S05',[1,2,3,4,5,47,63,64,144,145,149],'Пять видов справки и происхождение измерений',[true,true,true,true,true,true,true,true],async()=>{
 const host=ALL_TOOLS.some(x=>x.name===api+'js')||!!(await tools.tool_search({query:'native_js js language python powershell bun code script_path',limit:1})).tools.find(x=>x.name===api+'js');
 const names=['python','node','bun','powershell'];
 const data=await Promise.allSettled([
   datum('api',{},'Сверить пути к функциям'),
   datum('doctor',{languages:names},'Проверить расположение четырёх сред без запуска'),
   datum('kit',{},'Прочитать подпись библиотеки Code Mode'),
   datum('catalog',{language:'node',query:'semver'},'Сверить версию semver в каталоге'),
   datum('help',{query:'semver',language:'node'},'Найти способ запуска semver')]);
 for(const r of data)if(r.status==='rejected')throw r.reason;
 const [a,d,k,c,s]=data.map(r=>r.value);
 const p=await datum('profile',{limit:0,usage:{input_tokens:157}},'Проверить источник счётчика и сводку без подробностей');
 return [host,!!a.packages&&a.flow.endsWith('native-flow.mjs')&&a.tables.endsWith('native-data.mjs'),d.runs_code===false&&names.every(n=>d.languages[n]?.state==='found'),k.sha256===local.pin&&k.version===local.version,c.total===1&&s.selection?.version===c.items[0].version,p.connection.active.version===local.version,p.model?.source==='caller'&&p.model.input_tokens===157,!p.recent?.length&&p.usage.discovery?.calls>=2];
});
// SCENE reset
Проверить доступ к модулю по явному каталогу и адресный сброс сеансов
await run('S06',[48,50,72,74,77,80,81,82,130],'Сброс Python сохраняет вторую ячейку и состояние Node, сброс Node удаляет переменную',[true,true,true,true,true,true,true],async()=>{
 const setup=await action('Добавить тестовый каталог для импорта Node.js',{path:local.root+'/vendor/node_modules'},'js_add_node_module_dir');
 if(setup.isError)throw Error(setup.content?.[0]?.text);
 const node=(code)=>action('Сверить состояние модуля Node.js',{language:'node',code});
 const n=await node('const keep53=(await import("native-local-sample")).triple(14);nodeRepl.write(String(keep53))');
 const py=async(id,code)=>output(await raw('Проверить состояние сеанса '+id,{language:'python',session_id:id,code}));
 await py('one','x=501\nprint(x)');await py('two','x=502\nprint(x)');
 const reset=await action('Остановить только один сеанс Python',{language:'python',session_id:'one'},'exec_session_reset');
 const left=await py('one','print(globals().get("x","empty"))'),right=await py('two','print(x)');
 const str=r=>r.content?.some(b=>b.text?.includes('42'))||r.structuredContent?.stdout?.text?.trim()==='42';
 const ok=await node('nodeRepl.write(String(keep53))');
 const resetN=await action('Сбросить только проверочный Node.js',{},'js_reset');
 const last=await node('nodeRepl.write(typeof keep53)');
 return [str(n),!reset.isError,left==='empty',right==='502',str(ok),!resetN.isError,last.content?.some(x=>x.text?.includes('undefined'))||last.structuredContent?.stdout?.text?.trim()==='undefined'];
});
// SCENE report
Прочитать полный многостраничный отчёт без повторного исполнения кода
await run('S07',[117,122,123,130],'Несколько ссылок, полная строка с Unicode и конечный маркер, код исполнился один раз',[true,true,true,true,true],async()=>{
 const r=await action('Записать в отчёт контрольный текст',{language:'node',code:'let writes53=0;writes53++;nodeRepl.write("Яz🔎".repeat(14500)+"END53");',output_format:'report'});
 const kit=await datum('kit',{},'Получить обработчик страниц с проверенной подписью');
 if(kit.sha256!==local.pin||kit.version!==local.version)throw Error('Изменена библиотека');
 const flow=eval(kit.script)(tools,{catalog:()=>ALL_TOOLS});
 let blocked=false;
 try{await flow.report(r,{maxBytes:64})}catch(e){blocked=String(e).includes('бюджет')}
 const noReads=flow.profile().tools===0;
 const {result,bytes,pages}=await flow.report(r);
 const value=flow.check(result).content.filter(b=>b.type==='text').map(b=>b.text).join('');
 const check=await action('Сверить счётчик отправок',{language:'node',code:'nodeRepl.write(String(writes53))'});
 return [blocked&&noReads,pages>=2&&pages<15&&flow.profile().tools===pages,bytes>101500&&bytes<102000,value.trim()==='Яz🔎'.repeat(14500)+'END53',check.content.some(z=>z.text?.trim()==='1')||check.structuredContent?.stdout?.text?.trim()==='1'];
});
// SCENE queue
Проверить независимое ожидание и отмену отдельного фонового запуска
await run('S08',[76,79,108,109,110,111,112,113,115,146],'Два результата с разными ID, ожидание до первого и до обоих, отмена только своего процесса',[true,true,true,true,true],async()=>{
 const tasks=await Promise.allSettled([
   raw('Выполнить короткий расчёт в отдельном процессе',{language:'python',mode:'detached',timeout_ms:10000,code:'import time\ntime.sleep(.15)\nprint(57)'}),
   raw('Дождаться второго значения в Bun',{language:'bun',mode:'isolated',code:'await Bun.sleep(1200);console.log(62)',yield_after_ms:1})]);
 for(const r of tasks)if(r.status==='rejected')throw r.reason;
 const job_ids=tasks.map(x=>x.value.job_id);
 const any=await raw('Проверить первое из двух готовых значений',{job_ids,wait_for:'any',wait_ms:10000});
 const both=await raw('Получить состояния обоих идентификаторов',{job_ids,wait_for:'all',wait_ms:10000});
 const results=await Promise.allSettled(job_ids.map(job_id=>raw('Проверить значение по идентификатору',{job_id,wait_ms:10})));
 const t=await raw('Начать отменяемое ожидание',{language:'python',mode:'isolated',code:'import time\ntime.sleep(4)',yield_after_ms:1});
 const stop=await action('Отменить только тестовое ожидание',{job_id:t.job_id,action:'cancel',wait_ms:6000},'exec_job');
 return [new Set(job_ids).size===2&&tasks.every(x=>x.value.state==='running'),any.jobs.some(x=>x.state==='completed'),both.jobs.length===2&&both.jobs.every(x=>x.state==='completed'),same(results.map(r=>r.status==='fulfilled'&&output(r.value)),['57','62']),stop.structuredContent?.state==='cancelled'&&!stop.isError];
});
// SCENE fault
Показать ошибку и её исходное действие без повтора побочных эффектов
await run('S09',[78,108,127,130],'После ошибки остаётся один побочный эффект, ошибка и таймаут различимы',[true,true,true,true],async()=>{
 const r=await action('Увеличить проверочный счётчик один раз',{language:'python',session_id:'fault',code:'count=globals().get("count",0)+1\nraise ValueError("E73")'});
 const s=await tools.mcp__native_js__js({title:'Показать сохранённую ошибку без повтора',show_error:true});
 const n=await raw('Проверить число выполнений ошибочной ячейки',{language:'python',session_id:'fault',code:'print(count)'});
 const t=await action('Прервать только тестовый процесс по его таймауту',{language:'python',mode:'isolated',timeout_ms:250,code:'import time\ntime.sleep(3)'});
 return [!!r.isError&&r.structuredContent.stderr.text.includes('E73'),!s.isError&&s.content?.length===1&&!JSON.stringify(s.content).includes('E73'),output(n)==='1',!!t.isError&&['timed_out','timeout'].includes(t.structuredContent?.state)];
});
// SCENE controls
Проверить панели Native и Code Mode без изменения настроек
await run('S10',[128,129],'Обе панели доступны, читаются независимо, запись настроек не запрошена',[true,true,true],async()=>{
 const a=await action('',{},'native_settings');
 const b=await action('',{},'native_code_mode_view');
 const data=r=>r.content?.length>0||!!r.structuredContent;
 return [!a.isError&&data(a),!b.isError&&data(b),JSON.stringify(a.content)!==JSON.stringify(b.content)];
});
// SCENE literal
Сравнить вывод без текста, формат данных и подсветку результата
await run('S11',[65,66,67,68,69,75,123,124,125,126],'Сохранённый Python определяется по пути, пустой текст успешен, RAW View сохраняет байты',[true,true,true,true,true],async()=>{
 const file=await action('Определить Python по пути и запустить',{script_path:local.root+'/protected.py',args:['a b'],mode:'isolated'});
 const silent=await action('Завершить операцию без текста',{language:'python',code:'x=0',output_format:'report'});
 const code='print(\'{"n":0,"ok":false}\')';
 const view=await action('Показать компактный JSON и исходную команду',{language:'python',code,result_language:'json',output_format:'raw_view'});
 const exact=await raw('Прочитать значение и проверить различие типов',{language:'python',code});
 const parts=view.content.filter(x=>x.type==='text');
 return [!file.isError&&output(file.structuredContent)==='user-source',!silent.isError&&!!silent.content.length,parts.length===2,parts.some(x=>x.text.includes('{"n":0,"ok":false}')),same(JSON.parse(output(exact)),{n:0,ok:false})];
});
// SCENE controlFlow
Продолжить ожидающую ячейку по её номеру и прекратить выполнение после ответа
await run('S12',[142,143,147,148,149,152,153,154],'Явная передача управления, оповещение, сохранение значения и досрочный выход',[true,42],async()=>{
 store('edge53-n',6);
 if(typeof notify!=='function'||typeof yield_control!=='function'||typeof exit!=='function')throw Error('Нет функции управления');
 notify('Запрос принят');
 await yield_control();
 const z=await raw('Завершить сохранённое вычисление',{language:'python',code:'print(7*'+load('edge53-n')+')'});
 return [load('edge53-n')===6,Number(output(z))];
});
text(JSON.stringify(answer));
exit();
text('LATE-UNREACHABLE');
// SCENE media
Проверить два PNG без вывода текста и типы выдачи самой ячейки
await run('S13',[131,150,151],'Изображения не пропадают без текста, среда передаёт растровое изображение и беззвучный фрагмент',[2,true,true,true],async()=>{
 const png='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
 const media=await action('Отправить две контрольные миниатюры',{language:'node',code:'for(let i=0;i<2;i++)await nodeRepl.emitImage({bytes:Buffer.from("'+png+'","base64"),mimeType:"image/png"})'});
 const pics=media.content.filter(z=>z.type==='image');
 if(typeof image==='function'&&pics.length)image(pics[0]);
 if(typeof audio==='function'){
    const wav=new Uint8Array(44+1600);
    wav.set(Uint8Array.fromBase64('UklGRiYAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQIAAAAAAA=='));
    const header=new DataView(wav.buffer);
    header.setUint32(4,wav.length-8,true);
    header.setUint32(40,wav.length-44,true);
    audio('data:audio/wav;base64,'+wav.toBase64());
 }
 return [pics.length,pics.every(x=>x.mimeType==='image/png'&&x.data===png),typeof image==='function',typeof audio==='function'];
});
// SCENE shadows
Проверить пересечение имён проекта и стандартной библиотеки без импорта
await run('S14',[5,50,71,176,183],'Найден только возможный конфликт, проверка не исполняет местные файлы',[true,true,true,true,true],async()=>{
 const inspect=async cwd=>{
   const r=await raw('Проверить имена модулей в рабочей папке',{op:'doctor',language:'python',cwd});
   return r?.stdout?JSON.parse(r.stdout.text):r;
 };
 const a=await inspect(local.root+'/conflict'),b=await inspect(local.root);
 return [a.runs_code===false,a.languages.python.local_files?.status==='checked',
   same(a.languages.python.local_files?.possible_shadowing,['fractions.py']),
   same(b.languages.python.local_files?.possible_shadowing,local.hasExport?['copy.py']:[]),
   same((await inspect(local.root+'/vendor')).languages.python.local_files?.possible_shadowing,[])];
});

// SCENE arguments
Сопоставить аргументы одного и того же кода при выполнении в памяти и из сохранённого источника
await run('S15',[48,49,50,67,68,69,70,75,98,99],'После запуска, сохранения и исправления строки путь к файлу не должен подменить первый аргумент',[true,true,true],async()=>{
 const ok=[];
 const args=['два слова','X=5'];
 for(const [language,ext] of [['node','mjs'],['bun','ts'],['python','py']]){
  const py=language==='python';
  const mark=py?'import sys,json':'const values'+(language==='bun'?':string[]':'')+'=process.argv;';
  const code=mark+'\n'+(py?'print(json.dumps(sys.argv[1:]))':'console.log(JSON.stringify(values.slice(1)))');
  const path=local.root+'/argv-test.'+ext,ref='argv'+ext;
  const inline=await raw('Проверить аргументы в памяти · '+language,{language,mode:'isolated',args,code,save_source:path,code_ref:ref,...(ext==='ts'?{source_type:'typescript'}:{})});
  if(!py){
    const change=await raw('Сделать переносимым чтение двух аргументов · '+language,{args,edit:{ref,changes:[{start:2,end:2,text:'console.log(JSON.stringify(values.slice(-2)))'}]},save_source:path});
    if(!same(JSON.parse(output(change)),args)||!change.source_file?.ok)throw Error('Повторное сохранение '+language);
  }
  const file=await raw('Сверить входы сохранённой программы · '+language,{script_path:path,args,mode:'isolated'});
  ok.push(Boolean(inline.source_file?.ok&&same(JSON.parse(output(inline)),args)&&same(JSON.parse(output(file)),args)));
 }
 return ok;
});
