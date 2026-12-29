"""Check original evidence and observed results, with no network, environment or model dependencies."""
from pathlib import Path
import hashlib,json,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot146 as prior
import measures_147
V='1.0.47'
ENG='native-482bf41345cd8dfb'
NEW='47737d09c439f6e6bcd63a797f104b84e24a97b7b1cf2f1e18c7271e2740af68'
OLD='f0e6e99e6a85eda4371847b04f1b4b0686420634561f449b5c5bb9a01647d000'

TRACKED=frozenset("""
README.md docs/architecture-147.md docs/verification-147.md docs/release-1.0.47.md
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md
tools/build-widget.mjs tests/node-format-147.mjs tests/node-diagnostics-147.mjs tests/contract.mjs tests/harness138.py tests/real_routes138.py tests/stamp_140.py tests/snapshot146.py
tests/node_interop_147.py tests/bench_node_147.py tests/measures_147.py tests/negative_147.py
tests/check_release.py tests/check_147.py tools/package_release.py
""".split())
RECEIPTS=frozenset("""
inventory-146.json node-pairs-147.json regression-147.json interop-147.json languages-147.json packages-147.json
market-147.json desktop-147.json widget-build-147.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())


def sha_text(s):return hashlib.sha256(s.encode()).hexdigest()
def interoperability(data,t,client):
    assert data['inventory']==NEW
    seen={}
    stable=['strict','esm','top-await','explicit','text','ecma-file','common-file']
    special=['project','argv','builtin','no-retry','parse-error','detached-cjs','read']
    originals=['original-1','original-2']
    signatures=['789c17559b2248d41ac47c0afd606c315c98eb05ccd758c78434729a64ee8eb7','d861c5209021c23fbe024060b8b03c10762da1ec9d1c131c3862ea64462ca344']
    for side,name,inv,extra,bad in [
        ('before','1.0.46',OLD,[],originals),('after',V,NEW,special,['no-retry','parse-error'])]:
        block=data[side]
        assert block['token']==inv and block['version']==name and block['cli']==client
        assert block['unchanged'] and block['modelUsed']is False
        assert block['driver']==dig(t/'node_interop_147.py') and block['client']==dig(t/'local_host.py')
        rows=block['records']
        assert [r['id']for r in rows]==originals+extra+stable
        assert [r['source']for r in rows[:2]]==signatures
        for row in rows:
            k=row['id']
            assert row['error']==(k in bad) and row['exit']==int(k in bad) and row['elapsed']>0
            assert row['calls']==(2 if k=='detached-cjs' else 1)
            assert all(re.fullmatch(r'[a-f0-9]{64}',row[s])for s in ('raw','out','source'))
            if k not in bad:assert row['out']!=sha_text('')
            if k in stable and k in seen:assert seen[k]['source']==row['source']and seen[k]['out']==row['out']
            seen[k]=row
    expected={'project':'119','argv':'["--version","ЩА 7","+"]','builtin':'КНС\\7','detached-cjs':'.mjs','read':'.mjs',
              'strict':'true undefined','esm':'function','top-await':'function','explicit':'.js',
              'text':"const fs=require(1) undefined",'ecma-file':'ESM-file undefined','common-file':'CJS-file function'}
    for k,txt in expected.items():assert seen[k]['out']==sha_text(txt),k

def timing(data,t,client):
    assert data['inventory']==NEW and data['control']==OLD and data['cli']==client
    assert data['model']is False and data['versions']==['1.0.46',V]and data['segments']==[36,36,36,12]
    assert data['driver']==dig(t/'bench_node_147.py') and data['calculator']==dig(t/'measures_147.py')
    assert data['statistics']==measures_147.summarize(data['rows'])
    for n,row in enumerate(data['rows']):
        i,s=divmod(n,3)
        name=measures_147.CASES[(i+s)%3]
        assert (row['index'],row['case'])==(i,name)
        tail="console.log(String(Number(path.parse('dir/"+str(17+i)+".txt').name)*13))"
        esm="const path=await import('node:path'); "+tail
        case='const path=require(\'node:path\'); '+tail
        warm="{ const path=await import('node:path'); "+tail.replace('console.log','nodeRepl.write')+" }"
        for k in ('A','B'):
            expected=[warm]if name=='warm'else [esm]if name=='esm'else [case,esm]if k=='A'else [case]
            assert row[k]['sources']==list(map(sha_text,expected))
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
    for v,inv,eng,peak in [('before','f733fcc8c2cc544b444059bf958060db7ae64c747017d55d7f81f4bb89bd0c6e','native-e287bcab0b7b3cac',1),('after',NEW,ENG,2)]:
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
        if v=='before':
            assert err['raw']!=err['shown'] and err['shownBytes']==736 and not err['report']
            assert err['stderr']=='Ошибка · stderr · javascript' and err['reason']=='Код завершения: 1.'
        else:
            assert err['raw']==err['shown'] and err['shownBytes']==err['rawBytes']and err['report']
            assert err['stderr']=='Ошибка · stderr · text' and err['reason']=='Код завершения: 1. Error: Превышен предел 24 А'
    cases=data['cases']
    assert len(cases)==24 and cases['batch-align-error']['png']==data['after']['aligned']['png']
    for k,r in cases.items():
        check_image(r)
        assert r['visible']==int(k!='problem-view-failed')
    assert [cases['batch-align-'+k]['height'] for k in ('error','trace','again')]==[310,552,310]
    assert {k for k,v in cases.items() if v['action']}=={'batch-unfold-stack','batch-fold-trace','batch-tab1-cjs','batch-tab4-ext'}
    assert cases['history-view-prior']['peak']==1 and cases['history-repeat-again']['loaded']==9
    assert cases['batch-align-cjs']['contains']==cases['batch-align-reopened']['contains']==['"terminals": 221']
    assert cases['batch-align-ext']['contains']==['.csv']
    assert cases['recovery-view-retry']['contains']==['Нет позиции QF5','Ошибка · stderr']
    assert cases['timeout-view-wait']['contains']==['Дождаться списка обозначений','Дочитать последние обозначения']
    assert cases['table-view-grid']['contains']==['1–12 из 16','QF3']
    assert cases['title-view-titles']['contains']==['Найти аналоги в ведомости']
    assert cases['empty-view-silent']['contains']==['Запомнить номер шкафа']
    assert cases['history-repeat-again']['contains']==['Прочитать позицию № 7','Прочитать позицию № 11']


def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Нужен обычный Python без -O')
    root=root.resolve()
    e=root/'evidence'
    t=root/'tests'
    p=root/'plugins/native-code-mode'
    if root!=ROOT:
        assert dig(t/'check_147.py')==dig(ROOT/'tests/check_147.py')
        assert dig(e/'release-147.json')==dig(ROOT/'evidence/release-147.json')
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-146.json')==OLD
    assert prior.engine(root)==ENG and load(p/'plugin.json')['version']==load(p/'.codex-plugin/plugin.json')['version']==V
    cat=load(root/'inventory.json')
    assert len(cat)==188 and all(dig(root/n)==v for n,v in cat.items())
    eng=p/'native-releases'/ENG
    data={f.relative_to(eng).as_posix():dig(f)for f in eng.rglob('*')if f.is_file() and '__pycache__'not in f.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    assert load(e/'release-147.json')==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    def get(label):
        obj=load(e/(label+'.json'))
        assert obj['inventory']==NEW,label
        return obj
    test=get('regression-147')
    assert test['engine']==ENG and len(test['suites'])==43
    for name,s in test['suites'].items():
        c=s['result']
        assert dig(t/s['file'])==s['sha'] and c['pass']==c['tests']==len(s['names']) and not sum(c[x] for x in ['fail','cancelled','skipped','todo']),name
    assert sum(s['result']['pass']for s in test['suites'].values())==926
    route=test['transaction']
    assert [x['action']for x in route]==['start','upgrade','idempotence','rollback','candidate']
    for row,d in zip(route,[OLD,NEW,NEW,OLD,NEW]):
        assert row['sourceHash']==d and row['registered']==1 and row['verified']==188
        assert (row['engine'],row['version'])==((prior.OLD,'1.0.46') if d==OLD else (ENG,V))
    assert test['priorDesktop']==dig(e/'desktop-146.json')
    oldcat=load(e/'inventory-146.json')
    assert len(test['view'])==3
    for name,h in test['view'].items():
        assert data[name]==h and oldcat.get('plugins/native-code-mode/native-releases/'+prior.OLD+'/'+name)!=h
    widget=load(e/'widget-build-147.json')
    assert widget['emitted']=='native-widget-client-'+widget['source']+'.js'
    assert test['view'][widget['emitted']]==widget['sha256'] and 0<widget['emittedBytes']<widget['sourceBytes']
    assert (eng/widget['emitted']).stat().st_size==widget['emittedBytes']

    mk=get('market-147')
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

    tests=get('packages-147')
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
    interoperability(get('interop-147'),t,m['cli'])
    runtimes(get('languages-147'),t,m['cli'])
    timing(get('node-pairs-147'),t,m['cli'])
    desktop(get('desktop-147'),test['view']['native-raw-view.html'],m['cli'])
    return True
if __name__=='__main__':
    verify()
    print('Native 1.0.47. Проверены исполнители, карточки, сохранение диагностики, история, смена версий и результаты 120 пар измерений.')
