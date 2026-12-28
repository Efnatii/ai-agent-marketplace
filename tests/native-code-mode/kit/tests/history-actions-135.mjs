import test from 'node:test';
import assert from 'node:assert/strict';
import {makeHistory,table} from './history-fixture-135.mjs';

test('view → linked summary → one scoped result → all 16 saved rows',async()=>{
  const input=table();
  const f=makeHistory([input]);
  const {position}=f.records[0],summary=await f.linked();
  assert.equal(summary.calls.entries.length,1);
  assert.equal(summary.calls.entries[0].operation,'view');
  assert.equal((await f.list()).cellCalls.entries[0].route,'native/action');
  assert.equal(summary.calls.entries[0].invocation,position);
  assert.equal(summary.calls.entries[0].title,input.title);
  assert.ok(!JSON.stringify(summary).includes('QF16'));
  const {result}=await f.open(position);
  assert.equal(result.state,'available');
  assert.equal(result.position,position);
  assert.deepEqual(result.presentation.savedView.data.rows,input.args.inputs.data);
  assert.equal(result.presentation.savedView.data.rows.at(-1)['Позиция'],'QF16');
  assert.doesNotMatch(JSON.stringify(result),/TEST-GRANT|TEST-PATH-GRANT/);
  const ordinary=await f.ordinary(position);
  assert.doesNotMatch(JSON.stringify(ordinary),/TEST-GRANT|TEST-PATH-GRANT|QF16|"savedView"/);
  assert.equal(ordinary.native.operation,'view');
  assert.equal(ordinary.native.language,'text');
  assert.equal(ordinary.source,undefined);
});

test('No association by title, other cell, turn, or middle of a line',async()=>{
  const copied=table();
  const f=makeHistory([copied,{...copied,parent:'item_5778a67f228c5dbdb802'},{...copied,turn:'wrong-turn'}]);
  const [own,other,another]=f.records;
  assert.equal((await f.linked()).calls.entries.length,1);
  for(const pos of [own.position+1,other.position,another.position])assert.equal(await f.open(pos),undefined);
  assert.equal((await f.open(own.position)).result.presentation.savedView.data.rows.length,16);
});

test('Language constraints are not inferred launches and all answer types have a result',async()=>{
  const samples=[
    {op:'help',language:'python',inputs:{query:'проверка схемы'}},
    {catalog:{query:'xlsx',language:'bun'}},
    {op:'profile'},{op:'api'},{op:'doctor'},{op:'kit'},
    {op:'recipe.search',inputs:{query:'ведомость'}},
    {op:'snapshot.list'},{op:'query',inputs:{sql:'select 1 as n'}},
  ];
  const f=makeHistory(samples.map((args,i)=>({args,text:'Данные '+i})));
  const page=await f.linked();
  for(const [index,{position}] of f.records.entries()){
    const item=page.calls.entries.find(e=>e.invocation===position);
    assert.ok(item);
    assert.equal(item.operation,samples[index].op??'catalog');
    assert.equal((await f.list()).cellCalls.entries.find(e=>e.invocation===position).route,'native/action');
    const detail=await f.ordinary(position);
    assert.equal(detail.source,samples[index].inputs?.sql);
    if(samples[index].op==='query')assert.equal(detail.native.language,'sql');
    const out=(await f.open(position)).result;
    assert.equal(out.state,'available');
    assert.equal(out.parts[0].text,'Данные '+index);
  }
});

test('A failed help request and a silent successful response remain distinct',async()=>{
  const f=makeHistory([{args:{op:'help'},text:'Сбой при чтении',failed:true,body:{isError:true}},
    {args:{catalog:{}},text:''}, {args:{op:'api'},text:'',body:{content:[],structuredContent:{v:17}}}]);
  const [failed,silent,data]=await Promise.all(f.records.map(r=>f.open(r.position)));
  assert.ok(failed.result.failed);
  assert.equal(failed.result.parts[0].text,'Сбой при чтении');
  assert.equal(silent.result.state,'available');assert.ok(!silent.result.failed);
  assert.equal(JSON.parse(data.result.parts[0].text).v,17);
});

test('Malformed, failed and mismatched snapshots cannot replace a real error or receipt',async()=>{
  const f=makeHistory([table({rows:'bad'}),table({total:1}),table({count:0}),table({start:-5}),table({columns:[3]}),
    {...table(),failed:true},{...table(),args:{op:'profile'}},{...table(),args:{code:'nodeRepl.write(1)'}}]);
  for(const row of f.records){
    const out=await f.open(row.position);
    assert.equal(out.result.state,'available');
    assert.equal(out.result.presentation?.savedView,undefined);
    assert.ok(!JSON.stringify(out.result).includes('TEST-GRANT'));
  }
});
test('Table window preserves offset and count but does not reuse archive access',async()=>{
  const f=makeHistory([table({start:24,total:96})]);
  const {result}=await f.open(f.records[0].position);
  assert.equal(result.presentation.savedView.windowed,true);
  assert.equal(result.presentation.savedView.data.start,24);
  assert.equal(result.presentation.savedView.data.total,96);
  assert.equal(result.presentation.savedView.key,undefined);
});
test('A lookup does not change the attribution or code of a neighbouring interpreter call',async()=>{
  const f=makeHistory([{args:{op:'help',language:'python'}},{args:{code:'print(17)',language:'python'}},
    {args:{code:'console.log(1)',language:'bun',source_type:'typescript'}}]);
  for(const [i,language] of ['text','python','typescript'].entries()){
    const v=await f.ordinary(f.records[i].position);
    assert.equal(v.native.language,language);
    if(i)assert.equal(v.source,f.records[i].item.arguments.code);
  }
});
test('A 74 KiB saved table is read completely, in bounded disclosures only',async()=>{
  const data=table();
  const rows=data.meta['native-execution/workbench'].view.data.rows;
  for (const row of rows) row['Поле']='Данные 🔧 '.repeat(251)+row['Позиция'];
  const f=makeHistory([data,{args:{op:'help',inputs:{query:'ведомость'}}}]);
  const [one,other]=f.records;
  const {result}=await f.open(one.position);
  const ref=result.presentation.savedViewRef;
  assert.ok(ref.size>60*1024 && ref.size<82*1024,JSON.stringify(ref));
  assert.equal(result.presentation.savedView,undefined);
  const all=[];
  for(let offset=0;offset<ref.size;){
    const part=await f.linked({readResult:{position:one.position,block:ref.block,offset}});
    assert.ok(Buffer.byteLength(JSON.stringify(part))<60*1024);
    const {savedChunk:chunk}=part.result;
    assert.equal(chunk.sha,ref.sha);assert.equal(chunk.offset,offset);
    const bytes=Buffer.from(chunk.payload,'base64');assert.ok(bytes.length>0);
    offset+=bytes.length;all.push(bytes);
  }
  const payload=Buffer.concat(all);
  assert.equal(payload.length,ref.size);
  const {createHash}=await import('node:crypto');
  assert.equal(createHash('sha256').update(payload).digest('hex'),ref.sha);
  assert.deepEqual(JSON.parse(payload).data.rows,rows);
  assert.doesNotMatch(JSON.stringify(await f.ordinary(one.position)),/savedViewRef|savedChunk|QF16/);
  await assert.rejects(f.linked({readResult:{position:one.position,block:ref.block,offset:1}}),/offset/);
  await assert.rejects(f.linked({readResult:{position:other.position,block:ref.block,offset:0}}),/block/);
});
test('Unrepresentable integers in cells are displayed with their exact journal digits',async()=>{
  const data=table();
  const rows=data.meta['native-execution/workbench'].view.data.rows;
  rows.at(-1)['Количество']=JSON.rawJSON('9007199254740993');
  rows.at(-2)['Количество']=JSON.rawJSON('0.12345678901234567890123456789012345');
  const f=makeHistory([data]);
  const out=(await f.open(f.records[0].position)).result.presentation.savedView;
  assert.equal(out.data.rows.at(-1)['Количество'],'9007199254740993');
  assert.equal(out.data.rows.at(-2)['Количество'],'0.12345678901234567890123456789012345');
});
