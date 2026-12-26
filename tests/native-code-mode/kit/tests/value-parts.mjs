// node --test tests/value-parts.mjs from the kit or a marketplace checkout.
import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, readdirSync, rmSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const dir=join(plugin,'native-releases');
const [folder]=readdirSync(dir);
const load=file=>import(pathToFileURL(join(dir,folder,'native-'+file+'.mjs')));
const {createValueStore,describeTransfer}=await load('shared-values');
const {encodeValue,decodeValue,readNativeValues,VALUE_BYTES}=await load('value-codec');
const {prepareRevision}=await load('source-edits');
const {retainedOutput}=await load('retained-output');
const {nameForSession}=await load('inline-routing');
const S='e'.repeat(64), thread='own';
function fixture(){
  const store=createValueStore();
  store.authorize(S,thread);
  const control=args=>store.metadata(S,args);
  const put=(inputs,opts={})=>control({values:'put',inputs,...opts}).data;
  const read=(load_parts,opts={})=>control({values:'read',load_parts,...opts}).data.values;
  const start=args=>store.prepare(S,thread,args);
  const save=(name,value)=>start({save_as:name}).finish(encodeValue(value)).saved;
  const values=()=>control({values:'list'}).data.values;
  return {store,start,control,put,read,save,values};
}
const numbers=n=>Array.from({length:n},(_,i)=>i%2?-i:i);
const part=(name,version,path=[],opts={})=>({name,version,path,...opts});
const span=(start,count)=>({start,count});

test('put is atomic on collisions, capacity, bad data, pending writes and replacement',()=>{
  const {put,start,values,read,control}=fixture();
  const a=put({first:7,second:'private-identifier'});
  assert.equal(a.saved.length,2);
  assert.equal(a.saved[0].version,a.versions.first);
  assert(!JSON.stringify(a).includes('private-identifier'));
  const before=values();
  const version=a.versions.first;
  for(const bad of [
    ()=>put({fresh:1,first:1}),()=>put({fresh:1,first:2},{if_version:version}),
    ()=>put({first:17},{if_version:version+1}),()=>put({fresh:2,no:Infinity}),
    ()=>put({first:'new'},{if_version:0}),()=>put({fresh:'x'.repeat(110000),other:'y'.repeat(88000)}),
    ()=>put({fresh:1},{if_version:null}),()=>put({fresh:1},{if_version:false}),
    ()=>put({fresh:1},{code:'42'}),()=>put({fresh:1},{mode:'session'}),
    ()=>control({values:'put'}),()=>control({values:'put',inputs:{}}),
    ()=>control({values:'drop',inputs:{first:3},save_as:'first',if_version:version})
  ]){assert.throws(bad);assert.deepEqual(values(),before);}
  const tx=start({save_as:'first',if_version:version});
  const done=tx.track('busy');
  assert.throws(()=>put({first:22},{if_version:version}),/busy/);
  assert.throws(()=>read({x:part('first',version)}),/busy/);
  assert.throws(()=>control({values:'drop',save_as:'first',if_version:version}),/busy/);
  assert.deepEqual(values(),before);
  done();
  const replace=put({first:99},{if_version:version});
  assert.throws(()=>tx.finish(encodeValue(0)),/изменилась/);
  assert.throws(()=>read({x:part('first',version)}),/текущая/);
  assert.equal(read({x:part('first',replace.versions.first)}).x,99);
  for(let i=0;i<125;i++)put({['v'+i]:i});
  const edge=values();
  assert.equal(edge.length,127);
  assert.throws(()=>put({fits:42,excess:0}),/места/);
  assert.deepEqual(values(),edge);
  put({last:42});
  assert.equal(values().length,128);
});

test('scope capacity is accounted on the canonical typed tree, including the last member',()=>{
  const {put,values}=fixture();
  const text='x'.repeat(196560);
  for(let i=0;i<16;i++)put({['p'+i]:text});
  const full=values();
  assert(full.reduce((n,x)=>n+x.bytes,0)<=4*1024*1024);
  assert.throws(()=>put({left:0,right:'a'.repeat(8192)}),/места/);
  assert.deepEqual(values(),full);
  const replaced=put({p0:1},{if_version:full[0].version});
  assert(replaced.versions.p0>full[0].version);
  put({left:0,right:'a'.repeat(8192)});
});

test('exact paths, aliases, empty slices and zero-like fields are data',()=>{
  const {put,start,read,control}=fixture();
  const data=JSON.parse('{"план.[]":[{"":null,"0":false,"sum":0},"α","β","😀"],"__proto__":{"constructor":"field"}}');
  const v=put({set:data,scale:2}).versions;
  const at=(...path)=>part('set',v.set,['план.[]',...path]);
  const load_parts={empty:at(0,''),flag:at(0,'0'),amount:at(0,'sum'),segment:{...at(),...span(1,3)},
    nil:{...at(),...span(4,0)},str:part('set',v.set,['__proto__','constructor'])};
  const selected=read(load_parts,{load_versions:{scale:v.scale}});
  assert.deepEqual(selected,{scale:2,empty:null,flag:false,amount:0,segment:['α','β','😀'],nil:[],str:'field'});
  const running=start({load_parts,inputs:{more:23},load_versions:{scale:v.scale}});
  const before=readNativeValues(running.frame);
  assert.deepEqual(before,{...selected,more:23});
  before.segment.length=0;
  assert.deepEqual(readNativeValues(running.frame).segment,['α','β','😀']);
  const receipt=running.finish();
  const slice=receipt.loaded.find(x=>x.name==='segment');
  assert.equal(slice.from,'set');
  assert.equal(slice.total,4);
  assert.equal(slice.bytes,Buffer.byteLength(JSON.stringify(encodeValue(selected.segment))));
  assert.equal(slice.version,v.set);
  assert.match(describeTransfer(receipt),/segment.*set/);
  assert(!JSON.stringify(receipt).includes('план'));
  assert(!JSON.stringify(receipt).includes('😀'));
  const raw=control({values:'read',output_format:'raw',load_parts});
  assert(!raw.text.includes('α'));
  assert.equal(raw.data.values.str,'field');
  assert(control({values:'read',load_parts}).text.includes('α'));
});

test('literal object names are safe at the store boundary',()=>{
  const {put,control}=fixture();
  const input=JSON.parse('{"__proto__":"a","constructor":"b","toString":"c","hasOwnProperty":"d"}');
  const {versions}=put(input);
  assert(Object.hasOwn(versions,'__proto__'));
  const r=control({values:'read',load_versions:versions});
  assert.deepEqual(r.data.values,input);
  assert.equal(Object.getPrototypeOf(r.data.values),Object.prototype);
});

test('invalid or ambiguous selections never fall back to the complete value',()=>{
  const {put,start,read,control}=fixture();
  const {v}=put({v:[1,2,[3]]}).versions;
  const p=part('v',v);
  for(const wrong of [
    null,[],true,'v',{}, {...p,version:null},{...p,version:1.5},{...p,version:0},
    {...p,version:String(v)},{...p,version:v+1},{...p,name:'missing'}, {...p,extra:4},
    {...p,path:1},{...p,path:null},{...p,path:['0']},{...p,path:[-1]},
    {...p,path:[0.1]},{...p,path:[3]}, {...p,path:[false]}, {...p,path:[0,0]},
    {...p,path:[2,'0']},{...p,path:Array(21).fill(0)}, {...p,start:1},
    {...p,count:1},{...p,...span(0,4)},{...p,...span(4,0)},{...p,...span(2,-1)},
    {...p,...span(true,2)},{...p,...span(2,null)}, {...p,...span(0,0.75)},
    {...p,path:[0],...span(0,1)}
  ]) assert.throws(()=>read({alias:wrong}));
  for(const q of [
    {load_parts:{}},{load_parts:null},{load_parts:{'bad key':p}},
    {load_parts:{alias:p},inputs:{alias:0}}, {load_versions:{v},load_parts:{v:p}},
    {load_parts:{alias:p},inputs:Object.fromEntries(numbers(16).map((_,i)=>['v'+i,i]))},
    {load_parts:{alias:p},mode:'isolated'}, {load_parts:{alias:p},mode:'detached'}
  ])assert.throws(()=>start(q));
  for(const q of [{},{load_values:['v']},{inputs:{q:3}},{load_parts:{v:p},save_as:'x'}])
    assert.throws(()=>control({values:'read',...q}));
  assert.throws(()=>nameForSession({load_parts:{alias:p},mode:'isolated'}));
});

test('select small parts across oversized aggregate inputs without charging the source twice',()=>{
  const {start,put,read}=fixture();
  const a=put({one:{description:'х'.repeat(85000),s:17}}).versions.one;
  const b=put({two:{description:'y'.repeat(170000),s:25}}).versions.two;
  const p=part('one',a);
  assert.throws(()=>start({load_versions:{one:a,two:b}}),/256/);
  assert.throws(()=>start({load_parts:{a:p,b:p}}),/256/);
  assert.throws(()=>read({a:p}),/16 КиБ/);
  assert.deepEqual(read({x:part('one',a,['s']),y:part('two',b,['s'])}),{x:17,y:25});
});

test('byte slices and exact integers remain native. JSON never silently changes types',()=>{
  const {start,read,save}=fixture();
  const v=save('packet',{bytes:Buffer.from([0,255,10,8,0]),large:2n**70n,neg:-0}).version;
  for(const path of [[],['bytes'],['large'],['neg']])assert.throws(()=>read({q:part('packet',v,path)}),/без потерь/);
  const slice=part('packet',v,['bytes'],span(1,3));
  const frame=start({load_parts:{out:slice,big:part('packet',v,['large']),n:part('packet',v,['neg'])}}).frame;
  const x=readNativeValues(frame);
  assert.deepEqual(x.out,Buffer.from([255,10,8]));
  assert.equal(x.big,2n**70n);
  assert(Object.is(x.n,-0));
  assert.throws(()=>start({load_parts:{q:{...slice,start:4}}}),/границы/);
});

test('integer columns are compact only in the kernel transport and never reused by reference',()=>{
  const {save,start}=fixture();
  const data=numbers(7900);
  data[7]=Number.MIN_SAFE_INTEGER;data[9]=Number.MAX_SAFE_INTEGER;
  const s=save('big',{rows:data});
  const q={load_versions:{big:s.version}};
  const {frame}=start(q);
  assert.equal(frame.items[0].value.v[0].v.t,'ia');
  assert(JSON.stringify(frame).length<s.bytes/2);
  assert.equal(start(q).loaded[0].bytes,s.bytes);
  const x=readNativeValues(frame);
  assert.deepEqual(x.big.rows,data);
  x.big.rows.splice(0);
  assert.deepEqual(readNativeValues(start(q).frame).big.rows,data);
  assert.throws(()=>decodeValue(frame.items[0].value));
  assert.throws(()=>start({save_as:'test'}).finish(frame.items[0].value));
  assert.throws(()=>start({inputs:{a:data,b:data}}),/256/);
  const mixed=[...numbers(64),-0,2n**62n,true,null,1.5,'33'];
  assert.deepEqual(readNativeValues(start({inputs:{mixed}}).frame).mixed,mixed);
  assert.throws(()=>readNativeValues({items:[{name:'x',value:{t:'ia',v:[1,'2']}}]}));
  assert.throws(()=>readNativeValues({items:[{name:'x',value:{t:'ia',v:numbers(8192)}}]}));
  assert.throws(()=>start({inputs:{p:'x'.repeat(VALUE_BYTES)}}));
});

test('reserving one name never revives a stale scope or a queued version',async()=>{
  const {store,put,values,start}=fixture();
  const v=put({source:5}).versions.source;
  const q={load_parts:{x:part('source',v)}};
  store.preflight(S,thread,q);
  put({source:8},{if_version:v});
  assert.throws(()=>start(q),/текущая/);
  const child='f'.repeat(64);
  assert.throws(()=>store.prepare(child,'other',q),/отсутствует/);
  const waiting=Promise.withResolvers();
  const data={values:'capture',save_as:'late'};
  const pending=store.capture({thread,sessionScope:S},data,()=>waiting.promise);
  store.authorize('other-policy',thread);
  store.authorize(S,thread);
  waiting.resolve({bytes:Buffer.from([1]),receipt:{stream:'stdout',bytes:1,state:'completed'}});
  await assert.rejects(pending,/отменено/);
  assert.deepEqual(values(),[]);
  const other=fixture();
  const updated=other.put({source:4}).versions.source;
  assert.notEqual(updated,v);
  assert.throws(()=>other.start(q),/текущая/);
});

test('concurrent input commit wins over late capture and keeps its content',async()=>{
  const {store,put,read}=fixture();
  const pending=store.capture({thread,sessionScope:S},{values:'capture',save_as:'win'},async()=>({
    bytes:Buffer.from('late'),receipt:{stream:'stderr',bytes:4,state:'failed'}}));
  const win=put({win:'now'}).versions.win;
  await assert.rejects(pending,/изменилась/);
  assert.equal(read({newer:part('win',win)}).newer,'now');
});

test('source replay keeps required aliases only, revalidates pins, never advances a failed revision',t=>{
  const {store,put}=fixture();
  const root=mkdtempSync(join(tmpdir(),'parts-revision-'));
  const db=retainedOutput(root);
  t.after(()=>{db.close();rmSync(root,{recursive:true,force:true});});
  const req=q=>prepareRevision(db,S,q,a=>store.preflight(S,thread,a));
  const stored=k=>db.sourceTransaction(S,false,local=>local.get(k));
  const v=put({a:{hiddenColumn:[10,20,30]}}).versions.a;
  const load_parts={quote:part('a',v,['hiddenColumn'],span(0,2))};
  const r=req({code_ref:'cost',code:'print(sum(native_values["quote"]))',language:'python',load_parts});
  assert.equal(r.revision.version,1);
  const raw=JSON.stringify(stored('cost'));
  for(const x of ['hiddenColumn',String(v),'10,20,30']) assert(!raw.includes(x));
  const results=req({edit:{action:'history',query:'quote'}}).control.data.items;
  assert.equal(results.length,1);
  assert.deepEqual(results[0].part_keys,['quote']);
  const edit={action:'rerun',ref:'cost'};
  for(const q of [{},{inputs:{quote:[10]}},{load_values:['quote']}])
    assert.throws(()=>req({edit,...q}),/load_parts/);
  const view=req({edit,load_parts:{quote:{...load_parts.quote,...span(1,2)}}});
  assert.equal(view.args.load_parts.quote.start,1);
  assert.equal(view.revision.version,1);
  req({edit:{action:'fork',ref:'cost'},code_ref:'branch'});
  assert.deepEqual(stored('branch').part_keys,['quote']);
  const changed={edit:{ref:'cost',changes:[{start:1,text:'print(len(native_values["quote"]))'}]},code_ref:'next'};
  assert.throws(()=>req({...changed,load_parts:{quote:{...load_parts.quote,version:v+1}}}),/текущая/);
  assert.equal(stored('next'),undefined);
  assert.equal(req({...changed,load_parts}).revision.version,2);
});
