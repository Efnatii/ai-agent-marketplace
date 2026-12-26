"""Observe actual object identity in the Python worker, and outputs of all kernels."""
import sys,json,uuid
sys.dont_write_bytecode=True
import bench as b
from mapped import runtime,digest
from pilot import get
def checks(c,log):
    label=uuid.uuid4().hex[:10]
    prog="""import sys, warnings, json
item = sys._getframe().f_code
same = globals().get("prior") is item
prior = item
counter = globals().get("counter", 0) + 1
print(json.dumps([same,counter,native_values["amount"]*2]))
reason = native_values["mode"]
if reason == "warn":
    sys.stderr.write("diagnostic!")
if reason == "filters":
    warnings.simplefilter("always", SyntaxWarning)
if reason == "fail":
    raise RuntimeError("expected")
"""
    old=None
    def step(order,mode,hit,source=prog,repeat=False):
        args=dict(inputs={'amount':order,'mode':mode})
        if repeat:args.update(edit={'ref':'worker'+label,'action':'rerun'})
        else:
            args.update(b.py(source,'identity'))
            if order==1:args['code_ref']='worker'+label
        r,_=c.call(args,check=False)
        data=r['structuredContent']
        assert bool(r.get('isError'))==(mode=='fail')
        vals=json.loads(data['stdout']['text'])
        assert vals==[hit,order,order*2],(order,vals,hit)
        if mode=='warn': assert data['stderr']['text']=='diagnostic!'
        log.append(dict(test='same interpreter',step=order,inputs=mode,same_code_object=hit,count=vals[1],value=vals[2]))
    step(1,'normal',False)
    step(2,'normal',True,repeat=True)
    step(3,'warn',True,repeat=True)
    step(4,'normal',False,repeat=True)
    step(5,'fail',True,repeat=True)
    step(6,'filters',False,repeat=True)
    step(7,'normal',False,repeat=True)
    step(8,'normal',True,repeat=True)
    step(9,'normal',False,prog+'# changed source')
    step(10,'normal',False,repeat=True)
    src='if 1 is 2: pass\nprint(native_values["val"])'+'\n# same source'*16
    for k in [1,2]:
        r,_=c.call(b.py(src,'identity',inputs={'val':k}))
        assert 'SyntaxWarning' in r['structuredContent']['stderr']['text'] and get(r)==str(k)
        log.append(dict(test='compile warning preserved',step=k))
    for k in [1,2,3]:
        q=b.py('import json\nprint(json.dumps([globals().get("prior") is not None,native_values]))','other',inputs={'n':k})
        r,_=c.call(q)
        assert json.loads(get(r))==[False,{'n':k}]
    log.append(dict(test='separate Python worker has no prior object'))
    for l,src,fields in [
      ('node','globalThis.s=(globalThis.s??0)+1;nodeRepl.write(JSON.stringify([globalThis.s,nativeValues.k]))',{}),
      ('bun','globalThis.s=(globalThis.s??0)+1;console.log(JSON.stringify([globalThis.s,nativeValues.k as number]))',{'language':'bun','source_type':'typescript'}),
      ('powershell',"""$script:counter += 1
[Console]::WriteLine(('[{0},{1}]' -f $script:counter, $NativeValues['k']))""",{'language':'powershell'})]:
        for i in range(1,5):
            r,_=c.call(dict(fields,code=src,inputs={'k':12*i},session_id='counter'))
            assert json.loads(get(r))==[i,12*i],(l,i,get(r)[:70])
        log.append(dict(test='every call runs again',runtime=l,iterations=4))
    # Distinguish a four-entry LRU from a single previous-program slot. Use the
    # actual code object, then make sure the evaluated state is fresh on a hit.
    hits=[]
    for j,(variant,expected) in enumerate(zip("ABCDAECBB", (False,False,False,False,True,False,True,False,True),strict=True)):
        src="""import sys,json
program = sys._getframe().f_code
keep = globals().setdefault("known_programs", {})
slot = "%s"
same = keep.get(slot) is program
keep[slot] = program
print(json.dumps([slot,same,native_values["data"][0]]))
native_values["data"][0] = -5000
"""%variant
        r,_=c.call(b.py(src,'alternate',inputs={'data':[j]*100}))
        got=json.loads(get(r))
        assert got==[variant,expected,j],(variant,expected,j,got)
        hits.append(got)
    log.append(dict(test='four programs, recency, eviction, fresh inputs',steps=hits))
    checks_ts=[]
    for j,variant in enumerate("ABCDAECBB"):
        src=("globalThis.runs = (globalThis.runs ?? 0)+1;\n"
             "console.log(JSON.stringify(['%s',globalThis.runs,nativeValues.data[0] as number]));\n"%variant+
             "nativeValues.data[0]=-5000;")
        r,_=c.call(dict(language='bun',source_type='typescript',code=src,session_id='alternate',inputs={'data':[j]*100}))
        got=json.loads(get(r))
        assert got==[variant,j+1,j],(variant,j,got)
        checks_ts.append(got)
    log.append(dict(test='alternating TypeScript, fresh inputs',steps=checks_ts))
    ref='hot'+label
    for change in [0,0,2,3]:
        path=b.WORK/'change.py'
        src='print(native_values["actual"]+'+str(change)+')'
        path.write_bytes(src.encode())
        r,_=c.call(dict(script_path=str(path),inputs={'actual':7},session_id=ref))
        assert get(r)==str(7+change)
    log.append(dict(test='file path reads changed bytes',revisions=[0,0,2,3]))
    for i,lang in enumerate(('typescript','javascript','typescript')):
        code="console.log(nativeValues.x"+(' as number' if lang=='typescript' else '+30')+')'
        r,_=c.call(dict(language='bun',source_type=lang,code=code,inputs={'x':i},session_id='ts'))
        assert get(r)==str(i+(30 if i==1 else 0))
    log.append(dict(test='Bun source type changes'))
if __name__=='__main__':
    label=sys.argv[1]
    dest=b.B/('kernel-'+label+'.json')
    assert __debug__ and label.isalnum() and not dest.exists()
    log=[]
    rec=dict(engine=b.E.name,cases=log,ok=False,source=digest(b.B/'kernel_reuse.py'))
    try:
        with runtime(),b.Client()as c:checks(c,log)
        rec['ok']=True
    finally:
        dest.write_bytes(b.encode(rec))
        print(len(log),rec['ok'],log[-1:] if log else None)
