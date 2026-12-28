"""Validate a sealed kit, including all preceding files and proof from the selected build."""
from pathlib import Path
from collections import Counter
import json,hashlib,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot136 as prior
V='1.0.37'
ENG='native-51caf9b30cba8a75'
NEW='9d8941398a2f80feba643adb39ec75edf20d5c2b2e0d1a1c31b614a01089509b'
OLD='de0ccb1a54cc7390eb27acf56323a4c5aa0f9c98e53c89fac9cc47b837c31c75'
TRACKED=frozenset("""
README.md docs/release-1.0.37.md docs/architecture-137.md docs/verification-137.md tools/package_release.py
tests/check_release.py tests/check_137.py tests/snapshot136.py tests/stamp_137.py tests/measures_137.py
tests/auto137.py tests/batch137.py tests/cli_lifecycle137.py tests/harness137.py tests/help-list-137.mjs
tests/known_packages137.py tests/new_packages137.py tests/real_routes137.py
""".split())
RECEIPTS=frozenset("""
inventory-136.json regression-137.json visual-137.json pressure-137.json operations-137.json
engineering-137.json packages-137.json desktop-137.json desktop-live-137.json choices-137.json
preview-ship137.json commands-ship137.json injection-ship137.json marketplace-ship137.json
routes-ship137.json benchmarks-137.json coverage-137.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    root=root.resolve()
    e=root/'evidence';t=root/'tests';plugin=root/'plugins/native-code-mode'
    def proof(name):return load(e/(name+'.json'))
    if root!=ROOT:
        for f in ['tests/check_137.py','evidence/release-137.json','evidence/manifest-136.txt']:
            assert dig(root/f)==dig(ROOT/f)
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-136.json')==OLD
    assert load(plugin/'plugin.json')['version']==V==load(plugin/'.codex-plugin/plugin.json')['version']
    catalog=load(root/'inventory.json')
    assert len(catalog)==180 and prior.engine(root)==ENG
    assert all(dig(root/n)==v for n,v in catalog.items())
    engine=plugin/'native-releases'/ENG
    data={p.relative_to(engine).as_posix():dig(p) for p in engine.rglob('*')if p.is_file()and '__pycache__' not in p.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    receipt=proof('release-137')
    assert receipt==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    assert verify_examples(root)
    for key in ('benchmarks','coverage'):
        v=proof(key+'-137')
        assert v['inventory']==NEW and v.get('previous',v.get('old'))==OLD and not v['inference']
    b=proof('benchmarks-137')
    assert b['method']==dig(t/'measures_137.py') and b['script']==dig(t/'reuse-136.js')
    assert b['pages']['encoding']=='o200k_base'
    for k,size in [('kns',200),('pages',120)]:
        assert b[k]['entry']==dig(plugin/'server.mjs')
        assert len(b[k]['records'])==size and all(r['ms']>0 for r in b[k]['records'])
    assert b['turns']==320
    assert all(v['total']==62 and not v['failures']and v['stable']for v in b['selection']['summary'].values())
    from measures_137 import coverage
    assert coverage(proof('coverage-137'),proof('operations-137')['operations']['declared'])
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
        r=proof(name+'-ship137')
        assert r['inventory']==NEW
        if name=='commands':
            assert len(r['commands'])==22 and r['unchanged'] and not r['modelRequests']
        elif name=='injection':
            assert not r['failures'] and r['unchanged'] and len(r['rows'])==23 and not r['model_requests']
        elif name=='marketplace':
            assert r['files']==r['checkedAgain']==179 and r['unchanged'] and r['accepted'] and r['sessions']==2
            assert len(r['steps'])==5 and all(x['ok']for x in r['steps'])and r['calls']>=20
        else:
            assert r['test']==dig(t/'real_routes137.py') and r['verified'] and r['ranks']==[1]*13 and r['actions']['ref']==['42','63','42']
    m=proof('regression-137')
    assert m['inventory']==NEW and m['passed'] and len(m['suite'])==38
    for name,d in m['suite'].items():
        stats=d['summary']
        assert d['ok']and stats['tests']==stats['pass']==len(d['cases'])and not any(stats[k]for k in ('fail','skipped','todo','cancelled'))
        assert d['file']==dig(t/(name+'.mjs'))
    assert sum(d['summary']['tests']for d in m['suite'].values())==702
    assert r['inference'] is False and r['calls']==36 and len(r['boundary'])==10 and len(r['workbench'])==6
    for topic in ('choices','operations','engineering','packages','pressure','visual','desktop','desktop-live'):
        assert proof(topic+'-137')['inventory']==NEW
    p=proof('pressure-137')['tests']
    assert set(p)=={'final','tight'}
    assert p['final']['seed']['measured']==proof('pressure-136')['tests']['old1']['seed']['measured']==[
        ['output',{'n':64,'bytes':319701}],['archive',{'n':10698,'bytes':134196513}],
        ['view-wave',{'n':701,'bytes':4193660}]]
    for key,c in p.items():
        assert c['test']==dig(t/'capacity-calls-136.js') and c['scenario']==dig(t/'capacity-scenario-136.mjs')
        assert c['overlap']>0 and len(c['actors'])==2
        report=c['verify']
        assert report['oldOutput'] and report['oldArchive'] and report['oldTabs']
        assert c['engine']==ENG and report['ok'] and c['hard']==(key=='tight')
        if key=='tight':
            assert [r['bytes']for _,r in c['seed']['measured']]==[64*2**20,128*2**20,4*2**20]
        for a in c['actors']:
            assert a['attempts']==a['done']==58 and not a['failures'] and a['reads']==4
        released=dict(report['released'])
        assert released['output']['n']==1 and released['archive']['n']==3
    ops=proof('operations-137')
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
    x=proof('engineering-137')
    assert x['probe']==dig(t/'proof_data_136.py')
    assert x['after']==x['checks']==len(x['rows'])==85 and x['before']==85
    assert sum(row[0] for row in x['rows'].values())==85 and all(row[1] for row in x['rows'].values())
    tested=x['examples']
    assert len(tested['calls'])==27
    assert tested['csv']==dict(total=100,withQuantity=95,missing=[63,95,96,97,100],knownSubtotal=137,unknownAtEnd=True,
                               tablePages=10,issues=5,removed=1,changed=1)
    assert tested['estimate']==dict(base='8221.3',updated='10411.5',full='10411.5',recomputed=1,reused=1)
    assert tested['review']==dict(files=2,hits=3,related=1,sources=True)
    z=proof('packages-137')
    assert z['setupTest']==dig(t/'prepare_restricted_136.py')and len(z['setup'])==10 and all(z['setup'].values())
    assert [[x['action'],x['sourceHash']] for x in z['transaction']]==[['start',OLD],['upgrade',NEW],['idempotence',NEW],['rollback',OLD],['candidate',NEW]]
    assert all(x['verified']==(179 if x['sourceHash']==OLD else 180) and x['registered']==1 for x in z['transaction'])
    for k,n in {'automatic':8,'locked':47,'novel':25,'program':11,'combined':6}.items():
        s=z['scenarios'][k]
        assert s['harness']==dig(t/'harness137.py')and s['test']==dig(t/s['testFile'])
        assert s['accepted'] and s['unchanged'] and s['version']==V and not s['inference'] and not s['shell']
        assert s['checked']==len(s['ids'])==n
    novel=z['scenarios']['novel']
    assert novel['modules']==4 and not any(x['imported'] for x in novel['restrictedImports'].values())
    assert novel['bunImports']['workspace']['imported'] and not novel['bunImports']['read-only']['imported']
    preview=proof('preview-ship137')
    assert preview['total']==2400 and preview['accepted'] and not (preview['failures'] or preview['errors'])
    ui=proof('visual-137')
    assert ui['sources']['gallery']['result']==dig(e/'preview-ship137.json')
    assert all(x['stable']for x in ui['observations']) and len(ui['observations'])==17
    assert ui['frameRace']['heightDelta']==ui['frameRace']['contentDelta']==ui['idle']['sizeChanges']==0
    assert len(ui['widths'])==6 and len(ui['interrupt'])==1
    assert {v['scale']for v in ui['widths']}=={1,1.25,1.5,2}
    for screen in ui['widths']:
        assert screen['frames']==['native','summary','first','last','closed','again','return']
    assert z['scenarios']['combined']['calls']==2 and z['scenarios']['combined']['sizes']==[12,12]
    desk=proof('desktop-137')
    assert desk['hwndChecked'] and desk['activeDeskPreserved']and not desk['inference']
    assert len(desk['scenes'])==84 and desk['samples']>=6000
    assert desk['history']==dict(actions=36,shown=30,visible=1,groups=5,repeat=22,firstUnsettled=False)
    track=desk['guestObservations']
    assert len(track)==44 and sum(i['arrived']for i in track.values())==9
    assert all(m['created']==m['arrived']<=1 for m in track.values())
    assert track['history-repeat-q']['before']==0 and track['history-repeat-q']['arrived']==1
    assert all(len(m['visible'])<=1 and all(len(x[1])<=1 for x in m['samples'])for m in desk['scenes'].values())
    assert all(m['visible']==[215]and m['tabs']==35 for k,m in desk['scenes'].items()if k.startswith('history-repeat-'))
    assert len(desk['earlyExtraInsertions'])==4
    assert all(track[k]['arrived']==0 for k in ('batch-repeat-r','table-repeat-r'))
    live=proof('desktop-live-137')
    assert live['app']==desk['app'] and desk['engine']==live['engine']==ENG and live['unchanged']and not live['inference']
    assert len(live['tabs'])==15 and len(live['images'])==26 and live['firstWaiting']==[0,9,13]
    assert all(v['content']and v['overflow']<=0 for v in live['tabs'])
    assert [len(v['labels'])for v in live['items']]==[1,1,4,3,1]and sum(v['failed']for v in live['items'])==1
    assert [v['language']for v in live['choices']]==['node','bun','python','powershell']
    c=proof('choices-137')
    assert c['previous']==OLD and c['unchangedSingles']['count']==86 and not c['unchangedSingles']['diff']
    assert c['old']['choice']==c['current']['choice']==['PSScriptAnalyzer','powershell']
    assert not c['old'].get('list')and c['current']['list']==c['explicit']['list']==[['networkx','python'],['PSScriptAnalyzer','powershell'],['iconv-lite','node'],['fflate','bun']]
    oldnames={k.replace(prior.OLD,ENG):h for k,h in proof('inventory-136').items()}
    assert sorted(set(catalog)-set(oldnames))==c['added']and len(c['added'])==1
    assert sorted(k for k,h in oldnames.items()if catalog[k]!=h)==c['changed']and len(c['changed'])==15
    injected=proof('injection-ship137')['rows']
    assert {x['key'] for x in injected}=={'baseline'}|{k.name for k in (plugin/'skills').iterdir()if (k/'SKILL.md').is_file()}
    for row in injected:
        k=row['key']
        assert row['received']==([]if k=='baseline'else[k])
        if k=='baseline':continue
        body=row['body'][k]
        assert row['selected'] and body['full'] and body['complete_body'] and body['matched']==body['lines'] and not body['missing']
        assert len((plugin/'skills'/k/'SKILL.md').read_text('utf8').split('---',2)[2].strip().encode())==body['body_bytes']
    return True
if __name__=='__main__':
    verify()
    print('Native 1.0.37 OK')
