"""Check original evidence and observed results, with no network, environment or model dependencies."""
from pathlib import Path
import hashlib,json,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import itertools,statistics,math
import snapshot148 as prior
import measures_149 as paired
from measure_csv_149 import cases,summary
V='1.0.49'
ENG='native-01e275babd57dc5a'
NEW='dc6da81dab61e370502686f8c0710f64bf8628c0626844b6c269f6d6e9710c43'
OLD='ccb3a386d5577743ee05963b3b3adf009c65aa073c6f5847d99fb6b4d05e9da4'
TRACKED=frozenset("""
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md
README.md docs/architecture-149.md docs/verification-149.md docs/release-1.0.49.md
tests/project-env-149.mjs tests/bench_project_149.py tests/equal_file_149.py tests/measures_149.py
tests/measure_csv_149.py tests/real_routes138.py tests/harness138.py tests/check_149.py tests/negative_149.py
tests/snapshot148.py tests/check_release.py tests/stamp_140.py tools/package_release.py tools/build-widget.mjs
""".split())
RECEIPTS=frozenset("""
inventory-148.json regression-149.json packages-149.json market-149.json desktop-149.json
runtime-and-csv-149.json csv-149.json paired-149.json project-149.json widget-build-149.json call-layer-149.json balanced-149.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def hash_ok(v):return isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) is not None


def project(doc,cli):
    assert doc['cli']==cli and doc['unchanged'] and not doc['model'] and doc['underProject']
    assert doc['privatePython']=='3.13.12' and doc['module']=='5.3.1'
    assert doc['choices']==['bpy']*6+['powershell','table.diff','script_path',None,'node',None]
    assert hash_ok(doc['log']) and hash_ok(doc['test'])
    assert len(doc['views'])==12 and len(doc['states'])==6
    name='Собираю персонажа и проверяю портрет в Cycles'
    titles=[name,'Ожидание 1 · '+name,'Итог · '+name]
    types=[('Python','build.py')]*9 + [('Node.js','sample.mjs'),('Bun','sample.ts'),('PowerShell','sample.ps1')]
    for i,r in enumerate(doc['views']):
        j=i%3 if i<9 else 0
        assert r['format']==(['report','raw','raw_view','report'][i//3])
        assert r['phase']==j and r['waiting']==bool(j) and r['title']==titles[j]
        assert (r['runtime'],r['file'])==types[i] and r['arguments']==6
        assert r['literal']==(i in (6,8)) and r['sourceBytes']>len(r['file'])
        assert r['sourceKind']==('raw' if 3<=i<6 else 'meta' if i in (1,2,7) else 'content')
    for i,steps in enumerate(doc['states']):
        assert steps[:-1]==[['running',False,None]]*(2 if i<3 else 0)
        assert steps[-1]==(['completed',False,0] if i==1 else ['finished',False,None])

def display(doc,cli):
    baseline=doc['baseline']
    assert doc['inventory']==NEW and doc['engine']==ENG
    assert doc['app']==baseline['app'] and doc['inventory']!=baseline['inventory']
    assert doc['run']!=baseline['run'] and doc['log']!=baseline['log']
    for d in [baseline,doc]:
        assert d['cli']==cli and d['stopped'] and not d['model'] and d['requests']==8
        assert d['history']==36 and d['scripts']==12 and d['jobs']==3 and d['scale']==1.25
        assert all(hash_ok(d[k])for k in ('app','log','inventory','run','service'))
        shots=d['cases']
        assert len(shots)==23 and shots['history-view-first']['peak']==1
        assert shots['history-view-first']['tabs']==35
        assert shots['batch-tab3-home']['tabs']==16
        assert shots['batch-tab1-run']['tabs']==4
        for key,x in shots.items():
            assert hash_ok(x['png']) and hash_ok(x['json'])
            assert x['size'][0]>=1400 and x['size'][1]>=720 and x['width']>0 and x['height']>0
            assert x['active'] and x['peak']<=2
        for key in ('file','restore','report','home','literal'):
            x=d['checks'][key]
            assert x['output'] and x['last'] and x['argsVisible']==(key=='literal')
    before=baseline['cases']
    assert not before['batch-tab6-reportwait']['hasFile']
    assert baseline['checks']['home']['captions'][0]=='Код · text'
    s=doc['cases']
    label='Python · build.py · скрыто аргументов 6'
    assert doc['checks']['home']['captions']==[label,'Вывод · text']
    for tag in ('file','report','batch-repeat-reopen','batch-tab1-run','batch-tab2-wait','batch-tab3-done','batch-tab3-ret',
                'batch-tab1-savedfirst','batch-tab5-reportstart','batch-tab6-reportwait','batch-tab7-reportend','batch-tab10-viewwait','batch-tab3-home'):
        x=s[tag]
        assert x['hasFile'] and x['heading']==label and x['masked']
    assert s['batch-tab6-reportwait']['waiting'] and s['batch-tab2-wait']['waiting']
    assert s['batch-tab3-home']['output'] and s['batch-tab7-reportend']['output']
    for tag in ('literal','batch-tab11-viewdone'):
        assert s[tag]['heading']=='Python · build.py' and not s[tag]['masked']
    assert s['batch-tab11-viewdone']['output']
    assert s['batch-tab0-code']['heading']=='Код ячейки · javascript'
    for k,name in [('13-node','Node.js · sample.mjs'),('14-bun','Bun · sample.ts'),('15-ps','PowerShell · sample.ps1')]:
        assert s['batch-tab'+k]['heading']==name+' · скрыто аргументов 6'
    assert s['batch-tab15-ps']['denial']

def quant(v):
    assert len(v) in (24,40) and all(0<=x<60000 and math.isfinite(x)for x in v)
    return [round(statistics.median(v),3),round(sorted(v)[math.ceil(.9*len(v))-1],3)]

def metrics(r,c,t):
    assert c['prior']==OLD and c['app']==dig(t/'measure_csv_149.py')
    assert set(c['files'])=={'check.csv','v10.csv','v11.csv'} and all(hash_ok(v)for v in c['files'].values())
    assert c['counts']==[393,391,391]
    assert c['referenceResult']==dict(duplicates={'K-11071':[79,651],'K-14794':[472,200]},
      changes={'K-11003':[3,54],'K-12754':[344,911],'K-17259':[127,0]},added={'K-68204':507},removed={'K-16222':180})
    assert r['reference']['code']==r['current']['code']
    for group,token in [('reference',OLD),('current',NEW)]:
        raw=r[group];ref=c['records'][group]
        assert raw['inventory']==token and not raw['model'] and ref['source']==raw['raw'] and hash_ok(raw['raw'])
        assert sorted(tuple(v['order'])for v in ref['rows'])==sorted(itertools.permutations(cases))
        assert ref['checked']==dict.fromkeys(cases,24)
        for k in cases:
            times=raw['measurements'][k]
            assert hash_ok(raw['source'][k]) and len(times)==24
            assert [v['wall']for v in times]==[v['stats'][k]['ms']for v in ref['rows']]
            assert all(hash_ok(v['answer'])and len(v['mcp'])==(2 if k=='tables' else 1)
                       and 0<=min(v['mcp'])<=max(v['mcp'])<=v['wall']+.001 for v in times)
            expected={'wall':quant([v['wall']for v in times])}
            if k!='tables':
                expected.update(mcp=quant([v['mcp'][0]for v in times]),kernel=quant([v['kernel']for v in times]))
            assert raw['statistics'][k]==expected
        table,bounds=summary(ref['rows'])
        assert ref['stats']==table and ref['comparisons']==bounds
    files=r['runtimes']
    assert files['inventory']==OLD and files['version']=='1.0.48' and len(files['rows'])==15
    tools={'julia':'julia','r':'Rscript','c':'cl','cpp':'cl','csharp':'csi','sql':'python','wasm':'node','lua':'node',
         'octave':'octave-cli','matlab':'matlab','node':'node','bun':'bun','python':'python','powershell':'powershell','rust':'rustc'}
    for key,name in tools.items():
        row=files['rows'][key]
        assert row['exit']==0 and row['executor']==name+'.exe' and row['size']>0
        assert hash_ok(row['source']) and hash_ok(row['output'])
    for k,target in [('sql','DuckDB'),('lua','Fengari'),('wasm','WABT + WebAssembly')]:
        assert files['rows'][k]['adapter']==target

def compare(p,b,d,t,e,client):
    assert p['control']==b['prior']==OLD and p['versions']==['1.0.48',V]
    assert not p['model'] and not b['model'] and client==p['cli']==b['cli']
    assert p['driver']==dig(t/'bench_project_149.py')and p['calculator']==dig(t/'measures_149.py')
    assert b['source']==dig(t/'equal_file_149.py')
    queries=[r['query']for r in load(e/'choice-148.json')['rows']]
    assert paired.summarize(p['rows'],queries)==p['statistics']
    assert p['statistics']['project']['A']['matched']==0 and p['statistics']['project']['B']['matched']==6
    assert b['inventory']==p['inventory']==d['inventory']==NEW and d['mark']==dig(e/'paired-149.json')
    assert all(len(q)==len(set(q))==10 and all(hash_ok(v)for v in q) for q in [b['log'],d['files']])
    turns=set()
    for key in paired.CASES:
        rows=[row for row in p['rows']if row['case']==key]
        parts=d['groups'][key]
        assert len(rows)==len(parts)==40
        for side in 'AB':
            for trial,part in zip(rows,parts):
                x=part[side]
                assert x['ms']==trial[side]['ms'] and hash_ok(x['turn'])
                assert len(x['inside'])==trial[side]['calls'] and min(x['inside'])>=0 and sum(x['inside'])<=x['ms']+.001
                turns.add(x['turn'])
            assert d['stats'][key][side]==dict(wall=quant([x[side]['ms']for x in parts]),mcp=quant([sum(x[side]['inside'])for x in parts]),
                other=quant([x[side]['ms']-sum(x[side]['inside'])for x in parts]))
    assert len(turns)==240 and len(b['rows'])==40
    control=next(x for x in p['rows']if x['case']=='control')
    for i,row in enumerate(b['rows']):
        assert row['order']==('BA'if i%2 else 'AB')and row['index']==i
        for side in 'AB':
            r=row[side]
            assert 0<r['mcp']<=r['ms']<60000
            assert {k:v for k,v in r.items()if k not in ('ms','mcp')}=={k:v for k,v in control[side].items()if k!='ms'}

def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Нужен обычный Python без -O')
    root=root.resolve()
    e=root/'evidence'
    t=root/'tests'
    p=root/'plugins/native-code-mode'
    if root!=ROOT:
        assert dig(t/'check_149.py')==dig(ROOT/'tests/check_149.py')
        assert dig(e/'release-149.json')==dig(ROOT/'evidence/release-149.json')
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-148.json')==OLD
    assert prior.engine(root)==ENG and load(p/'plugin.json')['version']==load(p/'.codex-plugin/plugin.json')['version']==V
    cat=load(root/'inventory.json')
    assert len(cat)==188 and all(dig(root/n)==v for n,v in cat.items())
    eng=p/'native-releases'/ENG
    data={f.relative_to(eng).as_posix():dig(f)for f in eng.rglob('*')if f.is_file() and '__pycache__'not in f.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    assert load(e/'release-149.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    def get(label):
        obj=load(e/(label+'.json'))
        assert obj['inventory']==NEW,label
        return obj
    test=get('regression-149')
    assert test['engine']==ENG and len(test['suites'])==46
    for name,s in test['suites'].items():
        c=s['result']
        assert dig(t/s['file'])==s['sha'] and c['pass']==c['tests']==len(s['names']) and not sum(c[x] for x in ['fail','cancelled','skipped','todo']),name
    assert sum(s['result']['pass']for s in test['suites'].values())==1282
    route=test['transaction']
    assert [x['action']for x in route]==['start','upgrade','idempotence','rollback','candidate']
    for row,d in zip(route,[OLD,NEW,NEW,OLD,NEW]):
        assert row['sourceHash']==d and row['registered']==1 and row['verified']==188
        assert (row['engine'],row['version'])==((prior.OLD,'1.0.48') if d==OLD else (ENG,V))
    assert test['priorDesktop']==dig(e/'desktop-148.json')
    assert len(test['view'])==3
    for name,h in test['view'].items():
        assert data[name]==h
    widget=load(e/'widget-build-149.json')
    assert widget['emitted']=='native-widget-client-'+widget['source']+'.js'
    assert test['view'][widget['emitted']]==widget['sha256'] and 0<widget['emittedBytes']<widget['sourceBytes']
    assert (eng/widget['emitted']).stat().st_size==widget['emittedBytes']

    mk=get('market-149')
    m=mk['marketplace']
    assert m['version']==V and m['accepted'] and m['unchanged'] and not m['inference']
    assert m['files']==m['checkedAgain']==187 and m['sessions']==2 and m['calls']==26
    routes=mk['routes']
    assert routes['cli']==m['cli'] and routes['verified'] and not routes['inference'] and routes['calls']==36 and len(routes['prompts'])==13
    commands=mk['commands']
    injection=mk['injection']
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

    tests=get('packages-149')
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

    assert len(routes['choices'])==13 and len(routes['discovery'])==4
    assert routes['test']==dig(t/'real_routes138.py')
    assert routes['actions']=={'file':'apply_patch','read':'---\nname: native-execution','ref':['42','63','42'],'powershell':'language','cell':'edit'}
    assert [q['kind']for q in m['steps']]==['new','in-place','new','resumed','resumed']
    assert all(r['ok']and r['values']==[r['expected']]*4 for r in m['steps'])
    assert all(v['inventory']==NEW for k,v in mk.items()if k!='inventory')
    assert test['suites']['node-diagnostics-147']['result']['pass']==14
    assert test['suites']['node-format-147']['result']['pass']==34
    assert test['suites']['source-intent-148']['result']['pass']==332
    assert test['suites']['file-project-148']['result']['pass']==13
    client=m['cli']
    assert test['suites']['project-env-149']['result']['pass']==11
    display(get('desktop-149'),client)
    project(get('project-149'),client)
    metrics(get('runtime-and-csv-149'),get('csv-149'),t)
    compare(get('paired-149'),get('balanced-149'),get('call-layer-149'),t,e,client)
    return True
if __name__=='__main__':
    verify()
    print('Native 1.0.49. Проверены окружения, файлы и ожидания, 46 кадров двух сборок, 160 пар и 192 результата CSV.')
