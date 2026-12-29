"""Check the method, answers, pairing and statistics from local evidence, offline."""
import json,hashlib,math,sys
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import tail_144
from file_timing144 import statistic
from paired_144 import stats
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(root=ROOT):
    assert __debug__
    t=root/'tests'
    sha=dig(root/'inventory.json')
    def read(n):
        d=json.loads((root/'evidence'/(n+'-144.json')).read_bytes())
        assert d['inventory']==sha and d['model'] is False and d['profile']=='workspace-read-v1'
        assert d['pairs']==len(d['rows'])==40 and [row['order']for row in d['rows']]==[[i%2,1-i%2]for i in range(40)]
        return d
    p=read('benchmarks')
    assert p['versions']==['1.0.43','1.0.44'] and p['driver']==dig(t/'paired_144.py')
    assert p['engines']==['native-5abbea1abdb2b5d9','native-1513fc3180b16f02']
    keys=set('open projects common python node powershell bun duplicates diff'.split())
    for r in p['rows']:
        assert set(r['measurements'])==keys
        for a in r['measurements'].values():
            assert len(a)==2 and all(len(m)==4 and math.isfinite(m[0]) and m[0]>0 and m[1]==1 and min(m[2:])>=0 for m in a)
    assert stats(p['rows'])==p['statistics']
    b=read('bun-timing')
    assert b['version']==p['versions'][1] and b['engine']==p['engines'][1]
    assert b['driver']==dig(t/'file_timing144.py') and b['comparison']==['isolated','session']
    assert b['order']==list(reversed(b['comparison'])) and len(b['warmup'])==2
    for i,r in enumerate(b['rows']):
        f,g=r['answers']
        assert f['pid']==b['warmup'][1]['pid']!=g['pid']
        for a in (f,g):
            assert a['id']==200+i and a['qty']==223+i and math.isfinite(a['ms']) and a['ms']>0
    assert b['statistics']==statistic(b['rows'])
    result=tail_144.verify(root)
    assert p['statistics']['powershell']['p90'][0]>0 and len(result['p90'])==3
    return True
if __name__=='__main__':
    verify()
    print('Проверены 360 пар разных операций, 40 пар запусков одного файла и 240 троек PowerShell.')
