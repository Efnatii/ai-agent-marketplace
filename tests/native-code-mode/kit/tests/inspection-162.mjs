// Public test with metadata only. The lookup must not open any target or
// evaluate project code. The live suite checks real parsers independently.
import assert from 'node:assert/strict';
import test from 'node:test';
import {mkdtemp,mkdir,readdir,readFile,realpath,rename,rm,writeFile} from 'node:fs/promises';
import {basename,dirname,join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
import {checks,verdict} from './inspection-cases-163.mjs';
const root=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const dir=join(root,'native-releases');
const [one,...rest]=await readdir(dir);
assert(!rest.length);
const load=k=>import(pathToFileURL(join(dir,one,'native-'+k+'.mjs')));
const {workbench}=await load('workbench');
const {inspectProject}=await load('project-inspect');
const {createFlow}=await load('flow');
const samples=['@babel/parser','prettier','typescript','yaml','postcss','jsonc-parser','acorn'];
const grammars=['sqlglot','sqlparse','av','ruff','pyyaml','html5lib','tree-sitter','tree-sitter-c','tree-sitter-cpp',
    'tree-sitter-c-sharp','tree-sitter-rust','tree-sitter-javascript'];
async function lab(t,full=true){
    const parent=await realpath(tmpdir());
    const here=await mkdtemp(join(parent,'native-parser-test-'));
    assert.equal(await realpath(here),here);
    t.after(async()=>{
        assert.equal(dirname(here),parent);
        assert.equal(await realpath(here),here);
        assert(basename(here).startsWith('native-parser-test-'));
        await rm(here,{recursive:true,force:true});
    });
    async function put(path,data=''){
        assert(path.startsWith(here));
        await mkdir(dirname(path),{recursive:true});
        await writeFile(path,data,{flag:'wx'});
    }
    const shared=join(here,'shared'),one=join(here,'Папка 1'),two=join(here,'Папка 2');
    for(const path of [one,two,shared])await mkdir(path);
    async function js(dir,name,version='3.0.0'){
        const p=join(dir,'node_modules',name);
        await put(join(p,'package.json'),JSON.stringify({name,version}));
        await put(join(p,'index.js'),'throw Error("metadata only");');
    }
    async function py(dir,name,version='1.0.0'){
        const p=join(dir,'Lib','site-packages'),n=name.replaceAll('-','_');
        await put(join(p,n+'-'+version+'.dist-info','METADATA'),'Name: '+name+'\nVersion: '+version+'\n');
        const actual=name==='pyyaml'?'yaml':n;
        await put(join(p,actual,'__init__.py'),'raise RuntimeError("must never import")');
    }
    if(full){
        for(const lang of ['node','bun'])for(const name of samples)await js(join(shared,lang),name);
        for(const name of grammars)await py(join(shared,'python'),name);
        await put(join(shared,'powershell/Modules/PSScriptAnalyzer/1.25.0/PSScriptAnalyzer.psd1'));
    }
    const probes=[];
    const ask=async (inputs,format='raw')=>{
        const ctx={packages:{root:shared},auth:{cwd:one,state:{permissionProfile:{type:'disabled'}}},
            inspectEnvironment:async(_,request)=>{probes.push(request);return inspectProject(request)}};
        const reply=await workbench({op:'help',inputs,title:'Подобрать анализатор',output_format:format},ctx);
        assert(!reply.params&&!reply.result.isError);
        return format==='raw'?reply.result.structuredContent:reply.result.content.map(x=>x.text).join('\n');
    };
    return {here,one,two,shared,probes,js,py,put,ask};
}

test('syntax, reading, exclusions, errors and archived jobs remain separate',async t=>{
    const {ask}=await lab(t);
    const requests=checks.filter(c=>!c.id.startsWith('other'));
    for(let i=0;i<requests.length;i+=12){
        const rows=requests.slice(i,i+12);
        const data=await ask({project:false,queries:rows.map(({query,language})=>({query,...(language&&{language})}))});
        assert.equal(data.results.length,rows.length);
        for(const [j,c] of rows.entries()){
            assert(verdict(c,data.results[j]).ok,JSON.stringify({case:c.id,row:data.results[j]}));
        }
    }
});
test('reports explain the non-executing path, including a missing module',async t=>{
    const {ask}=await lab(t,false);
    const query='Проверить синтаксис файла estimate.ps1 без запуска';
    const result=await ask({query,project:false});
    assert.equal(result.selection.language,'powershell');
    assert.equal(result.selection.kind,'runtime');
    assert.equal(result.selection.analysis.execute,false);
    assert.match((await ask({query},'report')),/ParseInput/u);
    for(const query of ['Проверить синтаксис sample.ts','Проверить синтаксис sample.rs','Найти ошибки синтаксиса sample.sql']){
        const row=await ask({query,project:false});
        assert.equal(row.field.sourceText,true);
        assert(!row.selection&&!row.proposal);
        assert.match(row.field.hint,/без запуска/u);
    }
});
test('first-class Report and raw describe the same analyzers',async t=>{
    const {ask}=await lab(t);
    const queries=['Проверь синтаксис файла report.ps1 без запуска','Проверь синтаксис отчёт.sql','Проверь синтаксис main.tsx'];
    const ids=['PSScriptAnalyzer','sqlglot','@babel/parser'];
    const data=await ask({queries});
    const message=await ask({queries},'report');
    for(const [i,x]of data.results.entries()){
        assert.equal(x.selection.name,ids[i]);
        assert.equal(x.selection.analysis.execute,false);
        const one=await ask({query:queries[i]},'report');
        for(const m of [message,one]){
            assert(m.includes(ids[i]));
            assert.match(m,/Не исполняйте/u);
        }
    }
    assert.equal(data.results[2].selection.launch.source_type,'typescript');
    assert.match(message,/jsx/u);
});
test('TypeScript advice follows the selected host and version, including project overrides',async t=>{
    const {ask,js,shared,one,two}=await lab(t,false);
    for(const language of ['node','bun']){
        await js(join(shared,language),'typescript',language==='node'?'5.8.1':'7.1.0');
    }
    await js(one,'typescript','7.1.0');
    await js(two,'typescript','5.8.1');
    const query='Проверить типы в file.ts без запуска';
    for(const project of [false,one,two]){
        const options=['node','bun'].map(language=>({query,language}));
        const batch=await ask({project,queries:options});
        for(const [i,option]of options.entries()){
            const modern=project?project===one:option.language==='bun';
            const single=await ask({...option,project});
            for(const row of [single,batch.results[i]]){
                const x=row.selection;
                assert.equal(x.analysis.execute,false);
                assert.equal(x.launch.language,option.language);
                assert.equal(x.version,modern?'7.1.0':'5.8.1');
                assert.equal(x.usage.includes('typescript/sync'),modern);
                assert.equal(x.advice.includes('getSemanticDiagnostics'),modern);
                assert.equal(x.advice.includes('getPreEmitDiagnostics'),!modern);
                assert(x.advice.includes('noEmit'));
                if(modern)assert(x.advice.includes('api.close()'));
            }
            assert.equal(single.input.includes('getPreEmitDiagnostics'),!modern);
            assert.equal(single.input.includes('typescript/sync'),modern);
        }
    }
});
test('exact lookup immediately observes installation, a new version and removal',async t=>{
    const {shared,here,put,ask}=await lab(t,false);
    const base=join(shared,'powershell','Modules','PSScriptAnalyzer');
    const get=async()=> (await ask({query:'Проверить синтаксис файла estimate.ps1 без запуска',project:false})).selection;
    const fallback=async()=>{
        const x=await get();
        assert.equal(x.kind,'runtime');
        assert.match(x.advice,/ParseInput/);
        assert.strictEqual(x.analysis.execute,false);
    };
    await fallback();
    await put(join(base,'1.22.0/PSScriptAnalyzer.psd1'));
    assert.equal((await get()).version,'1.22.0');
    await put(join(base,'1.25.0/PSScriptAnalyzer.psd1'));
    assert.equal((await get()).version,'1.25.0');
    assert.equal(await realpath(base),base);
    assert.equal(dirname(dirname(dirname(base))),shared);
    await rename(base,join(here,'removed-module'));
    await fallback();
});
test('a missing Node library still allows a Bun-only package, a new install changes the next result',async t=>{
    const {shared,here,js,ask}=await lab(t,false);
    const query='Проверить вхождение версии пакета в заданный диапазон npm semver';
    const get=async()=> (await ask({query,project:false})).selection;
    await js(join(shared,'bun'),'semver','7.7.1');
    assert.equal((await get())?.language,'bun');
    await js(join(shared,'node'),'semver','7.7.2');
    const both=await get();
    assert.equal(both.language,'node');
    assert.equal(both.version,'7.7.2');
    const base=join(shared,'node/node_modules/semver');
    assert.equal(await realpath(base),base);
    assert.equal(dirname(dirname(dirname(base))),shared);
    await rename(base,join(here,'removed-node-semver'));
    assert.equal((await get()).version,'7.7.1');
    const fixed=await ask({query,language:'node',project:false});
    assert.notEqual(fixed.selection?.launch?.language,'bun');
});
test('a project-only parser is found by its exact name and remains static',async t=>{
    const {one,two,probes,put,py,js,ask}=await lab(t,false);
    await js(one,'@babel/parser','7.0.1');
    await js(two,'@babel/parser','7.0.2');
    await js(two,'@babel/parser-helper','7.0.3');
    await put(join(one,'Modules/PSScriptAnalyzer/1.25.0/PSScriptAnalyzer.psd1'));
    const venv=join(two,'.venv');
    await put(join(venv,'pyvenv.cfg'),'version = 3.12.0');
    await put(join(venv,'Scripts/python.exe'),'non-executable fixture');
    await py(venv,'sqlglot');
    await py(venv,'av');
    await py(venv,'sqlparse');
    await js(two,'video');
    const mixedTools=await ask({project:two,queries:[
        'Разбить SQL на отдельные запросы без выполнения',
        'Получить длительность видеоролика sample.mp4',
        'Список служб Windows и их PID']});
    for(const [i,name] of ['sqlparse','av'].entries()){
        const x=mixedTools.results[i].selection;
        assert.equal(x?.name,name,JSON.stringify(mixedTools.results[i]));
        assert.equal(x.launch.interpreter,join(venv,'Scripts/python.exe'));
        assert.equal(x.environment,'project');
        assert(x.advice);
    }
    assert.equal(mixedTools.results[2].selection.language,'powershell');
    const jsQuery='Проверить синтаксис файла report.ts без запуска';
    const psQuery='Проверить синтаксис файла estimate.ps1 без запуска';
    const sqlQuery='Проверить синтаксис файла report.sql без запуска';
    const verify=(r,name,project)=>{
        assert.equal(r.selection?.name,name,JSON.stringify(r));
        assert.equal(r.selection?.analysis?.execute,false);
        assert.equal(r.selection.launch.project,project);
        assert(!r.proposal&&!r.field&&!r.selection.file);
    };
    for(const args of [{},{project:true},{project:one}]){
        const r=await ask({...args,query:jsQuery});
        verify(r,'@babel/parser',one);
        assert.equal(r.selection.launch.source_type,'typescript');
        verify(await ask({...args,query:psQuery}),'PSScriptAnalyzer',one);
        const grouped=await ask({...args,queries:[jsQuery,psQuery]});
        verify(grouped.results[0],'@babel/parser',one);
        verify(grouped.results[1],'PSScriptAnalyzer',one);
    }
    const mixed=await ask({queries:[{query:jsQuery,project:two},{query:psQuery,project:one},
        {query:sqlQuery,language:'sql',project:two},{query:jsQuery,project:one}]});
    const [a,b,c,d]=mixed.results;
    verify(a,'@babel/parser',two);verify(b,'PSScriptAnalyzer',one);
    verify(c,'sqlglot',two);verify(d,'@babel/parser',one);
    assert.equal(c.selection.launch.interpreter,join(venv,'Scripts/python.exe'));
    assert.equal(a.selection.version,'7.0.2');
    assert.equal(d.selection.version,'7.0.1');
    assert(probes.some(r=>r.queries.some(q=>q.query==='sqlglot'&&q.language==='python')));
    const excluded=await ask({query:'Проверить синтаксис estimate.ps1 без PSScriptAnalyzer',project:one});
    assert.equal(excluded.selection.kind,'runtime');
    assert(!excluded.selection.name&&!excluded.selection.launch.project);
});
test('no lookup for plain source, no fuzzy replacements, no imports or writes',async t=>{
    const {one,js,ask,put,probes}=await lab(t,false);
    await js(one,'report');
    await js(one,'@babel/parser-typo');
    const path=join(one,'report.ts');
    const contents='throw Error("never execute this");';
    await put(path,contents);
    const r=await ask({query:'Прочитать report.ts как текст'});
    assert(r.field.sourceText);
    assert.equal(probes.length,0);
    const a=await ask({query:'Проверить синтаксис report.ts без запуска',project:true});
    assert(!a.selection&&!a.proposal&&a.field.sourceText);
    assert.equal(await readFile(path,'utf8'),contents);
    assert.equal(probes.length,1);
    assert.equal(probes[0].queries[0].query,'@babel/parser');
});
test('Code Mode accepts only the chosen parser branch and rejects script_path',async t=>{
    const {ask}=await lab(t);
    const calls=[];
    const f=createFlow({mcp__native_js__js:async args=>{
        if(args.op==='help')return {structuredContent:await ask(args.inputs)};
        calls.push(args);
        return {structuredContent:{state:'completed',exit_code:0,stdout:{text:'syntax'}}};
    }});
    const [a,b,c]=await f.choose(['Проверь синтаксис report.py','Проверь синтаксис report.ts','Покажи исходник report.py']);
    assert.equal(a.key,'inspect/syntax/python/python');
    assert.equal(b.key,'inspect/syntax/typescript/bun/@babel/parser');
    assert.equal(c.kind,'manual');
    const program={title:'Недопустимая ветка',code:'throw Error("must not run")'};
    await assert.rejects(f.auto(a,{python:program}));
    await assert.rejects(f.auto(b,{'bun/@babel/parser':program}));
    await assert.rejects(f.auto(c,{python:program}));
    await assert.rejects(f.auto(a,{[a.key]:{title:'Файловый запуск',script_path:'report.py'}}));
    assert.equal(calls.length,0);
    const branch={title:'Разобрать текст',code:'import ast\nast.parse("x = 42")'};
    const approved=a.key;
    a.key='python';a.analysis.execute=true;
    await assert.rejects(f.auto(a,{python:program}));
    const result=await f.auto(a,{[approved]:branch});
    assert.equal(result.choice.analysis.execute,false);
    assert.equal(calls.length,1);
    assert.equal(calls[0].code,branch.code);
    assert.equal(calls[0].language,'python');
    assert(!calls[0].script_path);
});
test('OCR survives a branch handoff, empty PDF text cannot silently disable OCR',async t=>{
    const {ask}=await lab(t);
    const calls=[];
    const f=createFlow({mcp__native_js__js:async args=>{
        if(args.op==='help')return {structuredContent:await ask(args.inputs)};
        calls.push(args);
        return {structuredContent:{ok:true,issues:[],blocks:[{kind:'ocr',text:'42'}]}};
    }});
    const [scan,forced]=await f.choose(['Извлеки текст скана PDF','Read every page of scanned test.pdf with OCR']);
    const key='op/document.read';
    assert.equal(scan.key,key);
    assert.equal(forced.launch.inputs.ocr,'always');
    const inputs={path:'scan.pdf',pages:[1]};
    await assert.rejects(f.auto(scan,{[key]:{inputs:{...inputs,ocr:'off'}}}),/распознавание/u);
    await assert.rejects(f.auto(forced,{[key]:{inputs:{...inputs,ocr:'auto'}}}),/распознавание/u);
    assert.equal(calls.length,0);
    scan.ocr='off'; scan.launch.inputs.ocr='off';
    await f.auto(scan,{[key]:{title:'Прочитать скан',inputs}});
    assert.deepEqual(calls[0].inputs,{...inputs,ocr:'auto'});
    assert(!Object.hasOwn(inputs,'ocr'));
    await f.auto(forced,{[key]:{title:'Распознать скан',inputs}});
    assert.equal(calls[1].inputs.ocr,'always');
});
test('Java and JavaScript grammars, user restrictions and reverse conversions remain distinct',async t=>{
    const {ask}=await lab(t);
    const java=await ask({query:'tree-sitter-java'});
    assert.notEqual(java.selection?.name,'tree-sitter-javascript');
    for(const query of ['Извлеки текст из pdf без OCR','Как проверить статусы служб Windows? Только объясни',
        'Extract HTML from PDF without a browser','Прочитать список служб Windows из выгрузки services.csv']){
        const r=await ask({query});
        assert(!r.selection?.ocr&&!r.selection?.advice?.includes('Get-Service')&&r.selection?.name!=='playwright');
    }
});
test('a missing WAT adapter blocks a Node analysis before the branch',async t=>{
    const {ask}=await lab(t);
    const calls=[];
    const f=createFlow({mcp__native_js__js:async args=>{
        if(args.op==='help')return {structuredContent:await ask(args.inputs)};
        calls.push(args);
        return {structuredContent:{languages:{node:{state:'found'},wasm:{state:'missing'}}}};
    }});
    const choice=await f.choose('Синтаксис файла check.wat без запуска');
    assert.equal(choice.key,'inspect/syntax/wasm/node');
    choice.analysis.target='node';
    await assert.rejects(f.auto(choice,{[choice.key]:{title:'Проверить WAT',code:'// must not run'}}),/wasm/u);
    assert.equal(calls.length,1);
    assert.deepEqual(calls[0].inputs.languages,['wasm','node']);
});
