"""Evidence runner. Each assertion has a separate result. No client history needed."""
import sys, os, json
sys.dont_write_bytecode=True
import bench as b
from mapped import runtime,digest
from reuse_cases import controls
def run(label):
    assert __debug__ and label.isalnum()
    out=b.B/('e2e-'+label+'.json')
    assert not out.exists()
    results=[]
    data={'engine':b.E.name,'mode':'offline stdio','cases':results,'ok':False,'sources':{p.name:digest(p)for p in map(lambda x:b.B/x,['reuse_cases.py','four.py','e2e.py','pilot.py','streams.py','bench.py','mapped.py'])}}
    def check(name,**details):
        results.append(dict(name=name,**details))
    try:
        with runtime() as run:
            data['bun']=run
            with b.Client()as c:
                data['server']=c.version
                ref,pin=controls(c,check)
                with b.Client()as child:
                    for q in [b.py('print(0)',load_versions=pin),dict(edit={'action':'rerun','ref':ref},inputs={'factor':0},load_versions=pin)]:
                        r,_=child.call(q,check=False)
                        assert r.get('isError') and not r.get('structuredContent',{}).get('job_id')
                    check('second client cannot borrow ref or snapshot')
        data['ok']=True
    finally:
        out.write_bytes(b.encode(data))
        print('passed',len(results),'last',results[-1]['name'] if results else None,'complete',data['ok'])
if __name__=='__main__':run(sys.argv[1])
