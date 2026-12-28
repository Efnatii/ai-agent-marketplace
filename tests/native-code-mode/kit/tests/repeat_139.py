"""Check paired release and schedule comparisons, without sending new requests."""
import hashlib,json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tests'))
from measures_139 import pairs

def recalculate(value):
    assert __debug__ and not value['inference'] and not value['errors']
    obs=value['observations']
    assert len(obs)==40
    by={(s['n'],s['arm']):s for s in obs}
    answers=set()
    for i in range(20):
        for p,a in enumerate('ce' if i%2 else 'ec'):
            s=by[(i,a)]
            assert s['pos']==p and s['checked'] and s['ready']>0
            assert s['order']==(['stream','join'] if (i//2)%2==0 else ['join','stream'])
            for mode in ('first','stream','join'):
                row=s[mode]
                answers.add(row['answer'])
                assert row['ms']>0 and row['tools']>0 and row['payload']>0
                t=row['timing']
                assert set(t)=={'local','read','sdk','find'}
                assert t['read'][0]>=t['find'][1]-2 and all(v[2]>=0 for v in t.values())
                if mode=='join':
                    assert t['read'][0]>=max(t[k][1]for k in ('sdk','local','find'))-2
    assert len(answers)==1
    def series(a,fn):return [fn(by[(i,a)])for i in range(20)]
    def versions(fn):return pairs(*[series(a,fn)for a in 'ec'])
    def durations(mode):return lambda v:v[mode]['ms']
    def total(v,mode='stream'):return v['ready']+v['first']['ms']+v[mode]['ms']
    return dict(startup=versions(lambda v:v['ready']),first=versions(durations('first')),
        repeat=versions(durations('stream')),joined=versions(durations('join')),total=versions(total),
        local=versions(lambda v:v['stream']['timing']['local'][1]-v['stream']['timing']['local'][0]),
        sdk=versions(lambda v:v['stream']['timing']['sdk'][1]-v['stream']['timing']['sdk'][0]),
        coordinated=pairs(series('c',durations('stream')),series('c',durations('join'))),
        alternative=pairs(series('e',total),series('c',lambda v:total(v,'join'))))
def verify():
    if not __debug__:raise RuntimeError("Run without -O")
    def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
    d=json.loads((root/'evidence/repeat-139.json').read_bytes())
    assert d['inventory']==sha(root/'inventory.json') and d['method']==sha(Path(__file__))
    assert d['previous']==sha(root/'evidence/inventory-138.json')
    old=json.loads((root/'evidence/inventory-138.json').read_bytes())
    new=json.loads((root/'inventory.json').read_bytes())
    assert all(s['entry']==(new if s['arm']=='c' else old)['plugins/native-code-mode/server.mjs'] for s in d['observations'])
    assert recalculate(d)==d['analysis']
    return d['analysis']
if __name__=='__main__':print(verify())
