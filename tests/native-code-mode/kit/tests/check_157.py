"""Offline verification of the delivered files and observations. No model or live environment."""
from pathlib import Path
import hashlib, json, re, sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot156 as prior
V='1.0.57'
ENG='native-920dfa1108d1030f'
NEW='d518a6831868e83842889b7b8c2c9416027bc1acac73ad78c8474fff9ca29fc9'
OLD='ead59d8cfd5fdc846deae92da95f93b60c5b903fa5e6fc2ce6901b1b7328f58b'
TRACKED=frozenset("""
README.md tests/check_release.py tests/check_157.py tests/snapshot156.py tests/negative_157.py
tests/application_157.py tests/browser_157.py tests/misuse-157.json tests/review-techniques-157.mjs
tests/revision-flow-157.mjs tests/routes-157.mjs tests/timing-157.mjs
docs/release-1.0.57.md docs/verification-157.md docs/decisions-157.json tools/package_release.py
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md docs/architecture-152.md
""".split())
NAMES=['release-approval','application','browser','widget-build','review','examples','selection','timing']
RECEIPTS=frozenset([n+'-157.json' for n in NAMES]+['inventory-156.json','manifest-156.txt'])|{p.name for p in (ROOT/'evidence').glob('prior-156-*.txt')}
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def sig(v):return isinstance(v,str) and bool(re.fullmatch('[a-f0-9]{64}',v))
def h(s):return hashlib.sha256(s.encode('utf8')).hexdigest()

def market(d,ref=NEW):
    m,r,c,i=[d[x]for x in ('marketplace','routes','commands','injection')]
    assert all(t['inventory']==ref for t in [m,r,c,i,d])
    assert m['version']==V and m['accepted'] and m['files']==m['checkedAgain']==190 and m['unchanged']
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
        assert row['verified']==(191 if h==NEW else 188) and row['registered']==1 and row['sourceHash']==h
        assert row['engine']==(ENG if h==NEW else prior.OLD)
        assert row['version']==(V if h==NEW else '1.0.56')
    suites=a['suites']
    assert set(suites)==set('architecture contract source-edits widget-receipt node-format-147 format-choices-136 guest-view-136 source-capacity source-intent-148 file-project-148 source-selection-138 project-env-149 actions-150 compare-152 revision-flow-157 flow catalog-batch package-catalog project-selection-155 selection-134 language-paths-142 intent_123 intent_124 intent_125 intent_127 intent_extra125 guidance-151 help-list-137'.split())
    assert sum(s['summary']['tests'] for s in suites.values())==944
    for k,row in suites.items():
        assert row['file']==dig(root/'tests'/(k+'.mjs')) and sig(row['transcript'])
        t=row['summary']
        assert t['pass']==t['tests']>0 and not any(t[k] for k in ('fail','cancelled','skipped','todo'))
    assert a['market']['marketplace']['calls']==26

def application(root,d):
    assert d['inventory']==NEW and d['version']==V and d['engine']==ENG
    assert d['driver']==dig(root/'tests/application_157.py')
    assert d['fixture'] and not d['inference'] and len(set(d['docs']))==3
    assert d['cells']==5 and d['executed']==['23','42','52','14','42']
    assert d['staleRejected'] and d['sameRevision'] and d['recovered']
    calls=d['actions']
    assert [x['action'] for x in calls]==['kit','inline','apply','rerun','apply','rerun','inline','apply']
    for i,x in enumerate(calls):
        keys=set(x['keys'])
        assert x['status']==('failed' if i in [4,6] else 'completed')
        assert sig(x['request']) and 'script_path' not in keys
        assert ('code' in keys)==(i in [1,6])
        assert ('edit' in keys)==(x['action'] in ['apply','rerun'])
        if i in (2,3,4,5):assert 'inputs' in keys
    doc=root/'plugins/native-code-mode/skills/native-execution/references/edits.md'
    snippets=re.findall(r'\x60{3}javascript\n(.*?)\n\x60{3}',doc.read_text('utf-8'),re.S)
    assert [h(x)for x in snippets[:3]]==d['docs']

def browser(root,d):
    assert d['inventory']==NEW and d['engine']==ENG and d['version']==V
    assert d['driver']==dig(root/'tests/browser_157.py') and d['fixture'] and not d['inference']
    calls=d['calls']
    assert all(x['status']=='completed' for x in calls)
    assert [x['action'] for x in calls]==['kit','help','node','wait']
    assert {'project','mode','code','args'}<=set(calls[2]['keys'])
    assert 'job_id' in calls[-1]['keys'] and 'code' not in calls[-1]['keys']
    r=d['result']
    assert r['key']=='node/playwright' and r['mode']==r['launch']=='isolated'
    assert r['exit']==0 and r['lib']=='1.62.1' and r['sizes']==[[220,120,'42'],[320,80,'42']]
    assert r['version'] and not r['bundled']

def review(root,d):
    assert d['inventory']==NEW and d['driver']==dig(root/'tests/review-techniques-157.mjs')
    rows=d['rows']
    examples=load(root/'evidence/examples-157.json')
    notes=load(root/'docs/decisions-157.json')
    assert len(rows)==len(examples)==len({r['id'] for r in rows})==82
    assert sorted({r['type']for r in rows})==[r['type'] for r in notes]==list(range(1,59))
    assert len({r['check'] for r in notes})==58 and all(r['exception'] for r in notes)
    assert len({r['bad'] for r in rows})==82
    for x,y in zip(rows,examples,strict=True):
        assert x['id']==y['id'] and x['detected'] and x['rejected']
        assert x['id'] in x['found'] and x['control']==[]
        assert x['bad']!=x['good'] and all(x[k]==h(y[k]) for k in ('bad','good'))
    assert len(d['checks'])==28 and all(v['ok'] and sig(v['sha']) for v in d['checks'])
    assert {x['id'] for x in rows if x['type']==1}=={'SRC01','SRC03','SRC09'}

def selection(root,d):
    assert d['inventory']==NEW and d['driver']==dig(root/'tests/routes-157.mjs')
    bank=root/'tests/misuse-157.json'
    cases=load(bank)
    assert len(cases)==len({v['id'] for v in cases})==len({v['query'] for v in cases})==97
    for k,ver,correct in [('baseline',prior.OLD,46),('issued',ENG,97)]:
        g=d[k]
        for mode in ('single','batch'):
            src=g[mode]
            assert src['tag']==ver and src['mode']==mode and src['digest']==dig(bank)
            assert src['passed']==sum(x['ok']for x in src['rows'])==correct
            for x,y in zip(src['rows'],cases,strict=True):
                assert x['id']==y['id']
                if x['ok']:assert x['actual'] in y['expected'].split('|')
        assert all((x['actual'],x['ok'])==(y['actual'],y['ok']) for x,y in zip(g['single']['rows'],g['batch']['rows'],strict=True))
    assert d['fieldCases']==dig(root/'tests/field-136.json') and d['fieldDriver']==dig(root/'tests/catalog-field-136.mjs')
    items=load(root/'tests/field-136.json')
    assert len(items)==24
    for k,v,miss in [('before','1.0.56',['lxml']),('after',V,[])]:
        rows=d['field'][k]
        assert len(rows)==24 and all(x[0]==y[2] and x[3]==v and not x[4] for x,y in zip(rows,items,strict=True))
        assert [x[0] for x in rows if x[0]!=x[1]]==miss

def timing(root,d):
    assert d['inventory']==NEW and d['driver']==dig(root/'tests/timing-157.mjs')
    assert d['versions']==['1.0.56',V] and d['warmups']==2
    assert len(d['rows'])==40
    for q in ('playwright','docx'):
        rows=[x for x in d['rows'] if x['query']==q]
        assert [x['number']for x in rows]==list(range(1,21))
        for x in rows:
            assert x['order']==('AB' if x['number']%2 else 'BA')
            assert x['A']['version']==x['B']['version'] and x['B']['version']
            assert all(0<x[k]['ms']<60000 for k in 'AB')
            if q=='playwright':assert x['B']['launch']=='isolated'

def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    assert root.resolve(strict=True)==root and root.is_dir()
    folder=root/'evidence'
    assert prior.check(root)=={p for p in RECEIPTS if p=='manifest-156.txt'or p.startswith('prior-156-')}
    assert dig(folder/'inventory-156.json')==OLD and NEW==dig(root/'inventory.json')and prior.engine(root)==ENG
    inventory=load(root/'inventory.json')
    assert len(inventory)==191
    for name,value in inventory.items():assert dig(root/name)==value
    assert load(folder/'release-157.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={k:dig(root/k)for k in TRACKED},receipts={k:dig(folder/k)for k in RECEIPTS})
    release=load(folder/'widget-build-157.json')
    assert inventory['plugins/native-code-mode/native-releases/'+ENG+'/'+release['emitted']]==release['sha256']
    assert release['emittedBytes']<release['sourceBytes']
    host=load(folder/'release-approval-157.json')['market']['marketplace']['cli']
    for name,test in [('release-approval',process),('application',application),('browser',browser),('review',review),('selection',selection),('timing',timing)]:
        data=load(folder/(name+'-157.json'))
        if name in ('application','browser'):assert data['host']==host
        test(root,data)
    assert load(folder/'widget-build-156.json')['sha256']==release['sha256']
    return inventory
if __name__=='__main__':
    print('Native 1.0.57. Files in inventory:',len(verify()))
