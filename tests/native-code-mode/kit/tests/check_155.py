"""Offline consistency checks on the exact delivered application and prior evidence."""
from pathlib import Path
import hashlib, json, re, sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot154 as prior
from project_cost_155 import summarize
V='1.0.55'
ENG='native-af35c62890dd2983'
NEW='42812ac72889d54d94020b0deeb8a2bbbda0e57e990699161f15271f3bce8420'
OLD='ca23384226ecbb8d1ffbada3c76d08fdb78cf1d925d8c31534a99340a3e41ede'
TRACKED=frozenset("""
README.md install.py tests/check_155.py tests/negative_155.py tests/check_release.py
tests/snapshot154.py tests/project-selection-155.mjs tests/project_cost_155.py
tests/source-selection-138.mjs tools/package_release.py docs/release-1.0.55.md docs/verification-155.md
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md docs/architecture-152.md
""".split())
NAMES=['selection','release-approval','release-decisions','project-lookup','project-cost','widget-build']
RECEIPTS=frozenset([n+'-155.json'for n in NAMES]+['inventory-154.json','manifest-154.txt'])|{p.name for p in (ROOT/'evidence').glob('prior-154-*.txt')}
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def sig(v):return isinstance(v,str) and bool(re.fullmatch('[a-f0-9]{64}',v))

def market(d,ref=NEW):
    m,r,c,i=[d[x]for x in ('marketplace','routes','commands','injection')]
    assert all(t['inventory']==ref for t in [m,r,c,i,d])
    assert m['version']==V and m['accepted'] and m['files']==m['checkedAgain']==187 and m['unchanged']
    assert not m['inference']and m['sessions']==2 and m['calls']>0
    assert r['verified'] and r['calls']==36==sum(len(o['calls'])for o in r['probes']) and not r['inference']
    for row in r['probes']:assert len(row['status'])==len(row['calls']) and all(v=='completed'for v in row['status'])
    labels={k['registered'].split(':')[-1] for k in c['commands']}
    assert len(c['commands'])==len(labels)==22 and c['unchanged'] and not c['modelRequests']
    assert not i['failures']and i['unchanged']and not i['model_requests']and len(i['rows'])==23
    assert {x['key']for x in i['rows']}==labels|{'baseline'}
    for x in i['rows']:
        k=x['key']
        assert x['received']==([]if k=='baseline'else[k])
        if k!='baseline':
            y=x['body'][k]
            assert y['complete_body'] and y['full'] and not y['missing'] and y['matched']==y['lines']>0

    return {'$'+name for name in labels}

def verify_projects(root,d):
    assert d['inventory']==NEW and d['baseline']==OLD and d['runner']==dig(root/'tests/project-selection-155.mjs')
    a,b=d['before'],d['after']
    assert a['engine']==prior.OLD and b['engine']==ENG
    assert set(b['contract'])==set('environmentOnly mixedPositions report unavailable propagated wrongRoot incomplete concurrent projectDisabled noImplicitLookup'.split())
    assert all(x is True for x in b['contract'].values()) and not a['contract']
    rows=b['results']
    assert len(a['results'])==len(rows)==44 and len({r['query']for r in rows})==26
    assert rows[25]['query']==rows[26]['query'] and [r['found']for r in rows[25:27]]==['bpy','project']
    assert [r['key']for r in rows]==(['batch-'+str(i)for i in range(27)]+
        ['single-'+str(i)for i in [0,4,5,7,9,10,13,17,19]]+['cross-'+str(i)for i in range(8)])
    assert sum(r['pass']for r in a['results'])==15
    for old,r in zip(a['results'],rows,strict=True):
        assert all(old[k]==r[k]for k in ['type','key','query','expected'])
        assert r['pass'] and len(r['query'])>0
        typ=r['type']
        if typ in ['node','bun','py']:
            assert r['language']==('python'if typ=='py'else typ)
            assert r['found']==r['expected']and r['env']=='project'
            assert r['version']==('4.5.6'if r['key'].startswith('cross-')and int(r['key'][-1])%2==1 else'1.2.3')
        else:
            assert r['found']=={'env':'project','none':'project','file':'script_path','answer':'answer','service':'none'}[typ]
            if typ=='file':assert r['language']=='python'and r['env']=='project'
        if old['pass']:assert old['found']==r['found']

def real(root,d):
    assert d['inventory']==NEW and d['baseline']==OLD and d['package']=='bpy'and d['version']=='5.3.1'
    assert sig(d['metadata']) and sig(d['python'])
    assert len(d['queries'])==len(set(d['queries']))==7
    for key,v in [('before','1.0.54'),('after',V)]:
        items=d[key]['answers']
        assert d[key]['release']==v and len(items)==8
        marker=load(root/'evidence/inventory-154.json' if key=='before'else root/'inventory.json')
        assert d[key]['launcher']==marker['plugins/native-code-mode/agent.mjs']
        for i,row in enumerate(items):
            assert not row['proposal']
            if key=='before' or i in [5,6]:
                assert row['field']=='project'and not row['name']and not row['same']
            else:
                assert row['name']=='bpy'and row['project']and row['version']==d['version']
                assert row['language']=='python'and row['action']=='library'and row['same']and not row['field']

def choices(root,d):
    assert d['inventory']==NEW and d['engine']==ENG
    old=load(root/'evidence/release-decisions-154.json')
    assert old['inventory']==OLD
    groups={'tasks':256,'practical':24,'guards':24,'fit':36,'specialty':24,'candidate':56,'actions':64}
    assert set(groups)==set(d['tests'])
    all_rows=[]
    for key,n in groups.items():
        result=d['tests'][key]
        ref=old[key]if key in old else old['other'][key]
        assert len(result['results'])==n
        if 'summary'in ref:
            assert result['summary']==ref['summary'] and not any(result['summary'][k]for k in ['failed','diverged','forbidden','files'])
        for x,y in zip(ref['results'],result['results'],strict=True):
            assert x['ok']and y['ok']and not y.get('forbidden')
            for k in ('id','query','refs','ban','want','actual','got','batch','many'):
                assert y.get(k)==x.get(k),(key,k)
            all_rows.append(y)
    assert len(all_rows)==484 and len({r['query']for r in all_rows})==483
    assert sum(bool(c.get('ban'))for c in all_rows)==424
    assert sum(c.get('ban')=='execute'for c in all_rows)==94
    assert len(d['quick'])==16
    for i,(a,b) in enumerate(zip(old['quick']['rows'],d['quick'],strict=True)):
        assert a['query']==b['query']and b['asked']==int(i>=8)and b['ok']and b['expected']==b['actual']

def process(root,a):
    assert a['inventory']==NEW and a['engine']==ENG
    assert len(market(a['market']))==22
    steps=a['transaction']
    assert a['transactionStart']and sig(a['transactionLog'])and sig(a['node'])
    assert [s['action']for s in steps]==['start','upgrade','idempotence','rollback','candidate']
    for row,h in zip(steps,[OLD,NEW,NEW,OLD,NEW],strict=True):
        assert row['verified']==188 and row['registered']==1 and row['sourceHash']==h
        assert row['engine']==(ENG if h==NEW else prior.OLD)
        assert row['version']==(V if h==NEW else '1.0.54')
    suites=a['suites']
    assert set(suites)==set(["architecture","contract","package-catalog","catalog-batch","intent_123","intent_124","intent_125","intent_127","intent_extra125","future-130","selection-134","runtime-selection-136","help-list-137","source-selection-138","language-paths-142","file-project-148","source-intent-148","project-env-149","actions-150","compare-152"])
    assert sum(s['summary']['tests']for s in suites.values())==868
    for k,row in suites.items():
        assert row['file']==dig(root/'tests'/(k+'.mjs')) and sig(row['transcript'])
        t=row['summary']
        assert t['pass']==t['tests']>0 and not any(t[k]for k in ('fail','cancelled','skipped','todo'))

def timing(root,d):
    assert set(d)=={'exploratory','final'}
    for key,v in d.items():
        assert v['baseline']==OLD and v['timer']=='perf_counter_ns'and v['warm']is True
        assert v['unit']==['us','calls','utf8-structured-compact'] and sig(v['input'])
        if key=='final':
            assert v['inventory']==NEW and v['input']==dig(root/'evidence/project-lookup-155.json')
        else:assert v['inventory']=='c7f3a2d7d7a820a3a1a10300c14cd87add145ab286808789772ca2da1d466222'
        assert summarize(v['rows'])==v['summary']
        for result in v['summary'].values():
            if key=='final':
                assert result['paired95'][0]>=15 and result[V]['p90_us']<=1.10*result['1.0.54']['p90_us']
    prev=d['exploratory']['summary']['plain']
    assert prev[V]['p90_us']>prev['1.0.54']['p90_us']*1.10

def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    assert root.resolve(strict=True)==root and root.is_dir()
    folder=root/'evidence'
    assert prior.check(root)=={p for p in RECEIPTS if p=='manifest-154.txt'or p.startswith('prior-154-')}
    assert dig(folder/'inventory-154.json')==OLD and NEW==dig(root/'inventory.json')and prior.engine(root)==ENG
    inventory=load(root/'inventory.json')
    assert len(inventory)==188
    for name,h in inventory.items():assert dig(root/name)==h
    assert load(folder/'release-155.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={k:dig(root/k)for k in TRACKED},receipts={k:dig(folder/k)for k in RECEIPTS})
    assert dig(folder/'widget-build-155.json')==dig(folder/'widget-build-154.json')
    release=load(folder/'widget-build-155.json')
    assert inventory['plugins/native-code-mode/native-releases/'+ENG+'/'+release['emitted']]==release['sha256']
    for filename,test in [('selection',verify_projects),('project-lookup',real),('release-decisions',choices),
                          ('release-approval',process),('project-cost',timing)]:
        test(root,load(folder/(filename+'-155.json')))
    book=load(root/'docs/usage-154.json')
    assert [r['id']for r in book]==list(range(1,231))
    return book
if __name__=='__main__':
    print('Native 1.0.55. Positions with retained evidence:',len(verify()))
