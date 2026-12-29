"""Offline, no application connections. Reject drift in cases, expected outputs or scope."""
from pathlib import Path
import ast, hashlib, json, math, random, re, statistics, sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot153 as prior
import coverage_154
from request_cost_154 import summarize, TASKS, EXPECT
V='1.0.54'
ENG='native-d17c4bac2a96c59a'
NEW='ca23384226ecbb8d1ffbada3c76d08fdb78cf1d925d8c31534a99340a3e41ede'
OLD='edd6f3e3ac1b4429eb6144cf6648078b7d464a31a9e967ef2f35f675b114bf8e'
CHECKED='23e85f37a11f8bb4a4816595002fea81b1136595447138fad8d23d682208af0f'
BROWSER='8851ea0a8031fba89756cb159fab3d1e5576c8a26059474a6f479676c28572a6'
TRACKED=frozenset("""
README.md install.py docs/usage-154.json docs/architecture-154.md docs/release-1.0.54.md docs/verification-154.md
tests/check_154.py tests/negative_154.py tests/coverage_154.py tests/indent_154.mjs tests/wait_revision_154.py
tests/background_error_154.mjs tests/cases-154.txt tests/check_release.py
tests/command_skills.py tests/contract.mjs tests/control_154.mjs
tests/controls-154.txt tests/decisions-154.mjs tests/install_cost_154.py
tests/installer_scope_154.py tests/integration_bpy_154.js tests/integration_parts_154.py
tests/lab_views.mjs tests/live-errors.mjs tests/live_flow_154.js
tests/live_flow_154.py tests/marketplace_install.py tests/quick_154.mjs
tests/real_routes138.py tests/request_cost_154.py tests/skills_154.py
tests/snapshot153.py tests/source_cards_154.mjs tools/package_release.py
tools/version.py
""".split())
NAMES='release-approval release-decisions integrations release-display data widget-build paired release-scope'.split()
RECEIPTS=frozenset([s+'-154.json' for s in NAMES]+['inventory-153.json','manifest-153.txt','inventory-four154.json','inventory-checked154.json'])|{p.name for p in (ROOT/'evidence').glob('prior-153-*.txt')}
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def sig(v):return isinstance(v,str) and bool(re.fullmatch('[a-f0-9]{64}',v))
def hashed(b):return hashlib.sha256(b).hexdigest()
def market(d,ref=NEW):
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
    assert d['baseline']==OLD and d['inventory']==NEW and d['engine']==ENG and not d['inference']
    scenarios=[]
    for name,now,prev,n,wrong,unsafe in [
        ('cases','candidate','original',56,28,12),('controls','actions','actionsBefore',64,46,29)
    ]:
        spec=root/('tests/'+name+'-154.txt')
        rows=d[now]['results']
        original=d[prev]['results']
        assert d[now]['summary']['digest']==dig(spec)==d[prev]['summary']['digest']
        assert d[now]['summary']['total']==n==len(rows)==len(original)
        assert sum(not x['ok']for x in original)==wrong==d[prev]['summary']['failed']
        assert sum(x['forbidden'] for x in original)==unsafe==d[prev]['summary']['forbidden']
        assert not any(d[now]['summary'][k]for k in ['failed','diverged','files','forbidden'])
        lines=[l for l in spec.read_text('utf8').splitlines() if l and not l.startswith('#')]
        for raw,row,before in zip(lines,rows,original,strict=True):
            code,refs,want,avoid,query=raw.split(' ',4)
            for x in (row,before):
                assert [x[k]for k in ('id','refs','want','ban','query')]==[code,list(map(int,refs.split(','))),want.split(','),avoid,query]
            assert (before['actual']in row['want'] and before['batch']==before['actual'] and not before['forbidden'])==before['ok']
        scenarios.extend(rows)
    prior=load(root/'evidence/choice-153.json')
    known={x['id']:x for x in prior['cases']}
    for k,size in [('tasks',256),('guards',24),('practical',24),('fit',36)]:
        rows=d['other'][k]['results']
        assert len(rows)==size
        for row in rows:
            old=known.pop(row['id'])
            assert all(old[key]==row.get(key) for key in ('refs','want','ban','query'))
            if k=='fit':
                assert row['ok']and row['got']in row['want']
            else:scenarios.append(row)
    assert not known and len(scenarios)==424 and len({x['id']for x in scenarios})==424
    assert sum(x['ban']=='execute'for x in scenarios)==94
    for row in scenarios:
        assert row['ban'] and row['actual']!=row['ban'] and row['actual']==row['batch']
        assert row['ok']and not row['forbidden']and row['actual']in row['want']
        assert row['refs'] and all(1<=v<=230 for v in row['refs'])
    extra=d['other']['specialty']['results']
    assert len(extra)==24 and sum(r['want']is None for r in extra)==12
    for i,r in enumerate(extra,1):
        assert r['id']==i and r['ok']and r['got']==r['many']==r['want']
    queries=[x['query']for x in scenarios+d['other']['fit']['results']+extra]
    assert len(queries)==484 and len(set(queries))==483
    fast=d['quick']['rows']
    assert len(fast)==16 and d['quick']['engine']==ENG
    for i,(a,b) in enumerate(zip(d['quickBefore']['rows'],fast,strict=True)):
        assert a['query']==b['query'] and b['expected']==b['actual'] and b['ok']
        assert a['asked']==1 and b['asked']==int(i>=8)
def lifecycle(root,q):
    assert q['inventory']==NEW and q['engine']==ENG
    assert q['source']==dig(root/'tests/edges153.js') and q['threads']==1 and not q['inference']
    eng=root/'plugins/native-code-mode/native-releases'/ENG
    assert q['kit']==(eng/'flow.sha256').read_text().strip()
    assert q['audio_history_bytes']==1644
    seen=set()
    for x in q['results']:
        assert x['ok'] and x['calls'] and x['out'] and x['ms']>0
        for t in x['out']:
            assert t['ok'] and t['id']not in seen and t['got']==t['want'] and t['refs']
            seen.add(t['id'])
        if x['case']=='media':assert x['imageReceived']and x['audioReceived']!=x['audioOmitted']
        if x['case']=='edit':assert x['bytesVerified']
        if x['case']=='controlFlow':assert x['waited']and x['notifications']==1
        if x['case']=='fault':assert x['errorDelivered'] and x['errorRoute'] in {'immediate','observer'}
    assert len(q['results'])==15 and seen=={'S%02d'%i for i in range(1,16)}
    z=q['review']['probe']
    assert z['singleDelivery']and z['executions']==z['hostResults']==1 and z['success']and not z['errors']
    assert z['resourceSha256']==load(root/'evidence/widget-build-154.json')['html']
    o,=z['observations']
    assert o['visible'] and o['label']and not o['empty']and o['errorFields']>0 and sig(o['sha256'])
    assert [x['selected'] for x in o['tabs']]==[False,True]and all(x['failed']for x in o['tabs'])
def chains(root,f):
    assert f['inventory']==NEW and f['engine']==ENG and f['version']==V and f['verified']==187
    assert f['sandbox']=='workspaceWrite' and not f['inference']
    assert f['jsSha']==dig(root/'tests/live_flow_154.js') and f['driverSha']==dig(root/'tests/live_flow_154.py')
    assert sig(f['trace']) and len(f['calls'])==33 and all(sig(t['sha'])for t in f['calls'])
    assert [x['op']for x in f['calls']if x['status']=='failed']==['calc.update','calc.page','edit','edit']
    assert all(x['status']=='completed'or x.get('error')for x in f['calls'])
    assert set(f['tests'])==set(f['results'])==set(coverage_154.CHAIN)
    z={k:x['value']for k,x in f['results'].items()}
    c=z['choice']
    assert c['found']and c['listed']==1 and c['profile']==V and c['key']=='op/table.diff'and c['issues']==1
    assert c['refused'] and not c['installed'] and c['choice']=='install' and c['after']==0
    assert all(z['denied'].values())
    page=z['pages']
    amounts=[i*13 for i in range(1,10)]
    assert page['original']==sum(amounts) and page['updated']==page['total']==page['independent']==sum(amounts)+13
    assert page['parts']==[0,4,8] and page['complete']and page['last']==page['rows']==9
    assert page['reused']==8 and page['computed']==1
    assert page['status']=={'stale':'failed','independent':'done','forbidden':'skipped'}
    s=z['stream']
    assert s['correct']and s['bytes']==36004 and s['pages']==2 and s['tail']==list(b'END')
    assert s['digest']==hashed(('a'+'Ж'*18000+'END').encode())
    assert s['state']=='completed'and s['exit']==0
    q=z['checkpoint']
    assert q['ok']==[True,True] and q['value']==89 and q['reused'] and q['executions']==1
    assert q['cold']['workers']==1 and q['warm']['workers']>1
    t=z['recipe']
    assert t['calls']==t['testCount']==1 and t['changed']and t['hashMatches']and t['ok']and t['value']==1513
    ed=z['edit']
    assert ed['ref'] and ed['ok']and ed['versions']==[1,2]and ed['saved']=='created'
    assert ed['a']==17*83 and ed['b']==17*89 and f['fileMatch']
    assert f['saved']==ed['sha']==hashed(b'quantity = 17\nprice = 89\ntotal = quantity * price\nprint(total)')
    assert f['waitedEdit']==dict(job=True,version=2,sha256=f['saved'])and 'version'in f['priorLoss']
    a=z['advice']
    assert a['version']==V and not a['ran'] and a['diagnosed']==['python']and a['versionOnly']==0
    assert len(a['blocked'])==10 and all(a['blocked'])and len(a['hints'])==8 and all(a['hints'])
    assert all(v[0]=='manual'for v in a['steps'])and a['touches']==[0,'python']
    r=z['references']
    assert r['refusal']==[True,True] and all(r[k] for k in ('source','forked','inherited','incompatible'))

def acceptance(root,a):
    assert a['inventory']==NEW and a['engine']==ENG
    names=market(a['market'])
    assert len(names)==len(a['guides']['skills'])==22
    assert a['guides']['inventory']==NEW and {'$'+v for v in a['guides']['skills']}==names
    guide=a['guides']['results']
    assert guide['recipe']['value']==dict(ok=True,tests=1,answer='7',hash=True)
    assert guide['query']['value']['rows']==[{'total':'42'}]
    two=guide['read']['value']
    assert two['zero'] and two['target'] and two['pages']==[1,2] and two['count']==4
    assert guide['compare']['calls']
    steps=a['transaction']
    assert a['transactionStart'] and sig(a['transactionLog'])
    assert [s['action']for s in steps]==['start','upgrade','idempotence','rollback','candidate']
    for step,expected in zip(steps,[OLD,NEW,NEW,OLD,NEW],strict=True):
        assert step['verified']==188 and step['sourceHash']==expected
        assert step['version']==(V if expected==NEW else '1.0.53')
        if expected==NEW:assert step['engine']==ENG
    lifecycle(root,a['lifecycle'])
    chains(root,a['chains'])
    b=a['tests']
    assert [len(b['install'][k])for k in ['installer_scope_154','same_version']]==[7,10]
    assert len(b['suites'])==48
    total=0
    for k,v in b['suites'].items():
        counts=v['summary']
        assert v['source']==dig(root/'tests'/(k+'.mjs')) and sig(v['cases']) and sig(v['log'])
        assert counts['pass']==counts['tests']>0 and all(not counts[tag] for tag in ['skipped','fail','todo','cancelled'])
        total+=counts['pass']
    assert total==1297
    cost=a['cost']
    assert cost['test']==dig(root/'tests/install_cost_154.py') and cost['unchanged']
    assert cost['installer'][-1]==dig(root/'install.py') and len(cost['rows'])==4
    for i,row in enumerate(cost['rows']):
        assert row['copy']=='1.0.'+str(50+i) and row['order']==[i%2,1-i%2]
        for key,n in (('before',3),('after',2)):
            x=row[key]
            assert x['files']==187 and x['counts']==[n]and x['digests']==n*187 and 0<=x['before_ms']<=x['ms']

def measure(root,d):
    assert d['inventory']==[OLD,NEW] and d['source']==dig(root/'tests/request_cost_154.py')
    assert d['inputs']==dig(root/'tests/cases-154.txt') and d['tasks']==TASKS
    assert not d['model'] and d['firstExcluded'] and len(d['rows'])==20
    for i,row in enumerate(d['rows']):
        order=[]
        for pick in (i%2,1-i%2):
            kind=(i//2+pick)%2
            for j in [kind,1-kind]:
                name=str(pick)+'sb'[j];order.append(name)
                assert row['answers'][name]==EXPECT
                assert min(row[k][name]for k in ('us','bytes'))>0
        assert row['order']==order
    assert summarize(d['rows'])==d['summary']

def display(root,v):
    e=root/'plugins/native-code-mode/native-releases'/ENG
    w=v['live']
    assert w==load(root/'evidence/widget-build-154.json')
    assert w['sha256']==dig(e/w['emitted']) and w['source']in w['emitted']
    assert v['rendererSource']==dig(root/'evidence/inventory-four154.json')
    old=load(root/'evidence/inventory-four154.json')
    now=load(root/'inventory.json')
    def suffixes(d):
        return {re.sub(r'native-[a-f0-9]{16}/','',k):h for k,h in d.items()}
    left,right=suffixes(old),suffixes(now)
    assert left.keys()==right.keys()
    assert {k.split('/')[-1]for k in left if left[k]!=right[k]}=={'agent.mjs','prepare.py','server.mjs','native-execution.mjs','native-repl-bridge.mjs'}
    for key,n in [('all',45),('lines',27),('motion',144)]:
        t=v[key]
        assert not t['errors'] and len(t['results'])==n and t['html']==w['html']
        assert all(sig(v) for v in t['png'].values())
        assert all(r.get('ok',True) and r.get('excess',0)<=1 for r in t['results'])
    q=v['reopen']
    assert not q['errors']and q['sha256']==w['html']and len(q['observations'])==17
    assert not q['parked']['sizes']and all(o['stable']for o in q['observations'])
    assert q['idle']['frames']>=60 and not q['idle']['sizeChanges']
    edge=v['edge']
    assert edge['result']==NEW and edge['focus'] and edge['exited'] and edge['html']==w['html']
    assert sig(edge['page']) and sig(edge['capture']) and min(edge['dim'])>=600
    z=v['browser']
    assert z['exact'] and not z['errors'] and z['ok']==len(z['rows'])==15
    assert all(c['expected']==c['observed'] for c in z['signs'])
    for r in z['rows']:
        assert r['good'] and not any(r['overflow']) and all(r['rule'].values())
        assert set(r['panes'])=={'cell','code','archiveCode','extra','archive','output','automatic','autoArchive'}
        assert all(p['copy'] and p['matches'] and p['tokens']>0 for p in r['panes'].values())
    cases=v['examples']
    assert cases['source']==dig(e/'native-raw-view.mjs') and len(cases['cases'])==cases['count']==32
    for c in cases['cases']:
        assert not c['bad']and all(c['checks'].values())
        if c['language']=='python':
            assert ast.dump(ast.parse(c['input']))==ast.dump(ast.parse(c['text']))
    a,b=(v['indent'][k]for k in ('Base','Issued'))
    assert a['driver']==b['driver']==dig(root/'tests/indent_154.mjs')
    assert b['layout']==cases['source'] and b['report']==dig(e/'native-repl-presentation.mjs')
    assert a['layout']!=b['layout'] and len(a['rows'])==len(b['rows'])==21
    assert sum(not r['ok'] for r in a['rows'])==20
    assert all(b['safety'].values()) and len(b['safety'])==9
    for old,new in zip(a['rows'],b['rows'],strict=True):
        assert all(old[k]==new[k]for k in ('input','lang','want','id'))
        assert new['ok'] and all(new['checks'].values())
        text=new['shown']
        assert new['out']==text.replace('\r\n','\n').replace('\r','\n')
        assert not re.search(r'^[ \t]*\t',text,re.M)
        assert [len(re.match(r'^ *',line).group())for line in text.splitlines()]==new['want']
        assert all(i%4==0 for i in new['want'])
        if new['lang']=='python':assert ast.dump(ast.parse(new['input']))==ast.dump(ast.parse(text))

def scope(root,z,data,ext):
    assert z['exercised']==z['ready']==NEW and z['engine']==ENG
    assert len(data['component'])==10 and len(data['results'])==37
    idx=load(root/'inventory.json')
    assert all(h in idx.values() for h in data['component'].values())
    assert len({v['id'] for v in data['results']if v['status']=='pass'})==37
    assert data['results'][7]['raised']['query']>=1
    for name,expected,n,conn in [('transfer',4,14,3),('edits',1,8,1)]:
        r=z['preflight'][name]
        assert r['test']==dig(root/'tests/matrix129.py')and r['calls']==n and r['connections']==conn
        assert len(r['rows'])==expected and all(x['ok']and x['want']==x['observed']for x in r['rows'])
    expected={'c':'4097,63,2200,400','cpp':'10 16 32 63','csharp':'3704','rust':'29','r':'4 3','julia':'2 4',
        'octave':'2 4 1','lua':'2,4,5','wasm':'5','matlab':'7 3','sql':'A = 2050, B = 455'}
    assert z['rejected']==5 and len(z['guest'])==len(expected)
    for name,answer in expected.items():
        r=z['guest']['isolated-'+name]
        assert r['exit']==0 and r['isolated'] and r['output']==answer and sig(r['wire'])
    assert z['packagesTest']['pin']==NEW and z['packagesTest']['file']==dig(root/'tests/usage153.py')
    assert z['packagesTest']['mode']=='scripted'and z['runs']==19
    assert {int(v)for v in z['libraries']}==set(range(195,231))-{210,211}
    assert len({t['name']for t in z['libraries'].values()})==19
    assert all(sig(r['code'])and r['observed']==r['want']for r in z['libraries'].values())
    assert {r['language']for r in z['libraries'].values()}=={'node','python','powershell','bun','r','matlab'}
    a,b=z['revision']['before'],z['revision']['final']
    assert b['driver']==a['driver']==dig(root/'tests/wait_revision_154.py')
    prefix=root/'plugins/native-code-mode/native-releases'/ENG
    assert b['router']==dig(prefix/'native-repl-bridge.mjs') and b['module']==dig(prefix/'native-execution.mjs')
    assert a['module']!=b['module'] and a['router']!=b['router'] and b['engine']==ENG
    assert {t['name']for t in a['cases']if not t['ok']}=={'powershell','python','bun','failed'}
    assert [q['name']for q in b['cases']]==['bun','powershell','python','unnamed','failed']
    for old,v in zip(a['cases'],b['cases'],strict=True):
        assert v['name']==old['name']and v['ok']
        if 'exposed'in v:assert v['exposed']==(v['name']=='failed')
        else:
            assert v['version']==2 and v['sameJob'] and v['match'] and v['reopen'] and v['running']
            assert v['stdout']=='1513' and not old['match']
    bpy=ext['bpy']
    assert bpy['inventory']==CHECKED and not ext['liveExternalBlender']
    assert bpy['result']['package']=='bpy'and bpy['result']['exact']and bpy['result']['a']=='5.3.1 Probe54'
    assert bpy['result']['b']==["['Probe54']","0 False"]
    k=ext['kompas']
    assert k['isolated'] and k['verified'] and k['parts']==2 and k['api']==7

def sections(root):
    folder=root/'evidence'
    data={k:load(folder/(k+'-154.json'))for k in NAMES}
    choices(root,data['release-decisions'])
    acceptance(root,data['release-approval'])
    measure(root,data['paired'])
    display(root,data['release-display'])
    scope(root,data['release-scope'],data['data'],data['integrations'])
    book=coverage_154.collect(root)
    assert len(book)==230 and book==load(root/'docs/usage-154.json')
    assert [r['id']for r in book]==list(range(1,231))
    assert sum(bool(t['examples'])for t in book)==173
    assert sum('1.0.54 · выпуск'in t['evidence'].values()for t in book)==191
    assert all(t['history']and t['checks']for t in book)
    return book

def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    assert root.resolve(strict=True)==root and root.is_dir()
    folder=root/'evidence'
    assert prior.check(root)=={p for p in RECEIPTS if p=='manifest-153.txt'or p.startswith('prior-153-')}
    assert dig(folder/'inventory-153.json')==OLD
    assert dig(folder/'inventory-four154.json')==BROWSER and dig(folder/'inventory-checked154.json')==CHECKED
    assert NEW==dig(root/'inventory.json') and prior.engine(root)==ENG
    inventory=load(root/'inventory.json')
    assert len(inventory)==188
    for file,digest in inventory.items():assert dig(root/file)==digest
    assert load(folder/'release-154.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={k:dig(root/k) for k in TRACKED},receipts={k:dig(folder/k)for k in RECEIPTS})
    return sections(root)
if __name__=='__main__':
    print('Native 1.0.54 - evidence references:',len(verify()))
