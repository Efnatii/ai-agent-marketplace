"""Reopen real RAW jobs in the same isolated thread. Rehash pages without printing them to model context."""
from pathlib import Path
import sys,json,hashlib
sys.dont_write_bytecode=True
from local_host import MODEL,sha,local_host,pack
from roundtrip import result
def digest(n):
    return hashlib.sha256((bytes(range(256))*(n//256+1))[:n]).hexdigest()
start='''// @exec: {"yield_time_ms": 60000}
if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
const call=async a=>{const r=await tools.mcp__native_js__js({...a,output_format:"raw"});
 if(r.isError)throw Error(r.content.filter(x=>x.text).map(x=>x.text).join(";").slice(0,200));return r};
'''
source="""import sys
for stream,n in zip((sys.stdout.buffer,sys.stderr.buffer),native_values["size"]):
    stream.write((bytes(range(256))*(n//256+1))[:n])
"""
verify="""import base64,json,hashlib
ans=[]
for stream,blocks in enumerate(native_values['frames']):
    h=hashlib.sha256()
    off=0
    for i,v in enumerate(blocks):
        z=json.loads(base64.b64decode(v,validate=True))
        assert z['offset']==off
        data=base64.b64decode(z['base64'],validate=True)
        h.update(data)
        off+=len(data)
        assert z['next_offset']==(off if i<len(blocks)-1 else None)
    assert z['bytes']==off and z['sha256']==h.hexdigest()
    ans.append([off,h.hexdigest(),len(blocks)])
print(json.dumps(ans))
"""
def instance(cli,profile,work,path):
    assert __debug__ and not path.exists() and not (profile/'auth.json').exists()
    state=json.loads((profile/'code-mode/native-plugin/current.json').read_bytes())
    package=Path(__file__).resolve().parents[1]
    assert state['version']=='1.0.17' and state['sourceHash']==sha((package/'inventory.json').read_bytes())
    assert state['engine']=='native-2534e2d1d1263386'
    for name,value in json.loads((package/'inventory.json').read_bytes()).items():
        if name.startswith('plugins/native-code-mode/'):
            assert sha((Path(state['installed'])/name.split('/',2)[2]).read_bytes())==value,name
    cases=[[0,0],[1,511],[11999,12000],[12000,12001],[12001,0],[40007,34003]]
    item=dict(engine=state['engine'],cli=sha(cli.read_bytes()),source=sha(Path(__file__).read_bytes()),ok=False,
        endpoint='loopback',inference=False,readback=[])
    try:
        with local_host(cli,profile,work,path.with_suffix('.write.log'))as(rpc,fx):
            h=rpc.start()
            assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
            tid=h['thread']['id']
            program=start+'const cases='+pack(cases)+',src='+pack(source)+''';
const out=[];
for(const size of cases) {
 const r=await call({title:"Сохранить два потока "+size,language:"python",code:src,inputs:{size},yield_after_ms:12000});
 const d=r.structuredContent;
 if(d.state!=="completed"||d.exit_code!==0)throw Error("job not complete");
 out.push([d.job_id,d.streams.stdout.sha256,d.streams.stderr.sha256]);
}
text(JSON.stringify(out));'''
            resp,events=rpc.turn(tid,[program],name='Проверить потоки на границе 12 000 байт')
            jobs=result(resp)
            assert len(jobs)==len(cases)
            for (n,m),(job,x,y) in zip(cases,jobs):assert [digest(n),digest(m)]==[x,y]
            item['jobs']=len(jobs)
        with local_host(cli,profile,work,path.with_suffix('.read.log'))as(rpc,fx):
            assert rpc.start(tid)['thread']['id']==tid
            for (n,m),(job,x,y) in zip(cases,jobs):
                program=start+'const id='+pack(job)+',sizes='+pack([n,m])+',code='+pack(verify)+''';
const frames=[[],[]];
for(const [i,stream] of ["stdout","stderr"].entries()){
 for(let offset=0;offset===0||offset<sizes[i];offset+=32768){
    const q=await call({title:"Дочитать "+stream+" со смещения "+offset,job_id:id,stream,offset,preview:false});
    const ref=q.content.find(x=>x.type==="resource_link"&&x.name===stream);
    if(!ref||!ref.uri.includes(";base64,"))throw Error("missing page");
    frames[i].push(ref.uri.split(";base64,")[1]);
 }
}
const answer=await call({title:"Проверить байты полученных страниц",language:"python",code,inputs:{frames},yield_after_ms:12000});
text(answer.structuredContent.stdout.text.trim());'''
                resp,events=rpc.turn(tid,[program],name='Сверить сохранённую задачу после перезапуска сервера')
                actual=result(resp)
                assert actual==[[n,x,max(1,(n+32767)//32768)],[m,y,max(1,(m+32767)//32768)]],actual
                ops=[e for e in events if e['type']=='mcpToolCall']
                assert len(ops)==sum(pair[-1]for pair in actual)+1
                assert all(e['server']=='native_js'and e['tool']=='js'for e in ops)
                item['readback'].append(actual)
        item['ok']=True
    finally:
        path.write_text(json.dumps(item,indent=2),'utf8')
        print(item['ok'],len(item['readback']),sum(pair[0]for row in item['readback']for pair in row))
if __name__=='__main__':instance(*(Path(s).resolve()for s in sys.argv[1:]))
