"""Check original evidence and observed results, with no network, environment or model dependencies."""
from pathlib import Path
import hashlib,json,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot147 as prior
import measures_148,files_148
V='1.0.48'
ENG='native-23400fc737328841'
NEW='ccb3a386d5577743ee05963b3b3adf009c65aa073c6f5847d99fb6b4d05e9da4'
OLD='47737d09c439f6e6bcd63a797f104b84e24a97b7b1cf2f1e18c7271e2740af68'


TRACKED=frozenset("""
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md
README.md docs/architecture-148.md docs/verification-148.md docs/release-1.0.48.md
tests/source-intent-148.mjs tests/file-project-148.mjs tests/files_148.py tests/bench_file_148.py
tests/measures_148.py tests/alias_148.py tests/negative_148.py tests/check_148.py
tests/snapshot147.py tests/check_release.py tools/package_release.py
""".split())
RECEIPTS=frozenset("""
inventory-147.json choice-148.json regression-148.json files-148.json paired-148.json languages-148.json
packages-148.json market-148.json desktop-148.json profiles-148.json terra-148.json reopen-148.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def hash_ok(v):return isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) is not None

def choices(data,t):
    assert data['inventory']==NEW and data['earlier']==OLD and not data['inference']
    assert data['test']==dig(t/'source-intent-148.mjs') and hash_ok(data['node']) and hash_ok(data['record'])
    rows=data['rows']
    assert len(rows)==len({r['query'] for r in rows})==332
    def success(x,need):
        a=x['actual']
        return a==x['batch'] and (a in ('read','ask','other','patch') if need=='noRun' else a==need)
    for r in rows:
        assert r['pass'] is True and success(r,r['want'])
        assert r['before']['pass'] is success(r['before'],r['want'])
    assert sum(r['before']['pass']for r in rows)==174 and sum(r['before']['pass'] for r in rows[:15])==4
    assert [r['want']for r in rows[:18]]==measures_148.EXPECTED+['path']*4+['matlab','octave','read','ask','read']
    refs=data['reference']
    assert [r['query']for r in rows[:18]]==refs['queries']==files_148.prompts()
    assert refs['inventory']==OLD and refs['engine']==prior.OLD and refs['scope']=='help-only'and not refs['inference']
    assert refs['current']=='1.0.42' and refs['installed']=='1.0.47'
    for key,n in [('priorReplies',10),('newReplies',11)]:
        ans=refs[key]
        assert len(ans)==18 and sum('calc.update' in r.get('operations',{}) for r in ans)==n
        for i in range(9,13):assert files_148.instruction(i,ans[i])=='path'
    return [r['query']for r in rows]

def files(data,cli):
    assert data['inventory']==NEW and data['version']==V and data['cli']==cli
    assert not data['inference'] and data['unchanged'] and hash_ok(data['caller'])
    files_148.check_record(data)

def timing(data,t,cli,queries):
    assert data['inventory']==NEW and data['control']==OLD and data['cli']==cli and not data['model']
    assert data['versions']==['1.0.47','1.0.48']
    assert data['driver']==dig(t/'bench_file_148.py') and data['calculator']==dig(t/'measures_148.py')
    z=measures_148.summarize(data['rows'],queries)
    assert z==data['statistics']
    assert not z['control']['threshold'] and z['batch']['threshold'] and 'threshold'not in z['intent']
    assert z['intent']['A']['successful']==0 and z['intent']['B']['successful']==40

def terra(data,cli):
    assert data['inventory']==NEW and data['real'] and data['profile']=='candidate override'
    groups=data['groups']
    assert set(groups)=={'field','engine','mixed'} and data['direct']==14 and data['confirmed']==15
    gold={'field':{'r':'peak=39','lua':'gap=6','rust':'left=1460','julia':'lines=59/36'},
          'engine':{'c':'4097,63,2200,400','cpp':'10 16 32 63','csharp':'3704','wasm':'5','sql':'2505'},
          'mixed':{'node':'A-B-C','bun':'120','python':'25','powershell':'238','matlab':'7 3','octave':'2 4 1'}}
    sessions=set()
    for k,r in {**groups,'old':data['prior']}.items():
        g='field' if k=='old' else k
        assert r['version']==(prior.OLD if k=='old' else ENG) and r['group']==g and r['client']==cli
        assert r['model']=='gpt-6.1-terra' and r['provider']=='openai' and r['tier']=='default' and r['effort']=='medium'
        assert r['isolation']=='workspaceWrite' and not r['fallback'] and not r['shell']
        assert r['calls']=={'field':9,'engine':12,'mixed':15}[g] and r['seconds']>0
        assert r['mcpErrors']==(2 if g=='mixed' else 0) and r['searches']==int(g=='engine')
        for field in ('check','session','prompt'):assert hash_ok(r[field])
        assert r['session'] not in sessions
        sessions.add(r['session'])
        usage=r['tokens']
        assert usage['totalTokens']==usage['inputTokens']+usage['outputTokens'] and 0<=usage['cachedInputTokens']<=usage['inputTokens']
        assert len(r['answers'])==len(gold[g]) and {a['language']:a['output']for a in r['answers']}==gold[g]
        for a in r['answers']:
            lang=a['language']
            assert a['expected']==a['output'] and a['resultCode']==0
            assert a['fileSuccess'] is (lang!='powershell') and a['fileExit']==int(lang=='powershell')
            for field in ('invoked','resolved','unchanged'):assert hash_ok(a[field])
            if lang not in files_148.CORE:assert a['unchanged']==a['receiptHash']
    for k in ('prompt','check'):assert data['prior'][k]==groups['field'][k]
    def inputs(r):return {x['name']:x['unchanged']for x in r['answers']}
    assert inputs(data['prior'])==inputs(groups['field'])

def profiles(data,cli,extra):
    assert data['inventory']==NEW and data['cli']==cli and not data['inference'] and data['fixture']==extra['inputs']
    modes=['danger-full-access','read-only','workspace-write']
    cells=['alias','inline','plain','psfile','psinline']
    rows=data['records']
    assert len(rows)==len({r['record']for r in rows})==16
    assert {(r['profile'],r['case'])for r in rows}=={(p,k)for p in modes for k in cells}|{('read-only','original')}
    for r in rows:
        p,k,o=r['profile'],r['case'],r['observed']
        assert hash_ok(r['record']) and r['ms']>0 and r['calls']>=1 and not o['timeout']
        deny=k=='psfile'and p!='danger-full-access'
        assert o['err'] is deny and o['exit']==int(deny) and o['registry'] is deny
        assert o['state']==('failed'if deny else 'completed')
        if deny:
            assert not o.get('out') and o['note']
            continue
        assert o['out']=={'psfile':'238','psinline':'239','original':'total = 588 W'}.get(k,'checked=238')
        if not k.startswith('ps'):
            assert o['lang']=='matlab' and bool(o.get('alias'))==(k in ('alias','original'))
            assert bool(o.get('temp'))==(p!='danger-full-access')
        if k=='original':assert r['source']==extra['original']

def runtimes(data,t,cli):
    assert data['inventory']==NEW and data['host']==cli and data['source']==dig(t/'additional_142.py')
    assert data['examples']==dig(t/'examples-142.json')and data['modelInference']is False and data['version']==V
    cases=load(t/'examples-142.json')
    assert set(data['executed'])==set(cases)==set('c cpp csharp rust lua julia octave matlab r wasm sql'.split())
    for k,x in data['executed'].items():
        assert x['route']==('query' if k=='sql' else k) and x['exit']==0 and x['program'] and x['calls']>=2
        assert x['language']==k and x['output']==cases[k]['expected']


def desktop(data,html,cli):
    assert data['inventory']==NEW and data['html']==html
    def check_image(r):
        assert r['size']==[1600,830] and all(re.fullmatch('[0-9a-f]{64}',r[q])for q in ('json','png'))
    assert data['before']==load(ROOT/'evidence/desktop-147.json')['after']
    for v,inv,eng,peak in [('before',OLD,prior.OLD,2),('after',NEW,ENG,2)]:
        b=data[v]
        assert b['inventory']==inv and b['engine']==eng and b['cli']==cli
        assert b['app']=='9429026a913953932e3446741fba7ff0ea4337c401eda795699ef2996e349474'
        assert b['fixture']=='local-only' and not b['modelInference']
        check_image(b['aligned'])
        probes=b['probes']
        assert set(probes)=={'cjs','mixed','error'}
        for k,nt,title in [('cjs',2,'Рассчитать количество клемм по имени файла'),('mixed',5,'Проверить длину линии'),('error',7,'Проверить допустимую нагрузку')]:
            p=probes[k]
            check_image(p)
            assert p['title']==title and p['tabs']==nt and p['visible']==1 and p['overflow']==0
            assert p['peak']==peak and p['changes']==0
        assert probes['cjs']['result']=={'cabinets':17,'terminals':221}and probes['mixed']['result']==168
        err=probes['error']
        assert err['source']=='681e5efdd6daeb726b5828849806f25570181b6eb979a65facdbcac8c515457d'
        assert err['raw']=='f4d977d3f51e3bbc21e5a51979f6d190302ace03ac37bcbcc1da4a93cb9de36a' and err['rawBytes']==694
        assert err['lines']==3
        assert err['raw']==err['shown'] and err['shownBytes']==err['rawBytes']and err['report']
        assert err['stderr']=='Ошибка · stderr · text' and err['reason']=='Код завершения: 1. Error: Превышен предел 24 А'
    cases=data['cases']
    assert len(cases)==49 and cases['batch-align-error']['png']==data['after']['aligned']['png']
    for k,r in cases.items():
        check_image(r)
        assert r['visible']==int(not k.startswith('problem-'))
    assert [cases['batch-align-'+k]['height'] for k in ('error','trace','again')]==[310,552,310]
    assert {k for k,v in cases.items() if v['action']}=={'batch-unfold-stack','batch-fold-trace','batch-tab1-cjs','batch-tab4-ext','batch-tab7-code','batch-tab8-hint','batch-tab9-latest','batch-tab9-result','batch-tab10-parent','batch-tab11-return','batch-tab11-waited'}
    assert cases['history-view-prior']['peak']==1 and cases['history-repeat-again']['loaded']==9
    assert cases['batch-align-cjs']['contains']==cases['batch-align-reopened']['contains']==['"terminals": 221']
    assert cases['batch-align-ext']['contains']==['.csv']
    assert cases['recovery-view-retry']['contains']==['Нет позиции QF5','Ошибка · stderr']
    assert cases['timeout-view-wait']['contains']==['Дождаться списка обозначений','Дочитать последние обозначения']
    assert cases['table-view-grid']['contains']==['1–12 из 16','QF3']
    assert cases['title-view-titles']['contains']==['Найти аналоги в ведомости']
    assert cases['empty-view-silent']['contains']==['Запомнить номер шкафа']
    assert cases['history-repeat-again']['contains']==['Прочитать позицию № 7','Прочитать позицию № 11']
    extra=data['additional']
    assert extra['executionCount']==1 and extra['background'] and extra['reusedJob']
    assert extra['result']=='failed' and extra['timedOutSec']==102 and extra['totalMs']>=102000
    assert extra['visible']==1 and extra['moreThanOneInCache']==9 and extra['singleError']=='report'
    assert extra['profile']=='read-only' and all(hash_ok(extra[k])for k in ('original','inputs','continuation'))
    for k,v in extra['sameSelection'].items():
        check_image(v)
        assert v['picked']!=v['newest'] and v['tabs']=={'source':10,'complete':12}[k]
    assert cases['batch-align-matlab']['contains']==['Код · matlab','Продолжается в фоне']
    assert cases['batch-align-final']['contains']==['Код · matlab','Ошибка · stderr','Дождаться расчёта мощности','Код завершения: 1.']

def reopen(data,cli,first):
    assert data['version']==V and data['inventory']==NEW and data['newWindow'] and not data['changedProfile']
    assert data['cli']==cli and data['app']==first['after']['app'] and data['local'] and not data['model']
    assert data['permission']=='read-only' and data['sourceAlias'] and data['sameJob'] and data['submitted']==1 and data['waits']==3
    assert data['status']==['running']*3+['completed'] and data['code']==0 and data['output']=='total = 588 W'
    assert len(data['elapsed'])==4 and all(a<b for a,b in zip([0]+data['elapsed'],data['elapsed']))
    for k in ('inputs','original'):assert data[k]==first['additional'][k]
    imgs=data['images']
    assert len(imgs)==7 and len({x['observation']for x in imgs.values()})==7
    for k,r in imgs.items():
        assert hash_ok(r['observation'])
        if k=='probe-641-retained':
            assert r['image'] is None and r['size'] is None
        else:assert hash_ok(r['image']) and r['size']==[1600,833]
    for label in ('confirmed','retained'):
        v=imgs['probe-641-'+label]
        assert v['height']==320 and v['colors']==5 and v['marked']==13 and v['tabs']==6 and v['out']==data['output']

def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Нужен обычный Python без -O')
    root=root.resolve()
    e=root/'evidence'
    t=root/'tests'
    p=root/'plugins/native-code-mode'
    if root!=ROOT:
        assert dig(t/'check_148.py')==dig(ROOT/'tests/check_148.py')
        assert dig(e/'release-148.json')==dig(ROOT/'evidence/release-148.json')
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-147.json')==OLD
    assert prior.engine(root)==ENG and load(p/'plugin.json')['version']==load(p/'.codex-plugin/plugin.json')['version']==V
    cat=load(root/'inventory.json')
    assert len(cat)==188 and all(dig(root/n)==v for n,v in cat.items())
    eng=p/'native-releases'/ENG
    data={f.relative_to(eng).as_posix():dig(f)for f in eng.rglob('*')if f.is_file() and '__pycache__'not in f.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    assert load(e/'release-148.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    def get(label):
        obj=load(e/(label+'.json'))
        assert obj['inventory']==NEW,label
        return obj
    test=get('regression-148')
    assert test['engine']==ENG and len(test['suites'])==45
    for name,s in test['suites'].items():
        c=s['result']
        assert dig(t/s['file'])==s['sha'] and c['pass']==c['tests']==len(s['names']) and not sum(c[x] for x in ['fail','cancelled','skipped','todo']),name
    assert sum(s['result']['pass']for s in test['suites'].values())==1271
    route=test['transaction']
    assert [x['action']for x in route]==['start','upgrade','idempotence','rollback','candidate']
    for row,d in zip(route,[OLD,NEW,NEW,OLD,NEW]):
        assert row['sourceHash']==d and row['registered']==1 and row['verified']==188
        assert (row['engine'],row['version'])==((prior.OLD,'1.0.47') if d==OLD else (ENG,V))
    assert test['priorDesktop']==dig(e/'desktop-147.json')
    oldcat=load(e/'inventory-147.json')
    assert len(test['view'])==3
    for name,h in test['view'].items():
        assert data[name]==h and oldcat.get('plugins/native-code-mode/native-releases/'+prior.OLD+'/'+name)==h
    widget=load(e/'widget-build-147.json')
    assert widget['emitted']=='native-widget-client-'+widget['source']+'.js'
    assert test['view'][widget['emitted']]==widget['sha256'] and 0<widget['emittedBytes']<widget['sourceBytes']
    assert (eng/widget['emitted']).stat().st_size==widget['emittedBytes']

    mk=get('market-148')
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

    tests=get('packages-148')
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
    runtimes(get('languages-148'),t,client)
    qs=choices(get('choice-148'),t)
    files(get('files-148'),client)
    timing(get('paired-148'),t,client,qs)
    terra(get('terra-148'),client)
    first=get('desktop-148')
    desktop(first,test['view']['native-raw-view.html'],client)
    profiles(get('profiles-148'),client,first['additional'])
    reopen(get('reopen-148'),client,first)
    return True

if __name__=='__main__':
    verify()
    print('Native 1.0.48. Проверены 15 файлов, выбор среды, 120 пар, Terra, ограничения профилей и обе серии Codex App.')
