"""Проверяет именно 1.0.14. Работа без сети, вывода ключей и доступа к профилю."""
from pathlib import Path
import hashlib,json,sys
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'verification'))
from compare_114 import NEW,OLD,ENGINES,check as compare,read
VERSION='1.0.14'
ENGINE=ENGINES[1]
RECEIPTS={k+'.json' for k in (
 'inventory-113','choice-114','comparison-114','correlation-114','desktop-114','desktop-pairs-114','errors-114',
 'images-114','line-edits-114','marketplace-local114','matrix-114','preview-114','reader-114','restricted-114',
 'roles-114','series-e7-114','series-kns-114','stable-114','suites-114','transaction-114','widget-build'
)}|{'widget-114.tap'}
def hashfile(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def payload():
    manifest=read('release-114.json')
    assert manifest['inventory']==NEW and manifest['version']==VERSION and manifest['engine']==ENGINE
    assert hashfile(ROOT/'inventory.json')==NEW and hashfile(ROOT/'evidence/inventory-113.json')==manifest['previous']==OLD
    assert manifest['installer']==hashfile(ROOT/'install.py')
    assert set(manifest['receipts'])==RECEIPTS
    assert all(hashfile(ROOT/'evidence'/k)==v for k,v in manifest['receipts'].items())
    inv=json.loads((ROOT/'inventory.json').read_bytes())
    assert len(inv)==89 and sum(k.startswith('plugins/')for k in inv)==88
    for k,v in inv.items():
        p=ROOT/k
        assert p.resolve(strict=True).is_relative_to(ROOT) and hashfile(p)==v,k
    assert json.loads((ROOT/'plugins/native-code-mode/plugin.json').read_bytes())['version']==VERSION
    build=read('widget-build.json')
    assert inv['plugins/native-code-mode/native-releases/'+ENGINE+'/'+build['emitted']]==build['sha256']
    m=read('marketplace-local114.json')
    assert m['test']==hashfile(ROOT/'tests/marketplace_install.py') and m['accepted'] and m['unchanged']
    assert m['version']==VERSION and m['inventory']==NEW and m['calls']==26 and m['sessions']==2
    assert m['checkedAgain']==m['files']==88 and all(x['exit']==0 for x in m['flight'])
    assert all(s['ok']and len(s['values'])==4 for s in m['steps'])
    t=read('transaction-114.json')
    assert t['inventory']==NEW and t['complete']
    assert [v['action'] for v in t['progress']]==['start','upgrade','idempotence','rollback','candidate']
    assert [v['verified'] for v in t['progress']]==[87,89,89,87,89]
    assert [v['engine'] for v in t['progress']]==[ENGINES[n]for n in (0,1,1,0,1)]
    z=read('suites-114.json')
    assert z['passed'] and z['inventory']==NEW and len(z['suite'])==7
    for v in z['suite'].values():
        s=v['summary']
        assert v['ok'] and s['pass']==s['tests'] and not s['skipped'] and not s['fail']
    assert sum(v['summary']['pass'] for v in z['suite'].values())==86
    tap=(ROOT/'evidence/widget-114.tap').read_text('utf-8')
    assert 'pass 16' in tap and 'fail 0' in tap

def audit():
    chosen=read('choice-114.json')
    assert chosen['exposed']==24 and len(chosen['attempts'])==8
    for t in chosen['attempts'][-2:]:
        assert set(t['next'])=={'mcp__kompas3d__kompas3d_search_sdk','mcp__kompas3d__kompas3d_search_catalog'}
        assert t['model'].endswith(':free') and t['cost']==0 and t['http']==200
    c=chosen['chain']
    assert c['match'] and c['pages']==6 and c['verified']['first']==0
    assert [r['count']for r in c['queries']if r['success']]==[4,3]
    assert c['verified']['checksum']=='ee28fcc39aac3c6509387a1d06ee037a8cd241e6dd224789dff160afc717f345'
    assert c['verified']['fields']==read('series-kns-114.json')['observations'][0]['turns'][0]['verified']
    first=None
    for mode in ('restricted','roles'):
        r=read(mode+'-114.json')
        assert r['ok'] and r['linked'] and r['version']==VERSION and r['inventory']==NEW and r['engine']==ENGINE
        assert r['unchanged'] and r['mainUnchanged'] and r['grants']==0 and not r['inference']
        assert r['skill']==hashfile(ROOT/'plugins/native-code-mode/skills/native-execution/SKILL.md')
        assert len(r['roles'])==len(r['tests'])==3 and len(r['archived'])==2
        if mode=='roles': assert r['matchesReceiver'] and not r['issues']
        a,b,c=r['roles']
        assert a['id']==c['id']!=b['id']
        for item,test in zip(r['roles'],r['tests']):
            if first is None:first=item['schemas']
            assert item['schemas']==first and not item['compared']
            assert len(first)==14 and sum(x['count'] for x in first.values())==196
            assert item['versions']==[dict(active=ENGINE,installed=ENGINE)]
            o=test['observation']
            assert test['ok'] and test['name']==item['role'] and all(o['found']+o['ok'])
            assert sum(v['callable']for v in o['counts'].values())==sum(v['total']for v in o['counts'].values())==183
            assert len(o['observed'])==12
            expected=Counter(verified=8,permission=4) if mode=='restricted' else Counter(verified=8,status_received=2,offline_status=2)
            assert Counter(v['outcome']for v in o['observed'])==expected
    events=read('correlation-114.json')['events']
    assert len(events)==36 and sum(e['child'] for e in events)==12
    assert all(e['status']=='completed' for e in events)
    for server,present in [('native_js',True),('kompas3d',False),('imagegen',False)]:
        rows=[e for e in events if e['server']==server]
        assert len(rows)==3 and all(x['parent']==present for x in rows)
        if present:assert all(x['sessionTime']['queued_ms']>=0 for x in rows)

def visual():
    tests=read('desktop-114.json')
    assert len({x['app'] for x in tests.values()})==1
    for kind,row in tests.items():
        assert row['inventory']==NEW and row['engine']==ENGINE and row['separateDesktop'] and not row['focused']
        assert row['images']
        if kind!='input':
            assert row['peak']==row['mounts']==1 and row['unchanged'] and row['restored'] and not row['inference']
    for k in ['errors','timeout']:
        first,second=tests[k]['cases'][:2]
        assert first['ok'] and first['hasFrame'] and first['parts'][0]['error']
        assert first['parts'][1]=={'firstFailureRead':True,'viewError':False} and not second['red']
    assert tests['timeout']['cases'][0]['parts'][0]['state']=='timeout'
    cases=tests['errors']['cases']
    assert len(cases)==9 and [x['n']for x in cases if x.get('red')]==[2,3,5]
    assert [x['state']for x in cases[6]['parts']]==['running','completed']
    assert cases[7]['parts'][-1]==dict(total=51048,pages=2,exact=True)
    assert cases[8]['fields']==['Код · python','Вывод · json']
    a,b,page=tests['details']['cases']
    assert (a['parentExit'],a['childExit'],b['rgExit'],b['childWorkingDirectory'])==(0,7,0,False)
    assert page['controls']==[1,1] and page['ranges']==['1–32 768 из 51 048 байт','32 769–51 048 из 51 048 байт']
    visits=tests['scroll']['visits']
    assert len(visits)==5 and all(t['firstHeight']==228 and t['heightDelta']==0 for t in visits)
    assert all(v['readerDelta']==0 and v['scroll']==212 for v in visits[1:])
    assert [v['topDelta']for v in visits[1:]]==[37,0,0,0]
    assert tests['scroll']['raceBefore']['stale']==[402,330]
    a=read('stable-114.json')
    assert a['version']==VERSION and a['rel']==ENGINE and not a['errors'] and not a['frameRace']['stale']
    assert len(a['observations'])==17 and all(t['stable'] for t in a['observations']) and a['idle']['sizeChanges']==0
    assert a['frameRace']['parentDelta']==37 and a['frameRace']['heightDelta']==0
    typing=tests['input']['visits']
    assert [v['scene']for v in typing]==['speed1','speed280']*2
    assert all(len(v['frameMs'])==33 and v['visible']==1 for v in typing)
    rr=read('reader-114.json')
    assert rr['oldHash']==rr['modHash'] and rr['size']>5_400_000_000 and rr['inventory']==NEW
    assert len(rr['rounds'])==3 and all(x['identity']and len(x['values'])==20 for x in rr['rounds'])
    ed=read('line-edits-114.json')
    assert ed['ok'] and not ed['failures'] and ed['engine']==ENGINE and len(ed['cases'])==39
    m=read('matrix-114.json')
    assert m['engine']==ENGINE and len(m['cases'])==82 and not m['errors']
    err=read('errors-114.json')
    assert err['success'] and err['version']==VERSION and len(err['observations'])==5 and not err['errors']
    assert a['sha256']==err['resourceSha256']==m['widget']==read('widget-build.json')['html']
    images=read('images-114.json')
    assert images['ok'] and not images['errors'] and len(images['cases'])==4 and all(c['ok']for c in images['cases'])
    f=read('preview-114.json')
    assert f['engine']==ENGINE and len(f['frames'])==2400 and len({row[6] for row in f['frames']})==f['pictures']==1236
    assert f['accepted'] and not(f['external']or f['errors']or f['failures'])

def verify():
    if not __debug__: raise RuntimeError('Выполните проверку без -O.')
    payload(); audit(); visual()
    measured=compare()
    assert measured==read('comparison-114.json')
    assert measured['desktop']['thresholds'] and not any(measured[v]['speedup'] for v in ('kns','e7'))
    print('1.0.14 · файлы, установка, откат, две политики доступа, три роли и проверка интерфейса подтверждены.')
    print('Воспроизведены расчёты по 60 парам. Ускорение подтверждено в локальном сравнении Desktop.')
if __name__=='__main__':verify()
