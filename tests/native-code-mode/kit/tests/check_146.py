"""Check original evidence and observed results, with no network, environment or model dependencies."""
from pathlib import Path
import hashlib,json,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot145 as prior
import measures_146
V='1.0.46'
ENG='native-27fd509c2c126fab'
NEW='f0e6e99e6a85eda4371847b04f1b4b0686420634561f449b5c5bb9a01647d000'
OLD='da9c506a781cf32d4a5c51c8fe4ce841f6bda4a88be1fbf0f510f94ff9ab34bb'

TRACKED=frozenset("""
README.md docs/architecture-146.md docs/verification-146.md docs/release-1.0.46.md
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md
tests/edit-languages-146.mjs tests/negative_146.py tests/harness138.py tests/real_routes138.py tests/stamp_140.py tests/snapshot145.py
tests/paired_146.py tests/cold_146.py tests/tail_146.py tests/file_timing146.py tests/measures_146.py
tests/file-help-146.json tests/file-help-146.mjs tests/file_projects_146.py tests/check_release.py tests/check_146.py
tools/package_release.py tests/followup_146.py tests/selection-146.mjs tests/first-failure.mjs tests/command_skills.py tools/build-widget.mjs
""".split())
RECEIPTS=frozenset("""
inventory-145.json benchmarks-146.json cold-146.json powershell-tail-146.json bun-timing-146.json regression-146.json
commands-stable146.json injection-stable146.json marketplace-stable146.json routes-stable146.json
guests-146.json edits-146.json languages-146.json methods-146.json packages-146.json routing-146.json
desktop-146.json files-agent-146.json file-choice-146.json file-projects-146.json csv-146.json
widget-build-146.json revision-146.json followup-146.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def hashable(x):return type(x)is str and bool(re.fullmatch('[a-f0-9]{64}',x))
def digest(b):return hashlib.sha256(b).hexdigest()
def verify_revision(t,d):
    assert d['inventory']==NEW and d['runner']==dig(t/'edit-languages-146.mjs')
    names='javascript typescript python powershell sql csharp c cpp rust julia r matlab octave lua wasm'.split()
    for key,engine in [('before',prior.OLD),('after',ENG)]:
        r=d[key]
        assert r['engine']==engine and r['denied']==360 and [v['language'] for v in r['rows']]==names
        for i,row in enumerate(r['rows']):
            lang=row['language']
            accepted=4 if key=='after'or i<4 else 0
            assert row==dict(language=lang,read=0 if key=='before' and lang in ('c','r') else 4,
                             total=4,replay=accepted,display=accepted,edit=accepted,job=accepted),lang

def verify_routing(t,routing):
    assert not routing['inference']and routing['control']==OLD and routing['runner']==dig(t/'source-145.mjs')
    samples=load(t/'languages-145.json')
    assert len(samples)==len({a for a,b,c in samples})==60 and routing['dataset']==dig(t/'languages-145.json')
    assert len({q for k,v,q in samples})==60
    assert {x[1]for x in samples}=={None,'node','bun','powershell','python','query',*set(load(t/'examples-142.json')).difference({'sql'})}
    for key,expected_counts in [('before',[35,25,35,25,13]),('after',[35,25,35,25,13])]:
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
def verify_file_choice(t,d):
    assert d['runner']==dig(t/'file-help-146.mjs')and d['cases']==dig(t/'file-help-146.json')
    inputs=load(t/'file-help-146.json')
    assert not d['inference']and d['control']==OLD and len({s for s,k in inputs})==42
    for key,n in [('before',13),('after',42)]:
        count=0
        for row,(query,expected)in zip(d[key],inputs,strict=True):
            assert row['query']==query and row['expected']==expected
            good=row['one']==row['many']==expected and row['direct'] is True
            assert row['ok']==good
            count+=int(good)
        assert count==n

def verify_files(t,d):
    from file_projects_146 import RUNTIMES,ENGINE,AUX
    assert d['verifiedOn']==NEW and d['engine']==ENG and d['runner']==dig(t/'file_projects_146.py')
    assert set(d['policies'])=={'workspace-write','read-only'}
    w=d['policies']['workspace-write']
    ro=d['policies']['read-only']
    assert len(w)==37 and set(ro)=={'about','denied-write'}
    for policy,group in d['policies'].items():
        a=group['about']
        assert a['sandbox']==policy and a['engine']==ENG and a['inventory']==NEW
        for k,row in group.items():
            if k=='about':continue
            assert row['unchanged'] and row['ms']>0 and row['calls']>=len(row['values'])>0
            if k!='editing':assert hashable(row['request'])
            if not k.startswith('reject'):assert len(row['values'])==(4 if k=='editing'else 1)
    def one(k):return w[k]['values'][0]
    def success(x):
        assert x['state']=='completed' and x['exit']==0 and x['terminal']
        assert not (x['failed']or x['private']or x['loaderNoise'])
    assert set(json.loads(one('discovery')['out']))==set(RUNTIMES)
    samples=load(t/'examples-142.json')
    assert set(samples)==set(RUNTIMES) and len(samples)==11
    for lang,g in samples.items():
        v=one('run-'+lang)
        success(v)
        b=(g['code']+'\n').encode()
        assert v['script']==v['finalScript']==dict(sha=digest(b),language=lang,bytes=len(b),samePath=True),lang
        assert v['language']==lang and v['exe']in ENGINE[lang]
        if lang=='lua'and v['exe']=='node.exe':assert v['adapter']=='Fengari'
        if lang=='wasm':assert v['adapter']=='WABT + WebAssembly'
        answer=v['out']
        if lang=='sql':
            data=json.loads(answer)
            assert v['adapter']=='DuckDB'and data['total']==data['count']==2 and data['next']is None
            answer=', '.join(f"{n['panel']} = {n['load_w']}"for n in data['rows'])
        assert answer==g['expected'],lang
    for key,want in {'c-local':'rows=39','cc-local':'29','cxx-local':'31','rust-local':'v=230','jl-local':'46',
                     'relative-cwd':'27','relative-project':'27','wait':'ready','lua-args':'два слова|A&B "C"',
                     'r-args':'one two|x=5','lua-bom':'22','empty-output':''}.items():
        v=one(key)
        success(v)
        assert v['out']==want and v['script']['sha']==v['finalScript']['sha'],key
    assert one('empty-output')['bytes']==0 and one('wait')['waits']>=1
    assert json.loads(one('bind')['out'])['rows']==[{'result':42}]
    for mode in ('report','raw_view'):
        v=one('display-'+mode)
        assert not v['failed']and v['codeShown']and v['resultShown']and not v['private']
    assert one('display-raw_view')['blocks']>=2 and one('display-report')['pathShown']
    for i,(v,want) in enumerate(zip(w['editing']['values'],['42','50','50','42'],strict=True)):
        a=v['response']
        success(a)
        assert hashable(v['request'])and a['out']==want
        if i in (0,3):assert a['script']['sha']==digest(AUX['edit.lua'].encode())
        else:assert not a.get('script')
    for k in range(0,30,6):
        errors=w['reject-'+str(k)]['values']
        assert len(errors)==6 and all(v['failed']and not v['terminal']and not v['readSource']and v['out'].strip()for v in errors)
    for name in ('bad.sql','fail.lua'):
        v=one('failure-'+name.replace('.','-'))
        assert v['failed']and v['error']and v['exit']!=0 and v['sha']==digest(AUX[name].encode())
    yes=one('allowed-write')
    no=ro['denied-write']['values'][0]
    assert yes['sha']==no['sha']==digest(AUX['writable.R'].encode())
    assert yes['exit']==0 and not yes['absent']and not yes['failed']
    assert no['absent']and no['failed']and no['exit']!=0
def verify_live(d):
    data=d['inputs']
    assert set(data)=={'loss.R','spare.lua','cut.rs','feed.jl'}
    expected={'loss.R':('r','peak='+str(max(12+20,8+24+7))),
              'spare.lua':('lua','gap='+str(sum(max(0,b-a)for a,b in [(12,10),(5,8),(4,7),(2,1)]))),
              'cut.rs':('rust','left='+str(6000-sum([880,825,950,1180,690])-3*5)),
              'feed.jl':('julia','lines='+str(9*3+8*2+4*4)+'/'+str(2*3+3*2+6*4))}
    ids={n:digest((v[1]+'\n').encode())for n,v in data.items()}
    assert {k:(a,c)for k,(a,_,c)in data.items()}==expected
    prompt=digest(json.dumps(d['task'],ensure_ascii=False,separators=(',',':')).encode())
    assert not re.search(r'\b(?:native|lua|julia|rust|r|javascript)\b',d['task'],re.I)
    assert set(d['controlled'])=={'base','danger-full-access','workspace-write','read-only'}
    for name,group in d['controlled'].items():
        assert group['engine']==(prior.OLD if name=='base'else ENG)
        assert group['sandbox']==('workspace-write' if name=='base'else name)
        assert group['ms']>0 and group['calls']>=4 and len(group['items'])==4
        if name=='base':
            assert all(x['failed']and 'расширенный язык' in x['out']for x in group['items'])
        else:
            assert {x['receipt']['path']for x in group['items']}==set(data)
            for v in group['items']:
                src=v['receipt']; k=src['path']
                assert src['sha256']==ids[k]and (src['language'],v['out'])==expected[k]
                assert v['exit']==0 and not(v['failed']or v['privateKey'])
    for name,count,failures in [('before',14,5),('after',None,0)]:
        obj=d[name]
        assert hashable(obj['raw'])and obj['fileDigests']==ids
        info=obj['record']
        assert info['prompt']==prompt and info['status']=='completed'and not info['errors']
        assert info['engine']==(ENG if name=='after'else prior.OLD)
        assert info['model']=='gpt-6.1-terra'and info['provider']=='openai'and info['tier']=='default'
        assert info['effort']=='medium'and info['sandbox']=='workspaceWrite'and not info['fallback']
        assert info['cli']==d['after']['record']['cli']and info['elapsed']>0
        usage=info['usage']
        assert usage['inputTokens']+usage['outputTokens']==usage['totalTokens'] and 0<usage['cachedInputTokens']<=usage['inputTokens']
        all_calls=info['calls']
        assert (len(all_calls)==count if count else 4<=len(all_calls)<=14) and sum(c['isError']for c in all_calls)==failures
        assert all(c['server']=='native_js'and c['tool']=='js' and hashable(c['argHash'])and hashable(c['replyHash'])for c in all_calls)
        calls=[x for x in all_calls if x['executeFile']]
        assert len(calls)==4 and {c['file']for c in calls}==set(expected)
        for x in calls:
            k=x['file']
            assert x['lang']==expected[k][0]and 'script_path'in x['keys']and not x['codeBytes']
            if name=='before':
                assert x['isError']
                continue
            assert x['scriptReceipt']==dict(language=data[k][0],sha256=ids[k],bytes=len((data[k][1]+'\n').encode()))
            end=x
            if x['answerState']=='running':
                assert hashable(x['returnedRef'])
                waits=[c for c in all_calls if c['isWait']and c['waitRef']==x['returnedRef']]
                assert waits and all(c['answerState']=='running'for c in waits[:-1])
                end=waits[-1]
            assert end['scriptReceipt']==x['scriptReceipt']and end['exit_code']==0 and end['result']==data[k][2]
            assert k in info['present'] and data[k][2]in info['present']
    assert d['after']['record']['profile']==prior.OLD and hashable(d['after']['record']['schema'])

import statistics,math,itertools,random
cases=['direct','code','native','tables']
def quantile(values,q):return sorted(values)[math.ceil(len(values)*q)-1]
def summary(rows):
    med=statistics.median
    out={}
    for k in cases:
        a=[r['stats'][k] for r in rows]
        durations=[v['ms'] for v in a]
        out[k]=dict(median=round(med(durations),3),p90=quantile(durations,.9),**{x:med(p[x]for p in a) for x in ('calls','argBytes','outBytes')})
    def comp(ia,ib):
        rng=random.Random(142)
        def delta(ids):
            a,b=(med(rows[i]['stats'][x]['ms']for i in ids)for x in (ia,ib))
            return round(100*(a-b)/a,2)
        ids=range(len(rows))
        dist=[delta(rng.choices(ids,k=len(rows)))for _ in range(4000)]
        return dict(base=ia,target=ib,improvement=delta(ids),ci95=[quantile(dist,q) for q in (.025,.975)],p90Change=round(100*(out[ib]['p90']/out[ia]['p90']-1),2))
    return out,[comp(a,b)for a,b in itertools.combinations(cases,2)]

def verify_csv(t,data):
    m=data['mark']
    assert m['inventory']==NEW and m['version']==V and not m['modelInference']
    assert m['operations']==dig(t/'table-native-143.mjs') and m['data']=={"check.csv":"3597ea5081221ee8fb24a4327dc120e13638c5f04a06e7a3beccb9b90ba18f40","v10.csv":"d06bb2ea985754d34f78317432031a1830f1e6ab3cd671183ed85473b595bcee","v11.csv":"32a86253550b90874ce8660dc0170735bc72125777ee524ba015b67c7302a788"}
    assert m['oracle']=={"duplicates":{"K-11071":[79,651],"K-14794":[472,200]},"changes":{"K-11003":[3,54],"K-12754":[344,911],"K-17259":[127,0]},"added":{"K-68204":507},"removed":{"K-16222":180}}
    seq=list(itertools.permutations(cases))
    random.Random(47142).shuffle(seq)
    assert [r['order'] for r in data['rows']]==list(map(list,seq))
    for r in data['rows']:
        assert list(r['stats'])==r['order']
        for k,x in r['stats'].items():
            assert all(x[n]>0 for n in ['argBytes','outBytes','ms'])
            assert x['calls']==(2 if k=='tables'else 1)
            assert all(hashable(x[n])for n in ['requestSha','resultSha'])
    assert summary(data['rows'])==(data['statistics'],data['comparisons'])

def verify_desktop(d,m):
    assert d['inventory']==NEW and d['cli']==m['cli'] and d['desktop']=='Win+Tab' and d['scale']==1.25
    assert d['app']=='9429026a913953932e3446741fba7ff0ea4337c401eda795699ef2996e349474'
    assert d['isolated'] and d['focusKept'] and not d['inference'] and d['acceptedRequests']==22
    assert hashable(d['requestLog']) and hashable(d['stock'])
    a,b=d['validation']
    assert a['engine']=='native-f1995e9c64113954' and b['engine']==ENG
    assert a['read']=='failed' and b['read']=='completed' and b['script']==a['script']==d['inputs']['fault.R']
    assert hashable(a['prompt'])and a['prompt']==b['prompt']
    for x in [a,b]:
        assert x['requests']==2 and x['runs']==1 and x['state']=='failed' and hashable(x['log'])and hashable(x['image'])
    restores=d['afterReopen']
    assert [r['key']for r in restores]==['batch-align-recovered','batch-align-noprior6']
    assert all(r['selected']==d['settled'] and r['height']==d['turns']['prooferr']['height'] and r['count']==11 and
               hashable(r['image']) and hashable(r['source']) for r in restores)
    assert restores[1]['mounted']==1
    control,fixed=d['selection']
    assert d['pinnedBefore']['engine']=='native-40ac7859eb62abfe'
    assert d['pinnedBefore']['script']==b['script']and d['pinnedBefore']['prompt']==b['prompt']
    assert d['pinnedBefore']['read']=='completed'and d['pinnedBefore']['runs']==1
    assert d['pinnedBefore']['active']==d['preselection']==['Подобрать библиотеки для четырёх проверок']
    assert d['pinnedBefore']['reopened']==d['settled']==['Проверить недопустимую нагрузку QF5']
    assert hashable(d['pinnedBefore']['image']) and d['pinnedBefore']['image']!=b['image']
    assert hashable(d['settledImage']) and hashable(d['priorSelectionImage'])
    assert control['mode']=='control' and fixed['mode']=='fixed'
    assert control['engine']==d['pinnedBefore']['engine'] and fixed['engine']==ENG
    assert control['html']!=fixed['html'] and fixed['html']==d['widget']
    for key in ['chrome','runner']:
        assert control[key]==fixed[key] and hashable(control[key])
    assert control['browser']==fixed['browser']
    for variant in (control,fixed):
        assert not variant['errors'] and not variant['traffic']
        assert [(r['width'],r['scale']) for r in variant['layouts']]==[(360,1),(495,2),(587,1.25),(736,1),(736,1.25),(736,1.5),(1010,1),(1366,1.25)]
        for layout in variant['layouts']:
            steps=layout['steps']
            assert [s['name']for s in steps]==['latest','passive','explicit','redelivery','manual']
            assert [s['count']for s in steps]==[2,3,4,4,4]
            assert [s['index']for s in steps]==[1,1,3 if variant is fixed else 1,0,3]
            assert all(s['jitter']==0 and s['overflow']==0 and hashable(s['body'])for s in steps)
            assert steps[0]['body']==steps[1]['body'] and steps[2]['body']==steps[4 if variant is fixed else 1]['body']
            assert len(set(s['body'] for s in steps))==3
    c=d['controls']
    tests=d['turns']
    assert len(c)==23 and len(tests)==11 and tests['prooferr']['image']==b['image']!=a['image']
    for val in list(c.values())+list(tests.values()):
        assert hashable(val['source'])and hashable(val['image'])and len(val['size'])==2 and min(val['size'])>550
    for k,v in c.items():
        assert v['peak']<=6 and 0<=v['mounted']<=v['peak'] and len(v['visible'])<=1 and not v['compareMissing']
        if k.startswith(('unnamed-','named-')):
            assert not v['visible']
            continue
        assert v['tabs']>0 and v['height']>0 and len(v['visible'])==1 and not v['overflow'],k
    h=c['history-view-base']
    assert h['tabs']==35 and h['initial']==0 and h['peak']==1 and h['lastCall']
    assert c['history-repeat-second']['tabs']==35 and c['history-closetab-last']['ready']
    assert c['history-repeat-third']['tabs']==c['history-closetab-last']['tabs']==34
    h0=c['timeout-view-base']['height']
    assert c['timeout-unfold-payload']['height']>h0*2 and c['timeout-fold-payload']['height']==h0
    assert c['timeout-unfold-payload']['ready'] and c['timeout-fold-payload']['ready']
    assert c['timeout-expand-details']['height']>h0 and c['timeout-repeat-end']['height']==c['timeout-expand-details']['height']
    assert all(x['waiting']and x['more'] for k,x in c.items() if k.startswith('timeout-'))
    for key in ['batch-align-capture','batch-tab3-actual','recovery-view-base']:
        assert c[key]['qf5'] and c[key]['stderr']and c[key]['status'],key
    assert c['batch-tab8-actual']['edited'] and c['batch-tab2-actual']['codeMode'] and c['batch-tab1-actual']['languageError']
    for k,x in tests.items():
        assert x['attached']==1 and x['submitted'] and x['finished']>0 and not x['unknown'],k
        if k=='err':continue # bare failure has no separate guaranteed host view
        assert 1<=x['groups']<=5 and x['tabs']>x['groups'] and len(x['active'])==1 and x['height']>0 and not x['overflow'],k
        assert x['panels'] and all(hashable(p['body']) and not p['overflow'] for p in x['panels'])
    for k,lang,answer in [('rust','rust','left=1460'),('rstat','r','peak=39'),('cable','c','total=768'),('sums','csharp','78'),('edit','r','50')]:
        x=tests[k]
        code,result=x['panels']
        assert code['title'].startswith('Код · '+lang+'v') and code['colors']>=2 and code['tokens']>0,k
        assert x['result']==answer and result['title']=='Вывод · text' and not x['reportsError']
    assert tests['mix']['result']in ('total=768','peak=39') and len(tests['mix']['branches'])==2
    assert tests['edit']['revision'] and tests['invalid']['reportsError'] and not tests['blank']['reportsError']
    assert tests['blank']['panels'][1]['title']=='Вывод · text'
    err=tests['prooferr']
    assert err['reportsError']and err['exitFailed']and err['namedError']and err['stderr']
    assert err['active']==['Проверить недопустимую нагрузку QF5']
    sel=tests['choose']
    assert sel['version']==V and sel['receivers']==['node','bun','python','powershell']
    assert len(set(sel['names']))==4 and sel['panels'][0]['title']=='Вывод · json'

def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Нужен обычный Python без -O')
    root=root.resolve()
    e=root/'evidence'
    t=root/'tests'
    p=root/'plugins/native-code-mode'
    if root!=ROOT:
        assert dig(t/'check_146.py')==dig(ROOT/'tests/check_146.py')
        assert dig(e/'release-146.json')==dig(ROOT/'evidence/release-146.json')
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-145.json')==OLD
    assert prior.engine(root)==ENG and load(p/'plugin.json')['version']==load(p/'.codex-plugin/plugin.json')['version']==V
    cat=load(root/'inventory.json')
    assert len(cat)==188 and all(dig(root/n)==v for n,v in cat.items())
    eng=p/'native-releases'/ENG
    data={f.relative_to(eng).as_posix():dig(f)for f in eng.rglob('*')if f.is_file() and '__pycache__'not in f.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    assert load(e/'release-146.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    def get(label):
        obj=load(e/(label+'.json'))
        assert obj['inventory']==NEW,label
        return obj
    test=get('regression-146')
    assert test['engine']==ENG and len(test['suites'])==41
    for name,s in test['suites'].items():
        c=s['result']
        assert dig(t/s['file'])==s['sha'] and c['pass']==c['tests']==len(s['names']) and not sum(c[x] for x in ['fail','cancelled','skipped','todo']),name
    assert sum(s['result']['pass']for s in test['suites'].values())==878
    route=test['transaction']
    assert [x['action']for x in route]==['start','upgrade','idempotence','rollback','candidate']
    for row,d in zip(route,[OLD,NEW,NEW,OLD,NEW]):
        assert row['sourceHash']==d and row['registered']==1 and row['verified']==(187 if d==OLD else 188)
        assert (row['engine'],row['version'])==((prior.OLD,'1.0.45') if d==OLD else (ENG,V))
    assert test['priorDesktop']==dig(e/'desktop-145.json')
    oldcat=load(e/'inventory-145.json')
    assert len(test['view'])==3
    for name,h in test['view'].items():
        assert data[name]==h and oldcat.get('plugins/native-code-mode/native-releases/'+prior.OLD+'/'+name)!=h
    widget=load(e/'widget-build-146.json')
    assert widget['emitted']=='native-widget-client-'+widget['source']+'.js'
    assert test['view'][widget['emitted']]==widget['sha256'] and 0<widget['emittedBytes']<widget['sourceBytes']
    assert (eng/widget['emitted']).stat().st_size==widget['emittedBytes']
    verify_revision(t,get('revision-146'))
    m=get('marketplace-stable146')
    assert m['version']==V and m['accepted'] and m['unchanged'] and not m['inference']
    assert m['files']==m['checkedAgain']==187 and m['sessions']==2 and m['calls']==26
    routes=get('routes-stable146')
    assert routes['cli']==m['cli'] and routes['verified'] and not routes['inference'] and routes['calls']==36 and len(routes['prompts'])==13
    commands=get('commands-stable146')
    injection=get('injection-stable146')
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
    g=get('guests-146')
    edits=get('edits-146')
    base=get('languages-146')['executed']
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
    methods=get('methods-146')
    import selected_methods143 as lib
    assert methods['test']==dig(t/'selected_methods143.py') and methods['cli']==m['cli']
    assert [r['id']for r in methods['rows']]==[a[0] for a in lib.samples] and len(lib.samples)==10
    for row in methods['rows']:lib.check(row)
    assert not methods['inference'] and all(v['succeeded']for v in methods['rounds'].values())
    other=get('languages-146')
    assert other['host']==m['cli'] and other['source']==dig(t/'additional_142.py') and other['examples']==dig(t/'examples-142.json')
    assert other['modelInference'] is False and other['version']==V
    for k,x in base.items():
        assert x['route']==('query' if k=='sql' else k) and x['exit']==0 and x['program'] and x['calls']>0
    tests=get('packages-146')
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
    verify_routing(t,get('routing-146'))
    verify_file_choice(t,get('file-choice-146'))
    verify_files(t,get('file-projects-146'))
    verify_live(get('files-agent-146'))
    verify_csv(t,get('csv-146'))
    measures_146.verify(root)
    import followup_146
    followup_146.verify(root)
    verify_desktop(get('desktop-146'),m)
    assert get('desktop-146')['widget']==widget['html']
    assert get('desktop-146')['selection'][1]['runner']==dig(t/'selection-146.mjs')
    return True
if __name__=='__main__':
    verify()
    print('Native 1.0.46. Проверены файлы, среда проекта, управление доступом, исполнители, изменения, интерфейс и измерения.')
