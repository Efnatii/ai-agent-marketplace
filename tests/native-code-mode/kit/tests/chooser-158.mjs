// Unit-level authority and matching checks. Real app-server calls run separately.
import test from 'node:test';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {join,resolve} from 'node:path';
import {homedir} from 'node:os';
import {readdir} from 'node:fs/promises';
const root=process.env.NATIVE_TEST_PLUGIN || resolve(import.meta.dirname,'../plugins/native-code-mode');
const [tag,...others]=await readdir(join(root,'native-releases'));
assert.equal(others.length,0);
const load=part=>import(pathToFileURL(join(root,'native-releases',tag,'native-'+part+'.mjs')));
const {workbench}=await load('workbench');
const {moduleIntent}=await load('search-language');
const {taskPlan,taskScore}=await load('task-choices');
const source='Измерить ширину и высоту main в пикселях после отрисовки HTML';
const positive=[
    source,'Измерить размеры main в пикселях после отрисовки локальной страницы',
    'Проверить вёрстку локального HTML в браузере на ширинах 360 и 1280',
    'Проверить размеры по getBoundingClientRect','Страница CSS, render height',
    'Check width of the rendered web page','посмотреть offsetWidth и clientHeight',
    'measure layout in browser','проверить адаптивность веб-страницы без видимого окна',
    'Снять скриншот HTML без сети','отрисовка DOM без сети','локальная страница, ширина в пикселях',
];
for(const q of positive)test('render '+q,()=>assert.equal(moduleIntent(q),'playwright'));
for(const q of [
    'разобрать HTML и извлечь текст статьи','посчитать ширину страницы PDF',
    'измерить ширину листа в документе docx','Измерить высоту локальной страницы PDF',
    'прочитать тег img в HTML и извлечь значение width','parse CSS width attribute',
    'измерить ширину HTML без браузера','оценить браузер без запуска сценариев',
    'read only the source of the file build.js','обработать html в jsdom','извлечь данные сайта',
    'получить ширину графика SVG','отрисовать PNG из SVG','static text for Markdown',
    'статический анализ HTML и CSS без запуска JavaScript'
])test('non-browser '+q,()=>assert.equal(moduleIntent(q),undefined));
const runtime=join(homedir(),'.cache','codex-runtimes','codex-primary-runtime','dependencies','node');
const project=resolve(import.meta.dirname);
const packages=join(homedir(),'.codex','packages','native');
function scenario(type='managed', flags={}){
    const auth={cwd:flags.cwd??project,state:{permissionProfile:{type}}};
    const seen=[];
    const env={auth,packages:{root:packages},inspectEnvironment:async (ctx,{root,queries})=>{
        assert.strictEqual(ctx,auth);
        assert.equal(ctx.state.permissionProfile.type,type);
        assert.ok(root===project||root===runtime);
        seen.push(root===project?'project':'runtime');
        const host=root===runtime;
        if(host&&flags.denied||!host&&flags.projectDenied)throw new Error('denied');
        const yes=host?!flags.missing:flags.local;
        const environments=yes?[{language:'node'}]:[];
        const matches=queries.map(q=>yes?{name:'playwright',language:'node',usage:'import("playwright")',version:'1.0.0',mode:'isolated'}:null);
        if(host&&flags.broken)return {root:project,matches,environments};
        if(host&&flags.other)matches[0].name='other';
        if(host&&flags.noMode)delete matches[0].mode;
        return {root,matches,environments};
    }};
    return {seen,ask:async (query=source,extra={})=>{
        const inputs={project:true,...(Array.isArray(query)?{queries:query}:{query}),...extra};
        const {result}=await workbench({op:'help',inputs,output_format:'raw',title:'Подобрать средство отрисовки'},env);
        assert(!result.isError);
        return result.structuredContent;
    }};
}
for(const mode of ['managed','disabled'])test(mode+' only through authorized probe',async()=>{
    const {ask,seen}=scenario(mode);
    const r=await ask();
    assert.deepEqual(seen,['project','runtime']);
    assert.deepEqual(r.selection?.launch,{project:runtime,mode:'isolated',language:'node'});
    assert.equal(r.selection.source,'codex-runtime');
});
for(const kind of ['denied','missing','broken','other','noMode'])test(kind+' leaves selection intact',async()=>{
    const {ask,seen}=scenario('managed',{[kind]:true});
    const r=await ask();
    assert.deepEqual(seen,['project','runtime']);
    assert(!r.selection);
    assert(!JSON.stringify(r).includes('codex-primary-runtime'));
});
test('existing project wins',async()=>{
    const {ask,seen}=scenario('managed',{local:true});
    assert.equal((await ask()).selection.launch.project,project);
    assert.deepEqual(seen,['project']);
});
test('disabled project search',async()=>{
    const {ask,seen}=scenario();
    await ask(source,{project:false});
    assert.deepEqual(seen,[]);
});
test('project only',async()=>{
    const {ask,seen}=scenario();
    await ask(source+' только в проекте');
    assert(!seen.includes('runtime'));
});
test('unknown permission type',async()=>{
    const {ask,seen}=scenario('external');
    await ask();
    assert(!seen.includes('runtime'));
});
test('batch one probe only for visual requests',async()=>{
    const {ask,seen}=scenario();
    const r=await ask([source,positive[1],'Прочитать статьи из HTML без браузера']);
    assert.equal(seen.filter(x=>x==='runtime').length,1);
    assert.deepEqual(r.results.map(x=>x.selection?.source==='codex-runtime'),[true,true,false]);
});
test('PowerShell parser cannot measure geometry',()=>{
    const t=taskPlan(source,'powershell');
    assert.equal(t.lang,'powershell');
    assert.equal(taskScore(t,'PowerHTML','Import-Module PowerHTML','parse markup',1450),-1);
});
test('PowerShell parser is allowed for extracting data',()=>{
    const t=taskPlan('извлечь текст из HTML на PowerShell','powershell');
    assert(taskScore(t,'PowerHTML','Import-Module PowerHTML','parse markup',1450)>0);
});
for(const mode of ['managed','disabled'])test(mode+' automatic drive lookup never probes the drive',async()=>{
    const {ask,seen}=scenario(mode,{cwd:'Z:/'});
    const r=await ask('acorn');
    assert.equal(r.selection?.name,'acorn');
    assert.deepEqual(seen,[]);
    const mixed=await ask([{query:'acorn',project:true},{query:'acorn',project:false}]);
    assert(mixed.results.every(q=>q.selection?.name==='acorn'));
    assert.deepEqual(seen,[]);
    await assert.rejects(ask('acorn',{project:'Z:/'}),/корень/);
    await assert.rejects(ask('acorn только в проекте'),/корень/);
    assert.deepEqual(seen,[]);
});
