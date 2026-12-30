"""Use documented cells in a real stock App Server with a local response fixture.
No model, global profile, desktop or caller-supplied executable is used.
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
    assert __debug__ and tag in ('stable157','ready157','remote157','done157','field157')
    home=root/'work'/('mp-'+tag)/'codex'
    assert home.resolve()==home and home.is_dir() and not (home/'auth.json').exists()
    approval=read(root/'evidence'/('marketplace-'+tag+'.json'))
    assert approval['inventory']==sha((root/'inventory.json').read_bytes()) and approval['accepted']
    host=install.prepare.resolve_tools()/'codex.exe'
    assert approval['cli']==sha(host.read_bytes())
    plugin=home/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode/1.0.57'
    engine,=(plugin/'native-releases').iterdir()
    assert engine.resolve()==engine
    inventory=read(root/'inventory.json')
    for name,digest in inventory.items():
        if name.startswith('plugins/'):
            assert sha((plugin/Path(name).relative_to('plugins/native-code-mode')).read_bytes())==digest
    pin=(engine/'flow.sha256').read_text('ascii').strip()
    doc=(plugin/'skills/native-execution/references/edits.md').read_text('utf8')
    samples=re.findall(r'\x60{3}javascript\n(.*?)\n\x60{3}',doc,re.S)
    assert len(samples)==3
    work=dest/'cells'
    work.mkdir(parents=True,exist_ok=False)
    before=sha((home/'config.toml').read_bytes())
    head=r"""// @exec: {"yield_time_ms": 60000}
const key="mcp__native_js__js"
if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1})
const kit=await tools[key]({op:"kit",title:"Получить проверенный набор Native",output_format:"raw"})
const {version,sha256,script}=kit.structuredContent
if(kit.isError||version!=="1.0.57"||sha256!=="""+pack(pin)+r""")throw Error("wrong kit")
store("currentNativeKit",{version,sha256,script})
"""
    setup=r"""
const k=load("currentNativeKit")
if(k?.sha256!=="""+pack(pin)+r""")throw Error("kit not available")
const flow=eval(k.script)(tools,{catalog:()=>ALL_TOOLS})
"""
    line='// @exec: {"yield_time_ms": 60000}\n'
    bodies=[]
    for i,n in enumerate(('first','fixed','next')):
        tail='\nconst out='+n+'\n'+r"""
text(JSON.stringify({value:out.structuredContent.stdout.text.trim(),ref:flow.ref(out),version:out.structuredContent.source_revision.version}))
"""
        bodies.append((head if not i else line)+setup+samples[i]+tail)
    bodies.append(line+setup+r"""
let refused=false
try {
    await flow.edit(load("orderRef"),[{start:2,expected:"print(0)",text:"print(900)"}],{
        title:"Отказаться от правки чужой строки",inputs:{price:23}
    })
} catch(error){
    refused=String(error.message).includes("expected")||JSON.stringify(error.reply).includes("expected")
}
const stable=await flow.edit(load("orderRef"),"rerun",{title:"Сверить результат после отказа",inputs:{price:7}})
text(JSON.stringify({refused,ref:flow.ref(stable),value:stable.structuredContent.stdout.text.trim()}))
""")
    bodies.append(line+setup+r"""
let ref
try {
    await flow.native({title:"Проверить возврат версии после ошибки",language:"python",
        code:'print(21 // 0)',code_ref:"recover_me"})
} catch(error){ref=flow.ref(error)}
if(ref!=="recover_me")throw Error("missing ref")
const recovered=await flow.edit(ref,[{start:1,expected:"print(21 // 0)",text:"print(21 * 2)"}],{title:"Исправить деление на ноль"})
text(JSON.stringify({value:recovered.structuredContent.stdout.text.trim(),newVersion:flow.ref(recovered)!==ref}))
""")
    report=dict(version='1.0.57',inventory=approval['inventory'],engine=engine.name,host=approval['cli'],
                driver=sha(Path(__file__).read_bytes()),fixture=True,inference=False,
                docs=[sha(x.encode()) for x in samples],actions=[],cells=0,executed=[])
    trace=dest/'host.log'
    with local_host(host,home,work,trace,['sandbox_mode="workspace-write"'])as(c,fixture):
        start=c.start()
        assert start['sandbox']['type']=='workspaceWrite'
        tid=start['thread']['id']
        assert any(s['name']=='native_js' and 'js' in s['tools'] for s in c.catalog(tid))
        raw,items=c.turn(tid,bodies,name='Проверить расчёт, правку, повтор и отказ при изменении исходника',timeout=165)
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
    refs=[r.get('ref')for r in rows]
    assert [r.get('value') for r in rows]==['23','42','52','14','42'],rows
    assert refs[0]=='order_demo' and refs[1] and refs[1]!=refs[0] and refs[1]==refs[2]==refs[3]
    assert [r.get('version')for r in rows[:3]]==[1,2,2]
    assert rows[3].get('refused') and rows[4].get('newVersion')
    observed=[a['action']for a in report['actions'] if a['action']!='wait']
    assert observed==['kit','inline','apply','rerun','apply','rerun','inline','apply']
    assert sum('code'in a['keys']for a in report['actions'])==2
    assert all('code'not in a['keys'] for a in report['actions'] if a['action'] in ('rerun','apply'))
    report.update(executed=[r['value']for r in rows],staleRejected=True,sameRevision=True,recovered=True)
    assert sha((home/'config.toml').read_bytes())==before
    with (dest/'proof.json').open('x',encoding='utf8')as f:json.dump(report,f,indent=2)
    print('checked',report['executed'],report['cells'])
if __name__=='__main__':verify(sys.argv[1],Path(sys.argv[2]).absolute())
