"""Verify the release from a clean copy. The check does not launch agents, access a profile or use the network."""
from pathlib import Path
import hashlib,json,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot139 as prior
import measures_140
V='1.0.40'
ENG='native-2f141dfb2db8c5d7'
NEW='c0aecad4a547aa57e48acdbeb92e25b9f505976ac1b45fcee84bf63598c1536f'
OLD='d1a318d8716d8fcb0ebe86573215e69c2bd587a9044159bd2a5ffaf9e8f4e479'
TRACKED=frozenset("""
README.md docs/usage.md docs/commands.md docs/architecture-137.md docs/release-1.0.40.md docs/architecture-140.md docs/verification-140.md
tests/batch138.py tests/check_release.py tests/command_skills.py tests/harness138.py tests/intents-140.mjs
tests/paired_140.py tests/project-choices-140.mjs tests/project_live_140.py tests/project_server_140.py
tests/rank_cost_140.mjs tests/real_routes138.py tests/reuse_140.py tests/routes-140.mjs
tests/shortcuts_140.mjs tests/snapshot139.py tests/stamp_140.py tests/check_140.py tests/measures_140.py
tools/package_release.py
""".split())
RECEIPTS=frozenset("""
inventory-139.json benchmarks-140.json regression-140.json selection-140.json packages-140.json desktop-140.json
commands-local140.json injection-local140.json marketplace-local140.json routes-local140.json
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
        assert dig(t/'check_140.py')==dig(ROOT/'tests/check_140.py')
        assert dig(e/'release-140.json')==dig(ROOT/'evidence/release-140.json')
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-139.json')==OLD
    assert prior.engine(root)==ENG and load(p/'plugin.json')['version']==load(p/'.codex-plugin/plugin.json')['version']==V
    cat=load(root/'inventory.json')
    assert len(cat)==187 and all(dig(root/n)==v for n,v in cat.items())
    eng=p/'native-releases'/ENG
    data={f.relative_to(eng).as_posix():dig(f)for f in eng.rglob('*')if f.is_file() and '__pycache__'not in f.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    assert load(e/'release-140.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    def get(label):
        data=load(e/(label+'.json'))
        assert data['inventory']==NEW,label
        return data
    test=get('regression-140')
    assert test['engine']==ENG and len(test['suites'])==39
    for name,s in test['suites'].items():
        c=s['result']
        assert dig(t/s['file'])==s['sha'] and c['pass']==c['tests']==len(s['names']) and not sum(c[x] for x in ['fail','cancelled','skipped','todo']),name
    assert sum(s['result']['pass']for s in test['suites'].values())==727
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
    steps=test['deployment']
    assert [d['action']for d in steps]==['start','upgrade','idempotence','rollback','candidate']
    for n,d in enumerate(steps):
        cur=n not in (0,3)
        assert d['sourceHash']==(NEW if cur else OLD) and d['registered']==1 and d['verified']==187
        assert d['engine']==(ENG if cur else prior.OLD) and d['version']==(V if cur else '1.0.39')
    m=get('marketplace-local140')
    assert m['version']==V and m['accepted'] and m['unchanged'] and not m['inference']
    assert m['files']==m['checkedAgain']==186 and m['sessions']==2 and m['calls']==26
    routes=get('routes-local140')
    assert routes['cli']==m['cli'] and routes['verified'] and not routes['inference'] and routes['calls']==36 and len(routes['prompts'])==13
    commands=get('commands-local140')
    injection=get('injection-local140')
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
    pk=get('packages-140')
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
    ui=get('desktop-140')
    assert ui['cli']==m['cli'] and ui['focusKept'] and ui['unchanged'] and ui['isolated'] and ui['sameProfile'] and ui['scale']==1.25
    assert not ui['inference'] and ui['acceptedRequests']==24 and len(ui['turns'])==12 and ui['previousAttempt']['reason']
    for key,v in ui['turns'].items():
        assert v['visible']==1 and v['finishMs']>0 and v['selected'] and not v['overflow']
        assert v['panels'] and all(not p['overflow']for p in v['panels'])
    h=ui['controls']
    assert h['history-view-base']['mounted']==h['history-view-base']['visible']==1
    assert all(h['history-repeat-'+name]['mounted']==0 for name in ['one','two'])
    assert all(h[k+'-view-start']['visible']==0 for k in ('named','unnamed','problem'))
    assert h['recovery-view-start']['visible']==1
    assert h['history-closetab-last']['tabs']+1==h['history-view-base']['tabs']
    assert h['timeout-expand-page']['height']==h['timeout-expand-repeat']['height']>h['timeout-fold-parent']['height']
    assert all(h[k]['switched']for k in ['batch-tab0-parent','batch-tab1-python','batch-tab2-second','batch-tab3-third','batch-tab4-fourth','timeout-tab2-wait','timeout-tab3-read','timeout-fold-parent','timeout-expand-repeat','table-next-more','table-byquantity-sort'])
    assert get('selection-140')['previous']==OLD
    measures_140.verify(root)
    return True
if __name__=='__main__':
    verify()
    print('1.0.40. Проверены согласованность поставки, выбор, повтор кода, среды проектов, установка, интерфейс и парные измерения.')
