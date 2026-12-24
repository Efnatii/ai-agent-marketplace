"""Verify marketplace files and retain the original identities of past receipts."""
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
    assert sha(KIT/'inventory.json')=='9bdc12540d053710d20938225a5a935a5ee6656f71018e231ec12c2fdf83f6ab'
    assert sha(KIT/'evidence/inventory-114.json')=='d4acc17ed7606484cafe4d90b3bbb3de7f8ca590b69fb5dac69fecb2d2e8157c'
    assert sha(KIT/'evidence/inventory-113.json')=='c388a891f03bf9bd721db1bc58f27d97b406660bf49be4fc960f31577a787ca3'
    assert sha(KIT/'evidence/inventory-112.json')=='dbadce4cef568e0056ca48fded26f4234a4a5d0a29e68c06f9dafe77d698f8e9'
    assert len(current)==90 and all(sha(REPO/k)==v for k,v in current.items())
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


def verify_receiver(r,release):
    """Recheck the published observations independently of the local deployment."""
    assert r['schema']==1 and r['version']==release['version'] and r['engine']==release['engine']
    assert r['inventory']==release['inventory'] and r['previous']==release['previous']
    assert r['commit']=='b0d61cdbf65a5f2bff3bf2bb71f3925cbc89ab73'
    assert r['archive']=='3e8ac28e71b8df328934875ae33a46b69d82c5fcdf993e8b4c59f39b68ca8cb0'
    assert r['source']=='Efnatii/ai-agent-marketplace'
    sources=r['evidenceSha256']
    assert sources['release-111']==sha(KIT/'evidence/release-111.json')
    assert all(len(v)==64 and int(v,16)>0 for v in sources.values())
    inventory=get(KIT/'evidence/inventory-111.json')
    files={k:v for k,v in inventory.items() if k.startswith('plugins/native-code-mode/')}
    assert len(files)==85 and sha(KIT/'evidence/inventory-111.json')==r['inventory']
    assert r['views']==get(KIT/'evidence/live-hosts-111.json')['calls'][2]['views']
    remote=r['marketplace']
    assert remote['accepted'] and remote['unchanged'] and not remote['inference']
    assert remote['files']==remote['checkedAgain']==len(files)
    assert remote['sessions']==2 and remote['calls']==26 and len(remote['steps'])==5
    assert [t['expected'] for t in remote['steps']]==['A1','A2','B1','A2','B2']
    assert all(t['ok'] and t['values']==[t['expected']]*4 for t in remote['steps'])
    local=r['installed']
    assert local['extraArguments']==['code_ref','edit']
    assert local['earlierConnection']=='1.0.10' and local['freshConnection']==r['version']
    assert local['changed']==['marketplaces.native-local.source','mcp_servers.native_js.args']
    assert local['backedUp']==local['verified']==len(inventory)
    assert all(local[k] for k in ('complete','oldPreserved','controlPreserved','policyPreserved','codeModePreserved','otherSchemasPreserved'))
    assert 0<local['empty']<local['servers'] and 0<local['native']<local['callable']<=local['methods']
    a=r['launch']
    assert not a['inference'] and len(a['calls'])==12
    langs=['node','python','powershell','bun']
    for phase in range(3):
        calls=[t for t in a['calls'] if t['phase']==phase]
        assert sorted(t['language']for t in calls)==sorted(langs)
        assert all(t['ok'] and t['exit']in (None,0) for t in calls)
    edits=r['edits']
    rows=edits['checks']
    assert len(rows)==22 and all(x['full']==(x['op']=='initial')for x in rows)
    assert edits['ansiVerified']==4 and edits['staleWriteRejected'] and edits['syntaxErrorRestored']
    assert [(t['op'],t['target'])for t in rows if t['error']]==[('apply','order1'),('initial','oops')]
    assert [t['value']for t in rows[:10]]==['21','60.00','63','21','0','42','540.00','42','42','42']
    assert [t['version']for t in rows[:10]]==[1]*5+[2]*5
    assert [t['op'] for t in rows[10:]]==['show','fork','rerun','apply','initial','rollback','show','apply','history','show','show','rerun']
    assert [(rows[i]['value'],rows[i]['version'])for i in [12,17,21]]==[('540.00',2),('42',2),('60.00',3)]
    free=r['free']
    assert free['route']=='openrouter/free' and free['service']=='standard' and free['usage']['cost']==0
    assert free['http']==200 and free['tools']==1 and free['chose']=='edit' and free['matches']
    assert free['usage']['prompt_tokens']+free['usage']['completion_tokens']==free['usage']['total_tokens']
    kns=r['kns']
    assert kns['replayedModelChoice'] and kns['pages']==6 and kns['complete']
    assert set(kns['tools'])=={'js','kompas3d_search_catalog','kompas3d_search_sdk','kompas3d_read_catalog'}
    ev={t['name']:t for t in kns['events']}
    assert len(ev)==4 and all(e['end']>=e['start'] and e['bytes']>0 for e in ev.values())
    assert ev['detail']['start']>=max(ev[t]['end']for t in ('rg','catalog','sdk'))
    assert kns['overlapMs']==min(ev[t]['end'] for t in ('catalog','sdk'))-max(ev[t]['start'] for t in ('catalog','sdk'))>0
    ex=r['exchange']
    assert ex['versionChecks']==34 and ex['distinctWorkers']==2 and ex['reused']
    assert len(ex['overlapMs'])==2 and min(ex['overlapMs'])>0 and ex['keys']==7
    assert ex['initialYield'] and ex['bytesIntact'] and len(ex['flow'])==2
    for entry,role,stem in zip(ex['flow'],['child','continued'],['CHILD','ROOT']):
        assert entry['role']==role and entry['origin']=='role = "'+stem+'"'
        assert entry['requested']==stem+'1' and entry['intermediate']==stem+'2'
        assert entry['edited']==entry['committed']==stem+'3'
    roles=r['roles']
    assert roles['paths']==['new','child','continued'] and roles['scripted']
    assert roles['skill']==files['plugins/native-code-mode/skills/native-execution/SKILL.md']
    assert local['grants']==roles['granted']==0 and roles['nativeAndSdk']==[[True,True]]*3
    assert [x['values'] for x in roles['results']]==[[v]*4 for v in ('ROOT1','CHILD1','CHILD2','ROOT2')]
    h=r['history']
    assert h['component']=='reader only' and len(h['samples'])==20 and h['previous'] and h['bytes']>0
    assert min(h['samples'])>0 and round(statistics.median(h['samples']),3)==h['medianMs']
    assert sorted(h['samples'])[math.ceil(len(h['samples'])*.9)-1]==h['p90Ms']


def verify_pages(release):
    """Keep the report sheet apart from the ten-row page used in the older decision task."""
    record=HERE/'evidence/pages-installed-111.json'
    assert sha(record)=='68f0f2e7e007447470e45bc90cddaa7ffa10e23743e483b6ad9ac7c9f04b4a51'
    r=get(record)
    assert r['version']==release['version'] and r['inventory']==release['inventory']
    assert r['example']==sha(KIT/'examples/pages-in-code-mode.js')
    h=HERE/'evidence/live-pairs-110.json'
    original=get(h)['series']['e7']
    history=r['historical']
    assert history['receipt']==sha(h) and not history['relabelled']
    sample=get(KIT/'evidence/pairs-111.json')
    assert r['inputs']==original['pinned']['inputs']==sample['pinned']['inputs']['e7-before']['files']==sample['pinned']['inputs']['e7-after']['files']
    current=r['local']
    assert not current['inference'] and current['originalsIntact']
    assert current['result']==get(HERE/'evidence/derived-e7-110.json')['check']['actual']
    assert current['callbacks']==[2,2,0] and current['mismatchRejected'] and current['exactSnapshotReused']
    assert current['reportSheet']==math.ceil(current['row']/50) and current['result']['page']==math.ceil(current['row']/10)
    assert current['result']['quantity'] is None and current['checked']==11
    steps=[t for block in sample['trials'] if block['case']=='e7' for t in block['turns']]
    assert len(steps)==40 and all(t['passed'] and t['amount']==current['bytes'] and t['last']==current['row'] and t['aux']==current['result']['aux'] and t['position']==current['result']['position'] for t in steps)
    ops=[t for row in original['observations'] for t in row['turns']]
    assert len(ops)==len({t['raw'] for t in ops})==40 and len({t['question']for t in ops})==1
    groups=dict(matched=0,http502=0,length=0,wrongState=0)
    for trial in ops:
        endpoint=trial['endpoint']
        if trial['accepted']:
            assert not trial['wrongFields']
            groups['matched']+=1
        elif endpoint['http']==502:groups['http502']+=1
        elif endpoint['finish']=='length':groups['length']+=1
        else:
            assert endpoint['http']==200 and 'aux' in trial['wrongFields']
            groups['wrongState']+=1
    assert groups==history['statistics']==dict(matched=28,http502=1,length=4,wrongState=7)


def verify_112(r):
    release=get(KIT/'evidence/release-112.json')
    assert r['version']==release['version']=='1.0.12'
    assert r['engine']==r['engineLoaded']==release['engine']=='native-76e8841b71987dad'
    assert r['inventory']==release['inventory']==sha(KIT/'evidence/inventory-112.json')
    assert r['previous']==release['previous']==sha(KIT/'evidence/inventory-111.json')
    assert r['engineBefore']==get(KIT/'evidence/release-111.json')['engine']
    assert r['manifest']==sha(HERE/'evidence/SHA256SUMS-112.txt')=='b98d639da1173a91c49171c36fa602210927eb1f41bc221dcf15a7e91e0d1d06'
    assert r['proofs']['release-112']==sha(KIT/'evidence/release-112.json')
    assert r['commit']=='9a8948e9aae1c0c98206a8507ae6e86e61f46696' and r['source']=='Efnatii/ai-agent-marketplace'
    assert r['archive']=='47ace15081fe0f088a5188181b36ad22efffee11842df8629dec604fb79f9f14' and r['zipEntries']==461
    verify_install_and_roles(r,backup_count=88,screens=433)

def verify_install_and_roles(r,*,backup_count,screens):
    mp=r['marketplace']
    assert mp['accepted'] and not mp['inference'] and mp['unchanged']
    assert mp['files']==mp['checkedAgain']==86 and mp['calls']==26 and mp['sessions']==2
    assert [(t['kind'],t['expected'])for t in mp['steps']]==[('new','A1'),('in-place','A2'),('new','B1'),('resumed','A2'),('resumed','B2')]
    assert all(t['values']==[t['expected']]*4 and t['ok']for t in mp['steps'])
    installed=r['installed']
    assert installed['backedUp']==backup_count and installed['verified']==87 and installed['registered']==1
    assert set(installed['changed'])=={'marketplaces.native-local.source','mcp_servers.native_js.args'}
    assert all(installed[k]for k in ['complete','protected','oldPreserved','controlPreserved'])
    assert r['visibleSkill'] and r['policyUnchanged'] and r['configFlagsUnchanged']
    assert [t['role']for t in r['roles']]==['new','child','continued']
    # Compare observed catalogs across roles. Different installations can expose different tool sets.
    assert len({(t['servers'],t['catalog'],t['visible'],t['nativeSchema'],t['nativeVisible'])for t in r['roles']})==1
    for t in r['roles']:
        assert 0<t['nativeVisible']<=t['nativeSchema']<=t['catalog'] and 0<t['visible']<=t['catalog']
        assert t['schemaEqual'] and t['invoked']==['native_js','kompas3d']
    assert r['runtimeCalls']==14 and r['childCalls']>=9
    stages=r['languageTransfer']
    assert [(a['name'],a['expected'])for a in stages]==[('new','ROOT1'),('child','CHILD1'),('child','CHILD2'),('continued','ROOT2')]
    for (i,j),owner in [((0,3),'ROOT'),((1,2),'CHILD')]:
        a,b=stages[i]['value'],stages[j]['value']
        assert a['blank'] and a['value']==owner+'1' and 0<a['version']<b['version']
        assert b['versions']==dict(owner=a['version'],decoded=b['version'])
        assert b['stamp']==owner+'2' and b['values']==[owner+'2']*2
        assert b['origin']=='role = "'+owner+'"' and b['patched']==owner+'3'
        assert b['codeMode']==dict(owner=owner+'1',version=a['version'],offset=18)
    assert all(t['ok']for t in stages)
    assert r['gallery']['families']==55 and r['gallery']['screens']==screens and set(r['gallery']['widths'])=={393,768,1280}

def verify_113(r):
    release=get(KIT/'evidence/release-113.json')
    assert r['version']==release['version']=='1.0.13'
    assert r['engine']==r['engineLoaded']==release['engine']=='native-dcd223eca258f203'
    assert r['inventory']==release['inventory']==sha(KIT/'evidence/inventory-113.json')
    assert r['previous']==release['previous']==sha(KIT/'evidence/inventory-112.json')
    assert r['engineBefore']==get(KIT/'evidence/release-112.json')['engine']
    assert r['manifest']==sha(HERE/'evidence/SHA256SUMS-113.txt')=='d678a2a548491fb12156d663f28609bda0900ac27e5394706c248f28dd76dd91'
    assert r['proofs']['release-113']==sha(KIT/'evidence/release-113.json')
    assert r['commit']=='0ed83e77d2acb0e1b618518d4bf9f377c729743d' and r['source']=='Efnatii/ai-agent-marketplace'
    assert r['archive']=='cac681f55d4b8bc8e4c6523f571a29d6b5b9d684b7edcf9134d1897d8d17581b' and r['zipEntries']==490
    verify_install_and_roles(r,backup_count=89,screens=435)
    assert r['gallery']['photos']==414
    for name in ('gallery-fresh113','gallery-check-fresh113'):
        assert r['proofs'][name]==sha(HERE/'evidence'/(name+'.json'))
    frames=get(HERE/'evidence/gallery-fresh113.json')
    audit=get(HERE/'evidence/gallery-check-fresh113.json')
    assert r['gallery']['file']==frames['file']==audit['file']
    assert frames['inventory']==frames['sourceInventory']==r['inventory']
    assert frames['screens']==len(frames['links'])==435
    assert frames['distinct']==len({k['sha'] for k in frames['links']})==414
    assert len(frames['families'])==55 and frames['tabs']==336
    assert all(u['engine']==r['engine'] for u in frames['runs'])
    assert audit['ok'] and not audit['failures'] and not audit['external']
    assert [x['width']for x in audit['checks']]==r['gallery']['widths']
    assert len({x['selectionHash']for x in audit['checks']})==1
    assert all(x['count']==435 and x['docs']==8 for x in audit['checks'])

def verify_services(r,s):
    assert s['inventory']==r['inventory'] and s['version']==r['version'] and s['engine']==r['engineLoaded']
    assert s['transport']=='loopback' and not s['inference'] and s['unchanged']
    assert s['previousAttempt']['record']==r['proofs']['role-probe-S113A']
    assert s['previousAttempt']['correctedRef']==r['commit']!=s['previousAttempt']['pinnedRef']
    assert s['previousAttempt']['affected']==3 and s['verification']['record']!=s['previousAttempt']['record']
    assert set(s['current'])=={v['role']for v in r['roles']}=={'new','continued','child'}
    assert len(s['actualChild'])==len({x['service']for x in s['actualChild']})==12
    assert all(x['status']=='completed'for x in s['actualChild'])
    outcomes=[]
    for row in r['roles']:
        data=s['current'][row['role']]
        assert data['servers']==row['servers'] and data['catalog']==row['catalog']
        assert data['callable']==row['visible'] and data['sameSchemas']
        assert len(data['calls'])+s['catalogOnly']==data['servers']
        assert len(data['calls'])==len({x['service']for x in data['calls']})==12
        assert {x['service']for x in data['calls']}=={x['service']for x in s['actualChild']}
        assert all(x['transport'] and x['result'] for x in data['calls'])
        assert data==s['current']['new']
        outcomes.extend(x['outcome']for x in data['calls'])
    assert s['links']==len(outcomes)==36 and s['checkedPayloads']==outcomes.count('verified')==24
    assert outcomes.count('status_received')==12

def verify():
    if not __debug__:raise SystemExit('Нужна проверка без -O.')
    current=HERE/'installation-1.0.13.json'
    probes=HERE/'evidence/services-113-installed.json'
    assert sha(current)=='67ee8a0c98a3bb52bad8c64de04c1ada285d0a11b4aa18e7dba8ef81643dc89f'
    assert sha(probes)=='e2fca645cc52dd7c5876e931034831e9ae8e47b798d3a772b7126365e3ccd8b1'
    verify_113(get(current))
    verify_services(get(current),get(probes))
    print('1.0.13. Проверены установка, 14 операций и 36 ответов сервисов в трёх ролях, включая 12 ответов о состоянии.')
    received=HERE/'installation-1.0.12.json'
    assert sha(received)=='8e76e6a23b175ca4fd4302cbe90fd5f1efd0699467dcbf9a6949ae9035b055ae'
    verify_112(get(received))
    print('1.0.12. Подтверждены установка из GitHub, 14 операций Node, каталоги трёх ролей и обмен между четырьмя средами.')
    release=get(KIT/'evidence/release-111.json')
    assert release['inventory']==sha(KIT/'evidence/inventory-111.json')=='ca09531572f1ae2efe3b77a968ffb832deed0a9d72a337b2f79d2ff814f3cabd'
    assert release['previous']==sha(KIT/'evidence/inventory-110.json')
    assert release['version']=='1.0.11' and len(release['receipts'])==40
    assert all(sha(KIT/'evidence'/n)==h for n,h in release['receipts'].items())
    probe=get(KIT/'evidence/marketplace-local111.json')
    assert probe['inventory']==release['inventory'] and probe['version']==release['version']
    assert probe['accepted'] and probe['files']==probe['checkedAgain']==85 and probe['calls']==26
    assert probe['unchanged'] and probe['sessions']==2 and not probe['inference']
    receipt=HERE/'installation-1.0.11.json'
    assert sha(receipt)=='b55d6449cef2b3235b85d346c7edc379c1bdcb4f814e31b833a4cbedc7787594'
    verify_receiver(get(receipt),release)
    verify_pages(release)
    print('Сверены файлы 1.0.11, установка из GitHub, рабочее подключение, 22 операции с кодом и 40 подтверждений поставки.')
    check('1.0.9',109,RECEIPT,'de7e7f69368af4c8211e2f3b8b7eb0da42c01b1b55f35b33f6e1b07ed8f25c8d')
    record=check('1.0.10',110,'da61afba9c21551e36c029b057513a5fb1674802c47ae9a45ff767dc41be26e7','c00cb6240fe906e2328c6f2588fc388c0adc323fa5efc41a886fc2ed2365bb97')
    verify_latest(record)
    verify_transfers(record)
    print('Сверены поставка 1.0.10, предыдущая опись, проверки установки, передачи и 100 ходов с 820 вызовами.')
if __name__=='__main__':verify()
