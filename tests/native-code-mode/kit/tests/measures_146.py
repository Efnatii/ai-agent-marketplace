"""Check the method, answers, pairing and statistics from local evidence, offline."""
import json,hashlib,math,sys
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import tail_146
from file_timing146 import statistic
from paired_146 import stats
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(root=ROOT):
    assert __debug__
    t=root/'tests'
    sha=dig(root/'inventory.json')
    def read(n):
        d=json.loads((root/'evidence'/(n+'-146.json')).read_bytes())
        assert d['inventory']==sha and d['model'] is False and d['profile']=='workspace-read-v1'
        assert d['pairs']==len(d['rows'])==40 and [row['order']for row in d['rows']]==[[i%2,1-i%2]for i in range(40)]
        return d
    p=read('benchmarks')
    assert p['versions']==['1.0.45','1.0.46'] and p['driver']==dig(t/'paired_146.py')
    assert p['engines']==['native-f2c80e5485b69ba8','native-27fd509c2c126fab']
    keys=set('open projects common python node powershell bun duplicates diff'.split())
    for r in p['rows']:
        assert set(r['measurements'])==keys
        for a in r['measurements'].values():
            assert len(a)==2 and all(len(m)==4 and math.isfinite(m[0]) and m[0]>0 and m[1]==1 and min(m[2:])>=0 for m in a)
    assert stats(p['rows'])==p['statistics']
    b=read('bun-timing')
    assert b['version']==p['versions'][1] and b['engine']==p['engines'][1]
    assert b['driver']==dig(t/'file_timing146.py') and b['comparison']==['isolated','session']
    assert b['order']==list(reversed(b['comparison'])) and len(b['warmup'])==2
    for i,r in enumerate(b['rows']):
        f,g=r['answers']
        assert f['pid']==b['warmup'][1]['pid']!=g['pid']
        for a in (f,g):
            assert a['id']==200+i and a['qty']==223+i and math.isfinite(a['ms']) and a['ms']>0
    assert b['statistics']==statistic(b['rows'])
    result=tail_146.verify(root)
    assert p['statistics']['powershell']['p90'][0]>0 and len(result['p90'])==3
    import cold_146, itertools
    cold=json.loads((root/'evidence/cold-146.json').read_bytes())
    assert cold['inventory']==sha and cold['model'] is False and cold['versions']==['1.0.45','1.0.45','1.0.46']
    assert cold['unit']=='ms' and cold['driver']==dig(t/'cold_146.py') and cold['client']==dig(t/'session_client.py')
    assert cold['columns']==['total','initialize','tools','firstHelp']
    assert [r['order']for r in cold['rows']]==[list(order) for order in itertools.permutations(range(3))]*20
    for row in cold['rows']:
        assert len(row['values'])==3
        for val in row['values']:
            assert len(val)==4 and all(math.isfinite(v) and v>0 for v in val) and abs(val[0]-sum(val[1:]))<.001
    assert cold_146.estimates(cold['rows'])==cold['results']
    return True
if __name__=='__main__':
    verify()
    print('Проверены 360 пар разных операций, 40 пар запусков одного файла и по три запуска в 240 проверках PowerShell и 120 проверках старта.')
