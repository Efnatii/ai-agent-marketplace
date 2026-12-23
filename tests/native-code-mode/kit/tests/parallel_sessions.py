"""Prove overlap with the clocks INSIDE the scripts. Wall time and an
asynchronous transport alone do not prove concurrent execution."""
from session_client import *
from owned_children import family
from pathlib import Path
import os,re
def read_text(r):
    v=compact(r)
    assert not v['error'],v
    t=(v['stdout']or v['text']).strip()
    return t
parts={
 'python':("""import time, os
g_N='%s'
t0_N=time.time_ns()//1000000
time.sleep(%d/1000)
print(os.getpid(),t0_N,time.time_ns()//1000000,g_N)""","print(g_N)"),
 'powershell':("""$g_N='%s'
$t0_N=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
Start-Sleep -Milliseconds %d
$t1_N=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
[Console]::WriteLine("$PID $t0_N $t1_N $g_N")""",'[Console]::WriteLine($g_N)'),
 'bun':("""globalThis.g_N='%s';{const start=Date.now();Bun.sleepSync(%d);console.log(process.pid,start,Date.now(),globalThis.g_N)}""",'console.log(globalThis.g_N)'),
 'node':("""globalThis.g_N='%s';{const start=Date.now();await new Promise(done=>setTimeout(done,%d));nodeRepl.write(['host',start,Date.now(),globalThis.g_N].join(" "))}""",'nodeRepl.write(globalThis.g_N)'),
}
def run(home,directory,output,select='all'):
    assert __debug__
    work=Path(directory).resolve(strict=True)
    output=Path(output);assert not output.exists()
    data=dict(test=digest(Path(__file__)),cases=[],ok=False)
    def result(name,**kw):
        data['cases'].append(dict(name=name,**kw))
        print(name,kw.get('overlap'),flush=True)
    node_pids={}
    def extract(r):
        a,b,c,d=read_text(r).split()
        key=r['structuredContent']['session_id']
        if a=='host':
            # The stock REPL intentionally omits process. Associate a PID
            # from the test controller while each worker is opened in sequence.
            active={i for i,(_,exe)in family(agent).items() if exe=='node.exe'}
            if key not in node_pids or node_pids[key] not in active:
                added,=active-set(node_pids.values())
                node_pids[key]=added
            a=node_pids[key]
        return dict(pid=int(a),start=int(b),end=int(c),tag=d,slot=key)
    def checkpair(rows,lang,pinned=False):
        assert sorted(t['tag']for t in rows)==['A','B'],rows
        overlap=min(t['end'] for t in rows)-max(t['start'] for t in rows)
        assert all(t['end']-t['start']>=440 for t in rows)
        if pinned:
            assert overlap<=0 and rows[0]['pid']==rows[1]['pid'] and rows[0]['slot']==rows[1]['slot'],rows
        else:
            assert overlap>=90 and rows[0]['pid']!=rows[1]['pid'] and rows[0]['slot']!=rows[1]['slot'],rows
        result(lang,overlap=overlap,rows=rows)
    def params(lang,code,key=None):
        spec=dict(code=code,title='Сверить исполнение '+lang,output_format='raw')
        if lang!='node':spec.update(language=lang,yield_after_ms=15000)
        if key:spec['session_id']=key
        return spec
    try:
      for lang,(script,recall)in parts.items():
        if select not in ('all',lang):continue
        with Client(home,work)as agent:
            def pair(keys):
                calls=[agent.invoke(params(lang,script%(x,630),slot))for x,slot in zip(['A','B'],keys)]
                return [extract(agent.until(agent.wait(k)))for k in calls]
            for name in ['left','right','worker-1','worker-2','main']:
                warm=agent.call(**params(lang,script%('init',1),name))
                assert extract(warm)['slot']==name
            for left,right,suffix in [('left','right','named'),('auto','auto','pool'),('main','main','serial')]:
                rows=pair((left,right))
                checkpair(rows,lang+' '+suffix,suffix=='serial')
                if suffix!='serial':
                    for row in rows:
                        got=agent.call(**params(lang,recall,row['slot']))
                        assert read_text(got)==row['tag'],(row,compact(got))
            # Only the requested session may disappear.
            if lang=='node':r=agent.call('js_reset',session_id='left')
            else:r=agent.call('exec_session_reset',language=lang,session_id='left')
            assert not r.get('isError'),compact(r)
            assert read_text(agent.call(**params(lang,recall,'right')))=='B'
            lf=agent.call(**params(lang,script%('new',1),'left'))
            assert extract(lf)['tag']=='new'
            result(lang+' reset only left')
      for lang,extension,source in [
          ('python','py','import time,os,sys\na=time.time_ns()//1000000\ntime.sleep(1.6)\nprint(os.getpid(),a,time.time_ns()//1000000,sys.argv[1])'),
          ('node','mjs','const a=Date.now(); await new Promise(resolve=>setTimeout(resolve,1600));console.log(process.pid,a,Date.now(),process.argv[2]);'),
          ('bun','ts','const a: number=Date.now();Bun.sleepSync(1600);console.log(process.pid,a,Date.now(),process.argv[2]);')]:
        f=work/('parallel-source.'+extension)
        if not f.exists(): f.write_text(source,encoding='utf-8')
        assert f.read_text('utf-8')==source
        with Client(home,work)as agent:
            def files():
                calls=[agent.invoke(dict(script_path=str(f),args=[name],title='Сравнить запуск '+name,yield_after_ms=12000,output_format='raw',**({'mode':'session'} if name=='B' else {}))) for name in ['A','B']]
                return [extract(agent.until(agent.wait(k)))for k in calls]
            first=files()
            checkpair(first,lang+' files first')
            second=files()
            checkpair(second,lang+' files reuse')
            assert {r['pid'] for r in first}=={r['pid'] for r in second}
      data['ok']=select=='all' and len(data['cases'])==22
    finally:output.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':run(*sys.argv[1:])
