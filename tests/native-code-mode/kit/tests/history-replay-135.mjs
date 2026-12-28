import { readFileSync, readdirSync, existsSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
const [engine,root,target,modeFixture] = process.argv.slice(2);
const {readCodeModeHistory:read}=await import(pathToFileURL(engine));
const index=JSON.parse(readFileSync(join(root,'index.json'),'utf8'));
const hash=b=>createHash('sha256').update(b).digest('hex');
const logs=join(root,'sessions','2026','12');
const all=readdirSync(logs,{recursive:true}).filter(p=>p.endsWith('.jsonl'));
const result={engine:hash(readFileSync(engine)),cases:{},mismatches:[]};
for (const [key,{thread,log,calls}] of Object.entries(index)){
    const files=all.filter(s=>s.endsWith(thread+'.jsonl'));
    assert.equal(files.length,1);
    const bytes=readFileSync(join(logs,files[0]));
    assert.equal(hash(bytes),log);
    const at=p=>JSON.parse(bytes.subarray(p,bytes.indexOf(10,p)).toString('utf8'));
    const readlog=options=>read(root,thread,options);
    const visited=new Set();
    const stats=result.cases[key]={log,expected:calls.length,cells:0,titles:0,shown:0,readable:0,code:0,errors:0,rows:[]};
    function check(ok,issue,details) {if(!ok)result.mismatches.push({key,issue,details});}
    let before;
    for(let i=0;i<100;i++){
        const page=await readlog({before});
        for (const meta of page.cells){
            const origin=at(meta.cell).payload;
            stats.cells++;
            stats.titles+=meta.titles?.length??0;
            const code=await readlog({cell:meta.cell});
            let prior, count=0;
            for(let j=0;j<50;j++){
                const {cellCalls:items}=await readlog({cell:meta.cell,view:'cell_calls',before:prior});
                const linked=await readlog({cell:meta.cell,linkedItem:origin.id,before:prior,savedArchives:true});
                assert.equal(linked.cell,meta.cell);
                const positions=new Set(linked.calls.entries.map(e=>e.invocation));
                check(items.state==='available','cell state',items.state);
                for(const row of items.entries){
                    if(!Number.isSafeInteger(row.invocation)){
                        const matches=calls.filter(r=>r.id===row.callId);
                        check(false,'no per-cell link',{call:row.callId,tool:row.tool,title:row.title});
                        if(matches.length===1){visited.add(matches[0].id);stats.shown++; count++;stats.rows.push({id:row.callId,route:row.route,title:row.title,result:'without-history-address'});}
                        continue;
                    }
                    const logged=at(row.invocation).payload.item;
                    const actual=calls.find(r=>r.id===logged.id);
                    assert.ok(actual);
                    check(!visited.has(actual.id),'duplicate',actual.id);
                    visited.add(actual.id);
                    const detail=await readlog({invocation:row.invocation});
                    const present=detail?.result?.state==='available';
                    if(actual.parent){
                        check(positions.has(row.invocation),'missing entry on linked route',row.title);
                        const out=await readlog({cell:meta.cell,linkedItem:actual.parent,readResult:{position:row.invocation,block:0,offset:0}});
                        check(out?.result?.state==='available' && out?.result?.position===row.invocation,'disclosure',actual.id);
                        stats.linked=(stats.linked??0)+Number(out?.result?.state==='available');
                        if(key==='table'){
                            const snap=out?.result?.presentation?.savedView;
                            check(snap?.kind==='table','no saved table',actual.id);
                            check(!detail?.result?.presentation?.savedView,'widget-only view in ordinary output',actual.id);
                            if(snap){
                                assert.deepEqual(snap.data.rows,logged.arguments.inputs.data);
                                stats.savedRows=snap.data.rows.length;
                                stats.lastRow=snap.data.rows.at(-1);
                                assert.equal(snap.data.total,16);
                                if(modeFixture===undefined)throw Error('Missing output file for markup test');
                                const fixture={cell:meta.cell,thread,linkedItem:origin.id,page:linked,reply:out};
                                if(!existsSync(modeFixture))writeFileSync(modeFixture,JSON.stringify(fixture),{flag:'wx'});
                                else assert.deepEqual(JSON.parse(readFileSync(modeFixture)),JSON.parse(JSON.stringify(fixture)));
                            }
                        }
                    }
                    const appFailed=Boolean(detail?.result?.failed);
                    stats.shown++; count++;
                    stats.readable+=Number(present);
                    stats.errors+=Number(appFailed);
                    if(actual.parent)check(actual.parent===origin.id,'parent',actual.id);
                    check(actual.status===row.status,'status',[actual.status,row.status]);
                    check((actual.status==='failed')===appFailed,'failure',actual.id);
                    check(present,'unavailable',actual.id);
                    if(actual.title)check(actual.title===row.title,'title',[actual.title,row.title]);
                    const body=logged.arguments.code;
                    const source=detail.source;
                    if(body){
                        check(source===body,'code',[actual.id,typeof source,body.length,source?.length]);
                        if(body===source)stats.code++;
                    }
                    stats.rows.push({id:actual.id,title:row.title,route:row.route,language:detail.native?.language,source:typeof source==='string'?hash(source):undefined,result:detail?.result?.state,error:appFailed,output:hash(JSON.stringify(detail?.result??null))});
                }
                if(items.before===undefined)break;
                assert.ok(prior===undefined || items.before<prior);
                prior=items.before;
            }
            check(meta.recordedCalls?.count===count,'shortlist count',[meta.recordedCalls?.count,count]);
            check(typeof code?.source==='string'&&code.source.length>0,'cell source',Object.keys(code??{}));
        }
        if(page.before===undefined)break;
        assert.ok(before===undefined || page.before<before);
        before=page.before;
    }
    check(visited.size===calls.length,'count',[visited.size,calls.length]);
    check(calls.every(c=>visited.has(c.id)),'missing',calls.filter(c=>!visited.has(c.id)).map(c=>c.id));
    console.log(key,stats.cells,stats.shown,stats.readable,stats.code,stats.errors);
}
result.verified=result.mismatches.length===0;
if(!result.verified)console.log('issues',result.mismatches.length,JSON.stringify(result.mismatches.slice(0,4)).slice(0,680));
const report=target;
if(!existsSync(report))writeFileSync(report,JSON.stringify(result,null,2),{flag:'wx'});
else assert.deepEqual(JSON.parse(readFileSync(report)),result);
assert.ok(result.verified);
