"""Check the 1.0.9 record against its archived inventory and the current payload separately."""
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
def verify():
    if not __debug__:raise SystemExit('Нужна проверка без -O.')
    receipt=HERE/'installation-1.0.9.json'
    assert sha(receipt)==RECEIPT
    r=get(receipt)
    files=get(KIT/'evidence/inventory-109.json')
    pkg={k:h for k,h in files.items()if k.startswith('plugins/')}
    assert len(pkg)==r['files']==77
    current={k:h for k,h in get(KIT/'inventory.json').items() if k.startswith('plugins/')}
    active=get(KIT/'evidence/release-110.json')
    assert active['previous']==r['inventory'] and active['inventory']==sha(KIT/'inventory.json')
    assert len(current)==83 and all(sha(REPO/k)==v for k,v in current.items())
    index=get(REPO/'.agents/plugins/marketplace.json')
    entry,=[x for x in index['plugins']if x['name']=='native-code-mode']
    assert entry['source']==dict(source='local',path='./plugins/native-code-mode')
    live=r['marketplace']
    assert r['accepted'] and r['version']==live['version']=='1.0.9'
    assert sha(KIT/'evidence/inventory-109.json')==r['inventory']==live['inventory']
    assert r['active']==get(KIT/'evidence/release-109.json')['engine']
    assert r['earlier']==get(KIT/'evidence/release-108.json')['engine']
    assert r['views']==get(KIT/'evidence/live-hosts-109.json')['calls'][2]['views']
    assert r['archive']=='de7e7f69368af4c8211e2f3b8b7eb0da42c01b1b55f35b33f6e1b07ed8f25c8d'
    assert live['accepted']and live['source']=='Efnatii/ai-agent-marketplace' and live['catalog']==index['name']
    assert live['checkedAgain']==live['files']==77 and live['sessions']==2 and live['calls']==26
    assert live['test']==sha(KIT/'tests/marketplace_install.py') and live['unchanged'] and not live['inference']
    assert [v['expected'] for v in live['steps']]==['A1','A2','B1','A2','B2']
    assert all(v['ok']and v['values']==[v['expected']]*4 for v in live['steps'])
    assert r['policyPreserved'] and r['schemasPreserved'] and r['retained'] and r['backupVerified'] and r['backups']==80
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
    assert session['languages']==['python','powershell','bun']
    assert r['roles']==['new','child','continued'] and r['childCalls']==9 and r['testThreadsArchived']==2
    assert [v['expected']for v in session['tests']]==['ROOT1','CHILD1','CHILD2','ROOT2']
    assert all(v['ok'] and v['values']==[v['expected']]*3 for v in session['tests'])
    typing=r['typing']
    assert typing['activeDesktopUnchanged'] and typing['userFocusUnchanged']
    assert all(s['visible']==1 and s['cleared']for s in typing['events'])
    for n in (1,280):
        vals=sorted(t for visit in typing['events']if visit['count']==n for t in visit['frames'])
        assert len(vals)==66 and min(vals)>=0
        assert typing['summary'][str(n)]['frame']==dict(median=round(statistics.median(vals),2),
                  p90=round(vals[math.ceil(.9*len(vals))-1],2),max=round(max(vals),2))
    assert {(w['width'],w['count'])for w in r['gallery']['widths']}=={(1280,232),(768,232),(393,232)}
    states=r['measured']['groups']
    assert sorted(sum(states.values(),[]))==r['measured']['ordered']==list(range(1,84))
    assert [len(states[k])for k in ['ok','edge','mixed']]==[64,18,1]
    print('Сверены 83 файла плагина 1.0.10. Проверка старых 26 вызовов и 132 измерений ввода относится к 1.0.9.')
if __name__=='__main__':verify()
