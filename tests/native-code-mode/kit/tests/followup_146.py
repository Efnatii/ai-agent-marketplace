"""Follow-up after the mixed workload. Balanced triples for both flagged languages."""
from pathlib import Path
from contextlib import ExitStack
from statistics import median
import hashlib,sys,random,tempfile,json
import tail_146 as tail

def estimates(rows):
    data=tail.compute(rows)
    cols=list(zip(*(r['ms']for r in rows)))
    for label,u,v in [('AA',0,1),('AB',0,2),('AB2',1,2)]:
        def change(ids):
            x,y=[median(cols[col][i]for i in ids)for col in (u,v)]
            return round(100*(y/x-1),2)
        r=random.Random(315708)
        samples=sorted(change([6*n+k for n in r.choices(range(40),k=40)for k in range(6)]) for _ in range(2000))
        data[label]['medianChange']=change(range(240))
        data[label]['medianCI']=[samples[49],samples[1949]]
    return data

def verify(root):
    p=root/'tests'
    receipt=json.loads((root/'evidence/followup-146.json').read_bytes())
    assert receipt['inventory']==tail.sha(root/'inventory.json') and receipt['previous']==tail.sha(root/'evidence/inventory-145.json')
    assert receipt['test']==tail.sha(p/'followup_146.py') and receipt['tail']==tail.sha(p/'tail_146.py')
    assert receipt['mixed']==tail.sha(root/'evidence/benchmarks-146.json')
    assert receipt['versions']==['1.0.45','1.0.45','1.0.46'] and receipt['model'] is False
    assert set(receipt['languages'])=={'python','bun'}
    for key,series in receipt['languages'].items():
        assert series['result']=='42' and series['verified']==720
        assert series['report']==estimates(series['rows'])
    return receipt

def main(home,work,old,old2,new,path):
    from paired_146 import Client,init,run,tasks
    versions=['1.0.45','1.0.45','1.0.46']
    dirs=[old,old2,new]
    assert len(set(dirs))==3 and not (home/'auth.json').exists() and not path.exists()
    assert tail.sha(old/'inventory.json')==tail.sha(old2/'inventory.json')==tail.sha(new/'evidence/inventory-145.json')
    for d in dirs:
        assert all(tail.sha(d/file)==dg for file,dg in json.loads((d/'inventory.json').read_bytes()).items())
    mixed=new/'evidence/benchmarks-146.json'
    summary=json.loads(mixed.read_bytes())
    assert summary['inventory']==tail.sha(new/'inventory.json')and summary['pairs']==40
    assert summary['driver']==tail.sha(new/'tests/paired_146.py')
    receipt=dict(inventory=summary['inventory'],previous=tail.sha(old/'inventory.json'),test=tail.sha(__file__),
        mixed=tail.sha(mixed),tail=tail.sha(new/'tests/tail_146.py'),versions=versions,model=False,languages={})
    for language in ('python','bun'):
        dest=path.with_name(path.stem+'-'+language+'.part.json')
        assert dest.parent.resolve()==path.parent and not dest.is_symlink()
        if dest.exists():
            saved=json.loads(dest.read_bytes())
            assert saved['inventory']==receipt['inventory']and saved['test']==receipt['test']and saved['mixed']==receipt['mixed']
            assert saved['language']==language and saved['report']==estimates(saved['rows'])
            receipt['languages'][language]=saved
            continue
        rows=[]
        with tempfile.TemporaryDirectory(dir=work,prefix=language+'-triple-')as f:
            req,alt,check=tasks(Path(f))[language]
            assert req==alt and check==['42'] and req[0]['language']==language
            orders=list(tail.orders())
            for block in range(0,len(orders),30):
                with ExitStack()as close:
                    clients=[None]*3
                    for i in orders[block]:
                        clients[i]=close.enter_context(Client(home,f,dirs[i]/'plugins/native-code-mode/agent.mjs'))
                        assert init(clients[i])==versions[i]
                        run(clients[i],req,check)
                    for order in orders[block:block+30]:
                        times=[None]*3
                        for i in order:
                            try:times[i]=run(clients[i],req,check)[0]
                            except Exception as exc:
                                import time
                                fail=path.with_suffix('.failure-'+str(time.time_ns())+'.json')
                                with fail.open('x',encoding='utf8') as log:
                                    json.dump(dict(language=language,arm=i,rows=rows,error=str(exc)[-360:]),log)
                                raise
                        rows.append({'order':order,'ms':times})
                    assert [init(c)for c in clients]==versions
        series=dict(inventory=receipt['inventory'],mixed=receipt['mixed'],language=language,result='42',verified=len(rows)*3,
            test=receipt['test'],rows=rows,report=estimates(rows))
        with dest.open('x',encoding='utf8')as stream:json.dump(series,stream,separators=(',',':'))
        print(language,series['report'],flush=True)
        receipt['languages'][language]=series
    with path.open('x',encoding='utf8') as stream:json.dump(receipt,stream,separators=(',',':'))
if __name__=='__main__':
    assert __debug__
    if len(sys.argv)==1:verify(Path(__file__).resolve().parents[1])
    else:main(*(Path(p).resolve()for p in sys.argv[1:]))
