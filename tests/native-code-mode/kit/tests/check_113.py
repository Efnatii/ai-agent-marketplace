"""Check 1.0.13 on its own inventory, stock desktop sessions and performance measurements."""
from pathlib import Path
import re,sys
sys.dont_write_bytecode=True
from check_109 import sha,evidence,load
from snapshot117 import prior
from check_111 import measured,screen
ROOT=Path(__file__).resolve().parents[1]
NEW='c388a891f03bf9bd721db1bc58f27d97b406660bf49be4fc960f31577a787ca3'
OLD='dbadce4cef568e0056ca48fded26f4234a4a5d0a29e68c06f9dafe77d698f8e9'
ENGINE='native-dcd223eca258f203'
VERSION='1.0.13'
RECEIPTS={s+'.json' for s in (
 'suites-113','imports-113','continuations-113','update-113','marketplace-local113',
 'matrix-edits-113','line-edits-113','desktop-edits-113','errors-113','stability-113',
 'history-images-113','preview-113','ui-113','typing-113','desktop-images-113',
 'bench-pilot113','bench-transport113','summary-bench-transport113',
 'receiver-112','runtime-112-installed','continuity-111','projects-111','language-111'
)}|{'receipt-widget-113.tap'}

def components(root):
    continuity=evidence(root,'continuity-111')
    projects=evidence(root,'projects-111')
    languages=evidence(root,'language-111')
    assert continuity['inventory']==projects['inventory']==languages['inventory']==sha(root/'evidence/inventory-111.json')
    assert continuity['node']['pairs']==20 and continuity['node']['writeDenied']==continuity['node']['readAllowed']==40
    assert continuity['profiles']['actualShellCases']==6 and continuity['profiles']['registryDenied']
    assert projects['passed'] and projects['intact'] and languages['asked']==languages['matched']==4
    receiver=evidence(root,'receiver-112')
    assert receiver['inventory']==evidence(root,'runtime-112-installed')['inventory']==OLD
    assert receiver['installed']['complete'] and receiver['policyUnchanged'] and receiver['visibleSkill']
    assert [a['role'] for a in receiver['roles']]==['new','child','continued']
    assert all(a['schemaEqual'] and 'native_js' in a['invoked'] for a in receiver['roles'])
    plugin=root/'plugins/native-code-mode'
    prefix='plugins/native-code-mode/native-releases/'+ENGINE+'/'
    pinned=evidence(root,'inventory-113')
    tests=root/'tests'
    graph=evidence(root,'imports-113')
    assert set(graph)=={p[len(prefix):] for p in pinned if p.startswith(prefix) and p.endswith('.mjs')}
    assert 'native-node-input.mjs' in graph['native-repl-bridge.mjs']
    assert not graph['native-node-input.mjs']
    suites=evidence(root,'suites-113')
    assert suites['inventory']==NEW and suites['passed']
    expect={'architecture':12,'contract':10,'node-input':27,'source-edits':12,'lifecycle':10,'continuations':8}
    assert set(suites['suite'])==set(expect)
    for name,n in expect.items():
        d=suites['suite'][name]
        assert d['ok'] and len(d['cases'])==n and d['file']==sha(prior('tests/'+name+'.mjs'))
        assert d['summary']==dict(tests=n,**{'pass':n},fail=0,cancelled=0,skipped=0,todo=0)
    old=evidence(root,'inventory-112')
    current=pinned
    def library(inv):
        return {k.rsplit('/',1)[1]:h for k,h in inv.items() if '/native-releases/' in k and k.endswith(('.mjs','.html'))}
    before,after=library(old),library(current)
    assert before.keys()==after.keys()
    assert {k for k in before if before[k]!=after[k]}=={'native-code-mode-chat-records.mjs','native-latest-view.mjs','native-raw-view.html'}
    r=evidence(root,'continuations-113')
    a,b,c=[r[n]for n in ('before','restored','fresh')]
    assert a['source']==b['source']!=c['source'] and a['threadDigest']==b['threadDigest']!=c['threadDigest']
    assert a['inventory']==OLD and b['inventory']==c['inventory']==NEW
    assert a['opened']==4 and a['answer'] is None and r['preserved']
    assert a['calls']==b['calls']==c['calls']==5 and all(z['opened']==5 and z['answer']=='50' and z['last']=='Вывести итог' for z in (b,c))
    assert all(z=='thread_settings_applied' for z in r['appended'])
    assert len(r['namedWait'])==2 and all((z['nativeTabs'],z['declinedBeforeMcp'],z['originalCalls'])==(2,1,3) for z in r['namedWait'])
    assert len(r['scenarios'])==55 and sum(t['count'] for t in r['scenarios'].values())==245
    assert sum(t['finished'] for t in r['scenarios'].values())==r['states']['completed']==223 and r['states']['failed']==22
    up=evidence(root,'update-113')
    assert up['before']['sourceHash']==OLD and up['after']['sourceHash']==NEW
    assert up['after']['verified']==87 and up['after']['entryHash']==pinned['plugins/native-code-mode/server.mjs']
    assert up['installer']==sha(root/'evidence/installer-114.py.txt') and up['cacheCases']==10 and up['cacheCheck']==sha(tests/'same_version.py')
    assert up['rollback']['restored'] and up['rollback']['savedRuntimes'] and up['configurationRestored'] and up['reinstalled']
    mp=evidence(root,'marketplace-local113')
    assert mp['version']==VERSION and mp['inventory']==NEW and mp['test']==sha(tests/'marketplace_install.py')
    assert mp['accepted'] and mp['files']==mp['checkedAgain']==86 and mp['sessions']==2 and mp['calls']==26
    assert mp['unchanged'] and not mp['inference'] and all(x['ok'] for x in mp['steps']) and len(mp['steps'])==5
    print('В обоих чатах видны 5 из 5 вызовов и результат 50. Установка, откат и два продолженных чата проверены.')

def visual(root):
    tap=(root/'evidence/receipt-widget-113.tap').read_text('utf8')
    assert len(re.findall('^ok ',tap,re.M))==16 and re.search('^# pass 16$',tap,re.M)
    assert all(re.search('^# '+k+' 0$',tap,re.M) for k in ('fail','cancelled','skipped','todo'))
    exe=evidence(root,'line-edits-113')
    assert exe['engine']==ENGINE and exe['server']==evidence(root,'inventory-113')['plugins/native-code-mode/agent.mjs']
    assert exe['ok'] and not exe['failures'] and len(exe['cases'])==39 and exe['test']==sha(root/'tests/line_edits.py')
    m=evidence(root,'matrix-edits-113')
    assert m['engine']==ENGINE and len(m['cases'])==82 and not m['errors']
    assert all(x['ok'] and x['copiedExact'] for x in m['cases'])
    desk=evidence(root,'desktop-edits-113')
    assert desk['inventory']==NEW and len(desk['cases'])==15
    assert sum(x['opened'] for x in desk['cases'].values())==70
    assert all(x['opened']==len(x['tabs']) and x['guard'] and x['proof'] for x in desk['cases'].values())
    failures=evidence(root,'errors-113')
    assert failures['version']==VERSION and failures['success'] and not failures['errors']
    assert m['widget']==failures['resourceSha256']==evidence(root,'stability-113')['sha256']
    observed=failures['observations']
    assert [x['errorFields'] for x in observed]==[0,1,1,2,1]
    assert all(x['tabs'][-1]['selected'] and x['tabs'][-1]['color']=='rgb(245, 141, 151)' for x in observed[1:])
    assert 'Код завершения: 7.' in observed[4]['content']
    preview=evidence(root,'preview-113')
    assert preview['engine']==ENGINE and preview['total']==2400 and preview['pictures']==1236
    assert not any(preview[k] for k in ('failures','errors','external'))
    assert evidence(root,'ui-113')['sourceInventory']==NEW
    screen(root,'113',NEW,ENGINE)
    print('1.0.13 · Отдельно проверены 15 видов правок, 70 вкладок в App и 82 варианта в браузере.')

def verify(root=ROOT):
    if not __debug__:raise SystemExit('Запустите Python без -O')
    assert root==ROOT and sha(root/'evidence/inventory-113.json')==NEW and sha(root/'evidence/inventory-112.json')==OLD
    inv=evidence(root,'inventory-113')
    assert len(inv)==87 and 'plugins/native-code-mode/plugin.json' in inv
    assert any('/'+ENGINE+'/' in name for name in inv)
    release=evidence(root,'release-113')
    assert release['version']==VERSION and release['inventory']==NEW and release['engine']==ENGINE and release['previous']==OLD
    assert release['installer']==sha(root/'evidence/installer-114.py.txt') and set(release['receipts'])==RECEIPTS
    assert all(sha(root/'evidence'/k)==d for k,d in release['receipts'].items())
    components(root)
    visual(root)
    measured(root,ENGINE,'113',VERSION)
if __name__=='__main__':verify()
