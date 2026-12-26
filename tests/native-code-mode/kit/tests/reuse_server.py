"""Use genuine Code Mode on an isolated, installed Native. The responder is local and scripted."""
from pathlib import Path
import json,sys,time,uuid,hashlib
sys.dont_write_bytecode=True
from local_host import pack,sha,MODEL,local_host
from roundtrip import result, cell

def routine(rpc,tid,suffix,rows,psfile=None):
    props=next(q for q in rpc.catalog(tid)if q['name']=='native_js')['tools']['js']['inputSchema']['properties']
    assert {'inputs','load_versions','edit'}<=props.keys()
    assert {'query','limit'}<=props['edit']['properties'].keys()
    ref='цена-'+suffix
    def call(title,js):
        source='''// @exec: {"yield_time_ms": 60000}
if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
const run=async (title,args)=>{const r=await tools.mcp__native_js__js({title,output_format:"raw",...args});
if(r.isError)throw Error(r.content.map(v=>v.text).join(" ").slice(0,160));return r.structuredContent}
const ref='''+pack(ref)+';\n'+js
        resp,items=rpc.turn(tid,[source],name=title)
        vals=result(resp)
        ops=[i for i in items if i['type']=='mcpToolCall']
        assert ops and all(i['server']=='native_js' and i['tool']=='js' for i in ops) and not any(i['type']=='commandExecution'for i in items)
        rows.append(dict(name=title,ops=len(ops),receipt=vals,cell=sha(source.encode()),ids=[i['id']for i in ops]))
        return vals
    x=call('Передать сведения из Node.js в расчёт Python',r"""
const saved=await run("Подготовить позиции",{code:"nativeSend(nativeValues.qty)", inputs:{qty:[10,20,30]},save_as:ref})
const v=saved.transfer.saved.version
const r=await run("Умножить цену на количество",{code_ref:ref,language:"python",load_versions:{[ref]:v},inputs:{ставка:3},code:"print(sum(next(value for name,value in native_values.items() if name.startswith('цена-'))) * native_values['ставка'])"})
text(JSON.stringify({version:v,price:r.stdout.text.trim(),rev:r.source_revision.version}))""")
    assert x['price']=='180' and x['version']>=1 and x['rev']==1,x
    y=call('Найти формулу и выполнить две независимые ветки',r"""
const found=await run("Найти по имени и параметру",{edit:{action:"history",query:ref+" ставка",limit:1}})
const it=found.items[0]
if(it.ref!==ref||it.input_keys[0]!=="ставка"||it.version_keys[0]!==ref)throw Error("binding names")
const list=await run("Сверить версию количества",{values:"list"})
const v=list.values.find(x=>x.name===ref).version
const values=await Promise.allSettled([4,5].map(async n=>{
 const r=await run("Вариант со ставкой "+n,{edit:{ref:it.ref,action:"rerun"},load_versions:{[ref]:v},inputs:{ставка:n},session_id:"calc"+n})
 return [r.source_revision.version,r.stdout.text.trim()]
}))
text(JSON.stringify(values.map(r=>r.status==="fulfilled"?r.value:String(r.reason))))""")
    assert y==[[1,'240'],[1,'300']],y
    z=call('Проверить отказ при смене исходных данных',r"""
const old=(await run("Уточнить номер версии",{values:"list"})).values.find(x=>x.name===ref).version
const fresh=await run("Сохранить новую партию",{language:"python",code:"native_send([8,13,21])",save_as:ref,if_version:old})
const q={edit:{action:"rerun",ref},load_versions:{[ref]:old},inputs:{ставка:2}}
const rejected=await tools.mcp__native_js__js({...q,output_format:"raw",title:"Отклонить старую партию"})
const updated=await run("Пересчитать по актуальной партии",{...q,load_versions:{[ref]:fresh.transfer.saved.version}})
text(JSON.stringify({denied:rejected.isError===true,launched:!!rejected.structuredContent?.job_id,latest:updated.stdout.text.trim()}))""")
    assert z==dict(denied=True,launched=False,latest='84'),z
    if psfile:
        q=[dict(title='Запустить файл с явным параметром',language='powershell',script_path=str(psfile),inputs={'n':71},
                output_format='raw',yield_after_ms=12000)]
        ans,events=rpc.turn(tid,[cell(q)],name='Прочитать параметр в файле PowerShell')
        data=result(ans)
        ops=[i for i in events if i['type']=='mcpToolCall']
        assert len(ops)==1 and ops[0]['server']=='native_js' and ops[0]['tool']=='js'
        assert data[0].get('value')=='72' and data[0].get('exit')==0,data
        rows.append(dict(name='PowerShell file',ops=1,value='72',script=sha(psfile.read_bytes())))
    return ref

def instance(cli,profile,work,out):
    assert __debug__ and not (profile/'auth.json').exists() and not out.exists()
    state=json.loads((profile/'code-mode/native-plugin/current.json').read_bytes())
    resultset={'ok':False,'engine':state['engine'],'installed':state['version'],'inference':False,'cli':sha(cli.read_bytes()),
               'script':sha(Path(__file__).read_bytes()),'runs':[],'profile':'readOnly'}
    try:
        with local_host(cli,profile,work,out.with_suffix('.log'))as(rpc,fixture):
            h=rpc.start()
            assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
            tid=h['thread']['id']
            ref=routine(rpc,tid,uuid.uuid4().hex[:9],resultset['runs'])
            h2=rpc.start()
            child=h2['thread']['id']
            assert child!=tid
            def search(client,chan):
                src='''// @exec: {"yield_time_ms": 60000}
if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
const r=await tools.mcp__native_js__js({title:"Найти версию в этом чате",output_format:"raw",edit:{action:"history",query:'''+pack(ref)+''',limit:1}})
text(JSON.stringify({n:r.structuredContent.items.length}))'''
                ans,ev=client.turn(chan,[src],name='Проверить видимость ссылки')
                assert sum(t['type']=='mcpToolCall' for t in ev)==1
                return result(ans)['n']
            resultset['foreignMatches']=search(rpc,child)
            assert resultset['foreignMatches']==0
            assert rpc.start(tid)['thread']['id']==tid
            resultset['resumedMatches']=search(rpc,tid)
            assert resultset['resumedMatches']==1
            resultset['modelIdentifiers']=list(sorted(set(v['model']for v in fixture.requests)))
            assert resultset['modelIdentifiers']==[MODEL] and MODEL=='openrouter/openrouter-free'
        with local_host(cli,profile,work,out.with_suffix('.second.log'))as(rpc,fixture):
            assert rpc.start(tid)['thread']['id']==tid
            resultset['reopenedMatches']=search(rpc,tid)
            assert resultset['reopenedMatches']==1
        resultset['ok']=True
    finally:
        out.write_text(json.dumps(resultset,ensure_ascii=False,indent=2),'utf-8')
        print('ok',resultset['ok'],'steps',len(resultset['runs']))
if __name__=='__main__':instance(*(Path(a).resolve() for a in sys.argv[1:]))
