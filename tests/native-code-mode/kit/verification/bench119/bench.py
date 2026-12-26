"""Read-only Native 1.0.15–16 workload. Never opens a live user chat, launches a model, or copies the user's history."""
from __future__ import annotations
import hashlib, os, sys, json, time, re, base64, queue, subprocess, threading, sysconfig, shutil
from collections import deque
from pathlib import Path
from time import perf_counter_ns as tick
from statistics import median
H=Path.home()/'.codex'
B=Path(__file__).resolve().parent
KIT=B.parents[1] if B.parent.name=='verification' else B.parent/'Native-Code-Mode'
P=Path(os.getenv('NATIVE_TEST_PLUGIN') or (KIT/'plugins/native-code-mode')).resolve()
HOME=B/'audit-home'
WORK=B/'corpus'
E=next((P/'native-releases').iterdir())
def js(p):return json.loads(p.read_text('utf-8-sig'))
def encode(obj):return json.dumps(obj,separators=(',',':'),ensure_ascii=False).encode('utf-8')
def ms(a,b=0):return round(((b or tick())-a)/1e6,4)
def save(name,data):
    x=B/(name+'.json')
    x.with_suffix('.new').write_bytes(encode(data))
    x.with_suffix('.new').replace(x)
def sha(b):return hashlib.sha256(b).hexdigest()
def flags():return dict(creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),shell=False)
def prepare():
    if os.name!='nt':raise RuntimeError('Requires Windows x64 + the installed 1.0.15+ plugin')
    if shutil.disk_usage(B).free<100*1024**2:raise RuntimeError('Need 100 MiB free for the synthetic bench')
    WORK.mkdir(exist_ok=True)
    pkg=HOME/'packages/native'
    pkg.mkdir(parents=True,exist_ok=True)
    (HOME/'config.toml').touch(exist_ok=True)
    cfg=H/'packages/native/runtimes.json'
    (pkg/cfg.name).write_bytes(cfg.read_bytes())
    (HOME/'native-agent-profile.json').write_text('{"policy":"workspace-read-v1"}',encoding='utf8')
    if not (pkg/'python/Scripts/python.exe').is_file():
        subprocess.run([sys._base_executable,'-I','-B','-m','venv','--without-pip',str(pkg/'python')],check=True,timeout=25,**flags())
    for i in range(4):
        (WORK/f'p{i}.json').write_bytes(encode([(i+3)*k%101 for k in range(256)]))
    return js(cfg)['node']
def submit_args(payload,form='raw'):
    return dict(name='js',arguments=dict(title='Сверить сумму по данным',output_format=form,**payload))
def content(r):
    return '\n'.join(v['text'] for v in r.get('content',[]) if v.get('type')=='text')
def sizes(r):
    return dict(text_bytes=len(content(r).encode()),structured_bytes=len(encode(r['structuredContent'])) if 'structuredContent'in r else 0,meta_bytes=len(encode(r['_meta'])) if '_meta' in r else 0,link_bytes=sum(len(encode(v))for v in r.get('content',[])if v.get('type')=='resource_link'))
class Client:
    def __init__(self,telemetry=False,*,workspace=None):
        self.node=prepare()
        root=Path(workspace).resolve(strict=True) if workspace else WORK
        env={k:v for k,v in os.environ.items()if k.upper()in {'PATH','SYSTEMROOT','WINDIR','SYSTEMDRIVE','USERPROFILE','USERNAME','HOMEDRIVE','HOMEPATH','LOCALAPPDATA','APPDATA','TEMP','TMP','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMW6432','PROGRAMDATA','PATHEXT','COMSPEC','PROCESSOR_ARCHITECTURE','NUMBER_OF_PROCESSORS'}}
        env.update(NATIVE_AGENT_HOME=str(HOME),NATIVE_WORKSPACE=str(root),NATIVE_HEADLESS=os.getenv('NATIVE_AUDIT_HEADLESS','1'))
        self.start=tick()
        self.q=queue.Queue()
        self.readable=threading.Event()
        self.readable.set()
        self.err=deque(maxlen=16)
        self.i=0
        self.pending={}
        self.nodes={}
        cmd=[self.node]
        if telemetry:cmd.extend(['--import',(B/'observe.mjs').as_uri()+('?observe=pressure' if telemetry=='pressure' else '')])
        cmd.append(str(P/'agent.mjs'))
        self.p=subprocess.Popen(cmd,cwd=root,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,**flags())
        def getresp():
            try:
                for line in self.p.stdout:
                    if not self.readable.wait(10): raise TimeoutError("pressure probe")
                    at=tick()
                    obj=json.loads(line)
                    if obj.get('id') is not None:self.q.put((obj,at,len(line)))
            finally:self.q.put(None)
        def err():
            for line in self.p.stderr:self.err.append(line.decode('utf-8','replace').strip()[:290])
        for fn in (getresp,err):threading.Thread(target=fn,daemon=True).start()
        try:
            v,self.init=self.one('initialize',dict(protocolVersion='2025-06-18',capabilities={},clientInfo=dict(name='native-audit-local',version='1.0.0')))
            self.version=v['serverInfo']
            self.capabilities=v['capabilities']
            self.send('notifications/initialized',{},True)
            v,self.tools=self.one('tools/list',{})
            self.spec=v['tools']
        except Exception:
            self.close()
            print(list(self.err)[-7:])
            raise
    def send(self,method,params,notification=False):
        self.i+=1
        msg=dict(jsonrpc='2.0',method=method,params=params)
        if not notification:msg.update(id=self.i)
        data=encode(msg)+b'\n'
        self.pending[self.i]=(tick(),len(data))
        self.p.stdin.write(data);self.p.stdin.flush()
        return self.i
    def many(self,ids):
        ret={}
        while len(ret)<len(ids):
            try:q=self.q.get(timeout=45)
            except queue.Empty:raise RuntimeError('No RPC response at 45s',list(self.err)[-3:])
            if q is None:raise RuntimeError('Server stopped',list(self.err)[-3:])
            resp,at,n=q
            rid=resp['id']
            if rid not in ids:raise AssertionError(('id mismatch',rid))
            r=resp.get('result')
            if r is None:raise RuntimeError(resp.get('error',{}))
            a,b=self.pending.pop(rid)
            ret[rid]=(r,dict(ms=ms(a,at),request=b,response=n))
        return [ret[x]for x in ids]
    def one(self,method,params):return self.many([self.send(method,params)])[0]
    def call(self,fields,form='raw',check=True):
        r,w=self.one('tools/call',submit_args(fields,form))
        if check and r.get('isError'):raise RuntimeError(content(r)[:340])
        return r,w
    def close(self):
        if self.p.stdin:self.p.stdin.close()
        try:self.p.wait(timeout=10)
        except subprocess.TimeoutExpired:self.p.terminate();self.p.wait(timeout=3)
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
def py(source,s='brief',**opts):
    return dict(language='python',session_id=s,code=source,**opts)
def sample(c):
    print(c.version,c.init,c.tools,[(x['name'],len(encode(x)))for x in c.spec])
    out={'version':c.version,'init':c.init,'list':c.tools,'schema':{v['name']:len(encode(v))for v in c.spec},'cases':[]}
    for lang,src in [('python','print(6*7)'),('powershell','[Console]::WriteLine(6*7)'),('node','nodeRepl.write(6*7)')]:
        fields=dict(code=src)
        if lang!='node':fields.update(language=lang,session_id='pilot')
        for tag in ['start','warm']:
            r,w=c.call(fields,check=False);d=r.get('structuredContent',{})
            if d.get('state')=='running':
                r,ww=c.call(dict(job_id=d['job_id'],wait_ms=12000),check=False);w['wait']=ww;d=r.get('structuredContent',{})
            print(lang,tag,w,content(r)[:155],list(d)[:9],d.get('stdout',{}).get('text','')[:20])
            out['cases'].append(dict(language=lang,stage=tag,wire=w,fields=sizes(r),ok=not r.get('isError')and '42'in(d.get('stdout',{}).get('text')or content(r))))
            if r.get('isError'):break
    save('pilot',out)
if __name__=='__main__':
    with Client() as client:sample(client)
