"""Verify the release from a clean copy. The check does not launch agents, access a profile or use the network."""
from pathlib import Path
import hashlib,json,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot141 as prior
import measures_142
V='1.0.42'
ENG='native-cd254097f30f6abd'
NEW='707247258149b93ef97e47fa558cf71577413f923c23d03a73234ced020a311e'
OLD='4936f8810080e44b3b459851e21ed3c7611ab7e2881d3a9ee08a923e3e602950'
TRACKED=frozenset("""
README.md docs/usage.md docs/architecture-137.md docs/architecture-141.md docs/release-1.0.42.md docs/architecture-142.md docs/verification-142.md
tests/check_release.py tests/harness138.py tests/real_routes138.py tests/stamp_140.py tests/check_142.py tests/measures_142.py
tests/language-paths-142.mjs tests/additional_142.py tests/examples-142.json tests/verify_samples_142.py tests/table-native-142.mjs tests/table-node-142.mjs
tests/paired_142.py tests/cold_142.py tests/focus-141.mjs tests/duplicates_141.py tests/snapshot141.py tools/package_release.py
""".split())
RECEIPTS=frozenset("""
focus-142.json cold-142.json language-paths-142.json languages-142.json csv-142.json
inventory-141.json benchmarks-142.json regression-142.json selection-142.json packages-142.json desktop-142.json
commands-field142.json injection-field142.json marketplace-field142.json routes-field142.json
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
        assert dig(t/'check_142.py')==dig(ROOT/'tests/check_142.py')
        assert dig(e/'release-142.json')==dig(ROOT/'evidence/release-142.json')
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-141.json')==OLD
    assert prior.engine(root)==ENG and load(p/'plugin.json')['version']==load(p/'.codex-plugin/plugin.json')['version']==V
    cat=load(root/'inventory.json')
    assert len(cat)==187 and all(dig(root/n)==v for n,v in cat.items())
    eng=p/'native-releases'/ENG
    data={f.relative_to(eng).as_posix():dig(f)for f in eng.rglob('*')if f.is_file() and '__pycache__'not in f.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    assert load(e/'release-142.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    def get(label):
        data=load(e/(label+'.json'))
        assert data['inventory']==NEW,label
        return data
    test=get('regression-142')
    assert test['engine']==ENG and len(test['suites'])==40
    for name,s in test['suites'].items():
        c=s['result']
        assert dig(t/s['file'])==s['sha'] and c['pass']==c['tests']==len(s['names']) and not sum(c[x] for x in ['fail','cancelled','skipped','todo']),name
    assert sum(s['result']['pass']for s in test['suites'].values())==795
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
        assert d['engine']==(ENG if cur else prior.OLD) and d['version']==(V if cur else '1.0.41')
    m=get('marketplace-field142')
    assert m['version']==V and m['accepted'] and m['unchanged'] and not m['inference']
    assert m['files']==m['checkedAgain']==186 and m['sessions']==2 and m['calls']==26
    routes=get('routes-field142')
    assert routes['cli']==m['cli'] and routes['verified'] and not routes['inference'] and routes['calls']==36 and len(routes['prompts'])==13
    commands=get('commands-field142')
    injection=get('injection-field142')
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
    pk=get('packages-142')
    assert pk['cli']==m['cli'] and not pk['model'] and not pk['shell']
    assert set(pk['tests'])=={'automatic','locked','novel','program','projects','batch'}
    for label,tests,calls in [('automatic',8,14),('locked',47,78),('novel',25,54),('program',11,16),('projects',3,8),('batch',6,2)]:
        x=pk['tests'][label]
        assert dig(t/x['runner'])==x['test'] and x['harness']==dig(t/'harness138.py')
        assert len(set(x['checks']))==tests==len(x['results']) and calls==x['calls']
    assert len(pk['projects'])==6 and {v[1]for v in pk['projects']}=={'node','bun'}
    # The first number indexes a request in the batch. Both runtimes visit both projects.
    assert pk['projects']==[[i,'bun' if i in (1,2) else 'node',['2.0.1','7.0.3'][i%2]] for i in [0,1,2,3,0,1]]
    rr=pk['restricted']
    assert rr['engine']==ENG and rr['missingIsolated'] and rr['baseIsolated'] and len(rr['results'])==6
    assert all((r['got']==r['want']if r['language']=='node'else r['denied']=='EPERM'and r['got']is None) for r in rr['results'])
    assert all(not v['imported']for v in pk['policy'].values())
    ui=get('desktop-142')
    assert ui['cli']==m['cli'] and ui['focusKept'] and ui['nativeUnchanged'] and ui['isolated'] and ui['sameProfile'] and ui['scale']==1.25
    assert ui['otherSettingsChanged']==[] and not ui['rulesChangedDuringTest']
    collapsed,opened,again=ui['turns']['dup']['cardHeights']
    assert 0<collapsed==again<opened and ui['turns']['dup']['centered']
    assert not ui['inference'] and ui['acceptedRequests']==26 and len(ui['turns'])==13 and ui['turns']['dup']['projected']==[4,6]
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
    assert get('selection-142')['previous']==OLD
    import verify_samples_142
    verify_samples_142.verify(root)
    measures_142.verify(root)
    return True
if __name__=='__main__':
    verify()
    print('1.0.42. Проверены согласованность поставки, выбор, повтор кода, среды проектов, установка, интерфейс и парные измерения.')
