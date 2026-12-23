"""Real five-minute lease test. This is not a clock simulation."""
from session_client import *
from owned_children import family
from concurrent.futures import ThreadPoolExecutor
def main(home,cwd,evidence):
    assert __debug__
    work=Path(cwd).resolve(strict=True)
    area=work/'idle-test';area.mkdir(exist_ok=True)
    entry=area/'срок.mjs'
    src='console.log(process.pid);'
    if not entry.exists():entry.write_text(src,encoding='utf8')
    assert entry.read_text('utf8')==src
    events=[];start=time.monotonic()
    def at():return round(time.monotonic()-start,3)
    def record(**kw):
        rec=dict(t=at(),**kw);events.append(rec)
        print(pack(rec),flush=True)
    def pause(t):
        remain=t-at()
        if remain>0:time.sleep(remain)
    with Client(home,work)as c:
        cmd=dict(python='import os;print(os.getpid())',powershell='[Console]::WriteLine($PID)',bun='console.log(process.pid)',node='nodeRepl.write("42")')
        def run(k):
            if k=='script':r=c.run(script_path=str(entry))
            elif k=='node':r=c.run(None,cmd[k])
            else:r=c.run(k,cmd[k])
            v=compact(c.until(r));assert not v['error'],v
            pid=next(i for i,(p,e)in family(c).items() if e=='node_repl.exe')if k=='node' else int(v['stdout'].strip())
            return pid, (v['recovery']or{}).get('reason')
        keys=[*cmd,'script']
        old={k:run(k)[0] for k in keys}
        for k in keys:assert run(k)==(old[k],None),k
        last=at();record(phase='warm',pids=old)
        # Same directory, same language. Only the named worker is busy.
        sent=c.run('python','native_send({"id":517,"value":bytes([0,255])})',save_as='lease')
        assert not sent.get('isError') and sent['structuredContent']['transfer']['saved']['version']>0
        active=c.run('python','import os,time;time.sleep(314);print(os.getpid())',session_id='long',yield_after_ms=0,timeout_ms=360000)
        aid=active['structuredContent']['job_id']
        bg=c.run('python','import subprocess,sys; p=subprocess.Popen([sys.executable,"-c","import time;time.sleep(360)"]);print(p.pid)',mode='detached',timeout_ms=390000)
        assert bg['structuredContent']['detached'] and bg['structuredContent']['state']=='running',compact(bg)
        bid=bg['structuredContent']['job_id']
        state=lambda i:c.call(job_id=i,title='Сверить активное задание',wait_ms=0,output_format='raw')['structuredContent']['state']
        pause(last+4)
        assert state(bid)==state(aid)=='running'
        record(phase='guard',independent=True)
        pause(last+291)
        # Refreshing tool discovery must not renew the life of a computation.
        assert any(x['name']=='js' for x in c.rpc('tools/list',{})['tools'])
        before=family(c)
        record(phase='before',alive=[k for k,i in old.items()if i in before])
        assert set(old.values())<=set(before)
        pause(last+304)
        after=family(c)
        record(phase='after',alive=[k for k,i in old.items()if i in after],detached=state(bid),active=state(aid))
        assert not set(old.values())&set(after) and state(bid)==state(aid)=='running'
        cancel=c.call('exec_job',action='cancel',job_id=bid,wait_ms=8000,output_format='raw',title='Остановить отдельное задание')
        stopped=compact(cancel)
        assert not stopped['error'] and stopped['state']=='cancelled',stopped
        for k in keys:
            pid,reason=run(k)
            record(phase='reopened',runtime=k,pid=pid,reason=reason)
            assert reason=='idle' and run(k)==(pid,None)
        alive=compact(c.until(active,seconds=39))
        assert alive['state']=='completed' and not alive['error'],alive
        same=compact(c.run('python',cmd['python'],session_id='long'))
        assert same['stdout']==alive['stdout'] and same['stdout'].strip()
        load=compact(c.run('bun',"console.log(nativeValues.lease.id, nativeValues.lease.value[1])",load_values=['lease']))
        assert load['stdout'].strip()=='517 255',load
        record(phase='final',runningSurvived=True,ownedTreeStopped=stopped['state'],samePid=True,exchangeAfterIdle=True)
        assert all(a['t']>0 for a in events)
    send_json(Path(evidence),dict(elapsed=at(),events=events,server=c.server,entry=digest(c.entry),controlledExit=c.proc.returncode))
if __name__=='__main__':main(*sys.argv[1:])
