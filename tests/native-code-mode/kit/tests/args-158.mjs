// Real serialization and wave reader, synthetic payloads. No running application.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {readdirSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
const root=join(process.env.NATIVE_TEST_PLUGIN ?? join(import.meta.dirname,'../plugins/native-code-mode'),'native-releases');
const [version,...other]=readdirSync(root);
assert.equal(other.length,0);
const read=name=>import(pathToFileURL(join(root,version,name+'.mjs')).href);
const {argumentView:view,argumentViewKey:key,executionViewScope,codeBlock}=await read('native-raw-view');
const {latestExecutionViews}=await read('native-latest-view');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const {isNativeJobStart}=await read('native-code-mode-chat-records');
const raw='native-execution/raw';
const code='console.log(process.argv.slice(1).length)';
const start={language:'node',mode:'isolated',code,output_format:'raw'};
const edit={ref:'same',action:'rerun'};
const arglist=['C:\\Заявки\\апрель 1\\заказ.xlsx','./копия с пробелом.csv','./копия с пробелом.csv','', '42'];
test('argv is positional, not shell parsed or deduplicated',()=>{
    const request={...start,args:arglist};
    const serialized=JSON.stringify(request);
    assert.deepEqual(view(request),{count:5,rows:arglist.map((v,i)=>[i+1,v||'""'])});
    assert.equal(JSON.stringify(request),serialized);
    assert.deepEqual(view({edit,args:arglist}),view(request));
    assert.deepEqual(view({script_path:'demo.js',args:arglist}),view(request));
});
test('no synthetic fields for a tool action, a control read, job, no inputs, or a literal command',()=>{
    for(const request of [start,{...start,args:[]},{script_path:'a.py',args:['42'],output_format:'raw_view'},
        {op:'query',inputs:{sql:'select 1'}},{...start,values:'put',inputs:{name:1}},{job_id:'id',args:['1']},
        {edit:{ref:'a',action:'history'},inputs:{x:2}},{edit:{ref:'a',run:false},args:['1']},
        {...start,args:[{toString:null}]}])assert.equal(view(request),undefined);
});
test('safe scalars, bounded summaries and pinned references without reading stored values',()=>{
    const request={code:'print(1)',inputs:{file:'План 1.xlsx',page:4,valid:false,missing:null,points:[{x:1}],data:{name:'opaque'}},
        load_values:['cached'],load_versions:{cached:7},load_parts:{window:[1,2]}};
    assert.deepEqual(view(request).rows,[['file','План 1.xlsx'],['page','4'],['valid','false'],['missing','null'],
        ['points','массив · 1'],['data','объект'],['cached','из памяти · v7'],['window','часть из памяти']]);
});
test('option operands, secret names, credentials, nested data and escape controls are filtered',()=>{
    const secret='do-not-echo';
    for(const args of [['--password',secret],['--api-key='+secret],['-p'+secret],['--token:'+secret],
        ['/PassWord:'+secret],['Bearer '+secret],['-H','Authorization: '+secret],['--cookie',secret],
        ['https://example.test?q='+secret],['https://name:'+secret+'@example.test'],['--custom',secret],
        ['\x1b[0m'+secret],['a\u202e'+secret],['pwd='+secret],['--key',secret],['--private-key',secret],
        ['-u','user:'+secret],['sk-proj-'+secret],['{"x":"'+secret+'"}']]){
        const receipt=view({...start,args});
        assert.equal(receipt.count,args.length);
        assert.ok(!JSON.stringify(receipt).includes(secret),JSON.stringify(receipt));
    }
    const inputs={password:secret,oauthToken:secret,api_key:secret,headers:secret,sessionKey:secret,dsn:secret,nested:{x:secret},items:[secret]};
    assert.ok(!JSON.stringify(view({code,inputs})).includes(secret));
    assert.deepEqual(view({...start,args:['--mode','read','--limit=42','--password','one','file.js']}).rows,
        [[1,'--mode'],[2,'read'],[3,'--limit=42'],[4,'--password'],[5,'•••'],[6,'file.js']]);
});
test('maximum size is bounded without server calls or changes to the program',()=>{
    const request={...start,args:Array(128).fill('X:/'+'я'.repeat(3980)+'.txt')};
    const info=view(request);
    assert.equal(info.count,128);
    assert.ok(Buffer.byteLength(JSON.stringify(info))<=8192);
    assert.ok(info.rows.length<info.count||info.rows.some(r=>r[1].startsWith('…')));
    assert.equal(request.args[0].length,3987);
});
test('isolated Node is a job even without script_path, a session or a read-only edit is not',()=>{
    const item=args=>({server:'native_js',tool:'js',arguments:args});
    for(const mode of ['isolated','detached'])assert.equal(isNativeJobStart(item({code,mode})),true);
    for(const args of [{code},{code,mode:'session'},{edit:{ref:'old',action:'show'}}])
        assert.equal(isNativeJobStart(item(args)),false);
    assert.equal(isNativeJobStart(item({script_path:'demo.mjs'})),true);
});
function batch(headless=false){
    const storage=new Map();
    const api=latestExecutionViews({
        putViewWave(scope,key,rank,result){storage.set(scope+key,structuredClone(result));return true;},
        getViewWave(scope,key){return storage.get(scope+key);}
    },undefined,undefined,()=>!headless);
    const original={threadId:randomUUID(),itemId:'unit-'+randomUUID()};
    const scope=executionViewScope(original);
    const launch=(id,payload={})=>{
        const args={...start, ...payload,title:'Запуск '+id};
        api.begin({method:'tools/call',id,params:{name:'js',arguments:args,
            _meta:{...original,callId:'exec-'+randomUUID()}}},[scope,Date.now()+id]);
    };
    const finish=(id,body='OK',structuredContent)=>{
        const result={content:[{type:'text',text:body}],_meta:{[raw]:{source:codeBlock(code,'javascript')}},structuredContent};
        const response=api.finish(id,Buffer.from(JSON.stringify({id,result,jsonrpc:'2.0'})+'\n'));
        assert.deepEqual(JSON.parse(response).result.content,result.content);
        return JSON.parse(response).result;
    };
    return {api,launch,finish,original};
}
test('two concurrent siblings with the same program keep their own arguments regardless of completion order',async()=>{
    const b=batch();
    b.launch(1,{args:['first.csv']});
    b.launch(2,{args:['second.csv']});
    const anchored=b.finish(2);
    assert.equal(anchored._meta[key].rows[0][1],'second.csv');
    const ticket=anchored._meta['native-execution/latest-batch'].key;
    b.finish(1);
    await tick();
    const answer=await b.api.read({method:'tools/call',params:{name:'native_view_wave',arguments:{key:ticket},_meta:b.original}});
    const wave=answer._meta['native-execution/view-wave'];
    const row=wave.companions.find(x=>x.result?._meta?.[key]);
    assert.equal(row.result._meta[key].rows[0][1],'first.csv');
    assert.equal(row.input?.args,undefined);
});
test('the caller retains RAW, sibling tabs never receive a second copy of unmasked argv',async()=>{
    const b=batch();
    b.launch(1,{args:['--password','not-a-real-password']});
    b.launch(2,{args:['next.csv']});
    const job={state:'completed',job_id:randomUUID(),args:['--password','not-a-real-password'],exit_code:0};
    const reply=b.finish(1,'OK',job);
    assert.deepEqual(reply.structuredContent,job);
    b.finish(2);
    await tick();
    const ticket=reply._meta['native-execution/latest-batch'].key;
    const result=await b.api.read({method:'tools/call',params:{name:'native_view_wave',arguments:{key:ticket},_meta:b.original}});
    assert.ok(result._meta['native-execution/view-wave']);
    assert.ok(!JSON.stringify(result).includes('not-a-real-password'));
});
test('a headless client gets no argument projection',()=>{
    const {launch,finish}=batch(true);
    launch(1,{args:['demo.csv']});
    assert.equal(finish(1)._meta[key],undefined);
});
test('a near-full result retains the widget anchor even when arguments would exceed the history limit',()=>{
    const {launch,finish}=batch();
    launch(1,{args:Array(2).fill('C:/'+'x'.repeat(3800)+'.js')});
    const reply=finish(1,'x'.repeat(60400));
    assert.ok(reply._meta.ui?.resourceUri);
    assert.ok(Buffer.byteLength(JSON.stringify(reply))<65536);
});
