"""MCP SDK integration across two distinct, intentionally limited sessions."""
from __future__ import annotations
from pathlib import Path
import asyncio,base64,hashlib,importlib.metadata,json,os,socket,sys,time,traceback
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'examples'))
from native_client import connect,launch,stream,finish,checked,text_of,CallFailed,main as sample
sha=lambda v:hashlib.sha256(v).hexdigest()
async def test(home,out):
    assert __debug__ and home.is_relative_to(root/'work') and out.is_relative_to(root/'evidence') and not out.exists()
    conf=json.loads((home/'native-mcp.json').read_text('utf-8-sig'))['mcpServers']['native_js']
    info=dict(client=importlib.metadata.version('mcp'),entry=sha(Path(conf['args'][0]).read_bytes()),sdk=sha((root/'examples/native_client.py').read_bytes()),
              version=json.loads((Path(conf['args'][0]).parent/'plugin.json').read_bytes())['version'],groups=[],ok=False)
    def save():out.write_text(json.dumps(info,ensure_ascii=False,indent=2),'utf8')
    def require(name,ok,**evidence):
        info['groups'].append(dict(name=name,ok=bool(ok),**evidence));save()
        if not ok:raise AssertionError(name+' '+str(evidence)[:260])
    async def direct(cli,language,code,**kw):
        raw=await launch(cli,'Вычислить значение · '+language,code,language,**kw)
        return await finish(cli,raw)
    def value(r):
        data=r.structuredContent
        return (data['stdout']['text'] if data and 'stdout'in data else text_of(r)).strip()
    try:
        await sample(home)
        require('portable client uses three runtimes and passes results to Node',True)
        async with connect(home) as a,connect(home) as b:
            names=[t.name for t in (await a.list_tools()).tools]
            require('one launch tool and explicit lifecycle controls',names.count('js')==1 and {'exec_job','exec_wait','exec_output','exec_session_reset','js_reset'}<=set(names),tools=names)
            assignments={
              'node':('const userState="TAG";nodeRepl.write(userState)','nodeRepl.write(userState)'),
              'python':('user_state="TAG"\nprint(user_state)','print(user_state)'),
              'powershell':('$userState="TAG"\nWrite-Output $userState','Write-Output $userState'),
              'bun':('const userState: string="TAG";console.log(userState)','console.log(userState)')}
            async def namespace(client,tag,first):
                async def run(lang,pair):
                    args={'source_type':'typescript'}if lang=='bun' and first else {}
                    r=await direct(client,lang,pair[0 if first else 1].replace('TAG',tag),**args)
                    return value(r)
                seen=await asyncio.gather(*(run(lang,pair)for lang,pair in assignments.items()))
                require(tag+(' assign'if first else ' retain'),seen==[tag]*4,seen=seen)
            for fresh in (True,False):await asyncio.gather(namespace(a,'A',fresh),namespace(b,'B',fresh))
            r=await a.call_tool('exec_session_reset',dict(title='Сбросить лишь Python A',language='python'))
            require('reset Python A',not r.isError)
            r=await direct(a,'python','print("user_state" in globals())')
            require('Python A cleared',value(r)=='False')
            await namespace(b,'B',False)
            for lang,pair in assignments.items():
                if lang=='python':continue
                require('A retained '+lang,value(await direct(a,lang,pair[-1]))=='A')
            src="import time,sys\ntime.sleep(1.0)\nsys.stdout.buffer.write(('Э7·🔎\\r\\n'*19000+'ПОСЛЕДНЯЯ-42').encode())\nsys.stderr.buffer.write(('Предупреждение\\n'*3000).encode())"
            original=await launch(a,'Проверить длинный процесс',src,'python',mode='isolated',yield_after_ms=0)
            job=original.structuredContent['job_id']
            require('running',original.structuredContent['state']=='running')
            # B must not observe or cancel A even though the same package profile is used.
            blocked=[]
            for name,args in [('js',dict(wait_ms=0)),('js',dict(stream='stdout',offset=0)),('exec_job',dict(action='cancel'))]:
                other=await b.call_tool(name,dict(title='Сверить изоляцию',job_id=job,output_format='raw',**args))
                blocked.append(bool(other.isError and not other.structuredContent and 'ПОСЛЕДНЯЯ'not in text_of(other)))
            require('other connection cannot observe or cancel a job',all(blocked),blocked=blocked)
            during=await direct(a,'node','nodeRepl.write(21+21)')
            require('other work during background job',value(during)=='42')
            result=await finish(a,original)
            require('finished',result.structuredContent['job_id']==job and result.structuredContent['exit_code']==0)
            for k,raw in [('stdout',('Э7·🔎\r\n'*19000+'ПОСЛЕДНЯЯ-42').encode()),('stderr',('Предупреждение\n'*3000).encode())]:
                actual=await stream(a,result,k)
                require(k+' exact',actual==raw,bytes=len(actual),digest=sha(actual))
            r=await a.call_tool('js',dict(title='Не запускать код при ожидании',job_id=job,code='nodeRepl.write("unexpected")',wait_ms=1200))
            require('mixed calls rejected',r.isError and 'unexpected'not in text_of(r),sample=text_of(r)[:132])
            r=await a.call_tool('js',dict(title='Отказ вне диапазона',job_id=job,wait_ms=15001))
            require('wait bound',r.isError and '15000'in text_of(r))
            r=await a.call_tool('js',dict(title='Проверить лишённый stderr выход',language='python',mode='isolated',code='raise SystemExit(7)',output_format='raw',yield_after_ms=14000))
            require('nonzero and empty stderr',r.isError and r.structuredContent['exit_code']==7 and not r.structuredContent.get('stderr',{}).get('text',''))
            r=await launch(a,'Начать отдельную задачу','import time\ntime.sleep(18)','python',mode='isolated',yield_after_ms=0)
            stopid=r.structuredContent['job_id']
            c=await a.call_tool('exec_job',dict(title='Остановить задачу',job_id=stopid,action='cancel',wait_ms=10000,output_format='raw'))
            after=await a.call_tool('js',dict(title='Проверить остановку',job_id=stopid,wait_ms=0,output_format='raw'))
            statuses=[(y.structuredContent or {}).get('state')for y in (c,after)]
            require('cancel confirmed separately',statuses==['cancelled','cancelled'],states=statuses)
            require('cancel request succeeded while execution was interrupted',
                    not c.isError and after.isError and c.structuredContent['job_id']==stopid==after.structuredContent['job_id'])
            again=await a.call_tool('exec_job',dict(title='Повторить запрос завершённой отмены',job_id=stopid,action='cancel',wait_ms=0,output_format='raw'))
            require('cancel acknowledgement is idempotent',not again.isError and again.structuredContent.get('state')=='cancelled')
            await namespace(b,'B',False)
            # Controlled loopback only. No DNS, no internet endpoint, no credentials.
            listener=socket.socket()
            try:
                listener.bind(('127.0.0.1',0));listener.listen(1)
                port=listener.getsockname()[1]
                listener.settimeout(1)
                def verify_receiver():
                    # Measure reachability from the process holding the listener.
                    with socket.create_connection(('127.0.0.1',port),timeout=1) as control:
                        conn,addr=listener.accept()
                        with conn:return addr[1]==control.getsockname()[1]
                require('receiver accepts the local control',verify_receiver())
                test_code='import socket\ns=socket.socket()\ns.settimeout(1.5)\ntry:\n    print(s.connect_ex(("127.0.0.1",'+str(port)+')))\nfinally:\n    s.close()'
                r=await direct(a,'python',test_code)
                try:
                    accepted,_=listener.accept()
                    accepted.close()
                    received=True
                except socket.timeout:received=False
                # WSAEWOULDBLOCK (10035) alone does not establish a policy denial.
                # Confirm that no connection arrived between two working controls.
                control=verify_receiver()
                require('loopback test did not reach receiver',value(r)in('10013','13','10035','10060') and not received and control,
                        connectCode=value(r),received=received,controlAfter=control,explicitAccessDenied=value(r)in('10013','13'))
            finally:listener.close()
        info['ok']=True
    except BaseException as ex:
        def causes(e):
            if isinstance(e,BaseExceptionGroup):return sum((causes(k)for k in e.exceptions),[])
            return [str(e)[:320]]
        info['errors']=causes(ex)
        print(info['errors'])
        raise
    finally:
        save()
        print(len(info['groups']),'groups',info['ok'])
if __name__=='__main__':asyncio.run(test(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve()))
