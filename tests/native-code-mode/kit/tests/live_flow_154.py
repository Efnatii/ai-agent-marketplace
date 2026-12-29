"""Exercise nine independent Code Mode chains against a staged marketplace installation.
Use a local fixture for turn delivery only. There is no remote inference or simulated MCP.
"""
from pathlib import Path
import hashlib, json, re, sys
sys.dont_write_bytecode=True
T=Path(__file__).resolve().parent
N=T.parent
sys.path[:0]=[str(T),str(N)]
from local_host import local_host,pack
from roundtrip import result
import install

def h(b):return hashlib.sha256(b).hexdigest()
def sha(f):return h(f.read_bytes())
def verify(paths):
    for file,d in paths:
        assert file.resolve()==file and sha(file)==d,file.name

def main():
    assert __debug__
    label=sys.argv[1]
    assert re.fullmatch('[a-zA-Z][a-zA-Z0-9]{0,23}',label)
    parent=N/'work/mp-ready154'
    home=parent/'codex'
    inventory=N/'inventory.json'
    token=json.loads((N/'evidence/marketplace-ready154.json').read_bytes())
    assert token['accepted'] and token['version']=='1.0.54' and token['inventory']==sha(inventory)
    assert home.resolve()==home and home.is_dir() and not (home/'auth.json').exists()
    cli=install.prepare.resolve_tools()/'codex.exe'
    plugin=home/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode'/token['version']
    prefix='plugins/native-code-mode/'
    files=[(plugin/k[len(prefix):],d) for k,d in json.loads(inventory.read_bytes()).items() if k.startswith(prefix)]
    assert len(files)==187
    verify([(cli,token['cli']),*files])
    engine,=(plugin/'native-releases').iterdir()
    js=T/'live_flow_154.js'
    src=js.read_text('utf8')
    cases=re.split(r"(?m)(?=^await test\(')",src)
    digests={part.split("'")[1]:h(part.split('\ntext(JSON.stringify(results))')[0].rstrip().encode()) for part in cases[1:]}
    select=sys.argv[2:] or list(digests)
    assert len(digests)==9 and set(select)<=digests.keys() and len(set(select))==len(select)
    root=N.parent/('chain54-'+label)
    root.mkdir(exist_ok=False)
    work=root/'Задания'
    work.mkdir()
    out=work/'cost.py'
    plan=dict(id=label,path=out.as_posix(),storage=work.as_posix(),tests=select,version=token['version'],digest=(engine/'flow.sha256').read_text('ascii').strip())
    preamble='// @exec: {"yield_time_ms": 60000}\nif(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});\n'
    program=preamble+'const plan='+pack(plan)+';\n'+src
    with local_host(cli,home,work,root/'stderr.log',['sandbox_mode="workspace-write"']) as (c,fixture):
        head=c.start()
        tid=head['thread']['id']
        assert head['approvalPolicy']=='never' and head['sandbox']['type']=='workspaceWrite'
        assert any(r['name']=='native_js' and 'js' in r['tools'] for r in c.catalog(tid))
        answers,items=c.turn(tid,[program],name='Сверить расчёт, безопасную правку и сборку данных по страницам',timeout=280)
        got=result(answers)
        calls=[]
        for item in items:
            assert item['type'] not in {'commandExecution','fileChange'}
            if item['type']!='mcpToolCall':continue
            a=item.get('arguments') or {}
            assert item['server']=='native_js' and item['tool']=='js'
            calls.append(dict(op=a.get('op') or ('stream' if a.get('stream') else 'wait' if a.get('job_id') else 'edit' if a.get('edit') else 'code'),
                              title=a.get('title'),keys=sorted(a),status=item.get('status'),language=a.get('language')))
        assert not fixture.failures and fixture.requests[0]['tool']=='exec'
        assert len([1 for r in fixture.requests if r.get('tool')=='exec'])==1
    verify(files)
    saved=sha(out) if out.is_file() else None
    expected=b'quantity = 17\nprice = 89\ntotal = quantity * price\nprint(total)'
    receipt=dict(version=plan['version'],inventory=sha(inventory),verified=len(files),hostSha=sha(cli),
        engine=engine.name,kit=plan['digest'],inference=False,sandbox=head['sandbox']['type'],label=label,
        jsSha=sha(js),driverSha=sha(Path(__file__)),preamble=h((preamble+cases[0]).encode()),
        tests={k:digests[k] for k in select},calls=calls,results=got,saved=saved,
        fileMatch=saved==h(expected),artifacts=sorted(q.name for q in work.iterdir() if q.is_file()))
    with (root/'receipt.json').open('x',encoding='utf-8') as fp:json.dump(receipt,fp,ensure_ascii=False,indent=2)
    print(len(calls),[r['op'] for r in calls],receipt['fileMatch'],pack(got)[:2400])
    assert set(got)==set(select) and all('error' not in r for r in got.values())
if __name__=='__main__':main()
