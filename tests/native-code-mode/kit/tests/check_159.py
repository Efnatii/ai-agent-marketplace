"""Offline verification of this distribution, the observed call chain and the retained renderer."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tests'))
import snapshot158 as prior
import check_158 as previous
from check_158 import dig, load, sig

V = '1.0.59'
ENG = 'native-fbd9b07d5eccd1a8'
OLD = '6291f35790bf2548f3fd1ba7fd4d8ee4f892f45ebd3b6bc306226c8dc492b18d'
NEW = '78cce2fb1c332a24860b5002876b133c21831b552ab3667d32a08264501607c8'
TRACKED = frozenset("""
README.md tools/package_release.py tests/check_release.py tests/check_159.py tests/negative_159.py
tests/launch-159.mjs tests/snapshot158.py tests/usage_159.py docs/release-1.0.59.md docs/verification-159.md
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md docs/architecture-152.md
""".split())
RECEIPTS = frozenset(['inventory-158.json','manifest-158.txt','release-approval-159.json','widget-build-159.json','usage-159.json']) | {
    p.name for p in (ROOT/'evidence').glob('prior-158-*.txt')
}

def market(d):
    m, r, c, i = [d[x] for x in ('marketplace','routes','commands','injection')]
    assert all(t['inventory']==NEW for t in [m,r,c,i,d])
    assert m['version']==V and m['accepted'] and m['files']==m['checkedAgain']==190 and m['unchanged']
    assert not m['inference'] and m['sessions']==2 and m['calls']==26 and sig(m['cli'])
    assert r['verified'] and r['calls']==36==sum(len(o['calls']) for o in r['probes']) and not r['inference']
    for row in r['probes']:
        assert len(row['status'])==len(row['calls']) and all(v=='completed' for v in row['status'])
    names=[x['registered'].split(':')[-1] for x in c['commands']]
    assert len(names)==len(set(names))==22 and c['unchanged'] and not c['modelRequests']
    assert not i['failures'] and i['unchanged'] and not i['model_requests'] and len(i['rows'])==23
    assert {x['key'] for x in i['rows']}==set(names)|{'baseline'}
    for x in i['rows']:
        k=x['key']
        assert x['received']==([] if k=='baseline' else [k])
        if k!='baseline':
            b=x['body'][k]
            assert b['complete_body'] and b['full'] and not b['missing'] and b['matched']==b['lines']>0

def process(root,a):
    assert a['inventory']==NEW and a['previous']==OLD and a['engine']==ENG
    market(a['market'])
    steps=a['transaction']
    assert a['transactionStart'] and sig(a['transactionLog']) and sig(a['node'])
    assert [s['action'] for s in steps]==['start','upgrade','idempotence','rollback','candidate']
    for row,h in zip(steps,[OLD,NEW,NEW,OLD,NEW],strict=True):
        assert row['verified']==191 and row['registered']==1 and row['sourceHash']==h
        assert row['engine']==(ENG if h==NEW else prior.OLD)
        assert row['version']==(V if h==NEW else previous.V)
    old=load(root/'evidence/release-approval-158.json')
    suites=a['suites']
    assert set(suites)==set(old['suites'])|{'launch-159'} and len(suites)==32
    assert sum(s['summary']['tests'] for s in suites.values())==1071
    for k,row in suites.items():
        assert row['file']==dig(root/'tests'/(k+'.mjs')) and sig(row['transcript'])
        counts=row['summary']
        if k in old['suites']:
            assert row['file']==old['suites'][k]['file'] and counts==old['suites'][k]['summary']
        else:
            assert counts['tests']==26
        assert counts['pass']==counts['tests']>0 and not any(counts[k] for k in ('fail','cancelled','skipped','todo'))
    first=a['recovery']
    assert first['suite']=='contract' and first['missing']=='widget-build-159.json' and sig(first['original'])
    assert first['summary']['fail']==1 and first['summary']['pass']+1==suites['contract']['summary']['tests']

def usage(root,u):
    assert u['inventory']==NEW and u['engine']==ENG and u['driver']==dig(root/'tests/usage_159.py')
    assert u['host']==load(root/'evidence/release-approval-159.json')['market']['marketplace']['cli']
    assert u['unchanged'] and u['fixture'] and not u['inference'] and not u['directShell']
    assert u['sandbox']=='workspaceWrite' and u['calls']==5
    assert u['tool']=='playwright' and u['version']=='1.62.1'
    assert str(u['expected'])=='1234' and str(u['revision'])=='1259' and u['exact'] is False
    assert sig(u['browserSha256']) and u['sizes']==[[220,120,'42'],[320,80,'42']]
    assert u['same'] and u['versions']==[1,2,2]
    assert u['values']==[[2],['9','18'],['18','9','18']]
    names = ['one.txt','two words.txt']
    assert len(u['views'])==3
    for v,expected in zip(u['views'],[names,names,[names[1],*names]],strict=True):
        assert v['count']==len(expected)
        assert v['rows']==[[i,value] for i,value in enumerate(expected,1)]

def verify(root=ROOT):
    if not __debug__:
        raise RuntimeError('Run without -O')
    assert root.resolve(strict=True)==root and root.is_dir()
    evidence=root/'evidence'
    assert prior.check(root)=={k for k in RECEIPTS if k=='manifest-158.txt' or k.startswith('prior-158-')}
    assert dig(evidence/'inventory-158.json')==previous.NEW==OLD
    assert NEW==dig(root/'inventory.json') and prior.engine(root)==ENG
    inventory=load(root/'inventory.json')
    assert len(inventory)==191
    for name,value in inventory.items():
        assert dig(root/name)==value
    for name,h in prior.previous(root).items():
        if name in TRACKED or name in ('SHA256SUMS.txt','inventory.json') or name.startswith('plugins/'):
            continue
        assert dig(root/name)==h,name
    assert load(evidence/'release-159.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n) for n in TRACKED},receipts={n:dig(evidence/n) for n in RECEIPTS})
    widget=load(evidence/'widget-build-159.json')
    assert widget==load(evidence/'widget-build-158.json')
    prefix='plugins/native-code-mode/native-releases/'+ENG+'/'
    assert inventory[prefix+widget['emitted']]==widget['sha256']
    assert widget['emittedBytes']==(root/prefix/widget['emitted']).stat().st_size < widget['sourceBytes']
    old_inventory=load(evidence/'inventory-158.json')
    old_prefix='plugins/native-code-mode/native-releases/'+prior.OLD+'/'
    for name in ['native-raw-view.html','native-raw-view.mjs',widget['emitted']]:
        assert inventory[prefix+name]==old_inventory[old_prefix+name]
    assert widget['html']==load(evidence/'arguments-158.json')['render']['widget']
    previous.arguments(root,load(evidence/'arguments-158.json'))
    process(root,load(evidence/'release-approval-159.json'))
    usage(root,load(evidence/'usage-159.json'))
    return inventory

if __name__=='__main__':
    print(V,len(verify()))
