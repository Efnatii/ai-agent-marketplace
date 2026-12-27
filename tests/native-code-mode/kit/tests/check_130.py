"""Validate a sealed kit, including all preceding files and proof from the selected build."""
from pathlib import Path
from collections import Counter
from statistics import median
import json,hashlib,re,sys,math
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot129 as prior
V='1.0.30'
ENG='native-37e7d6f78ac2095c'
NEW='3d64b64097f8a3c586d18f71966a3074771cbd0d01798853d8abd8383a395590'
OLD='467cb8652d72b2ef7947bb33efa9a6387c6836197d47d62f095a7871bc0d825f'
TRACKED=frozenset("""
README.md docs/commands.md docs/release-1.0.30.md evidence/inventory-129.json
tools/package_release.py tests/check_release.py tests/check_130.py tests/skills_130.py
tests/roundtrip.py tests/snapshot129.py tests/stamp_130.py tests/real_routes130.py
tests/new_packages130.py tests/known_packages130.py tests/cli_lifecycle130.py
tests/child130.py tests/auto130.py tests/harness130.py tests/helper_boundaries130.py
tests/future-130.mjs tests/selection-130.mjs tests/selection-cases-130.json
tests/selection-variants-130.json tests/selector_bench130.mjs tests/measure_specialist130.py
tests/real-choice-130.json tests/holdout-130.json tests/practical130.py tests/recipes-130.json
""".split())
RECEIPTS=frozenset("""
marketplace-local130.json commands-local130.json injection-local130.json routes-local130.json
host-units-ready130.json agent-130.json interface-130.json choices-130.json packages-130.json
selection-130.json practical-130.json performance-130.json specialists-130.json regression-130.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    root=root.resolve()
    e=root/'evidence';t=root/'tests';plugin=root/'plugins/native-code-mode'
    def proof(name):return load(e/(name+'.json'))
    if root!=ROOT:
        for f in ['tests/check_130.py','evidence/release-130.json','evidence/manifest-129.txt']:
            assert dig(root/f)==dig(ROOT/f)
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-129.json')==OLD
    assert load(plugin/'plugin.json')['version']==V==load(plugin/'.codex-plugin/plugin.json')['version']
    catalog=load(root/'inventory.json')
    assert len(catalog)==177 and prior.engine(root)==ENG
    assert all(dig(root/n)==v for n,v in catalog.items())
    engine=plugin/'native-releases'/ENG
    data={p.relative_to(engine).as_posix():dig(p) for p in engine.rglob('*')if p.is_file()and '__pycache__' not in p.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    receipt=proof('release-130')
    assert receipt==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    for name in ('commands','injection','marketplace','routes'):
        r=proof(name+'-local130')
        assert r['inventory']==NEW
        if name=='commands':
            assert len(r['commands'])==22 and r['unchanged'] and not r['modelRequests']
        elif name=='injection':
            assert not r['failures'] and r['unchanged'] and len(r['rows'])==23 and not r['model_requests']
        elif name=='marketplace':
            assert r['files']==r['checkedAgain']==176 and r['unchanged'] and r['accepted'] and r['sessions']==2
            assert len(r['steps'])==5 and all(x['ok']for x in r['steps'])and r['calls']>=20
        else:
            assert r['test']==dig(t/'real_routes130.py') and r['verified'] and r['ranks']==[1]*13 and r['actions']['ref']==['42','63','42']
    m=proof('regression-130')
    assert m['inventory']==NEW and m['passed'] and len(m['suite'])==25
    for name,d in m['suite'].items():
        stats=d['summary']
        assert d['ok']and stats['tests']==stats['pass']==len(d['cases'])and not any(stats[k]for k in ('fail','skipped','todo','cancelled'))
        assert d['file']==dig(t/(name+'.mjs'))
    assert sum(d['summary']['tests']for d in m['suite'].values())==527
    assert m['transaction']==[['start',OLD],['upgrade',NEW],['idempotence',NEW],['rollback',OLD],['candidate',NEW]]
    assert m['stamp']==dict(files=176,upgrade=True,idempotent=True,reverse=True,invalid=3,inconsistentRejected=True,originalUntouched=True)
    paths=proof('host-units-ready130')
    assert paths['version']==V and paths['layout']==dig(engine/'native-package-layout.mjs')
    assert paths['supervisor']==dig(engine/'native-process-job.exe') and paths['test']==dig(t/'helper_boundaries130.py')
    assert [r['length']for r in paths['rows']]==list(range(246,256))
    assert all(r['after']==[125,True]for r in paths['rows'])and any(not r['prefixed'][1]for r in paths['rows'])
    child=proof('agent-130')
    assert child['accepted'] and child['unchanged'] and child['inventory']==NEW and child['test']==dig(t/'child130.py')
    assert not child['inference'] and not child['shell'] and all(child['skills'].values())
    assert set(child['agents'])=={'PARENT','A','B'} and len({v['id'] for v in child['agents'].values()})==3
    for k,v in child['agents'].items():
        size=len(child['runtimes'])
        assert v['nodeTested']==('node'in child['runtimes']) and v['successful']==1+2*size
        value=k
        assert Counter(v['methods'])==Counter(['help']+child['runtimes']*2)
        assert v['outputs']==[[V]+[value]*size,[value]*size]
    assert child['calls']==sum(v['successful']for v in child['agents'].values())
    checks=proof('packages-130')
    for tag,script in [('auto','auto130.py'),('cli','cli_lifecycle130.py'),('locked','known_packages130.py'),('unknown','new_packages130.py')]:
        part=checks[tag]
        assert part['test']==dig(t/script)and part['harness']==dig(t/'harness130.py')and part['inventory']==NEW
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
    runs=proof('practical-130')
    assert runs['inventory']==NEW and runs['script']==dig(t/'practical130.py')and runs['recipes']==dig(t/'recipes-130.json')
    assert runs['accepted']and runs['workbooksUnchanged']and runs['unchanged']and not runs['inference']and not runs['terminal']
    assert runs['mode']=='preview' and runs['tasks']==dig(t/'real-choice-130.json') and runs['calls']>=27
    assert runs['flow']==(engine/'flow.sha256').read_text('ascii').strip()
    successful={r['case']:(r['key'],r['value'])for r in runs['cases'] if r['ok']}
    recipes=load(t/'recipes-130.json')
    assert len(successful)==len(recipes)==12 and all(successful[n]==(k,want)for n,k,_,_,want in recipes)
    import skills_130
    skills_130.validate(root)
    s=proof('selection-130')
    for group,rev,build in [('original','1.0.29','native-5a894a63a29a009b'),('candidate',V,ENG)]:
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
    for stage in ('initial','retest'):
        results=s[stage]
        assert results['cases']==dig(t/'holdout-130.json')and len(results['answers'])==16
        assert (results['inventory']==NEW)==(stage=='retest')
        assert sum(r['ok']for r in results['answers'])==(16 if stage=='retest'else 13)
        for r,(key,_,lang,want) in zip(results['answers'],load(t/'holdout-130.json')):
            assert key==r['case']
            if stage=='retest':
                assert r['language']==lang and r['ok']
                if want=='new':
                    assert [r['choice'],r['version']]==fresh['warm-'+lang][1:3]
                elif key=='easy':assert r['choice']=='runtime'
                else:assert r['choice'].lower() in want.split('|')
    speed=proof('performance-130')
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
        assert a['version']=='1.0.30-rc.4' and b['version']==V and b['engine']==ENG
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
    bench=proof('specialists-130')
    assert bench['script']==dig(t/'measure_specialist130.py')and not bench['desktop']and not bench['inference']
    assert set(bench['inputs'])=={'typos','small','large'}
    for part in bench['inputs'].values():
        assert len(part['rows'])==20 and len({r['signature']for x in part['rows'] for r in x['results']})==1
        for kind,field in [('cold','process_ns'),('cold','ns'),('warm','ns')]:
            summary=part['summary'][kind+'-'+field]
            samples=[{r['impl']:r[field]/1e6 for r in x['results']}for x in part['rows'] if x['mode']==kind]
            assert len(samples)==10
            for side in ('builtin','library'):
                series=[r[side] for r in samples]
                assert summary[side]==dict(median_ms=round(median(series),6),p90_ms=round(p90(series),6))
            assert summary['wins']==sum(x['library']<x['builtin'] for x in samples)
    return True
if __name__=='__main__':
    verify()
    print('Проверены файлы сборки, версии и исходные результаты испытаний Native 1.0.30.')
