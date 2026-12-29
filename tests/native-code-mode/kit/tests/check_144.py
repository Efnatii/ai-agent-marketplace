"""Check original evidence and observed results, with no network, environment or model dependencies."""
from pathlib import Path
import hashlib,json,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot143 as prior
import measures_144
V='1.0.44'
ENG='native-1513fc3180b16f02'
NEW='ab6a7834a5483ffb6a6c82b13c574154d8b76aa64f0633a70ccd744539e192d5'
OLD='72c24ecacf2e46e9b05fcb61a997c05d82d21a4ed2c34d418855cbc7a23c69fd'
TRACKED=frozenset("""
README.md docs/architecture-137.md docs/architecture-141.md docs/release-1.0.44.md docs/verification-144.md docs/architecture-144.md
tests/harness138.py tests/real_routes138.py tests/stamp_140.py tests/snapshot143.py tests/paired_144.py tests/cold_144.py
tests/tail_144.py tests/file_timing144.py tests/file_replay144.py tests/bun-entry-144.mjs tests/negative_144.py
tests/check_release.py tests/check_144.py tests/measures_144.py tools/package_release.py
""".split())
RECEIPTS=frozenset("""
inventory-143.json benchmarks-144.json powershell-tail-144.json bun-timing-144.json effects-144.json module-144.json regression-144.json
commands-field144.json injection-field144.json marketplace-field144.json routes-field144.json
guests-144.json edits-144.json languages-144.json methods-144.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify_effect(x,old):
    assert x['inventory']==(OLD if old else NEW)
    cases=x['cases']
    assert set(cases)==set('node-esm node-cjs bun-ts bun-js bun-tsx python powershell'.split())
    for k,v in cases.items():
        bad=old and k.startswith('bun-')
        assert len(v['runs'])==5 and v['retained'] is (not bad)
        assert v['confirmed']==(2 if bad else 5)
        hashes=[]
        for i,r in enumerate(v['runs']):
            assert r['seq']==i and r['mode']==('isolated' if i==3 else 'default')
            assert r['exit']==0 and not r['failed'] and r['ms']>0 and r['calls']>=1 and not r['err']
            assert r['wanted']==('v1' if i<2 else 'v2') and r['argument']=='arg'+str(i)
            hashes.append(r['source'])
            if bad and i not in (0,3):
                assert not r['confirmed'] and not r['added'] and r['stdout']=='Запуск завершён.'
            else:
                token='/'.join(['2' if i==3 else '1',r['wanted'],r['argument']])
                assert r['confirmed'] and r['added']==token and r['stdout']=='DONE/'+token
        assert hashes[0]==hashes[1]!=hashes[2]==hashes[3]==hashes[4]
    assert len(x['counter'])==6
    expected=[]
    for i,r in enumerate(x['counter']):
        assert r['i']==i and r['exit']==0 and r['session']==(None if i==4 else 'main')
        if old and i not in (0,4):
            assert r['stdout']=='Запуск завершён.'
        else:
            tag='/'.join(['2' if i==4 else '1','alpha' if i<2 else 'beta','73' if i<3 else '89',str(i)])
            assert r['stdout']=='OBSERVED='+tag
            expected.append(tag)
        assert r['observed']==expected
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Нужен обычный Python без -O')
    root=root.resolve()
    e=root/'evidence'
    t=root/'tests'
    p=root/'plugins/native-code-mode'
    if root!=ROOT:
        assert dig(t/'check_144.py')==dig(ROOT/'tests/check_144.py')
        assert dig(e/'release-144.json')==dig(ROOT/'evidence/release-144.json')
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-143.json')==OLD
    assert prior.engine(root)==ENG and load(p/'plugin.json')['version']==load(p/'.codex-plugin/plugin.json')['version']==V
    cat=load(root/'inventory.json')
    assert len(cat)==187 and all(dig(root/n)==v for n,v in cat.items())
    eng=p/'native-releases'/ENG
    data={f.relative_to(eng).as_posix():dig(f)for f in eng.rglob('*')if f.is_file() and '__pycache__'not in f.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    assert load(e/'release-144.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    def get(label):
        obj=load(e/(label+'.json'))
        assert obj['inventory']==NEW,label
        return obj
    test=get('regression-144')
    assert test['engine']==ENG and len(test['suites'])==41
    for name,s in test['suites'].items():
        c=s['result']
        assert dig(t/s['file'])==s['sha'] and c['pass']==c['tests']==len(s['names']) and not sum(c[x] for x in ['fail','cancelled','skipped','todo']),name
    assert sum(s['result']['pass']for s in test['suites'].values())==874
    route=test['transaction']
    assert [x['action']for x in route]==['start','upgrade','idempotence','rollback','candidate']
    for row,d in zip(route,[OLD,NEW,NEW,OLD,NEW]):
        assert row['sourceHash']==d and row['registered']==1 and row['verified']==187
        assert (row['engine'],row['version'])==((prior.OLD,'1.0.43') if d==OLD else (ENG,V))
    assert test['priorDesktop']==dig(e/'desktop-143.json')
    oldcat=load(e/'inventory-143.json')
    assert len(test['view'])==3
    for name,h in test['view'].items():
        assert data[name]==oldcat['plugins/native-code-mode/native-releases/'+prior.OLD+'/'+name]==h
    m=get('marketplace-field144')
    assert m['version']==V and m['accepted'] and m['unchanged'] and not m['inference']
    assert m['files']==m['checkedAgain']==186 and m['sessions']==2 and m['calls']==26
    routes=get('routes-field144')
    assert routes['cli']==m['cli'] and routes['verified'] and not routes['inference'] and routes['calls']==36 and len(routes['prompts'])==13
    commands=get('commands-field144')
    injection=get('injection-field144')
    skills=commands['commands']
    assert commands['unchanged'] and len(skills)==22 and not commands['modelRequests']
    auto={s['command'][1:]for s in skills if not s['exclusive']}
    assert auto=={'native-'+n for n in 'compare edit env execution find index jobs query read recipe'.split()}
    assert injection['unchanged'] and not injection['failures'] and not injection['model_requests']
    baseline,*probes=injection['rows']
    assert baseline['summary_names']==len(auto) and not baseline['received']
    assert len(probes)==22 and {row['key']for row in probes}=={s['command'][1:]for s in skills}
    for row in probes:
        key=row['key']
        assert row['received']==[key] and row['body'][key]['complete_body'] and row['body'][key]['full'] and not row['body'][key]['missing']
    # Independently compare every execution, correction and rejected conflicting edit.
    g=get('guests-144')
    edits=get('edits-144')
    base=get('languages-144')['executed']
    programs=load(t/'examples-142.json')
    expected={'c':'4098,63,2200,400','cpp':'16 20 32 63','csharp':'2469','rust':'19','r':'5 3',
        'julia':'3 5','octave':'1 4 1','lua':'4,5','wasm':'24','matlab':'9 3','sql':'A = 4100, B = 910'}
    assert g['version']==edits['version']==V and g['examples']==len(expected)==11
    assert g['cli']==edits['cli']==m['cli']
    assert g['source']==dig(t/'guest_live143.py') and edits['source']==dig(t/'guest_edits143.py')
    assert set(base)==set(edits['checks'])==set(programs)==set(expected)
    rows=g['checks']
    assert len(rows)==19 and rows['all']['states']==dict.fromkeys(['node','bun','python','powershell',*expected],'found')
    assert rows['filter']['matched']==['sql','wasm','lua']
    assert rows['roslyn']['observed']==[37,89,42] and rows['parallel']['distinct']==3
    assert rows['reject']['rejected']==5 and rows['user-name']['preserved']
    assert rows['i64']['exact'] and not rows['report']['internalShown']
    for k,goal in expected.items():
        x=rows['isolated-'+k]; y=edits['checks'][k]
        assert x['isolated'] and x['exit']==0 and x['output']==base[k]['output']==y['old']==programs[k]['expected']
        assert y['new']==goal!=y['old'] and y['conflict'] and y['calls']>=3 and y['ms']>0
        assert y['full']==len(programs[k]['code'].encode()) and y['patch']>0 and 1<=y['line']<=len(programs[k]['code'].splitlines())
        sample=programs[k]
        request=dict(title=sample['title'],language=k,mode='isolated',code=sample['code'],
                     timeout_ms=210000 if k=='matlab'else 95000,yield_after_ms=1750)
        if sample.get('inputs'):request['inputs']=sample['inputs']
        if k=='wasm':
            assert sample['inputs']=={'args':['181']} and int('181').bit_count()==int(sample['expected'])
            request['inputs']={'args':[181],'export':'main'}
        assert sorted(x['public'])==sorted(request.get('inputs',{})),k
        encoded=json.dumps([request],ensure_ascii=False,separators=(',',':')).encode()
        assert x['wire']==hashlib.sha256(encoded).hexdigest(),k
    methods=get('methods-144')
    import selected_methods143 as lib
    assert methods['test']==dig(t/'selected_methods143.py') and methods['cli']==m['cli']
    assert [r['id']for r in methods['rows']]==[a[0] for a in lib.samples] and len(lib.samples)==10
    for row in methods['rows']:lib.check(row)
    assert not methods['inference'] and all(v['succeeded']for v in methods['rounds'].values())
    fx=get('effects-144')
    assert not fx['inference']
    for tag in ('old','new'):
        z=fx[tag]
        assert z['cli']==m['cli'] and z['test']==dig(t/'file_replay144.py')
        verify_effect(z,tag=='old')
    for name in fx['old']['cases']:
        a,b=(fx[f]['cases'][name]for f in ('old','new'))
        assert [r['source']for r in a['runs']]==[r['source']for r in b['runs']]
    before,after=fx['build']
    assert before['sources']==after['sources'] and len(before['sources'])==4
    expected=before['runs'][0]['response']
    assert '12' in expected and before['runs'][2]['response']=='Запуск завершён.'
    assert [r['response']for r in before['runs'][:2]+after['runs']]==[expected]*5
    for v in (before,after):
        assert [r['mode']for r in v['runs']]==['session','isolated','session']
        assert all(r['exit']==0 and len(r['file'])==64 for r in v['runs'])
    q=get('module-144')
    assert q['adapter']==data['native-bun-entry.mjs'] and q['driver']==dig(t/'bun-entry-144.mjs') and q['cli']==m['cli']
    res=q['result']
    assert res['calls']==93 and res['effects']==88 and res['cache']>0
    assert set(res['passed'])==set('entry-twice warm-dependency reexport-after-edit throw-no-retry entry-repair failed-dependency-repaired missing-dependency-restored syntax-repaired repeat-eighty stable-cache warm-package cjs-twice file-preserved'.split())
    measures_144.verify(root)
    return True
if __name__=='__main__':
    verify()
    print('Native 1.0.44. Проверены повторы файлов, локальные зависимости, семантика ответов, среды, установка и замеры.')
