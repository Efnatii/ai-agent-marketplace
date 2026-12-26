"""Offline receipt checks for the installed Native commands, catalog, two SDKs and paired measurements."""
from pathlib import Path
from collections import Counter
import sys,re,json,base64,hashlib
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/v) for v in ['tests','verification','tools']]
if __name__=='__main__' and (Path(__file__).resolve().parents[1]/'evidence/manifest-119.txt').is_file():
    from snapshot119 import historical
    historical()
    raise SystemExit(0)
import snapshot118,compare_119 as bench,report119
from compare_119 import OLD,NEW,CORE,ENG,dig,load
V='1.0.19'
PREFIX='plugins/native-code-mode'
TRACKED={'README.md','install.py','tools/package_release.py','tools/report119.html','tools/report119.py',
         'docs/native-1.0.19.html','docs/release-1.0.19.md','docs/commands.md','docs/analysis-packages.md',
         'verification/compare_119.py','examples/native_observe.py','examples/javascript/observe.mjs'}
TRACKED.update('tests/'+n for n in """
    analysis_layers.py batch-observation.mjs clients_observe_119.mjs clients_observe_119.py
    command_skills.py explicit_commands.py library-corpus.py library-documents.py library-engineering.py
    library-flow-119.js library-search.py observations-widget.mjs package-catalog.mjs
    panel-119.mjs report-119.mjs skills-menu.mjs snapshot118.py check_119.py check_release.py live-errors.mjs
""".split())
TRACKED.update('verification/bench119/'+n for n in 'bench.py mapped.py compare119.py control19.py observe.mjs large19.py'.split())
RECEIPTS={k+'-119.json'for k in """
    registry-advisories registry-foundation registry-files-final registry-origin-receipt registry-ps-archives
    registry-reviewed-pypi selection catalog catalogFlow scripts architecture baseline commands injection
    previous_injection market observations panel sdk roundtrips transaction libraries layers manual-ui
    widget large paired screens
""".split()}|{'inventory-118.json','inventory-core119.json','instructions-119-rc-README.md.txt','instructions-119-rc-SKILL.md.txt'}
RECEIPTS.update(snapshot118.check())
def check_scenarios(root,r):
    suites=r('architecture')
    assert suites['inventory']==NEW and suites['passed']
    assert sum(item['summary']['tests']for item in suites['suite'].values())==158
    assert len(suites['suite'])==14
    for name,u in suites['suite'].items():
        tall=u['summary']
        assert tall['pass']==tall['tests']==len(u['cases'])
        assert not any(tall[k]for k in ('fail','cancelled','skipped','todo'))
        assert dig(root/'tests'/(name+'.mjs'))==u['file'],name
    tx=r('transaction')
    assert tx['complete'] and tx['inventory']==NEW
    assert [m['action']for m in tx['progress']]==['start','upgrade','idempotence','rollback','candidate']
    for row,h in zip(tx['progress'],(OLD,NEW,NEW,OLD,NEW),strict=True):
        assert row['sourceHash']==h and row['registered']==1
        if h==NEW:assert row['engine']==ENG and row['version']==V and row['verified']==125
    shop=r('market')
    assert shop['accepted']and shop['inventory']==NEW and shop['version']==V and shop['unchanged']
    assert shop['files']==shop['checkedAgain']==124 and shop['sessions']==2 and shop['calls']==26
    assert shop['test']==dig(root/'tests/marketplace_install.py')and not shop['inference']
    assert [s['expected']for s in shop['steps']]==['A1','A2','B1','A2','B2']
    for s in shop['steps']:assert s['ok']and s['values']==[s['expected']]*4
    sdk=r('sdk')
    assert sdk['inventory']==NEW and sdk['approved'] and sdk['policy']=='workspace-read-v1'
    assert set(sdk['tests'])=={'node','python'}and len({v['sha256']for v in sdk['tests'].values()})==1
    for s in sdk['tests'].values():
        assert s['windows']==7 and s['bytes']==48640 and s['catalog']
        assert s['states']==['completed','failed','unavailable']
    large=r('large')
    assert large['engine']==ENG and large['other_connection_denied']and large['after_eviction']
    assert large['workloadMiB']==9 and hashlib.sha256(bytes(range(256))*(9*4096)).hexdigest()==large['sha256']
def commands(root,r):
    plugin=root/PREFIX
    cmds=r('commands')
    expected={'native-'+s for s in 'edit env execution find install jobs link mod read settings'.split()}
    assert cmds['inventory']==NEW and cmds['unchanged'] and not cmds['modelRequests']
    assert {m['command'][1:]for m in cmds['commands']}==expected
    for entry in cmds['commands']:
        name=entry['command'][1:]
        folder=plugin/'skills'/name
        assert entry['exclusive']==(name!='native-execution') and entry['hash']==dig(folder/'SKILL.md')
        assert entry['title']in (folder/'agents/openai.yaml').read_text(encoding='utf8')
        if entry['exclusive']:assert 'allow_implicit_invocation: false'in (folder/'agents/openai.yaml').read_text(encoding='utf8')
        for file in folder.rglob('*.md'):
            for ref in re.findall(r'\]\(([^)]+)\)',file.read_text(encoding='utf8')):
                ref=ref.split('#')[0]
                if '://'in ref or not ref:continue
                # The optional AGENTS fragment is used next to skills/ in standalone layouts.
                base=plugin if file==plugin/'skills/native-execution/references/agents-fragment.md'else file.parent
                dest=(base/ref).resolve()
                assert dest.is_relative_to(plugin)and dest.is_file(),(name,ref)
    inject=r('injection')
    assert inject['inventory']==NEW and inject['model_requests']==0 and inject['unchanged']and not inject['failures']
    assert {p['key'] for p in inject['rows']}==expected|{'baseline'}and len(inject['rows'])==11
    for p in inject['rows']:
        k=p['key']
        assert p['received']==([]if k=='baseline'else[k])
        if k!='baseline':assert p['body'][k]['matched']==p['body'][k]['lines']>0 and p['body'][k]['full']
        if k in ('native-find','native-settings'):
            assert p['operations']==[dict(call='js' if k=='native-find'else'native_settings',status='completed')]
            result=json.loads(json.loads(p['response'])[0][-1]['text'])
            assert result['success'] and (result['inventory']if k=='native-find'else result['blocks']==1)
    pre=r('previous_injection')
    assert pre['inventory']==CORE
    missing=next(p for p in pre['rows']if p['key']=='native-execution')['body']['native-execution']
    assert missing['matched']==16 and missing['lines']==43 and not missing['full']
def catalog(root,r):
    plugin=root/PREFIX
    package=plugin/'packages/native/analysis'
    lock=load(package/'analysis.lock.json')
    select=r('selection')
    assert dig(package/'analysis.lock.json')==select['lock']
    assert dig(plugin/'native-releases'/ENG/'native-package-index.json')==select['index']
    assert len(select['rows'])==3917 and len(set((e['registry'],e['name'])for e in select['rows']))==3917
    for arg,bucket in [('registry','registries'),('decision','decisions')]:
        assert dict(Counter(e[arg]for e in select['rows']))==select['counts'][bucket]
    for k,h in select['source'].items():
        if k!='screened':assert dig(root/'evidence'/('registry-'+k+'-119.json'))==h
    registries=r('registry-origin-receipt')
    assert not registries['failed']and len(registries['npm'])==377 and len(registries['pypi'])==219
    assert all(v['keys']for v in registries['npm'].values())
    assert len(r('registry-reviewed-pypi'))==21
    assert len(lock['python'])==259 and len(lock['powershell'])==8
    for n,v in registries['pypi'].items():assert v['sha256']==lock['python'][n]['sha256'],n
    for n,v in r('registry-ps-archives').items():assert v['sha256']==lock['powershell'][n]['sha256'],n
    assert r('registry-advisories')['metadata']['vulnerabilities']['total']==0
    assert 'GHSA-rr9w-vmjp-9cg9'in r('registry-foundation')['pillow']['advisories']
    for n,s in lock['npm']['sha256'].items():assert dig(package/(n+'.lock'))==s
    files=r('registry-files-final')
    assert files['ok'] and files['totalFiles']==69486 and files['models']==6
    for actual in files['runtimeFiles'].values():
        assert actual['ok']==23386 and not any(actual[k]for k in ('missing','extra','bad'))
    batch=r('catalogFlow')
    assert batch['engine']==ENG and batch['script']==dig(root/'tests/library-flow-119.js')and batch['model_turns']==0
    verified=batch['result']['bun']['verified']
    assert batch['result']['pages']==17 and batch['result']['total']==337
    assert len(verified)==97 and all(val==1 for val in verified.values())and batch['result']['bun']['explicit']==14
    assert not batch['fixture_errors'] and all(x==['native_js','js','completed'] for x in batch['steps'])
    catalog=r('catalog')
    assert {k:len(v)for k,v in catalog.items()}==dict(python=261,node=337,bun=337,powershell=8,program=134)
    for k in ('node','bun'):assert set(verified)=={x['name']for x in catalog[k]if x.get('direct')}
    tested=r('roundtrips')
    assert not tested['model_turns']and not tested['fixture_errors']and tested['engine']==ENG
    assert len(tested['calls'])==38 and all(tested['protected'].values())
    assert {k:len(v)for k,v in tested['imports'].items()}==dict(python=154,node=97,powershell=8)
    for k in ('python','powershell'):assert all(status==1 for status in tested['imports'][k].values())
    other={k for k,v in tested['imports']['node'].items() if v!=1}
    assert len(other)==7 and other=={v['name']for v in catalog['node']if v.get('mode')=='isolated'}
    for n in other:assert all(rec['ok']and rec['ids'][n]==1 for rec in tested['node'].values())
    assert all(rec['ok']for rec in tested['bun'].values())
    libs=r('libraries')
    assert libs['engine']==ENG and libs['ok']and libs['externalRequests']==0
    assert set(libs['installed'])=={'node','bun','powershell','python'}
    for lang,p in libs['installed'].items():
        assert p['before']==p['exit']==0 and len(p['after'])==1 and libs['result0'][lang]=='42'and libs['result1'][lang]=='49'
    for n,t in tested['trials'].items():
        assert t['ok']and t['state']=='completed'and t['exit']==0
        assert t['source']==dig(root/'tests'/('library-'+n+'.py'))
    trials={k:v['result']for k,v in tested['trials'].items()}
    assert len(trials['documents']['passed'])==31 and not trials['documents']['tries']
    assert len(trials['engineering']['passed'])==24 and len(trials['corpus']['passed'])==18
    assert trials['search']['network_attempts']==0
    corp=trials['corpus']['inputs']
    assert sum(x.get('pages',0)for x in corp)==5 and any(t.get('geometry')for t in corp)
    assert any(t['bytes']==132006287 and t['entities']==2219763 for t in corp)
    layer=r('layers')
    assert len(layer['ok'])==len(set(layer['ok']))==10
    assert layer['implementation']==dig(package/'layers.py') and layer['test']==dig(root/'tests/analysis_layers.py')
def visual(root,r):
    widget=r('widget')
    assert dig(root/PREFIX/'native-releases'/ENG/widget['emitted'])==widget['sha256']
    panel,base,obs=[r(k) for k in ('panel','baseline','observations')]
    assert panel['engine']==ENG and panel['mode']=='compiled'and obs['success']
    assert panel['sha256']==obs['resourceSha256']==widget['html'] and not panel['errors']and not obs['errors']
    a,b=base['reuse'],panel['reuse']
    assert len(a['requests'])==10 and len(b['requests'])==2 and len(a['heights'])==20 and not b['heights']
    assert len(panel['changed']['requests'])==2 and panel['focus']['focused']==panel['focus']['selected']
    assert len(obs['observations'])==11 and len(panel['shots'])==13
    assert all(not p['overflow']for p in obs['observations']+panel['shots'])
    shots=r('screens')
    assert len(shots)==28 and sum(bool(p['preview_build'])for p in shots)==5
    assert {p['sha256']for p in shots if not p['preview_build']}=={p['sha256']for p in obs['observations'][:-1]+panel['shots']}
    ui=r('manual-ui')
    assert ui['ok']and not ui['requests']and not ui['errors'] and ui['source']==dig(root/'tests/report-119.mjs')
    assert set(c['width']for c in ui['cases'])=={1366,935,390}
    for c in ui['cases']:assert c['frames']==28 and c['commands']==10 and c['stats']==7 and c['checks']>=50
    assert report119.verify(root)==ui['html']
def verify(root=ROOT):
    if not __debug__:raise ValueError('Запустите Python без -O')
    root=Path(root).resolve()
    r=lambda k:load(root/'evidence'/(k+'-119.json'))
    doc=r('release')
    assert doc['inventory']==NEW and doc['version']==V and doc['engine']==ENG and doc['previous']==OLD
    for k,allowed,base in [('files',TRACKED,root),('receipts',RECEIPTS,root/'evidence')]:
        assert set(doc[k])==allowed,k
        for n,d in doc[k].items():
            f=base/n
            assert f.resolve()==f and f.is_relative_to(base)and dig(f)==d,n
    snapshot118.check(root)
    inventory=load(root/'inventory.json')
    assert len(inventory)==125 and len([k for k in inventory if k.startswith('plugins/')])==124
    assert {f.relative_to(root).as_posix()for f in (root/PREFIX).rglob('*')if f.is_file()}=={k for k in inventory if k.startswith('plugins/')}
    assert load(root/PREFIX/'plugin.json')['version']==load(root/PREFIX/'.codex-plugin/plugin.json')['version']==V
    assert dig(root/'evidence/release-118.json')=='e75510edcddc75dc49e8d2fe6e990bb7fb5a3fb55c3606ee76ded50dfd11cf40'
    bench.report(root)
    check_scenarios(root,r)
    commands(root,r)
    catalog(root,r)
    visual(root,r)
    print('Подтверждены 124 файла Native, 10 навыков, 158 тестов, 20 пар, 4 среды, оба SDK и 28 снимков.')
if __name__=='__main__':verify()
