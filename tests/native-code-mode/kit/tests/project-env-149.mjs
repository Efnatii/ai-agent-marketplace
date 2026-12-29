import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readdir, realpath, mkdtemp, mkdir, writeFile, rm, symlink, rename, lstat} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...rest]=await readdir(join(plugin,'native-releases'));
assert.equal(rest.length,0);
const src=join(plugin,'native-releases',tag);
const load=name=>import(pathToFileURL(join(src,'native-'+name+'.mjs')));
const {workbench}=await load('workbench');
const {prepareProjectCall}=await load('project');
const {inspectProject}=await load('project-inspect');
const questions=["bpy","Открыть файл .blend без запуска графического окна","Создать сцену Blender для рендера в Cycles","Загрузить библиотеку bpy","скульптинг в Blender без графического интерфейса","Blender как модуль Python для работы со сценой","Проверить синтаксис PowerShell","Сравнить CSV по ключу","Запустить файл build.py для Blender","Подключись к запущенному Blender через MCP","Найти хеш файла test.blend","Сделать сцену Blender без bpy"];
const wanted=questions.slice(0,6);
async function fixtures(t) {
  const temp=await realpath(tmpdir());
  const base=await mkdtemp(join(temp,'native-149-project-'));
  assert.equal(await realpath(base),base);
  t.after(async()=>{assert.equal(await realpath(base),base);await rm(base,{recursive:true,force:true})});
  const project=join(base,'Тест 49'),common=join(base,'База'),other=join(base,'Пустой');
  for(const p of [project,common,other])await mkdir(p);
  const local=join(project,'.runtime','python');
  const venv=join(project,'.venv');
  const python=dir=>join(dir,'Scripts','python.exe');
  const site=dir=>join(dir,'Lib','site-packages');
  async function env(dir) {
    await mkdir(join(dir,'Scripts'),{recursive:true});
    await writeFile(join(dir,'pyvenv.cfg'),'version = 3.13.12\n');
    await writeFile(python(dir),'invalid executable - discovery may never start Python');
    await mkdir(site(dir),{recursive:true});
  }
  async function install(dir,name='bpy',version='5.3.1'){
    const dist=join(site(dir),name+'-'+version+'.dist-info');
    await mkdir(dist);
    await writeFile(join(dist,'METADATA'),'Name: '+name+'\nVersion: '+version+'\n');
    await writeFile(join(site(dir),name+'.py'),'raise Exception("metadata only")\n');
  }
  const probes=[];
  const auth={cwd:project,state:{permissionProfile:{type:'disabled'}}};
  const ctx={packages:{root:common},auth,inspectEnvironment:(_,params)=>{probes.push(params);return inspectProject(params)}};
  async function ask(inputs) {
    const {result}=await workbench({title:'Подобрать библиотеку',op:'help',inputs,output_format:'raw'},ctx);
    assert.ok(!result.isError,JSON.stringify(result.content).slice(0,155));
    return result.structuredContent;
  }
  return {project,other,common,probes,local,venv,python,site,env,install,ask,auth};
}
for(const query of wanted)test('project-only module by task / '+query,async t=>{
  const {ask,local,venv,env,install,project,python,auth}=await fixtures(t);
  await env(venv);await env(local);await install(local);
  for(const v of [undefined,true,project]){
    const pick=(await ask({query,...(v!==undefined&&{project:v})})).selection;
    assert.equal(pick?.name,'bpy');assert.equal(pick.environment,'project');assert.equal(pick.version,'5.3.1');
    assert.equal(pick.launch.interpreter,python(local));assert.equal(pick.launch.project,project);
    const call=prepareProjectCall({...pick.launch,code:'import bpy'},auth);
    assert.equal(call.interpreter,python(local));assert.equal(call.cwd,project);
  }
  const absent=await ask({query,project:false});
  assert.equal(absent.selection,undefined);assert.equal(absent.field?.name,'catalog');assert.deepEqual(absent.operations,{});
});
test('resolve a batch once and keep each interpreter bound to its own hit',async t=>{
  const {ask,local,venv,env,install,probes,python}=await fixtures(t);
  await env(venv);await install(venv,'native_fresh_49','1.2.3');await env(local);await install(local);
  const {results}=await ask({queries:['native_fresh_49','bpy',...questions.slice(6)],project:true});
  assert.equal(probes.length,1);assert.equal(results[0].selection.launch.interpreter,python(venv));
  assert.equal(results[1].selection.launch.interpreter,python(local));
  for(const row of results.slice(2))assert.notEqual(row.selection?.name,'bpy');
  assert.equal(results[2].selection.language,'powershell');assert.equal(results[3].selection.op,'table.diff');
  assert.equal(results[4].field.name,'script_path');
});
test('a same-name dependency keeps earlier priority and never survives removal',async t=>{
  const {ask,local,venv,env,install,site,python}=await fixtures(t);
  for (const [d,v] of [[venv,'4.0.0'],[local,'5.3.1']]){await env(d);await install(d,'bpy',v)}
  const get=async()=> (await ask({query:'bpy',project:true})).selection;
  const first=await get();assert.equal(first.version,'4.0.0');assert.equal(first.launch.interpreter,python(venv));
  await rename(join(site(venv),'bpy.py'),join(site(venv),'gone'));
  const second=await get();assert.equal(second.version,'5.3.1');assert.equal(second.launch.interpreter,python(local));
  await rename(python(local),python(local)+'.old');assert.equal(await get(),undefined);
});
test('no implicit scan under restricted permissions and no leakage to another project',async t=>{
  const {ask,other,local,env,install,auth,probes}=await fixtures(t);
  await env(local);await install(local);
  assert.equal((await ask({query:'bpy',project:other})).selection,undefined);
  auth.state.permissionProfile.type='restricted';
  const n=probes.length;assert.equal((await ask({query:'bpy'})).selection,undefined);
  assert.equal(probes.length,n);
  assert.equal((await ask({query:'bpy',project:true})).selection.name,'bpy');assert.equal(probes.length,n+1);
});
test('do not follow a redirected .runtime or pick an invalid interpreter',async t=>{
  const {ask,project,local,other,env,install,auth,python}=await fixtures(t);
  const alt=join(other,'python');await env(alt);await install(alt);
  const link=join(project,'.runtime');
  await symlink(other,link,'junction');
  try{
    assert.ok((await lstat(link)).isSymbolicLink());
    assert.equal((await ask({query:'bpy',project:true})).selection,undefined);
    assert.throws(()=>prepareProjectCall({project,language:'python',interpreter:python(alt),code:'pass'},auth));
    assert.equal(prepareProjectCall({project,language:'python',code:'pass'},auth).interpreter,python(join(project,'.venv')));
  }finally{await rm(link,{force:true})}
});
test('MCP, hash, host tool and negative requests take precedence',async t=>{
  const {ask,local,env,install}=await fixtures(t);
  await env(local);await install(local);
  for(const query of ['Подключиться к открытой сцене через Blender MCP','Проверить хэш файла model.blend',
    'Сцена Blender без использования bpy','Найти sha256 файла stage.blend','Render scene in Blender without bpy',
    'Используй только стандартные библиотеки для сцены Blender','Read active Blender scene via MCP']){
    const row=await ask({query,project:true});assert.notEqual(row.selection?.name,'bpy',query);
    assert.ok(!row.field?.hint?.includes('bpy'),query);
  }
});
