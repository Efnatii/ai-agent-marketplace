// Standalone structural and behavioral tests. No network, UI or model.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFile,readdir,writeFile,mkdir} from 'node:fs/promises';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {randomUUID,createHash} from 'node:crypto';
import {SourceTextModule} from 'node:vm';
import path from 'node:path';
const base=path.resolve(import.meta.dirname,'..');
const plugin=process.env.NATIVE_TEST_PLUGIN||path.join(base,'plugins/native-code-mode');
const manifest=async rel=>JSON.parse(await readFile(path.join(plugin,rel),'utf8'));
const [release]=await readdir(path.join(plugin,'native-releases'));
const root=path.join(plugin,'native-releases',release);
const load=name=>import(pathToFileURL(path.join(root,name+'.mjs')));
const [route,budget,ui,parent,redact,identity]=await Promise.all(
  ['native-inline-routing','native-repl-card-budget','native-raw-view','native-code-mode-parent','native-process-launch-details','agent-permissions'].map(load));
const call=args=>({id:9,method:'tools/call',params:{name:'js',arguments:args,_meta:{threadId:'b',sessionId:'a'}}});
test('00 · modern and compatibility manifests select the very same server and version',async()=>{
  const [next,old,stdio,compat]=await Promise.all(['plugin.json','.codex-plugin/plugin.json','mcp.json','.mcp.json'].map(manifest));
  assert.equal(next.name,old.name);assert.equal(next.version,old.version);
  assert.deepEqual(next.extensions['com.openai'].interface,old.interface);
  assert.deepEqual(Object.keys(stdio.mcpServers),['native_js']);
  assert.deepEqual(Object.keys(compat.mcpServers),['native_js']);
  assert.equal(stdio.mcpServers.native_js.type,'stdio');
  assert.equal(path.basename(stdio.mcpServers.native_js.args[0]),path.basename(compat.mcpServers.native_js.args[0]));
  assert.equal(compat.mcpServers.native_js.supports_parallel_tool_calls,true);
});
test('01 · all ESM imports resolve, no third-party runtime import or cycle',async()=>{
  const graph={};
  for(const name of (await readdir(root)).filter(n=>n.endsWith('.mjs')).sort()){
    const source=await readFile(path.join(root,name),'utf8');
    const mod=new SourceTextModule(source,{identifier:name});
    const deps=mod.moduleRequests?.map(x=>x.specifier)??mod.dependencySpecifiers;
    assert(deps.every(spec=>spec.startsWith('node:')||(spec==='bun:ffi'&&name==='native-bun-session.mjs')||/^\.\/[-.\w]+\.mjs$/.test(spec)),name);
    graph[name]=deps.filter(s=>s.startsWith('.')).map(s=>s.slice(2));
  }
  const touched=new Set();
  function visit(name,stack=[]){
    assert(!stack.includes(name),stack.join(' -> ')+' -> '+name);
    if(touched.has(name))return;
    assert(Object.hasOwn(graph,name),name);touched.add(name);
    for(const dep of graph[name])visit(dep,[...stack,name]);
  }
  Object.keys(graph).forEach(n=>visit(n));
  for(const [name,deps] of Object.entries(graph)){
    if(name!=='native-repl-bridge.mjs')assert(!deps.includes('native-repl-bridge.mjs'),name);
    if(name.startsWith('native-code-mode-'))assert(!deps.includes('native-execution.mjs'),name);
  }
  // Both the renderer and the journal use the same frozen language registry.
  assert.deepEqual(graph['native-raw-view.mjs'],['native-inline-routing.mjs']);
  for(const leaf of ['native-inline-routing','native-package-layout','native-retained-output','agent-permissions'])
    assert.deepEqual(graph[leaf+'.mjs'],[]);
  if(process.env.NATIVE_TEST_GRAPH)await writeFile(process.env.NATIVE_TEST_GRAPH,JSON.stringify(graph,null,2));
});
test('02 · routing preserves arguments, identity, code and metadata without interpreter nesting',()=>{
  for(const [ext,language] of [['py','python'],['PYW','python'],['ps1','powershell'],['ts','bun'],['mts','bun'],['cts','bun'],['tsx','bun'],['js','node'],['mjs','node'],['cjs','node']]){
    const file=String.raw({raw:['C:\\КНС\\проект с пробелами.']})+ext;
    const packet=call({script_path:file,args:['файл 2','"кавычки"','-1']});
    const before=structuredClone(packet);
    const r=route.inlineLanguageInvocation(packet);
    if(language==='node')assert(r.runScript);
    else{
      assert.equal(r.call.params.name,language);
      assert.equal(r.call.params.arguments.script_path,file);
      assert.deepEqual(r.call.params.arguments.args,packet.params.arguments.args);
      assert.equal(r.call.params._meta,packet.params._meta);
      if(language==='bun')assert.equal(r.call.params.arguments.source_type,'typescript');
    }
    assert.deepEqual(packet,before);
  }
  assert.equal(route.inlineLanguageInvocation(call({code:'nodeRepl.write(1)'})),undefined);
  for(const language of ['python','powershell','bun']){
    const code='ввод\nкавычки " без потерь';
    const routed=route.inlineLanguageInvocation(call({language,code}));assert.equal(routed.call.params.arguments.code,code);
  }
});
test('03 · ambiguous input, unrecognized script or disguised interpreter fails before spawn',()=>{
  for(const spec of [{language:'unsupported',code:'x'},{language:'powershell'},{script_path:'x.unknown'},{code:'x',script_path:'x.mjs'},
     {code:'x',script_path:'x.py'},{code:'x',mode:'unknown'},{yield_after_ms:1,code:'1'},
     {code:'1',script_path:'x.mjs',mode:'detached'}])assert(route.inlineLanguageInvocation(call(spec))?.error);
  for(const mode of ['isolated','detached'])assert.equal(route.inlineLanguageInvocation(call({code:'console.log(42)',mode})).runScript,true);
  assert.equal(route.inlineLanguageInvocation(call({code:'nodeRepl.write(42)',mode:'session'})),undefined);
});
test('04 · job controls cannot be mistaken for code or a new interpreter',()=>{
  const job_id=randomUUID();
  assert.equal(route.inlineLanguageInvocation(call({job_id,wait_ms:50})).call.params.name,'exec_wait');
  assert.equal(route.inlineLanguageInvocation(call({job_id,stream:'stderr',offset:999})).call.params.name,'exec_output');
});
test('05 · Codex path does not manufacture, alter or elevate profiles',async()=>{
  const passthrough=await identity.authorityBoundary();
  for(const raw of [call({code:'42'}),{method:'initialize'},{method:'notifications/cancelled'}]){
    const before=structuredClone(raw);
    assert.equal(passthrough(raw),raw);
    assert.deepEqual(before,raw);
  }
  assert.equal(budget.reportScope({}),undefined);
});
test('06 · persistent identity differs by thread, session, working directory, rights and launcher',()=>{
  const state={sandboxCwd:'file:///C:/project',permissionProfile:{type:'managed',file_system:{type:'restricted',entries:[]},network:'restricted'}};
  const origin={threadId:randomUUID(),sessionId:randomUUID(),'codex/sandbox-state':state,'codex/sandbox-launcher':{codexExecutable:'C:\\apps\\codex.exe'}};
  const first=budget.reportScope(origin);assert.match(first,/^[0-9a-f]{64}$/);
  const variants=[{sessionId:randomUUID()},{threadId:randomUUID()},{'codex/sandbox-state':{...state,sandboxCwd:'file:///C:/other'}},
    {'codex/sandbox-launcher':{codexExecutable:'C:\\app2\\codex.exe'}},
    {'codex/sandbox-state':{...state,permissionProfile:{...state.permissionProfile,network:'enabled'}}}];
  for(const update of variants)assert.notEqual(first,budget.reportScope({...origin,...update}));
  assert.equal(budget.reportScope({...origin,'codex/sandbox-state-meta':{...state,sandboxCwd:'file:///C:/other'}}),undefined);
  assert.equal(budget.reportScope({...origin,'codex/sandbox-state-meta':structuredClone(state)}),first);
});
test('07 · only a verified child ID can link a native request to its Code Mode cell',()=>{
  const callId='exec-'+randomUUID(), itemId='call_'+randomUUID();
  assert.equal(parent.requestCodeModeParent({callId,itemId}),itemId);
  for(const v of [{callId,itemId:callId},{callId:'invalid',itemId},{callId,itemId:'../lookup'},{itemId}])assert.equal(parent.requestCodeModeParent(v),undefined);
});
test('08 · old resources do not spawn historical WebViews on resume',async()=>{
  for(const kind of ['','-python','-bun','-powershell']){
    for(const version of ['','v2/','v3/','v4/'])assert(ui.isLegacyExecutionView('ui://native-execution/'+version+'raw-view'+kind+'.html'));
  }
  assert(!ui.isLegacyExecutionView(ui.latestViewUri));
  const resource=await ui.rawViewResource(ui.latestViewUri);
  assert.equal(resource.contents.length,1);assert.equal(resource.contents[0].mimeType,ui.appMimeType);
  assert(resource.contents[0].text.includes('output-disclosure'));
});
test('09 · split Unicode code points are never converted to replacement characters',()=>{
  const bytes=Buffer.from('Э7🔍驗证\r\nЁж');
  for(let offset=0;offset<bytes.length;offset++){
    for(let n=1;n<=bytes.length-offset;n++){
      const segment=budget.decodeOutputPage(bytes.subarray(offset,offset+n),offset,offset+n<bytes.length);
      assert.equal(typeof segment,'string');assert(!segment.includes('\ufffd'));
    }
  }
  assert.equal(budget.decodeOutputPage(Buffer.from([0x61,0xff,0]),0,false),undefined);
  assert.equal(budget.decodeOutputPage(bytes,0,false),'Э7🔍驗证\r\nЁж');
});
test('10 · host display names are never accepted as a task description',()=>{
  for(const name of ['Native JavaScript','Native Python','bun','PowerShell','  node.js ','Native JS'])assert.equal(ui.descriptiveTitle(name),undefined);
  assert.equal(ui.descriptiveTitle(' Сравнить результаты по строкам '),'Сравнить результаты по строкам');
});
test('11 · sensitive arg values and search strings are excluded from process summaries',()=>{
  const hidden='sentinel-' + randomUUID();
  for(const [file,args] of [['rg.exe',['--threads','2','-n','-e',hidden,'.']],['git.exe',['-c',hidden,'status']],['python.exe',['-c',hidden]],['node.exe',['-e',hidden]]]){
    const visible=redact.describeLaunchArguments(file,args);assert(!JSON.stringify(visible).includes(hidden),file);
  }
});
