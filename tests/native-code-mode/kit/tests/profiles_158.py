"""Run under the stock server with the same release in each profile. All input is local."""
from application_157 import Path,root,sha,read,install,local_host,pack,result
import os,json,sys,re
body="""// @exec: {"yield_time_ms": 60000}
if(typeof tools.tool_search==='function')await tools.tool_search({query:'native_js js language python powershell bun code script_path',limit:1})
const api=await tools.mcp__native_js__js({op:'kit',title:'Сверить версию подбора среды',output_format:'raw'})
const data=api.structuredContent
if(api.isError||data.version!=='1.0.58'||data.sha256!==settings.pin)throw Error('unexpected kit')
const flow=eval(data.script)(tools,{catalog:()=>ALL_TOOLS})
const pick=await flow.choose(settings.query,{project:true})
if(pick.key!=='node/playwright'||pick.launch?.mode!=='isolated'||!pick.launch?.project)throw Error(JSON.stringify([pick.key,pick.mode,pick.language]))
const {reply}=await flow.auto(pick,{
   'node/playwright':{title:'Измерить размеры после отрисовки',version:pick.version,code:settings.program,args:[settings.browser,settings.temp],timeout_ms:60000}
})
const resolved=JSON.parse(reply.structuredContent.stdout.text.trim())
text(JSON.stringify({key:pick.key,lib:pick.version,mode:pick.launch.mode,exit:reply.structuredContent.exit_code,...resolved}))
"""
program="""
import {chromium} from 'playwright'
import {existsSync} from 'node:fs'
process.env.TEMP=process.env.TMP=process.argv[2]
if(!existsSync(process.argv[1]))throw Error('missing browser')
const browser=await chromium.launch({headless:true,executablePath:process.argv[1]})
try {
    const ctx=await browser.newContext({offline:true,serviceWorkers:'block'})
    const page=await ctx.newPage()
    await page.setContent('<style>main{width:320px;height:80px}@media(max-width:500px){main{width:220px;height:120px}}</style><main></main><script>document.querySelector("main").textContent=6*7<'+'/script>')
    const sizes=[]
    for(const width of [360,1280]){
        await page.setViewportSize({width,height:720})
        sizes.push(await page.locator('main').evaluate(el=>[el.offsetWidth,el.offsetHeight,el.textContent]))
    }
    console.log(JSON.stringify({version:browser.version(),sizes}))
} finally {
    await browser.close()
}
"""
def verify(tag,dest,scope,engineName='edge'):
    assert __debug__ and re.fullmatch(r'(?:stable|ready|field|remote|accept)158',tag)
    profiles={'workspace-write':'workspaceWrite','danger-full-access':'dangerFullAccess'}
    assert scope in profiles
    home=root/'work'/('mp-'+tag)/'codex'
    assert home.resolve()==home and home.is_dir() and not(home/'auth.json').exists()
    evidence=read(root/'evidence'/('marketplace-'+tag+'.json'))
    assert evidence['accepted'] and evidence['inventory']==sha((root/'inventory.json').read_bytes())
    cli=install.prepare.resolve_tools()/'codex.exe'
    assert evidence['cli']==sha(cli.read_bytes())
    engine,=(home/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode/1.0.58/native-releases').iterdir()
    assert engine.resolve()==engine
    pin=(engine/'flow.sha256').read_text('ascii').strip()
    inventory=read(root/'inventory.json')
    for name in ['flow.sha256','native-flow.mjs']:
        assert sha((engine/name).read_bytes())==inventory['plugins/native-code-mode/native-releases/'+engine.name+'/'+name]
    dest.mkdir(parents=True,exist_ok=False)
    work=dest/'empty'
    work.mkdir()
    cfg=home/'config.toml'
    before=sha(cfg.read_bytes())
    edge=Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe'
    assert engineName in ('edge','chrome')
    if engineName=='chrome':
        edge=Path(os.environ['LOCALAPPDATA'])/'ms-playwright/chromium-1259/chrome-win64/chrome.exe'
        assert sha(edge.read_bytes())=='3afe8d8c797bff8a5de8135086d3380504c6846c64ed61664289d4b0f1e373d1'
    assert edge.is_file() and edge.resolve()==edge
    query='Измерить размеры main в пикселях после отрисовки локальной страницы'
    temp=work/'temp'
    temp.mkdir()
    settings=dict(query=query,pin=pin,program=program,browser=str(edge),temp=str(temp))
    header,source=body.split('\n',1)
    cell=header+'\nconst settings='+pack(settings)+'\n'+source
    calls=[]
    with local_host(cli,home,work,dest/'host.log',['sandbox_mode='+pack(scope)])as(server,fixture):
        start=server.start()
        assert start['sandbox']['type']==profiles[scope] and start['approvalPolicy']=='never'
        tid=start['thread']['id']
        assert any(s['name']=='native_js'and 'js'in s['tools']for s in server.catalog(tid))
        raw,items=server.turn(tid,[cell],name=query,timeout=132)
        for item in items:
            assert item['type']not in ('commandExecution','fileChange','webSearch','collabAgentToolCall')
            if item['type']!='mcpToolCall':continue
            assert item['server']=='native_js'and item['tool']=='js'
            arg=item['arguments']
            row=dict(action=arg.get('op')or('wait'if arg.get('job_id')else arg.get('language')),keys=sorted(arg),status=item['status'])
            calls.append(row)
            print(scope,row['action'],row['status'],flush=True)
            if row['status']!='completed':
                print(str(item.get('error')or(item.get('result')or{}).get('content',''))[:380])
        assert not fixture.failures
        try:data=result(raw)
        except Exception:
            trace=str(raw)
            details=[trace[m.start():m.start()+240]for m in re.finditer('(?i)(?:ERROR:third_party|exitCode[=: ]|ACCESS_DENIED|permission denied|failed to)',trace)]
            print(details[-10:] if details else trace[-580:]);raise
    assert data['key']=='node/playwright' and data['mode']=='isolated' and data['lib']
    assert data['sizes']==[[220,120,'42'],[320,80,'42']]and data['exit']==0
    assert [c['action']for c in calls if c['action']!='wait']==['kit','help','node']
    assert all(c['status']=='completed'for c in calls)
    assert 'project'in calls[2]['keys'] and 'mode'in calls[2]['keys']
    assert sha(cfg.read_bytes())==before and list(work.iterdir())==[temp]
    assert not list(temp.glob('playwright*profile*'))
    receipt=dict(inventory=evidence['inventory'],engine=engine.name,cli=evidence['cli'],version='1.0.58',
        driver=sha(Path(__file__).read_bytes()),scope=profiles[scope],query=query,inference=False,fixture=True,results=data,calls=calls,
        executable=edge.name,browserSha=sha(edge.read_bytes()))
    with (dest/'proof.json').open('x',encoding='utf8')as fp:json.dump(receipt,fp,ensure_ascii=False,indent=2)
    print(data)
if __name__=='__main__':verify(sys.argv[1],Path(sys.argv[2]).absolute(),*sys.argv[3:])
