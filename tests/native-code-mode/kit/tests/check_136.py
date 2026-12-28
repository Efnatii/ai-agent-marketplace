"""Validate a sealed kit, including all preceding files and proof from the selected build."""
from pathlib import Path
from collections import Counter
import json,hashlib,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot135 as prior
V='1.0.36'
ENG='native-fcac991b8f354f7a'
NEW='de0ccb1a54cc7390eb27acf56323a4c5aa0f9c98e53c89fac9cc47b837c31c75'
OLD='4628673e614d7b84d8c91e484ed3afe57ad64bf34a23e63b7082a60488d79b94'
FIRST='b07103be0edabe44739945416f1e914b9e77545bc9143d92286f99ebe5df451f'
ORIGINAL='native-721731813ec24f51'
MID='5dce33385275393f0e04d1af176fbf4d6335ad8c8d37a2f694b4cef32f3af513'
TRACKED=frozenset("""
README.md docs/release-1.0.36.md docs/architecture-136.md docs/verification-136.md tools/package_release.py
tests/catalog-field-136.mjs tests/field-136.js tests/field-136.json tests/format-choices-136.mjs tests/manual-136.mjs tests/measures_136.py
tests/check_release.py tests/command_skills.py tests/check_136.py tests/snapshot135.py
tests/actions-136.js tests/auto136.py tests/capacity-calls-136.js tests/capacity-scenario-136.mjs
tests/cli_lifecycle136.py tests/extended-136.js tests/guest-view-136.mjs tests/harness136.py
tests/history-measure-136.mjs tests/known_packages136.py tests/new_packages136.py
tests/other-runtimes-136.json tests/prepare_restricted_136.py tests/progressive-history-136.mjs
tests/proof_data_136.py tests/real_routes136.py tests/reuse-136.js tests/runtime-selection-136.mjs
tests/runtimes-136.js tests/selection-bench-136.mjs tests/short-retention-136.mjs tests/stamp_136.py
""".split())
RECEIPTS=frozenset("""
revision-136.json first-inventory-136.json first-choice-136.txt first-skill-136.txt partial-skill-136.txt libraries-136.json
inventory-135.json regression-136.json visual-136.json pressure-136.json operations-136.json
engineering-136.json packages-136.json desktop-136.json desktop-live-136.json
history-bench-136.json large-window-136.json preview-ship136.json commands-ship136.json
injection-ship136.json marketplace-ship136.json routes-ship136.json benchmarks-136.json coverage-136.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    root=root.resolve()
    e=root/'evidence';t=root/'tests';plugin=root/'plugins/native-code-mode'
    def proof(name):return load(e/(name+'.json'))
    if root!=ROOT:
        for f in ['tests/check_136.py','evidence/release-136.json','evidence/manifest-135.txt']:
            assert dig(root/f)==dig(ROOT/f)
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-135.json')==OLD
    assert load(plugin/'plugin.json')['version']==V==load(plugin/'.codex-plugin/plugin.json')['version']
    catalog=load(root/'inventory.json')
    assert len(catalog)==179 and prior.engine(root)==ENG
    assert all(dig(root/n)==v for n,v in catalog.items())
    engine=plugin/'native-releases'/ENG
    data={p.relative_to(engine).as_posix():dig(p) for p in engine.rglob('*')if p.is_file()and '__pycache__' not in p.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    receipt=proof('release-136')
    assert receipt==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    assert verify_examples(root)
    for topic in ('benchmarks','coverage'):
        assert proof(topic+'-136')['inventory']==NEW,topic
    first=proof('first-inventory-136')
    base='plugins/native-code-mode/'
    metrics=proof('benchmarks-136')
    assert metrics['earlier']==FIRST and metrics['earlierSets']==['pilot','chat']
    pilot=metrics['pilot']
    for topic,shared in [('kns','manifest rg catalog runner driver rawTests protocol'),('pages','pageService code encoding')]:
        v=metrics[topic]
        assert v['inventory']==NEW and v['entry']==dig(plugin/'server.mjs')
        assert pilot[topic]['inventory']==FIRST and pilot[topic]['entry']==first[base+'server.mjs']
        assert all(v[k]==pilot[topic][k] for k in ('cli variant '+shared).split())
        assert v['records'][0]['response']==pilot[topic]['records'][0]['response']
    from measures_136 import score
    assert pilot['metrics']=={k:v for k,v in score({**metrics,**pilot}).items()if k in ('kns','pages')}
    assert metrics['script']==dig(t/'reuse-136.js') and metrics['turns']>=320 and metrics['previous']==OLD
    sel=metrics['selection']
    assert sel['engines']==[prior.OLD,ENG] and sel['program']==dig(t/'selection-bench-136.mjs')
    requests=[v for name in ['real-intents-133','decimal-queries-134','other-runtimes-136']for v in load(t/(name+'.json'))]
    assert sel['inputs']==hashlib.sha256(json.dumps(requests,ensure_ascii=False).encode()).hexdigest()
    assert sel['inventory']==NEW and sel['k']==20 and sel['order']==['ab','ba']*10
    assert all(s['stable'] for s in sel['summary'].values())
    assert sel['summary']['a']['total']==41 and sel['summary']['b']['total']==len(requests)==62
    assert proof('coverage-136')['script']==dig(t/'actions-136.js')and proof('coverage-136')['old']==OLD
    from measures_136 import verify as check_metrics
    check_metrics(root)
    return True

def verify_examples(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    root=root.resolve()
    e=root/'evidence';t=root/'tests';plugin=root/'plugins/native-code-mode'
    def proof(name):return load(e/(name+'.json'))
    assert dig(root/'inventory.json')==NEW
    engine=plugin/'native-releases'/ENG
    catalog=load(root/'inventory.json')
    for name in ('commands','injection','marketplace','routes'):
        r=proof(name+'-ship136')
        assert r['inventory']==NEW
        if name=='commands':
            assert len(r['commands'])==22 and r['unchanged'] and not r['modelRequests']
        elif name=='injection':
            assert not r['failures'] and r['unchanged'] and len(r['rows'])==23 and not r['model_requests']
        elif name=='marketplace':
            assert r['files']==r['checkedAgain']==178 and r['unchanged'] and r['accepted'] and r['sessions']==2
            assert len(r['steps'])==5 and all(x['ok']for x in r['steps'])and r['calls']>=20
        else:
            assert r['test']==dig(t/'real_routes136.py') and r['verified'] and r['ranks']==[1]*13 and r['actions']['ref']==['42','63','42']
    m=proof('regression-136')
    assert m['inventory']==NEW and m['passed'] and len(m['suite'])==37
    for name,d in m['suite'].items():
        stats=d['summary']
        assert d['ok']and stats['tests']==stats['pass']==len(d['cases'])and not any(stats[k]for k in ('fail','skipped','todo','cancelled'))
        assert d['file']==dig(t/(name+'.mjs'))
    assert sum(d['summary']['tests']for d in m['suite'].values())==690
    assert r['inference'] is False and r['calls']==36 and len(r['boundary'])==10 and len(r['workbench'])==6
    for topic in ('operations','engineering','packages','pressure','visual','desktop','desktop-live','history-bench'):
        match=FIRST if topic in ('pressure','desktop','desktop-live','history-bench') else NEW
        assert proof(topic+'-136')['inventory']==match,topic
    p=proof('pressure-136')['tests']
    assert p['ready']['seed']['measured']==p['old1']['seed']['measured']==[
        ['output',{'n':64,'bytes':319701}],['archive',{'n':10698,'bytes':134196513}],
        ['view-wave',{'n':701,'bytes':4193660}]]
    for key,c in p.items():
        assert c['test']==dig(t/'capacity-calls-136.js') and c['scenario']==dig(t/'capacity-scenario-136.mjs')
        assert c['overlap']>0 and len(c['actors'])==2
        old=key=='old1'
        report=c['verify']
        assert report['oldOutput'] and report['oldArchive'] and report['oldTabs']
        if old:
            assert c['engine']==prior.OLD and not report['ok'] and [len(a['failures'])for a in c['actors']]==[9,9]
            assert all(len(a['failures'])+a['done']==a['attempts'] and all(f['why']=='quota'for f in a['failures']) for a in c['actors'])
        else:
            assert c['engine']==ORIGINAL and report['ok'] and c['hard']==(key=='strict')
            if key=='strict':
                assert [r['bytes']for _,r in c['seed']['measured']]==[64*2**20,128*2**20,4*2**20]
            for a in c['actors']:
                assert a['attempts']==a['done']==58 and not a['failures'] and a['reads']==4
            released=dict(report['released'])
            assert released['output']['n']==1 and released['archive']['n']==3
    ops=proof('operations-136')
    for key,n in [('operations',6),('more',5),('runtime',4)]:
        d=ops[key]
        assert d['script']==dig(t/d['test']) and d['engine']==ENG and not d['inference'] and d['shell']==0
        assert len(d['groups'])==n and d['calls']==sum(g['count']for g in d['groups'])
        for g in d['groups']:
            for event in g['steps']:
                assert event['ok'] and event['ms']>=0
                if 'waits' in event:
                    assert type(event['waits'])is int and event['waits']>=0 and event['bytes']>=0
                else:
                    assert key=='more' and type(event['negative']) is bool
            assert sum(1+o.get('waits',0) for o in g['steps'])==g['count']
    o=ops['operations']
    declared=set(o['declared'])
    assert len(declared)==46 and declared <= {v for g in o['groups']for v in g['ops']}
    assert o['groups'][2]['facts']['missingUnitRejected']
    rt={name:f for g in ops['runtime']['groups']for name,f in g['facts'].items()}
    assert set(rt)==set('node python powershell bun typescript c cpp rust csharp wasm sql r julia octave lua matlab'.split())
    assert all(v['value']==('Native result 42' if k in ('matlab','octave') else '42') for k,v in rt.items())
    x=proof('engineering-136')
    assert x['probe']==dig(t/'proof_data_136.py')
    assert x['after']==x['checks']==len(x['rows'])==85 and x['before']==48
    assert sum(row[0] for row in x['rows'].values())==48 and all(row[1] for row in x['rows'].values())
    tested=x['examples']
    assert len(tested['calls'])==27
    assert tested['csv']==dict(total=100,withQuantity=95,missing=[63,95,96,97,100],knownSubtotal=137,unknownAtEnd=True,
                               tablePages=10,issues=5,removed=1,changed=1)
    assert tested['estimate']==dict(base='8221.3',updated='10411.5',full='10411.5',recomputed=1,reused=1)
    assert tested['review']==dict(files=2,hits=3,related=1,sources=True)
    z=proof('packages-136')
    assert z['setupTest']==dig(t/'prepare_restricted_136.py')and len(z['setup'])==10 and all(z['setup'].values())
    assert [[x['action'],x['sourceHash']] for x in z['transaction']]==[['start',OLD],['upgrade',NEW],['idempotence',NEW],['rollback',OLD],['candidate',NEW]]
    assert all(x['verified']==179 and x['registered']==1 for x in z['transaction'])
    for k,n in {'automatic':8,'locked':47,'novel':25,'program':11}.items():
        s=z['scenarios'][k]
        assert s['harness']==dig(t/'harness136.py')and s['test']==dig(t/s['testFile'])
        assert s['accepted'] and s['unchanged'] and s['version']==V and not s['inference'] and not s['shell']
        assert s['checked']==len(s['ids'])==n
    novel=z['scenarios']['novel']
    assert novel['modules']==4 and not any(x['imported'] for x in novel['restrictedImports'].values())
    assert novel['bunImports']['workspace']['imported'] and not novel['bunImports']['read-only']['imported']
    preview=proof('preview-ship136')
    assert preview['total']==2400 and preview['accepted'] and not (preview['failures'] or preview['errors'])
    ui=proof('visual-136')
    assert ui['sources']['gallery']['result']==dig(e/'preview-ship136.json')
    assert all(x['stable']for x in ui['observations']) and len(ui['observations'])==17
    assert ui['frameRace']['heightDelta']==ui['frameRace']['contentDelta']==ui['idle']['sizeChanges']==0
    assert len(ui['widths'])==6 and len(ui['interrupt'])==1
    assert {v['scale']for v in ui['widths']}=={1,1.25,1.5,2}
    for screen in ui['widths']:
        assert screen['frames']==['native','summary','first','last','closed','again','return']
    desk=proof('desktop-136')
    assert desk['hwndChecked'] and desk['activeDeskPreserved'] and not desk['inference']
    assert len(desk['scenes'])==45 and desk['samples']>=9000 and desk['history']==dict(actions=36,shown=30,visible=1,groups=5,repeat=6,firstUnsettled=True)
    live=proof('desktop-live-136')
    assert not live['inference'] and live['calls']==live['matchedTabs']==12 and len(live['turns'])==live['groups']==5
    assert live['errorUpdated'] and live['tableUpdated'] and live['expectedFailures']==1
    assert live['spawnedOnce']==3 and live['end']=='QF85' and live['node']=='QF1, QF2'
    assert live['resolved']==dict(bun='11',python='AB',powershell='Э7')
    import math,statistics
    for label,name in (('history-bench','history-bench-135.mjs'),('large-window','history-measure-136.mjs')):
        b=proof(label+'-136')
        assert b['script']==dig(t/name) and b['engines']['B']==dig(engine/'native-code-mode-history.mjs')
        rows=b['pairs']
        assert [x['i'] for x in rows]==list(range(1,21))
        assert Counter((x['phase'],x['order'])for x in rows)=={(p,o):5 for p in ('cold','warm')for o in ('AB','BA')}
        for n,summary in b['summary'].items():
            selected=[x for x in rows if n=='all' or x['phase']==n]
            samples=[sorted(x[k]['ms']for x in selected)for k in 'AB']
            assert len(selected)==summary['n'] and summary['medians']==[round(statistics.median(s),3) for s in samples]
            assert summary['p90']==[round(s[math.ceil(.9*len(s))-1],3)for s in samples]
            assert not summary['timeouts']
        if label=='history-bench':
            assert all(x[v]['linked']==x[v]['shown']==55 and x[v]['sessions']==9 for x in rows for v in 'AB')
        else:
            assert all(x[v]['matched'] and x[v]['size']==74454727 and not x[v]['timeout'] for x in rows for v in 'AB')
    # A rollout with two subsequent corrections cannot be certified by transferring a version number.
    rev=proof('revision-136')
    assert (rev['first'],rev['inventory'],rev['intermediate'],rev['engine'],rev['firstEngine'])==(FIRST,NEW,MID,ENG,ORIGINAL)
    assert dig(e/'first-inventory-136.json')==FIRST
    first=proof('first-inventory-136')
    assert {n.replace(ORIGINAL,ENG)for n in first}==set(catalog)
    base='plugins/native-code-mode/'
    skill=base+'skills/native-execution/SKILL.md'
    choice=base+'native-releases/'+ORIGINAL+'/native-task-choices.mjs'
    assert rev['changed']==[choice,skill]
    assert rev['paths']==[base+n for n in ('agent.mjs','prepare.py','server.mjs')]
    assert dig(e/'first-choice-136.txt')==first[choice] and dig(e/'first-skill-136.txt')==first[skill]
    for n,h in first.items():
        k=n.replace(ORIGINAL,ENG)
        assert (h!=catalog[k])==(n in rev['changed']+rev['paths'])
        if n in rev['paths']:
            assert hashlib.sha256((root/k).read_bytes().replace(ENG.encode(),ORIGINAL.encode())).hexdigest()==h
    assert rev['retained']==len(first)-len(rev['changed'])-len(rev['paths'])==174
    partial=dict(catalog)
    partial[skill]=dig(e/'partial-skill-136.txt')
    assert partial[skill]==rev['partialSkill'] and partial[skill]!=catalog[skill]
    assert hashlib.sha256((json.dumps(partial,ensure_ascii=False,indent=2)+'\n').encode()).hexdigest()==MID
    s=rev['skills']
    assert s['test']==dig(t/'explicit_commands.py') and s['firstReceived']==7280 and s['first']['missing']==[55,57]
    for file,ver,ok in ((e/'partial-skill-136.txt','first',False),(root/skill,'final',True)):
        source=file.read_text('utf-8').split('---',2)[2].strip()
        assert len(source.encode())==s[ver]['body_bytes'] and s[ver]['full']is ok
    assert s['final']['body_bytes']<s['firstReceived']<s['first']['body_bytes']
    injected=proof('injection-ship136')['rows']
    assert {x['key'] for x in injected}=={'baseline'}|{k.name for k in (plugin/'skills').iterdir()if (k/'SKILL.md').is_file()}
    for row in injected:
        k=row['key']
        assert row['received']==([]if k=='baseline'else[k])
        if k=='baseline':continue
        body=row['body'][k]
        assert row['selected'] and body['full'] and body['complete_body'] and body['matched']==body['lines'] and not body['missing']
        assert len((plugin/'skills'/k/'SKILL.md').read_text('utf8').split('---',2)[2].strip().encode())==body['body_bytes']
    lib=proof('libraries-136')
    assert lib['inventory']==NEW and lib['test']==dig(t/'catalog-field-136.mjs') and not lib['inference']
    assert lib['cases']==dig(t/'field-136.json') and lib['runner']==dig(t/'field-136.js')
    tasks=load(t/'field-136.json')
    assert len(tasks)==len(lib['rows'])==24
    assert Counter(v[1] for v in tasks)==dict(python=10,node=6,bun=4,powershell=4)
    for i,(target,observation) in enumerate(zip(tasks,lib['rows'])):
        assert observation['id']==i and observation['language']==target[1] and observation['expected']==observation['recommended']==target[2]
        assert observation['baselineCalculated']
    assert {v['expected']for v in lib['rows'] if not v['baseline']}=={'fflate','iconv-lite'}
    return True
if __name__=='__main__':
    verify()
    print('Native 1.0.36 OK')
