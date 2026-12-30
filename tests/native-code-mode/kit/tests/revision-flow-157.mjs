// Endpoints are synthetic; the flow client, edit authority and SQLite are real.
// Integration against a clean installation is tested separately.
import test from 'node:test';
import assert from 'node:assert/strict';
import {tmpdir} from 'node:os';
import {readFileSync,mkdtempSync,readdirSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const base=join(plugin,'native-releases');
const [engine,...other]=readdirSync(base);
assert.deepEqual(other,[]);
const load=file=>import(pathToFileURL(join(base,engine,'native-'+file+'.mjs')));
const {createFlow}=await load('flow');
const {prepareRevision,replaceLines}=await load('source-edits');
const {retainedOutput}=await load('retained-output');
const name='mcp__native_js__js';
const good=structuredContent=>({structuredContent});
const success=rest=>good({state:'completed',exit_code:0,...rest});
const receipt={ref:'qty',version:1,lines:3};
const initial=good({state:'running',job_id:'job',source_revision:receipt});
const mk=fn=>createFlow({[name]:fn});
test('The portable source matches its recorded identity',()=>{
    const hash=createHash('sha256').update('('+createFlow.toString()+')').digest('hex');
    assert.equal(readFileSync(join(base,engine,'flow.sha256'),'utf8').trim(),hash);
});
test('Use a handle after failure, edit once, rerun with arguments, never repeat the program',async()=>{
    const cache=retainedOutput(mkdtempSync(join(tmpdir(),'revision-flow-')),Date.now);
    const sent=[],runs=[],s='c'.repeat(64);
    const flow=mk(async x=>{
        sent.push(x);
        const {args,revision,control}=prepareRevision(cache,s,x);
        const meta=revision??control.data;
        const ref={ref:meta.ref,version:meta.version,lines:meta.lines};
        if(!args)return good({source_revision:ref});
        runs.push(args);
        return args.code.includes('// 0')?{isError:true,structuredContent:{state:'failed',source_revision:ref}}:success({source_revision:ref});
    });
    const start={language:'python',mode:'isolated',code_ref:'first',args:['21'],code:'import sys\nx=int(sys.argv[1])\nprint(x // 0)'};
    const first=await flow.native(start).then(()=>assert.fail('failure expected'),error=>error);
    assert.equal(flow.ref(first),'first');
    const changes=[{start:3,expected:'print(x // 0)',text:'print(x * 2)'}];
    await assert.rejects(flow.edit(first,[{...changes[0],expected:'print(0)'}],{args:['21'],code_ref:'next'}),/expected/);
    assert.equal(runs.length,1);
    const fixed=await flow.edit(first,changes,{args:['21'],code_ref:'next'});
    const again=await flow.edit(flow.ref(fixed),'rerun',{args:['26']});
    assert.equal(flow.ref(again),'next');
    assert.equal(again.structuredContent.source_revision.version,2);
    await assert.rejects(flow.edit(first,changes,{args:['21']}),/Версия/);
    await assert.rejects(flow.edit(fixed,'rerun'),/args/);
    const fork=await flow.edit(first,{action:'fork',changes,run:false});
    assert.notEqual(flow.ref(fork),'first');
    assert.deepEqual(runs.map(x=>x.args[0]),['21','21','26']);
    assert.equal(runs[1].code,runs[2].code);
    assert.equal(runs[1].language,'python');
    assert.equal(runs[1].mode,'isolated');
    assert.equal(runs[1].code.split('\n')[2],'print(x * 2)');
    assert.equal(sent.filter(x=>Object.hasOwn(x,'code')).length,1);
    assert(sent.slice(1).every(x=>x.edit&&x.output_format==='raw'&&x.title.length>0));
});
test('Protection checks original lines, spaces, CRLF and ranges before any mutation',()=>{
    const before='head\r\n    x\r\nlast\r\n';
    const guarded=[{start:2,end:3,expected:'    x\nlast',text:'z'}];
    assert.equal(replaceLines(before,guarded).code,'head\r\nz\r\n');
    assert.equal(replaceLines(before,[{...guarded[0],expected:'    x\r\nlast',text:null}]).code,'head\r\n');
    assert.throws(()=>replaceLines(before,[{...guarded[0],expected:'x\nlast'}]),/expected/);
    assert.throws(()=>replaceLines(before,[{start:2,end:1,expected:'',text:'x'}]),/expected/);
    assert.throws(()=>replaceLines(before,[{start:1,text:null},{start:3,text:'!',expected:'no'}]),/expected/);
    assert.equal(replaceLines('A\n\nC',[{start:2,text:'B',expected:''}]).code,'A\nB\nC');
});
test('No dispatch when identifiers or operations are mixed',async()=>{
    let n=0;
    const f=mk(async()=>{n++});
    for(const r of ['', 'n n','a'.repeat(65),'00000000-0000-0000-0000-000000000001',{},initial,good({job_id:'not-an-id'})]){
        await assert.rejects(f.edit(r,'rerun'));
    }
    for(const key of ['code','script_path','op','job_id','edit','cwd','values','project']){
        await assert.rejects(f.edit('r','rerun',{[key]:'invalid'}));
    }
    await assert.rejects(f.edit('r',{ref:'overwritten'}));
    assert.equal(n,0);
});
test('A matching wait retains the original receipt on both success and failure',async()=>{
    for(const failed of [true,false]){
        let n=0;
        const f=mk(async x=>++n===1?initial:failed?
            {isError:true,structuredContent:{job_id:'job',state:'failed'}}:success({job_id:'job'}));
        const r=await f.native({code:'noop()'}).catch(e=>e);
        assert.equal(r instanceof Error,failed);
        assert.equal(f.ref(r),'qty');
        assert.equal(n,2);
    }
});
test('A foreign wait or revision never becomes the next edit target',async()=>{
    for(const bad of [{job_id:'stranger'},{job_id:'job',source_revision:{ref:'foreign'}}]){
        let n=0;
        const f=mk(async()=>++n===1?initial:success(bad));
        const r=await f.native({code:'noop()'}).catch(e=>e);
        assert(r instanceof Error);
        assert.throws(()=>f.ref(r));
    }
});
test('Model accounting accepts zero and included cache, rejects an impossible subtotal',()=>{
    const f=createFlow({});
    f.profile({input_tokens:4,cached_tokens:4,output_tokens:0});
    assert.throws(()=>f.profile({input_tokens:4,cached_tokens:8}),/Кэшированные/);
});
