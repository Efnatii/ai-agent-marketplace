"""Offline verification of Native 1.0.9. Evidence from older versions remains separately scoped."""
from pathlib import Path
import json, re
from check_108 import NEW as OLD, OLD as INPUT, sha, digest, load, evidence, visual, images
ROOT=Path(__file__).resolve().parents[1]
NEW='598e0cbacafdcb8ce1a058e8ea89faf61cd7d7afdb18c449070f1c115e44d32b'
RECEIPTS={'architecture-v109.tap','contract-v109.tap'} | {key+'.json' for key in (
    'inventory-108','desktop-images-109','history-109','pages-109','ui-109','stability-109',
    'live-hosts-109','marketplace-local109','history-images-109','helper-integrity-109',
    'client-python-v109','sdk-js-v109','external-transition-109','path-lengths-109',
    'bench-pilot109','bench-transport109','summary-bench-transport109')}
def components(root):
    if not __debug__:raise SystemExit('Нужна проверка с включёнными утверждениями Python')
    assert sha(root/'evidence/inventory-109.json')==NEW and sha(root/'evidence/inventory-108.json')==OLD
    assert sha(root/'evidence/release-109.json')=='78614dbff300dcd5c3cb6e5c83f2270082c66cc2f7f0476745675cd60cbb38cc'
    prior=evidence(root,'inventory-108');current=evidence(root,'inventory-109')
    prev=evidence(root,'release-108')
    assert prev['inventory']==OLD and sha(root/'evidence/installer-107-111.py.txt')==prev['installer']
    old=prev['engine']
    prefix='plugins/native-code-mode/'
    engine,={n.split('/')[3] for n in current if n.startswith(prefix+'native-releases/')}
    assert engine!=old and re.fullmatch(r'native-[a-f0-9]{16}',engine)
    assert len(prior)==len(current)==78 and set(prior)=={n.replace(engine,old) for n in current}
    changed=set()
    for name,h in current.items():
        assert re.fullmatch('[0-9a-f]{64}',h),name
        previous=prior[name.replace(engine,old)]
        if h==previous:continue
        rel=name.removeprefix(prefix)
        changed.add(rel)
    assert changed=={'agent.mjs','server.mjs','plugin.json','.codex-plugin/plugin.json','prepare.py'} | {
        f'native-releases/{engine}/native-{suffix}.mjs' for suffix in ('execution','package-layout','repl-runtime')}
    return engine
def paths(root,engine):
    data=evidence(root,'path-lengths-109')
    exe='plugins/native-code-mode/native-releases/'+engine+'/'
    expected=evidence(root,'inventory-109')[exe+'native-process-job.exe']
    assert data['previous']==OLD and data['current']==NEW and data['helperCheck']==sha(root/'tests/helper_integrity.py')
    assert [(r['length'],r['rc']) for r in data['before']]==[(230,0),(252,0),(253,4294967295),(254,4294967295)]
    assert [r['length']for r in data['after']]==[230,252,253,254,259,290]
    assert all(r['rc']==0 for r in data['after'])
    for r in data['before']+data['after']:
        assert r['sha']==expected and r['error']==bool(r['rc']) and r['output']==('' if r['error'] else '42')
    q=evidence(root,'external-transition-109')
    assert q['policy']=='workspace-read-v1' and q['runs']==2 and q['configStable'] and q['accepted'] and q['source']==NEW
    assert q['previous']==['1.0.8',expected,253] and q['current']==['1.0.9',expected,253]
    assert q['originalErrors']==dict.fromkeys(('python','powershell','bun'),4294967295)
    assert re.fullmatch('[a-f0-9]{64}',q['before']) and q['before']!=q['after']
    h=evidence(root,'helper-integrity-109')
    assert h['accepted'] and h['resolver'] and h['limits']
    cases=('clean','missing','changed','sidecar','hardlink')
    binaries=('native-process-job.exe','native-codex-package.exe')
    assert len(h['rows'])==10 and {(v['case'],v['binary'])for v in h['rows']}=={(c,b)for c in cases for b in binaries}
    for v in h['rows']:
        assert v['sourceUnits']>252>=v['helperUnits'] and v['sha256']==evidence(root,'inventory-109')[exe+v['binary']]
        assert v['unchanged'] and v['bridge']==v['installer']==(v['case']=='clean')
def clients(root):
    py=evidence(root,'client-python-v109')
    js=evidence(root,'sdk-js-v109')
    assert py['ok'] and js['ok'] and js['index']==NEW and py['version']=='1.0.9'
    assert py['entry']==evidence(root,'inventory-109')['plugins/native-code-mode/agent.mjs'] and py['sdk']==sha(root/'evidence/before-115-native_client.py.txt')
    assert py['client']=='1.30.0' and js['vendor']=='1.32.2'
    assert js['test']==sha(root/'tests/javascript_client.mjs')
    for key,fn in [('sdkLock','package-lock.json'),('flow','pipeline.mjs'),('reader','read-stream.mjs'),('client','client.mjs')]:
        original=root/'evidence'/('before-115-'+fn+'.txt') if key in ('flow','client') else root/'examples/javascript'/fn
        assert js[key]==sha(original)
    assert len(py['groups'])==27 and all(r['ok']for r in py['groups'])
    # A and B are independent. The first completed assignment need not belong to A.
    names=[r['name']for r in py['groups']]
    previous=[r['name']for r in evidence(root,'client-python-v107')['groups']]
    parallel={'A assign','B assign'}
    assert sorted(names)==sorted(previous)
    assert [s if s not in parallel else '*' for s in names]==[s if s not in parallel else '*' for s in previous]
    assert js['cases']==evidence(root,'sdk-js-v107')['cases'] and len(js['cases'])==23
    assert js['streams']==evidence(root,'sdk-js-v107')['streams'] and len(js['called'])==7
def rollout(root,engine):
    mp=evidence(root,'marketplace-local109')
    assert mp['accepted'] and mp['unchanged'] and not mp['inference'] and mp['inventory']==NEW
    assert mp['test']==sha(root/'tests/marketplace_install.py') and mp['version']=='1.0.9'
    assert mp['files']==mp['checkedAgain']==77 and mp['calls']==26 and mp['sessions']==2
    assert [s['expected'] for s in mp['steps']]==['A1','A2','B1','A2','B2']
    assert all(s['ok'] and s['values']==[s['expected']]*4 for s in mp['steps'])
    q=evidence(root,'live-hosts-109')
    assert q['accepted'] and q['upgrade'] and q['restored'] and not q['inference']
    assert q['test']==sha(root/'tests/upgrade_hosts.py') and q['configBefore']==q['configAfter']
    assert q['target']==NEW and q['previous']==OLD
    calls=q['calls']; old=evidence(root,'release-108')['engine']
    assert [c['phase'] for c in calls]==['before','continuation','new','return','rollback']
    assert len({c['thread'] for c in calls})==3 and calls[0]['thread']==calls[1]['thread']==calls[3]['thread']
    assert [c['values'] for c in calls]==[[v]*4 for v in ('A1','A2','B1','A2','C1')]
    assert [c['installed'] for c in calls]==['1.0.8','1.0.9','1.0.9','1.0.9','1.0.8']
    assert [c['assigned'] for c in calls]==['108','108','109','108','108']
    assert [c['loaded'] for c in calls]==[old,old,engine,old,old]
    current={s['kind']:s['html'] for s in evidence(root,'history-images-109')['cases']}
    current['native']=evidence(root,'stability-109')['sha256']
    assert all(c['views']==current for c in calls)
def measured(root,engine):
    import benchmark_report,contextlib,io
    assert benchmark_report.BASE==root
    pilot=evidence(root,'bench-pilot109')
    series=evidence(root,'bench-transport109')
    for data,blocks in ((pilot,1),(series,10)):
        assert data['complete'] and not data['auth'] and not data['inference'] and data['provider']=='loopback'
        assert data['version']=='1.0.9' and data['engine']==engine and data['failures']==0
        assert len(data['cases'])==6*blocks and data['pinned']['blocks']==blocks
        assert len({s['tid']for s in data['cases']})==len(data['cases'])
        for item in data['cases']:
            assert not item.get('failure') and [t['state']for t in item['results']]==['cold','warm']
            assert all(t['ok']for t in item['results'])
    assert dict(pilot['pinned'],blocks=10)==series['pinned']
    assert set(x['tid']for x in pilot['cases']).isdisjoint(x['tid']for x in series['cases'])
    # Recalculate rather than trusting flags in the reported summary.
    summary=evidence(root,'summary-bench-transport109')
    assert summary['complete'] and not summary['failures']
    with contextlib.redirect_stdout(io.StringIO()):
        benchmark_report.measure('transport109')
    for name,case in summary['matrix'].items():
        print('1.0.9 ·',{'short':'Один вызов','bundle':'Четыре чтения и зависимый запрос'}[name])
        for key,route in [('vsDirect','Последовательно'),('vsParallel','Параллельно')]:
            m=case[key]
            print(f"  {route} · {m['pairs']} пар · выигрыш {m['gain']*100:+.2f}% · порог пройден {'да' if m['speed'] else 'нет'}")
def verify(root):
    engine=components(root)
    release=evidence(root,'release-109')
    assert release['engine']==engine and release['version']=='1.0.9' and release['installer']==sha(root/'evidence/installer-107-111.py.txt')
    assert release['inventory']==NEW and release['previous']==OLD and release['sourceInventory']==INPUT
    assert set(release['receipts'])==RECEIPTS
    for f,h in release['receipts'].items():assert sha(root/'evidence'/f)==h,f
    for name,n in (('architecture',12),('contract',10)):
        tap=(root/'evidence'/(name+'-v109.tap')).read_text('utf8')
        assert len(re.findall('^ok ',tap,re.M))==n
        for k,count in [('tests',n),('pass',n),('fail',0),('skipped',0),('cancelled',0)]:
            assert re.search('^# '+k+' '+str(count)+'$',tap,re.M)
    paths(root,engine)
    clients(root)
    rollout(root,engine)
    images(root,engine,'109',NEW)
    visual(root,'109',NEW,'1.0.9')
    measured(root,engine)
    print('1.0.9 · Шесть длин путей, два клиента MCP, 50 сценариев SDK, 22 проверки архитектуры и протокола.')
    print('1.0.9 · Каталог, два независимых чата, продолжение, обновление, откат и просмотр двух изображений.')
if __name__=='__main__': verify(ROOT)
