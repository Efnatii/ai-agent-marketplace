"""Проверка дистрибутива Native 1.0.15, наблюдений и пересчёта сравнений."""
from pathlib import Path
import sys
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path[:0]=[str(ROOT/'verification'),str(ROOT/'tests')]
from snapshot117 import prior
from compare_115 import OLD,NEW,ENGINE,read,sha,check
from benchmark_report import measure

VERSION='1.0.15'
RECEIPTS={key+'.json' for key in (
    'inventory-114','performance-115','functional-115','comparison-115','visual-115','widget-build',
    'preview-115','marketplace-local115','guide-v115b','bench-v115','summary-bench-v115',
    'desktop-pairs-115','desktop-115','desktop-long-115','desktop-limitations-115'
)}
TRACKED={
    'install.py','tests/check_115.py','tests/benchmark_report.py','tests/benchmark.py','tests/local_host.py',
    'tests/marketplace_install.py','tests/warm_115.py','tests/startup_115.py','tests/session_client.py',
    'tests/efficiency.mjs','tests/windowed-json.mjs','tests/guide_check.py','tests/widget_stability.mjs',
    'verification/compare_115.py','tests/edit-widget.mjs','examples/native_client.py',
    'examples/javascript/client.mjs','examples/javascript/pipeline.mjs',
    'docs/release-1.0.15.md','docs/architecture.md','docs/clients.md','docs/benchmarks.md',
    'docs/acceptance.md','docs/install.md','docs/testing.md'
}

def inventory():
    meta=read('release-115.json')
    evidence=ROOT/'evidence'
    assert meta['version']==VERSION and meta['engine']==ENGINE and meta['previous']==OLD and meta['inventory']==NEW
    assert set(meta['receipts'])==RECEIPTS and set(meta['files'])==TRACKED
    for name,digest in meta['receipts'].items():
        assert sha(evidence/name)==digest,name
    for name,digest in meta['files'].items():
        archived=(name.startswith('docs/') and 'release-' not in name) or name in ('tests/check_115.py','verification/compare_115.py')
        checked=evidence/('before-116-'+Path(name).name+'.txt') if archived else ROOT/name
        if name in ('install.py','examples/native_client.py','examples/javascript/pipeline.mjs'):
            checked=evidence/('before-117-'+Path(name).name+'.txt')
        assert sha(checked)==digest,name
    files=read('inventory-115.json')
    assert sha(evidence/'inventory-115.json')==NEW and len(files)==91
    assert all(f.startswith(('plugins/native-code-mode/','.agents/plugins/')) for f in files)
    assert any('/native-releases/'+ENGINE+'/' in f for f in files)
    plugin={k.removeprefix('plugins/native-code-mode/'):v for k,v in files.items() if k.startswith('plugins/native-code-mode/')}
    assert sum(k.startswith('plugins/native-code-mode/') for k in files)==90
    app=read('marketplace-local115.json')
    assert app['accepted'] and app['unchanged'] and app['source']=='local marketplace' and app['inference'] is False
    assert app['version']==VERSION and app['inventory']==NEW and app['files']==app['checkedAgain']==90
    assert app['test']==sha(ROOT/'tests/marketplace_install.py')
    assert app['sessions']==2 and app['calls']>=20 and app['skills'] and set(app['skills'])=={1}
    assert [s['kind'] for s in app['steps']]==['new','in-place','new','resumed','resumed']
    assert all(s['ok'] and s['values']==[s['expected']]*4 for s in app['steps'])
    guide=read('guide-v115b.json')
    assert guide['ok'] and len(guide['cases'])==4 and all(d['checked'] for d in guide['cases'])
    assert guide['test']==sha(ROOT/'tests/guide_check.py')
    return plugin

def contracts(plugin):
    f=read('functional-115.json')
    assert f['inventory']==NEW and len(f['series'])==14 and all(t['exit']==0 for t in f['series'].values())
    assert len(f['suites'])==8
    passed=0
    for n,s in f['suites'].items():
        assert s['file']==sha(prior('tests/'+n+'.mjs')),n
        assert s['ok'] and s['summary']['pass']==s['summary']['tests']==len(s['cases']) and not s['summary']['fail']
        passed+=s['summary']['pass']
    assert passed==97
    tr=f['transaction']
    assert [v['action']for v in tr]==['start','upgrade','idempotence','rollback','candidate']
    assert all(v['registered']==1 for v in tr)
    assert [v['verified']for v in tr]==[89,91,91,89,91]
    assert [v['version'] for v in tr]==['1.0.14',VERSION,VERSION,'1.0.14',VERSION]
    app=f['acceptance']
    assert app['ok']and len(app['apps'])==2 and len({t['signature']for t in app['apps']})==1
    for c,widgets in zip(app['apps'],[True,False],strict=True):
        caps=c['capabilities']
        assert c['tools']==16 and c['oldBytes']==30557 and c['newBytes']==27917
        assert c['native'].endswith(ENGINE) and caps['widgets']==widgets and caps['maxWaitMs']==15000
        assert caps['sessionIdleSeconds']==300 and caps['permissions']=='workspace-read-v1'
        assert set(caps['routes'])=={'node','python','powershell','bun'}
        assert c['media']==1 and c['revisions'][1]['code']==c['revisions'][2]['code']
        assert c['timing']['admission_ms']>=0 and c['timing']['dispatch']=='dispatched'
        assert len(c['ps1'])==4 and all(e['exit'] and e['stderr']['bytes']>0 for e in c['ps1'])
        assert {e['category'] for e in c['ps1']}=={'powershell_registry_access','powershell_authorization_check'}
    roles=f['roles']
    assert roles['engine']==ENGINE and roles['inference'] is False
    assert roles['installedSkill']==plugin['skills/native-execution/SKILL.md']
    assert [a['role'] for a in roles['profiles']]==['new','child','continued']
    assert all(len(a['nativeTools'])==16 and a['nativeTools']==roles['profiles'][0]['nativeTools'] for a in roles['profiles'])
    assert len(roles['checks'])==4 and all(s['ok'] and s['values']==[s['expected']]*3 for s in roles['checks'])
    assert all(x['languages']==['python','powershell','bun'] for x in roles['checks'])
    assert len(f['edits'])==7 and sum(len(a['tools']) for a in f['edits'])==13
    assert f['order']['114']['source']==f['order']['115']['source']
    for release,expected in [('114',2),('115',20)]:
        rows=f['order'][release]['cases']
        assert len(rows)==40 and all(x['valid'] for x in rows)
        for mode in ['chained','concurrent']:
            group=[x for x in rows if x['mode']==mode]
            assert sorted(x['round'] for x in group)==list(range(20))
            assert sum(x['observed']==[0,1,2,3] for x in group)==(20 if mode=='chained' else expected)
    assert f['archive']['ok'] and [z['i'] for z in f['archive']['reads'] if z['ok']]==[1,32,63,64,65,96,128]
    assert sum(f['opens']['114'].values())==180 and sum(f['opens']['115'].values())==3
    assert len(f['replay'])==61 and all(r['correct']for r in f['replay'])
    assert len(f['pages'])==31 and all(x['valid']for x in f['pages'])
    assert len(f['wire'])==4 and all(x['n']==32 and x['ok']for x in f['wire'])
    assert f['transfer']['checkedSum']==1999000 and f['transfer']['conflictRejected']
    assert [x['ok'] for x in f['transfer']['steps']].count(False)==1
    assert sum(x['ok'] for x in f['transfer']['steps'] if x['name'].startswith('write-'))==1
    assert len(f['register']['cases'])==11 and all(x['correct'] for x in f['register']['cases'])
    assert f['register']['fullRuleChars']==358 and f['register']['parts']==11
    assert len(f['guards'])==7 and all(x['ok']for x in f['guards'])
    for variant,rows in f['followups'].items():
        assert len(rows['direct'])==20 and len(rows['named'])==len(rows['automatic'])==35
        assert all(t['state']=='completed' for events in rows.values()for t in events if t['action']=='next')
        if variant=='headless':
            assert max(t['response']for seq in rows.values()for t in seq if t['action']=='next')<1800

def visuals(plugin):
    v=read('visual-115.json')
    built=read('widget-build.json')
    assert plugin['native-releases/'+ENGINE+'/'+built['emitted']]==built['sha256']
    assert v['inventory']==NEW and v['widget']==built['html']
    window=v['window']
    assert window['passed'] and window['engine']==ENGINE and not(window['requests'] or window['errors'])
    assert window['html']==v['widget']and len(window['cases'])==6
    assert {(x['width'],x['count'])for x in window['cases']}=={(w,n)for w in (360,736,1060)for n in (1300,2600)}
    for page in window['cases']:
        assert len(page['points'])==10
        for s in page['points']:
            assert not(s['overflow'] or s['changes'] or s['htmlNodes'])and s['controls']==1
            if s['position']=='close':
                assert s['chunks']==0
            else:
                assert s['identical'] and s['nodes']<3500 and s['visible']>0 and s['chunks']>0
                assert s['height']==page['points'][0]['height'] and s['lines']==page['count']+2
    stability=v['stability']
    assert stability['sha256']==v['widget'] and not stability['errors']
    assert len(stability['observations'])==17 and all(x['stable']for x in stability['observations'])
    assert len(stability['actions'])==4 and stability['idle']['sizeChanges']==0
    assert not stability['frameRace']['stale']and stability['frameRace']['heightDelta']==0
    assert len(v['matrix'])==82 and all(x['ok']for x in v['matrix'])
    assert len(v['edits'])==39 and len(v['images'])==4 and all(x['ok']for x in v['images'])
    assert [o['selectedErrors']for o in v['live']]==[0,1,1,1,1] and all(o['empty']==0 for o in v['live'])
    for key,total in [('114',13501),('115',453)]:
        values=[x for x in v['json'][key] if x['chars']==85891]
        assert len(values)==5 and all(a['nodes']==total and a['equal'] and not a['overflow']for a in values)
    c=read('preview-115.json')
    assert c['accepted'] and c['engine']==ENGINE and not(c['errors'] or c['failures'] or c['external'])
    assert len(c['frames'])==2400 and len({r[6]for r in c['frames']})==c['pictures']==1236

def desktop():
    d=read('desktop-115.json')
    long=read('desktop-long-115.json')
    limits=read('desktop-limitations-115.json')
    assert limits['inventory']==NEW and limits['engine']==ENGINE
    assert set(d)=={'errors','timeout','details','scroll','input'}
    assert len({x['app'] for x in [*d.values(),long,*limits['firstFailure'].values()]})==1
    for r in [*d.values(),long,*limits['firstFailure'].values()]:
        assert r['inventory']==NEW and r['engine']==ENGINE
        assert r['separateDesktop'] and not r['focused'] and r['images']
        if 'inference'in r:assert not r['inference'] and r['restored'] and r['unchanged'] and r['peak']==1
    assert [v.get('red',v.get('redInNextTab'))for v in d['errors']['cases']]==[True,False,True,True,False,True,False,False,False]
    a,b,c=d['details']['cases']
    assert a['parentExit']==b['rgExit']==0 and a['childExit']==7 and c['controls']==[1,1]
    assert len(d['scroll']['visits'])==5
    for r in d['scroll']['visits']:
        assert r['heightDelta']==0
        if r['scroll']:assert r['readerDelta']==0
    assert len(d['input']['visits'])==4
    for r in d['input']['visits']:
        assert r['visible']==1 and len(r['frameMs'])==len(r['dispatchMs'])==33
    for k in ('missing','timeout'):
        a,b=limits['firstFailure'][k]['steps']
        assert a['matched'] and a['red'] and b['matched'] and not b['red'] and a['fields'] and b['fields']
    assert all(t['exited'] and t['isolated']for t in limits['tests'])
    assert [t['test']for t in limits['tests']if not t['methodReads']]==limits['noMount']==[881,882]
    assert all(t['resultsWithUI']==t['turns'] and not t['peak'] for t in limits['tests']if t['test']in limits['noMount'])
    assert limits['failedMeasurement']==[873,874,880]
    assert long['pages']['rows']==1500 and long['pages']['ok'] and long['pages']['reverse']
    assert len(long['pages']['ranges'])==5
    assert sum(x['chars']for x in long['pages']['ranges'])==long['pages']['characters']==120782
    assert all(not x['overflow'] and x['controls']==1 for x in long['points']+long['pages']['ranges'])
    assert long['points'][0]['height']==long['points'][-1]['height']
    assert long['points'][0]['nodes']==long['points'][-1]['nodes']

def verify():
    if not __debug__:
        raise RuntimeError('Запустите без -O.')
    plugin=inventory()
    contracts(plugin)
    visuals(plugin)
    desktop()
    perf=check()
    assert perf==read('comparison-115.json')
    assert all(perf[g][m]['warm']['speed'] for g in ('stdio','replication') for m in ('ui','compute'))
    assert not any(x['speed'] for x in perf['start'].values())
    a=read('performance-115.json')['reads']
    assert len(a)==200 and all(r['expected']for r in a)
    assert set(Counter((x['route'],x['delay_ms'])for x in a).values())=={20}
    measure('v115')
    matrix=read('summary-bench-v115.json')['matrix']
    assert all(matrix['bundle'][s]['speed'] and not matrix['short'][s]['speed']for s in ('vsDirect','vsParallel'))
    print('1.0.15. Пройдены опись, 97 тестов, 14 серий, 2 400 сцен, пересчёт парных замеров и 120 локальных ходов.')
    print('Проверяются сохранённые наблюдения. Скорость модели и ввод в рабочем окне здесь не измеряются.')

if __name__=='__main__':
    verify()
