"""Compare the same verified calculation in one Bun process vs a new process each time."""
from pathlib import Path
from session_client import Client,digest,content
from paired_144 import stats,init
import tempfile,sys,time,json
CODE="""const id: number = Number(process.argv[2]);
const counts: number[] = [8, 12, 14, 3];
const updated = counts.map((value, index) => (index === 2 ? id : value));
const qty = updated.reduce((acc, value) => acc + value, 0);
console.log(JSON.stringify({ id, qty, pid: process.pid }));
"""
def timed(c,file,mode,index):
    request=dict(script_path=str(file),args=[str(index)])
    if mode:request['mode']='isolated'
    start=time.perf_counter_ns()
    r=c.until(c.run('bun',**request))
    dt=(time.perf_counter_ns()-start)/1e6
    value=r.get('structuredContent')or{}
    assert not r.get('isError') and value.get('exit_code')==0,content(r)[:275]
    text=value['stdout']['text'].strip()
    data=json.loads(text)
    assert data['qty']==23+index and data['id']==index and data['pid']>0
    return dict(ms=round(dt,4),id=index,qty=data['qty'],pid=data['pid'],outBytes=len(text.encode()))
def main(home,w,plugin,out,n):
    assert __debug__ and n in (2,40) and not out.exists()
    order=[[i%2,1-i%2]for i in range(n)]
    rows=[]
    with tempfile.TemporaryDirectory(dir=w,prefix='write-once-')as p:
        folder=Path(p)
        f=folder/'sum.ts'
        with f.open('xb')as fp:fp.write(CODE.encode())
        with Client(home,folder,plugin/'agent.mjs')as c:
            assert init(c)=='1.0.44'
            pre=[timed(c,f,k,90)for k in (1,0)]
            for i,ways in enumerate(order):
                result=[None,None]
                for k in ways:result[k]=timed(c,f,k,200+i)
                assert result[0]['pid']==pre[1]['pid'] and result[1]['pid']!=result[0]['pid']
                rows.append(dict(order=ways,answers=result))
        assert f.read_bytes()==CODE.encode()
    values=statistic(rows)
    record=dict(version='1.0.44',driver=digest(__file__),engine=next((plugin/'native-releases').iterdir()).name,
        profile='workspace-read-v1',model=False,pairs=n,warmup=pre,order=['session','isolated'],
        comparison=['isolated','session'],rows=rows,statistics=values)
    with out.open('x',encoding='utf8')as fp:json.dump(record,fp,separators=(',',':'))
    print(n,values)
def statistic(rows):
    data=stats([{'measurements':{'verified':[[v['ms'],1,0,v['outBytes']]for v in reversed(r['answers'])]}}for r in rows])['verified']
    return {k:data[k]for k in ('median','p90','improvement','paired95')}
if __name__=='__main__':main(*(Path(x).resolve()for x in sys.argv[1:5]),int(sys.argv[5]))
