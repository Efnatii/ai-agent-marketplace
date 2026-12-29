"""Compare real, identical MCP calls with and without the opt-in UI. Do not set this on Codex."""
from pathlib import Path
import hashlib,os,sys,tempfile
sys.dont_write_bytecode=True
plugin,home,parent,dest=[Path(s).resolve() for s in sys.argv[1:]]
root=plugin.parents[1]
sys.path.insert(0,str(root/'tests'))
from session_client import Client,pack,digest,send_json
import paired_146 as common
def size(v):return len(pack(v).encode())
def execute(headless,folder,tasks):
    old=os.environ.get('NATIVE_HEADLESS')
    try:
        os.environ['NATIVE_HEADLESS']='1' if headless else '0'
        c=Client(home,folder,plugin/'agent.mjs')
    finally:
        if old is None:os.environ.pop('NATIVE_HEADLESS',None)
        else:os.environ['NATIVE_HEADLESS']=old
    rows=[]
    class Sample:
        invoke=c.invoke
        def wait(self,handle):
            r=c.wait(handle)
            self.follow=[]
            job=None
            while (d:=r.get('structuredContent') or {}).get('state') in ('running','stopping'):
                job=job or d['job_id']
                assert d['job_id']==job and len(self.follow)<4 and not r.get('isError')
                self.follow.append(size(r))
                r=c.call(title='Дождаться той же операции',job_id=job,wait_ms=15000,output_format='raw')
            self.answer=r
            return r
    with c:
        assert common.init(c)=='1.0.53'
        measured=Sample()
        for turn in range(3):
            for name,(a,b,want) in tasks.items():
                assert a==b and len(a)==1
                _,calls,tx,rx=common.run(measured,a,want)
                r=measured.answer
                meta=r.get('_meta') or {}
                rows.append(dict(n=turn,key=name,tx=tx,rx=rx,calls=calls,meta=size(meta),intermediate=measured.follow,
                    content=size(r.get('content',[])),widget='ui' in meta,
                    batch=size(meta.get('native-execution/latest-batch',{}))))
    return rows
assert __debug__ and not dest.exists() and not (home/'auth.json').exists()
with tempfile.TemporaryDirectory(dir=parent,prefix='wire-')as scratch:
    cases=common.tasks(Path(scratch))
    ui,headless=[execute(flag,Path(scratch),cases)for flag in (False,True)]
for a,b in zip(ui,headless,strict=True):
    assert (a['n'],a['key'],a['tx'])==(b['n'],b['key'],b['tx'])
    assert a['calls']==b['calls']==1 and not b['widget'] and b['batch']==2
assert any(row['widget'] and row['batch']>500 for row in ui)
total=lambda data:sum(r['rx']for r in data)
assert total(ui)>total(headless)
send_json(dest,dict(inventory=digest(root/'inventory.json'),source=digest(common.__file__),
                    model=False,units='UTF-8 JSON response bytes',ui=ui,headless=headless))
print(len(ui),total(ui),total(headless),[[q['content'],q['meta'],q['batch']]for q in ui if q['key']=='node'])
