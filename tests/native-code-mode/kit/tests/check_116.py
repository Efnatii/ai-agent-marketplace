"""Проверка описи, результатов и вычислений 1.0.16 без доступа к рабочему профилю."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path[:0]=[str(ROOT/'verification'),str(ROOT/'tests')]
from compare_116 import NEW, OLD, ENGINE, P, check, sha, read
from benchmark_report import measure

SCRIPTS=set('bench.py mapped.py profile16.py pilot.py cold_history.py e2e.py four.py reuse_cases.py kernel_reuse.py guide16.py ps_compare.py race_history.py streams.py observe.mjs'.split())
PAST={'before-116-'+f+'.txt' for f in ('check_115.py','compare_115.py','architecture.md','acceptance.md','benchmarks.md','clients.md','testing.md','install.md')}
RECEIPTS=PAST|{n+'.json'for n in (
 'release-115','inventory-115','functional-116','performance-116','comparison-116','visual-116','desktop-116',
 'preview-116','marketplace-local116','guide-v116b','widget-build','bench-v116pilot','bench-v116','summary-bench-v116')}
TRACKED={'verification/bench116/'+f for f in SCRIPTS}|{'docs/'+f+'.md' for f in
 ('architecture','clients','testing','benchmarks','acceptance','install','usage','release-1.0.16','reuse')}|{
 'verification/compare_116.py','verification/compare_115.py','README.md','install.py','tools/package_release.py',
 'examples/native_client.py','examples/reuse.py','examples/javascript/client.mjs','examples/javascript/reuse.mjs',
 'examples/javascript/pipeline.mjs','examples/javascript/package-lock.json'}|{'tests/'+f for f in (
 'check_release.py','check_116.py','check_115.py','benchmark.py','benchmark_report.py','local_host.py','marketplace_install.py',
 'reuse-widget.mjs','live-errors.mjs','edit-widget.mjs','line_edits.py','widget-receipt.mjs','preview.mjs','history_images.mjs',
 'reuse_server.py','archive_stream_116.py','guide_check.py','input-reuse.mjs','roundtrip.py')}
def inventory():
    ledger=read('release-116.json')
    assert ledger['version']=='1.0.16'and ledger['inventory']==sha(ROOT/'evidence/inventory-116.json')==NEW
    assert ledger['engine']==ENGINE and ledger['previous']==OLD
    assert set(ledger['receipts'])==RECEIPTS and set(ledger['files'])==TRACKED
    evidence=ROOT/'evidence'
    changed={'README.md','install.py','examples/native_client.py','examples/javascript/pipeline.mjs','tools/package_release.py','tests/check_release.py',
        'tests/check_115.py','tests/check_116.py','verification/compare_116.py'}
    for name,digest in ledger['receipts'].items():assert sha(evidence/name)==digest,name
    for name,digest in ledger['files'].items():
        saved=name in changed or (name.startswith('docs/') and 'release-' not in name)
        path=evidence/('before-117-'+Path(name).name+'.txt') if saved else ROOT/name
        assert sha(path)==digest,name
    # The previous release retains the original bytes of every differing file,
    # including both manifests. Identical files need only one copy in the ZIP.
    bundle=read('inventory-116.json')
    assert len(bundle)==93 and any(k.startswith(P+ENGINE+'/') for k in bundle)
    replacements=['.codex-plugin/plugin.json','.mcp.json','agent.mjs','mcp.json',
        'native-releases/'+ENGINE+'/native-retained-output.mjs','plugin.json','prepare.py','server.mjs']
    archived={'plugins/native-code-mode/'+name:evidence/f'prior-116-{i:02}.txt'
              for i,name in enumerate(replacements,1)}
    engine,=(ROOT/'plugins/native-code-mode/native-releases').iterdir()
    assert set(archived)<=set(bundle)
    for name,digest in bundle.items():
        old=archived.get(name,ROOT/name.replace(ENGINE,engine.name))
        assert sha(old)==digest,name
    for n in ('plugin.json','.codex-plugin/plugin.json'):
        assert json.loads(archived['plugins/native-code-mode/'+n].read_bytes())['version']==ledger['version']
    m=read('marketplace-local116.json')
    assert m['test']==sha(ROOT/'tests/marketplace_install.py') and m['accepted'] and m['unchanged'] and not m['inference']
    assert m['source']=='local marketplace' and m['inventory']==NEW and m['version']==ledger['version']
    assert m['files']==m['checkedAgain']==92 and m['calls']==26 and m['sessions']==2
    assert set(m['skills'])=={1} and all(s['ok'] and s['values']==[s['expected']]*4 for s in m['steps'])
    assert [s['kind']for s in m['steps']]==['new','in-place','new','resumed','resumed']
    return bundle

def functional(bundle):
    f=read('functional-116.json')
    assert f['inventory']==NEW and f['engine']==ENGINE and not f['inference']
    assert len(f['modules'])==40 and set(f['modules']).issuperset({'native-source-edits.mjs','native-stream-store.mjs'})
    assert len(f['suites'])==9 and sum(d['summary']['tests'] for d in f['suites'].values())==111
    for name,x in f['suites'].items():
        s=x['summary']
        assert x['ok'] and s['pass']==s['tests']==len(x['cases']) and not sum(s[n]for n in ('fail','skipped','cancelled','todo'))
        assert x['file']==sha(ROOT/'tests'/(name+'.mjs')),name
    assert [(r['action'],r['version'])for r in f['transaction']]==list(zip(
        ['start','upgrade','idempotence','rollback','candidate'],['1.0.15','1.0.16','1.0.16','1.0.15','1.0.16']))
    assert all(t['verified']and t['registered']==1 for t in f['transaction'])
    assert f['e2e']['engine']==ENGINE and f['e2e']['ok']and len(f['e2e']['cases'])==26
    for k,h in f['e2e']['sources'].items():assert k in SCRIPTS and h==sha(ROOT/'verification/bench116'/k)
    k=f['kernel']
    assert k['engine']==ENGINE and k['ok'] and len(k['cases'])==18
    assert k['cases'][0]['same_code_object'] is False and k['cases'][1]['same_code_object'] is True
    race=f['race']
    assert not race['failures'] and race['tested']==race['verified']==160
    assert all(t['inline']==72 and all(x['exit']==1 and x['diagnostic']=='powershell_registry_access' for x in t['files'])for t in f['ps'])
    assert f['ps'][0]['files']==f['ps'][1]['files']
    guide=read('guide-v116b.json')
    assert guide['test']==sha(ROOT/'tests/guide_check.py') and guide['build']==NEW and guide['ok']
    assert guide['markdown']==sha(ROOT/'evidence/before-117-usage.md.txt') and len(guide['cases'])==4
    assert [c['value']for c in f['guide']['cases']]==['450','400','сумма-заказа',1,'40']
    assert f['guide']['skill']==f['roles']['installedSkill']==bundle['plugins/native-code-mode/skills/native-execution/SKILL.md']
    assert [z['expected']for z in f['hosts']]==['A1','A2','B1','A2','B2'] and all(z['values']==[z['expected']]*4 and z['ok'] for z in f['hosts'])
    assert [z['role']for z in f['roles']['profiles']]==['new','child','continued']
    assert [z['expected'] for z in f['roles']['checks']]==['ROOT1','CHILD1','CHILD2','ROOT2']
    assert all(z['ok'] and z['values']==[z['expected']]*3 for z in f['roles']['checks'])
    assert len(f['edits'])==7 and sum(len(x['tools'])for x in f['edits'])==13
    r=f['reuse']
    assert r['script']==sha(ROOT/'tests/reuse_server.py') and r['installed']=='1.0.16'
    assert r['foreignMatches']==0 and r['resumedMatches']==r['reopenedMatches']==1
    assert [v['receipt']for v in r['runs']]==[{'version':1,'price':'180','rev':1},[[1,'240'],[1,'300']],{'denied':True,'launched':False,'latest':'84'}]
    a=f['archive']
    assert a['ok']and a['jobs']==len(a['readback'])==6 and a['source']==sha(ROOT/'tests/archive_stream_116.py')
    lengths=[[0,0],[1,511],[11999,12000],[12000,12001],[12001,0],[40007,34003]]
    for sizes,streams in zip(lengths,a['readback'],strict=True):
        for n,(length,digest,pages)in zip(sizes,streams,strict=True):
            assert n==length and pages==max(1,(n+32767)//32768)
            assert hashlib.sha256(bytes(i%256 for i in range(n))).hexdigest()==digest
    client=f['clientExamples']
    assert client['profile']=='workspace-read-v1'
    assert client['python']==client['js']==dict(initial=180,repeat=[240,84],version=1)

def visuals(bundle):
    build=read('widget-build.json')
    v=read('visual-116.json')
    assert v['inventory']==NEW and v['engine']==ENGINE
    assert v['widget']==build['html'] and build['sha256']==bundle[P+ENGINE+'/'+build['emitted']]
    assert len(v['matrix'])==82 and all(c['ok']and len(c['image'])==64 for c in v['matrix'])
    assert len(v['edits'])==39 and len(v['media'])==4 and all(r['ok'] for r in v['media'])
    assert v['receipts']['pass']==16 and [row['tabs']for row in v['live']]==list(range(1,6))
    assert all(x['selectedErrors']==1 and not x['empty'] for x in v['live'][1:])
    a,b,c,d=v['reuse']
    assert a['boxes'][0]==b['boxes'][0] and [a['boxes'][1],b['boxes'][1]]==['180','240']
    assert 'количество' in c['boxes'][0] and d['failed']and 'Код не выполнялся' in d['boxes'][-1]
    g=read('preview-116.json')
    assert g['engine']==ENGINE and g['scope']=='all' and g['accepted']and g['total']==2400 and g['pictures']==1236
    assert not g['errors']and not g['failures']and not g['external']
    desk=read('desktop-116.json')
    assert desk['inventory']==NEW and desk['engine']==ENGINE and not desk['appModified']
    assert [t['attempt']for t in desk['excluded']]==[888,890]and not any(r['admitted']for r in desk['excluded'])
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
def verify():
    if not __debug__:raise ValueError('Запустите без -O')
    bundle=inventory()
    functional(bundle)
    visuals(bundle)
    metrics=check()
    assert metrics==read('comparison-116.json') and metrics['pairs']==520
    measure('v116')
    total=read('summary-bench-v116.json')
    assert not total['inference']and total['complete']and not total['failures']
    assert all(r['n']==20 for s in total['matrix'].values()for r in s['routes'].values())
    print('1.0.16. Сверены 92 файла плагина, 111 тестов модулей, 26 сценариев, 520 пар и 120 ходов App Server.')
    print('В двух принятых сценариях Desktop было по 7 ходов. Два незачтённых прогона записаны отдельно.')
    print('Проверялись сохранённые наблюдения. Модель и стоимость токенов не измерялись.')
if __name__=='__main__':verify()
