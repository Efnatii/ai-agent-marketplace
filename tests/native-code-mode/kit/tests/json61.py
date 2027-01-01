"""Exercise session JSON via Native over stdio. No customer documents are read."""
import sys, json, os, time, statistics, hashlib, tempfile
from pathlib import Path
sys.dont_write_bytecode = True
from live61 import Host, accepted, raw_text, receipt, unique
SIZE=14_433_056

def payload(path):
    # The final field is selected in every run. Data is large enough to expose parse cost.
    line=b'{"key":12345,"label":"Nord","samples":[22,44,1.2,54,33,335.236,1.389]},'
    prefix=b'{"rows":['+line*190000+b'{}],"empty":"'
    suffix=b'","value":7}'
    data=prefix+b' '*(SIZE-len(prefix)-len(suffix))+suffix
    assert len(data)==SIZE
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()
def check(c,w,**kw):
    r=c.done(w,**kw)
    v=accepted(r)
    s=raw_text(r).strip()
    try:return json.loads(s),v.get('source_revision',{}).get('ref')
    except Exception:raise AssertionError((list(v),s[:220]))
def memory(pid):
    import psutil
    sizes=[p.memory_info() for p in psutil.Process(pid).children(recursive=True) if p.name().lower()=='node.exe']
    assert sizes
    return sum(m.rss for m in sizes),sum(m.peak_wset for m in sizes)
def stats(rows):
    return dict(median_ms=round(statistics.median(t for t,*_ in rows),2),
                max_rss_mib=round(max(r for _,r,_ in rows)/1048576,2),
                summed_peak_working_set_mib=round(max(h for *_,h in rows)/1048576,2),n=len(rows))
def test(home,n):
    with Host(home) as c, tempfile.TemporaryDirectory(dir=c.cwd) as tmp:
        path=Path(tmp)/'source.json'
        stamp=payload(path)
        one,two=c.chat(),c.chat()
        pids=[c.profile(w)['pid'] for w in (one,two)]
        fp=json.dumps(str(path))
        code_a='''{
    const fs61=await import("node:fs/promises");
    const doc61 = JSON.parse(await fs61.readFile(FILE,"utf8"));
    nodeRepl.write(JSON.stringify([doc61.value,doc61.rows.length]));
}'''
        code_b='''{
    const out61=await nativeJSON(FILE, (doc,meta)=>[doc.value,doc.rows.length,meta.sha256,Object.isFrozen(doc.rows[0])]);
    nodeRepl.write(JSON.stringify(out61));
}'''
        def task(src):
            return dict(code=src.replace('FILE',fp),language='node',code_ref='data-'+unique())
        refs=[]
        for w,src in [(one,code_a),(two,code_b)]:
            r,ref=check(c,w,**task(src))
            assert r[:2]==[7,190001] and ref,(r,ref)
            refs.append(ref)
        def readAgain(i):
            return dict(edit=dict(action='rerun',ref=refs[i]))
        a,b=[],[]
        for k in range(n):
            for i in ([1,0] if k%2 else [0,1]):
                start=time.perf_counter()
                r,ref=check(c,[one,two][i],**readAgain(i))
                assert r[:2]==[7,190001] and ref==refs[i]
                if i==1:assert r[2:4]==[stamp,True]
                [a,b][i].append([round((time.perf_counter()-start)*1000,3),*memory(pids[i])])
        def info(w):
            return check(c,w,language='node',code='nodeRepl.write(JSON.stringify(nativeJSON.stats()))')[0]
        x=info(two)
        assert x['hits']==n and x['parses']==1 and info(one)['entries']==0,x
        # Two independent resident kernels, now reading the same input concurrently.
        peer=c.request(one,dict(**task(code_b),output_format='raw'))
        twin=c.request(two,dict(**readAgain(1),output_format='raw'))
        mem=[]
        for j in (peer,twin):
            response=c.wait(j)
            accepted(response)
            v=json.loads(raw_text(response))
            assert v[:4]==[7,190001,stamp,True]
            mem.append(memory(pids[len(mem)])[0])
        at=path.stat()
        with path.open('r+b') as s:s.seek(-2,2);s.write(b'9')
        os.utime(path,ns=(at.st_atime_ns,at.st_mtime_ns))
        assert path.stat().st_mtime_ns==at.st_mtime_ns
        new=hashlib.sha256(path.read_bytes()).hexdigest()
        assert new!=stamp
        for w in (one,two):
            answer,_=check(c,w,**task(code_b))
            assert answer[:4]==[9,190001,new,True] and info(w)['parses']==2
        tail,_=check(c,two,**task('''{const r=await nativeJSON.range(FILE,14433054,20); nodeRepl.write(JSON.stringify([Array.from(r.data),r.next_offset]))}'''))
        assert tail==[[57,125],None]
        revised,newRef=check(c,two,edit=dict(ref=refs[1],changes=[dict(start=3,end=3,
            expected=code_b.splitlines()[2],text='    nodeRepl.write(JSON.stringify([...out61,1,2]));')]))
        assert revised==[9,190001,new,True,1,2] and newRef!=refs[1]
        reset=c.wait(c.request(two,{},'js_reset'))
        assert not reset.get('isError'),raw_text(reset)
        assert info(two)['entries']==0 and info(one)['entries']==1
        receipt('json-61',dict(data_bytes=SIZE,full_parse=stats(a),session_reader=stats(b),
            resident_pair_rss_mib=[round(t/1048576,2) for t in mem],hits=x['hits'],
            stale=0,same_size_mtime_changed=True,revision_changed=True,tail_bytes=2,
            reset_isolated=True,pairs_ms=[[x[0],y[0]] for x,y in zip(a,b)]))

if __name__=='__main__':test(sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else 20)
