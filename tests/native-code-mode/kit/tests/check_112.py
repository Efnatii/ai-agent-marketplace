"""Check the shipped input rounds, widgets, actual client captures and paired measurements."""
from pathlib import Path
import re,sys
sys.dont_write_bytecode=True
from check_109 import sha,evidence,load
from snapshot117 import prior
from check_111 import measured,screen
ROOT=Path(__file__).resolve().parents[1]
NEW='dbadce4cef568e0056ca48fded26f4234a4a5d0a29e68c06f9dafe77d698f8e9'
OLD='ca09531572f1ae2efe3b77a968ffb832deed0a9d72a337b2f79d2ff814f3cabd'
ENGINE='native-76e8841b71987dad'
VERSION='1.0.12'
RECEIPTS={s+'.json' for s in (
 'suites-112','imports-112','node-rounds-112','update-112','marketplace-local112',
 'matrix-edits-112','line-edits-112','desktop-edits-112','errors-112','stability-112',
 'history-images-112','preview-112','ui-112','typing-112','desktop-images-112',
 'bench-pilot112','bench-transport112','summary-bench-transport112'
)}|{'receipt-widget-112.tap'}

def components(root):
    inv=evidence(root,'inventory-112')
    prefix='plugins/native-code-mode/native-releases/'+ENGINE+'/'
    tests=root/'tests'
    graph=evidence(root,'imports-112')
    assert set(graph)=={k[len(prefix):] for k in inv if k.startswith(prefix) and k.endswith('.mjs')}
    assert 'native-node-input.mjs' in graph['native-repl-bridge.mjs']
    assert not graph['native-node-input.mjs']
    suites=evidence(root,'suites-112')
    assert suites['inventory']==NEW and suites['passed']
    expect={'architecture':12,'contract':10,'node-input':27,'source-edits':12}
    assert set(suites['suite'])==set(expect)
    for name,n in expect.items():
        d=suites['suite'][name]
        assert d['ok'] and len(d['cases'])==n and d['file']==sha(prior('tests/'+name+'.mjs'))
        assert d['summary']==dict(tests=n,**{'pass':n},fail=0,cancelled=0,skipped=0,todo=0)
    r=evidence(root,'node-rounds-112')
    assert r['version']==VERSION and r['engine']==ENGINE and r['traceComplete'] and r['configIntact']
    assert not r['inference'] and r['started']==r['terminal']==14 and r['wireCalls']==25 and r['continuations']==11
    assert r['rejectedOrFailed']==2 and [i for i,x in enumerate(r['statuses']) if x!='completed']==[3,9]
    assert len(r['statuses'])==14 and r['statuses'][3]==r['statuses'][9]=='failed'
    assert r['values']==['21','42','42','revision conflict','24','21','1','42','1 21','expected-112','fixed-112','worker-1','worker-2','history']
    assert set(r['source'])==set(graph) and all(inv[prefix+k]==h for k,h in r['source'].items())
    up=evidence(root,'update-112')
    assert up['before']['sourceHash']==OLD and up['after']['sourceHash']==NEW
    assert up['after']['verified']==87 and up['after']['entryHash']==inv['plugins/native-code-mode/server.mjs']
    assert up['installer']==sha(root/'evidence/installer-114.py.txt') and up['cacheCases']==10 and up['cacheCheck']==sha(tests/'same_version.py')
    assert up['rollback']['restored'] and up['rollback']['savedRuntimes'] and up['configurationRestored'] and up['reinstalled']
    mp=evidence(root,'marketplace-local112')
    assert mp['version']==VERSION and mp['inventory']==NEW and mp['test']==sha(tests/'marketplace_install.py')
    assert mp['accepted'] and mp['files']==mp['checkedAgain']==86 and mp['sessions']==2 and mp['calls']==26
    assert mp['unchanged'] and not mp['inference'] and all(x['ok'] for x in mp['steps']) and len(mp['steps'])==5
    print('Node · 14 вызовов, 11 продолжений, 2 ожидаемых отказа. Установка, откат и два продолженных чата проверены.')

def visual(root):
    tap=(root/'evidence/receipt-widget-112.tap').read_text('utf8')
    assert len(re.findall('^ok ',tap,re.M))==16 and re.search('^# pass 16$',tap,re.M)
    assert all(re.search('^# '+k+' 0$',tap,re.M) for k in ('fail','cancelled','skipped','todo'))
    exe=evidence(root,'line-edits-112')
    assert exe['engine']==ENGINE and exe['server']==evidence(root,'inventory-112')['plugins/native-code-mode/agent.mjs']
    assert exe['ok'] and not exe['failures'] and len(exe['cases'])==39 and exe['test']==sha(root/'tests/line_edits.py')
    m=evidence(root,'matrix-edits-112')
    assert m['engine']==ENGINE and len(m['cases'])==82 and not m['errors']
    assert all(x['ok'] and x['copiedExact'] for x in m['cases'])
    desk=evidence(root,'desktop-edits-112')
    assert desk['inventory']==NEW and len(desk['cases'])==15
    assert sum(x['opened'] for x in desk['cases'].values())==70
    assert all(x['opened']==len(x['tabs']) and x['guard'] and x['proof'] for x in desk['cases'].values())
    failures=evidence(root,'errors-112')
    assert failures['version']==VERSION and failures['success'] and not failures['errors']
    assert m['widget']==failures['resourceSha256']==evidence(root,'stability-112')['sha256']
    observed=failures['observations']
    assert [x['errorFields'] for x in observed]==[0,1,1,2,1]
    assert all(x['tabs'][-1]['selected'] and x['tabs'][-1]['color']=='rgb(245, 141, 151)' for x in observed[1:])
    assert 'Код завершения: 7.' in observed[4]['content']
    preview=evidence(root,'preview-112')
    assert preview['engine']==ENGINE and preview['total']==2400 and preview['pictures']==1236
    assert not any(preview[k] for k in ('failures','errors','external'))
    assert evidence(root,'ui-112')['sourceInventory']==OLD
    screen(root,'112',NEW,ENGINE)
    print('1.0.12 · Отдельно проверены 15 видов правок, 70 вкладок в App и 82 варианта в браузере.')

def verify(root=ROOT):
    if not __debug__:raise SystemExit('Запустите Python без -O')
    assert root==ROOT and sha(root/'evidence/inventory-112.json')==NEW and sha(root/'evidence/inventory-111.json')==OLD
    inv=evidence(root,'inventory-112')
    assert len(inv)==87 and all(re.fullmatch('[a-f0-9]{64}',v) for v in inv.values())
    release=evidence(root,'release-112')
    assert release['version']==VERSION and release['inventory']==NEW and release['engine']==ENGINE and release['previous']==OLD
    assert release['installer']==sha(root/'evidence/installer-114.py.txt') and set(release['receipts'])==RECEIPTS
    assert all(sha(root/'evidence'/k)==d for k,d in release['receipts'].items())
    components(root)
    visual(root)
    measured(root,ENGINE,'112',VERSION)
if __name__=='__main__':verify()
