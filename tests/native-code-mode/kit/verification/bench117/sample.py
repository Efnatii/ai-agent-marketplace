"""Exercise a selected immutable plugin tree, stress the job cache with one client and four lanes.
Only synthetic payloads. Save lengths and digests instead of console streams."""
from pathlib import Path
from statistics import median
import subprocess,shutil,tempfile,contextlib
import sys,os,hashlib,json,re,ctypes,uuid,time
sys.dont_write_bytecode=True
from ctypes import wintypes as w
R=Path(__file__).resolve().parent
P=Path(sys.argv[3]).resolve(strict=True)
logs=Path(sys.argv[4]).resolve(strict=True)
assert logs.is_dir() and not logs.is_relative_to(P)
folder=P/'native-releases'
engine,=folder.iterdir()
version=json.loads((P/'plugin.json').read_bytes())['version']
assert (version,engine.name) in {('1.0.16','native-b7876cdd970ff972'),('1.0.17','native-2534e2d1d1263386')}
lib=R.parent/'bench116' if R.parent.name=='verification' else R/'bench'
sys.path.insert(0,str(lib))
os.environ['NATIVE_TEST_PLUGIN']=str(P)
import bench as b
from mapped import runtime,digest
from streams import signal,getpage
assert __debug__ and b.P==P and b.E==engine
assert 'export const CONNECTION_CAPACITY = 32;' in (b.E/'native-language-sessions.mjs').read_text('utf8')
class Mem(ctypes.Structure):
    _fields_=[('cb',w.DWORD),('faults',w.DWORD)]+[(name,ctypes.c_size_t)for name in ('peak','rss','npPeak','np','ppPeak','pp','p','pagePeak','private')]
query=ctypes.WinDLL('Psapi.dll').GetProcessMemoryInfo
query.argtypes=[w.HANDLE,ctypes.POINTER(Mem),w.DWORD]
query.restype=w.BOOL
def report(c):
    m=Mem()
    m.cb=ctypes.sizeof(Mem)
    assert query(int(c.p._handle),ctypes.byref(m),m.cb)
    return dict(rss=m.rss,private=m.private,peakRss=m.peak)
def get(d,label):
    assert d['state']=='completed'and d['exit_code']==0,(label,d.get('state'),d.get('exit_code'))
    return d
def run(iters,tag):
    assert tag.isalnum()and 1<=iters<=1024
    dst=logs/('long-'+tag+'.json')
    assert not dst.exists()
    b.HOME=b.B/'profile'
    assert not b.HOME.exists() and b.HOME.resolve()==b.HOME
    b.WORK=b.B/'data'
    out=dict(version=version,code=digest(Path(__file__)),engine=b.E.name,entry=digest(P/'server.mjs'),
             policy='workspace-read-v1',inference=False,rows=[],checks=[],memory=[],samples=[],initial=0,ok=False)
    pending={}
    ref='capacity-'+uuid.uuid4().hex[:10]
    def check(c,name,head):
        status={'stage':name,'jobs':0,'bytes':0,'pages':0,'digests':[]}
        for d,checks in head:
            for kind,(length,sha)in checks.items():
                h=hashlib.sha256();at=0
                while at<length:
                    msg,_=getpage(c,d,kind,at)
                    assert msg and len(msg)<=32768
                    h.update(msg);at+=len(msg);status['pages']+=1
                assert at==length and h.hexdigest()==sha
                status['bytes']+=length
                status['digests'].append([kind,length,sha])
            status['jobs']+=1
        out['checks'].append(status)
        print(name,status['jobs'],'jobs',status['bytes'],'bytes',status['pages'],'pages',flush=True)
    def remember(d,streams):
        record={}
        for k,payload in streams.items():
            h=b.sha(payload);n=len(payload)
            assert d['streams'][k]['bytes']==n and d['streams'][k]['sha256']==h,(k,n)
            record[k]=(n,h)
        return ({'job_id':d['job_id'],'streams':d['streams']},record)
    src="""import sys
for file,n in zip((sys.stdout.buffer,sys.stderr.buffer),native_values['size']):
    file.write((bytes(range(256))*(n//256+1))[:n])"""
    calc="""# A persisted input parameter must not be mistaken for a result.
counter16 = globals().get('counter16', 0)+1
print(native_values['part'],native_values['seq'],counter16, sum(native_values['x']))"""
    try:
        with runtime(),b.Client()as c:
            assert Path(c.p.args[-1])==P/'agent.mjs' and list(c.p.args[1:-1])==prefix
            out.update(node=digest(Path(c.node)),prefix=prefix,init=c.init['ms'],listing=c.tools['ms'])
            out['memory'].append(report(c))
            head=[]
            for pair in [(11999,12000),(12000,12001),(12001,65539),(130115,100103)]:
                resp,wire=c.call(b.py(src,inputs={'size':list(pair)},yield_after_ms=14500))
                if not head:out['cold']=b.ms(c.start)
                d=get(signal(resp),'initial')
                head.append(remember(d,{kind:(bytes(range(256))*(n//256+1))[:n]for kind,n in zip(('stdout','stderr'),pair)}))
            out['initial']=len(head)
            check(c,'live',head)
            t=time.perf_counter()
            saved=[]
            for k in range(iters+1):
                req=[]
                for lane in range(4):
                    x=[lane,k,3,5,-12]
                    arg=dict(session_id='lane'+str(lane),inputs={'part':lane,'seq':k,'x':x},yield_after_ms=14500)
                    if k==0:arg.update(language='python',code_ref=ref+str(lane),code=calc)
                    else:arg.update(edit={'action':'rerun','ref':ref+str(lane)})
                    req.append(b.submit_args(arg))
                t0=time.perf_counter_ns()
                jobs=c.many([c.send('tools/call',r)for r in req])
                group=round((time.perf_counter_ns()-t0)/1e6,3)
                assert len(jobs)==4
                for lane,(result,wire)in enumerate(jobs):
                    if result.get('isError'):raise RuntimeError(str((lane,k))+b.content(result)[:165])
                    d=get(signal(result),k)
                    v=(str(lane)+' '+str(k)+' '+str(k+1)+' '+str(lane+k-4)).encode()
                    actual=d['stdout']['text'].strip().encode()
                    assert actual==v,(lane,k,actual[:92],v)
                    assert d['source_revision']['version']==1
                    ref_job=remember(d,{'stdout':d['stdout']['text'].encode()})
                    k1=ref_job[0]['job_id']
                    assert k1 not in pending
                    pending[k1]=None
                    out['rows'].append([lane,k,wire['ms'],wire['request'],wire['response'],ref_job[1]['stdout'][1]])
                    if k in {0,1,15,iters//2,iters-1,iters}:saved.append(ref_job)
                if k%16==0 or k==iters:out['memory'].append(report(c))
                out['samples'].append(group)
                if k>0 and k%(256 if iters>200 else 64)==0:check(c,'after-'+str(k*4),head)
            check(c,'final',head+saved)
            out['seconds']=round(time.perf_counter()-t,3)
            out['elapsed']=b.ms(c.start)
            out['requests']=c.i-3
            out['warmMedianFirst']=median(out['samples'][1:17])
            out['warmMedianLast']=median(out['samples'][-16:])
        out['ok']=True
    finally:
        out['unique']=len(pending)
        dst.write_bytes(b.encode(out))
        print('successful',out['ok'],out['unique'],'in 4 lanes',out.get('warmMedianFirst'),out.get('warmMedianLast'))

# The unmodified 1.0.16 client drives both versions. Launch agent.mjs with the
# candidate's declared Codex memory option to isolate the handler from the UI.
prefix=b.js(P/'.mcp.json')['mcpServers']['native_js']['args'][:-1]
assert prefix==([] if version=='1.0.16' else ['--max-semi-space-size=8'])
popen=subprocess.Popen
def launch(args,*a,**kw):
    if Path(args[-1])==P/'agent.mjs':
        assert len(args)==2
        args=[args[0],*prefix,args[1]]
    return popen(args,*a,**kw)
b.subprocess.Popen=launch
if __name__=='__main__':
    assert 1<=int(sys.argv[1])<=1024 and re.fullmatch('[a-zA-Z0-9]+',sys.argv[2])
    assert shutil.disk_usage(logs).free>2*1024**3
    b.B=Path(tempfile.mkdtemp(prefix='active-',dir=logs))
    try:
        run(int(sys.argv[1]),sys.argv[2])
    finally:
        # The venv has no pip. The single temporary Bun link has already been
        # released by runtime(). Only this invocation's private scratch remains.
        assert b.B.resolve()==b.B and b.B.parent==logs and b.B.name.startswith('active-')
        assert all(not f.is_symlink() and not getattr(f,'is_junction',lambda:False)() for f in b.B.rglob('*'))
        shutil.rmtree(b.B)

