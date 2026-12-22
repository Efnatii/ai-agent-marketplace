"""Several live clients share a single App Server. No simulated kernels or provider calls."""
from pathlib import Path
import ctypes,hashlib,json,sys,time
sys.dont_write_bytecode=True
from roundtrip import cell,define,reference,result
from local_host import local_host,sha
def memory():
    fields=(ctypes.c_ulonglong*8)()
    fields[0]=64
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(fields)):
        raise OSError('GlobalMemoryStatusEx')
    return {'freeMiB':fields[2]//2**20,'commitFreeMiB':fields[4]//2**20}
def exercise(cli,profile,label,count):
    assert __debug__ and 5<=count<=10 and label.isascii() and label.replace('-','').isalnum()
    project=Path(__file__).resolve().parents[1]
    assert profile.is_relative_to(project/'work')
    work=profile.parent/'Задания'
    path=project/'evidence'/('pressure-'+label+'.json')
    log=project/'work'/('pressure-'+label+'.log')
    assert not path.exists()
    status=json.loads((profile/'code-mode/native-plugin/current.json').read_text('utf8'))
    trace=dict(client=sha(cli.read_bytes()),engine=status['engine'],version=status['version'],requested=count,live=[],checking=[],route='loopback',memory=[memory()],accepted=False)
    def save():
        path.write_text(json.dumps(trace,ensure_ascii=False,indent=2),'utf8')
    ids=[]
    def execute(rpc,tid,tag,first):
        specs=define(tag) if first else reference()
        for spec in specs:
            if 'language'in spec:spec['yield_after_ms']=12500
        expected=tag+('1' if first else '2')
        begin=time.perf_counter()
        answers,ops=rpc.turn(tid,[cell(specs)],name='Проверить четыре живых сеанса '+tag)
        rows=result(answers)
        tools=[o for o in ops if o['type']=='mcpToolCall']
        assert len(tools)>=4 and all(t['server']=='native_js' for t in tools)
        assert [x.get('lang')for x in rows]==['node','python','powershell','bun'],rows
        ok=all(not x['err'] and x['value']==expected and x.get('exit',0)==0 for x in rows)
        trace['live' if first else 'checking'].append(dict(thread=sha(tid),expected=expected,ok=ok,ms=round(1000*(time.perf_counter()-begin)),
          launches=len(tools),values=[dict(language=x.get('lang'),output=str(x.get('value',''))[:180],err=x.get('err')) for x in rows]))
        trace['memory'].append(memory())
        save()
        if not ok:print(tag,'new'if first else 'return',[(x.get('lang'),str(x.get('value',''))[:90]) for x in rows if x.get('value')!=expected])
        return ok
    save()
    with local_host(cli,profile,work,log) as (app,fixture):
        for i in range(count):
            if trace['memory'][-1]['freeMiB']<1650:raise ValueError('Недостаточно физической памяти для следующего тестового соединения')
            h=app.start()
            tid=h['thread']['id']
            assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
            assert len([r for r in app.catalog(tid)if r['name']=='native_js' and r.get('tools',{}).get('js')])==1
            tag=chr(65+i)
            if not execute(app,tid,tag,True):break
            ids.append((tid,tag))
        for tid,tag in reversed(ids):
            execute(app,tid,tag,False)
        trace['providerRequests']=len(fixture.requests)
    trace['memory'].append(memory())
    trace['accepted']=len(ids)==count==len(trace['checking']) and all(r['ok']for r in trace['checking'])
    save()
    print(trace['engine'],'live',len(ids),'preserved',sum(r['ok']for r in trace['checking']),'requested',count,'peak system memory delta MiB',trace['memory'][0]['freeMiB']-min(x['freeMiB']for x in trace['memory']))
    if not trace['accepted']:raise SystemExit(2)
if __name__=='__main__':exercise(Path(sys.argv[1]),Path(sys.argv[2]).resolve(),sys.argv[3],int(sys.argv[4]))
