"""Validate a sealed kit, including all preceding files and proof from the selected build."""
from pathlib import Path
from collections import Counter
from statistics import median
import json,hashlib,re,sys,math
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot131 as prior
V='1.0.32'
ENG='native-c1d71a39ec696e2e'
NEW='cfbc61c7f8c7dc365b49c55770d3cf19b457b9e96788722294ddc48f53c27459'
OLD='f60992ab3af1604f44ffba3236d08b8b9c914df97fa730ec5d7b7a85eb5d14e9'
TRACKED=frozenset("""
README.md docs/commands.md docs/release-1.0.32.md evidence/inventory-131.json
tools/package_release.py tests/check_release.py tests/check_132.py tests/snapshot131.py
tests/stamp_132.py tests/real_routes132.py tests/child132.py tests/harness132.py
tests/new_packages130.py tests/known_packages130.py tests/cli_lifecycle130.py tests/auto130.py
tests/first_install131.py tests/approved131.py tests/formats131.py tests/tasks-132.json tests/methods-132.mjs
tests/practical132.py tests/expanded132.py tests/scope132.py
""".split())
RECEIPTS=frozenset("""
marketplace-local132.json commands-local132.json injection-local132.json routes-local132.json
agent-132.json interface-132.json choices-132.json packages-132.json
selection-132.json practical-132.json performance-132.json regression-132.json scope-132.json methods-132.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    root=root.resolve()
    e=root/'evidence';t=root/'tests';plugin=root/'plugins/native-code-mode'
    def proof(name):return load(e/(name+'.json'))
    if root!=ROOT:
        for f in ['tests/check_132.py','evidence/release-132.json','evidence/manifest-131.txt']:
            assert dig(root/f)==dig(ROOT/f)
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-131.json')==OLD
    assert load(plugin/'plugin.json')['version']==V==load(plugin/'.codex-plugin/plugin.json')['version']
    catalog=load(root/'inventory.json')
    assert len(catalog)==177 and prior.engine(root)==ENG
    assert all(dig(root/n)==v for n,v in catalog.items())
    engine=plugin/'native-releases'/ENG
    data={p.relative_to(engine).as_posix():dig(p) for p in engine.rglob('*')if p.is_file()and '__pycache__' not in p.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    receipt=proof('release-132')
    assert receipt==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    for name in ('commands','injection','marketplace','routes'):
        r=proof(name+'-local132')
        assert r['inventory']==NEW
        if name=='commands':
            assert len(r['commands'])==22 and r['unchanged'] and not r['modelRequests']
        elif name=='injection':
            assert not r['failures'] and r['unchanged'] and len(r['rows'])==23 and not r['model_requests']
        elif name=='marketplace':
            assert r['files']==r['checkedAgain']==176 and r['unchanged'] and r['accepted'] and r['sessions']==2
            assert len(r['steps'])==5 and all(x['ok']for x in r['steps'])and r['calls']>=20
        else:
            assert r['test']==dig(t/'real_routes132.py') and r['verified'] and r['ranks']==[1]*13 and r['actions']['ref']==['42','63','42']
    m=proof('regression-132')
    assert m['inventory']==NEW and m['passed'] and len(m['suite'])==27
    for name,d in m['suite'].items():
        stats=d['summary']
        assert d['ok']and stats['tests']==stats['pass']==len(d['cases'])and not any(stats[k]for k in ('fail','skipped','todo','cancelled'))
        assert d['file']==dig(t/(name+'.mjs'))
    assert sum(d['summary']['tests']for d in m['suite'].values())==575
    assert m['transaction']==[['start',OLD],['upgrade',NEW],['idempotence',NEW],['rollback',OLD],['candidate',NEW]]
    assert m['stamp']==dict(files=176,upgrade=True,idempotent=True,reverse=True,invalid=3,inconsistentRejected=True,originalUntouched=True)
    child=proof('agent-132')
    assert child['accepted'] and child['unchanged'] and child['inventory']==NEW and child['test']==dig(t/'child132.py')
    assert not child['inference'] and not child['shell'] and all(child['skills'].values())
    assert set(child['agents'])=={'PARENT','A','B'} and len({v['id'] for v in child['agents'].values()})==3
    for k,v in child['agents'].items():
        size=len(child['runtimes'])
        assert v['nodeTested']==('node'in child['runtimes']) and v['successful']==1+2*size
        value=k
        assert Counter(v['methods'])==Counter(['help']+child['runtimes']*2)
        assert v['outputs']==[[V]+[value]*size,[value]*size]
    assert child['calls']==sum(v['successful']for v in child['agents'].values())
    checks=proof('packages-132')
    for tag,script in [('auto','auto130.py'),('cli','cli_lifecycle130.py'),('locked','known_packages130.py'),('unknown','new_packages130.py'),
            ('before','first_install131.py'),('after','first_install131.py'),('formats','formats131.py')]:
        part=checks[tag]
        assert part['test']==dig(t/script)and part['harness']==dig(t/'harness132.py')and part['inventory']==NEW
        assert part['accepted']and part['unchanged']and not part['shell'] and not part['inference']
        assert all(r['ok'] and r['observed']==r['want']for r in part['rows'])
        assert len({r['key'] for r in part['rows']})==len(part['rows'])
        assert sum(c['verifiedTitles']for c in part['connections'])==part['calls']
    fresh={v['key']:v['observed']for v in checks['unknown']['rows']}
    assert fresh['branches']==4 and [v[1]for v in fresh['dispatch']]==['40','31','10.0','17']
    assert fresh['before']==[None]*4 and len(fresh['model-lookups'])==7
    for lang in ('node','bun','python','powershell'):
        assert fresh['desktop-'+lang]==fresh['warm-'+lang]==fresh['reconnected-'+lang]
    cli={v['key']:v['observed']for v in checks['cli']['rows']}
    assert cli['removed']==cli['reopened']==[None,None] and cli['result-2.0.0']==[72,2]
    assert len(checks['locked']['distributions'])>=4
    assert set(checks)=={'before','after','auto','cli','locked','unknown','formats'}
    assert sum(p['calls']for p in checks.values())==185 and sum(len(p['rows']) for p in checks.values())==104
    assert checks['locked']['approvalTest']==dig(t/'approved131.py')
    assert checks['before']['actionInputs']==checks['after']['actionInputs']==dig(t/'first-actions-131.json')
    before,locked,after,formats=({r['key']:r['observed']for r in checks[tag]['rows']}
        for tag in ['before','locked','after','formats'])
    assert before['manager-content']==checks['locked']['manager']==dig(plugin/'packages/native/packages.mjs')
    assert before['queries-before-install']==9 and after['queries-after-install']==5
    assert locked['wrong-bytes-blocked']==['install',False,True] and locked['no-launch-for-mismatch']==0
    assert locked['matching-helper']==[V,(engine/'flow.sha256').read_text('ascii').strip()]
    used=after['use-installed-without-another-install']
    assert len(used)==5 and set(formats['installed'])=={'node','bun','powershell','python'}
    for lang,package in [('python','openpyxl'),('powershell','ImportExcel'),('node','papaparse'),('bun','decimal.js')]:
        entry=before['proposal-'+lang]
        version=formats['installed'][lang]
        assert entry[1:4]==[package,lang,version]and entry[4].startswith(('sha256:','sha512-'))
        assert locked['manager-runs-'+lang]==1 and locked['lock-cleared-'+lang] is False
        assert locked['ready-'+lang]==[lang,package,version,True,False]
        for op in ('imports','reuse'):
            assert locked['fresh-'+op+'-'+lang]==locked['reconnected-'+op+'-'+lang]
        assert used.count([lang,package,version])==(2 if lang=='powershell' else 1)
    assert (formats['openpyxl'],formats['ImportExcel'],formats['papaparse'])==('40','300','3')
    assert formats['decimal.js']=='152415787532388365.951349658319463501 152415787532388365.95'
    runs=proof('practical-132')
    assert runs['inventory']==NEW and runs['script']==dig(t/'practical132.py')and runs['recipes']==dig(t/'recipes-130.json')
    assert runs['accepted']and runs['workbooksUnchanged']and runs['unchanged']and not runs['inference']and not runs['terminal']
    assert runs['mode']=='preview' and runs['tasks']==dig(t/'real-choice-130.json') and runs['calls']>=27
    assert runs['flow']==(engine/'flow.sha256').read_text('ascii').strip()
    successful={r['case']:(r['key'],r['value'])for r in runs['cases'] if r['ok']}
    recipes=load(t/'recipes-130.json')
    assert len(successful)==len(recipes)==12 and all(successful[n]==(k,want)for n,k,_,_,want in recipes)
    def dig_json_part(v):return hashlib.sha256((json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode('utf8')).hexdigest()
    # A previous model trace is admissible only as history. Bind all reused bytes.
    choice=proof('choices-132')
    assert choice['inference']is False and choice['inventory']==NEW and choice['sourceInventory']==OLD
    saved=proof('choices-131')
    assert dig(e/'choices-131.json')==choice['source'] and saved['inventory']==OLD
    assert choice['schema']==saved['schema']==dig(e/'interface-131.json')==dig(e/'interface-132.json')
    assert choice['managerMessages']==saved['managerMessages']
    assert choice['skills']=={n:dig(plugin/'skills'/n/'SKILL.md')for n in ('native-execution','native-install')}
    assert choice['skills']['native-execution']==saved['skill']
    historical=prior.previous(root)
    assert all(historical['plugins/native-code-mode/skills/'+name+'/SKILL.md']==sig for name,sig in choice['skills'].items())
    methods=proof('methods-132')
    trial=methods['current']
    before=methods['original']
    assert before['inventory']==OLD and before['stage']=='task'and before['modelCodeEvaluated']is False
    assert len(before['data'])==4 and all(not r['matched'] and not r['calls'] and r['searches']==1 for r in before['data'])
    assert [v[1] for v in methods['baseline']]==m['suite']['methods-132']['cases']
    assert sum(r[0]for r in methods['baseline'])==13 and len(methods['baseline'])==25
    assert trial['queries']==dig(t/'tasks-132.json') and trial['test']==dig(t/'expanded132.py')
    assert trial['source']==dig_json_part(checks['unknown']) and trial['calls']>=18
    assert trial['accepted']and trial['unchanged']and trial['inventory']==NEW and not trial['shell']and not trial['inference']
    assert all(r['ok'] and r['observed']==r['want'] for r in trial['rows'])
    outputs={v['key']:v['observed']for v in trial['rows']}
    assert len(outputs)==6 and sum(c['verifiedTitles']for c in trial['connections'])==trial['calls']
    for key,explicit in [('explicit',True),('implicit',False)]:
        questions=[v for v in load(t/'tasks-132.json') if v['languageSpecified'] is explicit]
        assert len(questions)==outputs['calls-'+key]==4
        assert outputs['search-'+key]==sorted(r['query']for r in questions)
        assert outputs['computed-'+key]==fresh['dispatch']
        for r,(choice_key,value)in zip(questions,outputs['computed-'+key]):
            lang=r['lang']
            assert choice_key==lang+'/'+fresh['warm-'+lang][1] and float(value)==r['expected']
    scope=proof('scope-132')
    h=scope['audit']
    assert h['accepted'] and h['unchanged'] and h['inventory']==NEW and not h['shell'] and h['calls']==6
    old,new=(scope[k]for k in ('original','current'))
    assert old['inventory']==OLD and new['inventory']==NEW and new['test']==dig(t/'scope132.py')
    for trace in [old,new]:
        assert trace['statuses']==['failed']*4+['completed']*2
        assert trace['api']==[['native_js','js']]*6 and not trace['shell'] and not trace['inference']
        assert [x['failed']for x in trace['rows']]==[True]*4+[False]*2
    assert old['rows'][1:5]==new['rows'][1:5] and new['rows'][1]['blocks']==['tools is not defined']
    message=new['rows'][0]['blocks'][0]
    assert message.startswith(old['rows'][0]['blocks'][0])and 'внешней ячейке Code Mode' in message
    assert 'powershell-yaml' in new['rows'][5]['blocks'][0]
    s=proof('selection-132')
    for group,rev,build in [('original','1.0.31','native-984869f43ddc2d38'),('candidate',V,ENG)]:
        assert len(s[group])==2
        for entry,name in zip(s[group],['selection-cases-130.json','selection-variants-130.json']):
            cases=load(t/name)
            assert (entry['version'],entry['engine'],entry['sha'])==(rev,build,dig(t/name))
            rows=entry['records']
            assert len(cases)==len(rows)
            for r,(query,want,*lang) in zip(rows,cases):
                assert r['query']==query and r['want']==want and r.get('lang')==next(iter(lang),None)
                def good(label,actual):
                    return label in want.split() and (not any(lang) or lang[0]==actual)
                assert r['ok']==good(r['got'],r.get('language'))
                assert ('packages' in r)==(not re.fullmatch(r'@[a-z_]+(?:\.[a-z_]+)?',want))
                if 'packages' in r:
                    hits=[good(*reversed(p.split('/',1)))for p in r['packages']]
                    assert r['top1']==bool(hits and hits[0]) and r['top3']==any(hits)
                if group=='candidate':
                    assert r['ok'] and r.get('top1',True)
            assert entry['summary']==dict(tasks=len(rows),libraries=sum('packages'in r for r in rows),
                help=sum(r['ok']for r in rows),top1=sum(r.get('top1',False)for r in rows),top3=sum(r.get('top3',False)for r in rows))
    speed=proof('performance-132')
    assert not speed['desktop'] and not speed['inference'] and speed['script']==dig(t/'selector_bench130.mjs')
    tasks=[row for row in load(t/'selection-cases-130.json') if not re.match(r'^@[a-zA-Z_]+(?:\.|$)',row[1])]
    assert speed['cases']==hashlib.sha256(json.dumps(tasks,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    assert len(tasks)==speed['count']==45
    pairs=speed['pairs']
    assert len(pairs)==20 and Counter((x['kind'],tuple(x['order'])) for x in pairs)==Counter(
        {(kind,order):5 for kind in ('warm','fresh')for order in [(1,0),(0,1)]})
    for i,p in enumerate(pairs):
        a,b=p['results']
        assert p['i']==i and p['order']==[i%2,1-i%2] and a['digest']==b['digest']
        assert a['version']=='1.0.31' and a['engine']=='native-984869f43ddc2d38' and b['version']==V and b['engine']==ENG
        assert all(z['ms']>0 and z['kind']==p['kind'] and len(z['times'])==45 for z in (a,b))
    def p90(a):return sorted(a)[math.ceil(.9*len(a))-1]
    def metrics(rows,out):
        durations=[[z['results'][side]['ms'] for z in rows] for side in range(2)]
        assert out['medians_ms']==list(map(median,durations)) and out['p90_ms']==list(map(p90,durations))
        changes=[1-b/a for a,b in zip(*durations)]
        assert math.isclose(median(changes),out['pairedMedian'])
        if 'wins'in out:assert sum(x>0 for x in changes)==out['wins']
    metrics(pairs,speed['summary'])
    for o in speed['summary']['byStart']:
        metrics([x for x in pairs if x['kind']==o['kind']],o)
    return True
if __name__=='__main__':
    verify()
    print('Проверены файлы сборки, версии и исходные результаты испытаний Native 1.0.32.')
