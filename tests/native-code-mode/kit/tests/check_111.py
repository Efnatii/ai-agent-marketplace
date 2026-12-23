"""Verify 1.0.11 against the actual MCP, application, stdio and per-turn observations."""
from pathlib import Path
import hashlib,json,re
from check_109 import sha,evidence,load
from check_110 import NEW as OLD
ROOT=Path(__file__).resolve().parents[1]
NEW='ca09531572f1ae2efe3b77a968ffb832deed0a9d72a337b2f79d2ff814f3cabd'
ENGINE='native-2a24616c33fa7e51'
RECEIPTS={n+'-v111.tap'for n in ('architecture','contract','lifecycle','source-edits')}|{k+'.json'for k in (
    'inventory-110','history-images-111','stability-111','live-hosts-111','marketplace-local111',
    'client-python-v111','sdk-js-v111','exchange-111','parallel_sessions-111','first-after-all-111',
    'lifetime-111','leases-111','resilience-111','bench-pilot111','bench-transport111',
    'summary-bench-transport111','ui-111','desktop-images-111','typing-111','line-edits-111','desktop-edits-111',
    'syntax-111','errors-111','source-before-111','source-after-111','imports-111','history-latency-111',
    'reinstall-111','matrix-edits-111','pilot-111','pairs-111','summary-pairs-111','pair-deltas-111',
    'bench-pilot-final-111','bench-edit-native-111','bench-edit-ps-111')}
def installed_digest(root,relative):
    return evidence(root,'inventory-111')['plugins/native-code-mode/'+relative]
def kernels(root):
    d=root/'plugins/native-code-mode'
    tests=root/'tests'
    packet={}
    for name,script in [('leases','thread_sessions'),('parallel_sessions','parallel_sessions'),('exchange','exchange'),
                        ('lifetime','lifetime'),('resilience','resilience')]:
        a=packet[name]=evidence(root,name+'-111')
        assert a['inventory']==NEW and sha(tests/(script+'.py'))==a['script']
        assert re.fullmatch('[a-f0-9]{64}',a['original'])
        if name in ('leases','exchange','parallel_sessions'):assert a['ok']
        if name in ('lifetime','resilience'):
            assert ENGINE in a['server']['version'] and a['entry']==installed_digest(root,'agent.mjs')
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
    assert x['server']==installed_digest(root,'agent.mjs') and len(x['cases'])==17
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
    assert m['guide']==installed_digest(root,'skills/native-execution/references/runtimes.md')
    tags={a['tag']:a['thread'] for a in m['cases']}
    assert set(tags)=={'A','B'} and len(set(tags.values()))==2
    for a in m['cases']:
        assert a['thread']==tags[a['tag']] and all(a['passed']) and a['passed'] and set(a['states'])=={'completed'}
    w=evidence(root,'first-after-all-111')
    assert w['threads']==39 and w['initial']==w['current']>0 and w['marker']==531 and w['archive']==NEW
    assert len(w['other'])==39 and len({t['thread']for t in w['other']})==39
    assert not any(row['thread']==w['thread'] for row in w['other'])
    assert w['edit']==[w['initial'],532] and w['script']==sha(root/'tests/continuity_111.py')
    print('Проверены обмен, гонки записи, параллельные ветви и восстановление после простоя и сбоев.')
def measured(root,engine,revision='111',version='1.0.11'):
    import benchmark_report,contextlib,io
    assert benchmark_report.BASE==root
    pilot=evidence(root,'bench-pilot'+revision)
    series=evidence(root,'bench-transport'+revision)
    for data,blocks in ((pilot,1),(series,10)):
        assert data['complete'] and not data['auth'] and not data['inference'] and data['provider']=='loopback'
        assert data['version']==version and data['engine']==engine and data['failures']==0
        assert len(data['cases'])==6*blocks and data['pinned']['blocks']==blocks
        assert len({s['tid']for s in data['cases']})==len(data['cases'])
        for item in data['cases']:
            assert not item.get('failure') and [t['state']for t in item['results']]==['cold','warm']
            assert all(t['ok']for t in item['results'])
    assert dict(pilot['pinned'],blocks=10)==series['pinned']
    assert set(x['tid']for x in pilot['cases']).isdisjoint(x['tid']for x in series['cases'])
    # Recalculate rather than trusting flags in the reported summary.
    summary=evidence(root,'summary-bench-transport'+revision)
    assert summary['complete'] and not summary['failures']
    with contextlib.redirect_stdout(io.StringIO()):
        benchmark_report.measure('transport'+revision)
    for name,case in summary['matrix'].items():
        print(version+' ·',{'short':'Один вызов','bundle':'Четыре чтения и зависимый запрос'}[name])
        for key,route in [('vsDirect','Последовательно'),('vsParallel','Параллельно')]:
            m=case[key]
            print(f"  {route} · {m['pairs']} пар · выигрыш {m['gain']*100:+.2f}% · порог пройден {'да' if m['speed'] else 'нет'}")

def integration(root,engine):
    d=root/'plugins/native-code-mode'
    js=evidence(root,'sdk-js-v111')
    py=evidence(root,'client-python-v111')
    assert py['ok'] and py['entry']==installed_digest(root,'agent.mjs') and len(py['groups'])==27
    assert js['ok'] and js['index']==NEW and len(js['cases'])==23
    for name,n in [('architecture-v111',12),('contract-v111',10),('lifecycle-v111',10),('source-edits-v111',12)]:
        p=root/'evidence'/(name+'.tap')
        s=p.read_text('utf-8-sig')
        assert s.count('\nok ')==n and f'# pass {n}\n' in s and '# fail 0\n'in s
        assert '# cancelled 0\n'in s and '# skipped 0\n'in s and '# todo 0\n'in s
    mp=evidence(root,'marketplace-local111')
    assert mp['accepted'] and mp['unchanged'] and not mp['inference'] and mp['inventory']==NEW
    assert mp['test']==sha(root/'tests/marketplace_install.py') and mp['version']=='1.0.11'
    assert mp['files']==mp['checkedAgain']==85 and mp['calls']==26 and mp['sessions']==2
    assert [s['expected'] for s in mp['steps']]==['A1','A2','B1','A2','B2']
    assert all(s['ok'] and s['values']==[s['expected']]*4 for s in mp['steps'])
    q=evidence(root,'live-hosts-111')
    assert q['accepted'] and q['upgrade'] and q['restored'] and not q['inference']
    assert q['test']==sha(root/'tests/upgrade_111.py') and q['configBefore']==q['configAfter']
    assert q['target']==NEW and q['previous']==OLD
    calls=q['calls']; old=evidence(root,'release-110')['engine']
    assert [c['phase'] for c in calls]==['before','continuation','new','return','rollback']
    assert len({c['thread'] for c in calls})==3 and calls[0]['thread']==calls[1]['thread']==calls[3]['thread']
    assert [c['values'] for c in calls]==[[v]*4 for v in ('A1','A2','B1','A2','C1')]
    assert [c['installed'] for c in calls]==['1.0.10','1.0.11','1.0.11','1.0.11','1.0.10']
    assert [c['assigned'] for c in calls]==['110','110','111','110','110']
    assert [c['loaded'] for c in calls]==[old,old,engine,old,old]
    current={s['kind']:s['html'] for s in evidence(root,'history-images-111')['cases']}
    current['native']=evidence(root,'stability-111')['sha256']
    assert calls[2]['views']==current and calls[1]['views']==calls[0]['views']==calls[3]['views']==calls[4]['views']
    print('Клиенты SDK, установка из каталога, продолжение сеанса и откат проверены.')
def screen(root,revision='111',inventory=NEW,engine=ENGINE):
    u=evidence(root,'ui-'+revision)
    trials=u['trials'];scenes=u['scenes']
    fixed=revision=='113'
    assert u['inventory']==inventory and u['engine']==engine and len(trials)==(12 if fixed else 11) and len(scenes)==39
    for a in trials+[evidence(root,'desktop-images-'+revision)]:
        assert a['inventory']==inventory and u['app']==a['app'] and a['engine']==engine
        assert all(a[k]for k in ('isolated','focusUnchanged','signed','historyIntact','processMatched'))
    tab_count=sum(len(a['tabs']) for a in scenes.values())
    assert tab_count==(154 if fixed else 152)
    assert scenes['prefs']['panel']=='Настройки Native' and scenes['code-mode']['panel']=='Code Mode'
    # Peak is the measured visible-frame count, including transitions between tabs.
    peaks={'timeout':0,'absent':0,'code-mode':2,'prefs':{'111':2,'112':1,'113':2}[revision]}
    if fixed:
        assert scenes['prefs']['previousBeforeNavigation']==1 and scenes['prefs']['loadedFramePeak']==1
    for k,x in scenes.items():
        assert x['name']==k and x['framePeak']==peaks.get(k,1),k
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
    assert len(scenes['exchange']['tabs'])==(6 if fixed else 5) and all(len(scenes['pair-'+name]['tabs'])==3 for name in ('node','py','ps','bun'))
    if fixed:
        assert scenes['exchange']['initialSelected']==['Вывести итог']
        assert scenes['cancel']['initialSelected']==['Проверить состояние после запроса отмены']
        assert len(scenes['cancel']['tabs'])==3
    assert len(u['motion'])==11 and all(x['peak']==1 and x['frames']>0 for x in u['motion'])
    for a in u['motion']:
        # A different conversation can occupy the very first frame before its successor opens.
        rows=a['heights']; heights=[round(h[0]) for ms,h in rows if h and ms>=0]
        assert not any(heights[i:i+2]==heights[i+2:i+4] and heights[i]!=heights[i+1] for i in range(len(heights)-3))
    assert [x['calls']for x in u['history']]==[12,4,84]
    for x in u['history']:
        assert x['opened']==x['closed']==x['calls']-1 and x['peak']==1 and x['empty']==0
    td=evidence(root,'typing-'+revision)
    assert td['inventory']==inventory and td['ok'] and td['userFocusUnchanged'] and td['app']==u['app']
    assert [x['count']for x in td['visits']]==[1,280,1,280]
    assert all(x['cleared']and x['visiblePanelPeak']==1 and len(x['frames'])==33 for x in td['visits'])
    assert all(x['chars']==66 for x in td['summary'].values())
    im=evidence(root,'desktop-images-'+revision)['switches']
    assert len(im)==2 and all(t['host']for t in im) and len({t['original']for t in im})==2
    chart=evidence(root,'history-images-'+revision)
    assert chart['ok'] and not chart['errors'] and not chart['requests'] and len(chart['cases'])==4
    stable=evidence(root,'stability-'+revision)
    assert stable['rel']==engine and not stable['errors'] and stable['idle']['sizeChanges']==0
    assert len(stable['observations'])==17 and all(t['stable']for t in stable['observations'])
    print(f'39 сцен, {tab_count} вкладок, 97 старых строк, 132 события ввода. Два первых отказа видны только в строках клиента.')

def source(root):
    tests=root/'tests'
    cases=evidence(root,'line-edits-111')
    assert cases['ok'] and not cases['failures'] and cases['test']==sha(tests/'line_edits.py')
    assert cases['server']==installed_digest(root,'agent.mjs') and cases['engine']==ENGINE
    names={'python','powershell','powershell_crlf','node','typescript','bun','multiline','empty-row','insert','escape','long-source'}
    extra={'automatic-after-syntax-error','warning','parallel-immutable-and-isolated','background','mixed-invalid','large-error-corrected'}
    wanted={n+'-'+fmt for n in names for fmt in ('report','raw','raw_view')} | extra
    assert len(cases['cases'])==39 and {a['case'] for a in cases['cases']}==wanted
    syntax=evidence(root,'syntax-111')
    assert syntax['engine']==ENGINE and syntax['widget']==evidence(root,'stability-111')['sha256']
    assert len(syntax['cases'])==45 and not syntax['errors']
    assert {(x['width'],x['theme'])for x in syntax['cases']}=={(338,'light'),(736,'dark')}
    for s in syntax['cases']:
        assert s['copiedExact'] and s['ok'] and s['rows']>0 and s['tokens']>0 and 0<=s['rails']<=1
        if 'screenshot' in s:assert re.fullmatch('[0-9a-f]{64}',s['screenshot']['digest'])
    matrix=evidence(root,'matrix-edits-111')
    assert matrix['widget']==syntax['widget'] and matrix['engine']==ENGINE and not matrix['errors']
    expected={(s['name'],s['capture'])for s in syntax['cases']}
    assert len(expected)==41 and len(matrix['cases'])==82
    for width,mode in [(736,'dark'),(338,'light')]:
        rows=[s for s in matrix['cases'] if s['width']==width and s['theme']==mode]
        assert {(s['name'],s['capture']) for s in rows}==expected
        for s in rows:
            assert s['ok'] and s['copiedExact'] and s['tokens']>0 and 0<=s['rails']<=1
            assert re.fullmatch('[0-9a-f]{64}',s['screenshot']['digest'])
    desktop=evidence(root,'desktop-edits-111')
    assert desktop['inventory']==NEW
    assert set(desktop['cases'])==(names-{'escape'})|{'show','error','branch','history','conflict'}
    assert sum(c['opened']for c in desktop['cases'].values())==70
    for c in desktop['cases'].values():
        assert c['opened']==len(c['tabs'])>0 and all(re.fullmatch('[a-f0-9]{64}',h)for h in c['tabs']+[c['screen'],c['guard'],c['proof']])
    errors=evidence(root,'errors-111')
    assert errors['success'] and not errors['errors'] and errors['hostResults']==1
    # One initial result, four observed revisions. The next long poll is still open at capture.
    assert [o['after']for o in errors['watch']]==[0,1,2,3,4]
    assert [o.get('revision')for o in errors['watch']]==[1,2,3,4,None]
    assert all(o['name']=='native_view_wave' and not o.get('error')for o in errors['watch'])
    assert [o['key']for o in errors['observations']]==['01-success','02-timeout','03-unknown','04-stderr','05-no-stderr']
    for i,o in enumerate(errors['observations']):
        assert o['empty']==0 and [t['failed']for t in o['tabs']]==[False]+[True]*i
        assert bool(o['errorFields'])==bool(i)
        if i:assert o['tabs'][-1]['selected'] and o['tabs'][-1]['color']=='rgb(245, 141, 151)'
    assert '7' in errors['observations'][-1]['content']
    graph=evidence(root,'imports-111')
    assert 'native-source-edits.mjs' in graph['native-repl-bridge.mjs']
    assert graph['native-source-edits.mjs']==['native-inline-routing.mjs']
    assert all(installed_digest(root,f'native-releases/{ENGINE}/{k}') for k in graph)
    m=evidence(root,'history-latency-111')
    assert m['module']==installed_digest(root,f'native-releases/{ENGINE}/native-code-mode-history.mjs') and m['inventory']==NEW
    assert 'thread' not in m and [x['previous'] for x in m['samples']]==[False]*20+[True]
    assert all(x['count']==10 and x['more'] and x['ms']>0 for x in m['samples'])
    reg=evidence(root,'reinstall-111')
    assert reg['previous']['sourceHash']==OLD and reg['update']==reg['restore'] and reg['update']['sourceHash']==NEW
    assert reg['rollback']['restored'] and reg['before']==reg['rollback']['configuration']
    before,after=(evidence(root,'source-'+key+'-111') for key in ('before','after'))
    assert before['started']<after['started'] and before['cli']==after['cli']
    for report in (before,after):
        assert report['ok'] and not report['inference'] and report['test']==sha(tests/'edit_app_server.py')
        assert len(report['schemas'])==3 and len({s['hash']for s in report['schemas']})==1
        runs=report['runs']
        assert [len(t['tools'])for t in runs]==[4,4,1,1,1,1,1]
        for i,t in enumerate(runs):
            assert len(t['tools'])==len(t['values'])
            for r,v in zip(t['tools'],t['values']):
                assert r['server']=='native_js' and r['tool']=='js' and r['hasCode']!=(r['hasEdit'])
                assert r['hasEdit']==(i in (1,2,4,6))
                assert (r['status']=='failed')==v['err']==(i in (2,5))
                if not v['err']:assert v['text'].strip()==('21' if i in (0,3)else '42')
    print('Исходники, параллельные изменения, синтаксис, копирование, восстановление ошибок и откат проверены.')

def timings(root):
    import benchmark_edits,compare_111
    pilot=evidence(root,'pilot-111')
    series=evidence(root,'pairs-111')
    assert compare_111.compare(pilot,series,OLD,NEW)==evidence(root,'summary-pairs-111')
    assert compare_111.paired(series)==evidence(root,'pair-deltas-111')
    groups=set()
    for key in ('pilot-final','edit-native','edit-ps'):
        b=evidence(root,'bench-'+key+'-111')
        inputs=b['inputs'];pilot=key=='pilot-final'
        assert inputs['inventory']==NEW and inputs['benchmark']==sha(root/'tests/benchmark_edits.py')
        assert inputs['agent']==installed_digest(root,'agent.mjs') and inputs['cases']==sha(root/'tests/line_edits.py')
        assert not inputs['model'] and inputs['pilot']==pilot and inputs['route']=='stdio'
        assert inputs['tokenizer']=='o200k_base' and inputs['format']=='report'
        assert not b['errors']
        expect={lang+'-'+size for lang in inputs['language'] for size in ('long','short')}
        assert {row['group'] for row in b['pairs']}==expect
        if not pilot:
            assert not groups.intersection(expect)
            groups.update(expect)
        for k in sorted(expect):
            rows=[row for row in b['pairs']if row['group']==k]
            assert [r['index'] for r in rows]==list(range(1 if pilot else 20)) and len({r['codeHash']for r in rows})==1
            for i,row in enumerate(rows):
                assert row['accepted'] and row['engine'].endswith(ENGINE)
                assert row['heat']==('cold'if i%4 in (0,3) else 'warm')
                assert row['order']==['full','edit'][::1 if not i%2 else -1]
                for side in ('full','edit'):
                    t=row[side]
                    assert t['ms']>0 and t['transport']>=t['content']>0 and t['request']>0
                    assert t['inputTokens']+t['resultTokens']==t['allTokens']>0
            if not pilot:
                assert b['summary'][k]==benchmark_edits.bootstrap(rows)
                if k.endswith('-long'):assert b['summary'][k]['allTokens']['edit']<b['summary'][k]['allTokens']['full']
    assert groups=={lang+'-'+size for lang in ('python','powershell','bun','typescript','node')for size in ('short','long')}
    print('КНС и Э7/AUX по 20 пар, изменение по строкам 200 пар. Без внешней модели.')

def verify(root):
    if not __debug__:raise SystemExit('Включите проверки Python')
    assert root==ROOT and sha(root/'evidence/inventory-111.json')==NEW and sha(root/'evidence/inventory-110.json')==OLD
    inv=evidence(root,'inventory-111')
    assert len(inv)==86 and all(len(h)==64 for h in inv.values())
    meta=evidence(root,'release-111')
    assert meta['engine']==ENGINE and meta['version']=='1.0.11' and meta['inventory']==NEW and meta['previous']==OLD
    assert meta['installer']==sha(root/'evidence/installer-107-111.py.txt')
    from check_setup_r2 import verify as verify_setup
    verify_setup(root)
    assert set(meta['receipts'])==RECEIPTS and all(sha(root/'evidence'/n)==s for n,s in meta['receipts'].items())
    source(root)
    kernels(root)
    integration(root,ENGINE)
    screen(root)
    timings(root)
    measured(root,ENGINE)
if __name__=='__main__':verify(ROOT)
