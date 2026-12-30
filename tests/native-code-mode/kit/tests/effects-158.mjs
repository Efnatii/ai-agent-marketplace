// Executable witnesses for 58 distinct contracts. Independent from the
// detector. The tools used by createFlow below are in-memory recorders. No
// user program, untrusted command, external request or system change occurs.
import {strict as assert} from 'node:assert';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {readFile,readdir,writeFile} from 'node:fs/promises';
const root=resolve(import.meta.dirname,'..');
const plugin=join(root,'plugins/native-code-mode');
const [release,...extra]=await readdir(join(plugin,'native-releases'));
assert.equal(extra.length,0);
const lib=key=>import(pathToFileURL(join(plugin,'native-releases',release,'native-'+key+'.mjs')));
const {createFlow}=await lib('flow');
const {replaceLines}=await lib('source-edits');
const require=createRequire(import.meta.url);
const papa=require('papaparse'),acorn=require('acorn');
const bytes=x=>Buffer.byteLength(JSON.stringify(x));
const digest=x=>createHash('sha256').update(x).digest('hex');
const native='mcp__native_js__js';
function harness(dispatch=()=>({state:'completed',exit_code:0})){
    const trace=[];
    const tools={[native]:async args=>{
        trace.push(args);
        return {structuredContent:await dispatch(args,trace.length)};
    }};
    return {trace,flow:createFlow(tools,{catalog:[{name:native,description:'Test transport'}]})};
}
const examples=[];
function observed(id,kind,question,before,after,expected){
    assert.equal(id,examples.length+1);
    assert.notDeepEqual(before,after,question);
    assert.deepEqual(after,expected,question);
    assert(!examples.some(row=>row.question===question));
    examples.push({id,kind,question,before,after});
}
const api=(...s)=>observed(s.shift(),'api',...s);
const data=(...s)=>observed(s.shift(),'data',...s);
const model=(...s)=>observed(s.shift(),'simulation',...s);
const r1={structuredContent:{source_revision:{ref:'cost1'}}};
const {trace,flow}=harness();
const fault=async (action,pattern)=>{
    let count=0;
    try{await action()}catch(e){assert.match(e.message,pattern);count++}
    assert.equal(count,1);
    return count;
};
// Source / revision identity, lineage, IO and execution count are distinct.
{
    const code='a = 1\nprint(a)';
    const changes=[{start:1,expected:'a = 1',text:'a = 2'}];
    const next=replaceLines(code,changes).code;
    assert.equal(next,'a = 2\nprint(a)');
    await flow.native({language:'python',code:next});
    await flow.edit(r1,changes);
    api(1,'Передана связь с родительской версией',trace[0].edit?.ref??null,trace[1].edit?.ref,'cost1');
    assert(!Object.hasOwn(trace[1],'code'));
    const payloads=['alpha','beta'];
    data(2,'Сколько программ нужно для двух значений',new Set(payloads.map(x=>'print("'+x+'")')).size,new Set(payloads.map(x=>({code:'print(native_values["name"])',inputs:{name:x}}).code)).size,1);
    const steps=async saveFirst=>{
        const queue=harness();
        if(saveFirst)await queue.flow.native({code:'prepare file'});
        await queue.flow.native(saveFirst?{script_path:'trial.py'}:{language:'python',code:'print(42)'});
        return queue.trace.length;
    };
    api(3,'Число обращений до первого результата',await steps(true),await steps(false),1);
    const n=trace.length;
    await fault(()=>flow.edit(r1,changes,{code:next}),/правк|код/u);
    assert.equal(trace.length,n);
    await flow.edit(r1,changes,{inputs:{x:1}});
    api(4,'Допустимая правка достигла транспорта',false,trace.length===n+1,true);
    const id='1c256350-e33d-460d-82d4-bb7f8428ac3a';
    assert.throws(()=>flow.ref(id),/code_ref/);
    api(5,'Выбрана версия источника',id,flow.ref(r1),'cost1');
    const count=async retry=>{
        let writes=0;
        const probe=harness(a=>{if(a.edit)writes++;return {state:'completed',exit_code:0,source_revision:{ref:'cost2'}}});
        const out=await probe.flow.edit(r1,changes);
        if(retry)await probe.flow.edit(out,'rerun');
        return writes;
    };
    api(6,'Сколько раз исполнилась одна правка',await count(true),await count(false),1);
    const concurrent='a = 3\nprint(a)';
    assert.throws(()=>replaceLines(concurrent,changes),/expected/u);
    api(7,'Осталась ли чужая строка после конфликта',replaceLines(concurrent,[{start:1,text:'a = 2'}]).code.split('\n')[0],concurrent.split('\n')[0],'a = 3');
    const change=n=>replaceLines('a = 1\nb = 3\nprint(a+b)',[{start:n,text:'b = 9'}]).code.split('\n')[0];
    assert.throws(()=>change(0));
    api(8,'Сохранилась первая строка при замене второй',change(1),change(2),'a = 1');
    const archive=name=>new Map([['v1','before'],[name,'after']]).get('v1');
    model(9,'Доступна ли исходная ветка по первому имени',archive('v1'),archive('v2'),'before');
}
// Runtimes. Instrument the adapter, never launch an arbitrary interpreter.
{
    const indirect=harness(),direct=harness();
    await indirect.flow.native({language:'node',code:'spawn("python",args)'});
    await direct.flow.native({language:'python',code:'print(2)'});
    api(10,'Получил ли Python-код непосредственно исполнитель Python',indirect.trace[0].language==='python',direct.trace[0].language==='python',true);
    const argv=['report May.txt','15'];
    data(11,'Число исходных аргументов после разбиения по пробелам',argv.join(' ').split(' ').length,argv.length,2);
    const supported=s=>{try{acorn.parse(s,{ecmaVersion:'latest'});return true}catch{return false}};
    data(12,'Синтаксис принят выбранным парсером JS',supported('const x:number=2'),supported('const x=2'),true);
    const persistent=new Map([['dimension',12]]);
    model(13,'Видна переменная из предыдущего вызова',new Map().has('dimension'),persistent.has('dimension'),true);
    const n=trace.length;
    await fault(()=>flow.edit(r1,'rerun',{project:'another'}),/сред/u);
    assert.equal(trace.length,n);
    await flow.edit(r1,'rerun',{inputs:{x:2}});
    api(14,'Повтор принимает входы без подмены среды',false,trace.length===n+1,true);
    const selection={name:'acorn',version:acorn.version,kind:'library',language:'node',environment:'project',mode:'isolated',
        launch:{language:'node',mode:'isolated',project:'dependency root'},usage:'example()'};
    const catalog=harness(a=>a.op==='help'?{selection}:{state:'completed',exit_code:0});
    const pick=await catalog.flow.choose('acorn',{project:true});
    await catalog.flow.native({language:pick.language,code:'parse()'});
    await catalog.flow.auto(pick,{'node/acorn':{code:'parse()'}});
    const available=x=>x.project===selection.launch.project&&x.mode===selection.mode;
    api(15,'Переданы оба условия загрузки модуля',available(catalog.trace[1]),available(catalog.trace[2]),true);
    const metadata=harness(a=>a.op==='help'?{selection}:{state:'completed',exit_code:0});
    await metadata.flow.native({code:selection.usage});
    await metadata.flow.auto('acorn',{'node/acorn':{code:'parse()'}});
    const interpreted=x=>x.code===selection.usage;
    api(16,'Попало ли описание пакета в исполняемый код',interpreted(metadata.trace[0]),interpreted(metadata.trace.at(-1)),false);
    const proposal={name:'new-module',kind:'install',state:'not_found'};
    const lookup=harness(()=>({proposal}));
    const uninstalled=await lookup.flow.choose('new-module');
    await assert.rejects(lookup.flow.auto(uninstalled,{'node/new-module':{code:'parse()'}}),/ветки/);
    assert.equal(lookup.trace.length,1);
    api(17,'Разрешён ли импорт только по наличию рекомендации',!!uninstalled.name,uninstalled.kind==='library',false);
    const required={name:'acorn',language:'node',version:require('acorn/package.json').version};
    const exists=harness(()=>({selection}));
    const retained=await exists.flow.ensure('acorn',{approved:required});
    assert.equal(retained.installed,false);
    const naive=harness();
    await naive.flow.native({script_path:'manager.js',mode:'isolated',args:['add',required.name]});
    const writes=ctx=>ctx.trace.filter(a=>a.args?.includes('add')).length;
    api(18,'Сколько установок запрошено при совпадении версии',writes(naive),writes(exists),0);
}
// Job lifecycle and concurrency. Deliberately finite waits in memory.
{
    const f=harness();
    await fault(()=>f.flow.native({wait_ms:50}),/job_id/);
    assert.equal(f.trace.length,0);
    await f.flow.native({job_id:'x',wait_ms:50});
    api(19,'Валидный запрос ожидания допущен к исполнению',0,f.trace.length,1);
    const count=async wait=>{
        let now=0;
        const p=harness(a=>{
            now+=Math.max(1,a.wait_ms);
            return {state:now>=8?'completed':'running',job_id:'a'};
        });
        while(now<8)await p.flow.native({job_id:'a',wait_ms:wait},{wait:false});
        return p.trace.length;
    };
    api(20,'Число обращений до готовности при одинаковом времени',await count(0),await count(8),1);
    const run=harness(a=>a.job_id?{state:'completed',exit_code:0,stdout:{text:'41'}}:{state:'running',job_id:'x'});
    const initial=await run.flow.native({code:'job()'},{wait:false});
    const terminal=await run.flow.native({job_id:initial.structuredContent.job_id,wait_ms:50});
    api(21,'Значение получено из завершающего ответа',initial.structuredContent.stdout?.text??null,terminal.structuredContent.stdout.text,'41');
    let rendered;
    const task=Promise.resolve('42').then(x=>{rendered=x});
    const early=rendered??null;
    await task;
    data(22,'Результат готов к моменту возврата ячейки',early,rendered,'42');
    const jobs=[{owner:'one',id:101},{owner:'two',id:102}];
    const cancel=ids=>jobs.filter(x=>!ids.includes(x.id)).map(x=>x.id);
    model(23,'Уцелевшие задания второго владельца',cancel(jobs.map(x=>x.id)),cancel(jobs.filter(x=>x.owner==='one').map(x=>x.id)),[102]);
    const readAfter=reset=>{
        const state=new Map([['factor',12]]);
        try{JSON.parse('invalid')}catch(e){if(reset)state.clear();else assert(e instanceof SyntaxError)}
        return state.get('factor')??null;
    };
    model(24,'Сохранился коэффициент после ошибки входных данных',readAfter(true),readAfter(false),12);
}
{
    const calls=()=>[Promise.resolve(42),Promise.reject(new Error('invalid'))];
    const lost=await Promise.all(calls()).then(x=>x,()=>[]);
    const settled=await Promise.allSettled(calls());
    assert.equal(settled[1].reason.message,'invalid');
    data(25,'Получен и успешный результат соседней ветки',lost,settled.flatMap(x=>x.status==='fulfilled'?[x.value]:[]),[42]);
    const measure=async batch=>{
        let peak=0,busy=0;
        const fn=async()=>{peak=Math.max(peak,++busy);await Promise.resolve();busy--};
        for(let i=0;i<32;i+=batch)await Promise.all(Array.from({length:batch},fn));
        assert.equal(busy,0);
        return peak;
    };
    data(26,'Максимум одновременных обработчиков',await measure(32),await measure(4),4);
    const increment=async concurrent=>{
        let value=0;
        const update=async()=>{const v=value;await Promise.resolve();value=v+1};
        if(concurrent)await Promise.all([update(),update()]);else{await update();await update()}
        return value;
    };
    data(27,'Число сохранённых приращений',await increment(true),await increment(false),2);
    const sink=harness();
    await fault(()=>sink.flow.call(native,{op:'object.put',inputs:{name:'x'}},{readOnly:true,version:1}),/readOnly/);
    assert.equal(sink.trace.length,0);
    await sink.flow.call(native,{op:'object.put',inputs:{name:'x'}});
    api(28,'Запись без ошибочной пометки readOnly',0,sink.trace.length,1);
    const source={value:6};
    const cache=harness(()=>({value:source.value}));
    const read=async version=>(await cache.flow.call(native,{op:'object.read',inputs:{ref:'row'}},{readOnly:true,version})).structuredContent.value;
    assert.equal(await read('v1'),6);
    source.value=7;
    api(29,'Значение, прочитанное после смены версии',await read('v1'),await read('v2'),7);
    const touched=[];
    const step=k=>()=>{touched.push(k);return k};
    const graph=harness();
    await assert.rejects(graph.flow.run({a:{run:step('a'),deps:['b']},b:{run:step('b'),deps:['a']}}));
    const bad=touched.slice();
    await graph.flow.run({a:step('a'),b:{run:step('b'),deps:['a']}});
    api(30,'Выполнившиеся шаги ациклического графа',bad,touched,['a','b']);
    const count=async freeze=>{
        const probe=harness();
        const read=()=>probe.flow.call(native,{op:'help',inputs:{query:'acorn'}},freeze?{readOnly:true}:{});
        await Promise.all([read(),read()]);
        return probe.trace.length;
    };
    api(31,'Обращения за одним неизменным ответом',await count(false),await count(true),1);
    const disk=new Map();
    const checkpoint={get:async(id,k)=>disk.get(k),put:async(id,k,v)=>disk.set(k,v)};
    const rerun=async resume=>{
        const steps=[];
        const run=job=>({pure:true,version:1,run:()=>{steps.push(job);return job}});
        const graph={fetch:run('fetch'),join:{...run('join'),deps:['fetch']},emit:{deps:['join'],run:()=>{steps.push('emit');return 'ok'}}};
        const out=await harness().flow.run(graph,resume?{scope:'sample',environment:'fake-1',checkpoint}:{});
        assert(out.ok&&out.results.emit==='ok');
        return steps;
    };
    assert.deepEqual(await rerun(true),['fetch','join','emit']);
    api(32,'Очередь при продолжении с сохранённого шага',await rerun(false),await rerun(true),['emit']);
}
// Transfer, identity, numeric stability, structured records and presentation.
{
    const collect=publish=>{
        const transmitted=[];
        const nativeSend=value=>transmitted.push(structuredClone(value));
        const output=[],print=value=>output.push(JSON.stringify(value));
        const cost={total:0,approved:false};
        print(cost);
        if(publish)nativeSend(cost);
        assert.equal(output.length,1);
        return transmitted[0]??null;
    };
    model(33,'Что пришло в канал обмена при том же тексте на экране',collect(false),collect(true),{total:0,approved:false});
    const rows={p1:['A','B','C'],p2:['B','C','D']};
    const page=(rev,offset)=>rows[rev].slice(offset,offset+2);
    const head=page('p1',0);
    data(34,'Состав двух срезов при удалении первой позиции между чтениями',head.concat(page('p2',2)),head.concat(page('p1',2)),['A','B','C']);
    const item='9007199254740993';
    data(35,'Номер документа после сериализации',String(JSON.parse(item)),JSON.parse(JSON.stringify(item)),item);
    const cells=[false,0,null,undefined,6];
    data(36,'Поля после исключения отсутствующих данных',cells.filter(Boolean),cells.filter(x=>x!=null),[false,0,6]);
    const csv='1,"Клемма, 4 мм",2';
    const parsed=papa.parse(csv,{delimiter:','});
    assert.equal(parsed.errors.length,0);
    data(37,'Колонки ведомости с запятой внутри поля',csv.split(','),parsed.data[0],['1','Клемма, 4 мм','2']);
    const units=[{id:'A',n:4},{id:'B',n:2}],price=[{id:'B',cost:3},{id:'A',cost:7}];
    const keyed=new Map(price.map(x=>[x.id,x.cost]));
    assert.equal(keyed.size,price.length);
    const total=matched=>units.reduce((s,u,i)=>s+u.n*matched(u,i),0);
    data(38,'Стоимость после перестановки строк справочника',total((u,i)=>price[i].cost),total(u=>keyed.get(u.id)),34);
    const input=Array.from({length:100},(_,i)=>({id:i,name:'row-'+i}));
    const pick=rows=>rows.find(x=>x.id===91).name;
    assert.equal(pick(input),'row-91');
    data(39,'Байты JSON для ответа об одной позиции',bytes(input),bytes(pick(input)),8);
    const program='print(2+2)',computed='4\n';
    const consume=body=>Number.isFinite(Number(body))?Number(body):null;
    data(40,'Число из файла результата, который затем прочёл расчёт',consume(program),consume(computed),4);
}
{
    const blocks=[{type:'text',text:'head'},{type:'resource',resource:{text:'body'}},{type:'text',text:'tail'}];
    const gather=items=>items.map(x=>x.type==='resource'?x.resource.text:x.text);
    data(41,'Данные, дошедшие до объединения составного ответа',gather(blocks.slice(0,1)),gather(blocks),['head','body','tail']);
    const reply={content:[{type:'text',text:'Страница 3, всего 17'}],structuredContent:{total:17}};
    data(42,'Результат при добавлении номера страницы в отчёт',Number(reply.content[0].text.match(/\d+/)[0]),reply.structuredContent.total,17);
    const exit={content:[{type:'text',text:'OK'}],structuredContent:{state:'completed',exit_code:1,stderr:{text:'failed'}}};
    const accepted=r=>{try{return flow.check(r)===r}catch(e){assert.match(e.message,/failed/);return false}};
    api(43,'Принят ли ответ с кодом завершения 1',exit.content[0].text==='OK',accepted(exit),false);
    const missing=()=>Promise.reject(Object.assign(new Error('missing'),{kind:'absent'}));
    data(44,'Что получит следующий шаг при отсутствии данных',await missing().catch(()=>0),await missing().catch(e=>({issue:e.kind})),{issue:'absent'});
    const original='Тариф 12\nИтого 94\nСтатус: отменено';
    const usable=s=>!s.includes('отменено');
    data(45,'Принят ли отменённый тариф, если решение находится в конце',usable(original.slice(0,12)),usable(original),false);
    const encoded=Buffer.from('Я🔎42','utf8');
    const first=encoded.subarray(0,6);
    const rest=n=>encoded.subarray(n).toString('utf8');
    data(46,'Следующая порция после кириллицы и эмодзи',rest(first.toString('utf8').length),rest(first.length),'42');
    const raw=Buffer.from([137,80,78,71,13,10,26,10]);
    const binary={type:'image',data:raw.toString('base64'),mimeType:'image/png'};
    data(47,'Сохранена ли сигнатура изображения при передаче',Buffer.from(raw.toString('utf8')).equals(raw),Buffer.from(binary.data,'base64').equals(raw),true);
    const cursor=async loop=>{
        const visited=[];
        try{
            const result=await flow.pages(async n=>{
                visited.push(n);
                return {rows:[n===null?'a':'b'],next_cursor:loop||n===null?'more':null};
            },{expected:2,max:4});
            return result.complete;
        }catch(e){assert.match(e.message,/Зацикленный курсор/);assert.equal(visited.length,2);return false}
    };
    api(48,'Поток дошёл до конечного курсора',await cursor(true),await cursor(false),true);
}
{
    // Inline Node places its first user argument at index 1. Use a fixed
    // argument vector so a checkout can run this test independently of Codex.
    const inline=['node','first.csv','second.csv'];
    model(49,'Первый файл, фактически попавший в обработку Inline',inline.slice(2)[0],inline.slice(1)[0],'first.csv');
    let finished=false,finish;
    const held=new Promise(done=>{finish=()=>{finished=true;done('late')}});
    const winner=await Promise.race([held,Promise.resolve('ready')]);
    assert.equal(winner,'ready');
    const leftover=Number(!finished);
    finish();
    await held;
    data(50,'Незавершённые операции на момент выхода',leftover,Number(!finished),0);
    const list=[1,2,3,4];
    const allowed=async n=>n%2===0;
    const selected=await Promise.all(list.map(allowed));
    data(51,'Числа после асинхронной проверки на чётность',list.filter(allowed),list.filter((_,i)=>selected[i]),[2,4]);
    const delays=[9,110,34,12,8];
    data(52,'Медиана длительности из тех же пяти чисел',[...delays].sort()[2],[...delays].sort((a,b)=>a-b)[2],12);
    const seconds=0.8,duration=520;
    data(53,'Успела ли операция длительностью 520 мс за 0,8 с',duration<=seconds,duration<=seconds*1000,true);
    const sample={LANG:'ru',TEMP:'test',UNRELATED:'fake'};
    const fields=x=>Object.keys(x).sort();
    data(54,'Названия переданных полей при проверке языка',fields(sample),fields({LANG:sample.LANG}),['LANG']);
    let subtotal=0;
    const streamed=await flow.pages(async x=>x===null?{rows:[10,4],next_cursor:1}:{rows:[3],next_cursor:null},
        {keep:false,expected:3,onPage:part=>{for(const x of part)subtotal+=x}});
    assert(streamed.count===3&&streamed.complete&&streamed.pages===2&&streamed.rows.length===0);
    api(55,'Сумма при чтении без хранения страниц',streamed.rows.reduce((s,x)=>s+x,0),subtotal,17);
    const usage={input_tokens:100,cached_tokens:72,output_tokens:10};
    const measured=flow.profile(usage);
    assert.throws(()=>flow.profile({input_tokens:1,cached_tokens:2}),/Кэшированные/);
    const metering=measured.usage??measured.model;
    assert.equal(metering.input_tokens,100);
    api(56,'Общий объём токенов с учётом включённого кэша',usage.input_tokens+usage.cached_tokens+usage.output_tokens,metering.input_tokens+metering.output_tokens,110);
    const visible=harness();
    await visible.flow.native({title:'Native',job_id:'a',wait_ms:0},{wait:false});
    await visible.flow.native({title:'Native',job_id:'a',wait_ms:500},{wait:false});
    const captions=new Set(visible.trace.map(x=>x.title));
    assert([...captions].every(x=>!!x&&x!=='Native'));
    api(57,'Различимые названия двух разных действий',new Set(['Native','Native']).size,captions.size,2);
    const result=await harness(()=>({state:'completed',exit_code:0,stdout:{text:'saved'},transfer:{saved:false}})).flow.native({code:'sample()',save_as:'out'});
    const receipt=result.structuredContent;
    api(58,'Подтверждено ли сохранение при отрицательной квитанции',receipt.stdout.text==='saved',receipt.transfer.saved===true,false);
}
assert.equal(examples.length,58);
const counts=Object.fromEntries(['api','data','simulation'].map(k=>[k,examples.filter(x=>x.kind===k).length]));
const receipt={engine:release,inventory:digest(await readFile(join(root,'inventory.json'))),driver:digest(await readFile(import.meta.filename)),
    dependencies:{acorn:acorn.version,papaparse:require('papaparse/package.json').version},counts,rows:examples};
if(process.argv[2])await writeFile(process.argv[2],JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
console.log('Contrasts:',examples.length,counts);
