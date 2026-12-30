// Optional Chromium discovery is advisory, bounded and local to the package probe.
import {strict as assert} from 'node:assert';
import test from 'node:test';
import {mkdtemp,readdir,writeFile,realpath,mkdir,rm,symlink} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {homedir,tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
const tree=process.env.NATIVE_TEST_PLUGIN || resolve(import.meta.dirname,'../plugins/native-code-mode');
const [tag,...other]=await readdir(join(tree,'native-releases'));
assert.equal(other.length,0);
const load=key=>import(pathToFileURL(join(tree,'native-releases',tag,'native-'+key+'.mjs')));
const {moduleIntent}=await load('search-language');
const {localChromium}=await load('project-inspect');
const {workbench}=await load('workbench');
const packages={root:join(homedir(),'.codex','packages','native')};
const runtime=join(homedir(),'.cache','codex-runtimes','codex-primary-runtime','dependencies','node');
const query='Измерить размеры main в пикселях при двух размерах окна после отрисовки страницы без видимых окон';
const plain='Измерить ширину main в пикселях после отрисовки локальной страницы';
const explicit='Измерить размеры HTML в Playwright';
const defaultMeta={revision:'1259',expected:'1234'};
function scenario({scope='managed',meta=defaultMeta,denied=false,own=false}={}) {
    const auth={cwd:resolve(import.meta.dirname),state:{permissionProfile:{type:scope}}};
    const seen=[];
    const inspectEnvironment=async (who,packet)=>{
        assert.strictEqual(auth,who);
        const {root,queries}=packet;
        const host=root===runtime;
        if(!host)assert.equal(root,auth.cwd);
        seen.push(host?(packet.matchBrowser?'cache':'module'):'local');
        if(host && denied) throw Error('denied');
        const ok=host||own;
        return {root,environments:ok?[{language:'node'}]:[],matches:queries.map(()=>
            ok?{language:'node',name:'playwright',mode:'isolated',version:'1.62.1',usage:'import("playwright")'}:null),
            browser:meta};
    };
    return {seen,async ask(q=plain,fmt='raw') {
        const inputs={project:true,...(Array.isArray(q)?{queries:q}:{query:q})};
        const {result}=await workbench({op:'help',title:'Проверить выбор',output_format:fmt,inputs},{auth,inspectEnvironment,packages});
        assert(!result.isError);
        return fmt==='raw'?result.structuredContent:result.content.map(x=>x.text).join('\n');
    }};
}
test('recognize the observed rendered page without an explicit HTML hint',()=>{
    assert.equal(moduleIntent(query),'playwright');
});
for(const q of ['ширина main при отрисовке страницы PDF','main страницы Word без HTML и без браузера','прочитать содержание страницы','ширина при отрисовке страницы Word','проверить main.js после отрисовки страницы в пикселях'])
    test('leave unrelated task alone '+q,()=>assert.equal(moduleIntent(q),undefined));
for(const scope of ['managed','disabled'])test('return separate browser and retain launch fields in '+scope,async()=>{
    const api=scenario({scope});
    const result=await api.ask();
    assert.deepEqual(result.selection.launch,{language:'node',project:runtime,mode:'isolated'});
    assert.deepEqual(api.seen,['local','cache']);
    assert.deepEqual(result.selection.browser,{...defaultMeta,exact:false,executablePath:join(homedir(),'AppData','Local','ms-playwright','chromium-1259','chrome-win64','chrome.exe')});
    assert.match(result.input,/process\.argv\[1\]/);
    assert.match(result.input,/Ревизия отличается/);
});
test('matching revision',async()=>{
    const r=await scenario({meta:{expected:'1234',revision:'1234',executablePath:'c:/other.exe'}}).ask();
    assert(r.selection.browser.exact);
    assert(!JSON.stringify(r).includes('other.exe'));
    assert(!r.input.includes('Ревизия отличается'));
});
test('report shows the resolved path as well',async()=>{
    const answer=await scenario().ask(explicit,'report');
    assert.match(answer,/chromium-1259/);
    assert.match(answer,/process\.argv\[1\]/);
});
test('a batch shares a probe but does not assign Chromium to a Firefox task',async()=>{
    const api=scenario();
    const r=await api.ask([plain,explicit,'Playwright Firefox','версия пакета playwright']);
    assert.deepEqual(r.results.map(x=>Boolean(x.selection?.browser)),[true,true,false,false]);
    assert.equal(api.seen.filter(s=>s==='cache').length,1);
});
for(const word of ['Firefox','WebKit','Edge'])test('skip Chromium for explicit '+word,async()=>{
    const api=scenario();
    const r=await api.ask('Проверить HTML в Playwright '+word);
    assert(!r.selection?.browser);
    assert(!api.seen.includes('cache'));
});
test('preserve explicit dependencies and prevent unrelated probes',async()=>{
    const api=scenario({own:true});
    assert(!(await api.ask()).selection?.browser);
    assert.deepEqual(api.seen,['local']);
});
test('do not retry a denied lookup in the parent',async()=>{
    const api=scenario({denied:true});
    const r=await api.ask();
    assert(!r.selection?.browser);
    assert.equal(api.seen.length,2);
    assert(!JSON.stringify(r).includes('ms-playwright'));
});
for(const meta of [null,{},'path',{revision:'1234/..',expected:'1234'},{revision:'1234',expected:null},{expected:'1234',revision:1234}]){
    test('incomplete or malformed metadata '+JSON.stringify(meta),async()=>{
        const r=await scenario({meta}).ask();
        assert(r.selection && !r.selection.browser);
        assert(!JSON.stringify(r).includes('ms-playwright'));
    });
}
async function fixture(work){
    const parent=await realpath(tmpdir());
    const root=await mkdtemp(join(parent,'n159-metadata-'));
    const cache=join(root,'cache'),packageDir=join(root,'node_modules','playwright-core');
    const manifest=join(packageDir,'browsers.json');
    try {
        await mkdir(packageDir,{recursive:true});await mkdir(cache);
        await writeFile(manifest,JSON.stringify({browsers:[{name:'chromium',revision:'1357'}]}));
        const make=async(build,{done=true,full=true,size=16}={})=>{
            const dir=join(cache,'chromium-'+build);
            await mkdir(join(dir,'chrome-win64'),{recursive:true});
            if(done)await writeFile(join(dir,'INSTALLATION_COMPLETE'),'');
            if(full)await writeFile(join(dir,'chrome-win64','chrome.exe'),Buffer.alloc(size));
            return dir;
        };
        await work({cache,root,manifest,make,find:()=>localChromium(cache,root)});
    } finally {
        assert.equal(await realpath(root),root);
        assert(root.startsWith(join(parent,'n159-metadata-')));
        await rm(root,{recursive:true});
    }
}
test('prefer exact, reject ambiguity, never reuse a stale choice',()=>fixture(async({make,find})=>{
    assert.equal(await find(),undefined);
    await make(1421);
    assert.deepEqual(await find(),{expected:'1357',revision:'1421'});
    await make(1419);
    assert.equal(await find(),undefined);
    await make(1357);
    assert.deepEqual(await find(),{expected:'1357',revision:'1357'});
}));
test('partial and empty installations',()=>fixture(async({make,find})=>{
    await make(1234,{done:false});await make(1235,{size:0});await make(1236,{full:false});
    assert.equal(await find(),undefined);
}));
test('symlink or junction never supplies a candidate',()=>fixture(async({make,find,cache})=>{
    const src=await make('copy');
    await symlink(src,join(cache,'chromium-1357'),process.platform==='win32'?'junction':'dir');
    assert.equal(await find(),undefined);
}));
test('metadata cannot select a path or an unbounded read',()=>fixture(async({manifest,make,find})=>{
    await make(1358);
    await writeFile(manifest,JSON.stringify({browsers:[{name:'chromium',revision:'../../escape'}]}));
    assert.equal(await find(),undefined);
    await writeFile(manifest,' '.repeat(34000)+JSON.stringify({browsers:[{name:'chromium',revision:'1358'}]}));
    assert.equal(await find(),undefined);
}));
