"""Real library choice and headless Chromium. No external page or production profile."""
import sys, json, re, os
from pathlib import Path
from application_157 import sha, read, root, install, local_host, pack, result
def verify(tag,dest):
    assert __debug__ and tag in {'ready157','stable157','done157','remote157','field157'}
    home=root/'work'/('mp-'+tag)/'codex'
    plugin=home/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode/1.0.57'
    engine,=(plugin/'native-releases').iterdir()
    approval=read(root/'evidence'/('marketplace-'+tag+'.json'))
    assert approval['inventory']==sha((root/'inventory.json').read_bytes()) and approval['accepted']
    assert home.resolve()==home and not (home/'auth.json').exists()
    host=install.prepare.resolve_tools()/'codex.exe'
    assert approval['cli']==sha(host.read_bytes())
    pin=(engine/'flow.sha256').read_text('ascii').strip()
    assert sha((engine/'native-flow.mjs').read_bytes())==read(root/'inventory.json')['plugins/native-code-mode/native-releases/'+engine.name+'/native-flow.mjs']
    dest.mkdir(exist_ok=False,parents=True)
    work=dest/'empty'
    work.mkdir()
    before=sha((home/'config.toml').read_bytes())
    edge=Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe'
    assert edge.resolve()==edge and edge.is_file()
    source=r"""
import {chromium} from 'playwright'
import {existsSync} from 'node:fs'
const bundled=existsSync(chromium.executablePath())
const browser=await chromium.launch({headless:true,...(bundled?{}:{executablePath:process.argv[1]})})
try {
    const page=await browser.newPage()
    await page.setContent('<style>main{width:320px;height:80px}@media(max-width:500px){main{width:220px;height:120px}}</style><main></main><script>document.querySelector("main").textContent=6*7<'+'/script>')
    const sizes=[]
    for(const width of [360,1280]){
        await page.setViewportSize({width,height:720})
        sizes.push(await page.locator('main').evaluate(el=>[el.offsetWidth,el.offsetHeight,el.textContent]))
    }
    console.log(JSON.stringify({bundled,version:browser.version(),sizes}))
} finally {
    await browser.close()
}
"""
    label='Проверить вёрстку локального HTML в браузере на ширинах 360 и 1280'
    opt=dict(query=label,engine=engine.name,source=source,args=[str(edge)],pin=pin)
    body=r"""// @exec: {"yield_time_ms": 60000}
const opts="""+pack(opt)+r"""
if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1})
const kit=await tools.mcp__native_js__js({op:"kit",title:"Сверить библиотеку исполнения",output_format:"raw"})
const v=kit.structuredContent
if(kit.isError||v.version!=="1.0.57"||v.sha256!==opts.pin)throw Error("unexpected kit")
const flow=eval(v.script)(tools,{catalog:()=>ALL_TOOLS})
const picked=await flow.choose(opts.query,{project:true})
if(picked.key!=="node/playwright"||picked.launch?.mode!=="isolated"||!picked.launch?.project)throw Error(JSON.stringify([picked.kind,picked.key,picked.mode,picked.language,Object.keys(picked.launch??{})]))
const {reply}=await flow.auto(picked,{
    "node/playwright":{title:"Измерить элемент после выполнения JavaScript",version:picked.version,code:opts.source,args:opts.args,timeout_ms:60000}
})
const value=JSON.parse(reply.structuredContent.stdout.text.trim())
text(JSON.stringify({key:picked.key,lib:picked.version,mode:picked.mode,launch:picked.launch.mode,exit:reply.structuredContent.exit_code,...value}))
"""
    with local_host(host,home,work,dest/'host.log',['sandbox_mode="danger-full-access"'])as(c,fixture):
        start=c.start()
        assert start['sandbox']['type']=='dangerFullAccess'
        tid=start['thread']['id']
        assert any(s['name']=='native_js'and 'js'in s['tools']for s in c.catalog(tid))
        raw,items=c.turn(tid,[body],name=label,timeout=135)
        calls=[]
        for i in items:
            assert i['type'] not in ('fileChange','commandExecution')
            if i['type']!='mcpToolCall':continue
            assert i['server']=='native_js' and i['tool']=='js'
            a=i['arguments']
            calls.append(dict(keys=sorted(a),action=a.get('op')or('wait' if a.get('job_id')else a.get('language')),ms=i.get('durationMs'),status=i.get('status')))
        print([(a['action'],a['status'])for a in calls])
        assert not fixture.failures
        rr=result(raw)
    assert rr['key']=='node/playwright' and rr['mode']==rr['launch']=='isolated'
    assert rr['sizes']==[[220,120,'42'],[320,80,'42']] and rr['exit']==0 and rr['lib'],rr
    assert [a['action']for a in calls if a['action']!='wait']==['kit','help','node']
    assert all(c['status']=='completed'for c in calls)
    assert 'project'in calls[2]['keys'] and 'mode'in calls[2]['keys']
    assert sha((home/'config.toml').read_bytes())==before
    proof=dict(version='1.0.57',engine=engine.name,inventory=approval['inventory'],driver=sha(Path(__file__).read_bytes()),fixture=True,inference=False,host=approval['cli'],calls=calls,result=rr)
    with (dest/'proof.json').open('x',encoding='utf8')as f:json.dump(proof,f,indent=2)
    print(rr)
if __name__=='__main__':verify(sys.argv[1],Path(sys.argv[2]).absolute())
