"""A/B stdio overhead. 12 counterbalanced pairs in the same disposable home, no model."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
from statistics import median
from time import perf_counter
from hashlib import sha256
import json
from live61 import Host,PLUGIN,receipt,accepted,ROOT

def sample(home, plugin, version):
    start=perf_counter()
    with Host(home,plugin=plugin) as h:
        chat=h.chat()
        warm=[]
        for i in range(6):
            t=perf_counter()
            v=accepted(h.call(chat,op='profile'))
            assert v['version']==version
            if i==0:
                cold=1000*(perf_counter()-start)
            else:
                warm.append(1000*(perf_counter()-t))
    return [round(cold,2),round(median(warm),3)]

def run(home,previous):
    if not __debug__: raise RuntimeError('Запускайте без -O')
    previous=Path(previous).resolve()
    before=previous/'plugins/native-code-mode'
    assert sha256((previous/'inventory.json').read_bytes()).hexdigest()=='69d3117c4d7b4fc65c48c830db5317ed442beaa44f81d5a43cca96c1318d2baa'
    for name,hash_ in json.loads((previous/'inventory.json').read_bytes()).items():
        assert sha256((previous/name).read_bytes()).hexdigest()==hash_
    prior=(home, before,'1.0.60')
    next_=(home, PLUGIN,'1.0.61')
    pairs=[]
    for k in range(12):
        args=(prior,next_) if k%2==0 else (next_,prior)
        values=[sample(*a) for a in args]
        pairs.append(values if k%2==0 else values[::-1])
    metrics={}
    for j,label in enumerate(('cold_ms','warm_ms')):
        metrics[label]=[round(median(r[i][j] for r in pairs),3) for i in range(2)]
    receipt('cost-61',dict(versions=[prior[-1],next_[-1]],method='stdio, initialize, tools/list, profile, median of 5 profiles',
                            order='AB BA',pairs=pairs,**metrics))
if __name__=='__main__':run(*sys.argv[1:])
