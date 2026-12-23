"""Exercise fault containment, restart notifications and ownership on Windows."""
from session_client import *
from owned_children import family,kill_for_test,process_table
import uuid
def main(home,root,report):
    assert __debug__
    log=[]
    def note(check,**more):
        log.append(dict(check=check,**more))
        print(pack(log[-1]),flush=True)
    def required(r):
        snap=compact(r)
        assert not snap['error'],snap
        return snap
    def run(k,s,**kw):
        return c.until(c.run(k,s,**kw))
    def textof(r):
        snap=required(r)
        return (snap['stdout'] or snap['text']).strip()
    root=Path(root).resolve(strict=True)
    with Client(home,root) as c:
        def proc(name):
            ids=[i for i,(_,e)in family(c).items() if e==name]
            assert len(ids)==1,(name,ids)
            return ids[0]
        initial=c.run(code='const retainedVar=37;nodeRepl.write(retainedVar)',mode='session')
        assert textof(initial)=='37',compact(initial)
        for name in ['node.exe','node_repl.exe']:
            p=proc(name)
            kill_for_test(c,p,name)
            time.sleep(.35)
            assert c.proc.poll() is None
            reply=c.run(code='nodeRepl.write(typeof retainedVar)')
            d=required(reply)
            assert d['text']=='undefined' and d['recovery'] and d['recovery']['replayed']==False,d
            again=c.run(code='const retainedVar=37;nodeRepl.write(retainedVar)')
            assert textof(again)=='37' and not compact(again)['recovery']
            note(name+' restart',reason=d['recovery']['reason'],old=p,new=proc(name))
        case={
          'python':('import os;guard=13;print(os.getpid())','print(guard)','os._exit(91)','import os;print(os.getpid())'),
          'powershell':('$guard = 17;[Console]::WriteLine($PID)','[Console]::WriteLine($guard)','[Environment]::Exit(91)','[Console]::WriteLine($PID)'),
          'bun':('globalThis.guard=19;console.log(process.pid)','console.log(globalThis.guard)','process.exit(91)','console.log(process.pid)')}
        expected={'python':'13','powershell':'17','bun':'19'}
        pids={k:int(textof(run(k,s))) for k,(s,*_)in case.items()}
        for k,(_,readVar,exitCode,pid)in case.items():
            assert textof(run(k,readVar))==expected[k]
            failed=compact(run(k,exitCode))
            assert failed['error'] and failed['lost'],failed
            following=run(k,pid)
            d=required(following)
            assert d['recovery'] and not d['recovery']['replayed'] and int(textof(following))!=pids[k],d
            again=run(k,pid)
            assert textof(following)==textof(again)and not compact(again)['recovery']
            assert textof(c.run(code='nodeRepl.write(retainedVar)'))=='37'
            note(k+' restart',old=pids[k],new=int(textof(following)),reason=d['recovery']['reason'])
        lost=c.run(code='await new Promise(f=>setTimeout(f,4200))',timeout_ms=310)
        assert lost.get('isError'),compact(lost)
        again=c.run(code='nodeRepl.write(23)',output_format='report')
        assert not again.get('isError') and '23'in content(again)and 'новый сеанс'in content(again),compact(again)
        note('Node timeout recovery',report=True)
        isolated={None:"console.log('ok-node')",'python':"print('ok-python')",'powershell':"[Console]::WriteLine('ok-powershell')",'bun':"console.log('ok-bun')"}
        for k,s in isolated.items():
            for mode in ('isolated','detached'):
                r=c.run(k,s,mode=mode,timeout_ms=15000)
                if mode=='detached':assert compact(r)['detached'] and compact(r)['state']=='running',compact(r)
                done=c.until(r)
                assert textof(done)=='ok-'+(k or 'node'),compact(done)
                note((k or 'node')+' '+mode,status=compact(done)['state'])
        probe='import subprocess,sys;child=subprocess.Popen([sys.executable,"-c","import time;time.sleep(60)"]);print(child.pid,flush=True)'
        ordinary=run('python',probe,mode='isolated')
        child=int(textof(ordinary))
        time.sleep(.15)
        assert child not in process_table()
        note('closed leader',gone=child)
        task=c.run('python',probe,mode='detached',timeout_ms=65000)
        token=task['structuredContent']['job_id']
        time.sleep(1.8)
        def cancel(job_id):
            return c.call('exec_job',action='cancel',job_id=job_id,wait_ms=8000,output_format='raw',title='Проверить отмену только своего задания')
        unknown=cancel(str(uuid.uuid4()))
        assert unknown.get('isError')and 'недоступен' in content(unknown),compact(unknown)
        note('unknown cancellation',denied=True)
        # The leader has already exited. Windows still reports its PID as
        # the parent of the sleeping worker even though the tree has a gap.
        now=process_table()
        done=cancel(token)
        d=required(done)
        assert d['state']=='cancelled',d
        child=int(textof(done))
        assert now[child][1]=='python.exe' and now[child][0] not in now
        assert child not in process_table()
        note('owned cancellation',child=child,stopped=True)
        assert c.proc.poll() is None
    assert c.proc.returncode==0
    send_json(Path(report),dict(server=c.server,entry=digest(c.entry),checks=log))
if __name__=='__main__':main(*sys.argv[1:])
