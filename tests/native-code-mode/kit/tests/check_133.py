"""Validate a sealed kit, including all preceding files and proof from the selected build."""
from pathlib import Path
from collections import Counter
import json,hashlib,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot132 as prior
V='1.0.33'
ENG='native-2c9e9445b8026a19'
NEW='24d968f416db553c0241270a472e294511346de58e757462a194efc4722285df'
OLD='cfbc61c7f8c7dc365b49c55770d3cf19b457b9e96788722294ddc48f53c27459'
TRACKED=frozenset("""
README.md docs/commands.md docs/release-1.0.33.md tools/package_release.py
tests/check_release.py tests/check_133.py tests/snapshot132.py
tests/child133.py tests/expanded133.py tests/harness133.py tests/offline133.py
tests/practical133.py tests/real_routes133.py tests/scope133.py tests/stamp_133.py
tests/auto130.py tests/cli_lifecycle130.py tests/first_install131.py tests/formats131.py
tests/real-picks-133.mjs tests/real-intents-133.json
tests/known_packages130.py tests/new_packages130.py tests/bun-imports-133.mjs tests/method-agents-133.mjs
""".split())
RECEIPTS=frozenset("""
inventory-132.json agent-133.json packages-133.json methods-133.json practical-133.json regression-133.json
interface-133.json terra-133.json scope-133.json commands-local133.json injection-local133.json
practical-picks-133.json
marketplace-local133.json routes-local133.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    root=root.resolve()
    e=root/'evidence';t=root/'tests';plugin=root/'plugins/native-code-mode'
    def proof(name):return load(e/(name+'.json'))
    if root!=ROOT:
        for f in ['tests/check_133.py','evidence/release-133.json','evidence/manifest-132.txt']:
            assert dig(root/f)==dig(ROOT/f)
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-132.json')==OLD
    assert load(plugin/'plugin.json')['version']==V==load(plugin/'.codex-plugin/plugin.json')['version']
    catalog=load(root/'inventory.json')
    assert len(catalog)==179 and prior.engine(root)==ENG
    assert all(dig(root/n)==v for n,v in catalog.items())
    engine=plugin/'native-releases'/ENG
    data={p.relative_to(engine).as_posix():dig(p) for p in engine.rglob('*')if p.is_file()and '__pycache__' not in p.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    receipt=proof('release-133')
    assert receipt==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    for name in ('commands','injection','marketplace','routes'):
        r=proof(name+'-local133')
        assert r['inventory']==NEW
        if name=='commands':
            assert len(r['commands'])==22 and r['unchanged'] and not r['modelRequests']
        elif name=='injection':
            assert not r['failures'] and r['unchanged'] and len(r['rows'])==23 and not r['model_requests']
        elif name=='marketplace':
            assert r['files']==r['checkedAgain']==178 and r['unchanged'] and r['accepted'] and r['sessions']==2
            assert len(r['steps'])==5 and all(x['ok']for x in r['steps'])and r['calls']>=20
        else:
            assert r['test']==dig(t/'real_routes133.py') and r['verified'] and r['ranks']==[1]*13 and r['actions']['ref']==['42','63','42']
    m=proof('regression-133')
    assert m['inventory']==NEW and m['passed'] and len(m['suite'])==29
    for name,d in m['suite'].items():
        stats=d['summary']
        assert d['ok']and stats['tests']==stats['pass']==len(d['cases'])and not any(stats[k]for k in ('fail','skipped','todo','cancelled'))
        assert d['file']==dig(t/(name+'.mjs'))
    assert sum(d['summary']['tests']for d in m['suite'].values())==595
    assert m['transaction']==[['start',OLD],['upgrade',NEW],['idempotence',NEW],['rollback',OLD],['candidate',NEW]]
    assert m['stamp']==dict(files=178,upgrade=True,idempotent=True,reverse=True,invalid=3,inconsistentRejected=True,originalUntouched=True)
    child=proof('agent-133')
    assert child['accepted'] and child['unchanged'] and child['inventory']==NEW and child['test']==dig(t/'child133.py')
    assert not child['inference'] and not child['shell'] and all(child['skills'].values())
    assert set(child['agents'])=={'PARENT','A','B'} and len({v['id'] for v in child['agents'].values()})==3
    for k,v in child['agents'].items():
        size=len(child['runtimes'])
        assert v['nodeTested']==('node'in child['runtimes']) and v['successful']==1+2*size
        value=k
        assert Counter(v['methods'])==Counter(['help']+child['runtimes']*2)
        assert v['outputs']==[[V]+[value]*size,[value]*size]
    assert child['calls']==sum(v['successful']for v in child['agents'].values())
    checks=proof('packages-133')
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
    runs=proof('practical-133')
    assert runs['inventory']==NEW and runs['script']==dig(t/'practical133.py')and runs['recipes']==dig(t/'recipes-130.json')
    assert runs['accepted']and runs['workbooksUnchanged']and runs['unchanged']and not runs['inference']and not runs['terminal']
    assert runs['mode']=='preview' and runs['tasks']==dig(t/'real-choice-130.json') and runs['calls']>=27
    assert runs['flow']==(engine/'flow.sha256').read_text('ascii').strip()
    successful={r['case']:(r['key'],r['value'])for r in runs['cases'] if r['ok']}
    recipes=load(t/'recipes-130.json')
    assert len(successful)==len(recipes)==12 and all(successful[n]==(k,want)for n,k,_,_,want in recipes)
    def dig_json_part(v):return hashlib.sha256((json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode('utf8')).hexdigest()
    trial=proof('methods-133')
    assert trial['queries']==dig(t/'tasks-132.json') and trial['test']==dig(t/'expanded133.py')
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
    scope=proof('scope-133')
    h=scope['audit']
    assert h['accepted'] and h['unchanged'] and h['inventory']==NEW and not h['shell'] and h['calls']==6
    old=proof('scope-132')['current']
    new=scope['current']
    assert old['inventory']==OLD and new['inventory']==NEW and new['test']==dig(t/'scope133.py')
    for trace in [old,new]:
        assert trace['statuses']==['failed']*4+['completed']*2
        assert trace['api']==[['native_js','js']]*6 and not trace['shell'] and not trace['inference']
        assert [x['failed']for x in trace['rows']]==[True]*4+[False]*2
    prior_blocks=old['rows'][3]['blocks']
    assert len(prior_blocks)==1 and prior_blocks[0].count('missingName132')==2
    old['rows'][3]['blocks']=[prior_blocks[0].replace('missingName132','missingName133')]
    assert old['rows']==new['rows'] and new['rows'][1]['blocks']==['tools is not defined']
    message=new['rows'][0]['blocks'][0]
    assert 'внешней ячейке Code Mode' in message
    assert 'powershell-yaml' in new['rows'][5]['blocks'][0]
    report=proof('terra-133')
    assert report['inventory']==NEW and report['referenceInventory']==OLD and report['sourceInventory']!=''
    assert report['model']=='gpt-6.1-terra' and report['speed']=='default' and report['effort']=='medium'
    assert report['catalogSchema']==dig(e/'interface-133.json')
    spec=proof('interface-133')
    suffix=' This tool is part of plugin '+chr(96)+'Native'+chr(96)+'.'
    assert spec['description'].endswith(suffix)
    assert dig_json_part(dict(spec,description=spec['description'][:-len(suffix)]))==report['sourceSchema']
    assert not report['replayInference']and report['manualControl']
    pairs=report['pairs']
    assert len(pairs)==len({p['case']for p in pairs})==len({p['decision']for p in pairs})==12
    assert Counter(p['before']for p in pairs)==Counter(help=3,direct=3,none=1,**{'index.search':2,'recipe.search':3})
    assert Counter(p['language']for p in pairs)==dict(node=3,python=3,powershell=3,bun=3)
    assert [p['case']for p in pairs if not p['oldImport']]==['forecast2-skill']
    for p in pairs:
        assert p['now']=='help'and p['actualImport']and p['control']and p['module']and p['export']
        assert (p['language']=='python')==(p['package']!=p['module'])
        assert p['expected']==dict(node='40',bun='31',python='10.0',powershell='17')[p['language']]
        assert all(re.fullmatch('[a-f0-9]{64}',p[k])for k in ['beforeDecision','decision','source','task','replay'])
    direct=report['controls']
    assert len(direct)==4 and all(q['model']==report['model']and q['direct']and q['action']=='code'for q in direct)
    for k,n,passing in [('reference',8,8),('first',8,7),('updatedGuide',4,4)]:
        pins=report['pins'][k]
        assert len(pins)==n and sum(r['accepted']for r in pins)==passing
        assert all(r['accepted']==all(r['checks'].values())for r in pins)
    assert {q['archive']for q in report['pins']['first']}=={q['archive']for q in report['pins']['updatedGuide']}
    picks=proof('practical-picks-133')
    assert picks['source']==dig(t/'real-picks-133.mjs')and picks['inputs']==dig(t/'real-intents-133.json')
    assert picks['inventory']==NEW and picks['old']==OLD and not picks['inference']
    prompts=load(t/'real-intents-133.json')
    assert len(prompts)==29
    for label,tag,count in [('baseline',prior.OLD,19),('current',ENG,29)]:
        batch=picks[label]
        assert batch['engine']==tag and len(batch['rows'])==len(prompts)
        for example,row in zip(prompts,batch['rows']):
            assert example[:2]==[row['query'],row['wanted']]
            assert example[2:]==([row['language']] if 'language'in row else [])
            assert row['ok']==(row['found']in row['wanted'].split('|'))
        assert sum(row['ok']for row in batch['rows'])==batch['matched']==count
    assert [r['found']for r in picks['current']['rows'][:4]]==['scipy','ajv','openpyxl','jmespath']
    print('Подтверждены 1.0.33, 595 программных проверок, 29 запросов подбора и 12 пар решений Terra.')
    return True
if __name__=='__main__':verify()
