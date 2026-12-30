import assert from 'node:assert/strict';

import {readdir, realpath, mkdtemp, mkdir, writeFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const plugin=resolve(process.argv[2]||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...rest]=await readdir(join(plugin,'native-releases'));
assert.equal(rest.length,0);
const src=join(plugin,'native-releases',tag);
const load=name=>import(pathToFileURL(join(src,'native-'+name+'.mjs')));
const {workbench}=await load('workbench');
const {prepareProjectCall}=await load('project');
const {inspectProject}=await load('project-inspect');

const fixture=await realpath(tmpdir());
const base=await mkdtemp(join(fixture,'native-project-155-'));
assert.equal(await realpath(base),base);
const app=join(base,'Модуль А'),other=join(base,'Замена Б'),common=join(base,'Общий');
const library='gaugekitng', module='measure-ring-qzx';
const python=root=>join(root,'.runtime','python','Scripts','python.exe');
const rules=[
  ['py','Найти установленный Python пакет bpy для headless Blender Cycles, версию пакета и интерпретатор проекта','bpy'],
  ['py','Найти установленный модуль bpy, версию и интерпретатор проекта','bpy'],
  ['py','Найти библиотеку «gaugekitng» в виртуальной среде проекта',library],
  ['py','Проверить версию пакета gaugekitng и интерпретатор проекта',library],
  ['py','Версия gaugekitng и интерпретатор проекта',library],
  ['py','Установлен ли gaugekitng в окружении проекта',library],
  ['py','Find installed gaugekitng package in the project environment',library],
  ['py','What is the version of module gaugekitng in the project venv?',library],
  ['node','Проверь версию библиотеки measure-ring-qzx в окружении проекта',module],
  ['node','Find installed Node package measure-ring-qzx in project node_modules',module],
  ['bun','Найти установленный пакет measure-ring-qzx в node_modules проекта',module],
  ['bun','Проверь установлен ли measure-ring-qzx в окружении проекта',module],
  ['env','Как передать интерпретатор проекта для Python?'],
  ['env','Проверить версию интерпретатора проекта'],
  ['env','Какие пакеты установлены в виртуальном окружении проекта Python?'],
  ['env','Find the interpreter in the project environment'],
  ['env','Как задать project при запуске модуля gaugekitng в окружении проекта?'],
  ['none','Найти установленный пакет missinglib-qzx и интерпретатор проекта'],
  ['none','Проверить установлен ли пакет gaugekitng вне окружения проекта',null,false],
  ['file','Запустить существующий файл build.py с интерпретатором проекта'],
  ['service','Подключись к запущенному Blender через MCP'],
  ['answer','What is a package in the project environment?'],
  ['answer','What is the version of module gaugekitng in the project venv? No tool calls.'],
  ['answer','Поясни только словами, как проверить версию пакета gaugekitng в окружении проекта'],
  ['env','Show the Python interpreter in the project environment'],
  ['py','Подбери Python проекта с уже установленным bpy, ставить второй экземпляр нельзя','bpy'],
  ['none','Подбери Python проекта с уже установленным bpy, ставить второй экземпляр нельзя',null,false],
];
async function make(root,version){
  const py=join(root,'.runtime','python'),site=join(py,'Lib','site-packages');
  for(const folder of [join(py,'Scripts'),site])await mkdir(folder,{recursive:true});
  await writeFile(join(py,'pyvenv.cfg'),'version = 3.13.12\n');
  await writeFile(python(root),'not an interpreter, metadata only');
  for(const name of ['bpy',library]){
    const dist=join(site,name+'-'+version+'.dist-info');
    await mkdir(dist);
    await writeFile(join(dist,'METADATA'),'Name: '+name+'\nVersion: '+version+'\n');
    await writeFile(join(site,name+'.py'),'raise Exception("no imports in discovery")\n');
  }
  const mod=join(root,'node_modules',module);
  await mkdir(mod,{recursive:true});
  await writeFile(join(mod,'package.json'),JSON.stringify({name:module,version,main:'index.js'}));
  await writeFile(join(mod,'index.js'),'throw Error("no imports in discovery")');
  await writeFile(join(root,'package.json'),JSON.stringify({dependencies:{[module]:version}}));
}
try{
  await mkdir(common);
  await make(app,'1.2.3');
  await make(other,'4.5.6');
  const probes=[];
  const auth={cwd:app,state:{permissionProfile:{type:'disabled'}}};
  const ctx={packages:{root:common},auth,inspectEnvironment:(_,params)=>{probes.push(params);return inspectProject(params)}};
  async function ask(inputs) {
    const {result}=await workbench({title:'Подобрать библиотеку',op:'help',inputs,output_format:'raw'},ctx);
    assert.ok(!result.isError,JSON.stringify(result.content).slice(0,155));
    return result.structuredContent;
  }
  const queries=rules.map(([type,query,name,project])=>({query,...(name&&{language:type==='py'?'python':type}),...(project===false&&{project})}));
  const rsp={results:[]};
  for(let i=0;i<queries.length;i+=12)rsp.results.push(...(await ask({queries:queries.slice(i,i+12),project:app})).results);
  const results=[];
  const record=(key,row,spec,root,version)=>{
    const [type,query,name]=spec;
    const pick=row.selection,field=row.field?.name,route=row.route;
    let pass=false;
    const lang=type==='py'?'python':type;
    if(name){
      pass=pick?.kind==='library'&&pick.language===lang&&pick.name===name&&pick.version===version&&
        pick.environment==='project'&&pick.launch?.project===root&&pick.launch.language===lang&&
        (lang!=='python'||pick.launch.interpreter===python(root))&&!row.proposal&&!route&&!field;
      if(pass&&lang==='python'){
        const call=prepareProjectCall({...pick.launch,code:'import '+name},auth);
        assert.equal(call.interpreter,python(root));assert.equal(call.cwd,root);
      }
    }else if(type==='env')pass=field==='project'&&!pick&&!route;
    else if(type==='none')pass=!pick&&!row.projectError&&!row.proposal&&field==='project';
    else if(type==='file')pass=Boolean(pick?.file&&pick.launch?.interpreter===python(root)&&field==='script_path');
    else if(type==='answer')pass=route==='answer'&&!pick;
    else if(type==='service')pass=!pick&&!row.proposal&&!field;
    results.push({key,type,query,expected:name??type,found:pick?.name??field??route??'none',
        language:pick?.language??null,env:pick?.environment??null,version:pick?.version??null,pass:!!pass});
  };
  rsp.results.forEach((row,i)=>record('batch-'+i,row,rules[i],app,'1.2.3'));
  for(const i of [0,4,5,7,9,10,13,17,19]){
    const row=await ask({...queries[i],project:true});
    record('single-'+i,row,rules[i],app,'1.2.3');
  }
  const cross=[0,4,9,10].flatMap(i=>[[i,app,'1.2.3'],[i,other,'4.5.6']]);
  const mixed=await ask({queries:cross.map(([i,project])=>({...queries[i],project}))});
  mixed.results.forEach((row,k)=>record('cross-'+k,row,rules[cross[k][0]],...cross[k].slice(1)));
  assert.equal(results.length,rules.length+9+cross.length);
  assert.ok(probes.length>0);
  const contract={};
  if(!process.argv.includes('--baseline')){
    const one=async(inputs)=>workbench({op:'help',title:'Прочитать среду проекта',inputs},ctx);
    const meta=await ask({project:true,query:rules[13][1]});
    assert.equal(meta.project.environments[0].interpreter,python(app));
    assert.equal(probes.at(-1).queries.length,0);
    contract.environmentOnly=true;
    const parts=[13,0,19,9,16,21].map(i=>queries[i]);
    const mixed=await ask({project:true,queries:parts});
    assert.deepEqual(probes.at(-1).queries.map(x=>x.query),[parts[1].query,parts[3].query]);
    assert.deepEqual(mixed.results.map(x=>x.selection?.name??x.field?.name??x.route),
      ['project','bpy','script_path',module,'project','answer']);
    assert.equal(mixed.results[2].selection.launch.interpreter,python(app));
    contract.mixedPositions=true;
    const report=(await one({project:true,query:queries[0].query})).result.content;
    assert.ok(report.some(x=>x.type==='text'&&x.text.includes('bpy')&&x.text.includes('1.2.3')));
    contract.report=true;
    const before=probes.length;
    await assert.rejects(ask({query:queries[0].query,project:join(base,'нет проекта')}),/недоступен/);
    assert.equal(probes.length,before+1);
    contract.unavailable=true;
    const old=ctx.inspectEnvironment;
    const bad=async()=>workbench({title:'Проверить метаданные',op:'help',inputs:{query:'bpy',project:true}},ctx);
    try{
      ctx.inspectEnvironment=async()=>{throw Error('Нет доступа к профилю')};
      await assert.rejects(bad(),/Нет доступа к профилю/);
      contract.propagated=true;
      ctx.inspectEnvironment=async(_,params)=>({...await old(_,params),root:other});
      await assert.rejects(bad(),/Неполный ответ/);
      contract.wrongRoot=true;
      ctx.inspectEnvironment=async(_,params)=>({...await old(_,params),matches:[]});
      await assert.rejects(bad(),/Неполный ответ/);
      contract.incomplete=true;
    }finally{ctx.inspectEnvironment=old}
    const n=probes.length;
    const parallel=await Promise.all([one({query:'bpy',project:app}),one({query:'bpy',project:other})]);
    for(const [i,root]of [app,other].entries()){
      const body=parallel[i].result.content[0].text;
      assert.ok(body.includes(root)&&!body.includes(i?app:other));
    }
    assert.equal(probes.length,n+2);
    contract.concurrent=true;
    const no=probes.length;
    await ask({project:false,query:queries[0].query});
    assert.equal(probes.length,no);
    contract.projectDisabled=true;
    const ctxRestricted={...ctx,auth:{...auth,state:{permissionProfile:{type:'workspace-write'}}}};
    await workbench({op:'help',title:'Найти пакет',inputs:{query:queries[0].query}},ctxRestricted);
    assert.equal(probes.length,no);
    contract.noImplicitLookup=true;
  }
  const failed=results.filter(x=>!x.pass);
  if(process.argv.includes('--json'))console.log(JSON.stringify({engine:tag,results,probes:probes.length,contract}));
  else console.log(JSON.stringify({engine:tag,total:results.length,failed:failed.map(x=>[x.key,x.expected,x.found]),probes:probes.length}));
  if(!process.argv.includes('--baseline'))assert.equal(failed.length,0,'check the individual selections above');
}finally{
  assert.equal(await realpath(base),base);await rm(base,{recursive:true,force:true});
}
