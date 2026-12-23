"""Exercise the real MCP transport in an isolated, read-only test profile."""
from pathlib import Path
import subprocess, threading, os, sys, json, queue, time, hashlib, contextlib
sys.dont_write_bytecode=True
BASE=Path(__file__).resolve().parents[1]
def read(p): return json.loads(Path(p).read_bytes().decode('utf-8-sig'))
def pack(o): return json.dumps(o,ensure_ascii=False,separators=(',',':'))
def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def send_json(p,o):
    with p.open('x',encoding='utf-8')as f: json.dump(o,f,ensure_ascii=False,indent=2)
class Client:
    def __init__(self,home,workspace,entry=None):
        self.home=Path(home).resolve(strict=True)
        self.cwd=Path(workspace).resolve(strict=True)
        self.entry=Path(entry or BASE/'plugins/native-code-mode/agent.mjs').resolve(strict=True)
        assert self.entry.name=='agent.mjs' and not (self.home/'auth.json').exists()
        assert read(self.home/'native-agent-profile.json')=={'policy':'workspace-read-v1'}
        rt=read(self.home/'packages/native/runtimes.json')
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(('CODEX_','NODE_','OPENAI_','ELECTRON_','MCP_'))}
        env.update(NATIVE_AGENT_HOME=str(self.home),NATIVE_WORKSPACE=str(self.cwd))
        self.proc=subprocess.Popen([rt['node'],str(self.entry)],cwd=self.cwd,env=env,stdin=-1,stdout=-1,stderr=-1,creationflags=subprocess.CREATE_NO_WINDOW)
        self.id=0;self.mail={};self.q=queue.Queue();self.stderr=[]
        def consume():
            for line in self.proc.stdout:
                try: self.q.put(json.loads(line))
                except Exception as e: self.q.put(e)
            self.q.put(None)
        def log():
            for line in self.proc.stderr:
                if len(self.stderr)<20:self.stderr.append(line.decode('utf8','replace')[:400])
        for f in (consume,log):threading.Thread(target=f,daemon=True).start()
        try:
            self.server=self.rpc('initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'native-contract','version':'1'}})['serverInfo']
            self.send('notifications/initialized',{},False)
            self.tools={x['name']:x for x in self.rpc('tools/list',{})['tools']}
        except BaseException:
            self.close()
            raise
    def send(self,method,params,reply=True):
        self.id+=1
        obj={'jsonrpc':'2.0','method':method,'params':params}
        if reply:obj['id']=self.id
        self.proc.stdin.write((pack(obj)+'\n').encode('utf8'));self.proc.stdin.flush()
        return self.id
    def wait(self,id,t=60):
        deadline=time.monotonic()+t
        while id not in self.mail:
            x=self.q.get(timeout=max(.02,deadline-time.monotonic()))
            if x is None or isinstance(x,Exception):raise RuntimeError((x,self.proc.poll(),self.stderr[-3:]))
            if 'id'in x:self.mail[x['id']]=x
        obj=self.mail.pop(id)
        if 'error' in obj:raise ValueError(obj['error'])
        return obj['result']
    def rpc(self,method,params):return self.wait(self.send(method,params))
    def invoke(self,params,tool='js'):
        return self.send('tools/call',dict(name=tool,arguments=params))
    def call(self,tool='js',**params):return self.wait(self.invoke(params,tool))
    def run(self,lang=None,code=None,**kw):
        if lang:kw['language']=lang
        if code is not None:kw['code']=code
        kw.setdefault('title','Проверить сеанс '+str(lang or 'Node.js'))
        kw.setdefault('output_format','raw')
        if lang or 'script_path' in kw:kw.setdefault('yield_after_ms',15000)
        return self.call(**kw)
    def until(self,r,seconds=30):
        start=time.monotonic()
        while (d:=r.get('structuredContent',{})).get('state') in ('running','stopping') and time.monotonic()-start<seconds:
            r=self.call(job_id=d['job_id'],title='Дождаться проверяемого задания',wait_ms=5000,output_format='raw')
        return r
    def close(self):
        self.proc.stdin.close()
        self.proc.wait(20)
    def __enter__(self):return self
    def __exit__(self,*a):self.close()
def content(r):
    return '\n'.join(c.get('text','') for c in r.get('content',[]) if c['type']=='text')
def compact(r):
    d=r.get('structuredContent')or{}
    meta=r.get('_meta',{})
    return dict(error=bool(r.get('isError')),state=d.get('state'),exit=d.get('exit_code'),stdout=d.get('stdout',{}).get('text','')[:440],stderr=d.get('stderr',{}).get('text','')[:400],text=content(r)[:380],recovery=d.get('recovery')or meta.get('native-execution/recovery'),detached=d.get('detached'),timing=meta.get('native-execution/session-timing'),lost=d.get('session_lost'))
