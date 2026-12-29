"""Warm PowerShell A/A/B check. Do not pool these samples with the mixed workload."""
from pathlib import Path
from contextlib import ExitStack
from itertools import permutations
from statistics import median
import tempfile,sys,random,hashlib,json,math
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def q90(x):return sorted(x)[math.ceil(len(x)*.9)-1]
def orders():
    rng=random.Random(432907)
    for n in range(40):
        a=list(permutations([0,1,2]))
        rng.shuffle(a)
        for order in a:yield list(order)
def compute(rows):
    assert len(rows)==240 and [r['order'] for r in rows]==list(orders())
    assert all(len(r['ms'])==3 and all(math.isfinite(x) and x>0 for x in r['ms'])for r in rows)
    cols=list(zip(*(r['ms']for r in rows)))
    report={'median':[round(median(c),3)for c in cols],'p90':[q90(c)for c in cols]}
    for label,left,right in [('AA',0,1),('AB',0,2),('AB2',1,2)]:
        def ratio(idx):
            q=[q90([cols[j][i]for i in idx])for j in (left,right)]
            return round((q[1]/q[0]-1)*100,2)
        # Each resampled block contains every one of the six run orders.
        rng=random.Random(230391)
        dist=sorted(ratio([n*6+k for n in rng.choices(range(40),k=40) for k in range(6)])for _ in range(2000))
        report[label]={'change':ratio(range(240)),'ci95':[dist[49],dist[1949]]}
    return report
def verify(root):
    p=root/'tests'; receipt=json.loads((root/'evidence/powershell-tail-146.json').read_bytes())
    assert receipt['inventory']==sha(root/'inventory.json') and receipt['control']==sha(root/'evidence/inventory-145.json')
    assert receipt['versions']==['1.0.45','1.0.45','1.0.46'] and receipt['inference'] is False
    assert receipt['test']==sha(p/'tail_146.py') and receipt['pair']==sha(p/'paired_146.py') and receipt['client']==sha(p/'session_client.py')
    assert receipt['report']==compute(receipt['rows']) and receipt['answer']=='42' and receipt['verified']==720
    return receipt['report']
def main(home,work,old,old2,new,path):
    from paired_146 import Client,init,run,tasks
    versions=['1.0.45','1.0.45','1.0.46']
    bases=[old,old2,new]
    assert not path.exists() and not (home/'auth.json').exists() and len(set(bases))==3
    assert sha(old/'inventory.json')==sha(old2/'inventory.json')==sha(new/'evidence/inventory-145.json')
    for b in bases:
        for file,h in json.loads((b/'inventory.json').read_bytes()).items():assert sha(b/file)==h
    rows=[]
    with tempfile.TemporaryDirectory(dir=work,prefix='powershell-triple-')as f:
        req,after,check=tasks(Path(f))['powershell']
        assert req==after and check==['42']
        rng=list(orders())
        for start in range(0,len(rng),30):
            with ExitStack()as stop:
                clients=[None]*3
                for i in rng[start]:
                    clients[i]=stop.enter_context(Client(home,f,bases[i]/'plugins/native-code-mode/agent.mjs'))
                    assert init(clients[i])==versions[i]
                    run(clients[i],req,check)
                for ids in rng[start:start+30]:
                    ms=[None]*3
                    for i in ids:
                        try:ms[i]=run(clients[i],req,check)[0]
                        except Exception as e:
                            import time
                            with path.with_suffix('.failure-'+str(time.time_ns())+'.json').open('x', encoding='utf8')as fp:
                                json.dump(dict(version=versions[i],trial=len(rows),arm=i,error=str(e)[-510:],completed=rows),fp)
                            raise
                    rows.append({'order':ids,'ms':ms})
                assert [init(c)for c in clients]==versions
            print(len(rows),flush=True)
    receipt=dict(inventory=sha(new/'inventory.json'),control=sha(old/'inventory.json'),test=sha(__file__),
        pair=sha(new/'tests/paired_146.py'),client=sha(new/'tests/session_client.py'),
        verified=len(rows)*3,answer='42',versions=versions,inference=False,rows=rows,report=compute(rows))
    with path.open('x',encoding='utf8')as fp:json.dump(receipt,fp,separators=(',',':'))
    print(receipt['report'])
if __name__=='__main__':
    assert __debug__
    if len(sys.argv)==1:print(verify(Path(__file__).resolve().parents[1]))
    else:main(*(Path(x).resolve()for x in sys.argv[1:]))
