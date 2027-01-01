"""Local stdio integration. Requires a disposable prepared profile, never uses a user's token."""
import base64, hashlib, json, os, queue, subprocess, sys, threading, time, uuid
from pathlib import Path
sys.dont_write_bytecode = True
from cli_registration import env_for

ROOT=Path(__file__).resolve().parents[1]
PLUGIN=ROOT/'plugins/native-code-mode'
def unique():
    return str(uuid.uuid4())
def raw_text(result,stream="stdout"):
    s=result.get('structuredContent') or {}
    return (s.get(stream) or {}).get('text','') or '\n'.join(x['text'] for x in result.get('content',[]) if x.get('type')=='text')
def accepted(r):
    s=r.get('structuredContent') or {}
    assert not r.get('isError') and s.get('exit_code') in (None,0) and s.get('state') not in ['failed','interrupted'],raw_text(r)[:480]
    return s
def receipt(name,value):
    root=ROOT/'build'/'recheck61' if (ROOT/'SHA256SUMS.txt').is_file() else ROOT/'evidence'
    root.mkdir(exist_ok=True,parents=True)
    (root/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n','utf8')
    print(name,json.dumps(value,ensure_ascii=False)[:840],flush=True)

class Host:
    def __init__(self,home,plugin=PLUGIN,external=False,work=None):
        if not __debug__:
            raise RuntimeError('Запустите испытания без -O.')
        home=Path(home).resolve()
        assert (home/'.release61-lab').read_text(encoding='utf8').strip()=='synthetic-61'
        assert not (home/'auth.json').exists() and not (home/'state_5.sqlite').exists()
        self.home=home
        self.plugin=Path(plugin).resolve()
        self.session=unique()
        self.cwd=Path(work or home.parent/'project61').resolve()
        self.cwd.mkdir(parents=True,exist_ok=True)
        self.env=env_for(home)
        self.external=external
        if external:
            self.env.update(NATIVE_AGENT_HOME=str(home),NATIVE_WORKSPACE=str(self.cwd),NATIVE_HEADLESS='1')
        self.config=json.loads((home/'packages/native/runtimes.json').read_bytes())
        self.program=self.plugin/('agent.mjs' if external else 'server.mjs')
        self.proc=subprocess.Popen([self.config['node'],str(self.program)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW,env=self.env,cwd=self.cwd)
        self.errors=[]
        self.events=queue.Queue()
        self.counter=0
        self.received={}
        def watch():
            try:
                for line in self.proc.stdout:
                    p=json.loads(line)
                    if 'id' in p:self.events.put(p)
            finally:self.events.put(None)
        def err():
            for line in self.proc.stderr:
                self.errors.append(line.decode('utf8','replace')[-520:]);self.errors=self.errors[-12:]
        threading.Thread(target=watch,daemon=True).start()
        threading.Thread(target=err,daemon=True).start()
        try:
            self.greeting=self.wait(self.send('initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'native-recovery-test','version':'1'}}))
            self.send('notifications/initialized',{},False)
            self.tools={x['name']:x for x in self.wait(self.send('tools/list',{}))['tools']}
            assert 'js' in self.tools
        except BaseException:
            self.close()
            raise
    def send(self,method,params,reply=True):
        self.counter+=1
        m={'jsonrpc':'2.0','method':method,'params':params}
        if reply:m['id']=self.counter
        self.proc.stdin.write((json.dumps(m,ensure_ascii=False)+'\n').encode('utf8'))
        self.proc.stdin.flush()
        return self.counter
    def wait(self,i,timeout=45):
        deadline=time.monotonic()+timeout
        while i not in self.received:
            try:m=self.events.get(timeout=max(0,deadline-time.monotonic()))
            except queue.Empty:raise RuntimeError(('timeout',i,self.errors))
            if m is None:raise RuntimeError(('EOF',i,self.errors))
            assert m['id'] not in self.received
            self.received[m['id']]=m
        m=self.received.pop(i)
        if m.get('error'):raise RuntimeError(str(m['error'])[:500])
        return m['result']
    def chat(self,path=None):
        path=Path(path or self.cwd).resolve()
        path.mkdir(exist_ok=True)
        if self.external:return {}
        return {'threadId':unique(),'sessionId':self.session,
            'codex/sandbox-state':{'sandboxCwd':path.as_uri(),'permissionProfile':{'type':'disabled'},
               'useMxc':True,'useLegacyLandlock':False,'codexLinuxSandboxExe':None},
            'codex/sandbox-launcher':{'codexExecutable':str(binary(self.home))}}
    def request(self,who,params,tool='js',parent=None,call_id=None):
        method={'name':tool,'arguments':params}
        if not self.external:method['_meta']={**who,'callId':call_id or 'exec-'+unique(),'itemId':parent or unique()}
        return self.send('tools/call',method)
    def call(self,who,**kw):
        return self.wait(self.request(who,{'title':'Проверить результат','output_format':'raw',**kw}))
    def done(self,who,**kw):
        r=self.call(who,**kw)
        s=r.get('structuredContent') or {}
        if s.get('state')=='running':
            r=self.call(who,title='Дождаться результата проверки',job_id=s['job_id'],wait_total_ms=30000)
            assert (r.get('structuredContent') or {}).get('state')!='running'
        return r
    def profile(self,who):
        return accepted(self.call(who,op='profile'))['connection']['transport']
    def close(self):
        if self.proc.poll() is None:
            try:self.proc.stdin.close()
            except BrokenPipeError:pass
            self.proc.wait(timeout=24)
    def __enter__(self):return self
    def __exit__(self,*args):self.close()

def binary(home):
    from functools import lru_cache
    if not hasattr(binary,'value'):
        sys.path.insert(0,str(PLUGIN))
        import prepare
        binary.value=prepare.resolve_tools()/'codex.exe'
    return binary.value

def kill_own(c,meta):
    import psutil
    child=psutil.Process(meta['pid'])
    assert child.ppid()==c.proc.pid and child.name().lower()=='node.exe'
    assert Path(child.cmdline()[-1]).resolve().is_relative_to(c.plugin/'native-releases')
    assert Path(child.cmdline()[-1]).name=='native-worker.mjs'
    child.kill()
    child.wait(timeout=8)

def prove(home):
    with Host(home) as c:
        a,b,d=c.chat(),c.chat(),c.chat(c.cwd.parent/'project61-other')
        channels=[c.profile(who) for who in (a,b,d)]
        assert len({v['pid'] for v in channels})==3
        for i,chat in enumerate([a,b,d]):
            result=c.done(chat,language='python',code='same_name = '+str(i+17)+'\nprint(same_name)')
            accepted(result)
            assert str(i+17) in raw_text(result)
        # Lose a worker between two reads. No access to non-test processes.
        kill_own(c,channels[0])
        time.sleep(.18)
        responses=[c.request(a,dict(title='Сверить восстановление',op='profile',output_format='raw')) for _ in range(4)]
        infos=[accepted(c.wait(j)) for j in responses]
        assert len({r['connection']['transport']['pid'] for r in infos})==1
        assert infos[0]['transport_recovery']['replayed'] is False
        curr=infos[0]['connection']['transport']
        assert curr['generation']==2 and curr['id']==channels[0]['id']
        marker=c.cwd/('committed-'+unique()+'.txt')
        # Interrupt one deliberately slow reply after the write has committed.
        req=c.request(a,dict(title='Сохранить отметку ровно один раз',language='python',mode='isolated',
            args=[str(marker)],code='import sys,time\nwith open(sys.argv[1],"a") as f: f.write("1")\ntime.sleep(2.5)',yield_after_ms=9000,output_format='raw'))
        for _ in range(100):
            if marker.exists() and marker.stat().st_size:break
            time.sleep(.05)
        assert marker.read_bytes()==b'1'
        kill_own(c,curr)
        failed=c.wait(req)
        assert failed['isError'] and failed['structuredContent']==dict(state='interrupted',dispatched=True,replayed=False)
        other=[]
        for i,w in enumerate([b,d],1):
            val=c.done(w,language='python',code='print(same_name)')
            accepted(val)
            assert str(17+i) in raw_text(val)
            assert channels[i]==c.profile(w)
            other.append(i+17)
        recovery=c.profile(a)
        assert recovery['generation']==3
        r=c.done(a,language='python',code='print("Канал доступен")')
        accepted(r)
        assert 'Канал доступен' in raw_text(r)
        assert marker.read_bytes()==b'1'
        receipt('transport-61',dict(recoveries=2,parallel_probes=len(infos),new_workers=1,unconfirmed=failed['structuredContent'],
            writes=marker.stat().st_size,adjacent_values=other,workspace_count=2,home_isolated=True))
if __name__=='__main__':prove(sys.argv[1])
