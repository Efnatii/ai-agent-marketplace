// Portable local contracts. Node.js from the caller. No model, shell, or user profile.
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {join} from 'node:path';
import {readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';

const launch=promisify(execFile);
const dir=import.meta.dirname;
const root=join(dir,'..');
const files=['agent-rules','contract','flow-contract-153','flow','flow61','guidance-151',
    'recovery61','retention61','revision-flow-157','source-capacity','source-edits',
    'inspection-162','file-project-148','format-choices-136',
    'help-list-137','language-paths-142','node-diagnostics-147','node-format-147','node-input',
    'source-intent-148','source-selection-138','history-actions-135','package-catalog','widget-receipt'];
const report={
    inventory:createHash('sha256').update(await readFile(join(root,'inventory.json'))).digest('hex'),
    node:process.versions.node,
    results:[]
};
const env={...process.env};
for(const k of ['NATIVE_TEST_PLUGIN','NODE_OPTIONS','NODE_TEST_CONTEXT','NODE_TEST_REPORTER','NODE_TEST_REPORTER_DESTINATION'])delete env[k];
for(let i=0;i<files.length;i+=2){
    const answers=await Promise.allSettled(files.slice(i,i+2).map(async name=>{
        const file=join(dir,name+'.mjs');
        const contract=name==='flow-contract-153';
        const {stdout,stderr}=await launch(process.execPath,contract?[file]:['--test','--test-reporter=tap',file],
            {cwd:root,windowsHide:true,shell:false,env,timeout:180000,maxBuffer:2000000});
        let passed=0;
        if(contract){
            const summary=JSON.parse(stdout);
            assert.deepEqual(summary.failed,[]);
            passed=summary.total;
        }else{
            const n=label=>Number(new RegExp('^# '+label+' (\\d+)\\s*$','m').exec(stdout)?.[1]);
            assert.equal(n('fail')+n('cancelled')+n('skipped')+n('todo'),0,stdout.slice(-600));
            passed=n('pass');
            assert.equal(passed,n('tests'));
        }
        assert(Number.isSafeInteger(passed)&&passed>0);
        if(stderr.trim()&&!/ExperimentalWarning: SQLite/.test(stderr))console.error(stderr.slice(-340));
        return {name,passed,sha256:createHash('sha256').update(await readFile(file)).digest('hex')};
    }));
    for(const a of answers){
        if(a.status==='rejected'){
            console.error(a.reason?.stdout?.match(/not ok[\s\S]{0,910}/g)||a.reason?.stderr?.slice(-600)||String(a.reason));
            process.exitCode=1;
        }else{
            console.log(a.value.name,a.value.passed);
            report.results.push(a.value);
        }
    }
}
if(!process.exitCode){
    report.passed=report.results.reduce((n,r)=>n+r.passed,0);
    console.log('Passed',report.passed);
    if(process.argv[2])await writeFile(process.argv[2],JSON.stringify(report,null,2)+'\n',{flag:'wx'});
}
