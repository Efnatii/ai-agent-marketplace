"""Offline verification of the delivered files and observations. No model or live environment."""
from pathlib import Path
import hashlib, json, re, sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot157 as prior
V='1.0.58'
ENG='native-eb837785afa96c2f'
NEW='6291f35790bf2548f3fd1ba7fd4d8ee4f892f45ebd3b6bc306226c8dc492b18d'
OLD='d518a6831868e83842889b7b8c2c9416027bc1acac73ad78c8474fff9ca29fc9'
TRACKED=frozenset("""
README.md tests/check_release.py tests/check_158.py tests/snapshot157.py tests/negative_158.py
tests/application_158.py tests/state_158.py tests/profiles_158.py tests/chooser-158.mjs tests/review-158.mjs
tests/effects-158.mjs tests/timing-158.mjs tests/lookup-files-158.mjs
tests/arguments_158.py tests/arg-view-158.mjs tests/args-158.mjs tests/observe_args_158.py
docs/release-1.0.58.md docs/verification-158.md docs/contracts-158.md tools/package_release.py
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md docs/architecture-152.md
""".split())
NAMES=['release-approval','application','state','profiles','widget-build','review','selection','timing','lookups','effects','arguments']
RECEIPTS=frozenset([n+'-158.json' for n in NAMES]+['inventory-157.json','manifest-157.txt'])|{p.name for p in (ROOT/'evidence').glob('prior-157-*.txt')}
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def sig(v):return isinstance(v,str) and bool(re.fullmatch('[a-f0-9]{64}',v))
def h(s):return hashlib.sha256(s.encode('utf8')).hexdigest()

def market(d,ref=NEW):
    m,r,c,i=[d[x]for x in ('marketplace','routes','commands','injection')]
    assert all(t['inventory']==ref for t in [m,r,c,i,d])
    assert m['version']==V and m['accepted'] and m['files']==m['checkedAgain']==190 and m['unchanged']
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

def process(root,a):
    assert a['inventory']==NEW and a['engine']==ENG
    assert len(market(a['market']))==22
    steps=a['transaction']
    assert a['transactionStart']and sig(a['transactionLog'])and sig(a['node'])
    assert [s['action']for s in steps]==['start','upgrade','idempotence','rollback','candidate']
    for row,h in zip(steps,[OLD,NEW,NEW,OLD,NEW],strict=True):
        assert row['verified']==191 and row['registered']==1 and row['sourceHash']==h
        assert row['engine']==(ENG if h==NEW else prior.OLD)
        assert row['version']==(V if h==NEW else '1.0.57')
    suites=a['suites']
    assert set(suites)==set('architecture contract source-edits widget-receipt node-format-147 format-choices-136 guest-view-136 source-capacity source-intent-148 file-project-148 source-selection-138 project-env-149 actions-150 compare-152 revision-flow-157 flow catalog-batch package-catalog project-selection-155 selection-134 language-paths-142 intent_123 intent_124 intent_125 intent_127 intent_extra125 guidance-151 help-list-137 review-158 chooser-158 args-158'.split())
    assert sum(s['summary']['tests'] for s in suites.values())==1045
    assert a['previous']==OLD and set(a['control'])=={'review-158','chooser-158'}
    for k,passing,total in [('review-158',35,48),('chooser-158',26,43)]:
        control=a['control'][k]
        assert control['file']==suites[k]['file'] and sig(control['transcript'])
        counts=control['summary']
        assert counts['pass']==passing and counts['tests']==total==suites[k]['summary']['tests']
        assert counts['fail']==total-passing==len(set(control['failed'])) and not suites[k]['failed']
    for k,row in suites.items():
        assert row['file']==dig(root/'tests'/(k+'.mjs')) and sig(row['transcript'])
        t=row['summary']
        assert t['pass']==t['tests']>0 and not any(t[k] for k in ('fail','cancelled','skipped','todo'))
    assert a['market']['marketplace']['calls']==26

def application(root,d):
    assert d['inventory']==NEW and d['version']==V and d['engine']==ENG
    assert d['driver']==dig(root/'tests/application_158.py')
    assert d['fixture'] and not d['inference'] and len(set(d['docs']))==3
    assert d['cells']==5 and d['executed']==['23','42','52','14','42']
    assert d['staleRejected'] and d['sameRevision'] and d['recovered']
    calls=[row for row in d['actions'] if row['action']!='wait']
    assert all(row['status']=='completed' for row in d['actions'] if row['action']=='wait')
    assert [x['action'] for x in calls]==['kit','inline','apply','rerun','apply','rerun','inline','apply']
    for i,x in enumerate(calls):
        keys=set(x['keys'])
        assert x['status']==('failed' if i in [4,6] else 'completed')
        assert sig(x['request']) and 'script_path' not in keys
        assert ('code' in keys)==(i in [1,6])
        assert ('edit' in keys)==(x['action'] in ['apply','rerun'])
        if i in (2,3,4,5):assert 'inputs' in keys
    doc=root/'plugins/native-code-mode/skills/native-execution/references/edits.md'
    snippets=re.findall(r'\x60{3}javascript\n(.*?)\n\x60{3}',doc.read_text('utf-8'),re.S)
    assert [h(x)for x in snippets[:3]]==d['docs']

def state(root,d):
    assert d['inventory']==NEW and d['version']==V and d['engine']==ENG
    assert d['driver']==dig(root/'tests/state_158.py') and d['cells']==len(set(d['programs']))==4
    assert d['fixture'] and not d['inference']
    status=[x['status'] for x in d['actions'] if x['action']!='wait']
    assert len(status)==14 and all(v==('failed' if i in (2,5,8,10) else 'completed') for i,v in enumerate(status))
    assert all(sig(x['request']) and 'script_path' not in x['keys'] for x in d['actions'])
    duplicate,session,transfer,argv=d['executed']
    assert duplicate=={'id':9,'refused':True,'value':'91'}
    assert session==dict(id=13,failed=True,persisted='42',fresh='False')
    assert transfer['id']==33 and transfer['modeDenied'] is True
    assert transfer['printOnly']['saved'] is False and transfer['sent']==dict(saved=True,printed='81')
    assert transfer['received']==dict(n=81,zero=0,available=False)
    assert type(transfer['received']['zero']) is int and transfer['received']['available'] is False
    assert argv==dict(id=49,node=['first.csv','second.csv'],bun=['first.csv','second.csv'])

def profiles(root,rows):
    assert [s['scope'] for s in rows]==['workspaceWrite','dangerFullAccess']
    assert len(set(s['query'] for s in rows))==1
    for row,exe in zip(rows,['chrome.exe','msedge.exe'],strict=True):
        assert row['executable']==exe and sig(row['browserSha']) and sig(row['cli'])
        assert row['inventory']==NEW and row['version']==V and row['engine']==ENG
        assert row['driver']==dig(root/'tests/profiles_158.py') and row['fixture'] and not row['inference']
        val=row['results']
        assert val['key']=='node/playwright' and val['mode']=='isolated' and val['exit']==0
        assert val['lib'] and val['version'] and val['sizes']==[[220,120,'42'],[320,80,'42']]
        assert [t['action']for t in row['calls']if t['action']!='wait']==['kit','help','node']
        assert all(x['status']=='completed' for x in row['calls'])
        assert {'code','project','mode','args'}<=set(row['calls'][2]['keys'])

def lookups(root,d):
    assert d['inventory']==NEW and d['driver']==dig(root/'tests/lookup-files-158.mjs')
    assert d['versions']==['1.0.57',V] and len(d['rows'])==6
    for n,row in enumerate(d['rows']):
        assert row['pass']==1+n%3 and row['query']==('docx' if n>=3 else 'playwright')
        assert row['order']==([1,0] if n%3==1 else [0,1])
        assert row['totals']==[sum(m.values()) for m in row['calls']]
        if n:assert row['equal'] and row['relativeEqual'] and row['totals'][0]==row['totals'][1]>0
    assert [r['totals'] for r in d['rows'][3:]]==[[97,97],[94,94],[94,94]]

def effects(root,d):
    assert d['inventory']==NEW and d['engine']==ENG
    assert d['driver']==dig(root/'tests/effects-158.mjs')
    assert d['dependencies']['acorn'] and d['dependencies']['papaparse']
    rows=d['rows']
    assert [r['id'] for r in rows]==list(range(1,59))
    assert len({r['question'] for r in rows if r['question'].strip()})==58
    assert d['counts']=={k:sum(r['kind']==k for r in rows) for k in ('api','data','simulation')}==dict(api=27,data=25,simulation=6)
    expected=['cost1',1,1,True,'cost1',1,'a = 3','a = 1','before',True,2,True,True,True,True,False,False,0,1,1,'41','42',
              [102],12,[42],4,2,1,7,['a','b'],1,['emit'],dict(total=0,approved=False),['A','B','C'],'9007199254740993',
              [False,0,6],['1','Клемма, 4 мм','2'],34,8,4,['head','body','tail'],17,False,dict(issue='absent'),False,
              '42',True,True,'first.csv',0,[2,4],12,True,['LANG'],17,110,2,False]
    encode=lambda obj:json.dumps(obj,sort_keys=True,allow_nan=False)
    for row,value in zip(rows,expected,strict=True):
        assert encode(row['before'])!=encode(row['after'])==encode(value)
    assert {r['id'] for r in rows if r['kind']=='simulation'}=={9,13,23,24,33,49}


def review(root,d):
    assert d['inventory']==NEW and d['driver']==dig(root/'tests/review-techniques-157.mjs')
    rows=d['rows']
    examples=load(root/'evidence/examples-157.json')
    notes=load(root/'docs/decisions-157.json')
    assert len(rows)==len(examples)==len({r['id'] for r in rows})==82
    assert sorted({r['type']for r in rows})==[r['type'] for r in notes]==list(range(1,59))
    assert len({r['check'] for r in notes})==58 and all(r['exception'] for r in notes)
    assert len({r['bad'] for r in rows})==82
    for x,y in zip(rows,examples,strict=True):
        assert x['id']==y['id'] and x['detected'] and x['rejected']
        assert x['id'] in x['found'] and x['control']==[]
        assert x['bad']!=x['good'] and all(x[k]==h(y[k]) for k in ('bad','good'))
    assert len(d['checks'])==28 and all(v['ok'] and sig(v['sha']) for v in d['checks'])
    assert {x['id'] for x in rows if x['type']==1}=={'SRC01','SRC03','SRC09'}

def selection(root,d):
    assert d['inventory']==NEW and d['driver']==dig(root/'tests/routes-157.mjs')
    bank=root/'tests/misuse-157.json'
    cases=load(bank)
    assert len(cases)==len({v['id'] for v in cases})==len({v['query'] for v in cases})==97
    source=root/'evidence/selection-157.json'
    assert d['priorReceipt']==dig(source)
    for g,ver,correct in [(load(source)['issued'],prior.OLD,97),(d['issued'],ENG,97)]:
        for mode in ('single','batch'):
            src=g[mode]
            assert src['tag']==ver and src['mode']==mode and src['digest']==dig(bank)
            assert src['passed']==sum(x['ok']for x in src['rows'])==correct
            for x,y in zip(src['rows'],cases,strict=True):
                assert x['id']==y['id']
                if x['ok']:assert x['actual'] in y['expected'].split('|')
        assert all((x['actual'],x['ok'])==(y['actual'],y['ok']) for x,y in zip(g['single']['rows'],g['batch']['rows'],strict=True))
    assert 'baseline' not in d

def timing(root,d):
    assert d['inventory']==NEW and d['driver']==dig(root/'tests/timing-158.mjs')
    assert d['versions']==['1.0.57',V] and d['warmups']==2
    assert len(d['rows'])==40
    for q in ('playwright','docx'):
        rows=[x for x in d['rows'] if x['query']==q]
        assert [x['number']for x in rows]==list(range(1,21))
        for x in rows:
            assert x['order']==('AB' if x['number']%2 else 'BA')
            assert x['A']['version']==x['B']['version'] and x['B']['version']
            assert all(0<x[k]['ms']<60000 for k in 'AB')
            if q=='playwright':assert x['B']['launch']=='isolated'

def arguments(root,d):
    assert d['driver']==dig(root/'tests/observe_args_158.py') and d['inventory']==NEW
    assert d['transport']==dig(root/'tests/arguments_158.py') and d['sameRevision'] is True
    rows=d['cases']
    assert [c['name']for c in rows]=='initial edit rerun repeat named empty large failed background wait report literal file'.split()
    assert [c['arguments'] for c in rows]==[2,2,3,2,3,0,22,1,3,3,2,1,4]
    assert [c['version']for c in rows[:4]]==[1,2,2,2]
    assert [c['name']for c in rows if c['error']]==['failed']
    assert [c['stdout']for c in rows[:7]]==['2','37','59','50','7','17','22']
    assert rows[9]['stdout']=='3' and all(sig(c['sha'])for c in rows)
    page=d['render']
    assert page['engine']==ENG and page['driver']==dig(root/'tests/arg-view-158.mjs')
    assert page['widget']==load(root/'evidence/widget-build-158.json')['html']
    assert not page['errors'] and not page['requests'] and sig(page['standalone']) and sig(page['transport'])
    assert len(page['cases'])==45 and len(page['screens'])==15
    sizes={(340,'dark'),(760,'dark'),(540,'light')}
    assert {(t['width'],t['theme'])for t in page['cases']}==sizes
    assert all(sig(x['sha256'])for x in page['screens'])
    assert {(t['width'],t['name'])for t in page['screens']}=={(w,k)for w,_ in sizes for k in ('rerun','edit','large','wait','named')}
    for w,t in sizes:
        actual=[x for x in page['cases'] if x['width']==w and x['theme']==t]
        assert [x['name']for x in actual]=='rerun edit repeat rerun named large wait empty rerun initial failed background report literal file'.split()
        for x in actual:
            expected=next(c['arguments']for c in rows if c['name']==x['name'])
            assert x['rows']==expected and x['panels']==int(expected>0) and x['stable']
            if x['name']=='large':
                a,b,c=x['expansion']
                assert a==c and a<b
    host=d['host']
    assert host['fixture'] and not host['inference'] and host['sameRevision'] and host['paired']==2
    assert host['cli']==load(root/'evidence/application-158.json')['host']
    assert host['runtimes']==['bun','node']
    assert host['orders']==[[21,1,'23','completed'],[21,2,'42','completed'],[26,2,'52','completed'],
                            [23,None,'','failed'],[7,2,'14','completed']]

def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    assert root.resolve(strict=True)==root and root.is_dir()
    folder=root/'evidence'
    assert prior.check(root)=={p for p in RECEIPTS if p=='manifest-157.txt'or p.startswith('prior-157-')}
    assert dig(folder/'inventory-157.json')==OLD and NEW==dig(root/'inventory.json')and prior.engine(root)==ENG
    inventory=load(root/'inventory.json')
    assert len(inventory)==191
    for name,value in inventory.items():assert dig(root/name)==value
    assert load(folder/'release-158.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={k:dig(root/k)for k in TRACKED},receipts={k:dig(folder/k)for k in RECEIPTS})
    release=load(folder/'widget-build-158.json')
    assert inventory['plugins/native-code-mode/native-releases/'+ENG+'/'+release['emitted']]==release['sha256']
    assert release['emittedBytes']<release['sourceBytes']
    host=load(folder/'release-approval-158.json')['market']['marketplace']['cli']
    for name,test in [('release-approval',process),('application',application),('state',state),('profiles',profiles),
                      ('review',review),('selection',selection),('timing',timing),('lookups',lookups),('effects',effects),('arguments',arguments)]:
        data=load(folder/(name+'-158.json'))
        if name in ('application','state'):assert data['host']==host
        if name=='profiles':assert all(m['cli']==host for m in data)
        test(root,data)
    assert load(folder/'widget-build-157.json')['sha256']!=release['sha256']
    assert release['emitted']=='native-widget-client-'+release['source']+'.js'
    assert release['emittedBytes']==(root/'plugins/native-code-mode/native-releases'/ENG/release['emitted']).stat().st_size
    return inventory
if __name__=='__main__':
    print('Native 1.0.58. Files in inventory:',len(verify()))
