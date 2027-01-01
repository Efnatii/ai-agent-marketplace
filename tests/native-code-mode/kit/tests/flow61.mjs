// Consumer tests for the portable Code Mode client. Includes counterexamples.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readdirSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
const root=join(import.meta.dirname,'../plugins/native-code-mode/native-releases');
const {createFlow}=await import(pathToFileURL(join(root,readdirSync(root)[0],'native-flow.mjs')));
const name='mcp__native_js__js';
const ok=structuredContent=>({structuredContent});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const spec={name,description:'Native wait_total_ms'};
const profile=()=>ok({version:'trial',release:'test',connection:{transport:{id:'channel'}}});
const success=extra=>ok({state:'completed',exit_code:0,...extra});
test('Only a signalled failure requests one view. Even a failed view keeps the first error',async()=>{
    for(const [flag,enabled,count] of [[false,true,1],[true,false,1],[true,true,2]]){
        const calls=[];
        const f=createFlow({[name]:async a=>{
            calls.push(a);
            return {isError:true,structuredContent:{exit_code:a.show_error?8:1,native_view:{show_error:flag}}};
        }},{catalog:[spec]});
        await assert.rejects(f.native({title:'Отклонить строку',code:'throw 1'},{showError:enabled}),
            e=>e.kind==='process'&&e.reply.structuredContent.exit_code===1);
        assert.equal(calls.length,count);
        if(count===2)assert.deepEqual(Object.keys(calls[1]).sort(),['show_error','title']);
    }
});
test('Exact discovery across 16 permutations, disabled, missing and stale entries',async()=>{
    for(let i=0;i<16;i++){
        const catalog=Array.from({length:15},(_,k)=>({name:name+'_reset'+k}));
        catalog.splice(i,0,spec);
        let calls=0,searches=0;
        const f=createFlow({[name]:()=>{calls++;return profile()},
            tool_search:async({limit})=>{assert(limit>=8);searches++;return {tools:catalog.slice(0,limit)}}});
        const found=await f.health({synthetic:true,rules:'test'});
        assert(found.available&&found.version==='trial');
        assert.equal(found.stage,'synthetic');
        assert.equal(calls,1);
        assert.equal(searches,i<8?1:2);
    }
    let wrong=0;
    const f=createFlow({[name+'_reset']:()=>wrong++,tool_search:async()=>({tools:[{name:name+'_reset'}]})});
    assert.equal((await f.health()).status,'unavailable');
    assert.equal(wrong,0);
    const g=createFlow({tool_search:async()=>({tools:[]}),[name]:()=>wrong++});
    assert.equal((await g.health()).available,false);
    assert.equal(wrong,0);
    const x=createFlow({tool_search:()=>assert.fail(),[name]:profile},{catalog:[{name}]});
    assert((await x.health()).available);
});
test('Broken channel performs one shared profile and zero automatic write replays',async()=>{
    const calls=[];
    const f=createFlow({[name]:async a=>{
        calls.push(a.op||'write');
        if(!a.op)throw Error('Transport closed');
        if(a.op==='profile'){await sleep(10);return profile()}
        return success();
    }});
    await assert.rejects(f.native({code:'write()'}),e=>e.replayed===false&&e.kind==='transport');
    const results=await Promise.allSettled(Array.from({length:12},()=>f.native({op:'help'})));
    assert(results.every(x=>x.status==='fulfilled'));
    assert.equal(calls.filter(x=>x==='write').length,1);
    assert.equal(calls.filter(x=>x==='profile').length,1);
    const g=createFlow({[name]:async()=>{throw Error('Transport closed')}});
    await assert.rejects(g.native({code:'first'}));
    await assert.rejects(g.native({code:'another'}),/не отправлялся/);
});
test('30 invalid timeouts are reported once. The independent command still completes',async()=>{
    const sent=[];
    const f=createFlow({[name]:a=>{sent.push(a);return success({value:42})}});
    const result=await f.batch([...Array.from({length:30},(_,i)=>({code:'print('+i+')'})),{code:'print(42)',yield_after_ms:20}],
        {base:{language:'python',yield_after_ms:18000}});
    assert.deepEqual(sent.map(x=>x.code),['print(42)']);
    assert.equal(result.issues.length,1);
    assert.equal(result.issues[0].indices.length,30);
    assert.match(result.issues[0].message,/yield_after_ms.*15000/);
    assert.equal(result.results[30].value.structuredContent.value,42);
    for(const a of [{job_ids:[]},{job_ids:['a','a']},{job_id:'x',wait_for:'any'},{project:true,cwd:'x'},{code:'1',edit:{}},{wait_ms:0}])
        await assert.rejects(f.native(a));
    assert.equal(sent.length,1);
});
test('A failed process, a refused tool, nested validation and incomplete data are distinguishable',async()=>{
    const answers=[{isError:true,content:[{type:'text',text:'invalid argument'}]},
        ok({state:'completed',exit_code:1}),success({result:{steps:[{status:'fail'}]}}),
        success({result:{errors:['wrong quantity']}}),success({result:{complete:false}}),
        success({rows:[{status:'failed',fail:true}],value:17}),success({value:5})];
    const f=createFlow({[name]:a=>answers[+a.code]});
    const x=await f.batch(answers.map((_,i)=>({code:String(i)})),{verify:(r,i)=>i!==6});
    assert.deepEqual(x.results.map(xr=>xr.ok?'success':x.issues[xr.issue].kind),
        ['tool','process','application','application','incomplete','success','application']);
    assert.equal(x.results[5].value.structuredContent.value,17);
    const g=createFlow({[name]:()=>ok({transfer:{saved:{name:'x',version:11}}})});
    const v=await g.native({code:'ok',save_as:'x'});
    assert.deepEqual(g.saved(v),{load_versions:{x:11}});
    await assert.rejects(g.native({code:'bad',save_as:'y'}),e=>e.kind==='transfer');
});
test('Validation checks the operation and never treats user text or rows as program failures',async()=>{
    const op='table.check';
    const jobs=[
        {validation:{op,ok:false},stdout:{text:'{"ok":true}'}},
        {validation:{op,ok:true},stdout:{text:'{"ok":true,"rows":[{"ok":false}]}'}},
        {validation:{op,ok:true,review_required:true}},
        {validation:{op:'document.diff',ok:true}},
        {stdout:{text:'{"ok":false}'}},
        {stdout:{text:'{"result":{"ok":true}}'}},
        {stdout:{truncated:true,text:'{"ok":true}'}},
        {stdout:{text:'{"ok":false}'}}
    ];
    const f=createFlow({[name]:a=>success(jobs[a.inputs?.i??7])});
    const rows=jobs.map((_,i)=>i===7?{code:'console.log(JSON.stringify({ok:false}))'}:{op,inputs:{i}});
    const b=await f.batch(rows);
    assert.deepEqual(b.results.map(x=>x.ok?'ok':b.issues[x.issue].kind),
        ['application','ok','incomplete','incomplete','application','ok','incomplete','ok']);
    assert.equal(b.results[0].reply.structuredContent.exit_code,0);
    assert.equal(b.results[4].reply.structuredContent.stdout.text,'{"ok":false}');
});
test('Wait once with a declared deadline. A quick completion is observed first. Abort cancels only the original task',async()=>{
    let calls=[],order=[];
    const f=createFlow({[name]:async a=>{
        calls.push(a);
        if(!a.job_id)return ok({state:'running',job_id:a.code});
        if(a.action==='cancel')return ok({state:'cancelled',job_id:a.job_id});
        if(a.job_id==='jobC'){await sleep(12);return ok({state:'cancelled',job_id:a.job_id})}
        await sleep(a.job_id==='jobA'?25:1);
        return success({job_id:a.job_id});
    }},{catalog:[spec]});
    const r=await f.batch([{code:'jobA'},{code:'jobB'}],{onSettled:(_,i)=>order.push(i),timeout:66000});
    assert(r.ok);assert.deepEqual(order,[1,0]);
    assert.equal(calls.filter(a=>a.wait_total_ms>60000).length,2);
    assert.equal(calls.length,4);
    const stopper=new AbortController();
    const task=f.native({code:'jobC'},{signal:stopper.signal,cancelOnAbort:true});
    setTimeout(()=>stopper.abort(),3);
    await assert.rejects(task,e=>e.reply?.structuredContent?.state==='cancelled');
    assert.equal(calls.filter(x=>x.action==='cancel'&&x.job_id==='jobC').length,1);
    assert.equal(calls.filter(x=>x.code==='jobC').length,1);
    const cancelled=await f.batch([{job_id:'jobD',action:'cancel'}]);
    assert.equal(cancelled.ok,true);
    assert.equal(cancelled.results[0].value.structuredContent.state,'cancelled');
});
test('Target range, exact tail, full digest, changed hash and duplicate pages',async()=>{
    const data=Buffer.from('A'.repeat(83120)+'=42'), hash=b=>createHash('sha256').update(b).digest('hex');
    const sha=hash(data);
    let sent=[],fault;
    const f=createFlow({[name]:a=>{
        sent.push(a);
        const offset=a.tail_bytes?Math.max(0,data.length-a.tail_bytes):a.offset;
        const len=Math.min(32768,a.limit_bytes||32768,data.length-offset);
        const rec={bytes:data.length,base64:data.subarray(offset,offset+len).toString('base64'),
            offset:fault==='duplicate'?0:offset,sha256:fault==='change'&&offset?'a'.repeat(64):sha,next_offset:offset+len===data.length?null:offset+len};
        return {content:[{type:'resource_link',name:'stdout',uri:'data:application/json;base64,'+Buffer.from(JSON.stringify(rec)).toString('base64')}]};
    }});
    const tail=await f.stream('s','stdout',{tailBytes:3,expectedSha256:sha,maxBytes:3});
    assert.equal(Buffer.from(tail.data).toString(),'=42');assert(!tail.complete&&tail.offset===83120);
    assert.equal(sent.length,1);assert(!('offset' in sent[0]));
    const part=await f.stream('s','stdout',{offset:10,length:13});
    assert.equal(part.next_offset,23);assert.equal(part.bytes,13);
    assert.equal((await f.stream('s','stdout',{verifyDigest:hash})).pages,3);
    for(fault of ['change','duplicate']){
        let delivered=0;
        await assert.rejects(f.stream('s','stdout',{onPart:()=>{delivered++}}),/диапазон/);
        assert.equal(delivered,1);
    }
    await assert.rejects(f.stream('s','stdout',{expectedSha256:'b'.repeat(64)}));
});
test('20 context transitions. No code, path, or log in the resume object. Version mismatch yields no candidate',async()=>{
    const memory=new Map();
    let sent=0;
    const tools={[name]:async a=>{
        sent++;
        assert(!a.code);
        const k=JSON.stringify([a.inputs.id,a.inputs.version]);
        if(a.op==='checkpoint.put'){memory.set(k,structuredClone(a.inputs.value));return ok({ok:true})}
        assert.equal(a.op,'checkpoint.get');
        return ok(memory.has(k)?{hit:true,value:memory.get(k)}:{hit:false});
    }};
    const client=(v='env-A')=>createFlow(tools,{scope:'own'}).handoff('resume',v);
    for(let k=0;k<20;k++){
        const value={language:'bun',ref:'rev'+k,session_id:'main',job_id:'job-'+k,next:'read_tail'};
        await client().save(value);
        assert.deepEqual(await client().load(),value);
        assert.equal(await client('env-B').load(),null);
    }
    assert.equal(sent,60);
    for(const bad of [{code:'1'},{language:'node',next:'write()',ref:'x'},{language:'node',next:'continue',file:'/private/file'}])
        await assert.rejects(client().save(bad));
    assert.equal(sent,60);
});
