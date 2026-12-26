"""Приёмка 1.0.17 по распакованному комплекту. Не подключается к сети или рабочим профилям."""
import hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'evidence'
sys.dont_write_bytecode=True
sys.path[:0]=[str(ROOT/'verification'),str(ROOT/'tests')]
from snapshot117 import prior
import compare_117 as perf
from check_116 import TRACKED as HISTORY
import launch_profile
OLD,NEW=perf.INV['old'],perf.INV['new']
ENGINE=perf.ENGINE['new']
P=perf.FOLDER
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def read(name):return perf.load(E/name)
PREV=set('README.md install.py native_client.py pipeline.mjs check_115.py check_116.py check_release.py compare_116.py package_release.py'.split())|{
 n+'.md'for n in 'acceptance architecture benchmarks clients install reuse testing usage'.split()}
RECEIPTS={'before-117-'+s+'.txt'for s in PREV}|{f'prior-116-{i:02}.txt'for i in range(1,9)}|{
 n+'.json' for n in ('release-116','inventory-116','samples-117','comparison-117','functional-117','desktop-117','mix-117','marketplace-local117')}
TRACKED=HISTORY|{'docs/batches.md','docs/release-1.0.17.md','examples/lots-in-code-mode.js','examples/lots-again.js',
 'verification/compare_117.py','verification/bench117/series.py','verification/bench117/sample.py','verification/bench117/mixed.py',
 'tests/check_117.py','tests/launch_profile.py','tests/archive-accounting.mjs','tests/lots_server.py','tests/edit_app_server.py',
 'tests/archive_stream_117.py','verification/bench117/check_flows.py','tests/price_server.py',
 'tests/finish_python.py','tests/finish_js.mjs','examples/price-in-code-mode.js'}
def versions():
    ledger=read('release-117.json')
    assert ledger['inventory']==NEW==sha(E/'inventory-117.json') and ledger['previous']==OLD==sha(E/'inventory-116.json')
    assert ledger['version']=='1.0.17' and ledger['engine']==ENGINE
    assert set(ledger['files'])==TRACKED and set(ledger['receipts'])==RECEIPTS
    for k,d in ledger['files'].items():assert sha(prior(k))==d,k
    for k,d in ledger['receipts'].items():assert sha(E/k)==d,k
    inventory=perf.load(E/'inventory-117.json')
    prev=read('inventory-116.json')
    assert len(prev)==len(inventory)==93
    delta=[]
    for k,d in prev.items():
        now=k.replace(perf.ENGINE['old'],ENGINE)
        assert sha(prior(now))==inventory[now],now
        if inventory[now]!=d:delta.append(now.removeprefix(P))
    assert set(delta)=={'.codex-plugin/plugin.json','plugin.json','.mcp.json','mcp.json','agent.mjs','server.mjs','prepare.py',
        'native-releases/'+ENGINE+'/native-retained-output.mjs'},delta
    for n in ('.mcp.json','mcp.json'):
        args=perf.load(prior(P+n))['mcpServers']['native_js']['args']
        start='./server.mjs' if n=='.mcp.json' else '${PLUGIN_ROOT}/server.mjs'
        assert args==['--max-semi-space-size=8',start]
    m=read('marketplace-local117.json')
    assert m['test']==sha(ROOT/'tests/marketplace_install.py') and m['accepted'] and m['unchanged'] and not m['inference']
    assert m['source']=='local marketplace' and m['inventory']==NEW and m['version']==ledger['version']
    assert m['files']==m['checkedAgain']==92 and m['calls']==26 and m['sessions']==2
    assert set(m['skills'])=={1} and all(s['ok'] and s['values']==[s['expected']]*4 for s in m['steps'])
    assert [s['kind']for s in m['steps']]==['new','in-place','new','resumed','resumed']
    return inventory
def lots_and_pages(f,inventory):
    lots=f['lots']
    assert (lots['engine'],lots['inventory'],lots['version'])==(ENGINE,NEW,'1.0.17')
    assert lots['modelField']=='openrouter/openrouter-free' and lots['runner']==sha(ROOT/'tests/lots_server.py')
    assert set(lots['cells'])=={'lots-in-code-mode.js','lots-again.js'}
    for n,d in lots['cells'].items():assert d==sha(ROOT/'examples'/n)
    runs=lots['runs']
    assert [r['hasCode']for r in runs]==[True]+[False]*5
    assert [r['count']for r in runs]==[3,3,1000,2,2,3]
    assert runs[0]['source']==lots['cells']['lots-in-code-mode.js']
    assert runs[1]['source']==runs[5]['source']==lots['cells']['lots-again.js']
    for r,want in zip(runs,[(8,853),(6,550),(100000,12300000),(1000000001,1000000000000000001),None,(6,550)],strict=True):
        if want is None:assert 'Позиция 2' in r['result']['error']
        else:assert r['result']=={'rows':r['count'],'units':want[0],'kopecks':str(want[1])}
    assert 0<runs[1]['argsBytes']<runs[0]['argsBytes']
    mix=read('mix-117.json')
    assert mix['ok'] and mix['entry']==inventory[P+'agent.mjs'] and mix['engine']==ENGINE and mix['version']=='1.0.17'
    assert len(mix['cases'])==8
    assert {(w['wave'],w['limit'],w['headless'])for w in mix['cases']}=={(i,k,bool(i%2))for i in range(4)for k in (0,8)}
    for wave in mix['cases']:
        v=wave['results']
        assert len(v)==22 and all(x['requests']>=1 and x['wire']>0 and x['ms']>0 for x in v)
        assert [(x['n'],x['fmt'])for x in v[:18]]==[(i,f)for i in (12000,12001,32769,65539,262144,1048576)for f in ('raw','report','raw_view')]
        assert [(x['n'],x['method'],x['multi'])for x in v[18:]]==[(i,k,True)for i in (102396,1048572)for k in ('fetch','inside')]
    assert sum(x['n'] for w in mix['cases']for x in w['results'])==52808184
    assert sum(x['requests'] for w in mix['cases']for x in w['results'])==1568
def verify():
    if not __debug__:raise RuntimeError('Нужен Python без опции -O.')
    inventory=versions()
    f=read('functional-117.json')
    assert f['inventory']==NEW and f['engine']==ENGINE and not f['inference']
    assert f['node']==read('samples-117.json')['node']
    assert f['installer']==launch_profile.verify()
    lots_and_pages(f,inventory)
    functional(f,inventory)
    desktop()
    stats=perf.check()
    assert stats==read('comparison-117.json')
    print('1.0.17. Подтверждены 92 файла Native, 122 проверки модулей, 26 сквозных сценариев, шесть партий и два прогона в Codex App.')
    print('Сравнение длительных сеансов. Пар',stats['pairs'],'расчётов',stats['calculations'],'вызовов',stats['requests'])
    print('Медианы общего времени в мс',stats['measures']['elapsedMs']['medians'],'пик рабочего набора моста в МиБ',stats['measures']['peakRssMiB']['medians'])
    print('Пересчитаны сохранённые измерения. Доступ к модели и рабочим чатам не требуется.')
def functional(f,inventory):
    assert len(f['modules'])==40 and set(f['modules']).issuperset({'native-source-edits.mjs','native-stream-store.mjs'})
    assert len(f['suites'])==10 and sum(d['summary']['tests'] for d in f['suites'].values())==122
    for name,x in f['suites'].items():
        s=x['summary']
        assert x['ok'] and s['pass']==s['tests']==len(x['cases']) and not sum(s[n]for n in ('fail','skipped','cancelled','todo'))
        assert x['file']==sha(prior('tests/'+name+'.mjs')),name
    assert [(r['action'],r['version'])for r in f['transaction']]==list(zip(
        ['start','upgrade','idempotence','rollback','candidate'],['1.0.16','1.0.17','1.0.17','1.0.16','1.0.17']))
    assert all(t['verified']and t['registered']==1 for t in f['transaction'])
    assert f['e2e']['engine']==ENGINE and f['e2e']['ok']and len(f['e2e']['cases'])==26
    for k,h in f['e2e']['sources'].items():assert h==sha(ROOT/'verification/bench116'/k)
    k=f['kernel']
    assert k['engine']==ENGINE and k['ok'] and len(k['cases'])==18
    assert k['cases'][0]['same_code_object'] is False and k['cases'][1]['same_code_object'] is True
    race=f['race']
    assert not race['failures'] and race['tested']==race['verified']==160
    assert len(f['suites']['archive-accounting']['cases'])==11
    for s in f['transaction']:
        side='new' if s['version']=='1.0.17' else 'old'
        assert s['sourceHash']==perf.INV[side] and s['engine']==perf.ENGINE[side]
        assert s['prefix']==(['--max-semi-space-size=8'] if side=='new' else [])
        assert s['verified']==93
    assert k['source']==sha(ROOT/'verification/bench116/kernel_reuse.py')
    assert [z['expected']for z in f['hosts']]==['A1','A2','B1','A2','B2'] and all(z['values']==[z['expected']]*4 and z['ok'] for z in f['hosts'])
    assert [z['role']for z in f['roles']['profiles']]==['new','child','continued']
    assert [z['expected'] for z in f['roles']['checks']]==['ROOT1','CHILD1','CHILD2','ROOT2']
    assert all(z['ok'] and z['values']==[z['expected']]*3 for z in f['roles']['checks'])
    assert len(f['edits'])==7
    assert [len(z['waits']) for z in f['edits']]==[4,4,1,1,1,1,1]
    for op in f['edits']:
        tools,waits=op['tools'],op['waits']
        assert all(m['server']=='native_js'and m['tool']=='js'for m in tools)
        assert sum(waits)==sum(not m['hasEdit'] and not m['hasCode'] for m in tools)
        assert len(tools)==len(waits)+sum(waits)
    waits=f['waits']
    assert waits['engine']==ENGINE and waits['source']==sha(ROOT/'verification/bench117/check_flows.py')
    assert waits['ok'] and waits['roundTrip']==dict(saved=42,executions=1,checkedVersion=1)
    assert waits['acknowledgements'][0]['type']=='value'
    assert all(x['waits']>=1 and x['matched'] and x['succeeded'] for x in waits['acknowledgements'])
    assert {x['test']for x in f['excluded']}=={'e2e','kernel','archive','price-p','price-q','price-r'}
    ps=f['prices']
    assert ps['inventory']==NEW and ps['ok'] and not ps['inference'] and ps['endpoint']=='loopback'
    assert ps['modelField']=='openrouter/openrouter-free'
    assert ps['program']==sha(ROOT/'examples/price-in-code-mode.js') and ps['runner']==sha(ROOT/'tests/price_server.py')
    assert len(ps['cases'])==8
    for pos,row in enumerate(ps['cases']):
        first=pos%4==0
        assert row['rate']==(10,20,0,100)[pos%4] and row['received']==str(5*(100-row['rate']))
        assert row['version']==pos//4+1 and row['force']==(pos>=4)
        assert row['executions']==(2 if first else 1) and row['transmitted']==(2 if first else 0)
        if row['force']:assert row['waits']>=row['executions']
    assert set(f['clientExamples']['wait'])=={'python','js'}
    for checks in f['clientExamples']['wait'].values():
        assert set(checks['tests'])=={'retain','immediate','no-source','wrong-job','wrong-version','wrong-ref','wrong-lines','no-job','failure','timeout'}
        assert [z['value'] for z in checks['live']]==[42,86]
        assert all(z['version']==1 and z['waits']>=1 for z in checks['live'])
    r=f['reuse']
    assert r['script']==sha(ROOT/'tests/reuse_server.py') and r['installed']=='1.0.17'
    assert r['foreignMatches']==0 and r['resumedMatches']==r['reopenedMatches']==1
    assert [v['receipt']for v in r['runs']]==[{'version':1,'price':'180','rev':1},[[1,'240'],[1,'300']],{'denied':True,'launched':False,'latest':'84'}]
    a=f['archive']
    assert a['ok']and a['jobs']==len(a['readback'])==6 and a['source']==sha(ROOT/'tests/archive_stream_117.py')
    lengths=[[0,0],[1,511],[11999,12000],[12000,12001],[12001,0],[40007,34003]]
    for sizes,streams in zip(lengths,a['readback'],strict=True):
        for n,(length,digest,pages)in zip(sizes,streams,strict=True):
            assert n==length and pages==max(1,(n+32767)//32768)
            assert hashlib.sha256(bytes(i%256 for i in range(n))).hexdigest()==digest
    client=f['clientExamples']
    assert client['profile']=='workspace-read-v1'
    assert client['python']==client['js']==dict(initial=180,repeat=[240,84],version=1)

def desktop():
    desk=read('desktop-117.json')
    assert desk['inventory']==NEW and desk['engine']==ENGINE and not desk['appModified']
    assert len(desk['attempts'])==2 and not any(r['admitted']for r in desk['excluded'])
    for t in desk['attempts']:
        assert all(t[k]for k in ('closed','isolated','unchanged','profileRestored','signed'))
        assert t['peak']==1 and t['events']==1 and not t['focused']and not t['inference']
        assert t['endpoint']=='loopback'and len(t['results'])==7
        assert [x['groups']for x in t['results']]==[1,2,3,4,5,5,5]
        assert all(len(x['screenshot'])==64 and x['action'] for x in t['results'])
    first,last=[s['results']for s in desk['attempts']]
    assert [x['value']for x in first if not x['failed']and x['index']!=2]==['180','240','42','42','84']
    assert first[3]['failed'] and all(x['failed'] for x in last[:6])and not last[6]['failed']
    assert all(x['restored']for x in last[2:6])and last[6]['value']=='42'
if __name__=='__main__':verify()
