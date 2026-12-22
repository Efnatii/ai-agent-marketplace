"""Deterministic, loopback-only Responses fixture and real Codex App Server transport.
Only fixed, locally supplied calls can be emitted. No provider keys or proxy.
"""
from pathlib import Path
import contextlib, hashlib, http.server, itertools, json, os, queue, re, secrets, subprocess, threading, time
from cli_registration import env_for
MODEL='openrouter/openrouter-free'
def pack(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def sha(x):return hashlib.sha256(x if isinstance(x,bytes) else pack(x).encode()).hexdigest()
def short_id():return secrets.token_hex(10)
def serialize(item,rid,model):
    if isinstance(item,list):
        # A single Responses message may dispatch several independent tools.
        # It is one model turn, even when the host happens to run them serially.
        assert item and all(v['type']=='function_call' for v in item)
        messages=[]
        for i,v in enumerate(item):
            events=[json.loads(line[6:]) for line in serialize(v,rid,model).decode().splitlines() if line.startswith('data: ')]
            if not i:messages.extend(events[:2])
            messages.extend(dict(event,output_index=i) for event in events[2:-1])
        messages.append({**events[-1],'response':{**events[-1]['response'],'output':item}})
        return ''.join('event: '+e['type']+'\ndata: '+pack(dict(e,sequence_number=i))+'\n\n' for i,e in enumerate(messages)).encode()
    call=item['type']
    state=dict(id=rid,object='response',created_at=int(time.time()),status='in_progress',model=model,output=[])
    events=[]
    def emit(kind,**extra):events.append(dict(type='response.'+kind,sequence_number=len(events),**extra))
    emit('created',response=state)
    emit('in_progress',response=state)
    key='input' if call=='custom_tool_call' else 'arguments'
    initial={**item,'status':'in_progress'}
    if call=='message':initial['content']=[]
    else:initial[key]=''
    emit('output_item.added',output_index=0,item=initial)
    if call=='message':
        content=item['content'][0]
        v=dict(output_index=0,item_id=item['id'],content_index=0)
        emit('content_part.added',**v,part={**content,'text':''})
        emit('output_text.delta',**v,delta=content['text'])
        emit('output_text.done',**v,text=content['text'])
        emit('content_part.done',**v,part=content)
    else:
        stem="custom_tool_call_input" if call=='custom_tool_call' else 'function_call_arguments'
        emit(stem+'.delta',item_id=item['id'],output_index=0,delta=item[key])
        emit(stem+'.done',item_id=item['id'],output_index=0,**{key:item[key]})
    emit('output_item.done',output_index=0,item=item)
    emit('completed',response={**state,'status':'completed','output':[item],'usage':dict(input_tokens=0,output_tokens=0,total_tokens=0)})
    return ''.join('event: '+e['type']+'\ndata: '+pack(e)+'\n\n' for e in events).encode()
class Fixture:
    def __init__(self):
        self.items=[]
        self.expect=None
        self.responses=[]
        self.requests=[]
        self.failures=[]
        self.token=short_id()
        owner=self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def do_POST(self):
                try:
                    if self.path!='/'+owner.token+'/v1/responses':raise ValueError('wrong endpoint')
                    body=self.rfile.read(int(self.headers['content-length']))
                    if self.headers.get('Content-Encoding')=='zstd':
                        import zstandard
                        body=zstandard.ZstdDecompressor().decompress(body,max_output_size=24*1024*1024)
                    req=json.loads(body)
                    item=owner.reply(req)
                    reply=serialize(item,'resp_'+short_id(),req['model'])
                except Exception as e:
                    owner.failures.append(str(e)[:280])
                    self.send_error(400,'Fixture rejected input')
                    return
                self.send_response(200)
                self.send_header('Content-Type','text/event-stream; charset=utf-8')
                self.send_header('Content-Length',str(len(reply)))
                self.send_header('Cache-Control','no-store')
                self.end_headers()
                self.wfile.write(reply)
        self.server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.daemon_threads=True
        self.url=f'http://127.0.0.1:{self.server.server_port}/{self.token}/v1'
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
    def reply(self,req):
        if req.get('model')!=MODEL or req.get('service_tier') not in (None,'default','standard'): raise ValueError('Wrong local test route or speed')
        row=dict(model=req['model'],speed=req.get('service_tier'),requestSha=sha(req),at=time.time_ns())
        self.requests.append(row)
        if len(self.requests)>150:raise ValueError('Unexpected repeated calls')
        if self.expect:
            matches=[x for x in req.get('input',[]) if x.get('call_id')==self.expect and x.get('type') in ('custom_tool_call_output','function_call_output')]
            if len(matches)!=1:raise ValueError('Missing unique output')
            out=matches[0]['output']
            self.responses.append(out)
            row['resultSha']=sha(out)
            self.expect=None
            hit=re.search(r'Script running with cell ID ([\w:-]{1,120})',out if isinstance(out,str) else pack(out))
            if hit:
                self.items.insert(0,dict(type='function_call',name='wait',namespace='functions',arguments=pack(dict(cell_id=hit[1],yield_time_ms=60000))))
        if self.items:
            self.expect='call_'+short_id()
            item={**self.items.pop(0),'id':'item_'+short_id(),'call_id':self.expect,'status':'completed'}
            row['call_id']=self.expect
            row['tool']=item['name']
            return item
        return dict(id='msg_'+short_id(),type='message',role='assistant',status='completed',content=[dict(type='output_text',text='Проверка завершена.',annotations=[])])
    def plan(self,sources):
        assert not self.items and self.expect is None
        self.items=[dict(type='custom_tool_call',name='exec',namespace='functions',input=src) if isinstance(src,str) else src for src in sources]
class Rpc:
    def __init__(self,cli,profile,work,fixture,log,extra=()):
        self.i=itertools.count(1)
        self.q=queue.Queue()
        self.events=[]
        self.fixture=fixture
        self.work=work
        self.err=log.open('xb')
        args=[str(cli),'app-server']
        for setting in (f'model={pack(MODEL)}','model_provider="fixture"',
            'model_providers.fixture.name="Offline conformance test"',
            f'model_providers.fixture.base_url={pack(fixture.url)}',
            'model_providers.fixture.wire_api="responses"','model_providers.fixture.requires_openai_auth=false',
            'model_providers.fixture.request_max_retries=0','model_providers.fixture.stream_max_retries=0',
            'service_tier="default"','features.code_mode=true','features.code_mode_only=true',
            'features.code_mode_tool_search=true','features.code_mode_only_strict_3p_tools=true',
            'sandbox_mode="read-only"','windows.sandbox="mxc"','approval_policy="never"',*extra):
            args.extend(['-c',setting])
        self.proc=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,
            env=env_for(profile),cwd=work,creationflags=subprocess.CREATE_NO_WINDOW)
        def read():
            try:
                for line in self.proc.stdout:self.q.put(json.loads(line))
            finally:self.q.put(None)
        self.reader=threading.Thread(target=read,daemon=True)
        self.reader.start()
    def send(self,data):
        self.proc.stdin.write((pack(data)+'\n').encode())
        self.proc.stdin.flush()
    def take(self,deadline):
        while time.monotonic()<deadline:
            try: msg=self.q.get(timeout=max(.05,deadline-time.monotonic()))
            except queue.Empty:break
            if msg is None:raise EOFError(f'Codex exited {self.proc.poll()}')
            if 'method' in msg and 'id' in msg:
                self.send({'id':msg['id'],'error':{'code':-32601,'message':'No interactive permissions in the fixture'}})
                self.events.append(('rejectedRequest',{'method':msg['method']}))
                continue
            if 'method' in msg:
                if hasattr(self,'clock_events') and msg['method'] in ('item/started','item/completed'):
                    event=msg.get('params',{}).get('item',{})
                    if event.get('type')=='mcpToolCall':
                        self.clock_events.append((msg['method'],event['id'],time.perf_counter_ns()))
                self.events.append((msg['method'],msg.get('params',{})))
            return msg
        raise TimeoutError('No matching RPC reply')
    def rpc(self,method,params=None,timeout=60):
        ident=next(self.i)
        self.send(dict(id=ident,method=method,params=params or {}))
        deadline=time.monotonic()+timeout
        while True:
            m=self.take(deadline)
            if m.get('id')==ident:
                if 'error' in m: raise ValueError(f"{method}: "+pack(m['error'])[:500])
                return m['result']
    def init(self):
        info=self.rpc('initialize',dict(clientInfo=dict(name='native_release_check',version='1.0'),capabilities=dict(experimentalApi=True)))
        self.send(dict(method='initialized'))
        return info
    def start(self,tid=None):
        opts=dict(model=MODEL,serviceTier='default',cwd=str(self.work),modelProvider='fixture')
        if tid:opts.update(threadId=tid,excludeTurns=True)
        result=self.rpc('thread/resume' if tid else 'thread/start',opts)
        assert result['model']==MODEL and result['modelProvider']=='fixture' and result.get('serviceTier') in (None,'default','standard')
        return result
    def catalog(self,tid):
        deadline=time.monotonic()+38
        while True:
            items=self.rpc('mcpServerStatus/list',dict(threadId=tid,detail='full',limit=100))['data']
            if any(row['name']=='native_js' and row.get('tools') for row in items) or time.monotonic()>=deadline:
                return items
            time.sleep(.8)
    def turn(self,tid,sources,name='Сверить воспроизводимый расчёт Native',timeout=130):
        first=len(self.events)
        before=len(self.fixture.responses)
        self.fixture.plan(sources)
        result=self.rpc('turn/start',dict(threadId=tid,input=[dict(type='text',text=name)],model=MODEL,serviceTier='default'))
        turn=result['turn']['id']
        deadline=time.monotonic()+timeout
        while True:
            completed=next((v['turn'] for k,v in self.events[first:] if k=='turn/completed' and v.get('threadId')==tid and v['turn']['id']==turn),None)
            if completed:break
            self.take(deadline)
        ops=[b['item'] for k,b in self.events[first:] if k=='item/completed' and b.get('turnId')==turn]
        if completed['status']!='completed' or self.fixture.failures:
            raise RuntimeError(f"status {completed['status']} {pack(completed.get('error'))[:350]} {self.fixture.failures}")
        return self.fixture.responses[before:],ops
    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait(timeout=10)
        finally:
            self.reader.join(2)
            self.err.close()
@contextlib.contextmanager
def local_host(cli,profile,work,log,extra=()):
    if (profile/'auth.json').exists(): raise ValueError('Use an isolated home')
    fixture=Fixture()
    try:
        rpc=Rpc(cli,profile,work,fixture,log,extra)
        try:
            rpc.init()
            yield rpc,fixture
        finally:rpc.close()
    finally:fixture.close()
