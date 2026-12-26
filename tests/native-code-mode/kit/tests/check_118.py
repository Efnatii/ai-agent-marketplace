"""Offline verification of Native 1.0.18. Validate the current package independently of archived releases."""
from pathlib import Path
from hashlib import sha256
import sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'evidence'
sys.path[:0]=[str(ROOT/'verification'),str(ROOT/'tests'),str(ROOT/'tools')]
import compare_118 as perf
from snapshot117 import prior,archive_key
import report118
from check_117 import TRACKED as BEFORE
from compare_118 import sha,load,INV,ENG
V='1.0.18'
P=ROOT/'plugins/native-code-mode'
N=P/'native-releases'/ENG['new']
B=ROOT/'verification/bench118'
def read(k):return load(E/(k+'-118.json'))
def previous():
    h=load(E/'snapshot-117.json')
    for k,x in h.items():
        if archive_key(k)!=x['file']:raise ValueError(k)
    return {x['file'] for x in h.values()}
RECEIPTS=previous()|{'inventory-117.json','snapshot-117.json','marketplace-local118.json'}|{
    k+'-118.json'for k in ('browser','desktop','echo','echo-before','functional','history','history-wide',
                           'kernel','paired','performance','pilot','report-ui','seed','values','widget-build')}
SCRIPTS={'bench.py','mapped.py','pilot.py','four.py','comparison.py','history-hot.mjs','kernel_reuse.py','echo.py','value_e2e.py'}
TRACKED=set(BEFORE)|{'verification/bench118/'+s for s in SCRIPTS}|{
    'tests/check_112.py','tests/check_113.py',
    'verification/compare_118.py','tools/report118.html','tools/report118.py','tools/build-widget.mjs',
    'docs/data.md','docs/data-reuse.md','docs/native-1.0.18.html','docs/release-1.0.18.md',
    'examples/javascript/data.mjs','examples/native_data.py','tests/renderer.mjs','tests/seed_desktop.py',
    'tests/clients_data_118.py','tests/clients_data_118.mjs','tests/values_server_118.py','tests/visual_data_118.py',
    'tests/source-capacity.mjs','tests/value-parts.mjs','tests/values-widget.mjs','tests/snapshot117.py',
    'tests/report-118.mjs','tests/check_118.py','tests/architecture.mjs','tests/contract.mjs',
    'tests/lifecycle.mjs','tests/continuations.mjs','tests/efficiency.mjs','tests/node-input.mjs',
    'tests/first-failure.mjs','tests/source-edits.mjs'}
def inventory():
    doc=read('release')
    assert doc['version']==V and doc['engine']==ENG['new']
    assert doc['inventory']==sha(ROOT/'inventory.json')==INV['new']
    assert doc['previous']==sha(E/'inventory-117.json')==INV['old']
    assert set(doc['files'])==TRACKED and set(doc['receipts'])==RECEIPTS
    for key,h in doc['files'].items():assert sha(ROOT/key)==h,key
    for key,h in doc['receipts'].items():assert sha(E/key)==h,key
    assert sha(E/'release-117.json')=='ae89698bb77601664044a75d30d227b060d7166fa4504db34464034087c1f72a'
    old=load(E/'inventory-117.json')
    for name,h in old.items():assert sha(prior(name))==h,name
    for name,r in load(E/'snapshot-117.json').items():
        assert prior(name)==E/archive_key(name) and sha(prior(name))==r['sha256']
    real=load(ROOT/'inventory.json')
    assert len(real)==93 and sum(n.startswith('plugins/')for n in real)==92
    for name,h in real.items():
        p=ROOT/name
        assert p.resolve()==p and p.is_relative_to(ROOT) and sha(p)==h,name
    assert {f.relative_to(ROOT).as_posix()for f in P.rglob('*')if f.is_file()}=={k for k in real if k.startswith('plugins/')}
    assert {n.name for n in (P/'native-releases').iterdir()}=={ENG['new']}
    assert load(P/'plugin.json')['version']==load(P/'.codex-plugin/plugin.json')['version']==V
    assert (P/'mcp.json').read_bytes()==prior('plugins/native-code-mode/mcp.json').read_bytes()
    assert (P/'.mcp.json').read_bytes()==prior('plugins/native-code-mode/.mcp.json').read_bytes()
    widget=read('widget-build')
    assert widget['emitted']=='native-widget-client-'+widget['source']+'.js'
    assert sha(N/widget['emitted'])==widget['sha256']
    return widget
def architecture(f):
    s=f['suites']
    assert s['inventory']==f['build']==INV['new'] and f['engine']==ENG['new'] and s['passed']
    assert len(s['suite'])==12 and sum(len(x['cases'])for x in s['suite'].values())==138
    for name,c in s['suite'].items():
        assert c['file']==sha(ROOT/'tests'/(name+'.mjs')) and c['ok'],name
        t=c['summary']
        assert t['tests']==t['pass']==len(c['cases']) and not any(t[k]for k in ['fail','cancelled','skipped','todo'])
    g=f['modules']
    assert len(g)==40 and all((N/k).is_file()and set(v)<=g.keys()for k,v in g.items())
    chain=set()
    ready=set()
    def visit(m):
        if m in ready:return
        assert m not in chain,m
        chain.add(m)
        for child in g[m]:visit(child)
        chain.remove(m)
        ready.add(m)
    for m in g:visit(m)
    assert g['native-shared-values.mjs']==['native-value-codec.mjs','native-inline-routing.mjs']
    a=read('values')
    assert a['plugin']==ENG['new'] and a['program']==sha(B/'value_e2e.py') and a['completed']
    assert a['node']==s['node'] and len(a['checks'])==18 and len(a['cases'])==110
    assert len(a['checks'][7]['wires'])==5 and a['checks'][0]['tools']==16
    assert any(t.get('size')==196596 and t['stream']=='stderr'for t in a['checks'])
    for c in a['cases']:assert c['request']>0 and c['response']>0 and len(c['response_digest'])==64
    k=read('kernel')
    assert k['engine']==ENG['new'] and k['ok'] and k['source']==sha(B/'kernel_reuse.py') and len(k['cases'])==20
    probe,=[v for v in k['cases']if v['test'].startswith('four programs')]
    assert [s[1]for s in probe['steps']]==[False]*4+[True,False,True,False,True]
    original,updated=read('echo-before'),read('echo')
    assert original['source']==updated['source']==sha(B/'echo.py')
    assert original['engine']==ENG['old'] and updated['engine']==ENG['new']
    assert original['ok'] and updated['ok'] and len(original['rows'])==len(updated['rows'])==8
    smaller=set()
    for a,b in zip(original['rows'],updated['rows']):
        assert a['lang']==b['lang']and a['action']==b['action']
        if a['action']=='rerun':
            assert a['verified']==b['verified']and b['packet']['response']<a['packet']['response']
            smaller.add(a['lang'])
    assert smaller=={'node','bun','python','powershell'}
def install(f):
    m=load(E/'marketplace-local118.json')
    assert m['source']=='local marketplace' and m['catalog']=='efnatii-ai-agent-marketplace'
    assert m['inventory']==INV['new'] and m['version']==V and m['accepted'] and m['unchanged']and not m['inference']
    assert m['test']==sha(ROOT/'tests/marketplace_install.py') and m['files']==m['checkedAgain']==92
    assert m['skills']==[1]*4 and m['sessions']==2 and m['calls']==26
    s=f['lifecycle']['progress']
    assert f['lifecycle']['complete'] and [e['action'] for e in s]==['start','upgrade','idempotence','rollback','candidate']
    for i,e in enumerate(s):
        side='old'if i in (0,3)else 'new'
        assert e['sourceHash']==INV[side]and e['engine']==ENG[side]and e['registered']==1 and e['verified']==93
        assert e['config']==s[0 if side=='old'else 1]['config']
    c=f['clean']
    assert c['version']==V and c['engine']==ENG['new'] and c['sourceHash']==INV['new']
    assert c['protected']and c['registered']==1 and c['verified']==93
    host=f['host']
    assert host['ok']and not host['inference'] and host['cli']==m['cli']==c['cli']
    assert len(host['controls'])==4 and all(e['skillCount']==1 and 'js'in e['tools']for e in host['controls'])
    assert len(host['steps'])==len(m['steps'])==5
    assert [e['which']for e in host['steps']]==[0,0,1,0,1]
    assert [e['kind']for e in host['steps']]==['new','in-place','new','resumed','resumed']
    for x,y,t in zip(host['steps'],m['steps'],['A1','A2','B1','A2','B2']):
        assert x['ok']and y['ok']and x['values']==y['values']==[t]*4
    assert sum(x['calls']for x in host['steps'])==26
    a=f['appserver']
    assert a['test']==sha(ROOT/'tests/values_server_118.py') and a['inventory']==INV['new'] and a['cli']==m['cli']
    assert a['endpoint']=='loopback' and a['ok']and not a['inference']and a['exampleResult']==30 and a['isolated']
    assert [x['calls']for x in a['steps']]==[3,1,5,1,2,4]
    assert [x['status']for x in a['steps']]==[['completed']*n for n in (3,1,5,1)]+[['failed']*2,['completed']*3+['failed']]
    assert len(a['runtimes'])==5 and all(t['value']=='42' for t in a['runtimes'])
    r=a['restored']
    assert r['expired'] and r['proof']==r['values'] and [x[0]for x in r['proof']]==[131073,40481]
    for n,h in r['proof']:assert sha256((bytes(range(256))*(n//256+1))[:n]).hexdigest()==h
    sdk=f['sdk']
    assert sdk['js']==sha(ROOT/'tests/clients_data_118.mjs') and sdk['python']==sha(ROOT/'tests/clients_data_118.py')
    for x in ['pins','finish','example']:assert sdk[x]['js']==sdk[x]['python']
    p=sdk['pins']['js']
    assert p['selected']==dict(rows=[11,24],fee=7)and p['doubled']==84 and p['repeat']==44 and p['remaining']==0
    assert p['stale']==3 and p['invalid']==4 and p['sha256']==sha256(b'42').hexdigest()
    assert sdk['example']['js']==dict(initial=180,repeat=[240,84],version=1)
    assert len(sdk['finish']['js']['tests'])==10 and [r['value'] for r in sdk['finish']['js']['live']]==[42,86]
def visual(widget):
    sb=read('browser')
    assert set(sb)=={'values','reuse','errors'}
    for family,total in [('values',9),('reuse',4),('errors',5)]:
        sample=sb[family]
        assert sample['success']and not sample['errors']and sample['version']==V
        assert sample['resourceSha256']==widget['html']and len(sample['observations'])==total
    states=sb['values']['observations']
    assert [i['key']for i in states]==['01-put','02-raw','03-report','04-raw_view','05-exec','06-capture','07-list','08-drop','09-stale']
    assert [x['failed']for x in states]==[False]*8+[True]and all(not x['clipped']for x in states)
    err=sb['errors']['observations']
    assert [x['errorFields']for x in err]==[0,1,1,2,1]and not any(x['empty']for x in err)
    assert [x['tabs'][-1]['failed']for x in err]==[False]+[True]*4
    assert sb['reuse']['observations'][-1]['failed']
    desktop=read('desktop')
    assert [x['attempt']for x in desktop]==[118,119]
    for m,groups,tabs in zip(desktop,[3,4],[30,35]):
        g,p=m['guard'],m['program']
        assert g['inventory']==INV['new'] and not g['testFocused'] and m['focusPreserved']
        assert all(g[k]for k in ['currentDesktopPreserved','desktopsMatch','loader','signed','accepted'])
        assert p['passed']and p['exited']and not m['exceptions']
        # On first open the stock client records one settings event. No turn is created.
        opened={'history118','values118','recovery118'} if m['attempt']==118 else {'repeat118','stale118'}
        assert all(x['intact'] and x['appended']==(['thread_settings_applied'] if name in opened else [])
                   for name,x in g['historyCheck'].items())
        assert set(g['historyCheck'])=={s['name'][3:] for s in m['scenes']}
        assert m['mounts']['initial']==0 and m['mounts']['eventCount']==m['mounts']['peak']==m['mounts']['final']==groups
        scenes=m['scenes']
        assert len(scenes)==groups+1 and sum(len(s['tabs'])for s in scenes)==tabs
        assert scenes[0]['initialText']==scenes[-1]['initialText']and '30'in scenes[-1]['initialText']
        assert scenes[0]['initialSize']==scenes[-1]['initialSize']and len(scenes[0]['tabs'])==12
        for s in scenes:
            assert s['visible']=='visible'and s['motion']['peak']==1 and s['motion']['frames']>0
            assert [t['idx']for t in s['tabs']]==list(range(len(s['tabs'])))
            assert all(len(t['selected'])==1 for t in s['tabs'])
    assert desktop[1]['guard']['renderer']==sha(ROOT/'tests/renderer.mjs')
    recent=desktop[1]['scenes']
    assert '115'in recent[1]['initialText'] and recent[2]['selected'][0]['failure']
    assert 'Код не выполнялся'in recent[2]['initialText']and '42'in recent[3]['initialText']
    assert report118.verify()[:2]==(92,80)
    manifest=read('report-ui')
    assert manifest['source']==sha(ROOT/'tests/report-118.mjs')and manifest['report']==sha(ROOT/'docs/native-1.0.18.html')
    assert manifest['ok'] and not manifest['errors']and len(manifest['screens'])==9
    assert [z['width']for z in manifest['views']]==[1440,980,390]and all(z['loaded']==92 for z in manifest['views'])
    assert manifest['views'][0]['download']
def verify():
    if not __debug__:raise RuntimeError('Запустите без -O')
    widget=inventory()
    f=read('functional')
    architecture(f)
    install(f)
    visual(widget)
    r=perf.report()
    assert r==read('performance') and all(x['measured']['passes']for x in r['parts'].values())
    assert r['wire']['passes'] and r['calls']['med']==[45,41]and all(x['passes']for key in ('compact','wide') for x in r[key].values())
    assert not r['startup']['passes'] and not r['parts']['cold']['short']['passes']
    print('1.0.18. Сверены 92 файла Native и 138 проверок модулей. Оба SDK, 26 вызовов после установки, 9 открытий чата, 65 вкладок и 18 состояний виджета.')
    print('Сравнение stdio по 20 парам. Вызовы',r['calls']['med'],'байты',r['wire']['med'])
    print('Медианы времени 14 операций в мс. Холодные ядра',r['parts']['cold']['measured']['med'],'прогретые',r['parts']['warm']['measured']['med'])
    print('Пересчитаны квитанции без модели, доступа к рабочим данным или запуска нового окна.')
if __name__=='__main__':verify()
