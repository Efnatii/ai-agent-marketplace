"""Run ONE fixed Code Mode cell against a test marketplace installation, with no model request."""
from pathlib import Path
import sys, json, os, hashlib, re
sys.dont_write_bytecode=True
assert __debug__
C=Path(__file__).resolve().parents[1]
T=C/'tests'
L=C/'plugins/native-code-mode'
F=C/'evidence'
H=Path.home()/'.codex'
current=H/'code-mode/native-plugin/current.json'
E,=(L/'native-releases').iterdir()
def rd(p):return p.read_text('utf-8-sig')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def j(p):return json.loads(p.read_bytes())
def save(p,obj):
    assert p.resolve()==p and p.parent==root
    with p.open('x',encoding='utf8')as f:json.dump(obj,f,indent=2,ensure_ascii=False)
target=j(L/'plugin.json')['version']
pin=sha(C/'inventory.json')
tag,group,output,*gallery=sys.argv[1:]
assert re.fullmatch('(?:accept|remote)156',tag)
bodies=j(T/'flows_156.json')
assert group in bodies and len(gallery)==2 and all(Path(f).is_file() for f in gallery)
sys.path[:0]=[str(T),str(C)]
from local_host import local_host, pack
from roundtrip import result
import install
home=C/'work'/('mp-'+tag)/'codex'
manifest=j(F/('marketplace-'+tag+'.json'))
cli=install.prepare.resolve_tools()/'codex.exe'
assert home.resolve()==home and home.is_dir() and not (home/'auth.json').exists()
assert manifest['accepted'] and manifest['inventory']==pin and sha(cli)==manifest['cli']
engine=home/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode'/target/'native-releases'/E.name
assert engine.is_dir() and engine.resolve()==engine
digest=rd(engine/'flow.sha256').strip()
for name in ('native-flow.mjs','flow.sha256','native-workbench.mjs','native_lab/__init__.py'):
    assert sha(engine/name)==sha(E/name)
root = Path(output).absolute()
root.mkdir(exist_ok=True)
assert root.resolve()==root
work = root / group
work.mkdir(exist_ok=True)
assert work.resolve()==work and work.is_relative_to(root)
seq = len(list(root.glob(group+'-*.log')))
trace = root / (group+'-'+str(seq))
assert not trace.with_suffix('.json').exists()
cfg = [home/'config.toml',H/'config.toml',current,H/'packages/native/runtimes.json']
baseline = [sha(f) for f in cfg]
syslib=H/'packages/native/python'
roots = [Path(u) for u in sys.path if u and (Path(u)==syslib/'Lib/site-packages' or Path(u).parent==syslib/'NativePacks' and Path(u).name.startswith('analysis-'))]
assert len(roots)==2 and all(f.is_dir() and f.resolve()==f for f in roots)
doc=work/'project'
if group.startswith(('doc','view','idx')):
    os.environ['NATIVE_TEST_PLUGIN']=str(L)
    from documents_121 import book, drawing
    doc.mkdir(exist_ok=True)
    for filename,create in [('Спецификация.xlsx',book),('Схема.pdf',drawing)]:
        if not (doc/filename).exists(): create(doc/filename)
    if not (work/'Изменение.xlsx').exists(): book(work/'Изменение.xlsx',True)
pre={p.name:sha(p) for p in doc.iterdir() if p.is_file()} if doc.is_dir() else {}
setup = """import sys, json, os
sys.dont_write_bytecode = True
paths = LIBS
assert sys.version_info[:2] == (3, 12)
for folder in paths:
    if folder not in sys.path:
        sys.path.append(folder)
import importlib.metadata as md
print(json.dumps([md.version(name) for name in ('openpyxl', 'duckdb', 'pyarrow', 'pymupdf')]))
""".replace('LIBS',json.dumps([p.as_posix() for p in roots]))
options=dict(gallery=gallery,session='check'+group,version=target,digest=digest,dir=work.as_posix(),setup=setup,tag=group)
body = bodies[group]
code = '// @exec: {"yield_time_ms": 60000}\nif(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});\n'
code += 'const plan = ' + pack(options) + ';\n' + body
calls=[]
with local_host(cli,home,work,trace.with_suffix('.log'),['sandbox_mode="workspace-write"']) as (c,fixture):
    head=c.start()
    tid=head['thread']['id']
    assert head['approvalPolicy']=='never' and head['sandbox']['type']=='workspaceWrite'
    assert any(x['name']=='native_js' and 'js' in x['tools'] for x in c.catalog(tid))
    raw,items=c.turn(tid,[code],name='Проверить возможности Native · '+group,timeout=245)
    for item in items:
        if item['type'] in ('fileChange','commandExecution'):raise RuntimeError('Unexpected host command')
        if item['type']!='mcpToolCall':continue
        arg = item.get('arguments') or {}
        assert item['server']=='native_js' and item['tool']=='js'
        action = arg.get('op')or('wait' if arg.get('job_id')else arg.get('language'))
        calls.append(dict(action=action,status=item.get('status'),durationMs=item.get('durationMs'),title=arg.get('title'),keys=sorted(arg),
                         request=hashlib.sha256(pack(arg).encode()).hexdigest()))
    cells=sum(1 for r in fixture.requests if r.get('tool')=='exec')
    assert not fixture.failures and cells==1
answer=result(raw)
assert baseline==[sha(f) for f in cfg]
assert pre==({p.name:sha(p) for p in doc.iterdir() if p.is_file()} if doc.is_dir() else {})
cards={}
for e in items:
    a=e.get('arguments') or {}
    if e['type']!='mcpToolCall' or a.get('op')!='view':continue
    name=a['inputs']['kind']
    res=e.get('result') or {}
    obj=res.get('raw') or res
    if isinstance(obj,str):obj=json.loads(obj)
    meta=obj.get('_meta',{})
    wb=meta.get('native-execution/workbench') or {}
    cards[name]={'kind':wb.get('view',{}).get('kind'),'metadata':len(meta),'result':list(res),'keys':list(wb)}
    if wb:
        save(root/f"{group}-{seq}-{name}.json",dict(input=a,result=dict(_meta=meta,content=obj.get('content',[]),structuredContent=obj.get('structuredContent'))))
print('examples',len(cards),list(cards.values())[:1])
measured=dict(cards=cards,name=group,version=target,inventory=pin,engine=E.name,host=sha(cli),fixture=True,inference=False,
    cells=cells,sandbox='workspace-write',sample=pre,filesStable=True,settingsStable=True,
    libraries='Existing Native site-packages and analysis layer shared in one isolated interpreter',
    script=hashlib.sha256(body.encode()).hexdigest(),calls=calls,result=answer)
save(trace.with_suffix('.json'),measured)
print(trace.name,len(calls), 'failed calls',[(c['action'],c['status']) for c in calls if c['status']!='completed'])
print(answer.get('passed'),answer.get('fail'))
assert not answer['fail'] and all(c['status']=='completed'for c in calls)
