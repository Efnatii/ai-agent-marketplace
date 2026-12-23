"""Verify the Windows installer revision, preserved old receipts, restart and journal reader."""
from pathlib import Path
import hashlib
import json

def sha(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()

def verify(root):
    if not __debug__:
        raise SystemExit('Запустите Python без -O')
    proof = root/'evidence/installer-111-r2.json'
    assert sha(proof)=='214a0db3689f0aa7e96601e5072252932e132b8a1f5869c19719cea86c0d767d'
    data = json.loads(proof.read_bytes())
    assert data['edition']==2 and data['version']=='1.0.11'
    r1 = sha(root/'evidence/installer-107-111.py.txt')
    r2 = sha(root/'evidence/installer-111-r2.py.txt')
    assert r1==data['previousInstaller'] and r2==data['installer'] and r2!=r1
    assert data['inventory']==sha(root/'evidence/inventory-111.json')==data['originalInventories'][2]
    checks = data['checks']
    assert set(checks)=={'upgrade_chain.py','rollback_window.py','installer_interrupt.py','check_cache_repair.py','install_safety.py'}
    assert all(sha(root/'tests'/k)==v for k,v in checks.items())
    assert all(data[k]['installer']==r2 for k in ('safety','damage109','damage111','interrupt','selective'))
    safe=data['safety']
    assert safe['ok'] and len(safe['checks'])==21 and safe['test']==checks['install_safety.py']
    assert safe['index']==data['inventory']
    for name,index,total in (('damage109',0,77),('damage111',2,85)):
        sample=data[name]
        assert sample['inventory']==data['originalInventories'][index]
        assert sample['ok'] and sample['before']==29 and sample['after']==total
        assert len(set(sample['tests']))==12 and ('%d restored' % (total-29)) in sample['tests']
        assert {'non-overwrite','damaged source','unrelated file','idempotent','config unchanged'}<=set(sample['tests'])
    assert data['damage111']['test']==checks['check_cache_repair.py']
    complete={'1.0.9':77, '1.0.10':83, '1.0.11':85}
    steps=data['steps']
    assert len(steps)==7
    assert [s['stage'] for s in steps]==['install']*3+['rollback','install','install','verify']
    assert [s['version'] for s in steps]==['1.0.9','1.0.10','1.0.11','1.0.10']+['1.0.11']*3
    for i,step in enumerate(steps):
        assert step['installer']==(r1 if i<2 else r2) and step['elapsed']>0
        expected = dict(list(complete.items())[:[1,2,3,2,3,3,3][i]])
        assert step['cache']==expected
    assert steps[3]['retired']==85
    rollback=data['selective']
    assert rollback['complete'] and len(set(rollback['cases']))==5
    interrupted=data['interrupt']
    assert interrupted['stages']==['removed','failed before add'] and interrupted['handles']==660
    assert interrupted['profileRestored'] and interrupted['markerRestored'] and interrupted['ok']
    assert interrupted['cli']=='1.0.11' and interrupted['versions']==complete
    live=data['receiver']
    assert live['installer'] not in {r1,r2} and live['unchanged']==29 and live['added']==48
    assert live['configSame'] and live['currentSame'] and live['after']==complete
    probe=live['probe']
    assert probe['ok'] and probe['result']==173 and probe['sandbox']=='readOnly' and not probe['inference']
    run=data['reload']
    assert run['ok'] and run['unchanged'] and not run['inference'] and run['app']==probe['cli']
    assert run['versions']==['1.0.9','1.0.11'] and run['plugin']==data['inventory']
    assert run['idleSeconds']>=300 and run['profile']=='isolated' and run['fixture']=='loopback'
    assert [a['edit'] for a in run['status']]==[False, True, True, True]
    calls=run['calls']
    assert len(calls)==7 and all(c['ok'] and c['status']=='completed' and c['calls']==1 for c in calls)
    a,b,c=calls[-3:]
    assert b['recovery']==['native-execution/recovery'] and a['output']==c['output']!=b['output']
    assert run['expected']==['174','undefined','174'] and [x['length'] for x in calls[-3:]]==[3,9,3]
    reader=data['viewer']
    assert reader['source']==sha(root/'docs/source-viewer.html') and reader['ok'] and not reader['externalRequests']
    assert {v['width'] for v in reader['viewports']}=={1280,768,393}
    assert not any(v['overflow'] for v in reader['viewports'])
    assert reader['large']['bytes']>5_000_000_000 and reader['large']['back'] and reader['large']['distinct']
    assert reader['boundary']=={'pages':3,'whole':86} and reader['skippedOversize']
    assert reader['archive']['editVisible'] and reader['archive']['slices']==2
    sample=data['journal']
    assert sample['onlySample'] and sample['readBytes']==4*1024**2
    assert sample['matchedCodeModeInput'] and sample['matchedPython'] and sample['rawCodeRetained']
    print('Установщик R2. Подтверждены 7 этапов, 2 набора восстановления, отказ CLI, переподключение и проверка просмотрщика.')

if __name__=='__main__':
    verify(Path(__file__).resolve().parents[1])
