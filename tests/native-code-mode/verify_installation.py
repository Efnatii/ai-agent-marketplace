"""Offline verification of earlier installations and the 1.0.11 distribution."""
from pathlib import Path
import hashlib, json, math, statistics
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
KIT=HERE/'kit'
RECEIPT='a0c28b225374df36bfe6adae879d58f75c3f1692b100398cfb7c10defb2eb04e'
def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
def get(f):
    return json.loads(f.read_bytes())
def check(version,number,receipt_sha,archive):
    latest=number==110
    count=83 if latest else 77
    screens=363 if latest else 232
    languages=['node','python','powershell','bun'] if latest else ['python','powershell','bun']
    if not __debug__:raise SystemExit('Нужна проверка без -O.')
    receipt=HERE/f'installation-{version}.json'
    assert sha(receipt)==receipt_sha
    r=get(receipt)
    inventory=KIT/f'evidence/inventory-{number}.json'
    files=get(inventory)
    pkg={k:h for k,h in files.items()if k.startswith('plugins/')}
    assert len(pkg)==r['files']==count
    current={k:h for k,h in get(KIT/'inventory.json').items() if k.startswith('plugins/')}
    active=get(KIT/'evidence/release-110.json')
    assert active['inventory' if latest else 'previous']==r['inventory'] and active['inventory']==sha(KIT/'evidence/inventory-110.json')
    assert sha(KIT/'inventory.json')=='ca09531572f1ae2efe3b77a968ffb832deed0a9d72a337b2f79d2ff814f3cabd'
    assert len(current)==85 and all(sha(REPO/k)==v for k,v in current.items())
    index=get(REPO/'.agents/plugins/marketplace.json')
    entry,=[x for x in index['plugins']if x['name']=='native-code-mode']
    assert entry['source']==dict(source='local',path='./plugins/native-code-mode')
    live=r['marketplace']
    assert r['accepted'] and r['version']==live['version']==version
    assert sha(inventory)==r['inventory']==live['inventory']
    assert r['active']==get(KIT/f'evidence/release-{number}.json')['engine']
    assert r['earlier']==get(KIT/f'evidence/release-{number-1}.json')['engine']
    assert r['views']==get(KIT/f'evidence/live-hosts-{number}.json')['calls'][2]['views']
    assert r['archive']==archive
    assert live['accepted']and live['source']=='Efnatii/ai-agent-marketplace' and live['catalog']==index['name']
    assert live['checkedAgain']==live['files']==count and live['sessions']==2 and live['calls']==26
    assert live['test']==sha(KIT/'tests/marketplace_install.py') and live['unchanged'] and not live['inference']
    assert [v['expected'] for v in live['steps']]==['A1','A2','B1','A2','B2']
    assert all(v['ok']and v['values']==[v['expected']]*4 for v in live['steps'])
    assert r['policyPreserved'] and r['otherSchemasPreserved' if latest else 'schemasPreserved'] and r['retained'] and r['backupVerified'] and r['backups']==80
    assert r['flags']['code_mode'] and r['flags']['code_mode_only'] and r['approvalsGranted']==0
    flow=r['installation']
    session=r['connected']
    assert not session['inference'] and not flow['inference'] and not flow['granted'] and not session['grants']
    assert flow['model']==session['model']=='openrouter/openrouter-free' and flow['speed']=='standard'
    assert session['skill']==pkg['plugins/native-code-mode/skills/native-execution/SKILL.md']
    ops=flow['runtimeCalls']
    assert len(ops)==12
    for phase in range(3):
        group=[v for v in ops if v['phase']==phase]
        assert len(group)==4 and all(s['ok']and s['exit']in (0,None)for s in group)
        for lang,ext in [('node','mjs'),('python','py'),('powershell','ps1'),('bun','ts')]:
            v,=[x for x in group if x['language']==lang]
            assert v['sample']==['42','49',f'{ext} 17 тест 42 a+b&c'][phase]
    assert session['unchanged'] and session['linked'] and session['guardian']
    assert session['languages']==languages
    assert r['roles']==['new','child','continued'] and r['childCalls']==(11 if latest else 9) and r['testThreadsArchived']==2
    assert [v['expected']for v in session['tests']]==['ROOT1','CHILD1','CHILD2','ROOT2']
    assert all(v['ok'] and v['values']==[v['expected']]*len(languages) for v in session['tests'])
    typing=r['typing']
    assert typing['activeDesktopUnchanged'] and typing['userFocusUnchanged']
    assert all(s['visible']==1 and s['cleared']for s in typing['events'])
    for n in (1,280):
        vals=sorted(t for visit in typing['events']if visit['count']==n for t in visit['frames'])
        assert len(vals)==66 and min(vals)>=0
        assert typing['summary'][str(n)]['frame']==dict(median=round(statistics.median(vals),2),
                  p90=round(vals[math.ceil(.9*len(vals))-1],2),max=round(max(vals),2))
    assert {(w['width'],w['count'])for w in r['gallery']['widths']}=={(1280,screens),(768,screens),(393,screens)}
    states=r['measured']['groups']
    assert sorted(sum(states.values(),[]))==r['measured']['ordered']==list(range(1,84))
    assert [len(states[k])for k in ['ok','edge','mixed']]==([70,12,1] if latest else [64,18,1])
    return r


def verify_latest(r):
    from runpy import run_path
    assert r['github']=='a8e33711f51aee29d1b101bc5d1ff831783c0ffa'
    assert r['nativeAdded']==['if_version','load_values','save_as','session_id','values']
    assert r['localBundle']['clean'] and r['localBundle']['exit']==0
    assert r['guide']['guide']==sha(REPO/'docs/native-code-mode/sessions-1.0.10.md')
    assert r['guide']['ok'] and r['guide']['inventory']==r['inventory']
    assert r['guide']['checks']==[dict(value=42,fromResume=seen,tools=4) for seen in (False,True)]
    transfer=r['transfer']
    assert transfer['cells']==8 and transfer['calls']==11 and transfer['keys']==7
    assert transfer['bytesIntact'] and transfer['reuse'] and min(transfer['powershellFilesOverlapMs'])>0
    ctx=r['exchangeRoles']
    assert ctx['guideActive'] and ctx['skill']==r['connected']['skill'] and ctx['unchangedSchemas']
    assert ctx['sessions']==r['roles'] and ctx['childCalls']==9 and ctx['grants']==0
    assert all(t['ok'] for t in ctx['tests'])
    for t,party in zip(ctx['tests'][-2:],('CHILD','ROOT'),strict=True):
        v=t['value']
        assert v['confirmed']==party+'3' and v['codeMode']['owner']==party+'1'
        assert v['updated']>v['version'] and v['values']==[party+'2']*2
    cat=r['catalog']
    assert cat['declared']==r['declared']==cat['callable']+cat['uiOnly']+cat['callbacks']
    assert cat['unmapped']==0 and [v['role']for v in cat['probes']]==r['roles']
    assert all(v['count']==cat['callable'] and len(v['called'])==2 and all(v['called'].values()) for v in cat['probes'])
    assert r['panels']['historyCycles']==97
    panel=r['panels']['chromium']
    assert [v['activeError'] for v in panel['cancel']['cases']]==[False,True,False]
    assert [v['activeError'] for v in panel['errors']['cases']]==[False,True,True,True,True]
    assert panel['errors']['forwarded']==1 and panel['errors']['observed']==[1,2,3,4]
    assert all(v['emptyErrors']==0 for v in panel['errors']['cases'][1:])
    assert set(r['kns']['selection']['selected'])=={'kompas3d_search_sdk','kompas3d_search_catalog'}
    assert r['kns']['pages']==6 and r['kns']['overlapMs']>0 and r['kns']['done']
    assert set(r['final'])=={'kns','e7'}
    for case,rec in r['final'].items():
        assert rec['passed'] and rec['correct'] and rec['accepted'] and rec['returned']
        t=rec['endpoint']
        assert rec['turnMs']>=t['totalMs']>=t['headersMs']>0
        assert t['route']=='openrouter/free' and t['http']==200 and t['model'].endswith(':free')
        assert t['usage']['cost']==0 and t['usage']['total_tokens']==t['usage']['prompt_tokens']+t['usage']['completion_tokens']
        assert len(rec['operations'])=={'kns':4,'e7':11}[case]
    data=HERE/'evidence/paired-110.json'
    stats=HERE/'evidence/summary-paired-110.json'
    recompute=HERE/'verification/compare_native.py'
    s=get(stats)
    assert sha(data)==r['receipts']['paired']==s['source'] and sha(stats)==r['receipts']['summary']
    assert sha(recompute)==s['script']
    result=run_path(str(recompute))['validate'](get(data))
    assert all(s[k]==v for k,v in result.items())
    assert (s['turns'],s['realMcpCalls'],s['knsOverlaps'])==(100,820,40)


def verify_transfers(record):
    receipt = HERE / 'evidence/exchange-110-installed.json'
    assert sha(receipt) == '0dde78f2ea32c5e0ba752b752cb2ceae999dda5b9aa1718007e23b5f616f798d'
    evidence = get(receipt)
    matrix = evidence['matrix']
    assert matrix['driver'] == sha(HERE / 'verification/verify_exchange_110.source')
    prior = get(KIT / 'evidence/inventory-110.json')
    assert matrix['entry'] == prior['plugins/native-code-mode/agent.mjs']
    assert matrix['inventory'] == record['inventory']
    assert matrix['ok'] and matrix['model'] is None and not matrix['failures']
    rows = {case['name']: case for case in matrix['cases']}
    assert len(rows) == len(matrix['cases']) == 34
    assert all(c['passed'] and not c.get('issues') for c in rows.values())
    for label in 'zero zero_bytes empty_list empty_map one_null empty_string null false nested wide'.split():
        assert rows['publish ' + label]['results'] == [True] * 4
        assert rows['read ' + label]['results'] == str([True] * 4)
    assert rows['all directions']['passed']
    assert rows['all directions equality']['results'] == str([[True] * 4] * 4)
    langs = ['python', 'powershell', 'node', 'bun']
    winners = set()
    for index in range(6):
        race = rows[f'one writer {index}']
        assert race['order'] == [langs[(index + i) % 4] for i in range(4)]
        assert len(race['winners']) == 1 and race['errors'] == 3
        assert race['languages'] == [langs[race['winners'][0]]]
        assert rows[f'winning version {index}']['passed']
        winners.update(race['languages'])
    assert sorted(winners) == matrix['winners'] == sorted(langs)

    plain, guided = evidence['requests']
    assert plain['skill'] is None and guided['skill']['source'] == record['connected']['skill']
    assert plain['schema'] == guided['schema']
    skill = HERE/'verification/skill-110.source'
    assert sha(skill) == prior['plugins/native-code-mode/skills/native-execution/SKILL.md']
    lines = skill.read_text(encoding='utf-8-sig').splitlines()
    excerpt = '\n'.join(lines[i - 1] for i in guided['skill']['lines'])
    assert hashlib.sha256(excerpt.encode()).hexdigest() == guided['skill']['hash']
    stages = ['inputs', 'increment', 'typed', 'final']
    for batch, chosen in ((plain, 'final'), (guided, 'typed')):
        assert not batch['accepted']
        assert [step['phase'] for step in batch['checks']] == stages
        for step in batch['checks']:
            assert step['live'] and step['executed'] == step['selected'] == (step['phase'] == chosen)
    attempts = evidence['plans']
    records = plain['checks'] + guided['checks'] + attempts
    assert len({entry.get('proof') or entry['source'] for entry in records}) == len(records) == 11
    for entry in records:
        assert entry['route'] == 'openrouter/free' and entry['service'] == 'standard'
        assert entry['http'] == 200 and entry['model'].endswith(':free')
        usage = entry['usage']
        assert usage['cost'] == 0 and usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens']
    assert [plan['accepted'] for plan in attempts] == [False, False, True]
    last = attempts[-1]
    old = evidence['beforeTitleFix']
    assert old['source'] == last['source'] and not old['accepted']
    assert [entry['match'] for entry in old['checks']] == [True, False, False, True]
    assert last['checks'] == [dict(phase=s, match=True) for s in stages]
    run = evidence['execution']
    assert run['passed'] and run['configIntact'] and not run['inference']
    assert run['source'] == last['receipt'] and run['planner'] == last['model']
    assert run['plannerRoute'] == last['route'] and run['inventory'] == record['inventory']
    assert run['version'] == matrix['version'] == '1.0.10'
    assert hashlib.sha256(evidence['executedCell'].encode()).hexdigest() == run['cell']
    assert json.JSONDecoder().raw_decode(evidence['executedCell'].split('const tasks=', 1)[1])[0] == last['calls']
    assert len(run['runtimeCalls']) == 4
    assert all(t['name'] == 'js' and t['status'] == 'completed' for t in run['runtimeCalls'])
    assert run['data'] == dict(versions=[['price', 1], ['reserve', 2], ['cost', 3]], result='42')
    assert [t.get('language', 'node') for t in last['calls']] == ['python', 'powershell', 'bun', 'node']
    assert [t.get('save_as') for t in last['calls']] == ['price', 'reserve', 'cost', None]
    assert [t.get('load_values') for t in last['calls']] == [None, ['price'], ['reserve'], ['cost']]


def verify():
    release=get(KIT/'evidence/release-111.json')
    assert release['inventory']==sha(KIT/'inventory.json')=='ca09531572f1ae2efe3b77a968ffb832deed0a9d72a337b2f79d2ff814f3cabd'
    assert release['previous']==sha(KIT/'evidence/inventory-110.json')
    assert release['version']=='1.0.11' and len(release['receipts'])==40
    assert all(sha(KIT/'evidence'/n)==h for n,h in release['receipts'].items())
    probe=get(KIT/'evidence/marketplace-local111.json')
    assert probe['inventory']==release['inventory'] and probe['version']==release['version']
    assert probe['accepted'] and probe['files']==probe['checkedAgain']==85 and probe['calls']==26
    assert probe['unchanged'] and probe['sessions']==2 and not probe['inference']
    print('Сверены текущие файлы 1.0.11, установка из каталога и опись 40 подтверждений.')
    check('1.0.9',109,RECEIPT,'de7e7f69368af4c8211e2f3b8b7eb0da42c01b1b55f35b33f6e1b07ed8f25c8d')
    record=check('1.0.10',110,'da61afba9c21551e36c029b057513a5fb1674802c47ae9a45ff767dc41be26e7','c00cb6240fe906e2328c6f2588fc388c0adc323fa5efc41a886fc2ed2365bb97')
    verify_latest(record)
    verify_transfers(record)
    print('Сверены поставка 1.0.10, предыдущая опись, проверки установки, передачи и 100 ходов с 820 вызовами.')
if __name__=='__main__':verify()
