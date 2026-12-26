"""Smoke and comparative workloads via an isolated stdio MCP. All inputs are synthetic."""
from pathlib import Path
import sys, os, uuid, json, statistics as st
sys.dont_write_bytecode=True
import bench as b
def get(r):
    data=r.get('structuredContent',{})
    if data.get('state') in {'running','failed','cancelled'} or r.get('isError'):raise ValueError(b.content(r)[-200:])
    return data.get('stdout',{}).get('text',b.content(r)).strip()
def model(n):
    return 't=native_values["rows"]\ns=sum(t)\n'+''.join('s+=(t[%d]*%d)%%97\n'%(i%12,i%29) for i in range(n))+'print(s)\n'
def want(t,n):
    return str(sum(t)+sum((t[i%12]*(i%29))%97 for i in range(n)))
def price(i):
    return [(47*k+i*7)%113 for k in range(12)]
def bootstrap(client, direct):
    rs={}
    for n in (0,720):
        ref='reuse-'+uuid.uuid4().hex[:12]
        src=model(n)
        t=price(0)
        if not direct:
            r,_=client.call(b.py('native_send('+repr(t)+')',save_as=ref))
        if direct: opts={'inputs':{'rows':t}}
        else:
            src=src.replace('"rows"',repr(ref))
            opts={'load_values':[ref]}
        r,c=client.call(b.py(src,code_ref=ref,**opts))
        assert want(t,n)==get(r),(c,get(r)[:60])
        rs[n]={'ref':ref,'v':r['structuredContent']['transfer']['loaded'][0]['version'] if not direct else None,'src':src}
    return rs
def repeat(c,record,n,i,direct):
    ref=record['ref']
    t=price(i)
    w=[]
    start=b.tick()
    if not direct:
        r,u=c.call(b.py('native_send('+repr(t)+')',save_as=ref,if_version=record['v']))
        record['v']=r['structuredContent']['transfer']['saved']['version']
        w.append(u)
    rr=dict(edit={'action':'rerun','ref':ref})
    r,u=c.call(dict(**rr,inputs={'rows':t}) if direct else dict(**rr,load_values=[ref]))
    elapsed=b.ms(start)
    w.append(u)
    expect=want(t,n)
    assert get(r)==expect,(get(r)[:80],expect)
    return dict(ms=elapsed,calls=len(w),request=sum(x['request'] for x in w),response=sum(x['response'] for x in w),
                final=u['ms'],result=expect)
if __name__=='__main__':
    direct=sys.argv[1]=='inputs'
    if len(sys.argv)>2:b.P=Path(sys.argv[2]);b.E=next((b.P/'native-releases').iterdir())
    with b.Client() as c:
        print(b.E.name, c.version,'tools',len(c.spec))
        rs=bootstrap(c,direct)
        for n in rs:
            trials=[repeat(c,rs[n],n,i,direct) for i in range(1,7)]
            print(n,'source chars',len(rs[n]['src']),{k:round(st.median(r[k] for r in trials),2) for k in trials[0] if k!='result'})
