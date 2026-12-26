"""Check exact bytes and latency under several V8 launch options in dedicated Native processes."""
from pathlib import Path
from statistics import median
import sys,os,time,hashlib,subprocess,json
sys.dont_write_bytecode=True
R=Path(__file__).resolve().parent
P=Path(sys.argv[2]).resolve(strict=True)
tag=sys.argv[1]
here=R.parent/'bench116' if R.parent.name=='verification' else R/'bench'
sys.path.insert(0,str(here))
os.environ['NATIVE_TEST_PLUGIN']=str(P)
import bench as b
from streams import measure
from mapped import runtime,digest
b.HOME=here/('mixed-'+tag)
b.WORK=here/'mixed-data'
assert __debug__ and tag.isalnum()and not b.HOME.exists()
target=R/('mix-'+tag+'.json')
assert not target.exists()
initial=subprocess.Popen
def launch(cmd,*args,**kwargs):
    if Path(cmd[-1])==P/'agent.mjs' and size:
        cmd=[cmd[0],'--max-semi-space-size='+str(size),*cmd[1:]]
    return initial(cmd,*args,**kwargs)
b.subprocess.Popen=launch
def compact(s):
    return {k:s[k]for k in ('n','ms','requests','receipt','wire','method','fmt','multi')}
results={'version':b.js(P/'plugin.json')['version'],'entry':digest(P/'agent.mjs'),'engine':b.E.name,'cases':[],'ok':False}
try:
    with runtime():
        for wave in range(4):
            # A single reader and producer. Modalities exercise the widget stack and plain clients.
            os.environ['NATIVE_AUDIT_HEADLESS']=str(wave%2)
            for size in ([0,8]if wave in (0,3)else[8,0]):
                with b.Client()as c:
                    p=dict(wave=wave,limit=size,headless=bool(wave%2),results=[])
                    results['cases'].append(p)
                    c.call(b.py('print(42)'))
                    for n in (12000,12001,32769,65539,262144,1048576):
                        for fmt in ('raw','report','raw_view'):
                            p['results'].append(compact(measure(c,n,fmt)))
                    for n in (102402,1048576):
                        p['results'].append(compact(measure(c,n,'raw',False,True)))
                        p['results'].append(compact(measure(c,n,'raw',True,True)))
                    print(wave,size,len(p['results']),round(sum(s['ms']for s in p['results'])),flush=True)
    results['ok']=True
finally:
    target.write_bytes(b.encode(results))
