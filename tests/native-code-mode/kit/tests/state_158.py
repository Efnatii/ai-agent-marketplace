"""Cross-check state and value boundaries with the installed Native MCP.
Only the local App Server fixture supplies the test cells. No live model.
"""
from pathlib import Path
import sys,json,hashlib,re
sys.dont_write_bytecode=True
T=Path(__file__).resolve().parent
root=T.parent
from local_host import local_host,pack
from installed_server import install
from roundtrip import result
def sha(data):
    return hashlib.sha256(data).hexdigest()
def read(p):return json.loads(p.read_bytes())
def verify(tag,dest):
    assert __debug__ and tag in ('accept158','remote158','field158')
    home=root/'work'/('mp-'+tag)/'codex'
    assert home.resolve()==home and home.is_dir() and not (home/'auth.json').exists()
    approval=read(root/'evidence'/('marketplace-'+tag+'.json'))
    assert approval['inventory']==sha((root/'inventory.json').read_bytes()) and approval['accepted']
    host=install.prepare.resolve_tools()/'codex.exe'
    assert approval['cli']==sha(host.read_bytes())
    plugin=home/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode/1.0.58'
    engine,=(plugin/'native-releases').iterdir()
    assert engine.resolve()==engine
    inventory=read(root/'inventory.json')
    for name,digest in inventory.items():
        if name.startswith('plugins/'):
            assert sha((plugin/Path(name).relative_to('plugins/native-code-mode')).read_bytes())==digest
    pin=(engine/'flow.sha256').read_text('ascii').strip()
    assert tag in ('accept158','remote158','field158')
    work=dest/'cells'
    work.mkdir(parents=True,exist_ok=False)
    before=sha((home/'config.toml').read_bytes())
    head=r"""// @exec: {"yield_time_ms": 60000}
const key="mcp__native_js__js"
if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1})
const kit=await tools[key]({op:"kit",title:"Получить проверенный набор Native",output_format:"raw"})
const {version,sha256,script}=kit.structuredContent
if(kit.isError||version!=="1.0.58"||sha256!=="""+pack(pin)+r""")throw Error("wrong kit")
store("currentNativeKit",{version,sha256,script})
"""
    setup=r"""
const k=load("currentNativeKit")
if(k?.sha256!=="""+pack(pin)+r""")throw Error("kit not available")
const flow=eval(k.script)(tools,{catalog:()=>ALL_TOOLS})
"""
    line='// @exec: {"yield_time_ms": 60000}\n'
    cases=[r"""
const one=await flow.native({language:'python',title:'Сохранить первое вычисление',code_ref:'item_amount',code:'print(91)'})
let refused=false
try{
    await flow.native({language:'python',title:'Проверить конфликт занятой ссылки',code_ref:'item_amount',code:'print(95)'})
}catch(e){refused=true}
const again=await flow.edit(flow.ref(one),'rerun',{title:'Проверить ссылку после конфликта'})
text(JSON.stringify({id:9,refused,value:again.structuredContent.stdout.text.trim()}))
""",r"""
const task=async (title,code,opts={})=>(await flow.native({title,code,language:'python',...opts})).structuredContent.stdout?.text?.trim()
await task('Сохранить измерение для следующего вызова','sample_amount_158 = 39')
let failed=false
try{await task('Проверить ошибку данных','int("missing")')}catch(e){failed=true}
const persisted=await task('Проверить сохранённое значение','print(sample_amount_158 + 3)')
const fresh=await task('Сравнить с отдельным процессом','print("sample_amount_158" in globals())',{mode:'isolated'})
text(JSON.stringify({id:13,failed,persisted,fresh}))
""",r"""
const emit=async (code,title,save_as)=>{
    try{
        const r=await flow.native({language:'python',code,title,save_as})
        return {saved:!!r.structuredContent.transfer?.saved,printed:r.structuredContent.stdout?.text?.trim()}
    }catch(e){return {saved:false,refused:true}}
}
const printOnly=await emit('print(81)','Напечатать значение без передачи','unpublished_example')
const sent=await emit('print(81)\nnative_send({"n":81, "zero":0, "available":False})','Отправить значение в канал обмена','example_value')
let modeDenied=false
try{
    await flow.native({title:'Проверить сигнал о несовместимом режиме',mode:'isolated',language:'node',
        code:'console.log(1)',load_values:['example_value']})
}catch(e){modeDenied=/session/.test(e.message)}
const row=await flow.native({language:'node',title:'Прочитать отправленное значение в Node',mode:'session',
    code:'nodeRepl.write(JSON.stringify(nativeValues.example_value))',load_values:['example_value']})
text(JSON.stringify({id:33,modeDenied,printOnly,sent,received:JSON.parse(row.content.filter(b=>b.type==='text').map(b=>b.text).join("\n"))}))
""",r"""
const read=async language=>{
    const r=await flow.native({title:'Сверить порядок аргументов '+language,language,mode:'isolated',
        args:['first.csv','second.csv'],code:'console.log(JSON.stringify(process.argv.slice(1)))'})
    return JSON.parse(r.structuredContent.stdout.text)
}
const node=await read('node')
const bun=await read('bun')
text(JSON.stringify({id:49,node,bun}))
"""]
    bodies=[(line if i else head)+setup+b for i,b in enumerate(cases)]
    report=dict(version='1.0.58',inventory=approval['inventory'],engine=engine.name,host=approval['cli'],
                driver=sha(Path(__file__).read_bytes()),fixture=True,inference=False,
                programs=[sha(x.encode()) for x in cases],actions=[],cells=0,executed=[])
    trace=dest/'host.log'
    with local_host(host,home,work,trace,['sandbox_mode="workspace-write"'])as(c,fixture):
        start=c.start()
        assert start['sandbox']['type']=='workspaceWrite'
        tid=start['thread']['id']
        assert any(s['name']=='native_js' and 'js' in s['tools'] for s in c.catalog(tid))
        raw,items=c.turn(tid,bodies,name='Сверить сохранение версии, ядра, значения и аргументов',timeout=165)
        for item in items:
            assert item['type'] not in ('fileChange','commandExecution')
            if item['type']!='mcpToolCall':continue
            a=item['arguments']
            assert item['server']=='native_js' and item['tool']=='js'
            assert 'script_path'not in a and a['title'].strip()
            action=a.get('op')or('wait' if 'job_id'in a else a.get('edit',{}).get('action','apply') if 'edit'in a else 'inline')
            report['actions'].append(dict(action=action,status=item.get('status'),keys=sorted(a),
                                          request=sha(pack(a).encode()),ms=item.get('durationMs')))
        assert not fixture.failures
        report['cells']=sum(q.get('tool')=='exec'for q in fixture.requests)
        assert report['cells']==len(bodies)==len(raw),(len(raw),report['cells'])
        rows=[result([v]) for v in raw]
    print('routes',[(x['action'],x['status'])for x in report['actions']],flush=True)
    assert rows[0]==dict(id=9,refused=True,value='91'),rows[0]
    assert rows[1]==dict(id=13,failed=True,persisted='42',fresh='False'),rows[1]
    assert rows[2]['modeDenied'] and rows[2]['id']==33 and rows[2]['printOnly']['saved'] is False,rows[2]
    assert rows[2]['sent']==dict(saved=True,printed='81'),rows[2]
    assert rows[2]['received']==dict(n=81,zero=0,available=False),rows[2]
    assert rows[3]==dict(id=49,node=['first.csv','second.csv'],bun=['first.csv','second.csv']),rows[3]
    report.update(executed=rows)
    assert sha((home/'config.toml').read_bytes())==before
    with (dest/'proof.json').open('x',encoding='utf8')as f:json.dump(report,f,indent=2)
    print('checked',report['executed'],report['cells'])
if __name__=='__main__':verify(sys.argv[1],Path(sys.argv[2]).absolute())
