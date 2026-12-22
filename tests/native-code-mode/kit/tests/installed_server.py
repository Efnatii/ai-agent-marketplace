"""Read the selected configuration and exercise a single temporary App Server connection.
No turns, inference, approvals, edits to the client, or attachment to user conversations."""
from pathlib import Path
import itertools,queue,sys,json,threading,os,re,subprocess,hashlib,time,tomllib
sys.dont_write_bytecode=True
from local_host import Rpc,pack,MODEL
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import install
def hash_obj(s):
    return hashlib.sha256(json.dumps(s,sort_keys=True,ensure_ascii=False,separators=(',',':'),default=str).encode()).hexdigest()
class Live(Rpc):
    def __init__(self,cli,profile,work):
        self.i=itertools.count(1); self.q=queue.Queue();self.events=[];self.work=work
        self.err=open(os.devnull,'wb')
        # Inherit the normal profile. Only the ephemeral connector's model and tier are pinned.
        args=[str(cli),'app-server','-c','model='+pack(MODEL),'-c','service_tier="default"']
        self.proc=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,
            env={**os.environ,'CODEX_HOME':str(profile)},cwd=work,creationflags=subprocess.CREATE_NO_WINDOW)
        def read():
            try:
                for line in self.proc.stdout:self.q.put(json.loads(line))
            finally:self.q.put(None)
        self.reader=threading.Thread(target=read,daemon=True)
        self.reader.start()
    def servers(self,tid):
        deadline=time.monotonic()+42
        last=None;changed=0
        while True:
            page={};out=[]
            while True:
                result=self.rpc('mcpServerStatus/list',dict(threadId=tid,detail='full',limit=100,**page))
                out.extend(result['data'])
                if not result.get('nextCursor'):break
                page=dict(cursor=result['nextCursor'])
            current=sorted((r['name'],len(r.get('tools',{})))for r in out)
            if current!=last:
                changed=time.monotonic()
                last=current
            if (time.monotonic()-changed>2.5 and any(name=='native_js' and n>0 for name,n in current)and
                all(n>0 for name,n in current if name=='native_js') and time.monotonic()>deadline-34)or time.monotonic()>deadline: return out
            time.sleep(.8)
def observe(profile,label,direct=False):
    assert __debug__ and re.fullmatch('[a-z0-9-]+',label)
    work=root/'work'/'Подключение'
    work.mkdir(parents=True,exist_ok=True)
    file=root/'evidence'/('app-server-'+label+'.json')
    assert not file.exists()
    before=install.read(profile/'config.toml')
    cfg=install.config(before)
    assert 'native_js' in cfg.get('mcp_servers',{})or cfg.get('plugins',{}).get(install.FULL,{}).get('enabled')
    cli=install.prepare.resolve_tools()/'codex.exe'
    evidence=dict(profile=hash_obj(str(profile)),test=install.digest(Path(__file__)),cli=install.digest(cli),
        config=install.hash_bytes(before),invariant=hash_obj(install.protected(cfg,profile)),started=time.time(),called=[],issues=[])
    client=Live(cli,profile,work)
    def capture(name,args):
        evidence['called'].append(name)
        return client.rpc(name,args,timeout=70)
    try:
        version=client.init()
        evidence['client']=version.get('userAgent','').split(' ')[0][:85]
        keys=('code_mode','code_mode_only','code_mode_only_strict_3p_tools','code_mode_tool_search')
        loaded=capture('config/read',dict(cwd=str(work),includeLayers=False))['config']
        evidence['effectiveFlags']={k:loaded.get('features',{}).get(k)for k in keys}
        evidence['effectivePolicy']=hash_obj({k:loaded.get(k)for k in ('sandbox_mode','approval_policy','windows','sandbox_workspace_write')})
        sources=capture('skills/list',dict(cwds=[str(work)],forceReload=True))['data']
        skills=[s for info in sources for s in info['skills'] if s['name'].split(':')[-1]=='native-execution']
        evidence['skills']=[dict(name=s['name'],enabled=s.get('enabled'),registered=Path(s['path']).resolve().is_relative_to(profile/'plugins/cache/native-local/native-code-mode'),
            hash=install.digest(Path(s['path'])))for s in skills]
        started=capture('thread/start',dict(model=MODEL,serviceTier='default',allowProviderModelFallback=False,cwd=str(work),ephemeral=True))
        assert started['model']==MODEL and started.get('serviceTier')in (None,'standard','default')
        tid=started['thread']['id']
        evidence['thread']=dict(id=hash_obj(tid),model=started['model'],speed='standard',
              sandbox=started['sandbox'].get('type'),approval=started['approvalPolicy'])
        servers=client.servers(tid)
        evidence['servers']={r['name']:dict(count=len(r.get('tools',{})),schema=hash_obj({k:[v.get('inputSchema'),v.get('outputSchema')]for k,v in sorted(r.get('tools',{}).items())}))for r in servers}
        native,=[r for r in servers if r['name']=='native_js']
        js=native.get('tools',{}).get('js',{})
        evidence['native']=dict(names=sorted(native.get('tools',{})),title=js.get('title'),keys=sorted(js.get('inputSchema',{}).get('properties',{})))
        def tool(name,args):
            try:
                obj=capture('mcpServer/tool/call',dict(threadId=tid,server='native_js',tool=name,arguments=args))
                if obj.get('isError'):evidence['issues'].append(['toolFailure',name,hash_obj(obj)])
                return obj
            except ValueError as ex:
                # The public protocol of some builds exposes this method only for app tools.
                evidence['issues'].append([name,str(ex)[:195]])
                return {}
        response=tool('native_settings',{})
        def connections(o):
            if isinstance(o,list):
                for v in o:yield from connections(v)
            elif isinstance(o,dict):
                if re.fullmatch('native-[a-zA-Z0-9.-]+',str(o.get('active',''))):
                    yield {k:o.get(k)for k in ('active','installed')}
                for v in o.values():yield from connections(v)
        evidence['versions']=list(connections(response))
        evidence['settingsKeys']=sorted(response.keys())
        uri=(js.get('_meta',{}).get('ui')or{}).get('resourceUri')
        if uri:
            try:
                doc=capture('mcpServer/resource/read',dict(threadId=tid,server='native_js',uri=uri))
                evidence['resource']=dict(size=len(pack(doc).encode()),hash=hash_obj(doc))
            except ValueError as ex:evidence['issues'].append(['resource',str(ex)[:180]])
        if direct:
            assert profile.is_relative_to(root/'work') and not (profile/'auth.json').exists()
            assert response and not response.get('isError')
            probes=[('python','print(6 * 7)'),('powershell','[Console]::WriteLine(6 * 7)'),('bun','const n: number = 6 * 7; console.log(n);'),('javascript','nodeRepl.write(6 * 7)')]
            evidence['computed']={}
            for lang,code in probes:
                spec=dict(title='Вычислить 6 × 7 · '+lang,code=code,output_format='raw')
                if lang!='javascript':spec['language']=lang
                obj=tool('js',spec)
                data=obj.get('structuredContent') or {}
                for retry in range(3):
                    if data.get('state')!='running':break
                    obj=tool('js',dict(title='Дождаться расчёта · '+lang,job_id=data['job_id'],wait_ms=12000,output_format='raw'))
                    data=obj.get('structuredContent') or {}
                raw=(data.get('stdout')or{}).get('text','')or '\n'.join(q['text']for q in obj.get('content',[])if q['type']=='text')
                evidence['computed'][lang]=dict(returned=bool(obj),ok=bool(obj) and not obj.get('isError') and raw.strip()=='42',
                     fields=sorted(obj),response=hash_obj(obj),error=raw[:260] if obj.get('isError') else None)
        evidence['approvalsGranted']=0
        evidence['unhandled']=[x[1]['method']for x in client.events if x[0]=='rejectedRequest']
        assert not any('turn/start'==action for action in evidence['called'])
    finally:
        client.close()
        evidence['processExit']=client.proc.returncode
        evidence['finished']=time.time()
        evidence['unchanged']=install.read(profile/'config.toml')==before
        with file.open('xb')as fp:fp.write(install.encode(evidence))
    print('config',evidence['unchanged'],'skill',[(e['enabled'],e['registered'])for e in evidence['skills']],'tools',len(evidence.get('native',{}).get('names',[])),
        'version',evidence.get('versions'),'samples',[(k,v['ok'])for k,v in evidence.get('computed',{}).items()],'issues',evidence['issues'][:1])
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('profile',type=Path)
    parser.add_argument('label')
    parser.add_argument('--exercise-direct',action='store_true',help='Only in an isolated test configuration')
    args=parser.parse_args()
    observe(args.profile.resolve(),args.label,args.exercise_direct)
