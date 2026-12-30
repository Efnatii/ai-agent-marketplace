// Differential routing check. Calls only op:help. Never runs the suggested operation.
import {resolve,join} from 'node:path';
import {readdir,readFile,writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const [plugin,packages,project,out,mode='single',dataset='misuse-157.json']=process.argv.slice(2);
const [tag,...others]=await readdir(join(plugin,'native-releases'));
assert.equal(others.length,0);
const src=join(plugin,'native-releases',tag);
const load=name=>import(pathToFileURL(join(src,'native-'+name+'.mjs')));
const {workbench}=await load('workbench');
const {inspectProject}=await load('project-inspect');
const bytes=await readFile(resolve(import.meta.dirname,dataset));
const cases=JSON.parse(bytes);
const context={auth:{cwd:project,state:{permissionProfile:{type:'disabled'}}},packages:{root:packages},
  inspectEnvironment:(_,args)=>inspectProject(args)};
const id=row=>{
    const x=row.selection||{},f=row.field||{};
    if(row.route||row.hostTool)return row.route||row.hostTool;
    if(x.op)return x.op;
    if(x.name)return [x.language,x.name,x.launch?.mode].filter(Boolean).join('/');
    if(f.sourceText)return 'sourceText';
    if(f.ambiguousScript)return 'clarify';
    if(x.file)return 'script_path';
    if(f.name)return f.name+(f.action?'.'+f.action:'')+(typeof f.run==='boolean'?(f.run?':yes':':no'):'');
    return x.language||row.proposal?.kind||'-';
};
const rows=[];
const size=mode==='batch'?12:1;
for(let k=0;k<cases.length;k+=size){
    const group=cases.slice(k,k+size);
    const queries=group.map(({query,language})=>({query,...(language&&{language})}));
    const t=performance.now();
    const {result}=await workbench({title:'Выбрать действие',op:'help',inputs:mode==='batch'?{queries}:queries[0],output_format:'raw'},context);
    assert(!result.isError);
    const data=result.structuredContent;
    const answers=mode==='batch'?data.results:[data];
    assert.equal(answers.length,group.length);
    for(const [i,a]of answers.entries()){
        const c=group[i],actual=id(a),expected=c.expected;
        const ok=(expected.split('|').includes(actual)&&(!c.require||c.require.every(str=>JSON.stringify(a).includes(str))));
        rows.push({id:c.id,actual,ok,...(!ok&&{generic:a.field?.name??a.selection?.kind??'none',suggestions:Object.keys(a.operations??{}).slice(0,2)}),
          ...(i===0&&{groupMs:+(performance.now()-t).toFixed(3)})});
    }
}
const digest=createHash('sha256').update(bytes).digest('hex');
const summary={tag,mode,digest,rows,passed:rows.filter(x=>x.ok).length};
if(out!=='-')await writeFile(out,JSON.stringify(summary,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({passed:summary.passed,count:rows.length,missing:rows.filter(v=>!v.ok).map(v=>[v.id,v.actual])}));
