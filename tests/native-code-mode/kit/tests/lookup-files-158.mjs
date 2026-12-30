// Count calls of documented fs APIs in this one local, isolated test process.
// These are API calls. Kernel disk reads and filesystem caching are not measured.
import fs from 'node:fs';
import promises from 'node:fs/promises';
import {syncBuiltinESMExports} from 'node:module';
import {pathToFileURL} from 'node:url';
import {join,resolve} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const [a,b,folder,packages,out]=process.argv.slice(2);
const project=resolve(folder);
const versions=['1.0.57','1.0.58'];
const engines=[],rows=[],undo=[];
const queries=['playwright','docx'];
let log;
for(const [tool,prefix] of [[fs,'fs'],[promises,'promise']]){
    for(const name of ['access','exists','open','readFile','stat','lstat','realpath','readdir','readlink'].flatMap(k=>[k,k+'Sync'])){
        if(typeof tool[name]!=='function')continue;
        const fn=tool[name];
        const wrapped=function(path,...args){
            if(log)log.push([prefix+'.'+name,String(path)]);
            return Reflect.apply(fn,this,[path,...args]);
        };
        Object.assign(wrapped,fn);
        tool[name]=wrapped;
        undo.push(()=>{tool[name]=fn});
    }
}
syncBuiltinESMExports();
try{
    for(const [index,plugin]of [a,b].entries()){
        const [engine,...others]=fs.readdirSync(join(plugin,'native-releases'));
        assert.equal(others.length,0);
        const file=name=>pathToFileURL(join(plugin,'native-releases',engine,'native-'+name+'.mjs'));
        const {workbench}=await import(file('workbench'));
        const {inspectProject}=await import(file('project-inspect'));
        const ctx={packages:{root:packages},auth:{cwd:project,state:{permissionProfile:{type:'disabled'}}},inspectEnvironment:(_,p)=>inspectProject(p)};
        engines.push(async query=>{
            const items=log=[];
            try{
                const {result}=await workbench({op:'help',title:'Выбрать библиотеку',inputs:{project:true,query,language:'node'},output_format:'raw'},ctx);
                const {selection:s,version:v}=result.structuredContent;
                assert(s.name===query&&v===versions[index]&&s.language==='node');
                assert(items.length>0);
                const local=s=>s.toLowerCase().replaceAll('\\','/');
                const norm=items.map(([method,id])=>{
                    const loc=local(id),prefix=local(join(plugin,'native-releases',engine));
                    return method+' '+(loc.startsWith(prefix+'/')?'[engine]'+loc.slice(prefix.length):loc);
                }).sort();
                return {items,norm,version:s.version};
            }finally{log=null}
        });
    }
    for(const query of queries){
        for(let i=0;i<3;i++){
            const order=i===1?[1,0]:[0,1],answers=[];
            for(const step of order)answers[step]=await engines[step](query);
            assert.equal(answers[0].version,answers[1].version);
            const signatures=answers.map(x=>x.items.map(([a,k])=>a+' '+k).sort());
            const calls=answers.map(x=>Object.fromEntries([...new Set(x.items.map(a=>a[0]))].sort().map(k=>[k,x.items.filter(y=>y[0]===k).length])));
            const equal=JSON.stringify(signatures[0])===JSON.stringify(signatures[1]);
            const relativeEqual=JSON.stringify(answers[0].norm)===JSON.stringify(answers[1].norm);
            const versionPaths=answers.map(r=>r.norm.filter(k=>k.includes(' [engine]/')).length);
            rows.push({query,pass:i+1,order,version:answers[0].version,equal,relativeEqual,versionPaths,calls,totals:signatures.map(x=>x.length)});
        }
    }
}finally{
    undo.forEach(fn=>fn());
    syncBuiltinESMExports();
}
const digest=x=>createHash('sha256').update(x).digest('hex');
const record={inventory:digest(await promises.readFile(resolve(b,'../../inventory.json'))),versions,driver:digest(await promises.readFile(import.meta.filename)),rows};
await promises.writeFile(out,JSON.stringify(record,null,2)+'\n',{flag:'wx'});
console.log(rows.map(r=>[r.query,r.totals,r.equal,r.relativeEqual,r.versionPaths]));
