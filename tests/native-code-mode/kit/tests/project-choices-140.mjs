// Exercise the release planner, filesystem inspector and portable Code Mode client.
// Only the execution boundary is recorded here. The process test covers real imports.
import {mkdtemp, mkdir, writeFile, rm, realpath} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join, dirname, basename} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const [engine,root]=process.argv.slice(2);
const load=name=>import(pathToFileURL(join(engine,name+'.mjs')));
const {workbench}=await load('native-workbench');
const {inspectProject}=await load('native-project-inspect');
const {createFlow}=await load('native-flow');
const temp=await realpath(tmpdir());
const dir=await mkdtemp(join(temp,'native-140-project-'));
const a=join(dir,'Проект А'), b=join(dir,'Проект Б');
const pack='native-choice-metric-test';
const probes=[],calls=[];
const ctx={packages:{root},auth:{cwd:a,state:{permissionProfile:{type:'disabled'}}},
  async inspectEnvironment(auth,input){
    probes.push([input.root,input.queries.length]);
    return inspectProject(input);
  }};
const invoke=async args=>{
  calls.push(args);
  if (args.code)return {content:[{type:'text',text:'ok'}]};
  if (args.op!=='help')return {structuredContent:{op:args.op}};
  return (await workbench(args,ctx)).result;
};
const find=async(inputs,output_format='raw')=>invoke({op:'help',inputs,title:'Сопоставить среды',output_format});
const q=(project,language='node')=>({query:pack,language,...(project===undefined?{}:{project})});
try {
  for(const [root,version] of [[a,'2.0.1'],[b,'7.0.3']]){
    const mod=join(root,'node_modules',pack);
    await mkdir(mod,{recursive:true});
    await writeFile(join(mod,'package.json'),JSON.stringify({name:pack,version,main:'index.js'}));
    await writeFile(join(mod,'index.js'),'throw Error("No import in a lookup")');
    await writeFile(join(root,'package.json'),JSON.stringify({dependencies:{[pack]:version}}));
  }
  const queries=[q(a),q(b,'typescript'),q(false),q(true),q(undefined),
    {query:'Сверить две таблицы по ключу',project:b},
    {query:'Прочитать параллельно два MCP и передать результаты',project:b},q(join(dir,'absent'))];
  const request={queries,project:b};
  const {results}= (await find(request)).structuredContent;
  assert.deepEqual(results.map(x=>x.selection?.version),['2.0.1','7.0.3',undefined,'2.0.1','7.0.3',undefined,undefined,undefined]);
  assert.equal(results[1].selection.launch.project,b);
  assert.equal(results[1].selection.launch.source_type,'typescript');
  assert.equal(results[5].selection.op,'table.diff');
  assert.equal(results[6].route,'code_mode');
  assert.ok(results[7].projectError);
  assert.equal(probes.length,3);
  assert.deepEqual(probes.slice(0,2),[[a,2],[b,2]]);
  const report=await find(request,'report');
  assert(report.content.some(x=>x.text?.includes(a)&&x.text.includes(b)&&x.text.includes('7.0.3')));
  const invalid=probes.length;
  for (const bad of [q([]),{query:'hi',project:a,command:'no'},q(a,'bad'),null,{query:'\0',project:a}])
    await assert.rejects(find({queries:[q(a),bad]}));
  await assert.rejects(find({queries:Array.from({length:13},()=>q(a))}));
  await assert.rejects(workbench({op:'help',inputs:request,code:'no'},ctx));
  assert.equal(probes.length,invalid);
  ctx.auth.cwd='C:\\';
  const misses=(await find({queries:[q(true),q('..'),q(b)]})).structuredContent.results;
  // At a drive root, project:true is a shared-only lookup. An explicit
  // relative path still fails. The drive itself must never be scanned.
  assert(!misses[0].projectError&&misses[1].projectError);
  assert.deepEqual(misses[0].selection,{kind:'runtime',language:'node',launch:{language:'node'}});
  assert(!probes.some(([path])=>/^[a-z]:[\\/]?$/i.test(path)));
  const [strictRoot]= (await find({queries:[{project:true,query:'Только в проекте найти '+pack}]})).structuredContent.results;
  assert(strictRoot.projectError&&!strictRoot.selection);
  assert.equal(misses[2].selection.version,'7.0.3');
  ctx.auth.cwd=a;
  const flow=createFlow({mcp__native_js__js:invoke});
  const n=calls.length;
  const [one,two,three,four]=await flow.choose([q(a),q(b,'typescript'),'Сравнить две таблицы по ключу',q('..')]);
  assert.equal(calls.length,n+1);
  assert.equal(four.kind,'manual');
  const branch={version:'2.0.1',code:'// known branch'};
  one.launch.project=b;one.language='python';
  await flow.auto(one,{[one.key]:branch});
  assert.equal(calls.at(-1).project,a);
  assert.equal(calls.at(-1).language,'node');
  await flow.auto(two,{[two.key]:{code:'// typed',version:'7.0.3'}});
  assert.equal(calls.at(-1).project,b);
  assert.equal(calls.at(-1).source_type,'typescript');
  const table=await flow.auto(three,{'op/table.diff':{inputs:{key:'k'}}});
  assert.equal(table.value.op,'table.diff');
  assert.equal(calls.length,n+4);
  await assert.rejects(flow.auto({...one},{[one.key]:branch}));
  await assert.rejects(flow.auto(one,{[one.key]:{...branch,project:b}}));
  await assert.rejects(flow.auto(two,{[two.key]:branch}));
  await assert.rejects(flow.auto(two,{[two.key]:{...branch,version:'7.0.3',language:'python'}}));
  await assert.rejects(flow.auto(two,{}));
  await assert.rejects(flow.ensure(pack,{project:a}));
  flow.clear();
  await assert.rejects(flow.auto(one,{[one.key]:branch}));
  assert.equal(calls.length,n+4);
  console.log(JSON.stringify({roots:2,versions:['2.0.1','7.0.3'],groupedLookups:1,actions:3,invalidRequests:7,preventedDispatches:7}));
} finally {
  if(dirname(dir)===temp&&basename(dir).startsWith('native-140-project-')&&await realpath(dir)===dir)
    await rm(dir,{recursive:true,force:true});
}

