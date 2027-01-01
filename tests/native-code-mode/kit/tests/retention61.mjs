import assert from 'node:assert/strict';
import test from 'node:test';
import {mkdtempSync,readdirSync,realpathSync,unlinkSync,rmdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve,dirname} from 'node:path';
import {pathToFileURL} from 'node:url';
import {DatabaseSync} from 'node:sqlite';

const releases=resolve(import.meta.dirname,'../plugins/native-code-mode/native-releases');
const moduleAt=name=>import(pathToFileURL(join(releases,readdirSync(releases)[0],name+'.mjs')));
const {retainedOutput}=await moduleAt('native-retained-output');
const {prepareRevision}=await moduleAt('native-source-edits');
const scope='a'.repeat(64), other='b'.repeat(64);
function setup(t) {
    let when=Date.now();
    const base=realpathSync(tmpdir()), dir=mkdtempSync(join(base,'native-cold-review-'));
    const store=()=>retainedOutput(dir,()=>when,{reuseMs:5000});
    let db=store();
    const req=(args,owner=scope)=>prepareRevision(db,owner,args);
    const history=(ref,owner)=>req({edit:{action:'history',...(ref?{ref}:{})}},owner).control.data;
    const run=(ref,owner)=>req({edit:{action:'rerun',ref}},owner);
    const file=join(dir,'retained-code-v1.sqlite');
    const inspect=fn=>{
        db.close();
        const sql=new DatabaseSync(file);
        try{return fn(sql)}finally{sql.close();db=store()}
    };
    t.after(()=>{
        db.close();
        assert.equal(dirname(realpathSync(dir)),base);
        for(const name of readdirSync(dir)){
            assert.match(name,/^retained-code-v1\.sqlite(?:-(?:journal|wal|shm))?$/);
            unlinkSync(join(dir,name));
        }
        rmdirSync(dir);
    });
    return {req,run,history,inspect,clock:ms=>when+=ms,reopen:()=>{db.close();db=store()},
        batch:(s,lo,hi,pad=5)=>assert.equal(db.sourceTransaction(s,true,q=>{
            for(let i=lo;i<=hi;i++)q.put({ref:'r'+i,branch:'r'+i},{code:'1'.repeat(pad),ref:'r'+i});
            return true;
        }),true)};
}
test('255, 256, 257: hot head survives reopen. History is local, paginable and inert.',t=>{
    const {req,run,history,clock,reopen}=setup(t);
    for(let i=1;i<=255;i++)req({code_ref:'sample'+i,code:'print('+i+')',language:'python'});
    assert.equal(history().retention.used,255);
    run('sample1');
    for(let i=256;i<=257;i++){
        reopen();
        req({code_ref:'sample'+i,code:'print('+i+')',language:'python'});
        assert.equal(history().retention.used,256);
        assert.equal(run('sample1').args.code,'print(1)');
        if(i===256)assert.equal(req({edit:{action:'show',ref:'sample2'}}).control.data.code,'print(2)');
    }
    const missing=history('sample2');
    assert.equal(missing.recovery.reason,'scope');
    assert.equal(missing.items.length,20);
    assert.equal(missing.items[0].ref,'sample257');
    assert.throws(()=>run('sample2'),e=>e.recovery?.reason==='scope');
    req({code_ref:'sample2',language:'python',code:'print(0)'},other);
    assert.equal(run('sample2',other).args.code,'print(0)');
    assert.throws(()=>run('sample2'),/недоступна/);
    assert.equal(history('sample1',other).recovery.reason,'unknown');
    assert.deepEqual(history('sample1',other).items.map(x=>x.ref),['sample2']);
    clock(7*86400000+1);
    assert.throws(()=>run('sample1'),e=>e.recovery?.reason==='expired');
    req({code_ref:'new',code:'true'});
    assert.equal(history('sample1').recovery.reason,'expired');
    assert.equal(history().retention.used,1);
});
test('Warm parent must not become a writable head again',t=>{
    const {req,run,history,batch}=setup(t);
    req({code_ref:'original',code:'let n=1;'});
    run('original');
    req({code_ref:'head',edit:{ref:'original',changes:[{start:1,end:1,expected:'let n=1;',text:'let n=2;'}],run:false}});
    run('original');
    assert.throws(()=>req({edit:{ref:'original',changes:[{start:1,text:'oops'}]}}),/изменилась/);
    batch(scope,1,255);
    assert.equal(history('original').recovery.reason,'scope');
    assert.equal(run('head').args.code,'let n=2;');
});
test('Global 2048 and 24 MiB boundaries give different reasons without losing the new write',t=>{
    const {req,history,run,batch,inspect}=setup(t);
    req({code_ref:'hot',code:'1'});
    req({code_ref:'cold',code:'2'});
    run('hot');
    for(let i=1;i<=8;i++)batch(i.toString(16).repeat(64),1,i===8?255:256);
    assert.equal(history('cold').recovery.reason,'global');
    assert.equal(run('hot').args.code,'1');
    batch(other,100,125,1_000_000);
    assert.equal(history('r100',other).recovery.reason,'bytes');
    assert.equal(run('hot').args.code,'1');
    inspect(sql=>{
        const stats=sql.prepare('SELECT count(*) n,sum(length(body)+length(info)) bytes FROM source_versions').get();
        assert(stats.n<=2048&&stats.bytes<=24*1024*1024);
        assert(sql.prepare('SELECT 1 FROM source_versions WHERE seq=(SELECT MAX(seq) FROM source_versions)').get());
        assert(sql.prepare('SELECT count(*) n FROM source_losses').get().n<=4096);
    });
});
test('Match purpose, authority, route and argument contract. Isolate aliases, forks and aborted reservations.',t=>{
    const {req,history,reopen,inspect}=setup(t);
    const arg={language:'python',mode:'isolated',args:['1'],code:'print(1)',title:'Проверить расчёт по отделам'};
    const create=(code_ref,extra={},s)=>req({...arg,...extra,code_ref},s).revision.ref;
    assert.equal(create('base'),'base');
    assert.equal(create('same',{args:['2']}),'base');
    reopen();
    assert.equal(req({edit:{action:'rerun',ref:'same'},args:['3']}).revision.ref,'base');
    assert.equal(create('differentTitle',{title:'Контроль другого документа'}),'differentTitle');
    assert.equal(create('differentLang',{language:'bun'}),'differentLang');
    assert.equal(create('differentInput',{args:[]}), 'differentInput');
    assert.equal(create('differentCwd',{cwd:'x'}),'differentCwd');
    assert.equal(create('same',{},other),'same');
    assert.equal(create('differentCode',{code:'print(2)'}),'differentCode');
    assert.equal(req({code_ref:'fork',edit:{action:'fork',ref:'same',run:false}}).revision.ref,'fork');
    assert.equal(history().retention.used,7);
    req({code_ref:'v2',edit:{ref:'base',changes:[{start:1,expected:arg.code,text:'print(3)'}],run:false}});
    assert.equal(create('afterEdit'),'afterEdit');
    assert.equal(req({edit:{action:'show',ref:'same'}}).control.data.code,arg.code);
    inspect(sql=>sql.exec('UPDATE source_names SET target=(SELECT name FROM source_versions ORDER BY seq DESC LIMIT 1)'));
    assert.throws(()=>req({edit:{action:'show',ref:'same'}}),/недоступна/);
});
