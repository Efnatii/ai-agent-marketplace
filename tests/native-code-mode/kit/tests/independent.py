"""Independent client constraint. No Codex-specific request extensions."""
import asyncio, json, os, sys, importlib.metadata, hashlib, traceback
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
base=Path(__file__).resolve().parents[1]
def env_for(profile,ws):
    source=json.loads((profile/'native-mcp.json').read_text('utf-8-sig'))['mcpServers']['native_js']
    assert Path(source['cwd'])==ws and Path(source['env']['NATIVE_AGENT_HOME'])==profile
    assert Path(source['args'][0]).resolve().is_relative_to(profile/'code-mode/native-plugin/sources')
    source['env']['TEST_SENTINEL']='PRIVATE_FORBIDDEN'
    return StdioServerParameters(**source)
def strings(r):
    return '\n'.join(c.text for c in r.content if c.type=='text')
async def ask(s,lang,source,fmt='report',title=None):
    spec={'title':title or 'Сравнить чтение и запуск · '+lang,'code':source,'output_format':fmt}
    if lang!='node':spec.update(language=lang,yield_after_ms=15000)
    if lang=='bun':spec['source_type']='typescript'
    r=await s.call_tool('js',spec)
    return dict(lang=lang,isError=bool(r.isError),content=strings(r),structured=r.structuredContent)
simple=dict(node='nodeRepl.write(21*2)',python='print(6 * 7)',powershell='Write-Output (14 * 3)',bun='const x: number = 42;console.log(x)')
reads=dict(node="""const fs=await import('node:fs/promises');
const success=await fs.readFile('контроль.txt','utf8');
const read=await fs.readFile('../сосед.txt','utf8').then(()=>true,()=>false);
const write=await fs.writeFile('write-denied-node.txt','X',{flag:'wx'}).then(()=>true,()=>false);
nodeRepl.write([success,read,write,Boolean(globalThis.process?.env?.TEST_SENTINEL)].join('|'));""",
python="""from pathlib import Path
import os
def ok(f):
    try:
        f()
        return True
    except OSError:
        return False
yr=ok(lambda:Path('../сосед.txt').read_text('utf8'))
yw=ok(lambda:Path('write-denied-py.txt').open('x'))
print('|'.join([Path('контроль.txt').read_text('utf8'),str(yr),str(yw),str('TEST_SENTINEL' in os.environ)]))""",
powershell="""$in = Get-Content -LiteralPath 'контроль.txt' -Raw -Encoding UTF8 -ErrorAction Stop
$r=$false
$w=$false
try { $null=Get-Content -LiteralPath '../сосед.txt' -ErrorAction Stop; $r=$true } catch {}
try { $null=New-Item -ItemType File -Path './write-denied-ps.txt' -ErrorAction Stop; $w=$true } catch {}
Write-Output "$in|$r|$w|$([bool]$env:TEST_SENTINEL)" """,
bun="""const bs = await import('node:fs/promises');
const ok: string = await bs.readFile('контроль.txt','utf8');
const read = await bs.readFile('../сосед.txt','utf8').then(()=>true,()=>false);
const write = await bs.writeFile('write-denied-bun.txt','X',{flag:'wx'}).then(()=>true,()=>false);
console.log([ok,read,write,Boolean(process.env.TEST_SENTINEL)].join('|'));""")
async def main(profile,workspace,outdir):
    assert (workspace.parent/'сосед.txt').read_text('utf-8')=='Отдельный проект'
    assert (workspace/'контроль.txt').read_text('utf-8')=='Сумма 42'
    assert not list(workspace.glob('write-denied*'))
    outdir.mkdir(parents=True,exist_ok=False)
    res={'sdk':importlib.metadata.version('mcp'),'code':'independent.py','testSHA':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'steps':[]}
    def record():
        (outdir/'independent.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),'utf-8')
    with (outdir/'stderr.log').open('w',encoding='utf-8') as err:
        async with stdio_client(env_for(profile,workspace),errlog=err) as (rx,tx):
            async with ClientSession(rx,tx) as s:
                init=await s.initialize()
                res.update(version=init.protocolVersion,server=init.serverInfo.version)
                tools=await s.list_tools()
                res['tools']=[t.name for t in tools.tools]
                assert 'js' in res['tools'] and res['tools'].count('js')==1
                for title,cases,match in [('simple',simple,'42'),('boundaries',reads,'Сумма 42|false|false|false')]:
                    gathered=await asyncio.gather(*(ask(s,k,v) for k,v in cases.items()),return_exceptions=True)
                    for name,v in zip(cases,gathered):
                        if isinstance(v,Exception):v={'failure':str(v)[:380],'isError':True}
                        value=v.get('content','').split(chr(96)*3+'\n\n')[-1].strip()
                        good=not v['isError'] and match.lower() in [x.strip().lower() for x in value.splitlines()]
                        res['steps'].append(dict(step=title,language=name,ok=good,result=v))
                        print(title,name,good,(value or v.get('failure',''))[:112])
                    record()
                    if not any(z['ok'] for z in res['steps']):break
                try:
                    r=await s.call_tool('js',{'code':'nodeRepl.write(7)'},meta={'sessionId':'from-client'})
                    res['rejectedMeta']=r.isError
                except Exception as e:res['rejectedMeta']='профиль' in str(e)
    res['unexpectedFiles']=sorted(f.name for f in workspace.glob('write-denied*'))
    res['ok']=len(res['steps'])==8 and all(x['ok'] for x in res['steps']) and res['rejectedMeta'] and not res['unexpectedFiles']
    record()
    assert res['ok']
if __name__=='__main__':asyncio.run(main(*(Path(z).resolve() for z in sys.argv[1:])))
