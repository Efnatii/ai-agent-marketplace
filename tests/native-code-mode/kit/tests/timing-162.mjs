// Warm lookup only. No server startup, LLM, execution or project metadata outside the installed catalog.
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {readFile,writeFile,readdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {performance} from 'node:perf_hooks';
const extended=process.argv[6]==='--extended';
const {checks,verdict}=await import(extended?'./inspection-cases-163.mjs':'./inspection-cases-162.mjs');

const [before,after,packages,path]=process.argv.slice(2);
const sha=b=>createHash('sha256').update(b).digest('hex');
const hosts=[];
for(const base of [before,after]){
    const root=resolve(base),plugin=join(root,'plugins/native-code-mode');
    const folder=join(plugin,'native-releases');
    const [tag,...rest]=await readdir(folder);
    assert(!rest.length);
    const {workbench}=await import(pathToFileURL(join(folder,tag,'native-workbench.mjs')));
    const version=JSON.parse(await readFile(join(plugin,'plugin.json'))).version;
    const ctx={auth:{thread:'timing',sessionScope:'timing',launcher:process.execPath,cwd:root,
        state:{permissionProfile:{type:'disabled'}}},packages:{root:resolve(packages)}};
    const run=async items=>{
        const arg=items.map(({query,language})=>language?{query,language}:{query});
        const inputs={project:false,...(arg.length===1?arg[0]:{queries:arg})};
        const start=performance.now();
        const {result}=await workbench({op:'help',title:'Подобрать инструмент',inputs,output_format:'raw'},ctx);
        const ms=performance.now()-start;
        assert(!result.isError&&result.structuredContent?.version===version);
        const rows=arg.length===1?[result.structuredContent]:result.structuredContent.results;
        assert.equal(rows.length,items.length);
        return {ms,matched:rows.filter((row,i)=>verdict(items[i],row).ok).length};
    };
    hosts.push({tag,version,inventory:sha(await readFile(join(root,'inventory.json'))),run});
}
const data={hosts:hosts.map(({run,...label})=>label),node:process.versions.node,
    mode:'warm local help, project=false, no model or tool execution',pairs:20,scenarios:{}};
const groups={
    linked:['previous-1','previous-2','previous-3','previous-4','previous-6','previous-7','previous-8','previous-9','previous-10','previous-11'],
    inspection:['analysis-1','analysis-2','analysis-4','analysis-5','analysis-9','analysis-10','analysis-11','analysis-13','analysis-14','analysis-15'],
    tables:['other-6','other-7','other-8','other-9','other-10','other-11','other-12','other-15','other-16','other-17'],
    packages:['other-local-10','other-local-11','other-local-12','other-local-13','other-local-14','other-local-15','other-local-16','other-local-17','other-local-18','other-local-19'],
    powershell:['analysis-1']
};
if(extended){
    groups.errors=['diagnostic-1','diagnostic-2','diagnostic-3','diagnostic-8','diagnostic-10','diagnostic-15','diagnostic-18','diagnostic-22','past-1','past-3'];
    groups.pictures=['raster-1','raster-2','raster-3','raster-4','raster-6','raster-8','raster-10','other-image-1','other-image-5','other-image-6'];
}
const round=n=>Number(n.toFixed(4));
for(const [key,ids] of Object.entries(groups)){
    const items=ids.map(id=>checks.find(x=>x.id===id));
    assert(items.every(Boolean));
    const raw=[],correct=[];
    for(let i=-4;i<20;i++){
        const pair=[];
        for(const k of i%2?[1,0]:[0,1]){
            const {ms,matched}=await hosts[k].run(items);
            correct[k]??=matched;
            assert.equal(matched,correct[k]);
            if(k)assert.equal(matched,items.length);
            pair[k]=round(ms);
        }
        if(i>=0)raw.push(pair);
    }
    const stats=hosts.map((_,i)=>{
        const v=raw.map(pair=>pair[i]).sort((a,b)=>a-b);
        return {median:round((v[9]+v[10])/2),p90:v[17],correct:correct[i]};
    });
    data.scenarios[key]={ids,stats,raw};
    console.log(key,JSON.stringify(stats));
}
await writeFile(path,JSON.stringify(data,null,2)+'\n',{flag:'wx'});
