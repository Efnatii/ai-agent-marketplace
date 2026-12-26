// Run with node --test tests/input-reuse.mjs in a released kit.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readdirSync, mkdtempSync, rmSync} from 'node:fs';
import {Readable} from 'node:stream';
import {tmpdir} from 'node:os';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const root=join(plugin,'native-releases');
const [name]=readdirSync(root);
const load=file=>import(pathToFileURL(join(root,name,'native-'+file+'.mjs')));
const {createStreamStore}=await load('stream-store');
const {createValueStore,describeTransfer}=await load('shared-values');
const {encodeValue,readNativeValues}=await load('value-codec');
const {prepareRevision,revisionReport}=await load('source-edits');
const {retainedOutput}=await load('retained-output');
const {transferFields}=await load('inline-routing');
const checksum=b=>createHash('sha256').update(b).digest('hex');
const scope='c'.repeat(64);
const sample={inputs:{n:4,'цена':2.5,empty:null,flags:[true,false,'001','\n',-0]}};
function controls() {
  const store=createValueStore();
  const bind=args=>store.prepare(scope,'thread',args);
  const publish=(key,data,v=0)=>bind({save_as:key,if_version:v}).finish(encodeValue(data)).saved;
  const prep=args=>store.preflight(scope,'thread',args);
  return {store,bind,publish,prep};
}
test('direct inputs are typed fresh data, never source or a shared variable',()=>{
  const {store,bind,prep}=controls();
  prep(sample);
  const start=bind(sample), transfer=start.finish();
  const result=readNativeValues(start.frame);
  assert.deepEqual(result,sample.inputs);
  result.flags[2]='changed';
  assert.deepEqual(readNativeValues(bind(sample).frame),sample.inputs);
  assert.equal(transfer.supplied.length,4);
  assert.equal(transfer.loaded.length,0);
  assert.equal(store.metadata(scope,{values:'list'}).data.values.length,0);
  assert(!JSON.stringify(transfer).includes('001'));
  assert.match(describeTransfer(transfer),/цена/);
  assert.equal(transferFields.inputs.maxProperties,16);
});
test('version maps load only requested snapshots and allow a pinned subset',()=>{
  const {bind,publish}=controls();
  const a=publish('a',4),b=publish('b',5);
  const pins={a:a.version};
  assert.deepEqual(readNativeValues(bind({load_versions:pins}).frame),{a:4});
  const transfer=bind({load_values:['b','a'],load_versions:pins,inputs:{c:6},save_as:'b',if_version:b.version});
  assert.deepEqual(readNativeValues(transfer.frame),{b:5,a:4,c:6});
  const info=transfer.finish(encodeValue(15));
  assert.deepEqual(info.loaded,[b,a]);
  assert.equal(info.supplied[0].name,'c');
  assert(info.saved.version>b.version);
  assert.throws(()=>bind({load_versions:{b:b.version}}),/текущая/);
});
test('version and duplicate checks reject before dispatch',()=>{
  const {bind,publish}=controls();
  const version=publish('a',14).version;
  const invalid=[null,'1',1,[],{},true,{'bad key':2},{a:undefined},{x:Number.NaN},{x:2**53},{x:'\ud800'}];
  for(const inputs of invalid) assert.throws(()=>bind({inputs}));
  for(const load_versions of [...invalid,{a:0},{a:NaN},{a:1.5},{a:'1'},{a:true}])assert.throws(()=>bind({load_versions}));
  for(const args of [
    {load_values:['a'],load_versions:{b:1}},
    {load_values:['a','a']},{load_values:null,load_versions:{a:version}},
    {load_values:['a'],inputs:{a:2}},{load_versions:{a:version},inputs:{a:2}},
    {inputs:sample.inputs,mode:'isolated'},{load_versions:{a:version},mode:'detached'},
    {inputs:Object.fromEntries(Array.from({length:16},(_,i)=>['v'+i,i])),load_values:['a']},
    {inputs:{x:'a'.repeat(160000),y:'y'.repeat(80000)}},
  ])assert.throws(()=>bind(args));
  publish('large','b'.repeat(120000));
  assert.throws(()=>bind({inputs:{t:'a'.repeat(120000)},load_values:['large']}),/256/);
});
test('a stale queued snapshot never executes, simultaneous writers cannot overwrite',()=>{
  const {bind,publish,prep}=controls();
  const {version}=publish('id',2);
  const a={inputs:{delta:3},load_versions:{id:version}};
  prep(a);
  publish('id',6,version);
  assert.throws(()=>bind(a),/текущая/);
  const before=bind({save_as:'result'}),after=bind({save_as:'result'});
  before.finish(encodeValue(23));
  assert.throws(()=>after.finish(encodeValue(24)),/не перезаписаны/);
  assert.equal(readNativeValues(bind({load_values:['result']}).frame).result,23);
});
test('a pending result cannot be read and profile boundaries invalidate its publication',()=>{
  const {store,bind,publish}=controls();
  const {version}=publish('a',1);
  const writer=bind({save_as:'a',if_version:version});
  const clear=writer.track('no-retry');
  assert.throws(()=>bind({load_versions:{a:version}}),/no-retry/);
  clear();
  assert.throws(()=>store.prepare('d'.repeat(64),'child',{load_versions:{a:version}}),/отсутствует/);
  store.authorize('e'.repeat(64),'thread');
  assert.throws(()=>writer.finish(encodeValue(2)),/отменено/);
  assert.throws(()=>bind({load_values:['a']}),/отсутствует/);
});
function fixture(t) {
  const home=mkdtempSync(join(tmpdir(),'native-inputs-'));
  const cache=retainedOutput(home,Date.now,{reuseMs:80});
  t.after(()=>{cache.close();rmSync(home,{force:true,recursive:true})});
  const ctx=controls();
  const req=q=>prepareRevision(cache,scope,q,ctx.prep);
  const stored=k=>cache.sourceTransaction(scope,false,db=>db.get(k));
  return {req,stored,...ctx};
}
test('history records only schema names and rerun retains source, title, version and branch',t=>{
  const {req,stored,publish}=fixture(t);
  const inputs={n:'private-data-only'};
  const load_versions={db:publish('db',98).version};
  const code='print(native_values["n"])';
  req({code,language:'python',code_ref:'fn',inputs,load_versions});
  const history=req({edit:{action:'history',ref:'fn'}}).control.data.items[0];
  assert.deepEqual(history.input_keys,['n']);
  assert.deepEqual(history.version_keys,['db']);
  const prior=stored('fn');
  assert(!JSON.stringify(prior).includes(inputs.n));
  assert(!Object.hasOwn(prior,'inputs'));
  assert(!Object.hasOwn(prior,'load_versions'));
  const edit={action:'rerun',ref:'fn'};
  assert.throws(()=>req({edit,load_versions}),/inputs/);
  assert.throws(()=>req({edit,inputs}),/load_versions/);
  const result=req({edit,inputs:{n:43},load_versions});
  assert.equal(result.args.inputs.n,43);
  assert.equal(result.revision.code,code);
  assert.equal(result.revision.version,1);
  assert.equal(result.revision.action,'rerun');
  assert.deepEqual(stored('fn'),prior);
  const report=revisionReport('\x60\x60\x60python\n'+code+'\n\x60\x60\x60\n\n43',result.revision);
  assert(report.endsWith('\n\n43') && !report.includes(code));
});
test('history searches metadata only, with Unicode matching and stable pagination across sparse results',t=>{
  const {req,stored}=fixture(t);
  for(let i=0;i<74;i++) {
    const match=i%28===0;
    req({code_ref:'row-'+i,language:'python',title:match?'Смета деталей':'Чтение',
      code:'print("только_в_программе")',inputs:{скидка:'невидимый_параметр'}});
  }
  const page=q=>req({edit:{action:'history',...q}}).control;
  const query='  СМЕТА   python  скидкА ';
  const r=page({query,limit:2});
  assert.deepEqual(r.data.items.map(i=>i.ref),['row-56','row-28']);
  assert.match(r.text,/inputs скидка/);
  assert.ok(r.data.before);
  const rest=page({query,limit:2,before:r.data.before}).data;
  assert.equal(rest.items.length,1);assert.equal(rest.items[0].ref,'row-0');
  assert.equal(rest.before,undefined);
  assert.deepEqual(page({query:'невидимый_параметр'}).data.items,[]);
  assert.deepEqual(page({query:'только_в_программе'}).data.items,[]);
  assert.equal(page({query:'ROW-28',limit:1}).data.items[0].ref,'row-28');
  assert.equal(page({ref:'row-0',query:'Смета'}).data.items.length,1);
  assert.equal(page({}).data.items.length,20);
  assert(!Object.hasOwn(stored('row-0'),'inputs'));
  for(const q of [{query:''},{query:' '},{query:'a'.repeat(97)},{query:[]},{limit:0},{limit:21},{limit:'2'}])
    assert.throws(()=>page(q),/не выполнялся/);
});
test('history lookup in another scope cannot expose a program by its metadata',t=>{
  const home=mkdtempSync(join(tmpdir(),'native-fields-'));
  const disk=retainedOutput(home);
  t.after(()=>{disk.close();rmSync(home,{recursive:true,force:true})});
  prepareRevision(disk,scope,{code:'42',title:'Распределение',code_ref:'balance'});
  assert.deepEqual(prepareRevision(disk,'d'.repeat(64),{edit:{action:'history',query:'распределение'}}).control.data.items,[]);
});
test('a rejected edit cannot change the branch or consume a revision name',t=>{
  const {req,stored,publish}=fixture(t);
  const load_versions={a:publish('a',9).version};
  req({code_ref:'price',language:'python',code:'print(1)',load_versions});
  const edit={ref:'price',changes:[{start:1,text:'print(2)'}]};
  const next={edit,code_ref:'price2',load_versions};
  const {version}=publish('a',11,load_versions.a);
  assert.throws(()=>req(next),/текущая/);
  assert.equal(stored('price2'),undefined);
  assert.throws(()=>req({...next,inputs:{'bad key':'test'},load_versions:{a:version}}));
  assert.equal(stored('price2'),undefined);
  req({...next,load_versions:{a:version}});
  assert.equal(stored('price2').version,2);
});
test('fork and rollback without running carry only reusable binding names',t=>{
  const {req,stored}=fixture(t);
  req({code_ref:'base',code:'nativeValues.key',inputs:{key:'not persisted'}});
  req({edit:{ref:'base',action:'fork'},code_ref:'forked'});
  req({edit:{ref:'base',changes:[{start:1,text:'42'}],run:false},code_ref:'modified'});
  req({edit:{ref:'modified',action:'rollback'},code_ref:'restored'});
  for(const key of ['base','forked','modified','restored']) {
    assert.deepEqual(stored(key).input_keys,['key']);
    assert(!JSON.stringify(stored(key)).includes('not persisted'));
    assert.throws(()=>req({edit:{action:'rerun',ref:key}}),/inputs/);
  }
});
test('short and empty streams never need a scratch directory, even at the exact limit',async()=>{
  for(const len of [0,1,11999,12000]) {
    const s=createStreamStore('unused',12000,{mkdtemp(){assert.fail('unexpected spill')}});
    const input=Buffer.alloc(len,0xee);
    const info=await s.capture('stdout',Readable.from([input.subarray(0,14),input.subarray(14)]));
    assert.deepEqual(info,{bytes:len,sha256:checksum(input)});
    input.fill(0);
    assert.deepEqual(s.handles.stdout,Buffer.alloc(len,0xee));
    await s.close();
  }
});
test('concurrent streams spill independently and share one exclusive scratch directory',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'native-streams-'));
  t.after(()=>rmSync(dir,{force:true,recursive:true}));
  for(const [a,b] of [[12001,0],[0,12001],[32768,99001],[12000,12001],[250000,220000]]) {
    const s=createStreamStore(dir,12000);
    const one=async(stream,n)=>{
      const data=Buffer.from(Array.from({length:n},(_,i)=>(i*37)%256));
      const chunks=[data.subarray(0,37),data.subarray(37,12000),data.subarray(12000)];
      const result=await s.capture(stream,Readable.from(chunks));
      assert.deepEqual(result,{bytes:n,sha256:checksum(data)});
      const h=s.handles[stream], file=Buffer.alloc(n);
      if (n<=12000) assert.deepEqual(h,data);
      else {
        assert.equal((await h.read(file,0,n,0)).bytesRead,n);
        assert.deepEqual(file,data);
      }
    };
    await Promise.all([one('stdout',a),one('stderr',b)]);
    const sub=readdirSync(dir);
    assert.equal(sub.length,1);
    assert.equal(readdirSync(join(dir,sub[0])).length,+(a>12000)+ +(b>12000));
    await s.close();
    assert.deepEqual(readdirSync(dir),[]);
  }
});
test('partial writes preserve byte offsets, zero writes fail loudly and owned files are closed',async()=>{
  for(const halt of [false,true]) {
    const storage=Buffer.alloc(17),closed=[];
    const src=Buffer.from('0123456789abcdefg');
    const s=createStreamStore('tmp',8,{
      async mkdtemp(){return 'tmp'},
      async open(f,flags,mode){
        assert.equal(flags,'wx+');assert.equal(mode,0o600);
        return {async write(data,start,count,pos){
          if(halt && pos===8)return {bytesWritten:0};
          const n=Math.min(2,count);
          data.copy(storage,pos,start,start+n);
          return {bytesWritten:n};
        },async close(){closed.push('close')}};
      },
      async unlink(){closed.push('unlink')},async rmdir(){closed.push('rmdir')},
    });
    const op=s.capture('stdout',Readable.from([src.subarray(0,5),src.subarray(5,8),src.subarray(8)]));
    if (halt)await assert.rejects(op,/весь исходный вывод/);
    else {await op;assert.deepEqual(storage,src)}
    await s.close();
    assert.deepEqual(closed,['close','unlink','rmdir']);
  }
});
test('failure opening a spill file never unlinks another file or reports success',async()=>{
  const events=[];
  const s=createStreamStore('tmp',8,{
    async mkdtemp(){return 'tmp'},async open(){throw Object.assign(Error('disk full'),{code:'ENOSPC'})},
    async unlink(){events.push('unlink')},async rmdir(){events.push('dir')},
  });
  await assert.rejects(s.capture('stdout',Readable.from([Buffer.alloc(9)])),/disk full/);
  assert(!Object.hasOwn(s.handles,'stdout'));
  await s.close();assert.deepEqual(events,['dir']);
});
