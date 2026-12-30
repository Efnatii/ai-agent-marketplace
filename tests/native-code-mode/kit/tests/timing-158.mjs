// Same installed package, explicit project with dependencies, no launch or model calls.
import {readFileSync,readdirSync} from 'node:fs';
import {writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {performance} from 'node:perf_hooks';
import assert from 'node:assert/strict';
const [baseline,candidate,folder,packages,out]=process.argv.slice(2);
const project=resolve(folder);
const measured=['playwright','docx'];
const meta=path=>JSON.parse(readFileSync(path,'utf8'));
async function make(location){
    const [engine,...others]=readdirSync(join(location,'native-releases'));
    assert.equal(others.length,0);
    const base=join(location,'native-releases',engine);
    const src=file=>import(pathToFileURL(join(base,'native-'+file+'.mjs')));
    const {workbench}=await src('workbench');
    const {inspectProject}=await src('project-inspect');
    const context={packages:{root:packages},auth:{cwd:project,state:{permissionProfile:{type:'disabled'}}},inspectEnvironment:(_,p)=>inspectProject(p)};
    return async function measure(query,version){
        const req={op:'help',title:'Подобрать пакет проекта',inputs:{project:true,query,language:'node'},output_format:'raw'};
        const start=performance.now();
        const {result}=await workbench(req,context);
        const elapsed=performance.now()-start;
        assert(!result.isError);
        const {selection:s,version:v}=result.structuredContent;
        assert(s?.name===query&&s.language==='node'&&v===version,JSON.stringify([query,s?.name,v]));
        return {ms:Number(elapsed.toFixed(4)),version:s.version,launch:s.launch?.mode??null};
    };
}
const before=await make(baseline),after=await make(candidate);
const proof={versions:['1.0.57','1.0.58'],warmups:2,rows:[]};
for(const query of measured){
    const pkg=meta(join(project,'node_modules',query,'package.json'));
    for(let i=-proof.warmups;i<20;i++){
        const pair={query,number:i+1,order:i%2?'BA':'AB'};
        for(const key of pair.order)pair[key]=await(key==='A'?before:after)(query,key==='A'?'1.0.57':'1.0.58');
        assert.equal(pair.A.version,pkg.version);
        assert.equal(pair.B.version,pkg.version);
        if(i>=0)proof.rows.push(pair);
    }
}
const q=(a,p)=>a.slice().sort((x,y)=>x-y)[Math.ceil(p*a.length)-1];
const result=measured.map(query=>{
    const pairs=proof.rows.filter(p=>p.query===query);
    return [query,...['A','B'].map(k=>[q(pairs.map(r=>r[k].ms),.5),q(pairs.map(r=>r[k].ms),.9)]),pairs.filter(r=>r.A.ms>r.B.ms).length];
});
if(out!=='-')await writeFile(out,JSON.stringify(proof,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(result));
