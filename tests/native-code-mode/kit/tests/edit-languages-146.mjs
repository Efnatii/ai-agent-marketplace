// Each assertion follows one result from transport through the immutable journal.
import assert from 'node:assert/strict';
import {readFile, writeFile, readdir} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const [path, mode, destination] = process.argv.slice(2);
assert(['measure','verify'].includes(mode));
const root=resolve(path,'native-releases');
const [engine,...rest]=await readdir(root);
assert.equal(rest.length,0);
const source=name=>import(pathToFileURL(join(root,engine,name+'.mjs')).href);
const {extraLanguages}=await source('native-inline-routing');
const {codeBlock,codeFromRawRevision}=await source('native-raw-view');
const {recordedToolInvocation,recordedJob}=await source('native-code-mode-chat-records');
const runtimes=['javascript','typescript','python','powershell',...extraLanguages];
const files={javascript:'x.js',typescript:'x.ts',python:'x.py',powershell:'x.ps1',c:'x.c',cpp:'x.cc',csharp:'x.csx',rust:'x.rs',julia:'x.jl',lua:'x.lua',wasm:'x.wat',r:'x.R',matlab:'x.m',octave:'x.m',sql:'x.sql'};
assert.equal(runtimes.length,15);
const thread='isolated-verification',key='native-execution/revision', rawkey='native-execution/raw';
const report={engine,rows:[],denied:0};
const call=(args,res,server='native_js')=>({type:'event_msg',payload:{type:'item_completed',thread_id:thread,item:{type:'McpToolCall',server,tool:'js',arguments:args,status:'completed',result:res}}});
for (const language of runtimes) {
  const results={language,read:0,replay:0,display:0,edit:0,job:0,total:0};
  // Inline Node runs in the foreground. Direct script files can create jobs.
  for(const code of ['answer = 71','проба λ 🚀\n','msg="\x60\x60\x60\x60"\nvalue=30\r\n','v1\n\nv3']) {
    const fenced=codeBlock(code,language);
    const revision={ref:'probe@2',version:2,language,units:code.length,lines:code.split('\n').length,hunks:[{start:1,add:1,remove:['answer = 23']}]};
    const stored={...revision,from_raw:true};
    const meta={[key]:stored,[rawkey]:{source:fenced}};
    const edit={edit:{ref:'probe@1',changes:[{start:1,text:'answer = 71'}]}};
    const visible={type:'text',text:fenced+'\n\nanswer = 71'};
    const job={state:'running',job_id:'541de442-9151-44df-b4c2-6c25faf02499'};
    const r=call(edit,{content:[{type:'text',text:'stdout unrelated'}],_meta:meta,structuredContent:job});
    const p=recordedToolInvocation(r,thread);
    const a={script_path:files[language],...(['octave','matlab'].includes(language)?{language}:{})};
    const snap=call(a,{content:[visible],_meta:{[key]:revision},structuredContent:job});
    const q=recordedToolInvocation(snap,thread);
    const matches=x=>x?.source===code&&x?.revision?.version===2&&x.native.language===language&&x.revision.hunks?.[0]?.remove?.[0]==='answer = 23';
    results.read+=Number(codeFromRawRevision(stored,meta[rawkey])===code);
    results.replay+=Number(matches(p));
    results.display+=Number(matches(q));
    results.edit+=Number(recordedJob(r.payload.item)?.job_id===(language==='javascript'?undefined:job.job_id));
    results.job+=Number(recordedJob(snap.payload.item)?.job_id===job.job_id);
    results.total++;
    for(const broken of [fenced+'\nother',fenced.slice(1),fenced.slice(0,-1),codeBlock(code,language==='c'?'r':'c')]){
      assert.equal(codeFromRawRevision(stored,{source:broken}),undefined);
      report.denied++;
    }
    assert.equal(recordedToolInvocation(r,'separate'),undefined);
    const fake=structuredClone(r);
    fake.payload.item.result._meta[key].language='unrecognized';
    assert(!recordedToolInvocation(fake,thread)?.source);
    assert(!recordedToolInvocation(fake,thread)?.revision);
    report.denied+=2;
  }
  report.rows.push(results);
}
const failed=report.rows.filter(o=>['read','replay','display','job','edit'].some(k=>o[k]!==o.total));
console.log(engine,'checks',report.rows.length*4,'negatives',report.denied,'failed',failed.map(r=>r.language));console.log(failed.slice(0,2));
if (destination)await writeFile(destination,JSON.stringify(report,null,1)+'\n',{flag:'wx'});
if(mode==='verify')assert.deepEqual(failed,[]);
