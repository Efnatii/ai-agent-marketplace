"""Connections compete for one cache file but keep separate session authority."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
import bench as b
from pilot import get
from concurrent.futures import ThreadPoolExecutor
import threading, uuid
def run(label,n):
    assert label.isalnum() and n<=100
    base=b.B/('race-'+label+'.json')
    assert not base.exists()
    report={'tested':n*2,'verified':0,'mode':'two distinct connections, one store','engine':b.E.name,'failures':[]}
    missed=report['failures']
    try:
        with b.Client() as a,b.Client() as z,ThreadPoolExecutor(2) as pool:
            barrier=threading.Barrier(2,timeout=40)
            def burst(c,label):
                refs=[]
                failures=[]
                for i in range(n):
                    v='%s:%04d'%(label,i)
                    src='nodeRepl.write("'+v+'")'
                    barrier.wait()
                    r,w=c.call({'code':src})
                    rev=r['_meta'].get('native-execution/revision')
                    if get(r)!=v:failures.append([label,i,'output'])
                    if not rev:failures.append([label,i,'missing reference',r['_meta'].get('native-execution/source-warning')])
                    else:refs.append((rev['ref'],src))
                return refs,failures
            out=[pool.submit(burst,c,s) for c,s in ((a,'one'),(z,'two'))]
            for c,f in zip([a,z],out):
                expect,errors=f.result()
                missed.extend(errors)
                for ref,src in expect:
                    r,w=c.call({'edit':{'action':'show','ref':ref}},check=False)
                    if r.get('structuredContent',{}).get('code')!=src:missed.append(['show','source mismatch'])
                    else:report['verified']+=1
    finally:
        b.save('race-'+label,report)
        print(report['tested'],report['verified'],len(missed),missed[:2])
    assert report['tested']==report['verified'] and not missed
if __name__=='__main__':
    arg=sys.argv
    if len(arg)>3:b.P=Path(arg[3]);b.E=next((b.P/'native-releases').iterdir())
    run(arg[1],int(arg[2]))
