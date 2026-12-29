"""Check original evidence and observed results, with no network, environment or model dependencies."""
from pathlib import Path
import hashlib,json,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot144 as prior
import measures_145
V='1.0.45'
ENG='native-f2c80e5485b69ba8'
NEW='da9c506a781cf32d4a5c51c8fe4ce841f6bda4a88be1fbf0f510f94ff9ab34bb'
OLD='ab6a7834a5483ffb6a6c82b13c574154d8b76aa64f0633a70ccd744539e192d5'
TRACKED=frozenset("""
README.md docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/release-1.0.45.md docs/verification-145.md docs/architecture-145.md
tests/negative_145.py tests/harness138.py tests/real_routes138.py tests/stamp_140.py tests/snapshot144.py tests/paired_145.py tests/cold_145.py
tests/tail_145.py tests/file_timing145.py tests/languages-145.json tests/source-145.mjs
tests/check_release.py tests/check_145.py tests/measures_145.py tools/package_release.py
""".split())
RECEIPTS=frozenset("""
inventory-144.json benchmarks-145.json cold-145.json powershell-tail-145.json bun-timing-145.json effects-145.json regression-145.json
commands-field145.json injection-field145.json marketplace-field145.json routes-field145.json
guests-145.json edits-145.json languages-145.json methods-145.json language-145.json routing-145.json packages-145.json desktop-145.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify_effect(x):
    assert x['inventory']==NEW
    cases=x['cases']
    assert set(cases)==set('node-esm node-cjs bun-ts bun-js bun-tsx python powershell'.split())
    for k,v in cases.items():
        assert len(v['runs'])==v['confirmed']==5 and v['retained']
        hashes=[]
        for i,r in enumerate(v['runs']):
            assert r['seq']==i and r['mode']==('isolated' if i==3 else 'default')
            assert r['exit']==0 and not r['failed'] and r['ms']>0 and r['calls']>=1 and not r['err']
            assert r['wanted']==('v1' if i<2 else 'v2') and r['argument']=='arg'+str(i)
            hashes.append(r['source'])
            token='/'.join(['2' if i==3 else '1',r['wanted'],r['argument']])
            assert r['confirmed'] and r['added']==token and r['stdout']=='DONE/'+token
        assert hashes[0]==hashes[1]!=hashes[2]==hashes[3]==hashes[4]
    assert len(x['counter'])==6
    expected=[]
    for i,r in enumerate(x['counter']):
        assert r['i']==i and r['exit']==0 and r['session']==(None if i==4 else 'main')
        tag='/'.join(['2' if i==4 else '1','alpha' if i<2 else 'beta','73' if i<3 else '89',str(i)])
        assert r['stdout']=='OBSERVED='+tag
        expected.append(tag)
        assert r['observed']==expected
def verify_routing(t,routing):
    assert not routing['inference']and routing['control']==OLD and routing['runner']==dig(t/'source-145.mjs')
    samples=load(t/'languages-145.json')
    assert len(samples)==len({a for a,b,c in samples})==60 and routing['dataset']==dig(t/'languages-145.json')
    assert len({q for k,v,q in samples})==60
    assert {x[1]for x in samples}=={None,'node','bun','powershell','python','query',*set(load(t/'examples-142.json')).difference({'sql'})}
    for key,expected_counts in [('before',[12,23,10,18,6]),('after',[35,25,35,25,13])]:
        block=routing[key]
        assert len(block['rows'])==60 and block['invalid']==14
        counts=[0]*5
        for item,(ident,goal,query)in zip(block['rows'],samples):
            assert (item['id'],item['expected'])==(ident,goal)
            one=item['one']==goal
            both=one and item['batch']==goal
            assert item['passed']==both
            target_index=int(goal is None)
            counts[target_index]+=int(one)
            counts[2+target_index]+=int(both)
        assert len(block['timing'])==13
        for n in block['timing']:
            assert n['passed']==(n['actual']==n['expected'])
            counts[-1]+=int(n['passed'])
        assert counts==expected_counts,counts
    assert routing['after']['timing'][0]['actual']==[295000,295]
    assert routing['after']['timing'][1]['actual']==[250000,240]
    assert [s['test'] for s in routing['retained']]==['selection-cases-143.json','holdout-cases-143.json']
    for group,size in zip(routing['retained'],[82,34]):
        assert dig(t/'task-context-143.mjs')==group['check'] and dig(t/group['test'])==group['sha']
        old=load(t/group['test'])
        assert len(old)==len(group['rows'])==size
        for i,(ref,x) in enumerate(zip(old,group['rows'])):
            assert x['id']==i and ref[:2]==[x['kind'],x['expected']] and x['passed']
            assert x.get('single')==x.get('group')
            if not ref[1].startswith('!') and ref[1]!='abstain':assert x['single']==ref[1]
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Нужен обычный Python без -O')
    root=root.resolve()
    e=root/'evidence'
    t=root/'tests'
    p=root/'plugins/native-code-mode'
    if root!=ROOT:
        assert dig(t/'check_145.py')==dig(ROOT/'tests/check_145.py')
        assert dig(e/'release-145.json')==dig(ROOT/'evidence/release-145.json')
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-144.json')==OLD
    assert prior.engine(root)==ENG and load(p/'plugin.json')['version']==load(p/'.codex-plugin/plugin.json')['version']==V
    cat=load(root/'inventory.json')
    assert len(cat)==187 and all(dig(root/n)==v for n,v in cat.items())
    eng=p/'native-releases'/ENG
    data={f.relative_to(eng).as_posix():dig(f)for f in eng.rglob('*')if f.is_file() and '__pycache__'not in f.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    assert load(e/'release-145.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    def get(label):
        obj=load(e/(label+'.json'))
        assert obj['inventory']==NEW,label
        return obj
    test=get('regression-145')
    assert test['engine']==ENG and len(test['suites'])==41
    for name,s in test['suites'].items():
        c=s['result']
        assert dig(t/s['file'])==s['sha'] and c['pass']==c['tests']==len(s['names']) and not sum(c[x] for x in ['fail','cancelled','skipped','todo']),name
    assert sum(s['result']['pass']for s in test['suites'].values())==874
    route=test['transaction']
    assert [x['action']for x in route]==['start','upgrade','idempotence','rollback','candidate']
    for row,d in zip(route,[OLD,NEW,NEW,OLD,NEW]):
        assert row['sourceHash']==d and row['registered']==1 and row['verified']==187
        assert (row['engine'],row['version'])==((prior.OLD,'1.0.44') if d==OLD else (ENG,V))
    assert test['priorDesktop']==dig(e/'desktop-143.json')
    oldcat=load(e/'inventory-144.json')
    assert len(test['view'])==3
    for name,h in test['view'].items():
        assert data[name]==oldcat['plugins/native-code-mode/native-releases/'+prior.OLD+'/'+name]==h
    m=get('marketplace-field145')
    assert m['version']==V and m['accepted'] and m['unchanged'] and not m['inference']
    assert m['files']==m['checkedAgain']==186 and m['sessions']==2 and m['calls']==26
    routes=get('routes-field145')
    assert routes['cli']==m['cli'] and routes['verified'] and not routes['inference'] and routes['calls']==36 and len(routes['prompts'])==13
    commands=get('commands-field145')
    injection=get('injection-field145')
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
    g=get('guests-145')
    edits=get('edits-145')
    base=get('languages-145')['executed']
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
        # The request on the wire retains the caller's exact parameters.
        # The Python dispatcher also receives the effective execution limit.
        supplied=set(request.get('inputs',{}))
        if k!='sql':
            supplied.add('seconds')
        assert sorted(x['public'])==sorted(supplied),k
        encoded=json.dumps([request],ensure_ascii=False,separators=(',',':')).encode()
        assert x['wire']==hashlib.sha256(encoded).hexdigest(),k
    methods=get('methods-145')
    import selected_methods143 as lib
    assert methods['test']==dig(t/'selected_methods143.py') and methods['cli']==m['cli']
    assert [r['id']for r in methods['rows']]==[a[0] for a in lib.samples] and len(lib.samples)==10
    for row in methods['rows']:lib.check(row)
    assert not methods['inference'] and all(v['succeeded']for v in methods['rounds'].values())
    fx=get('effects-145')
    assert not fx['inference']
    z=fx['new']
    assert z['cli']==m['cli']and z['test']==dig(t/'file_replay144.py')
    verify_effect(z)
    other=get('languages-145')
    assert other['host']==m['cli'] and other['source']==dig(t/'additional_142.py') and other['examples']==dig(t/'examples-142.json')
    assert other['modelInference'] is False and other['version']==V
    for k,x in base.items():
        assert x['route']==('query' if k=='sql' else k) and x['exit']==0 and x['program'] and x['calls']>0
    tests=get('packages-145')
    assert not tests['inference']
    expected_apps={'automatic':8,'locked':47,'novel':25,'batch':6,'program':11,'projects':3}
    assert set(tests['scenarios'])==set(expected_apps)
    for k,v in tests['scenarios'].items():
        assert v['test']==dig(t/v['runner']) and v['harness']==dig(t/'harness138.py')
        assert v['accepted'] and v['unchanged'] and v['shell']==0 and v['calls']>0 and v['version']==V
        assert len(v['rows'])==expected_apps[k]
        assert all(q['ok']and q['want']==q['observed']for q in v['rows'])
    def fact(k,key):
        v,=[r['observed']for r in tests['scenarios'][k]['rows']if r['key']==key]
        return v
    assert fact('projects','six-project-executions')==[True]*6
    assert fact('projects','project-versions')==[[0,'node','2.0.1'],[1,'bun','7.0.3'],[2,'bun','2.0.1'],[3,'node','7.0.3'],[0,'node','2.0.1'],[1,'bun','7.0.3']]
    libs={k:v for k,v,_ in fact('locked','matched-locked-packages')}
    assert libs==dict(node='papaparse',bun='decimal.js',python='openpyxl',powershell='ImportExcel')
    assert fact('novel','fresh-names')==dict.fromkeys(libs)
    assert fact('program','result-2.0.0')==[72,2]
    verify_routing(t,get('routing-145'))
    observed=get('language-145')
    assert observed['inference'] is False and observed['cli']==m['cli'] and observed['engine']==ENG
    assert observed['parameters']==[{'language':'node'},{'language':'matlab','timeout_ms':295000,'yield_after_ms':1550}]
    assert [v['out']for v in observed['rows']]==['value=527','total=143']and all(not v['failed']for v in observed['rows'])
    assert observed['hints']==observed['rows'][1]['waits']>0
    a,b=observed['samples']
    assert [a['inventory'],b['inventory']]==[OLD,NEW] and [a['engine'],b['engine']]==[prior.OLD,ENG]
    assert a['code']==b['code']and 'pause(63)' in a['code'] and a['source']==b['source']
    assert a['outerMs']==b['outerMs']==180000
    assert a['exit']==1 and a['status']=='failed' and a['timeout']=='timed out after 60 seconds'
    assert b['exit']==0 and b['status']=='completed' and b['stdout']=='answer=143 ready=1'and not b['timeout']
    assert b['waits']==b['hints']==b['calls']-1 and b['waits']>=4 and 60000<b['ms']<180000
    ui=get('desktop-145')
    assert ui['inference'] is False and ui['cli']==m['cli'] and ui['acceptedRequests']==40
    assert ui['desktop']=='Win+Tab' and ui['isolated']and ui['focusKept']and ui['sameProfile']
    assert ui['nativeUnchanged'] and not ui['rulesChangedDuringTest']and not ui['otherSettingsChanged']
    assert ui['scale']==1.25 and len(ui['controls'])==33
    cards=ui['controls']
    assert {c['language']for c in cards.values()if 'language'in c}=={'javascript','typescript','python','powershell'}
    assert cards['history-view-base']['mounted']==cards['history-view-base']['connected']==1
    assert cards['history-view-base']['tabs']==35
    assert cards['timeout-expand-page']['height']==cards['timeout-expand-repeat']['height']>cards['timeout-fold-parent']['height']
    assert cards['history-closetab-last']['tabs']==34
    tt=ui['turns']
    assert set(tt)==set('understood aggregate queried awaited choose revise python node julia bun mixed error batch page table dup diag calibrate firstfile nextfile'.split())
    for frame in [*tt.values(),*cards.values()]:
        assert frame['size'][0]>300 and frame['size'][1]>300
        assert all(re.fullmatch('[a-f0-9]{64}',frame[k])for k in ('source','image'))
    for q in tt.values():
        assert q['visible']==1 and q['width']>0 and q['height']>0 and q['finishMs']>0 and q['selected']
        assert q['overflow']==0 and all(x['overflow']==0 for x in q['panels'])
    assert tt['understood']['selectedLanguage']=='r' and set(tt['choose']['languages'])==set(libs)
    assert tt['aggregate']['missing']=='pyarrow' and tt['queried']['sameSource'] and tt['queried']['running']
    assert tt['awaited']['sameTicket'] and tt['awaited']['checked']==[1200+850,455]
    assert tt['awaited']['bundle']['distributions']==['duckdb','numpy','pyarrow']
    assert tt['awaited']['bundle']['lock']==dig(p/'packages/native/analysis/analysis.lock.json')
    assert tt['firstfile']['value']==51 and tt['nextfile']['value']==69 and tt['nextfile']['sameProcess']
    assert tt['dup']['projected']==[4,6]and tt['dup']['followedBottom']
    low,high,back=tt['dup']['cardHeights']
    assert low==back<high and 'stderr'in tt['error']['panels'][-1]['label']
    assert tt['calibrate']['measuredCoefficients']==list(map(int,load(t/'examples-142.json')['r']['expected'].split()))
    measures_145.verify(root)
    return True
if __name__=='__main__':
    verify()
    print('Native 1.0.45. Проверены таблица выбора, таймеры, исходники, вычисления, установка, пакеты и измерения.')
