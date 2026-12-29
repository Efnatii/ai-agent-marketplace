"""Offline, no application connections. Reject drift in cases, expected outputs or scope."""
from pathlib import Path
import ast, hashlib, json, math, random, re, statistics, sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot152 as prior
V='1.0.53'
ENG='native-342b014a43c61cbb'
NEW='edd6f3e3ac1b4429eb6144cf6648078b7d464a31a9e967ef2f35f675b114bf8e'
BENG='native-55b50f88ed8e0a2c'
BASE='43b512a6aaa4af2722d9adecc72ec73f5173bee2cc3e453a5dd2d2b2921e3a31'
STAGE='4f4cb40437b4a0579abbd5237db03ce97d3b622d9a607c038ffa679b36804eed'
OLD='a997dfa947dfe7dc7dc71db7bd2958e9548dbf0d0037e419921f20f0021c3f79'
TRACKED=frozenset("""
README.md docs/usage-153.json docs/architecture-153.md docs/release-1.0.53.md docs/verification-153.md
tests/check_153.py tests/check_release.py tests/negative_153.py tests/snapshot152.py tools/package_release.py
tests/common153.py tests/data-contract-153.py tests/decisions-153.mjs tests/edges153.js
tests/extension-153.py tests/fit-153.mjs tests/fit-153.txt tests/fit-guards-153.txt tests/flow-contract-153.mjs
tests/latency_153.py tests/layout-153.mjs tests/overlay153.py tests/packs153.py tests/paired_153.py
tests/project_batch153.py tests/wire_153.py tests/reader-153.mjs tests/reports-153.mjs tests/scopes153.py
tests/tasks-153.txt tests/usage153.py tests/work-guards-153.txt tests/contract.mjs tests/intent_123.mjs
tests/source-intent-148.mjs tests/specialized_153.py tests/specialty-153.mjs
""".split())
PARTS='choice interactions runtime market speed display regression wire'.split()
RECEIPTS=frozenset([s+'-153.json' for s in PARTS]+['inventory-152.json','qualification-153.json'])|{'manifest-152.txt'}|{p.name for p in (ROOT/'evidence').glob('prior-152-*.txt')}
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def sig(v):return isinstance(v,str) and bool(re.fullmatch('[a-f0-9]{64}',v))
def market(d,ref=BASE):
    m,r,c,i=[d[x]for x in ('marketplace','routes','commands','injection')]
    assert all(t['inventory']==ref for t in [m,r,c,i,d])
    assert m['version']==V and m['accepted'] and m['files']==m['checkedAgain']==187 and m['unchanged']
    assert not m['inference']and m['sessions']==2 and m['calls']>0
    assert r['verified'] and r['calls']==36==sum(len(o['calls'])for o in r['probes']) and not r['inference']
    for row in r['probes']:assert len(row['status'])==len(row['calls']) and all(v=='completed'for v in row['status'])
    labels={k['registered'].split(':')[-1] for k in c['commands']}
    assert len(c['commands'])==len(labels)==22 and c['unchanged'] and not c['modelRequests']
    assert not i['failures']and i['unchanged']and not i['model_requests']and len(i['rows'])==23
    assert {x['key']for x in i['rows']}==labels|{'baseline'}
    for x in i['rows']:
        k=x['key']
        assert x['received']==([]if k=='baseline'else[k])
        if k!='baseline':
            y=x['body'][k]
            assert y['complete_body'] and y['full'] and not y['missing'] and y['matched']==y['lines']>0

    return {'$'+name for name in labels}
def choices(root,d):
    assert d['baseline']==OLD and d['inference'] is False
    expected={}
    for name in ('tasks-153','fit-guards-153','work-guards-153','fit-153'):
        for line in (root/'tests'/(name+'.txt')).read_text('utf8').splitlines():
            if name=='fit-153':
                number,want,query=line.split(' ',2)
                key,refs,ban='T'+number,number,None
            else:key,refs,want,ban,query=line.split(' ',4)
            assert key not in expected
            expected[key]=(list(map(int,refs.split(','))),want.split(','),ban,query)
    rows=d['cases']
    assert len(rows)==len(expected)==len({x['query']for x in rows})==340
    guards=[x for x in rows if x['ban'] is not None]
    assert len(guards)==304 and sum(x['ban']=='execute' for x in guards)==59
    assert all(x['ban'] not in x['want'] for x in guards)
    assert len({n for x in rows for n in x['refs']})==125
    assert [sum(not v[k]['ok']for v in rows)for k in ('before','after')]==[115,0]
    assert sum(v['before'].get('forbidden',False)for v in rows)==46
    for r in rows:
        assert expected.pop(r['id'])==(r['refs'],r['want'],r['ban'],r['query'])
        assert r['refs']and all(1<=k<=230 for k in r['refs'])
        s=r['after']
        if r['ban']is None:
            assert s['got'].lower() in [v.lower()for v in r['want']]
        else:
            assert s['actual']in r['want'] and s['actual']==s['batch'] and not s['forbidden']
        assert s['ok'] is True
    assert not expected
def interactions(d):
    assert d['app']['inventory']==STAGE and d['app']['engine']==BENG and not d['app']['inference']
    assert d['app']['audio_history_bytes']==1644
    for k,prefix,n in [('flow','F',72),('reports','R',23),('steps','S',15)]:
        rows=d[k]
        assert [r['id']for r in rows]==[prefix+str(i).zfill(2)for i in range(1,n+1)]
        assert all(r['ok']and r['label']and r['refs']for r in rows)
    assert sum(not r['previous']for r in d['flow'])==55
    for item in d['steps']:
        assert item['calls']>0 and item['ms']>0 and item['got']==item['want']
    assert [r['id']for r in d['scope']if r['ok']]==['O1','O2','W1','W2','W3','V1']
    assert d['scope'][1]['result']==dict(first='42',next='56',staleRefused=True)
    assert d['scope'][-1]['result']['rejected']==4 and len(d['scope'][-1]['result']['formats'])==11
    assert len(d['data'])==len({e['id']for e in d['data']if e['status']=='pass'})==37
    assert len(d['projects']['checks'])==8 and all(d['reader'][f]for f in ['renewed','reused'])
    assert 6<d['reader']['idleSeconds']<15
def runtime(root,d):
    assert len(d['preflight'])==7 and set(d['extensions'])=={'ps','bun'}
    assert sum(row['calls']for row in d['preflight'].values())==67
    assert sum(len(row['rows'])for row in d['preflight'].values())==21
    for check in d['preflight'].values():assert check['test']==dig(root/'tests/matrix129.py')
    for check in d['extensions'].values():assert len(check['rows'])==14 and check['inventory']==BASE
    for x in [*d['extensions'].values(),*d['preflight'].values()]:
        assert not x['inference'] and sig(x['cli']) and x['version']==V and x['connections']>0
        for point in x['rows']:assert point['ok']and point['want']==point['observed']
    all4={'node','bun','powershell','python'}
    for k in ['setup','reuse']:
        entry=d['packages'][k]
        assert entry['ok']and entry['inventory']==BASE and not entry['inference']
        initial=k=='reuse'
        assert entry['initial']==[initial]*4 and set(entry['found'])==all4
        assert set(entry['added'])==(set() if initial else all4)
        assert entry['denied']==([] if initial else ['powershell'])
        assert entry['values']==[{lang:n for lang in all4-set(entry['denied'])} for n in ('42','49')]
    v=d['installation']
    assert v['base']['node-session']==v['base']['bun-isolated']==['20.00','hi,there','1']
    assert v['overlay']['node-decimal.js']=='10.6.0' and v['overlay']['bun-decimal.js']==v['after']['bun-decimal.js']=='91.0.0'
    assert all(q['failed']and q['diagnosis']=='bun_restricted_import'for q in d['restricted']['checks'])
    assert len(d['restricted']['checks'])==4
    assert len(d['guest'])==d['languageTest']['examples']==11 and d['rejected']==5
    assert all(t['isolated'] and t['exit']==0 and t['output'] for t in d['guest'].values())
    assert d['packagesTest']['file']==dig(root/'tests/usage153.py') and d['firstFailed']=='R_DATA_TABLE'
    assert set(map(int,d['libraries']))==set(range(195,231))-{210,211}
    for v in d['libraries'].values():assert v['observed']==v['want']and sig(v['code'])
    assert d['limited']['210']['headless'] and d['limited']['211'][0]['name']=='api7:IPart7.Parts'
def series(rows,stat):
    n=len(rows)
    assert all(r['order']==[i%2,1-i%2]for i,r in enumerate(rows))
    for k in rows[0]['measurements']:
        m=[r['measurements'][k]for r in rows]
        assert all(len(a)==2 and all(len(v)==4 and 0<v[0]<1e6 and v[1]>=1 for v in a)for a in m)
        summary=stat[k]
        v=[[a[t][0]for a in m]for t in (0,1)]
        med=statistics.median
        pct=lambda col,q:sorted(col)[math.ceil(len(col)*q)-1]
        assert summary['median']==[round(med(col),3)for col in v]
        assert summary['p90']==[pct(col,0.90)for col in v]
        for i,field in [(2,'requestBytes'),(3,'responseBytes')]:
            assert summary[field]==[int(med(a[t][i]for a in m))for t in [0,1]]
        def delta(idx):
            a,b=[med(col[i]for i in idx)for col in v]
            return round(100*(a-b)/a,2)
        randomizer=random.Random(4039)
        dist=sorted(delta(randomizer.choices(range(n),k=n))for _ in range(3500))
        assert summary['paired95']==[dist[math.ceil(len(dist)*q)-1]for q in [.025,.975]]
        assert summary['improvement']==delta(range(n))
        if 'win'in summary:
            old,new=summary['p90']
            assert summary['p90Change']==round((new/old-1)*100,2)
            assert summary['win']==(summary['improvement']>=15 and summary['paired95'][0]>0 and summary['p90Change']<=10)
def timing(root,d):
    a,b=d['mixed'],d['isolated']
    assert a['engines']==b['engines']==[prior.OLD,BENG]and b['inventory']==STAGE
    assert a['versions']==b['versions']==['1.0.52',V] and not a['model']and not b['model']
    assert a['tasks']==dig(root/'tests/paired_146.py') and a['driver']==dig(root/'tests/paired_153.py')
    assert not a['pilot'] and len(a['rows'])==len(b['cold'])==20 and len(b['rows'])==60
    assert len(a['statistics'])==10 and set(b['statistics'])=={'node','powershell','open'}
    for r in a['rows']:assert set(r['measurements'])==set(a['statistics'])
    series(a['rows'],a['statistics'])
    for k in ['rows','cold']:series(b[k],b['statistics'])
def display(root,d):
    w=d['widget']
    e=root/'plugins/native-code-mode/native-releases'/ENG
    assert dig(e/w['emitted'])==w['sha256'] and w['source'] in w['emitted']
    assert len(d['samples'])==32 and sum(r['previous'] for r in d['samples'])==15
    for s in d['samples']:
        assert s['passed']and all(s['checks'].values())
        if s['language']=='python':
            assert ast.dump(ast.parse(s['input']))==ast.dump(ast.parse(s['text']))
    assert d['edge']['ended']and sig(d['edge']['capture'])
    assert len(d['ui']['cases'])==d['ui']['summary']['pass']==21
    for frame in d['ui']['cases']:
        assert frame['ok']and frame['height']>0 and all(frame['checks'].values()) and sig(frame['capture'])
    old,new=d['history']['versions']
    assert new['all']==old['all']==sum(d['history']['languages'].values())==819
    assert old['pyASTdiff']==18 and new['pyASTdiff']==new['jsASTdiff']==0
    assert new['validPy']==508 and new['validJS']==281
    assert new['stillDense']==109 and old['stillDense']==182
def regression(root,d):
    assert d['testedInventory']==STAGE and d['engine']==BENG
    assert d['singleChange']==['plugins/native-code-mode/skills/native-install/SKILL.md']
    assert d['previousSkill']!=load(root/'inventory.json')[d['singleChange'][0]]
    assert len(d['suites'])==50 and sum(t['result']['pass']for t in d['suites'].values())==1307
    for name,t in d['suites'].items():
        assert t['file']==name+'.mjs'and t['sha']==dig(root/'tests'/t['file'])
        assert t['result']['pass']==t['result']['tests']==len(t['names'])>0
    assert [r['action']for r in d['transaction']]==['start','upgrade','idempotence','rollback','candidate']
    assert [r['sourceHash']for r in d['transaction']]==[OLD,BASE,BASE,OLD,BASE]
    for r in d['transaction']:assert r['registered']==1 and r['verified']==188
def qualification(root,q,d):
    assert q['inventory']==NEW and q['engine']==ENG and q['preflight']==BASE
    def restore(k):
        return k.replace('/native-releases/'+ENG+'/', '/native-releases/'+BENG+'/')
    rebuilt={restore(k):h for k,h in load(root/'inventory.json').items()}
    prior_files=q['previousFiles']
    names=['agent.mjs','prepare.py','server.mjs']
    names+=['native-releases/'+BENG+'/'+k for k in (
        'native-operation-help.mjs','native-task-choices.mjs','native-package-index.json')]
    assert set(prior_files)=={'plugins/native-code-mode/'+k for k in names}
    assert all(rebuilt[f]!=v and sig(v) for f,v in prior_files.items())
    rebuilt.update(prior_files)
    raw=(json.dumps(rebuilt,ensure_ascii=False,indent=2)+'\n').encode()
    assert hashlib.sha256(raw).hexdigest()==BASE
    m=q['market']
    assert market(m,NEW)==market(d['market'])
    t=q['transaction']
    assert [r['action'] for r in t]==['start','upgrade','idempotence','rollback','candidate']
    assert [r['sourceHash'] for r in t]==[OLD,NEW,NEW,OLD,NEW]
    for i,row in enumerate(t):
        assert row['registered']==1 and row['verified']==188
        assert (row['version'],row['engine'])==(('1.0.52',prior.OLD) if i in (0,3) else (V,ENG))
        assert sig(row['config'])
    assert t[0]['config']==t[3]['config'] and t[1]['config']==t[2]['config']==t[4]['config']
    suites=d['regression']['suites']
    assert len(q['suites'])==25 and sum(v['pass'] for v in q['suites'].values())==940
    for k,w in q['suites'].items():
        assert suites[k]['result']==w and w['pass']==w['tests']
    assert q['decisions']==[256,24,24,36,72]
    extra=q['specialty']
    assert extra['driver']==dig(root/'tests/specialty-153.mjs')
    assert len(extra['before'])==len(extra['after'])==24
    assert sum(not y['ok'] for y in extra['before'])==10
    for i,(a,b) in enumerate(zip(extra['before'],extra['after']),1):
        assert a['id']==b['id']==i and a['query']==b['query'] and a['want']==b['want']
        assert a['language']==b['language'] and b['got']==b['many'] and b['ok']
        assert b['suggestion'] is None or (i==14 and b['suggestion']=='scipy')
        if i<=12:
            assert b['got']==b['want'] and b['got'] in ('ortools','tesserocr') and b['language']=='python'
        else:assert b['want'] is None and b['got'] not in ('ortools','tesserocr')
    s=q['executed']
    assert s['inventory']==NEW and s['engine']==ENG and not s['model'] and sig(s['cli'])
    assert dig(root/'tests/specialized_153.py')==s['script']
    assert sig(s['tessdata']['sha256']) and s['tessdata']['bytes']==4113088
    assert len(s['wheels'])==5 and all(sig(w['sha256']) for w in s['wheels'])
    assert {w['name'] for w in s['wheels']}=={'absl-py','immutabledict','ortools','protobuf','tesserocr'}
    first,second=s['samples']
    assert first['id']==202 and first['version']=='2.13.0' and first['backend']=='tesseract 5.5.4'
    assert first['want']==first['observed']=='47053'
    assert second['id']==215 and second['version']=='9.15.6755'
    assert second['want']==second['observed']==min([5*a+2*b,[a,b]] for a in range(11) for b in range(11) if 2*a+b>=4)
    assert all(sig(r['source'])for r in s['samples'])
    assert s['calls']==2+sum(r['waits'] for r in s['samples'])
    guide=q['guide']
    raw=(root/'docs/architecture-153.md').read_text('utf8')
    assert [json.loads(s) for s in re.findall(r'```json\n(.*?)\n```',raw,re.S)]==guide['requests']
    origin,fix=guide['requests']
    assert guide['exception']=='ZeroDivisionError' and guide['result']==21
    assert origin['language']=='python' and origin['code_ref']==fix['edit']['ref']=='parts'
    assert fix['edit']['changes']==[dict(start=1,end=1,text='n = 2')]
    phases=q['phases']
    assert phases['engine']==ENG and phases['baseline']==OLD and phases['inventory']==NEW
    assert phases['versions']==['1.0.52',V] and not phases['model']
    assert len(phases['samples'])==4
    for i,pair in enumerate(phases['samples']):
        assert [v['arm'] for v in pair]==[i%2,1-i%2]
        for row in pair:
            assert abs(row['total']-row['handshake']-row['lookup'])<.002
            assert row['cpu']>0 and 0<=row['busy']<=100
            for lang in ['python','node']:
                assert len(row[lang]['warm'])==len(row[lang]['inside'])==3
                assert row[lang]['first']>0 and all(n>0 for n in row[lang]['warm']+row[lang]['inside'])
    trial=q['timing']
    assert trial['engines']==[prior.OLD,ENG] and trial['versions']==['1.0.52',V] and not trial['model']
    assert trial['tasks']==dig(root/'tests/paired_146.py') and trial['driver']==dig(root/'tests/paired_153.py')
    assert not trial['pilot'] and trial['pairs']==len(trial['rows'])==20
    assert set(trial['statistics'])==set(d['speed']['mixed']['statistics'])
    assert all(set(r['measurements'])==set(trial['statistics']) for r in trial['rows'])
    series(trial['rows'],trial['statistics'])
def coverage(book,d):
    """IDs in a labelled scenario are links to evidence, not a score for an agent."""
    assert [v['id'] for v in book]==list(range(1,231))
    ids={v['name']:v['id'] for v in book}
    assert len(ids)==230
    refs={i:[]for i in ids.values()}
    def tag(k,ns):
        for n in ns:
            if k not in refs[n]:refs[n].append(k)
    ix=d['interactions']
    for k in ['scope','steps','flow','reports']:
        for r in ix[k]:tag(r['id'],r['refs'])
    for i,row in enumerate(ix['data'],1):
        tag('D%02d'%i,[ids[k]for k,count in row['ran'].items()if count>0 and k in ids])
    rt=d['runtime']
    for num,n in enumerate(['sql','csharp','c','cpp','rust','julia','r','matlab','octave','lua','wasm'],52):
        assert rt['guest']['isolated-'+n]['exit']==0
        tag('guest.'+n,[num])
    for k,ns in {'edits':[97,99,100,101,102,103,106],'transfer':[84,86,88,89,90,91,93,96],
                 'outputs':[122,123,124,125,131],'pages':[116,119,120],'lifecycle':[108,109,115],
                 'arguments':[69],'names':[74,77]}.items():
        assert rt['preflight'][k]['rows']
        tag('pre.'+k,ns)
    assert d['regression']['suites']['flow']['result']['pass']==8
    tag('flow.mjs',[166,167])
    for command in d['market']['commands']['commands']:
        name=command['command']
        tag(name,[ids[name]])
    tag('install',[47,48,49,50,51,175])
    tag('extension.ps',[51,177])
    tag('extension.bun',[49,178])
    for k,v in rt['libraries'].items():tag('example.'+v['name'],[int(k)])
    for k in rt['limited']:tag('limited.'+k,[int(k)])
    for r in d['qualification']['executed']['samples']:tag('specialty.'+str(r['id']),[r['id']])
    assert all(refs.values()),[n for n,v in refs.items()if not v]
    return refs
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Run without optimization')
    assert root.resolve(strict=True)==root and root.is_dir()
    assert prior.check(root)=={name for name in RECEIPTS if name=='manifest-152.txt'or name.startswith('prior-152-')}
    folder=root/'evidence'
    assert NEW==dig(root/'inventory.json') and prior.engine(root)==ENG and OLD==dig(folder/'inventory-152.json')
    inventory=load(root/'inventory.json')
    assert len(inventory)==188
    for f,h in inventory.items():assert dig(root/f)==h
    assert load(folder/'release-153.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={f:dig(root/f)for f in TRACKED},receipts={f:dig(folder/f)for f in RECEIPTS})
    d={k:load(folder/(k+'-153.json')) for k in PARTS}
    assert all(r['inventory']==BASE for r in d.values())
    d['qualification']=load(folder/'qualification-153.json')
    qualification(root,d['qualification'],d)
    market(d['market'])
    choices(root,d['choice'])
    interactions(d['interactions'])
    runtime(root,d['runtime'])
    display(root,d['display'])
    regression(root,d['regression'])
    timing(root,d['speed'])
    w=d['wire']
    assert w['source']==dig(root/'tests/paired_146.py') and not w['model']
    assert len(w['ui'])==len(w['headless'])==24
    for a,b in zip(w['ui'],w['headless'],strict=True):
        assert all(a[k]==b[k] for k in ['n','key','calls','tx','content'])
        assert a['widget'] and not b['widget'] and b['batch']==2 and a['calls']==1
        assert all(n>0 for r in (a,b)for n in r['intermediate'])
    totals=[sum(row['rx']+sum(row['intermediate'])for row in w[k]) for k in ['ui','headless']]
    assert totals==[127492,51733]
    return coverage(load(root/'docs/usage-153.json'),d)
if __name__=='__main__':
    print('Native 1.0.53 - evidence references:',len(verify()))
