"""Run auditable Code Mode cells against one authentic, isolated marketplace installation."""
from pathlib import Path
import contextlib,hashlib,json,re,sys,time,os
sys.dont_write_bytecode=True
from installed_server import root,install
from local_host import local_host,pack,MODEL
from roundtrip import cell,result

def check(ok,what):
    if not ok: raise AssertionError(what)
def digest(file):return hashlib.sha256(Path(file).read_bytes()).hexdigest()
def load(path):return json.loads(Path(path).read_bytes())
def make(file,value):
    raw=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
    if file.exists():check(file.read_bytes()==raw,file.name)
    else:
        with file.open('xb') as f:f.write(raw)

class Audit:
    def __init__(self,label,name):
        check(__debug__ and label in ('local129','remote129') and re.fullmatch('[a-z0-9-]+',name),'Use a separate marketplace test home')
        self.folder=root/'work'/('mp-'+label)
        self.work=self.folder/'Задания'
        self.home=self.folder/'codex'
        self.packs=self.home/'packages/native'
        self.installed=self.home/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode/1.0.29'
        for p in (self.home,self.work,self.packs,self.installed):
            check(p.resolve(strict=True)==p and p.is_relative_to(root/'work'),'Test home must be local and unlinked')
        check(not(self.home/'auth.json').exists(),'No credentials in the test home')
        self.cli=install.prepare.resolve_tools()/'codex.exe'
        self.config=self.home/'config.toml'
        self.before=digest(self.config)
        self.attempt=self.folder/name
        self.attempt.mkdir()
        self.trace=self.attempt/'progress.json'
        self.log=dict(version='1.0.29',inventory=digest(root/'inventory.json'),cli=digest(self.cli),
                      harness=digest(__file__),fixture=digest(root/'tests/local_host.py'),inference=False,
                      endpoint='loopback',speed='standard',model=MODEL,connections=[],rows=[],calls=0,shell=0)
        self.validate()
    def validate(self):
        check(digest(self.config)==self.before and not(self.home/'auth.json').exists(),'Profile drift')
        installed=load(root/'inventory.json')
        for k,v in installed.items():
            if k.startswith('plugins/'):check(digest(self.installed/k.split('/',2)[2])==v,k)
        check(digest(self.packs/'packages.mjs')==digest(self.installed/'packages/native/packages.mjs'),'Manager drift')
    def save(self):
        out=self.trace.with_suffix('.next')
        make(out,self.log);os.replace(out,self.trace)
    def expect(self,key,expected,value):
        check(not any(i['key']==key for i in self.log['rows']),key+' repeated')
        ok=pack(expected)==pack(value) if not isinstance(expected,dict) else expected==value
        self.log['rows'].append(dict(key=key,want=expected,observed=value,ok=ok))
        self.save()
        check(ok,key+': '+pack(value)[:340])
    @contextlib.contextmanager
    def open(self,write=False,resume=None,*,desktop=False):
        self.validate()
        extra=['sandbox_mode="workspace-write"','sandbox_workspace_write.writable_roots='+pack([str(self.packs)]),
               'sandbox_workspace_write.network_access=false'] if write else []
        check(not (desktop and write),'Select one independent permission profile')
        # Explicit test option, never selected as a retry. The on-disk configuration stays unchanged.
        if desktop:extra=['sandbox_mode="danger-full-access"']
        k=len(self.log['connections'])
        with local_host(self.cli,self.home,self.work,self.attempt/f'host-{k}.log',extra) as(client,fixture):
            info=client.start(resume)
            sb=info['sandbox'];kind=sb['type']
            expected='dangerFullAccess' if desktop else ('workspaceWrite' if write else 'readOnly')
            check(kind==expected and (desktop or not sb.get('networkAccess')) and info['approvalPolicy']=='never','Sandbox')
            tid=info['thread']['id'];check(not resume or tid==resume,'Wrong thread resumed')
            server,=[m for m in client.catalog(tid) if m['name']=='native_js']
            entry=server['tools']['js']
            check(entry['inputSchema']['required']==['title'] and 'title' in entry['description'][:140],'Title not advertised')
            trace=dict(sandbox=kind,network=bool(desktop),resumed=bool(resume),verifiedTitles=0,cells=[])
            self.log['connections'].append(trace)
            self.c=client;self.tid=tid;self.entry=entry;self.traceitems={};self.save()
            yield tid
            history=client.rpc('thread/read',dict(threadId=tid,includeTurns=True))['thread']
            replay={e['id']:e['arguments'].get('title') for t in history['turns']for e in t['items']if e['type']=='mcpToolCall'}
            check(self.traceitems and all(replay.get(k)==v for k,v in self.traceitems.items()),'Title lost in saved history')
            trace['verifiedTitles']=len(self.traceitems);trace['replies']=len(fixture.requests)
            check(not fixture.failures and trace['replies']>0,'Local fixture failed')
        self.validate();self.save()
    def execute(self,caption,source,errors=0):
        before=len(self.c.events);started=time.monotonic()
        result_blocks,events=self.c.turn(self.tid,[source],name=caption,timeout=155)
        calls=[e for e in events if e['type']=='mcpToolCall']
        self.log['shell']+=sum(e['type']=='commandExecution' for e in events)
        check(self.log['shell']==0 and calls,'Missing Native calls or an unexpected Shell')
        titles={e['item']['id']:e['item']['arguments'].get('title')for k,e in self.c.events[before:] if k=='item/started'and e['item']['type']=='mcpToolCall'}
        steps=[]
        for item in calls:
            arg=item['arguments'];title=arg.get('title')
            check(item['server']=='native_js' and item['tool'] in ('js','exec_job','js_reset','exec_session_reset'),'Non-native method')
            check(isinstance(title,str) and 0<len(title.strip())<=80 and title not in ('Native','Python','Bun','PowerShell','JS') and title==titles.get(item['id']),'No action caption '+str(title))
            check(item['id'] not in self.traceitems,'Duplicate call ID')
            self.traceitems[item['id']]=title
            step=arg.get('op') or next((m for m in ['values','edit','job_ids','stream','job_id','catalog','script_path']if m in arg),arg.get('language','node'))
            steps.append(dict(tool=item['tool'],route=step,title=title,status=item['status']))
        self.log['calls']+=len(steps)
        self.log['connections'][-1]['cells'].append(dict(caption=caption,ms=round(1000*(time.monotonic()-started)),steps=steps))
        self.save()
        check(len(steps)==len(titles) and sum(s['status']=='failed' for s in steps)==errors and all(s['status'] in ('failed','completed') for s in steps),
              'Unexpected operations '+str(steps)[:450]+' '+str(result_blocks)[-400:])
        return result(result_blocks),calls
    def run(self,caption,batch,failed=()):
        check(batch and all(s.get('title') for s in batch),'Add a title to every branch')
        src=cell([{**p,'output_format':'raw'} for p in batch])
        rows,calls=self.execute(caption,src,len(failed))
        check(len(rows)==len(batch),'Wrong branch count')
        for idx,r in enumerate(rows):
            check(r.get('err')==(idx in failed) and 'reason'not in r and r.get('state') not in ('running','stopping','queued') and
                  (idx in failed or r.get('exit') in (0,None)),str(r)[:590])
        return rows
    def finish(self):
        self.validate()
        check(self.log['rows'] and all(row['ok'] for row in self.log['rows']),'Some checks failed')
        check(sum(c['verifiedTitles'] for c in self.log['connections'])==self.log['calls']>0,'History coverage')
        self.log.update(accepted=True,unchanged=True)
        self.save()
        print('accepted',len(self.log['rows']),'checks,',self.log['calls'],'Native calls,',len(self.log['connections']),'connections')
