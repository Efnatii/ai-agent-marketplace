import {test} from 'node:test';
import assert from 'node:assert/strict';
import {join,resolve} from 'node:path';
import {readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const root=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const releases=join(root,'native-releases');
const [tag,...rest]=await readdir(releases);
assert.equal(rest.length,0);
const entry=x=>import(pathToFileURL(join(releases,tag,x)));
const {workbench}=await entry('native-workbench.mjs');
const {extraLanguages}=await entry('native-inline-routing.mjs');
const {nameForSession}=await entry('native-inline-routing.mjs');
test('параметры отдельной программы допустимы до регистрации версии',()=>{
  for(const language of extraLanguages){
    assert.equal(nameForSession({language,mode:'isolated',inputs:{a:1}}),'main');
    for(const key of ['session_id','load_values','load_versions','load_parts','save_as','if_version'])
      assert.throws(()=>nameForSession({language,mode:'isolated',inputs:{a:1},[key]:'x'}));
    assert.throws(()=>nameForSession({language,mode:'detached',inputs:{a:1}}));
  }
  for(const language of ['node','python','powershell','bun','js','auto',undefined])
    assert.throws(()=>nameForSession({language,mode:'isolated',inputs:{a:1}}));
});
const once=Symbol.for('native-execution/guest-once');
const pooled=Symbol.for('native-execution/guest-pool');
const display=Symbol.for('native-execution/display-source');
const inspect=async(auth,names)=>Object.fromEntries(names.map(n=>[n,n+'.exe']));
const ctx={auth:{thread:'case',sessionScope:'unit',cwd:root,state:{permissionProfile:{type:'disabled'}}},codexHome:root,packages:{root},discoverPrimary:inspect};
const route=a=>workbench({title:'Проверить среду',...a},ctx);
for(const language of extraLanguages)for(const mode of ['session','isolated',undefined]){
  test(language+' · '+(mode||'default'),async()=>{
    const code='sample',opts={language,code,inputs:{values:{x:42}},...(mode&&{mode})};
    const {params,display:d}=await route(opts);
    assert.deepEqual(d,{language,code});
    assert.deepEqual(params[display],d);
    assert.equal(Boolean(params[once]),mode==='isolated');
    assert.equal(!!params[pooled],mode!=='isolated'&&!['csharp','sql'].includes(language));
    assert.equal(params.inputs.nativeLabControl.language,language);
    assert.equal(!!params.inputs.nativeLabControl.once,mode==='isolated');
    assert.equal(params.inputs.nativeLabControl.op,language==='sql'?'query':'language');
    assert.deepEqual(params.inputs.values,{x:42});
    assert.equal(params.mode,undefined);
    assert.deepEqual(opts.inputs,{values:{x:42}});
  });
}
for(const language of extraLanguages){
 test('doctor · '+language,async()=>{
    for(const args of [{language},{inputs:{language}},{inputs:{languages:[language]}}]){
      const {params}=await route({op:'doctor',...args});
      assert.equal(params.inputs.nativeLabControl.op,'doctor');
      assert.deepEqual(params.inputs.languages,[language]);
      assert.equal(params.inputs.nativeLabControl.code,undefined);
      assert.equal(params.inputs.nativeLabControl.language,undefined);
    }
  });
}
test('doctor · фильтрация и порядок основных сред',async()=>{
  const {params}=await route({op:'doctor',inputs:{languages:['ts','bun','node','js','python','sql','powershell','r']}});
  assert.deepEqual(params.inputs.languages,['bun','node','python','sql','powershell','r']);
  assert.deepEqual(params.inputs.nativeLabControl.primary,{bun:'bun.exe',node:'node.exe',python:'python.exe',powershell:'powershell.exe'});
  const a=await route({op:'doctor'});
  assert.equal(a.params.inputs.languages,undefined);
});
for(const [index,args] of [
  {op:'doctor',language:'c',code:'ignored'},
  {op:'doctor',language:'c',inputs:{language:'cpp'}},
  {op:'doctor',language:'c',inputs:{languages:['c']}},
  {op:'doctor',language:'r',inputs:{executable:'custom'}},
  {op:'doctor',language:'r',inputs:{nativeLabControl:{}}},
  {op:'doctor',language:'r',script_path:'test.R'},
  {op:'doctor',inputs:{languages:[]}},
  {op:'doctor',inputs:{languages:['c','deno']}},
  {op:'doctor',inputs:{languages:Array(20).fill('c')}},
  {op:'doctor',inputs:{languages:'c'}},
  {op:'doctor',inputs:{language:null}},
  {op:'doctor',inputs:{languages:[1]}},
  {op:'query',language:'r',code:'x'},
  {op:'doctor',language:'__proto__'},
  {op:'doctor',language:'constructor'},
  {op:'doctor',language:'r',mode:'isolated'},
  {op:'doctor',language:'rust',inputs:null},
  {op:'doctor',language:'r',save_as:'other'},
  {op:'doctor',language:'c',inputs:{code:'do not run'}},
  ...['locked','detached',{},null,''].map(mode=>({language:'cpp',code:'x',mode})),
  ...['session_id','save_as','if_version','load_values','load_versions','load_parts','script_path','job_id'].map(k=>({language:'csharp',mode:'isolated',code:'1',[k]:'value'})),
  {language:'cpp',code:'x','native-execution/guest-once':true}
].entries())test('отклонить до запуска · '+(index+1),async()=>{await assert.rejects(route(args))});
