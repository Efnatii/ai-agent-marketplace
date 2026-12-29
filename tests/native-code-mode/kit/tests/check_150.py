"""Check original evidence and observed results, with no network, environment or model dependencies."""
from pathlib import Path
import hashlib,json,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import itertools,statistics,math
import snapshot149 as prior
import measures_150 as paired

V='1.0.50'
ENG='native-65041eac22457d5c'
NEW='9de847ee8a9034c70933d6731c8b0f0d77910719b3d86c16a46afd2b1bdfee21'
OLD='dc6da81dab61e370502686f8c0710f64bf8628c0626844b6c269f6d6e9710c43'
BENCH='224f136bd1f1c49d7f85db23069c1e6b81272920ac8305c832a4478ae5f3cbfd'
TRACKED=frozenset("""
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md
README.md docs/architecture-150.md docs/verification-150.md docs/release-1.0.50.md
tests/actions-150.mjs tests/bench_project_150.py tests/measures_150.py tests/contract.mjs
tests/check_150.py tests/negative_150.py tests/snapshot149.py
tests/check_release.py tests/stamp_140.py tools/package_release.py
""".split())
RECEIPTS=frozenset("""
inventory-149.json regression-150.json market-150.json paths-150.json paired-150.json engine-bench-150.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def hash_ok(v):return isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) is not None

def paths(doc):
    assert doc['inference'] is False
    assert doc['actions']==47 and doc['lookupCalls']==8
    before=doc['preFix']
    assert before['matched']==31 and before['missing']==[53,54,56] and not before['complete_body']
    after=doc['body']
    assert after['complete_body'] and after['full'] and not after['missing']
    assert 0<after['body_bytes']<before['body_bytes']
    rows=doc['ordinary']
    assert [q['id']for q in rows]==list(range(1,58))
    assert len({q['task']for q in rows})==57
    assert [q['id']for q in rows if q['before']!=q['after']]==[3,7,8,13,16,18,28,35,38,39,44,45,46,47,49,51,55,56,57]
    want={1:'table.diff',3:'table.check',4:'networkx',5:'rapidfuzz',6:'semver',7:'PSScriptAnalyzer',8:'bun',9:'julia',10:'query',11:'apply_patch',12:None,
          13:'table.check',15:'calc.update',16:'object.trace',18:'index.impact',20:'recipe.resume',21:'snapshot.save',22:'edit',
          28:'decimal.js',29:'ajv',30:'r',31:'julia',32:'rust',33:'lua',35:'table.page',37:'bpy',38:'decimal.js',57:'engineering.check'}
    for idx,token in want.items():assert rows[idx-1]['after'][1]==token,idx
    assert rows[36]['after'][4] and rows[37]['after'][2]=='bun'
    layers=doc['layers']
    assert [q[:3]for q in layers['project']['data']]==[[True,'5.3.1',112],[True,'5.3.1',128]]
    assert layers['project']['data'][0][3]!=layers['project']['data'][1][3]
    assert [q[0]for q in layers['scripts']['data']]==['node','bun','powershell','python']
    for lang,ch,exitcode,txt,err in layers['scripts']['data']:
        assert lang==ch and exitcode==0 and re.sub(r'\x1b\[[0-9;]*m','',txt)=='112' and not err
    assert [q[:6]for q in layers['report']['data']]==[[k,False,True,False,True,True]for k in ('node','bun')]
    for name,n,setup in [('wait',1,1),('wait-previous',2,0)]:
        w=layers[name]
        assert w['waitCalls']==n and w['setup']==setup and w['calls']==n+1+setup and w['data'][:3]==[True,0,'112']
        assert w['data'][3][-1]=='completed' and w['ms']>15000
    assert layers['wait']['maxWait']==300000 and layers['wait-previous']['maxWait'] is None
    status,usage,*_=layers['profile']['data']
    assert status['active']==dict(version=V,engine=ENG) and status['status']=='different'
    assert status['installed']==dict(version='1.0.49',engine=prior.OLD)
    assert usage['languages']==dict(node=1,bun=1,powershell=1,python=1)
    assert usage['routes']['script']==4 and usage['lookups']['help']==12

def measure(b,queries):
    assert b['inventory']==BENCH and b['control']==OLD
    assert b['versions']==['1.0.49',V] and b['model'] is False
    assert b['statistics']==paired.summarize(b['rows'],queries)
    assert all(v[side]['successful']==40 for v in b['statistics'].values()for side in ('A','B'))

def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Нужен обычный Python без -O')
    root=root.resolve()
    e=root/'evidence'
    t=root/'tests'
    p=root/'plugins/native-code-mode'
    if root!=ROOT:
        assert dig(t/'check_150.py')==dig(ROOT/'tests/check_150.py')
        assert dig(e/'release-150.json')==dig(ROOT/'evidence/release-150.json')
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-149.json')==OLD
    assert prior.engine(root)==ENG and load(p/'plugin.json')['version']==load(p/'.codex-plugin/plugin.json')['version']==V
    cat=load(root/'inventory.json')
    assert len(cat)==188 and all(dig(root/n)==v for n,v in cat.items())
    eng=p/'native-releases'/ENG
    data={f.relative_to(eng).as_posix():dig(f)for f in eng.rglob('*')if f.is_file() and '__pycache__'not in f.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    assert load(e/'release-150.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    def get(label):
        obj=load(e/(label+'.json'))
        assert obj['inventory']==NEW,label
        return obj
    test=get('regression-150')
    assert test['engine']==ENG and len(test['suites'])==47
    for name,s in test['suites'].items():
        c=s['result']
        assert dig(t/s['file'])==s['sha'] and c['pass']==c['tests']==len(s['names']) and not sum(c[x] for x in ['fail','cancelled','skipped','todo']),name
    assert sum(s['result']['pass']for s in test['suites'].values())==1293
    route=test['transaction']
    assert [x['action']for x in route]==['start','upgrade','idempotence','rollback','candidate']
    for row,d in zip(route,[OLD,NEW,NEW,OLD,NEW]):
        assert row['sourceHash']==d and row['registered']==1 and row['verified']==188
        assert (row['engine'],row['version'])==((prior.OLD,'1.0.49') if d==OLD else (ENG,V))
    assert test['priorDesktop']==dig(e/'desktop-149.json')
    assert len(test['view'])==3
    for name,h in test['view'].items():
        assert data[name]==h
    widget=load(e/'widget-build-149.json')
    assert widget['emitted']=='native-widget-client-'+widget['source']+'.js'
    assert test['view'][widget['emitted']]==widget['sha256'] and 0<widget['emittedBytes']<widget['sourceBytes']
    assert (eng/widget['emitted']).stat().st_size==widget['emittedBytes']

    mk=get('market-150')
    m=mk['marketplace']
    assert m['version']==V and m['accepted'] and m['unchanged'] and not m['inference']
    assert m['files']==m['checkedAgain']==187 and m['sessions']==2 and m['calls']==26
    routes=mk['routes']
    assert routes['cli']==m['cli'] and routes['verified'] and not routes['inference'] and routes['calls']>=36 and len(routes['prompts'])==13
    commands=mk['commands']
    injection=mk['injection']
    skills=commands['commands']
    assert commands['unchanged'] and len(skills)==22 and not commands['modelRequests']
    auto={s['command'][1:]for s in skills if not s['exclusive']}
    assert auto=={'native-'+n for n in 'compare edit env execution find index jobs query read recipe'.split()}
    assert injection['unchanged'] and not injection['failures'] and not injection['model_requests']
    baseline,*probes=injection['rows']
    assert baseline['summary_names']==len(auto) and not baseline['received']
    assert len(probes)==22 and {row['key']for row in probes}=={s['command'][1:]for s in skills}
    for row in probes:
        key=row['key']
        assert row['received']==[key] and row['body'][key]['complete_body'] and row['body'][key]['full'] and not row['body'][key]['missing']

    assert test['suites']['actions-150']['result']['pass']==11
    assert dig(e/'engine-bench-150.json')==test['testedInventory']==BENCH
    initial=load(e/'engine-bench-150.json')
    skill='plugins/native-code-mode/skills/native-execution/SKILL.md'
    assert initial.keys()==cat.keys() and {k for k in initial if initial[k]!=cat[k]}=={skill}
    original=load(e/'inventory-149.json')
    for name,h in test['view'].items():
        assert original['plugins/native-code-mode/native-releases/'+prior.OLD+'/'+name]==h
    a=get('paths-150')
    paths(a)
    assert a['host']==dig(t/'local_host.py') and a['cli']==m['cli'] and a['priorEngine']==BENCH
    body=(root/skill).read_text('utf8').split('---',2)[2].strip()
    assert a['body']['body_bytes']==len(body.encode())
    assert all(word in body for word in ('wait_total_ms','native_send','transfer.saved','script_path','table.check','connection.active','edit','show_error'))
    actual=next(x['body']['native-execution']for x in probes if x['key']=='native-execution')
    assert a['body']==actual
    b=load(e/'paired-150.json')
    assert b['driver']==dig(t/'bench_project_150.py')and b['calculator']==dig(t/'measures_150.py')and b['cli']==m['cli']
    measure(b,[r['query']for r in load(e/'choice-148.json')['rows']])
    return True
if __name__=='__main__':
    verify()
    print('Native 1.0.50. Проверены опись, маршруты, выбор среды, ожидание, обновление и доставка инструкций агенту.')
