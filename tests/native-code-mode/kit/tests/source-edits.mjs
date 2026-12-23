// Run on the packaged engine, including its real bounded SQLite backend.
import assert from 'node:assert/strict';
import test from 'node:test';
import {mkdtempSync,readFileSync,readdirSync,statSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const base=join(plugin,'native-releases');
const [name]=readdirSync(base);
const load=file=>import(pathToFileURL(join(base,name,file)));
const {replaceLines,prepareRevision,revisionReport,rangeTicket,revisionKey}=await load('native-source-edits.mjs');
const {latestExecutionViews}=await load('native-latest-view.mjs');
const {retainedOutput}=await load('native-retained-output.mjs');
const {codeBlock}=await load('native-raw-view.mjs');
const {recordedToolInvocation,isNativeJobStart}=await load('native-code-mode-chat-records.mjs');
const root=mkdtempSync(join(tmpdir(),'native-history-test-'));
let now=Date.now();
const disk=()=>retainedOutput(root,()=>now);
const cache=disk(), scope='a'.repeat(64);
const request=(args,s=scope,db=cache)=>prepareRevision(db,s,args);
const update=(ref,changes,code_ref)=>request({edit:{ref,changes},...(code_ref&&{code_ref})});
const single=(start,text,end)=>[{start,...(end===undefined?{}:{end}),text}];
const edit=(code,changes)=>replaceLines(code,changes).code;
const src='A\r\nB\r\nC\r\nD\r\n';
test('Report changes only the verified source block and retains output verbatim',()=>{
  const old='first\nhidden code\nlast\n';
  const edited=replaceLines(old,[{start:1,end:0,text:'new'},{start:2,text:'\x60\x60\x60'},{start:3,text:null}]);
  const tail='\n\n\r\n42.0\t\n\x60\x60\x60\nend\n';
  const wire=codeBlock(edited.code,'python')+tail;
  const revision={...edited,ref:'second',parent:'first',version:2,language:'python',action:'apply'};
  const result=revisionReport(wire,revision);
  assert.ok(result.startsWith('\x60\x60\x60\x60diff\n--- first\n+++ second\n@@ -0,0 +1,1 @@\n+new'));
  assert.ok(result.endsWith('\x60\x60\x60\x60'+tail));
  assert.ok(result.includes('-hidden code\n+\x60\x60\x60'));
  assert.ok(result.includes('@@ -3,1 +3,0 @@\n-last'));
  assert.equal(revisionReport(wire.replace('new','unknown'),revision),undefined);
  assert.equal(revisionReport('42',revision),undefined);
  assert.equal(revisionReport(wire,{...revision,parent:undefined,action:'save'}),undefined);
  assert.equal(revisionReport(wire.replace('\n\n\r','\n\r'),revision),undefined);
  const more=replaceLines('a\nz',[{start:2,text:'😀'.repeat(10000)}]);
  const shorter=revisionReport('\x60\x60\x60python\n'+more.code+'\n\x60\x60\x60'+tail,{...revision,...more});
  assert.ok(shorter.isWellFormed() && shorter.length<1350 && shorter.endsWith(tail));
});
test('Reopened tabs restore that item, including failed edits, without following a newer head',()=>{
  const read=(edit,rev,wire='',output_format='report',err=false)=>{
    const item={type:'McpToolCall',server:'native_js',tool:'js',arguments:{edit,output_format},
      result:{isError:err,content:[{type:'text',text:wire}],_meta:{[revisionKey]:rev}}};
    const row={type:'event_msg',payload:{type:'item_completed',thread_id:'one',item}};
    assert.equal(recordedToolInvocation(row,'two'),undefined);
    const call=recordedToolInvocation(row,'one');
    assert.ok(call.native);
    return call;
  };
  for (const language of ['typescript','javascript','python','powershell']) {
    for (const suffix of ['','\n','\r\n']) {
      const code='send("💡")\r\n\x60\x60\x60'+suffix;
      const rev={ref:'second',version:2,parent:'base',language,action:'apply',units:code.length,lines:2,
        hunks:[{start:1,add:1,remove:['first']}]};
      const wire=codeBlock(code,language)+'\n\nresult';
      const patch=revisionReport(wire,{...rev,code});
      assert.ok(patch.endsWith('\n\nresult'));
      const call=read({ref:'base'},{...rev,code},patch);
      assert.equal(call.source,code);
      assert.equal(call.native.language,language);
      assert.deepEqual(call.revision.hunks,rev.hunks);
      assert.equal(isNativeJobStart(call.item),language!=='javascript');
      assert.equal(read({ref:'base'},rev,wire,'raw_view').source,code);
      assert.equal(read({ref:'base'},rev,wire,'raw').source,undefined);
      assert.equal(read({ref:'base'},rev,patch).source,undefined);
      assert.equal(read({ref:'base'},rev,wire.replace('send','sendLong')).source,undefined);
      assert.equal(read({ref:'base'},rev,wire.replace(language,'text')).source,undefined);
      assert.equal(read({ref:'base',run:false},{...rev,code}).source,code);
      if(language==='javascript') assert.equal(isNativeJobStart(read({ref:'base'},{...rev,engine:'bun',code}).item),true);
      for (const action of ['history','show','fork','rollback']) {
        assert.equal(isNativeJobStart(read({ref:'second',action},{...rev,code}).item),false);
      }
    }
  }
  assert.equal(read({ref:'bad'},undefined,'unknown ref','report',true).source,undefined);
  assert.equal(read({action:'history'},undefined,'versions').native.language,'text');
});
test('Original coordinates, disjoint, adjacent and unordered edits',()=>{
  assert.equal(edit(src,[...single(4,'end'),...single(1,'first\nsecond',2),...single(3,null)]),'first\r\nsecond\r\nend\r\n');
  assert.equal(edit('аб\nвг\nде',single(2,'🌐\n\n💲')),'аб\n🌐\n\n💲\nде');
  assert.equal(edit(src,single(2,'')),'A\r\n\r\nC\r\nD\r\n');
  assert.equal(edit(src,single(1,null,3)),'D\r\n');
  assert.equal(edit('a\rb\rc',single(2,'new')),'a\rnew\rc');
  assert.equal(edit('a\r\nb\nc\rd',single(2,'B')),'a\r\nB\nc\rd');
  assert.equal(edit('a\nb',single(2,'B\n')),'a\nB\n');
  assert.equal(edit('a\nb',single(2,'B')),'a\nB');
  assert.equal(edit('a\nb',single(3,'c',2)),'a\nb\nc');
  assert.equal(edit(src,single(1,'#',0)),'#\r\n'+src);
  assert.equal(edit(src,single(5,'x',4)),src+'x\r\n');
});
test('No implicit retry, overlapping or out-of-bounds edit',()=>{
  for(const changes of [[],single(0,'test'),single(2.5,'x'),single(6,'x'),single(1,null,4),
      [...single(2,'X',3),...single(3,'Y')],[...single(2,'A',1),...single(2,'B')],
      single(1,'A'),single(1,'\0'),single(2,'\ud800'),single(1,42),single(2,null,1),
      [{start:1,text:'ok',file:'C:/wrong'}]]) assert.throws(()=>edit(src,changes),/не выполнялся/);
});
test('Equivalence to a line-array reference including empty, Cyrillic and long rows',()=>{
  for (const sep of ['\r\n','\n','\r']) for(let i=1;i<=15;i++)
    for(let j=i;j<=15;j++) for (const v of ['x','x\n🦊',null]) {
      if (i===1&&j===15&&v===null) continue;
      const a=Array.from({length:15},(_,k)=>k===5?'':'имя-'+k);
      const input=a.join(sep)+sep;
      a.splice(i-1,j-i+1,...(v===null?[]:v.split('\n')));
      assert.equal(edit(input,single(i,v,j)),a.join(sep)+sep);
    }
});
test('Immutable parent, stale update, fork, rollback to named ancestor and rerun',()=>{
  const v1=request({code_ref:'base',language:'python',code:src,session_id:'left'});
  assert.equal(v1.revision.version,1);
  assert.equal(v1.args.code_ref,undefined);
  const v2=update('base',single(3,'calc'), 'changed');
  assert.equal(v2.args.session_id,'left');
  assert.equal(v2.args.language,'python');
  assert.throws(()=>update('base',single(2,'late')),/изменилась/);
  assert.throws(()=>update('changed',single(2,'late'),'base'),/занято/);
  const alt=request({code_ref:'alt',edit:{ref:'base',action:'fork',changes:single(1,'other')}});
  assert.equal(alt.args,undefined);
  assert.equal(alt.revision.code,'other\r\nB\r\nC\r\nD\r\n');
  assert.throws(()=>request({edit:{ref:'changed',action:'rollback',to:'alt'}}),/предку/);
  const back=request({edit:{ref:'changed',action:'rollback',to:'base'},code_ref:'back'});
  assert.equal(back.revision.version,3);
  assert.equal(back.args,undefined);
  assert.equal(back.revision.code,src);
  const replay=request({edit:{ref:'back',action:'rerun'},mode:'isolated'});
  assert.equal(replay.args.code,src);
  assert.equal(replay.args.session_id,undefined);
  assert.equal(replay.revision.version,3);
  assert.equal(request({edit:{action:'history',ref:'back'}}).control.data.items.length,3);
  assert.equal(request({edit:{action:'show',ref:'changed',start:2,end:3}}).control.data.code,'B\r\ncalc\r\n');
  assert.equal(request({edit:{action:'show',ref:'changed'}}).revision.hunks[0].remove[0],'C');
});
test('Isolation by actual permission scope and reopening the same store',()=>{
  const args={edit:{ref:'changed',action:'show'}};
  assert.equal(request(args,scope,disk()).control.data.code,'A\r\nB\r\ncalc\r\nD\r\n');
  assert.throws(()=>request(args,'b'.repeat(64)),/недоступна/);
  assert.throws(()=>prepareRevision(cache,null,args),/профиля/);
  const file=join(root,'retained-code-v1.sqlite');
  assert(!readFileSync(file).includes(Buffer.from('A\\r\\nB\\r\\ncalc')));
  assert(!readFileSync(file).includes(Buffer.from('changed')));
});
test('Raw arguments, transfer flags and commands cannot hitch a ride',()=>{
  const e={ref:'back',action:'rerun'};
  for (const arg of ['script_path','stream','job_id','values','code','language','interpreter','preview']) {
    assert.throws(()=>request({edit:e,[arg]:'not allowed'}),/не выполнялся/);
  }
  for (const a of [{action:'bogus'},{action:'show',changes:[]},{action:'rerun',run:false},
    {action:'history',run:true},{action:'rollback',changes:[]},{action:'apply',changes:[]}]) {
    assert.throws(()=>request({edit:{ref:'back',...a}}),/не выполнялся/);
  }
  request({code_ref:'with-args',code:'print(1)',language:'python',args:['secret'],save_as:'x',if_version:1,load_values:['data']});
  assert.throws(()=>request({edit:{action:'rerun',ref:'with-args'}}),/args/);
  const trial=request({edit:{action:'rerun',ref:'with-args'},args:['explicit'],load_values:['fresh']});
  assert.deepEqual(trial.args.args,['explicit']);
  assert(!('save_as'in trial.args) && !('if_version'in trial.args));
  assert(!JSON.stringify(cache.sourceTransaction(scope,false,db=>db.get('with-args'))).includes('secret'));
});
test('No forced re-execution when storage cannot commit',()=>{
  const broken={sourceTransaction(){}};
  assert.throws(()=>request({code_ref:'x',code:'1'},scope,broken),/недоступна/);
  assert(request({code:'1'},scope,broken).warning);
});
test('A scoped widget can recover exactly the selected source across reconnects, without running it',async()=>{
  const owner='b'.repeat(64), other='c'.repeat(64);
  const threadId='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';
  const v=request({code:'one\ntwo\nthree\n',code_ref:'source'},owner);
  const w=request({code:'not the same',code_ref:'source'},other);
  const ask=(view,key,params={})=>view.read({params:{arguments:{
    revision:true,key,source_ref:'source',...params},_meta:{threadId,'codex/sandbox-state':{}}}});
  const snap=request({edit:{action:'show',ref:'source',start:2}},owner);
  const full=request({edit:{action:'show',ref:'source'}},owner);
  const client=latestExecutionViews(disk(),undefined,()=>owner);
  const foreign=latestExecutionViews(disk(),undefined,()=>other);
  assert(!JSON.stringify([v,w,snap,full]).includes('viewSecret'));
  const key=snap.revision[rangeTicket];
  assert.equal((await ask(client,key,{start:2,end:2}))._meta[revisionKey].code,'two\n');
  assert((await ask(client,key)).isError);
  assert((await ask(client,key,{start:1,end:2})).isError);
  assert((await ask(foreign,key,{start:2,end:2})).isError);
  assert((await ask(foreign,full.revision[rangeTicket])).isError);
  assert((await ask(client,'1'.repeat(48))).isError);
  assert.equal((await ask(client,full.revision[rangeTicket]))._meta[revisionKey].code,'one\ntwo\nthree\n');
  assert.equal(request({edit:{action:'history'}},owner).control.data.items.length,1);
});
test('An expired parent cannot be replaced by reusing its alias in a different branch',()=>{
  let t=Date.now();
  const cache=retainedOutput(mkdtempSync(join(tmpdir(),'native-parents-test-')),()=>t);
  const req=args=>request(args,'e'.repeat(64),cache);
  req({code_ref:'old',code:'original()'});
  req({code_ref:'sum',code:'x=1'});
  t+=60000;
  req({code_ref:'child',edit:{ref:'old',action:'fork',changes:single(1,'changed()')}});
  req({code_ref:'sum2',edit:{ref:'sum',changes:single(1,'x=2'),run:false}});
  t+=7*86400000-30000;
  assert.throws(()=>req({edit:{ref:'old',action:'show'}}),/недоступна/);
  req({code_ref:'old',code:'unrelated()'});
  req({code_ref:'sum',code:'y=1'});
  const version=req({edit:{ref:'child',action:'show'}}).revision;
  assert.equal(version.code,'changed()');
  assert.equal(version.hunks,undefined);
  assert.throws(()=>req({edit:{ref:'child',action:'rollback',run:true}}),/недоступ/);
  assert.equal(req({edit:{ref:'child',action:'history'}}).control.data.items.length,1);
  assert.throws(()=>req({edit:{ref:'sum2',action:'rollback'}}),/недоступ/);
  const updated=req({code_ref:'sum3',edit:{ref:'sum2',changes:single(1,'x=3'),run:false}});
  assert.equal(updated.revision.version,3);
  assert.equal(JSON.stringify(updated).includes('parentIdentity'),false);
  assert.deepEqual(req({edit:{ref:'sum',action:'history'}}).control.data.items.map(x=>x.ref),['sum']);
  assert.deepEqual(req({edit:{ref:'sum3',action:'history'}}).control.data.items.map(x=>x.ref),['sum3','sum2']);
  assert.throws(()=>req({edit:{ref:'sum3',action:'rollback',to:'sum',run:true}}),/недоступ/);
  assert.equal(req({edit:{ref:'sum3',action:'rollback'}}).revision.code,'x=2');
});
test('Bounded index, stable cursors, expiration and refused stale references',()=>{
  const s='d'.repeat(64);
  for(let i=0;i<262;i++) request({code_ref:'k'+i,code:'print('+i+')'},s);
  let before;
  const receipts=[];
  do {
    const q=request({edit:{action:'history',...(before?{before}:{})}},s).control.data;
    receipts.push(...q.items);
    before=q.before;
  } while(before);
  assert.equal(new Set(receipts.map(i=>i.ref)).size,256);
  assert.equal(receipts[0].ref,'k261');
  assert.equal(receipts.at(-1).ref,'k6');
  assert.throws(()=>request({edit:{action:'rerun',ref:'k5'}},s),/недоступна/);
  assert(statSync(join(root,'retained-code-v1.sqlite')).size<40*1024*1024);
  now+=7*86400000+1;
  assert.throws(()=>request({edit:{action:'show',ref:'k261'}},s),/недоступна/);
  assert.deepEqual(request({edit:{action:'history'}},s).control.data.items,[]);
});
