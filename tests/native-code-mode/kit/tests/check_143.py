"""Verify the release from a clean copy. The check does not launch agents, access a profile or use the network."""
from pathlib import Path
import hashlib,json,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot142 as prior
import measures_143
V='1.0.43'
ENG='native-5abbea1abdb2b5d9'
NEW='72c24ecacf2e46e9b05fcb61a997c05d82d21a4ed2c34d418855cbc7a23c69fd'
OLD='707247258149b93ef97e47fa558cf71577413f923c23d03a73234ced020a311e'
TRACKED=frozenset("""
README.md docs/usage.md docs/architecture-137.md docs/architecture-141.md docs/release-1.0.43.md docs/architecture-143.md docs/verification-143.md
tests/guest-contract-143.mjs tests/guest_edits143.py tests/guest_live143.py
tests/tail_143.py tests/task-context-143.mjs tests/selection-cases-143.json tests/holdout-cases-143.json
tests/selected_methods143.py tests/verify_contexts_143.py
tests/check_release.py tests/harness138.py tests/real_routes138.py tests/stamp_140.py tests/check_143.py tests/measures_143.py
tests/language-paths-142.mjs tests/additional_142.py tests/examples-142.json tests/verify_samples_143.py tests/table-native-143.mjs tests/table-node-142.mjs
tests/paired_143.py tests/cold_143.py tests/focus-141.mjs tests/duplicates_141.py tests/snapshot142.py tools/package_release.py
""".split())
RECEIPTS=frozenset("""
guests-143.json edits-143.json focus-143.json cold-143.json language-paths-143.json languages-143.json csv-143.json
contexts-143.json methods-143.json python-tail-143.json
steps-143.json
inventory-142.json benchmarks-143.json regression-143.json selection-143.json packages-143.json desktop-143.json
commands-field143.json injection-field143.json marketplace-field143.json routes-field143.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Нужен обычный Python без -O')
    root=root.resolve()
    e=root/'evidence'
    t=root/'tests'
    p=root/'plugins/native-code-mode'
    if root!=ROOT:
        assert dig(t/'check_143.py')==dig(ROOT/'tests/check_143.py')
        assert dig(e/'release-143.json')==dig(ROOT/'evidence/release-143.json')
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-142.json')==OLD
    assert prior.engine(root)==ENG and load(p/'plugin.json')['version']==load(p/'.codex-plugin/plugin.json')['version']==V
    cat=load(root/'inventory.json')
    assert len(cat)==187 and all(dig(root/n)==v for n,v in cat.items())
    eng=p/'native-releases'/ENG
    data={f.relative_to(eng).as_posix():dig(f)for f in eng.rglob('*')if f.is_file() and '__pycache__'not in f.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    assert load(e/'release-143.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    def get(label):
        data=load(e/(label+'.json'))
        assert data['inventory']==NEW,label
        return data
    test=get('regression-143')
    assert test['engine']==ENG and len(test['suites'])==41
    for name,s in test['suites'].items():
        c=s['result']
        assert dig(t/s['file'])==s['sha'] and c['pass']==c['tests']==len(s['names']) and not sum(c[x] for x in ['fail','cancelled','skipped','todo']),name
    assert sum(s['result']['pass']for s in test['suites'].values())==874
    reuse=test['repeat']
    assert reuse['engine']==ENG and dig(t/'reuse_140.py')==reuse['test'] and len(set(reuse['passed']))==41
    for language in ['node','python','powershell','bun']:
        assert all(language+' '+x in reuse['passed']for x in ('failed source','one-line repair','automatic receipt','original success'))
    assert all(dig(t/n)==h for n,h in test['extra']['files'].items())
    results=test['extra']['results']
    r=results['range-check-139.mjs']
    assert (r['hits'],r['controls'],r['adverse'])==(15,24,0) and all(v['ok']for v in r['records'])
    r=results['search-holdout-138.mjs']
    assert (r['hits'],r['controls'],r['undesired'])==(26,6,0) and all(v['ok']for v in r['rows'])
    r=results['project-choices-140.mjs']
    assert r['actions']==3 and r['invalidRequests']==r['preventedDispatches']==7
    r=results['shortcuts_140.mjs']
    assert r['direct']==8 and r['unnecessaryReads']==r['unnecessaryProbes']==0 and r['libraryLookup'] and r['projectLookup']
    assert all(v['ok']for v in results['routes-138.mjs']['checks'])
    assert 'linear growth: OK' in results['duplicates_141.py']['result']
    steps=test['deployment']
    assert [d['action']for d in steps]==['start','upgrade','idempotence','rollback','candidate']
    for n,d in enumerate(steps):
        cur=n not in (0,3)
        assert d['sourceHash']==(NEW if cur else OLD) and d['registered']==1 and d['verified']==187
        assert d['engine']==(ENG if cur else prior.OLD) and d['version']==(V if cur else '1.0.42')
    m=get('marketplace-field143')
    assert m['version']==V and m['accepted'] and m['unchanged'] and not m['inference']
    assert m['files']==m['checkedAgain']==186 and m['sessions']==2 and m['calls']==26
    routes=get('routes-field143')
    assert routes['cli']==m['cli'] and routes['verified'] and not routes['inference'] and routes['calls']==36 and len(routes['prompts'])==13
    commands=get('commands-field143')
    injection=get('injection-field143')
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
    pk=get('packages-143')
    assert pk['cli']==m['cli'] and not pk['model'] and not pk['shell']
    assert set(pk['tests'])=={'automatic','locked','novel','program','projects','batch'}
    from collections import Counter
    events=get('steps-143')
    routes={
        'automatic':dict(auto=5,node=6,typescript=1,kit=1,help=1),
        'locked':dict(catalog=26,kit=1,help=18,node=11,script_path=4,bun=6,python=6,powershell=6),
        'novel':dict(catalog=11,help=21,script_path=4,node=4,python=4,bun=4,powershell=4,kit=2),
        'program':dict(catalog=6,help=5,script_path=5),
        'projects':dict(kit=1,help=1,node=3,bun=3),
        'batch':dict(help=2)}
    assert set(routes)==set(events['groups'])==set(pk['tests'])
    assert events['automaticExpectedFailure']=='ambiguous-refused' and 'ambiguous-refused' in pk['tests']['automatic']['checks']
    for label,tests,calls in [('automatic',8,14),('locked',47,78),('novel',25,54),('program',11,16),('projects',3,8),('batch',6,2)]:
        x=pk['tests'][label]
        assert dig(t/x['runner'])==x['test'] and x['harness']==dig(t/'harness138.py')
        assert len(set(x['checks']))==tests==len(x['results'])
        g=events['groups'][label]
        assert g['source']==x['source'] and len(g['connections'])==x['sessions']
        steps=[row for conn in g['connections']for cell in conn for row in cell]
        assert len(steps)==x['calls'] and len(steps)==calls+sum(key=='job_id' for key,status in steps)
        assert Counter(k for k,s in steps if k!='job_id')==routes[label]
        assert [(k,s)for k,s in steps if s!='completed']==([('auto','failed')] if label=='automatic'else [])
        for conn in g['connections']:
            for cell in conn:
                for i,(k,status) in enumerate(cell):
                    if k=='job_id':
                        assert status=='completed' and any(r!='job_id' and state=='completed'for r,state in cell[:i])
    assert len(pk['projects'])==6 and {v[1]for v in pk['projects']}=={'node','bun'}
    assert sum(sum(counts.values()) for counts in routes.values())==172
    # The first number indexes a request in the batch. Both runtimes visit both projects.
    assert pk['projects']==[[i,'bun' if i in (1,2) else 'node',['2.0.1','7.0.3'][i%2]] for i in [0,1,2,3,0,1]]
    rr=pk['restricted']
    assert rr['engine']==ENG and rr['missingIsolated'] and rr['baseIsolated'] and len(rr['results'])==6
    assert all((r['got']==r['want']if r['language']=='node'else r['denied']=='EPERM'and r['got']is None) for r in rr['results'])
    assert all(not v['imported']for v in pk['policy'].values())
    ui=get('desktop-143')
    assert ui['cli']==m['cli'] and ui['focusKept'] and ui['nativeUnchanged'] and ui['isolated'] and ui['sameProfile'] and ui['scale']==1.25
    assert ui['otherSettingsChanged']==[] and not ui['rulesChangedDuringTest']
    collapsed,opened,again=ui['turns']['dup']['cardHeights']
    assert 0<collapsed==again<opened and ui['turns']['dup']['centered']
    assert not ui['inference'] and ui['acceptedRequests']==30 and len(ui['turns'])==15 and ui['turns']['dup']['projected']==[4,6]
    for key,v in ui['turns'].items():
        assert v['visible']==1 and v['finishMs']>0 and v['selected'] and not v['overflow']
        assert v['panels'] and all(not p['overflow']for p in v['panels'])
    h=ui['controls']
    assert {v['language']:v['checkedResult']for v in h.values()if 'language'in v}=={'javascript':'QF1, QF2','typescript':'11','python':'AB','powershell':'Э7'}
    assert h['history-view-base']['mounted']==h['history-view-base']['visible']==1
    assert all(h['history-repeat-'+name]['mounted']==0 for name in ['one','two'])
    assert all(h[k+'-view-start']['visible']==0 for k in ('named','unnamed','problem'))
    assert h['recovery-view-start']['visible']==1
    assert h['history-closetab-last']['tabs']+1==h['history-view-base']['tabs']
    assert h['timeout-expand-page']['height']==h['timeout-expand-repeat']['height']>h['timeout-fold-parent']['height']
    assert all(h[k]['switched']for k in ['batch-tab0-parent','batch-tab1-python','batch-tab2-second','batch-tab3-third','batch-tab4-fourth','timeout-tab2-wait','timeout-tab3-read','timeout-fold-parent','timeout-expand-repeat','table-next-more','table-byquantity-sort'])
    assert get('selection-143')['previous']==OLD
    # Independently compare every execution, correction and rejected conflicting edit.
    g=get('guests-143')
    edits=get('edits-143')
    base=get('languages-143')['executed']
    data=load(t/'examples-142.json')
    expected={'c':'4098,63,2200,400','cpp':'16 20 32 63','csharp':'2469','rust':'19','r':'5 3',
        'julia':'3 5','octave':'1 4 1','lua':'4,5','wasm':'24','matlab':'9 3','sql':'A = 4100, B = 910'}
    assert g['version']==edits['version']==V and g['examples']==len(expected)==11
    assert g['cli']==edits['cli']==m['cli']
    assert g['source']==dig(t/'guest_live143.py') and edits['source']==dig(t/'guest_edits143.py')
    assert set(base)==set(edits['checks'])==set(data)==set(expected)
    rows=g['checks']
    assert len(rows)==19 and rows['all']['states']==dict.fromkeys(['node','bun','python','powershell',*expected],'found')
    assert rows['filter']['matched']==['sql','wasm','lua']
    assert rows['roslyn']['observed']==[37,89,42] and rows['parallel']['distinct']==3
    assert rows['reject']['rejected']==5 and rows['user-name']['preserved']
    assert rows['i64']['exact'] and not rows['report']['internalShown']
    for k,goal in expected.items():
        x=rows['isolated-'+k]; y=edits['checks'][k]
        assert x['isolated'] and x['exit']==0 and x['output']==base[k]['output']==y['old']==data[k]['expected']
        assert y['new']==goal!=y['old'] and y['conflict'] and y['calls']>=3 and y['ms']>0
        assert y['full']==len(data[k]['code'].encode()) and y['patch']>0 and 1<=y['line']<=len(data[k]['code'].splitlines())
        sample=data[k]
        request=dict(title=sample['title'],language=k,mode='isolated',code=sample['code'],
                     timeout_ms=210000 if k=='matlab'else 95000,yield_after_ms=1750)
        if sample.get('inputs'):request['inputs']=sample['inputs']
        if k=='wasm':
            assert sample['inputs']=={'args':['181']} and int('181').bit_count()==int(sample['expected'])
            request['inputs']={'args':[181],'export':'main'}
        assert sorted(x['public'])==sorted(request.get('inputs',{})),k
        encoded=json.dumps([request],ensure_ascii=False,separators=(',',':')).encode()
        assert x['wire']==hashlib.sha256(encoded).hexdigest(),k
    assert {k for k in ('diag','calibrate','dup','page','batch','error') if k in ui['turns']}=={'diag','calibrate','dup','page','batch','error'}
    assert len(h)==33 and all(len(s['image'])==len(s['source'])==64 for s in [*h.values(),*ui['turns'].values()])
    assert ui['turns']['diag']['discovery']=={'node':'found','bun':'found','r':'found'}
    assert ui['turns']['calibrate']['measuredCoefficients']==[4,3]
    for name in ['node','python','bun','page','calibrate']:
        src=ui['turns'][name]['panels'][0]
        assert src['tokens']>=6 and src['colors']>=3
    import verify_samples_143
    verify_samples_143.verify(root)
    measures_143.verify(root)
    import verify_contexts_143
    verify_contexts_143.verify(root)
    return True
if __name__=='__main__':
    verify()
    print('1.0.43. Проверены согласованность поставки, выбор, повтор кода, среды проектов, установка, интерфейс и парные измерения.')
