// Code Mode programs are inert data. Parse without executing their content.
import test from 'node:test';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
const root=process.env.NATIVE_TEST_PLUGIN || resolve(import.meta.dirname,'../plugins/native-code-mode');
import {mkdtemp,writeFile,unlink,rmdir} from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
const {audit,auditFile}=await import(pathToFileURL(resolve(root,'skills/native-optimize/scripts/review.mjs')));
const invoke='tools.mcp__native_js__js';
const send=expr=>'await '+invoke+'({code:'+expr+'})';
const code='load("source").replace("x","y")';
const tests=[
    ['direct source',send(code),'SRC01'],
    ['explicit request alias','const issue='+invoke+';await issue({code:'+code+'})','SRC01'],
    ['alias of alias','const call='+invoke+',send=call;await send({code:'+code+'})','SRC01'],
    ['destructured alias','const {mcp__native_js__js:run}=tools;await run({code:'+code+'})','SRC01'],
    ['spread request','const req={code:'+code+'};await '+invoke+'({...req,title:"Исправляю расчёт"})','SRC01'],
    ['nested source','const t={v:'+code+'};'+send('t.v'),'SRC01'],
    ['field on stored record',send('load("run").source.replaceAll("i","j")'),'SRC01'],
    ['direct property assignment','const q={};q.code='+code+';await '+invoke+'(q)','SRC01'],
    ['earlier program stays available','const p="print(3)";'+send('p')+';'+send('p.replace("3","4")'),'SRC01'],
    ['self assignment','let s=load("old");s=s.replace("i","j");'+send('s'),'SRC01'],
    ['array of lines','const list=load("program").split("\\n");list[2]="abc";'+send('list.join("\\n")'),'SRC01'],
    ['destructured input','const {code:prior}=load("r");'+send('prior.replace("n","m")'),'SRC01'],
    ['flow auto intermediate','const q={code:'+code+'};await flow.auto(pick,{"node/playwright":q})','SRC01'],
    ['stored argument routed through known wrapper','await eval(load("n"))({code:'+code+'})','SRC01'],
    ['edit source returned from show','const old=await flow.edit("calc","show");'+send('old.structuredContent.code.replace("1","2")'),'SRC01'],
    ['replace title','await '+invoke+'({title:load("title").replace("x","y"),edit:{ref:"a",action:"rerun"}})'],
    ['replace inside a new program',send(JSON.stringify('const v="x".replace("x","y"); console.log(v)'))],
    ['shadowed function','const issue='+invoke+';async function route(issue){await issue({code:'+code+'})}'],
    ['overwritten intermediate','const q={code:'+code+'};q.code="new input";await '+invoke+'(q)'],
    ['overwritten spread','const req={code:'+code+'};await '+invoke+'({...req,code:"new input"})'],
    ['spread wins','const q={code:'+code+'},ok={code:"print(3)"};await '+invoke+'({...q,...ok})'],
    ['unrelated helper','await save({code:'+code+'})'],
    ['ordinary data','await '+invoke+'({code:"print(native_values)",language:"python",inputs:{s:'+code+'}})'],
    ['data inserted into code',send('"use("+load("value")+")"'),'SRC02'],
    ['mixed data string',send('"print(" + JSON.stringify(load("v")) + ")"'),'SRC02'],
    ['explicit chunk bound','for(let i=0;i<names.length;i+=4)await Promise.allSettled(names.slice(i,i+4).map(x=>tools.mcp__docs__read({x})))'],
    ['unbounded input','await Promise.allSettled(names.slice(0,unknown).map(x=>tools.mcp__docs__read({x})))','FLOW03'],
    ['unrelated offset','await Promise.allSettled(names.slice(i,j+4).map(x=>tools.mcp__docs__read({x})))','FLOW03'],
    ['unknown size of spread','await Promise.allSettled([...names].map(x=>tools.mcp__docs__read({x})))','FLOW03'],
    ['explicit session','await Promise.allSettled(['+invoke+'({language:"python",mode:"session",code:"a=3"}),'+invoke+'({language:"python",mode:"session",code:"a=4"})])','FLOW04'],
    ['different sessions','await Promise.allSettled(['+invoke+'({language:"python",session_id:"a",code:"a=3"}),'+invoke+'({language:"python",session_id:"b",code:"a=4"})])'],
    ['independent isolated programs','await Promise.allSettled(['+invoke+'({language:"python",mode:"isolated",code:"a=3"}),'+invoke+'({language:"python",mode:"isolated",code:"a=4"})])'],
    ['Node receives second argument deliberately','await '+invoke+'({language:"node",mode:"isolated",args:["a","b"],code:"console.log(process.argv[2])"})'],
    ['scope exit','{const run='+invoke+'}await run({code:'+code+'})'],
    ['command alias after assignment','let run='+invoke+';run=other;await run({code:'+code+'})'],
    ['unknown imported helper stays unknown','await eval(load("other"))({code:'+code+'})']
];
for(const [label,src,expected]of tests)test(label,()=>{
    const out=audit(src,{wrappers:{n:'request'}});
    assert.equal(out.skipped,undefined);
    assert.deepEqual([...new Set(out.signals.map(v=>v.rule))],expected?[expected]:[]);
});
const save='store("cell-key",load("origin").replace("one","two"))';
const use=send('load("cell-key")');
for(const [task,commands,n]of [
    ['store and later load',[save,use],1],
    ['last permitted cell',[save,...Array(15).fill('text(1)'),use],1],
    ['expired evidence',[save,...Array(16).fill('text(1)'),use],0],
    ['title instead of code',[save,'await '+invoke+'({title:load("cell-key"),edit:{ref:"a",action:"rerun"}})'],0],
    ['overwritten input',[save,'store("cell-key","new")',use],0],
    ['different keys',[save,send('load("other")')],0],
    ['function never called',['function f(){'+save+'}',use],0],
    ['conditional store',['if(unknown)'+save,use],0],
    ['compacted',[save,{type:'compacted'},use],0],
    ['other session',[save,{type:'session_meta'},use],0],
    ['unparseable source',[save,'[',use],0],
    ['aborted turn',[save,{type:'event_msg',payload:{type:'turn_aborted'}},use],0]
])test(task,async()=>{
    const dir=await mkdtemp(join(tmpdir(),'native-usage-'));
    const file=join(dir,'synthetic.jsonl');
    try{
        const events=commands.map(input=>typeof input==='string'?{type:'response_item',payload:{type:'custom_tool_call',name:'exec',input}}:input);
        await writeFile(file,events.map(x=>JSON.stringify(x)).join('\r\n')+'\r\n',{flag:'wx'});
        const summary=await auditFile(file);
        assert.equal(summary.byType[1]??0,n);
        assert.equal(summary.byRule.SRC01?.cells??0,n);
        assert(!JSON.stringify(summary).includes('cell-key'));
    }finally{await unlink(file);await rmdir(dir)}
});
