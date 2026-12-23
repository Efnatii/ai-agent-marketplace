"""Check actual Native 1.0.10 receipts against their own inputs, independently of prior results."""
from pathlib import Path
import hashlib,json,re
from check_109 import NEW as OLD, sha, evidence, load
ROOT=Path(__file__).resolve().parents[1]
NEW='aa70807b9708bbeca1a19a9f9c3f4593c5fdda3e934eaf90fd05e9a3de4a87f5'
ENGINE='native-ae2d98ebd8f01acb'
RECEIPTS={'architecture-v110.tap','contract-v110.tap','lifecycle-v110.tap','renderer-109.source','usage-109.source'} | {name+'.json' for name in (
    'inventory-109','history-images-110','stability-110','live-hosts-110','marketplace-local110',
    'client-python-v110','sdk-js-v110','exchange-110','parallel_sessions-110','first-after-all-110',
    'lifetime-110','leases-110','resilience-110','bench-pilot110','bench-transport110',
    'summary-bench-transport110','ui-110','desktop-images-110','typing-110','sessions-20','e7-110')}
def kernels(root):
    d=root/'plugins/native-code-mode'
    tests=root/'tests'
    packet={}
    for name,script in [('leases','thread_sessions'),('parallel_sessions','parallel_sessions'),('exchange','exchange'),
                        ('lifetime','lifetime'),('resilience','resilience')]:
        a=packet[name]=evidence(root,name+'-110')
        assert a['inventory']==NEW and sha(tests/(script+'.py'))==a['script']
        assert re.fullmatch('[a-f0-9]{64}',a['original'])
        if name in ('leases','exchange','parallel_sessions'):assert a['ok']
        if name in ('lifetime','resilience'):
            assert ENGINE in a['server']['version'] and a['entry']==sha(d/'agent.mjs')
    p=packet['parallel_sessions']['cases']
    rows={a['name']:a for a in p}
    assert len(p)==len(rows)==22
    languages=('python','bun','node','powershell')
    for lang in languages:
        for kind in ('named','pool','serial'):
            a=rows[lang+' '+kind]
            first,second=a['rows']
            overlap=min(first['end'],second['end'])-max(first['start'],second['start'])
            assert a['overlap']==overlap
            assert (first['pid']==second['pid'])==(kind=='serial')
            assert (overlap<=0)==(kind=='serial')
        assert lang+' reset only left' in rows
        if lang=='powershell':continue
        def ids(key):
            t=rows[lang+' files '+key]
            assert t['overlap']>0 and len({r['pid']for r in t['rows']})==2
            return sorted(r['pid'] for r in t['rows'])
        assert ids('first')==ids('reuse')
    x=packet['exchange']
    assert x['server']==sha(d/'agent.mjs') and len(x['cases'])==17
    tests={a['name']:a for a in x['cases']}
    for lang in languages:
        assert len(tests['roundtrip '+lang]['types'])==8
    for key in ('pending gives exact job id and completed receipt unlocks dependent read',
                'concurrent save, versioned replace and drop','survives interpreter failure',
                'invalid and failed cells do not publish','independent connections'):
        assert key in tests
    assert 0<tests['65536 binary bytes']['replyBytes']<1024
    r={t['check']:t for t in packet['resilience']['checks']}
    assert len(r)==17 and r['unknown cancellation']['denied'] and r['owned cancellation']['stopped']
    for lang in languages:
        assert all(r[lang+' '+mode]['status']=='completed' for mode in ['detached','isolated'])
    for name in ('node.exe','node_repl.exe','powershell','bun','python'):
        a=r[name+' restart']
        assert a['old']!=a['new']
    assert r['Node timeout recovery']['report']
    y=packet['lifetime']
    events=y['events']
    e={a['phase']:a for a in events}
    assert y['controlledExit']==0 and y['elapsed']>300
    assert 290<=e['before']['t']<300<e['after']['t'] and len(e['before']['alive'])==5
    assert e['after']['alive']==[] and e['after']['active']==e['after']['detached']=='running'
    reopened=[a for a in events if a['phase']=='reopened']
    assert len(reopened)==5 and all(a['reason']=='idle' and a['pid']!=e['warm']['pids'][a['runtime']] for a in reopened)
    assert all(e['final'][k]for k in ('runningSurvived','samePid','exchangeAfterIdle')) and e['final']['ownedTreeStopped']=='cancelled'
    m=packet['leases']
    assert m['source']=='native_js' and len(m['cases'])==14 and m['guideCalls']==2 and m['guideValue']==48
    assert m['guide']==sha(d/'skills/native-execution/references/runtimes.md')
    tags={a['tag']:a['thread'] for a in m['cases']}
    assert set(tags)=={'A','B'} and len(set(tags.values()))==2
    for a in m['cases']:
        assert a['thread']==tags[a['tag']] and all(a['passed']) and a['passed'] and set(a['states'])=={'completed'}
    w=evidence(root,'first-after-all-110')
    assert w['threads']==39 and w['initial']==w['current']>0 and w['marker']==531 and w['archive']==NEW
    print('Проверены обмен, гонки записи, параллельные ветви и восстановление после простоя и сбоев.')
def measured(root,engine):
    import benchmark_report,contextlib,io
    assert benchmark_report.BASE==root
    pilot=evidence(root,'bench-pilot110')
    series=evidence(root,'bench-transport110')
    for data,blocks in ((pilot,1),(series,10)):
        assert data['complete'] and not data['auth'] and not data['inference'] and data['provider']=='loopback'
        assert data['version']=='1.0.10' and data['engine']==engine and data['failures']==0
        assert len(data['cases'])==6*blocks and data['pinned']['blocks']==blocks
        assert len({s['tid']for s in data['cases']})==len(data['cases'])
        for item in data['cases']:
            assert not item.get('failure') and [t['state']for t in item['results']]==['cold','warm']
            assert all(t['ok']for t in item['results'])
    assert dict(pilot['pinned'],blocks=10)==series['pinned']
    assert set(x['tid']for x in pilot['cases']).isdisjoint(x['tid']for x in series['cases'])
    # Recalculate rather than trusting flags in the reported summary.
    summary=evidence(root,'summary-bench-transport110')
    assert summary['complete'] and not summary['failures']
    with contextlib.redirect_stdout(io.StringIO()):
        benchmark_report.measure('transport110')
    for name,case in summary['matrix'].items():
        print('1.0.10 ·',{'short':'Один вызов','bundle':'Четыре чтения и зависимый запрос'}[name])
        for key,route in [('vsDirect','Последовательно'),('vsParallel','Параллельно')]:
            m=case[key]
            print(f"  {route} · {m['pairs']} пар · выигрыш {m['gain']*100:+.2f}% · порог пройден {'да' if m['speed'] else 'нет'}")

def integration(root,engine):
    d=root/'plugins/native-code-mode'
    js=evidence(root,'sdk-js-v110')
    py=evidence(root,'client-python-v110')
    assert py['ok'] and py['entry']==sha(d/'agent.mjs') and len(py['groups'])==27
    assert js['ok'] and js['index']==NEW and len(js['cases'])==23
    for name,n in [('architecture-v110',12),('contract-v110',10),('lifecycle-v110',10)]:
        p=root/'evidence'/(name+'.tap')
        s=p.read_text('utf-8-sig')
        assert s.count('\nok ')==n and f'# pass {n}\n' in s and '# fail 0\n'in s
        assert '# cancelled 0\n'in s and '# skipped 0\n'in s and '# todo 0\n'in s
    mp=evidence(root,'marketplace-local110')
    assert mp['accepted'] and mp['unchanged'] and not mp['inference'] and mp['inventory']==NEW
    assert mp['test']==sha(root/'tests/marketplace_install.py') and mp['version']=='1.0.10'
    assert mp['files']==mp['checkedAgain']==83 and mp['calls']==26 and mp['sessions']==2
    assert [s['expected'] for s in mp['steps']]==['A1','A2','B1','A2','B2']
    assert all(s['ok'] and s['values']==[s['expected']]*4 for s in mp['steps'])
    q=evidence(root,'live-hosts-110')
    assert q['accepted'] and q['upgrade'] and q['restored'] and not q['inference']
    assert q['test']==sha(root/'tests/upgrade_110.py') and q['configBefore']==q['configAfter']
    assert q['target']==NEW and q['previous']==OLD
    calls=q['calls']; old=evidence(root,'release-109')['engine']
    assert [c['phase'] for c in calls]==['before','continuation','new','return','rollback']
    assert len({c['thread'] for c in calls})==3 and calls[0]['thread']==calls[1]['thread']==calls[3]['thread']
    assert [c['values'] for c in calls]==[[v]*4 for v in ('A1','A2','B1','A2','C1')]
    assert [c['installed'] for c in calls]==['1.0.9','1.0.10','1.0.10','1.0.10','1.0.9']
    assert [c['assigned'] for c in calls]==['109','109','110','109','109']
    assert [c['loaded'] for c in calls]==[old,old,engine,old,old]
    current={s['kind']:s['html'] for s in evidence(root,'history-images-110')['cases']}
    current['native']=evidence(root,'stability-110')['sha256']
    assert calls[2]['views']==current and calls[1]['views']==calls[0]['views']==calls[3]['views']==calls[4]['views']
    print('Клиенты SDK, установка из каталога, продолжение сеанса и откат проверены.')
def screen(root):
    u=evidence(root,'ui-110')
    trials=u['trials'];scenes=u['scenes']
    assert u['inventory']==NEW and u['engine']==ENGINE and len(trials)==11 and len(scenes)==39
    for a in trials+[evidence(root,'desktop-images-110')]:
        assert a['inventory']==NEW and u['app']==a['app'] and a['engine']==ENGINE
        assert all(a[k]for k in ('isolated','focusUnchanged','signed','historyIntact','processMatched'))
    assert sum(len(a['tabs']) for a in scenes.values())==152
    for k,x in scenes.items():
        assert x['name']==k and x['framePeak']==(0 if k in ('timeout','absent') else 2 if k in ('code-mode','prefs') else 1)
        assert x['image']['width']>200 and x['image']['height']>50
        assert x['trial']in [a['trial']for a in trials]
        for i,t in enumerate(x['tabs']):
            assert t['index']==i and t['length']>0 and t['label'] and max([0]+t['controls'])<=1
            assert re.fullmatch('[a-f0-9]{64}',t['image']['sha256'])
    for k in ('timeout','absent'):
        x=scenes[k]
        assert x['calls']==['failed']and not x['tabs']and x['first']=='host-error-row' and x['detail']
        warm=scenes['warm-'+k]
        assert warm['calls']==['completed','failed'] and warm['tabs'][-1]['red']
        assert any(t['red'] for t in scenes[k+'-group']['tabs'])
    for k in ('after-reset','node-reset','bun-reset','ps-reset'):
        x=scenes[k]
        assert x['calls']==['completed','failed','completed']
        assert x['tabs'][-1]['notice'] and not x['tabs'][-1]['red'] and x['tabs'][3]['red']
    assert scenes['first-failed']['tabs'][1]['red'] and scenes['cold-view']['panel']=='Code Mode'
    assert scenes['images']['tabs'][-1]['images']==2 and scenes['image-text']['tabs'][-1]['images']==1
    assert scenes['follow']['calls']==['completed']*4
    assert len(scenes['exchange']['tabs'])==5 and all(len(scenes['pair-'+name]['tabs'])==3 for name in ('node','py','ps','bun'))
    assert len(u['motion'])==11 and all(x['peak']==1 and x['frames']>0 for x in u['motion'])
    for a in u['motion']:
        # A different conversation can occupy the very first frame before its successor opens.
        rows=a['heights']; heights=[round(h[0]) for ms,h in rows if h and ms>=0]
        assert not any(heights[i:i+2]==heights[i+2:i+4] and heights[i]!=heights[i+1] for i in range(len(heights)-3))
    assert [x['calls']for x in u['history']]==[12,4,84]
    for x in u['history']:
        assert x['opened']==x['closed']==x['calls']-1 and x['peak']==1 and x['empty']==0
    td=evidence(root,'typing-110')
    assert td['inventory']==NEW and td['ok'] and td['userFocusUnchanged'] and td['app']==u['app']
    assert [x['count']for x in td['visits']]==[1,280,1,280]
    assert all(x['cleared']and x['visiblePanelPeak']==1 and len(x['frames'])==33 for x in td['visits'])
    assert all(x['chars']==66 for x in td['summary'].values())
    im=evidence(root,'desktop-images-110')['switches']
    assert len(im)==2 and all(t['host']for t in im) and len({t['original']for t in im})==2
    chart=evidence(root,'history-images-110')
    assert chart['ok'] and not chart['errors'] and not chart['requests'] and len(chart['cases'])==4
    stable=evidence(root,'stability-110')
    assert stable['rel']==ENGINE and not stable['errors'] and stable['idle']['sizeChanges']==0
    assert len(stable['observations'])==17 and all(t['stable']for t in stable['observations'])
    print('39 сцен, 152 вкладки, 97 старых строк, 132 события ввода. Два первых отказа видны только в строках клиента.')
def compare_scripts(root):
    from session_benchmark import score
    q=evidence(root,'sessions-20')
    assert q['inventory']==NEW and q['entry']==sha(root/'plugins/native-code-mode/agent.mjs')
    assert q['procedure']==sha(root/'tests/session_benchmark.py') and not q['inference'] and not q['failures'] and q['complete']
    for key in ('node-file','python-file','bun-file','powershell-inline'):
        s=q['series'][key]
        assert len(s['pairs'])==20 and score(s['pairs'])==s['stat']
        for i,pair in enumerate(s['pairs']):
            a=pair['calls']['isolated'];b=pair['calls']['session']
            assert pair['order']==(['isolated','session'] if i%2==0 else ['session','isolated'])
            assert a['exit']==b['exit']==0 and a['counter']==1 and b['counter']==i+2 and b['pid']==s['first']['pid']
            assert a['ms']==pair['ms']['isolated'] and b['ms']==pair['ms']['session']
    blocked=q['series']['powershell-file']
    assert not blocked['pairs'] and blocked['restricted'] and blocked['first']['exit']==blocked['isolatedControl']['exit']==1
    q=evidence(root,'e7-110')
    a,b=q['observed']
    assert a['inventory']==b['inventory']==NEW and a['markerRow']==b['markerRow']==100
    assert a['matched'] and b['matched'] and a['ruleMatched'] and b['ruleMatched']
    assert a['cli']==b['cli'] and a['mode']=='session'and b['mode']=='isolated'
    assert not a['modelInference'] and not b['modelInference']
    assert len(a['streams'])==len(b['streams'])==11 and sum(e['bytes'] for e in a['streams'])==56761
    assert [x['digest'] for x in a['streams']]==[x['digest'] for x in b['streams']]
    ref=q['sameLogicalInput']
    assert ref['matchedFields']==6 and ref['sameInput'] and ref['priorReply'] and ref['cost']==0
    assert ref['route']=='openrouter/free'
    print('80 пар в четырёх режимах и отказ Windows для файла .ps1. Две сверки 11 фрагментов дали одинаковый итог.')
def verify(root):
    if not __debug__:raise SystemExit('Включите проверки Python')
    assert root==ROOT and sha(root/'inventory.json')==NEW and sha(root/'evidence/inventory-109.json')==OLD
    a=load(root/'inventory.json')
    assert len(a)==84 and all(sha(root/f)==digest for f,digest in a.items())
    assert load(root/'plugins/native-code-mode/.codex-plugin/plugin.json')['version']=='1.0.10'
    meta=evidence(root,'release-110')
    assert meta['engine']==ENGINE and meta['version']=='1.0.10' and meta['inventory']==NEW and meta['previous']==OLD
    assert meta['installer']==sha(root/'install.py')
    assert set(meta['receipts'])==RECEIPTS and all(sha(root/'evidence'/n)==s for n,s in meta['receipts'].items())
    kernels(root)
    integration(root,ENGINE)
    screen(root)
    compare_scripts(root)
    measured(root,ENGINE)
if __name__=='__main__':verify(ROOT)
