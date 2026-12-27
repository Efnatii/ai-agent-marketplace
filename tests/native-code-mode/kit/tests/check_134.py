"""Validate a sealed kit, including all preceding files and proof from the selected build."""
from pathlib import Path
from collections import Counter
import json,hashlib,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot133 as prior
V='1.0.34'
ENG='native-a7351434cce981ca'
NEW='cade1b9960d74ed2b8b7989119717ffcf20816533ef4ec41b37092a3497b4084'
OLD='24d968f416db553c0241270a472e294511346de58e757462a194efc4722285df'
TRACKED=frozenset("""
README.md docs/release-1.0.34.md tools/package_release.py
tests/check_release.py tests/check_134.py tests/snapshot133.py tests/harness133.py
tests/child134.py tests/scope134.py tests/real_routes134.py tests/stamp_134.py
tests/selection-134.mjs tests/selection-bench-134.mjs
tests/decimal-queries-134.json tests/real-intents-133.json
""".split())
RECEIPTS=frozenset("""
inventory-133.json agent-134.json manager-134.json packages-134.json methods-134.json regression-134.json
visual-134.json selection-134.json selection-bench-134.json scope-134.json
commands-local134.json injection-local134.json marketplace-local134.json routes-local134.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    root=root.resolve()
    e=root/'evidence';t=root/'tests';plugin=root/'plugins/native-code-mode'
    def proof(name):return load(e/(name+'.json'))
    if root!=ROOT:
        for f in ['tests/check_134.py','evidence/release-134.json','evidence/manifest-133.txt']:
            assert dig(root/f)==dig(ROOT/f)
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-133.json')==OLD
    assert load(plugin/'plugin.json')['version']==V==load(plugin/'.codex-plugin/plugin.json')['version']
    catalog=load(root/'inventory.json')
    assert len(catalog)==179 and prior.engine(root)==ENG
    assert all(dig(root/n)==v for n,v in catalog.items())
    engine=plugin/'native-releases'/ENG
    data={p.relative_to(engine).as_posix():dig(p) for p in engine.rglob('*')if p.is_file()and '__pycache__' not in p.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    receipt=proof('release-134')
    assert receipt==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    for name in ('commands','injection','marketplace','routes'):
        r=proof(name+'-local134')
        assert r['inventory']==NEW
        if name=='commands':
            assert len(r['commands'])==22 and r['unchanged'] and not r['modelRequests']
        elif name=='injection':
            assert not r['failures'] and r['unchanged'] and len(r['rows'])==23 and not r['model_requests']
        elif name=='marketplace':
            assert r['files']==r['checkedAgain']==178 and r['unchanged'] and r['accepted'] and r['sessions']==2
            assert len(r['steps'])==5 and all(x['ok']for x in r['steps'])and r['calls']>=20
        else:
            assert r['test']==dig(t/'real_routes134.py') and r['verified'] and r['ranks']==[1]*13 and r['actions']['ref']==['42','63','42']
    m=proof('regression-134')
    assert m['inventory']==NEW and m['passed'] and len(m['suite'])==30
    for name,d in m['suite'].items():
        stats=d['summary']
        assert d['ok']and stats['tests']==stats['pass']==len(d['cases'])and not any(stats[k]for k in ('fail','skipped','todo','cancelled'))
        assert d['file']==dig(t/(name+'.mjs'))
    assert sum(d['summary']['tests']for d in m['suite'].values())==607
    assert m['transaction']==[['start',OLD],['upgrade',NEW],['idempotence',NEW],['rollback',OLD],['candidate',NEW]]
    assert m['stamp']==dict(files=178,upgrade=True,idempotent=True,reverse=True,invalid=3,inconsistentRejected=True,originalUntouched=True)
    child=proof('agent-134')
    assert child['accepted'] and child['unchanged'] and child['inventory']==NEW and child['test']==dig(t/'child134.py')
    assert not child['inference'] and not child['shell'] and all(child['skills'].values())
    assert set(child['agents'])=={'PARENT','A','B'} and len({v['id'] for v in child['agents'].values()})==3
    for k,v in child['agents'].items():
        size=len(child['runtimes'])
        assert v['nodeTested']==('node'in child['runtimes']) and v['successful']==1+2*size
        value=k
        assert Counter(v['methods'])==Counter(['help']+child['runtimes']*2)
        assert v['outputs']==[[V]+[value]*size,[value]*size]
    assert child['calls']==sum(v['successful']for v in child['agents'].values())
    checks=proof('packages-134')
    for tag,script in [('auto','auto130.py'),('cli','cli_lifecycle130.py'),('locked','known_packages130.py'),('unknown','new_packages130.py'),
            ('before','first_install131.py'),('after','first_install131.py'),('formats','formats131.py')]:
        part=checks[tag]
        assert part['test']==dig(t/script)and part['harness']==dig(t/'harness133.py')and part['inventory']==NEW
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
    # Only waits vary with start-up time. Pin the useful work and verify each poll against its origin.
    assert sum(len(p['rows']) for p in checks.values())==104
    for tag,count in dict(auto=14,cli=16,locked=78,unknown=54,before=9,after=5,formats=8).items():
        calls=waits=0
        for conn in checks[tag]['connections']:
            for cell in conn['cells']:
                action=None
                for step in cell['steps']:
                    if step['route']!='job_id':
                        action=step['title']
                        calls+=1
                        continue
                    assert action and step['status']=='completed'
                    assert step['title'] in ('Дождаться · '+action,'Дождаться результата · '+action)
                    waits+=1
        assert calls==count and calls+waits==checks[tag]['calls'],(tag,calls,waits)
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
    mod=proof('methods-134')
    assert mod['inventory']==NEW and mod['test']==dig(t/'expanded133.py') and mod['calls']==18
    for log in (mod,proof('scope-134')):
        assert log['accepted']and log['unchanged']and not log['inference']and not log['shell'] and log['inventory']==NEW
        assert all(q['ok']and q['want']==q['observed']for q in log['rows'])
    generated={r['key']:r['observed']for r in mod['rows']}
    assert set(generated)=={kind+'-'+mode for kind in ['computed','calls','search']for mode in ['explicit','implicit']}
    assert generated['computed-implicit']==generated['computed-explicit']
    assert [v[1]for v in generated['computed-implicit']]==['40','31','10.0','17']
    assert generated['calls-implicit']==generated['calls-explicit']==4
    scope=proof('scope-134')
    assert scope['calls']==6 and [r['key']for r in scope['rows']]==['error-shape','hint-present']
    manager=proof('manager-134')
    assert len(manager)==4
    for item in manager:
        lang={'round':'bun','csv':'node','cells':'powershell','books':'python'}[item['case']]
        assert all(k in item['reply']for k in [lang,'script_path','Native/packages.mjs','isolated','add'])
    bench=proof('selection-bench-134')
    assert bench['previous']==OLD and bench['inventory']==NEW and bench['test']==dig(t/'selection-bench-134.mjs')
    paths=[t/'real-intents-133.json',t/'decimal-queries-134.json']
    assert bench['fixtures']==list(map(dig,paths))
    prompts=load(paths[0])+load(paths[1])
    assert len(prompts)==bench['inputRows']==41 and bench['order']=='AB-BA'
    assert not bench['inference'] and not bench['desktop']and bench['pairs']==20 and bench['timeouts']==0
    assert bench['sameBaseline']==list(range(29))and bench['previousNames'][:29]==bench['names'][:29]
    for key,correct in [('names',41),('previousNames',33)]:
        assert len(bench[key])==41 and sum(a in row[1].split('|')for a,row in zip(bench[key],prompts))==correct
    import math,statistics
    for metric in bench['metrics'].values():
        assert len(metric['pairs'])==20 and all(len(p)==2 and all(math.isfinite(x)and x>0 for x in p)for p in metric['pairs'])
        for name,sample in zip(('old','new'),zip(*metric['pairs'])):
            assert abs(statistics.median(sample)-metric[name+'Median'])<1e-6
            assert abs(statistics.quantiles(sample,n=10,method='inclusive')[-1]-metric[name+'P90'])<1e-6
        assert len(metric['interval'])==2 and metric['interval'][0]<=metric['interval'][1]
        assert abs(metric['gain']-100*(1-metric['newMedian']/metric['oldMedian']))<1e-6
    picks=proof('selection-134')
    assert picks['inventory']==NEW and len(picks['archives'])==5 and len(picks['inputs'])==4
    assert picks['model']==dict(model='gpt-6.1-terra',provider='openai',serviceTier='default',reasoning='medium',
        approval='never',sandbox='workspaceWrite',fallback=False,ephemeral=True,catalogIsolated=True,toolsReplaced=False)
    def confirm(case,d,signature):
        assert d['input']==picks['inputs'][case]and d['inventory']==signature and d['verified']and d['terminal']==0
        assert d['detectedBefore']==[] and d['detectedAfter']==[d['version']]
        assert d['executedResults'] and all(re.fullmatch('[a-f0-9]{64}',z)for z in [d['sha256'],d['answer'],*d['executedResults']])
        assert d['calls']>d['failed']>=0 and 0<=d['usage']['cachedInputTokens']<=d['usage']['inputTokens']
        assert set(d['archives'])<=set(picks['archives'])
    for v,sig,totals in [('1.0.33',OLD,[46,6,4]),(V,NEW,[36,1,3])]:
        group=picks['releases'][v]
        assert set(group)=={'money','csv','book','sheets'}
        assert [sum(r[k]for r in group.values())for k in ['calls','failed','helpFirst']]==totals
        assert {r['language']:r['version'] for r in group.values()}==formats['installed']
        for case,d in group.items():
            confirm(case,d,sig)
            assert d['archives']
    diag=picks['diagnostics']
    assert set(diag)=={'rule','manager','format','sequential'}
    for trial,d in diag.items():confirm('book',d,NEW)
    final=diag['sequential']
    assert final['helpFirst'] and final['failed']==0 and final['calls']==8
    assert [name.split('-')[0]for name in final['archives']]==['et_xmlfile','openpyxl']
    ui=proof('visual-134')
    assert ui['inventory']==NEW and ui['loopback']and not ui['inference']
    old,new=ui['failure']['1.0.33'],ui['failure'][V]
    assert old['app']==new['app']and old['engine']==prior.OLD and new['engine']==ENG
    assert old['exit']==new['exit']==1 and old['markdownFence']and not new['markdownFence']
    assert {r['language']:r['token'] for r in ui['tabs']}==dict(cell='tools.',bun='11',python='AB',node='QF1, QF2',powershell='Э7')
    assert all(r['visible']==1 for r in ui['tabs'])
    for row in [old,new,*ui['tabs']]:
        assert row['emptyEditor']and row['dpr']==1.25 and row['overflow']==0 and row['size']==[1600,830]
        assert all(re.fullmatch('[a-f0-9]{64}',row[k])for k in ('sha256','snapshot'))
    print('Подтверждены 1.0.34, 607 программных проверок, 41 запрос подбора, 4 пары Terra и 5 вкладок на 125 %.')
    return True
if __name__=='__main__':verify()
