"""Compare available Native outputs with an identical byte digest and completed jobs. No content persisted."""
from bench import *
def signal(r):
    if r.get('isError'):raise ValueError(content(r)[:180])
    if r.get('structuredContent'):return r['structuredContent']
    x=next((v for v in r['content']if v.get('type')=='resource_link'and v['name']=='native-job.json'),None)
    if x:return json.loads(base64.b64decode(x['uri'].partition(',')[2],validate=True))
    return {}
def getpage(c,d,stream,offset,preview=False):
    r,w=c.call(dict(job_id=d['job_id'],stream=stream,offset=offset,preview=preview))
    x=next(v for v in r['content']if v.get('type')=='resource_link'and v['name']==stream)
    link=json.loads(base64.b64decode(x['uri'].partition(',')[2],validate=True))
    assert link['offset']==offset
    b=base64.b64decode(link['base64'],validate=True)
    assert link['bytes']==d['streams'][stream]['bytes'] and link['sha256']==d['streams'][stream]['sha256']
    assert link['next_offset']==(None if offset+len(b)==link['bytes']else offset+len(b))
    return b,dict(**sizes(r),**w,payload=len(b))
def receive(c,d,stream='stdout'):
    side=d['streams'][stream];n=side['bytes']
    x=d.get(stream) or d.get('original',{}).get(stream)
    if isinstance(x,dict)and 'text'in x:b=x['text'].encode()
    elif isinstance(x,dict)and 'base64'in x:b=base64.b64decode(x['base64'],validate=True)
    elif isinstance(x,str):b=base64.b64decode(x,validate=True)
    else:b=None
    pages=[]
    if b is None:
        b=bytearray()
        while len(b)<n:
            chunk,w=getpage(c,d,stream,len(b))
            assert chunk and len(chunk)<=32768
            b+=chunk;pages.append(w)
    assert n==len(b)and sha(b)==side['sha256']
    return b,pages
def printbytes(n,local=False,multi=False):
    return py('import sys,hashlib\n'+("x=('Ж🔎a'*%i).encode()"%(n//7) if multi else "x=b'z'*%i"%n)+'\n'+("print(hashlib.sha256(x).hexdigest())"if local else"sys.stdout.buffer.write(x)"),'stream')
def measure(c,n,form='raw',local=False,multi=False):
    expected=('Ж🔎a'*(n//7)).encode()if multi else b'z'*n
    src=printbytes(n,local,multi)
    a=tick()
    r,w=c.call(src,form)
    d=signal(r)
    if 'job_id'not in d:
        # Report may display lossless short ASCII without a job receipt.
        assert form!='raw' and not local and not multi
        chunks=re.findall(r'z{2,}',content(r))
        b=max(chunks+[''],key=len).encode()
        if b!=expected: raise ValueError((form,n,len(b),list(d),[(v.get('type'),v.get('name'))for v in r.get('content',[])]))
        pages=[]
    else:
        assert d.get('state')=='completed' and d.get('exit_code')==0
        b,pages=receive(c,d)
    result=b.decode().strip() if local else sha(b)
    elapsed=ms(a)
    assert result==sha(expected)
    return dict(n=len(expected),fmt=form,method='inside'if local else'fetch',receipt='job_id'in d,multi=multi,ms=elapsed,start=dict(**w,**sizes(r)),pages=pages,requests=1+len(pages),wire=sum(v['request']+v['response']for v in [w]+pages),digest=result,valid=True)
def display(x):print(x['fmt'],x['method'],x['n'],x['requests'],x['wire'],x['ms'],x['start']['meta_bytes'])
def fmt(c):
    r=c.call(py('print(0)','stream'))
    head={'source':sha(Path(__file__).read_bytes()),'native':c.version['version'],'cases':[]}
    for n in [0,64,1024,1025,12000,12001,32768,32769,65536,262144]:
        for form in ['raw','report','raw_view']:
            x=measure(c,n,form)
            head['cases'].append(x)
            display(x)
        save('payload',head)
    x=measure(c,65541,'raw',False,True)
    head['cases'].append(x)
    display(x)
    save('payload',head)
def throughput(c):
    head={'source':sha(Path(__file__).read_bytes()),'native':c.version['version'],'cases':[]}
    for local in [True,False]:measure(c,262144,'raw',local)
    for i in range(20):
        for local in ([False,True]if i%2==0 else[True,False]):
            x=measure(c,262144,'raw',local);x['block']=i
            head['cases'].append(x)
        save('digest-20',head)
    for z in ['inside','fetch']:
        cases=[x for x in head['cases']if x['method']==z]
        print(z,len(cases),{k:median(v[k]for v in cases)for k in ['ms','requests','wire']})
def waiting(c):
    head={'source':sha(Path(__file__).read_bytes()),'native':c.version['version'],'cases':[]}
    c.call(py('print(0)','waiting'))
    for i in range(10):
        modes=['inline','background','status']
        for way in (modes[i%3:]+modes[:i%3]):
            a=tick()
            r,w=c.call(py("import time\ntime.sleep(.18)\nprint('done')",'waiting',yield_after_ms=800 if way=='inline'else 2))
            d=signal(r)
            sid=d['job_id']
            events=[{**w,'state':d['state']}]
            while d['state']=='running':
                if len(events)>7:raise ValueError('long job')
                extra=way=='status'and len(events)<=2
                if extra:time.sleep(.04)
                r,w=c.call(dict(job_id=sid,wait_ms=0 if extra else 1200))
                d=signal(r)
                assert d['job_id']==sid
                events.append({**w,'state':d['state']})
            assert d['exit_code']==0 and d['stdout']['text'].strip()=='done'
            x=dict(ms=ms(a),block=i,route=way,events=events,wire=sum(v['request']+v['response']for v in events),requests=len(events))
            head['cases'].append(x)
        save('wait-10',head)
    for m in modes:print(m,{k:median(x[k]for x in head['cases']if x['route']==m) for k in ['ms','wire','requests']})
if __name__=='__main__':
    with Client()as c:
        for arg in sys.argv[1:]:{'fmt':fmt,'digest':throughput,'wait':waiting}[arg](c)
