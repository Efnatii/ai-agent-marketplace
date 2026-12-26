"""Do not overwrite or exclude failed trials. Complete only missing jobs in the same profiles."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import traceback,time
from compare120 import b,measure,summary,shutil,HERE
def trace(exc):
    return dict(failure=type(exc).__name__,message=str(exc)[:182],stack=[(Path(q.filename).name,q.lineno,q.line)for q in traceback.extract_tb(exc.__traceback__)])
def main(old,new):
    source=HERE/'paired120b.json'
    d=b.js(source)
    assert d['inventory']=={key:b.sha((p.parents[1]/'inventory.json').read_bytes())for key,p in [('old',old),('new',new)]}
    assert d['script']==b.sha((HERE/'compare120.py').read_bytes()) and d['host']==b.sha((b.H/'packages/native/runtimes.json').read_bytes())
    problem=[(row,s)for row in d['rows']for s in row['order']if 'failure'in row[s]]
    assert [(r['pair'],s) for r,s in problem]==[(18,'new'),(18,'old'),(19,'old'),(19,'new')]
    case='paired120b-continued'
    out=HERE/(case+'.json')
    assert not out.exists()
    doc={'base':b.sha(source.read_bytes()),'script':b.sha(Path(__file__).read_bytes()),'attempts':[]}
    for row,side in problem:
        base=HERE/('paired120b-'+side+'-home/code-mode/native-tmp/retained-archive-v1.sqlite')
        assert base.resolve()==base and base.is_file()
        card=dict(pair=row['pair'],side=side,diskFreeBefore=shutil.disk_usage(base).free,initialSize=base.stat().st_size)
        try:
            result=measure(new if side=='new'else old,'paired120b-'+side,row['warm'])
        except Exception as e:
            result=trace(e)
            print(result,flush=True)
        card.update(result=result,diskFreeAfter=shutil.disk_usage(base).free,afterSize=base.stat().st_size)
        row[side]=result
        doc['attempts'].append(card)
        b.save(case,doc)
    assert all('failure'not in r['result']for r in doc['attempts'])
    doc['metrics_after_recovery']={k:summary(d['rows'],k)for k in d['metrics']}
    print('Recovered',len(doc['attempts']),'of',len(problem),doc['metrics_after_recovery']['archive'])
    b.save(case,doc)
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
