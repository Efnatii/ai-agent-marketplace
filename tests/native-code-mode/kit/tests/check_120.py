"""Offline acceptance of the packaged build and its receipts. Never starts a model."""
from pathlib import Path
import sys,json,hashlib,re
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/q)for q in ('tests','tools','verification')]
import compare_120 as bench,report120,snapshot119
from compare_120 import NEW,OLD,PREVIOUS,ENG,dig,load
V='1.0.20'
PLUGIN='plugins/native-code-mode'
TRACKED=set("""
verification/bench120/compare120.py
verification/bench120/observe.mjs
verification/bench120/continue120.py
verification/bench120/catalog-quality.mjs
verification/bench120/catalog-scenarios.json
verification/bench120/catalog-other.json
examples/javascript/bill-cell.js
examples/javascript/spreadsheet-modules.js
verification/bench120/select-batch.js
verification/bench120/select-parallel.js
verification/compare_120.py
tools/report120.py
tools/report120.html
tools/package_release.py
examples/prepare-bill.py
examples/javascript/select-for-documents.js
README.md
docs/commands.md
docs/release-1.0.20.md
docs/native-1.0.20.html
tests/check_120.py
tests/snapshot119.py
tests/archive-initial.mjs
tests/catalog-batch.mjs
tests/report-120.mjs
tests/check_release.py
tests/explicit_commands.py
tests/command_skills.py
""".split())
RECEIPTS=set("""
commands-120.json
injection-120.json
sdk-120.json
transition-120.json
suites-120.json
graph-120.json
catalog-120.json
catalog-pairs-120.json
control-a-120.json
control-b-120.json
selection-a-120.json
selection-b-120.json
bill-120.json
features-120.json
paired-120.json
paired-recovery-120.json
paired-early-120.json
reader-120.json
replay-120.json
regenerated-120.json
inventory-119.json
marketplace-local120.json
""".split())|snapshot119.check()
def acceptance(root):
    e=root/'evidence'
    r=lambda key:load(e/(key+'-120.json'))
    plugin=root/PLUGIN
    graph=r('graph')
    assert len(graph)==44
    assert all((plugin/'native-releases'/ENG/file).is_file()for file in graph)
    suite=r('suites')
    groups=suite['suite']
    assert suite['passed'] and len(groups)==16 and sum(t['summary']['pass']for t in groups.values())==168
    assert groups['catalog-batch']['summary']['pass']==7 and groups['archive-initial']['summary']['pass']==3
    for name,t in groups.items():
        assert t['ok']and t['summary']['pass']==t['summary']['tests']==len(t['cases'])
        assert t['file']==dig(root/'tests'/(name+'.mjs'))
        assert all(t['summary'][k]==0 for k in ('fail','skipped','cancelled','todo'))
    for key in ['commands','injection','sdk','transition','suites']:assert r(key)['inventory']==NEW,key
    mp=load(e/'marketplace-local120.json')
    assert mp['version']==V and mp['inventory']==NEW and mp['accepted'] and mp['unchanged']and not mp['inference']
    assert mp['files']==mp['checkedAgain']==124 and mp['calls']==26 and mp['sessions']==2
    assert len(mp['steps'])==5 and all(a['ok']and a['values']==[a['expected']]*4 for a in mp['steps'])
    tx=r('transition')
    assert tx['complete'] and [s['action']for s in tx['progress']]==['start','upgrade','idempotence','rollback','candidate']
    assert [s['sourceHash']for s in tx['progress']]==[OLD,NEW,NEW,OLD,NEW]
    assert all(s['registered']==1 and s['verified']==125 for s in tx['progress'])
    sdk=r('sdk')
    assert sdk['approved'] and sdk['policy']=='workspace-read-v1'
    assert set(sdk['tests'])=={'python','node'} and len({v['sha256']for v in sdk['tests'].values()})==1
    for result in sdk['tests'].values():
        assert result['catalog'] and result['bytes']==48640 and result['states']==['completed','failed','unavailable']
    commands=r('commands')
    names={'native-'+s for s in 'find install link mod settings read env edit jobs execution'.split()}
    assert {v['command'][1:]for v in commands['commands']}==names and len(commands['commands'])==10
    assert commands['unchanged']and commands['modelRequests']==0
    for cmd in commands['commands']:
        key=cmd['command'][1:]
        assert cmd['hash']==dig(plugin/'skills'/key/'SKILL.md')
        assert cmd['exclusive']==(key!='native-execution') and re.search('[а-яёА-ЯЁ]',cmd['title'])
    selections=r('injection')
    assert selections['unchanged']and selections['model_requests']==0 and not selections['failures']
    assert len(selections['rows'])==11 and {c['key']for c in selections['rows']}==names|{'baseline'}
    for row in selections['rows']:
        key=row['key']
        if key=='baseline':assert not row['received']
        else:
            assert row['received']==[key]and row['selected']and row['body'][key]['full']
            if key in ('native-find','native-settings'):
                tool='js'if key=='native-find'else 'native_settings'
                assert row['operations']==[dict(call=tool,status='completed')]and 'true'in row['response']
def tasks(root):
    e=root/'evidence'
    r=lambda key:load(e/(key+'-120.json'))
    old=load(e/'inventory-119.json')
    new=load(root/'inventory.json')
    for name in old:
        if '/native-releases/'in name and name.split('/')[-1]not in ('native-package-catalog.mjs','native-package-index.json','native-retained-output.mjs','native-inline-routing.mjs'):
            assert old[name]==new[name.replace(PREVIOUS,ENG)]
    prior=load(e/'catalog-119.json');active=r('catalog')
    assert {k:len(v)for k,v in active.items()}=={'node':337,'bun':337,'python':261,'powershell':8,'program':134}
    def identity(items):return {tuple(s.get(k)for k in ('name','language','version','usage','mode'))for s in items}
    for k,v in active.items():assert identity(v)==identity(prior[k])
    outcomes=[0,0,0,0]
    cases=set()
    for part,name in [('a','scenarios'),('b','other')]:
        f=root/'verification/bench120'/('catalog-'+name+'.json')
        specs=load(f)
        for kind,entries,version in [('control',old,PREVIOUS),('selection',new,ENG)]:
            d=r(kind+'-'+part)
            assert d['input']==dig(f)and d['attempted']==len(d['samples'])==len(specs)
            assert d['module']==entries[f'{PLUGIN}/native-releases/{version}/native-package-catalog.mjs']
            assert sum(i['calls'] for i in d['levels'])==len(specs)
            assert sum(int(q['ok'])for q in d['samples'])==d['passed']
            for prompt,ans in zip(specs,d['samples'],strict=True):
                assert prompt['q']==ans['q']and prompt['expected']==ans['expected']
                expected=ans['expected']
                rank=next((i+1 for i,a in enumerate(ans['answer'])if a in expected),0)
                assert rank==ans['rank']and rank<=3
                if kind=='control':
                    outcomes[0]+=rank>0
                    continue
                cases.add(ans['q'])
                assert ans['ok']
                if expected:
                    assert not ans['invalid']and rank>0
                    outcomes[1]+=1;outcomes[2]+=rank==1
                else:
                    assert ans['invalid']if prompt.get('invalid')else ans['total']==0
                    outcomes[3]+=1
    assert len(cases)==96 and outcomes==[12,83,82,13]
    for key in ('bill','regenerated'):
        test=r(key)
        assert test['version']==V and test['engine']==ENG and test['models']==0 and test['ok']
        assert test['computed']==dict(name='Контактор',row=3,similarity=88.9,units=5,total='8221.30')
        assert test['script']==dig(root/'examples/javascript/bill-cell.js')
        assert test['events']==[['native_js','js','completed']]*4
    sample=r('features')
    assert sample['engine']==ENG and sample['model_turns']==0 and sample['actions']==[['native_js','js','completed']]*2
    assert sample['code']==dig(root/'examples/javascript/spreadsheet-modules.js')
    results=sample['value']['values']
    assert results['price']==42 and results['back']==[['Позиции','Цена'],[5,42]]
    assert results['title']=='Контакторы'and results['css']=='#b44'and results['keyword']and results['number']
    cp=r('catalog-pairs')
    assert cp['selected']==sample['value']['modes']
    assert cp['cases']==[dig(root/'verification/bench120'/('select-'+k+'.js'))for k in ('parallel','batch')]
    proof=r('reader')
    assert proof['html']==report120.verify(root)and proof['source']==dig(root/'tests/report-120.mjs')
    assert proof['ok']and not proof['errors']and not proof['requests']
    assert [i['width']for i in proof['cases']]==[1366,935,390,320]
    assert all(i['planner']and i['commands']==10 and i['frames']==28 and i['stats']==8 for i in proof['cases'])
    replay=r('replay')
    assert replay['ok'] and replay['source']==ENG and replay['model_requests']==0 and len(replay['cases'])==2
    assert proof['sample']==replay['cases'][0]['source']==dig(root/'examples/javascript/select-for-documents.js')
    assert all(len(t['queries'])==3 and t['calls']==[['native_js','js','completed']]for t in replay['cases'])
def verify(root=ROOT):
    if not __debug__:raise ValueError('Run without -O')
    root=Path(root).resolve(strict=True)
    doc=load(root/'evidence/release-120.json')
    assert doc['inventory']==NEW and doc['previous']==OLD and doc['version']==V and doc['engine']==ENG
    for k,items,base in [('files',TRACKED,root),('receipts',RECEIPTS,root/'evidence')]:
        assert set(doc[k])==items
        for name,h in doc[k].items():
            path=base/name
            assert path.resolve()==path and path.is_relative_to(base)and dig(path)==h,name
    assert dig(root/'evidence/release-119.json')=='c2f8551e8e37346f6010a4c26d21cae8620c50fbec693b41c47c54af32e8b52e'
    assert dig(root/'inventory.json')==NEW
    assert all(dig(root/k)==d for k,d in load(root/'inventory.json').items())
    snapshot119.check(root)
    acceptance(root)
    tasks(root)
    bench.report(root)
    print('Native 1.0.20. Проверены 124 файла, 10 навыков, 168 тестов, 96 запросов, 4 среды, 2 клиента, 4 экрана.')
if __name__=='__main__':verify()
