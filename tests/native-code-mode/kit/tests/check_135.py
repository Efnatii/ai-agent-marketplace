"""Validate a sealed kit, including all preceding files and proof from the selected build."""
from pathlib import Path
from collections import Counter
import json,hashlib,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot134 as prior
V='1.0.35'
ENG='native-3f971d8e03e79ddf'
NEW='4628673e614d7b84d8c91e484ed3afe57ad64bf34a23e63b7082a60488d79b94'
OLD='cade1b9960d74ed2b8b7989119717ffcf20816533ef4ec41b37092a3497b4084'
TRACKED=frozenset("""
README.md docs/release-1.0.35.md tools/package_release.py
tests/check_release.py tests/check_135.py tests/snapshot134.py tests/harness135.py
tests/real_routes135.py tests/stamp_135.py tests/history-fixture-135.mjs tests/history-ui-135.mjs
tests/history-actions-135.mjs tests/history-bench-135.mjs tests/history-io-135.mjs tests/history-replay-135.mjs
""".split())
RECEIPTS=frozenset("""
inventory-134.json widget-build-118.json regression-135.json visual-135.json history-135.json
history-bench-135.json history-io-135.json terra-selection-134.json
commands-local135.json injection-local135.json marketplace-local135.json routes-local135.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    root=root.resolve()
    e=root/'evidence';t=root/'tests';plugin=root/'plugins/native-code-mode'
    def proof(name):return load(e/(name+'.json'))
    if root!=ROOT:
        for f in ['tests/check_135.py','evidence/release-135.json','evidence/manifest-134.txt']:
            assert dig(root/f)==dig(ROOT/f)
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-134.json')==OLD
    assert load(plugin/'plugin.json')['version']==V==load(plugin/'.codex-plugin/plugin.json')['version']
    catalog=load(root/'inventory.json')
    assert len(catalog)==179 and prior.engine(root)==ENG
    assert all(dig(root/n)==v for n,v in catalog.items())
    engine=plugin/'native-releases'/ENG
    data={p.relative_to(engine).as_posix():dig(p) for p in engine.rglob('*')if p.is_file()and '__pycache__' not in p.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    receipt=proof('release-135')
    assert receipt==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    for name in ('commands','injection','marketplace','routes'):
        r=proof(name+'-local135')
        assert r['inventory']==NEW
        if name=='commands':
            assert len(r['commands'])==22 and r['unchanged'] and not r['modelRequests']
        elif name=='injection':
            assert not r['failures'] and r['unchanged'] and len(r['rows'])==23 and not r['model_requests']
        elif name=='marketplace':
            assert r['files']==r['checkedAgain']==178 and r['unchanged'] and r['accepted'] and r['sessions']==2
            assert len(r['steps'])==5 and all(x['ok']for x in r['steps'])and r['calls']>=20
        else:
            assert r['test']==dig(t/'real_routes135.py') and r['verified'] and r['ranks']==[1]*13 and r['actions']['ref']==['42','63','42']
    m=proof('regression-135')
    assert m['inventory']==NEW and m['passed'] and len(m['suite'])==31
    for name,d in m['suite'].items():
        stats=d['summary']
        assert d['ok']and stats['tests']==stats['pass']==len(d['cases'])and not any(stats[k]for k in ('fail','skipped','todo','cancelled'))
        assert d['file']==dig(t/(name+'.mjs'))
    assert sum(d['summary']['tests']for d in m['suite'].values())==616
    assert m['transaction']==[['start',OLD],['upgrade',NEW],['idempotence',NEW],['rollback',OLD],['candidate',NEW]]
    assert m['stamp']==dict(files=178,upgrade=True,idempotent=True,reverse=True,invalid=3,inconsistentRejected=True,originalUntouched=True)
    assert m['verifiedFiles']==[179]*5 and m['registration']==[1]*5
    assert len(m['suite']['history-actions-135']['cases'])==9
    assert r['inference'] is False and r['calls']==36 and len(r['boundary'])==10 and len(r['workbench'])==6
    widget=proof('widget-build-118')
    assert dig(engine/widget['emitted'])==widget['sha256']
    h=proof('history-135')
    assert h['inventory']==NEW and h['previous']==OLD and h['test']==dig(t/'history-replay-135.mjs')
    a,b=h['before'],h['after']
    assert a['defects']==['no per-cell link'] and a['cases']['table']['readable']==0 and not a['verified']
    assert b['verified'] and b['defects']==[] and b['engine']==dig(engine/'native-code-mode-history.mjs')
    assert b['cases']['table']['savedRows']==16 and b['cases']['table']['lastRow']=={'Позиция':'QF16','Поле':'Секция № 4','Количество':16}
    assert len(a['cases'])==9 and {k:v['log'] for k,v in a['cases'].items()}=={k:v['log']for k,v in b['cases'].items()}
    for ran,ok in ((a,54),(b,55)):
        for key,count in dict(cells=15,shown=55,expected=55,code=52,errors=1,linked=ok,readable=ok).items():
            assert sum(v.get(key,0) for v in ran['cases'].values())==ran[key]==count
    ui=proof('visual-135')
    assert ui['inventory']==NEW and ui['test']==dig(t/'history-ui-135.mjs')
    for k,n in [('actual',6),('fresh',6),('interrupt',1)]:
        case=ui['cases'][k]
        assert case['markup']==widget['html'] and case['version']==V and case['verified']
        assert not case['network'] and not case['errors'] and len(case['views'])==n
        for view in case['views']:
            states={s['name']:s for s in view['states']}
            assert len(states)==len(view['states'])==(8 if k=='interrupt' else 7)
            assert states['native']['height']==states['return']['height']
            assert states['summary']['tables']==states['closed']['tables']==0
            assert states['first']['tables']==states['last']['tables']==states['again']['tables']==1
            assert set(states['first']['rows']+states['last']['rows'])=={'QF'+str(i+1) for i in range(16)}
            assert states['last']['rows'][-1]=='QF16'
            assert all(row['jitter']==0 and row['overflow']<=1 and row['rails']<=1 for row in states.values())
            assert view['taps'].count('cell')==1
            if k=='interrupt':
                assert view['injected'] and view['hiddenWhileReading'] and view['bytes']==73510 and view['pieces']==2
                assert states['interrupted']['tables']==0 and view['taps'].count('disclosure')==9
            else:
                assert view['taps'].count('disclosure')==2
    bench=proof('history-bench-135')
    assert bench['inventory']==NEW and bench['script']==dig(t/'history-bench-135.mjs')
    assert bench['engines']==dict(A=a['engine'],B=b['engine'])
    pairs=bench['pairs']
    assert [x['i']for x in pairs]==list(range(1,21))
    assert Counter((x['phase'],x['order']) for x in pairs)=={(p,o):5 for p in ('cold','warm')for o in ('AB','BA')}
    for row in pairs:
        for key,n in [('A',54),('B',55)]:
            assert row[key]['linked']==n and row[key]['shown']==55 and row[key]['ms']>0 and not row[key]['timeout']
    import math,statistics
    for name,summary in bench['summary'].items():
        rows=[x for x in pairs if name=='all' or x['phase']==name]
        data=[sorted(x[k]['ms'] for x in rows)for k in 'AB']
        assert len(rows)==summary['n'] and summary['medians']==[round(statistics.median(z),3) for z in data]
        assert summary['p90']==[round(z[math.ceil(.9*len(z))-1],3)for z in data]
    io=proof('history-io-135')
    assert io['benchmark']==dig(e/'history-bench-135.json') and io['script']==dig(t/'history-io-135.mjs')
    assert io['results']['A']==io['results']['B'] and io['results']['A']['bytes']==3422990
    live=proof('terra-selection-134')
    assert live['inventory']==OLD and live['version']=='1.0.34' and live['live'] and live['verified']
    assert live['model']=='gpt-6.1-terra' and live['standard'] and live['count']==len(live['rows'])==4
    assert {x['language'] for x in live['rows']}=={'python','bun','powershell','node'}
    assert all(x['first']=='help'and x['observedLibrary']and not x['terminal']for x in live['rows'])
    assert live['child']['verified']and [x['valid']for x in live['child']['cases']]==[False,True]
    print('Native 1.0.35. 55 доступных результатов, 92 состояния виджета, 616 программных проверок.')
    return True

if __name__=='__main__':verify()
