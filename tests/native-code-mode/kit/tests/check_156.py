"""Offline consistency checks on the exact delivered application and prior evidence."""
from pathlib import Path
import hashlib, json, re, sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot155 as prior
V='1.0.56'
ENG='native-5ac7c451f441ab85'
NEW='ead59d8cfd5fdc846deae92da95f93b60c5b903fa5e6fc2ce6901b1b7328f58b'
OLD='42812ac72889d54d94020b0deeb8a2bbbda0e57e990699161f15271f3bce8420'
TRACKED=frozenset("""
README.md tests/check_release.py tests/check_156.py tests/snapshot155.py tests/negative_156.py
tests/review_156.mjs tests/preview_156.mjs tests/flows_156.json tests/integrations_156.py
docs/release-1.0.56.md docs/verification-156.md tools/package_release.py
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md docs/architecture-152.md
""".split())
NAMES=['release-approval','chains','display','widget-build']
RECEIPTS=frozenset([n+'-156.json'for n in NAMES]+['inventory-155.json','manifest-155.txt'])|{p.name for p in (ROOT/'evidence').glob('prior-155-*.txt')}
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

def process(root,a):
    assert a['inventory']==NEW and a['engine']==ENG
    assert len(market(a['market']))==22
    steps=a['transaction']
    assert a['transactionStart']and sig(a['transactionLog'])and sig(a['node'])
    assert [s['action']for s in steps]==['start','upgrade','idempotence','rollback','candidate']
    for row,h in zip(steps,[OLD,NEW,NEW,OLD,NEW],strict=True):
        assert row['verified']==188 and row['registered']==1 and row['sourceHash']==h
        assert row['engine']==(ENG if h==NEW else prior.OLD)
        assert row['version']==(V if h==NEW else '1.0.55')
    suites=a['suites']
    assert set(suites)==set(["architecture","contract","source-edits","widget-receipt","node-format-147","format-choices-136","guest-view-136","source-capacity","source-intent-148","file-project-148","source-selection-138","project-env-149","actions-150","compare-152"])
    assert sum(s['summary']['tests']for s in suites.values())==514
    for k,row in suites.items():
        assert row['file']==dig(root/'tests'/(k+'.mjs')) and sig(row['transcript'])
        t=row['summary']
        assert t['pass']==t['tests']>0 and not any(t[k]for k in ('fail','cancelled','skipped','todo'))

KINDS='table sql json gallery pdf timeline mesh trace diff error'.split()
def chains(root,d):
    assert d['inventory']==NEW and d['host']==load(root/'evidence/release-approval-156.json')['market']['marketplace']['cli']
    groups=d['groups']
    cells=load(root/'tests/flows_156.json')
    calls=[]
    assert set(cells)==set(groups)=={'tab','docs','recipe','views'}
    for k,n in [('tab',16),('docs',14),('recipe',21),('views',12)]:
        q=groups[k]
        assert q['script']==hashlib.sha256(cells[k].encode()).hexdigest()
        assert q['fixture'] and not q['inference'] and q['sandbox']=='workspace-write'
        assert q['settingsStable'] and q['filesStable'] and q['cells']==1
        assert q['version']==V and q['engine']==ENG and q['inventory']==NEW and q['host']==d['host']
        assert len(q['calls'])==n and all(c['status']=='completed'and c['title'] and sig(c['request'])for c in q['calls'])
        assert [c['action']for c in q['calls'][:2]]==['kit','python']
        calls.extend(c['action']for c in q['calls'][2:])
        result=q['result']
        assert not result['fail'] and set(result['passed'])==set(result['results'])
        assert len(result['results']['libraries'])==4
    a,b,c,v=(groups[k]['result']['results'] for k in ('tab','docs','recipe','views'))
    assert a['table']['match']=={'id':'KM2','delta':0} and a['table']['valid'] and a['table']['end']is None
    assert a['table']['issues']==['duplicate','count'] and a['total']==dict(sum='9.08',persisted=False)
    assert a['objects']==dict(fork=17,versions=3,bytes='MTc=',verified=True)
    assert b['documents']==dict(formula='=2*21',cached=False,id='qf1',fields=['article','price','quantity'],unchanged=1)
    assert b['pdf']==dict(pages=2,complete=False,agreement=1,tags=['KM2','QF1'])
    assert b['index']==dict(hits=2,affected=2,cell='C3',page=2,reused=2,generation=1)
    assert b['engineering']==dict(valid='3.08',mismatchOk=False,incomplete=None)
    assert c['recipes']==dict(dependencies=['quote'],checked=2,validated=2,imported=2,duplicate=0,newTotal='54')
    assert c['resume']==dict(stopped='gate',used=1,initial=42,updated=41,stale=False)
    assert c['params']['newValue']=={'q':[2,3,4],'first':{'f':'b'},'last':{'f':'c'}}
    assert c['params']['changes']==5 and sorted('.'.join(map(str,p))for p in c['params']['paths'])==['first.f','last.f','q.0','q.1','q.2']
    assert set(v)==set(KINDS+['libraries']) and calls.count('view')==10
    for key in KINDS:
        assert v[key]['kind']==key and v[key]['received'] and v[key]['bytes']>0
        assert groups['views']['cards'][key]['kind']==key
    book=load(root/'docs/usage-154.json')
    moved={x['name']for x in book if '1.0.54 · компонент' in x['evidence'].values() and '1.0.54 · выпуск'not in x['evidence'].values()}
    observed=set(calls)|{'view.'+name for name in KINDS}
    assert len(moved)==37 and moved<=observed and len(calls)==55
def display(root,d):
    assert (d['inventory'],d['version'],d['engine'])==(NEW,V,ENG)
    client=load(root/'evidence/widget-build-156.json')
    assert client['html']!=load(root/'evidence/widget-build-155.json')['html']
    for key,size in [('all',45),('lines',27),('motion',144),('reopen',17)]:
        s=d[key]
        assert s['rel']==ENG and s['version']==V and not s['errors']
        assert s.get('html',s.get('sha256'))==client['html']
        rows=s.get('results',s.get('observations'))
        assert len(rows)==size
        if key=='reopen':assert all(row['stable']for row in rows)
        if key in ('all','lines'):
            assert all(row['excess']==0 for row in rows)
            assert {row['width']for row in rows}=={362,736,1024}
        if key=='motion':
            assert sum(bool(row['burst'])for row in rows)==48
            assert all(row['focus']and row['ok']for row in rows)
            assert {row['z']for row in rows}=={80,100,125,200}
    base=d['base']
    assert base['engine']==prior.OLD and base['html']==load(root/'evidence/widget-build-155.json')['html']
    assert not base['errors']and not base['checks']
    assert [x['measured']for x in base['reports'][-2:]]==[[2,2],[0,2,2]]
    assert [x['payload']for x in base['reports']]==[x['payload']for x in d['replay']['reports']]
    for key in ('issued','replay'):
        proof=d[key]
        # The paired replay used the pre-seal folder. The marketplace replay
        # must resolve to the final inventory. Both must use identical HTML.
        expected=ENG if key=='issued' else 'native-fac67d1a29a68e77'
        assert proof['engine']==expected and proof['html']==client['html']and not proof['errors']
        assert proof['driver']==base['driver']==dig(root/'tests/review_156.mjs')
        assert [x['kind'] for x in proof['reports']]==KINDS
        assert all(x['chars']>0 and not x['error']for x in proof['reports'])
        assert [x['measured']for x in proof['reports'][-2:]]==[[4,4],[0,4,4]]
        for before,after in zip(base['reports'][-2:],proof['reports'][-2:],strict=True):
            assert before['payload']==after['payload'] and before['rowText']==after['rowText']
            assert all(v=='4' for v in after['tabs']) and after['st']==before['st']and any(after['st'])
        cases=proof['checks']
        assert len(cases)==40 and len({x['lang']for x in cases})==15
        assert {(x['kind'],x['ix'])for x in cases}=={(k,i)for k in ('error','diff')for i in range(20)}
        for x in cases:
            assert x['passed'] and x['sample']==x['expected']
            n=x['ix']
            width=8 if n in (15,16) else 2 if n==18 else 4
            assert x['sample']['columns']==([width]if x['kind']=='error' else [2,4]if n==19 else [width,width])
    ind=d['indent']
    assert ind['engine']==ENG and ind['driver']==dig(root/'tests/indent_154.mjs')
    assert [x['id']for x in ind['rows']]==list(range(1,22))
    for x in ind['rows']:
        expected=set('indent original spelling source fence output lineEndings mapping'.split())
        if x['id'] in [3,7]:expected.add('string')
        assert x['ok'] and set(x['checks'])==expected and all(x['checks'].values())
        assert [len(r)-len(r.lstrip(' ')) for r in x['shown'].splitlines()]==x['want']
    assert len(ind['safety'])==9 and all(ind['safety'].values())
    r=d['reports']['results']
    assert len(r)==23 and all(x['ok']for x in r)
    edge=d['edge']
    assert edge['focus']and edge['exited']and edge['sameWindow'] and sig(edge['sha256'])
    assert len(set(edge['frames']))==2 and all(sig(h)for h in edge['frames'])

def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    assert root.resolve(strict=True)==root and root.is_dir()
    folder=root/'evidence'
    assert prior.check(root)=={p for p in RECEIPTS if p=='manifest-155.txt'or p.startswith('prior-155-')}
    assert dig(folder/'inventory-155.json')==OLD and NEW==dig(root/'inventory.json')and prior.engine(root)==ENG
    inventory=load(root/'inventory.json')
    assert len(inventory)==188
    for name,h in inventory.items():assert dig(root/name)==h
    assert load(folder/'release-156.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={k:dig(root/k)for k in TRACKED},receipts={k:dig(folder/k)for k in RECEIPTS})
    release=load(folder/'widget-build-156.json')
    assert inventory['plugins/native-code-mode/native-releases/'+ENG+'/'+release['emitted']]==release['sha256']
    assert release['emittedBytes']<release['sourceBytes']
    for filename,test in [('release-approval',process),('chains',chains),('display',display)]:
        test(root,load(folder/(filename+'-156.json')))
    book=load(root/'docs/usage-154.json')
    assert [r['id']for r in book]==list(range(1,231))
    old=load(folder/'inventory-155.json')
    for filename,h in old.items():
        if filename.endswith(('.mjs','.py')) and not filename.endswith(('/agent.mjs','/server.mjs','/prepare.py','/native-workbench.mjs','/native_lab/__init__.py')):
            assert inventory[filename.replace(prior.OLD,ENG)]==h,filename
    return book
if __name__=='__main__':
    print('Native 1.0.56. Positions with retained evidence:',len(verify()))
