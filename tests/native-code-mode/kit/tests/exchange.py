"""Exercise typed Native transfers using a real MCP transport, without using a model."""
from session_client import *
import re
VALUE={'empty':None,'flag':False,'numbers':[0,True,2**90,-(2**72),1.125],'s':'Привет 🌎\0\n"путь"','a':[],'A':[5],
       '__proto__':{'array':[None]},'bytes':bytes([0,128,255]), 'iso':'2001-01-01T00:00:00Z','':{}}
def ok(r):
    assert not r.get('isError'),compact(r)
    return r.get('structuredContent',{})
def out(r):
    ok(r)
    x=compact(r)
    return (x['stdout'] or x['text']).strip()
def run(home,work,target):
    assert __debug__
    target=Path(target);assert not target.exists()
    receipt=dict(server=digest(BASE/'plugins/native-code-mode/agent.mjs'),test=digest(Path(__file__)),cases=[],ok=False)
    def note(name,**kw):
        receipt['cases'].append(dict(name=name,**kw));print(name,kw,flush=True)
    def denied(fn,needle):
        try:
            ans=fn();assert ans.get('isError'),compact(ans)
            msg=content(ans)
        except ValueError as e:msg=str(e)
        assert needle.lower() in msg.lower(),(needle,msg[:190])
    try:
      with Client(home,work) as c:
        def invoke(lang,code,**kw):
            return c.until(c.run(lang,code,**kw))
        def load(key):
            return out(invoke('python','print(native_values['+repr(key)+']=='+repr(VALUE)+')',load_values=[key]))
        def listing():return ok(c.call(values='list',output_format='raw'))['values']
        # Keep the literal probe out of the (legitimately recorded) source code.
        shared=invoke('python','native_send('+ascii(VALUE)+')\nprint("sent")',save_as='start')
        assert out(shared)=='sent' and 'Привет' not in pack(shared)
        meta=ok(shared)['transfer']['saved']
        assert meta['name']=='start' and meta['version']>0
        note('published outside the output',bytes=meta['bytes'])
        lanes=[('powershell',"$NativeExport = $NativeValues['start']"),('bun','nativeSend(nativeValues.start)'),(None,'nativeSend(nativeValues.start)'),('python','native_send(native_values["start"])')]
        for lang,code in lanes:
            key=lang or 'node'
            r=invoke(lang,code,session_id='copy',load_values=['start'],save_as=key)
            assert ok(r)['transfer']['saved']['name']==key
            assert 'Привет' not in pack(r) and 'native-node-process-v1:' not in content(r)
            assert load(key)=='True'
            note('roundtrip '+key,types=['bool','null','UTF-8','large integer','number','bytes','array','object'])
        # One value goes through all engines, with additional transformations.
        ok(invoke('powershell',"$NativeExport = @{value=$NativeValues['start']['numbers'][2]+1; blob=$NativeValues['start']['bytes']}",load_values=['start'],save_as='next'))
        ok(invoke(None,'nativeSend([nativeValues.next.value+1n,nativeValues.next.blob])',load_values=['next'],save_as='chain'))
        ok(invoke('bun','nativeSend([nativeValues.chain[0]+1n,nativeValues.chain[1]])',load_values=['chain'],save_as='last'))
        assert out(invoke('python',"print(native_values['last']==[2**90+3,bytes([0,128,255])])",load_values=['last']))=='True'
        note('Python to PowerShell to Node to Bun to Python')
        # Check script_path separately. Its sandbox entrypoints differ from inline kernels.
        for lang,ext,source in [('python','py',"native_send(native_values['start'])"),
                                ('node','mjs','globalThis.nativeSend(globalThis.nativeValues.start)'),
                                ('bun','ts','nativeSend(nativeValues.start)')]:
            entry=Path(work)/('native-file-transfer.'+ext)
            if not entry.exists():entry.write_text(source,encoding='utf-8')
            assert entry.read_text('utf-8')==source
            name='file'+lang
            ans=c.until(c.call(title='Передать значение через файл',script_path=str(entry),load_values=['start'],save_as=name,output_format='raw',yield_after_ms=12000))
            assert ok(ans)['transfer']['saved']['name']==name and load(name)=='True'
            note('script transfer '+lang)
        denied(lambda:invoke('python','print(9)',load_values=['unknown']),'не выполнялся')
        denied(lambda:invoke('python',"native_send(12)",save_as='start'),'не выполнялся')
        assert load('start')=='True'
        note('missing input and conflict before dispatch')
        starting=c.run('python','import time;time.sleep(1.2);native_send(731)',save_as='deferred',yield_after_ms=0)
        d=ok(starting)
        assert d['state']=='running' and d['transfer']['pending']==dict(name='deferred',job_id=d['job_id'])
        status=ok(c.call(values='list',output_format='raw'))
        assert d['transfer']['pending'] in status['pending']
        early=c.call(title='Проверить недоступное значение',code='nodeRepl.write("unexpected")',load_values=['deferred'],output_format='raw')
        assert early.get('isError') and d['job_id'] in content(early) and 'ещё готовится' in content(early),compact(early)
        published=ok(c.until(starting))
        assert published['transfer']['saved']['name']=='deferred'
        assert not ok(c.call(values='list',output_format='raw')).get('pending')
        assert out(invoke(None,'nodeRepl.write(String(nativeValues.deferred))',load_values=['deferred']))=='731'
        note('pending gives exact job id and completed receipt unlocks dependent read')
        a,b=[c.invoke(dict(title='Проверить конкурентную запись',language='python',session_id=k,code='import time;time.sleep(.24);native_send('+str(n)+')',save_as='race',yield_after_ms=15000,output_format='raw'))for n,k in enumerate(['main','copy'])]
        replies=[c.wait(i) for i in (a,b)]
        assert sum(bool(row.get('isError'))for row in replies)==1,[compact(r)for r in replies]
        assert 'не перезаписаны' in content(next(r for r in replies if r.get('isError')))
        old=next(x for x in listing()if x['name']=='race')['version']
        new=ok(invoke('python','native_send(None)',save_as='race',if_version=old))['transfer']['saved']['version']
        assert new>old
        denied(lambda:invoke(None,'nativeSend(1)',save_as='race',if_version=old),'не перезаписаны')
        ok(c.call(values='drop',save_as='race',if_version=new))
        assert not any(v['name']=='race'for v in listing())
        note('concurrent save, versioned replace and drop')
        r=invoke('python','native_send(45);raise ValueError("stop")',save_as='failed')
        assert r.get('isError') and not any(x['name']=='failed'for x in listing())
        assert not ok(c.call(values='list',output_format='raw')).get('pending')
        for stmt in ['native_send(float("nan"))','native_send(set([1]))','v=[];v.append(v);native_send(v)','native_send("x"*300000)']:
            assert invoke('python',stmt,save_as='invalid').get('isError')
        assert not any(x['name']=='invalid' for x in listing())
        note('invalid and failed cells do not publish')
        ok(invoke('python','native_send(bytes(range(256))*256)',save_as='big'))
        r=invoke(None,'nativeSend(nativeValues.big)',load_values=['big'],save_as='largecopy')
        ok(r)
        import base64
        agent=pack({k:v for k,v in r.items() if k!='_meta'}).encode()
        assert len(agent)<10000 and 'native-node-process-v1:' not in pack(r)
        assert base64.b64encode(bytes(range(99))).decode() not in pack(r)
        assert out(invoke('python',"print(native_values['largecopy']==bytes(range(256))*256)",load_values=['largecopy']))=='True'
        note('65536 binary bytes',replyBytes=len(agent),widgetAndProtocolBytes=len(pack(r).encode())-len(agent))
        r=invoke('python','import os;os._exit(87)')
        assert r.get('isError')
        assert load('start')=='True'
        note('survives interpreter failure')
        with Client(home,work)as other:
            assert ok(other.call(values='list',output_format='raw'))['values']==[]
            denied(lambda:other.run('python','print(0)',load_values=['start']),'не выполнялся')
        assert load('start')=='True'
        note('independent connections')
        for lang,code in [('python','native_send(8)'),('bun','nativeSend(9)'),('powershell','$NativeExport=10'),(None,'nativeSend(11)')]:
            r=invoke(lang,code,save_as='show'+(lang or 'node'),output_format='report')
            ok(r)
            assert 'Сохранено' in content(r),compact(r)
        note('report includes key and version')
        receipt['ok']=True
    finally:
        target.write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':run(*sys.argv[1:])
