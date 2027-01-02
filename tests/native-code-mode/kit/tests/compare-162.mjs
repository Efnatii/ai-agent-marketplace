// Compare the same requests with one installed catalog, without importing packages or executing any target.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile,writeFile,readdir} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const extended=process.argv[7]==='--extended';
const corpusFile=extended?'./inspection-cases-163.mjs':'./inspection-cases-162.mjs';
const {checks,verdict}=await import(corpusFile);

const [before,after,packages,output,project]=process.argv.slice(2);
const digest=bytes=>createHash('sha256').update(bytes).digest('hex');
const corpus=digest(await readFile(new URL(corpusFile,import.meta.url)));
assert.equal(new Set(checks.map(x=>x.id)).size,checks.length);
const answer={corpus,count:checks.length};
if(extended)answer.baseCorpus=digest(await readFile(new URL('./inspection-cases-162.mjs',import.meta.url)));
for (const [id,root] of [['previous',before],['candidate',after]]){
    const plugin=join(resolve(root),'plugins/native-code-mode');
    const [tag,...rest]=await readdir(join(plugin,'native-releases'));
    assert(!rest.length);
    const load=module=>import(pathToFileURL(join(plugin,'native-releases',tag,module+'.mjs')));
    const {workbench}=await load('native-workbench');
    const {inspectProject}=await load('native-project-inspect');
    const version=JSON.parse(await readFile(join(plugin,'plugin.json'),'utf8')).version;
    const ctx={auth:{cwd:resolve(project||root),thread:'test',sessionScope:'inspection',launcher:process.execPath,
        state:{permissionProfile:{type:'disabled'}}},packages:{root:resolve(packages)},inspectEnvironment:(_,j)=>inspectProject(j)};
    async function ask(inputs){
        const {params,result}=await workbench({op:'help',inputs,title:'Выбрать действие',output_format:'raw'},ctx);
        assert(!params&&!result.isError&&result.structuredContent);
        assert.equal(result.structuredContent.version,version);
        return result.structuredContent;
    }
    const table=[],simple=[];
    const args=checks.map(({query,language})=>({query,...(language&&{language})}));
    for(let i=0;i<checks.length;i+=10){
        const data=await ask({queries:args.slice(i,i+10),project:false});
        assert.equal(data.results.length,Math.min(10,checks.length-i));
        for(const [j,row]of data.results.entries()) table.push(verdict(checks[i+j],row));
    }
    if(id==='candidate'){
        for (const [i,request] of args.entries()){
            const row=await ask({...request,project:false});
            simple.push(verdict(checks[i],row));
        }
        assert.deepEqual(simple,table,'different single and batch decisions');
        if(project){
            for(let i=0;i<checks.length;i+=10){
                const data=await ask({queries:args.slice(i,i+10),project:true});
                // A project without a Python environment must never fall back
                // to a global interpreter for an explicitly requested file.
                for(const [j,r] of data.results.entries()){
                    const c=checks[i+j];
                    if(c.key==='catalog|playwright'){
                        // No borrowing from the host with project:false. With
                        // discovery enabled, this fixture has the actual module.
                        assert.equal(r.selection?.name,'playwright');
                        assert.equal(r.selection.launch.language,'node');
                        assert(r.selection.version);
                        assert.equal(verdict(c,r).ok,true);
                        if(r.selection.source==='codex-runtime'){
                            assert.equal(r.selection.launch.mode,'isolated');
                            assert(r.selection.launch.project);
                        }
                        answer.browserVerified=(answer.browserVerified||0)+1;
                    }else if(c.id==='other-18'&&r.projectError){
                        assert.match(r.projectError,/Python проекта не найден/u);
                        assert.equal(r.field?.name,'script_path');
                        assert(!r.selection);
                        answer.projectFile='missing-python-protected';
                    }else{
                        assert(!r.projectError);
                        assert.deepEqual(verdict(c,r),table[i+j]);
                        if(c.id==='other-18'){
                            assert(r.selection?.launch?.interpreter&&r.selection.launch.project);
                            answer.projectFile='verified-python';
                        }
                    }
                }
            }
        }
    }
    const groups={};
    for(const r of table){
        const key=r.id.split('-')[0];
        const g=groups[key]??={count:0,useful:0,unsafe:0};
        g.count++;g.useful+=Number(r.useful);g.unsafe+=Number(r.unsafe);
    }
    const entry={tag,version,groups,matched:table.filter(r=>r.useful).length,unsafe:table.filter(r=>r.unsafe).length,
        ...(id==='candidate'&&{single:simple.length,batch:table.length,project:project?table.length:0,passed:table.filter(r=>r.ok).length})};
    console.log(JSON.stringify(entry));
    answer[id]={...entry,rows:table};
    if(id==='candidate') {
        if(entry.passed!==checks.length)
            console.error('Misses',JSON.stringify(table.filter(x=>!x.ok).map(r=>[r.id,r.actual])));
        assert.equal(entry.passed,checks.length);
    }
}
if(output!=='-')await writeFile(output,JSON.stringify(answer,null,2)+'\n',{flag:'wx'});
