from pathlib import Path
import sys,time,json
sys.dont_write_bytecode=True
from local_host import local_host,pack,sha
cli,profile,dest=map(Path,sys.argv[1:])
dest.mkdir(parents=True,exist_ok=False)
work=profile.parent/'Задания'
with local_host(cli,profile,work,dest/'stderr.log') as (rpc,fixture):
    thread=rpc.start()
    tid=thread['thread']['id']
    print(tid,thread['sandbox']['type'],thread['approvalPolicy'])
    rows=rpc.catalog(tid)
    print([(r['name'],len(r['tools'])) for r in rows])
    tools=next(r['tools'] for r in rows if r['name']=='native_js')
    print(list(tools))
    (dest/'tools.json').write_text(pack(tools),'utf-8')
    source="""const rows=[
{code:'nodeRepl.write(6*7)',title:'Сосчитать элементы в Node.js'},
{language:'python',code:'print(7 * 6)',title:'Проверить сумму в Python'},
{language:'powershell',code:'Write-Output (14 * 3)',title:'Проверить сумму в PowerShell'},
{language:'bun',source_type:'typescript',code:'const count: number = 21; console.log(2 * count)',title:'Сверить итог в Bun'}];
if (typeof tools.tool_search==='function') await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
if (typeof tools.mcp__native_js__js!=='function') {text(ALL_TOOLS.filter(t=>t.name.includes('native')).map(t=>t.name));exit()}
const out=await Promise.allSettled(rows.map(x=>tools.mcp__native_js__js(x)));
text(out.map(r=>r.status==='rejected'?String(r.reason):r.value.content?.filter(b=>b.type==='text').map(b=>b.text).join(' ').slice(-300)));"""
    replies,ops=rpc.turn(tid,[source])
    print('Local requests',len(fixture.requests),[(it['type'],it.get('tool'),it.get('status')) for it in ops])
    (dest/'pilot.json').write_text(pack(dict(requests=fixture.requests,outputs=replies,ops=ops)),'utf-8')
    print(pack(replies)[:960])
