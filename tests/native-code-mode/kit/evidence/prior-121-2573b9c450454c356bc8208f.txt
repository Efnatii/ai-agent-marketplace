import test from 'node:test';
import assert from 'node:assert/strict';
import {readdir} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const root=path.resolve(process.env.NATIVE_TEST_PLUGIN||path.join(import.meta.dirname,'../plugins/native-code-mode'),'native-releases');
const [dir]=await readdir(root);
const code=n=>import(pathToFileURL(path.join(root,dir,n+'.mjs')));
const {workbench,readWindow}=await code('native-workbench');
const {authority}=await code('native-execution');
const threadId='e9efd8db-5ac0-4a0d-89f8-d3c79e8035ca';
const sessionId='server-issued-aa';
const state={permissionProfile:{type:'readOnly'},sandboxCwd:process.cwd()};
const live={threadId,'codex/sandbox-state':state,'codex/sandbox-launcher':{codexExecutable:process.execPath}};
const auth=authority({...live,sessionId});
const ref={name:'cards',version:2,hash:'f'.repeat(64)};
async function issue(inputs){
  const {params}=await workbench({op:'view',inputs},{auth,session:sessionId,codexHome:process.cwd()});
  return params.inputs.nativeLabControl.viewKey
}
const services={authority,codexHome:process.cwd(),execution:{async call(msg){
  assert.equal(msg.params._meta.sessionId,sessionId);
  assert.equal(msg.params.name,'python');
  const i=msg.params.arguments.inputs;
  assert.deepEqual(i.data.ref,ref);
  assert.equal(i.start,104);
  assert(!i.nativeLabControl.viewKey);
  return {_meta:{'native-execution/workbench':{view:{kind:'table',data:{rows:[{a:42}]}}}}};
}}};
const opts={kind:'table',data:{ref}};
test('Widget without a session field uses the issuing session only for a version-bound view',async()=>{
  const key=await issue(opts);assert.match(key,/^[a-f0-9]{48}$/);
  const request={workbench:true,key,offset:104};
  const result=await readWindow(request,live,services);
  assert.deepEqual(result.content,[]);
  assert.equal(result._meta['native-execution/window'].data.rows[0].a,42);
  await readWindow(request,{...live,sessionId},services);
});
test('Wrong thread, profile, folder, session, launcher, missing metadata and unknown grants never reach execution',async()=>{
  const key=await issue(opts),request={workbench:true,key,offset:104};
  let calls=0;
  const reject={...services,execution:{call(){calls++;throw Error()}}};
  for(const patch of [{threadId:'other'},{sessionId:'new'},{sessionId:''},{'codex/sandbox-state':null},
    {'codex/sandbox-state':{...state,permissionProfile:{type:'unrestricted'}}},
    {'codex/sandbox-state':{...state,sandboxCwd:path.join(process.cwd(),'child')}},
    {'codex/sandbox-launcher':{codexExecutable:path.join(process.cwd(),'x.exe')}}])
    await assert.rejects(readWindow(request,{...live,...patch},reject));
  for(const patch of [{count:200},{key:'x'},{offset:-1},{sort:[]},{workbench:false},{path:'fake'},{code:'5'},{sessionId:'fake'}])
    await assert.rejects(readWindow({...request,...patch},live,reject));
  assert.equal(calls,0)
});
test('Never issue an image or file capability from an unverified path or a volatile call result',async()=>{
  for(const p of [{kind:'pdf',data:{path:'doc.pdf'}},{kind:'table',data:{ref:{...ref,hash:''}}},
    {...opts,space:{scope:'call'}},{kind:'table',data:{rows:[{a:42}]}}])assert.equal(await issue(p),undefined)
});
test('Active windows are bounded, old grants evicted, concurrent recoveries serialized',async()=>{
  const key=await issue(opts);let last;
  for(let i=0;i<40;i++)last=await issue(opts);
  await assert.rejects(readWindow({workbench:true,key,offset:104},live,services));
  const req={workbench:true,key:last,offset:104};
  const a=readWindow(req,live,services);
  await assert.rejects(readWindow(req,live,services));await a;
  await readWindow(req,live,services)
});
