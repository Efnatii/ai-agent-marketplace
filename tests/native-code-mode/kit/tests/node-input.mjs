// Local, deterministic transport checks. No identity, signing, or actual
// permission answer is constructed. The stock Node integration is separate.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readdirSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
const base=join(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'),'native-releases');
const [name]=readdirSync(base);
const load=file=>import(pathToFileURL(join(base,name,file)));
const {createInputRounds,inputContinuation,originalInput}=await load('native-node-input.mjs');
const {nativePresentation}=await load('native-repl-presentation.mjs');
const {latestExecutionViews}=await load('native-latest-view.mjs');
const obj=()=>({jsonrpc:'2.0',id:1,method:'tools/call',params:{
  name:'js',arguments:{edit:{ref:'first',changes:[{start:3,end:4,text:'2'}]},code_ref:'second',output_format:'raw',title:'Проверка'},
  _meta:{threadId:'chat',callId:'cell-call',itemId:'item',progressToken:123,'codex/connectionLease':'A','codex/sandbox-state':{marker:1}}}});
const ask=(state='q1')=>({resultType:'input_required',inputRequests:{question:{method:'test'}},requestState:state});
const answer=(id=2,state='q1')=>{
  const call=obj();call.id=id;
  Object.assign(call.params,{requestState:state,inputResponses:{question:{action:'decline'}}});
  call.params._meta.progressToken=456;
  return call;
};
function rig(args={}) {
  const history=[],clock={setTimeout(callback){this.expire=callback;return 1},clearTimeout(){}};
  const views={move(a,b){history.push(['move',a,b])},finish(a){history.push(['discard',a])}};
  const rounds=createInputRounds(views,{clock,...args});
  const lane={server:{resident:true}};
  const before=obj();
  const original=originalInput(before.params);
  const forwarded={name:'js',arguments:{code:'2'},_meta:{...before.params._meta,marker:'native',
    'codex/sandbox-state':{marker:2}}};
  const request={lane,original,forwarded,finishView(){history.push(['end'])}};
  return {lane,request,rounds,clock,history};
}
test('one revision, one logical call, new RPC id, narrowed profile and original transfer snapshot',()=>{
  const {rounds,request,history,lane}=rig();
  assert.equal(inputContinuation(obj()),false);
  assert.ok(rounds.pause(1,request,ask()));
  assert.equal(lane.reviewing,1);
  const a=answer(),response=a.params.inputResponses;
  assert.equal(inputContinuation(a),true);
  assert.equal(rounds.take(a),request);
  assert.equal(a.params.inputResponses,response);
  assert.deepEqual(a.params.arguments,{code:'2'});
  assert.equal(a.params._meta['codex/sandbox-state'].marker,2);
  assert.equal(a.params._meta.progressToken,456);
  assert.equal(lane.reviewing,0);
  assert.equal(history[0][2],history[1][1]);
  assert.throws(()=>rounds.take(answer(3)),/не выполнялся/);
});
const flip={
  rpc:c=>c.id=1, state:c=>c.params.requestState='other', wrongType:c=>c.params.name='python',
  code:c=>c.params.arguments.edit.changes[0].text='3', ref:c=>c.params.arguments.code_ref='x',
  thread:c=>c.params._meta.threadId='other',rights:c=>c.params._meta['codex/sandbox-state'].marker=3,
  session:c=>c.params._meta.sessionId='fork',lease:c=>c.params._meta['codex/connectionLease']='B',
  cell:c=>c.params._meta.itemId='other',call:c=>c.params._meta.callId='another',
  missing:c=>delete c.params.inputResponses,extra:c=>c.params.inputResponses.more=1,
  empty:c=>c.params.inputResponses={}, values:c=>c.params.arguments.load_values=['p']
};
for(const [key,mutate] of Object.entries(flip))test('reject '+key+' without taking the real continuation',()=>{
  const {rounds,request}=rig();assert.ok(rounds.pause(1,request,ask()));
  const a=answer();mutate(a);
  assert.throws(()=>rounds.take(a),/не выполнялся/);
  assert.equal(rounds.take(answer()),request);
});
test('two successive questions preserve one prepared revision',()=>{
  const {rounds,request}=rig();
  for(let k=1;k<=2;k++){
    assert.ok(rounds.pause(k,request,ask('q'+k)));
    assert.equal(rounds.take(answer(k+1,'q'+k)),request);
  }
});
test('out-of-order parallel same-title calls keep their respective worker',()=>{
  const {rounds,request}=rig(), b=rig().request;
  b.original._meta.callId='job-b';
  assert.ok(rounds.pause(1,request,ask('1')));
  assert.ok(rounds.pause(2,b,ask('2')));
  const next=answer(3,'2');next.params._meta.callId='job-b';
  assert.equal(rounds.take(next),b);assert.equal(rounds.take(answer(4,'1')),request);
});
for(const what of ['replaced','disconnect','expired','closed','noKernel','newEpoch','cancelled'])test('discard '+what+' exactly once',()=>{
  const {request,rounds,history,clock,lane}=rig();
  assert.ok(rounds.pause(1,request,ask()));rounds.close('unrelated');
  assert.equal(lane.reviewing,1);
  if(what==='replaced')lane.server={resident:true};
  if(what==='noKernel')lane.server.resident=false;
  if(what==='newEpoch')lane.server.epoch=2;
  if(what==='cancelled'){rounds.cancel(99);assert.equal(lane.reviewing,1);rounds.cancel(1)}
  if(what==='disconnect')rounds.close('A');
  if(what==='closed')rounds.close();
  if(what==='expired')clock.expire();
  assert.throws(()=>rounds.take(answer()),/не выполнялся/);
  rounds.close();assert.equal(lane.reviewing,0);
  assert.deepEqual(history.map(x=>x[0]),['move','end','discard']);
});
test('bounded retention, no state collision and no use of missing authorization',()=>{
  const {rounds,request}=rig({limit:1});
  assert.equal(rounds.pause(1,request,ask('')),false);
  assert.equal(rounds.pause(1,request,{...ask(),inputRequests:{}}),false);
  assert.ok(rounds.pause(1,request,ask()));
  assert.equal(rounds.pause(2,request,ask()),false);
  assert.equal(rounds.pause(3,request,ask('q2')),false);
  rounds.close();
  assert.equal(rig({byteLimit:16}).rounds.pause(4,request,ask()),false);
});
test('real MCP formatter passes the question unchanged. Only the terminal message is an outcome',()=>{
  const views=latestExecutionViews(),rounds=createInputRounds(views);
  const finishes=[],observed=[],receipts=[];
  const api=nativePresentation([],undefined,undefined,'test',{
    rounds,presentReply:(id,data,...rest)=>{finishes.push(id);return views.finish(id,data,...rest)},
    observeKernel:()=>{observed.push(1)}});
  const f=api.output(),frames=[];
  f.on('data',b=>frames.push(JSON.parse(b)));
  const request=obj(),original=originalInput(request.params);
  const lane={server:{resident:true}};
  request.params.arguments={code:'nodeRepl.write(2)',title:'Проверка',output_format:'raw'};
  const order=['test',1],revision={ref:'second',language:'javascript',lines:1,code:request.params.arguments.code,version:2,action:'apply',parent:'first'};
  views.begin(request,order,{revision,scope:'test',raw:true,explicit:true});
  api.request(request,order,()=>receipts.push('end'),{original,lane,transfer:{finish(){receipts.push('sent')}}});
  const question={jsonrpc:'2.0',id:1,result:ask()};
  f.write(JSON.stringify(question)+'\n');
  assert.deepEqual(frames,[question]);
  assert.deepEqual([finishes,observed,receipts],[[],[],[]]);
  const follow=answer();
  assert.equal(api.resume(follow).lane,lane);
  assert.equal(follow.params.arguments.code,'nodeRepl.write(2)');
  f.end(JSON.stringify({jsonrpc:'2.0',id:2,result:{resultType:'complete',isError:true,
    content:[{type:'text',text:'Запрос отклонён'}]}})+'\n');
  assert.deepEqual([finishes,observed,receipts],[[2],[1],['end']]);
  assert.equal(frames.length,2);
  assert.equal(frames[1].result.isError,true);
  assert.equal(frames[1].result.structuredContent.source_revision.ref,'second');
  assert.match(frames[1].result.content[0].text,/отклонён/);
  assert.equal(lane.reviewing,0);
});
