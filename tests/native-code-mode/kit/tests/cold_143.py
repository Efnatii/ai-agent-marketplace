"""Disentangle startup variance. Fully balanced orders, two identical controls, policy unchanged."""
import time,sys,math,statistics,itertools,hashlib,json,random
from pathlib import Path
from session_client import Client,digest
class Clock(Client):
    def rpc(self,method,params):
        r=super().rpc(method,params)
        if method=='initialize':self.ready=time.perf_counter_ns()
        if method=='tools/list':self.listed=time.perf_counter_ns()
        return r
def sample(home,work,plugin,version):
    a=time.perf_counter_ns()
    with Clock(home,work,plugin/'agent.mjs') as c:
        v=c.run(op='help',inputs={'query':'PowerShell Get-Content'})
        b=time.perf_counter_ns()
        assert v['structuredContent']['version']==version and not v.get('isError')
        return [round(ms/1.e6,4) for ms in (b-a,c.ready-a,c.listed-c.ready,b-c.listed)]
def q(x,p):return sorted(x)[math.ceil(len(x)*p)-1]
def estimates(rows):
    table={}
    for k,step in enumerate(['total','initialize','tools','firstHelp']):
        columns=[[r['values'][a][k]for r in rows]for a in range(3)]
        table[step]=dict(median=[round(statistics.median(x),3)for x in columns],p90=[q(x,.9)for x in columns])
        if k:continue
        for label,l,r in [('sourceComparison',1,2),('control',0,1),('originalComparison',0,2)]:
            rng=random.Random(1413)
            qs=[]
            for _ in range(3500):
                sel=rng.choices(range(len(rows)),k=len(rows))
                qs.append(100*(q([columns[r][j]for j in sel],.90)/q([columns[l][j]for j in sel],.90)-1))
            table[label]=dict(p90Change=round(100*(q(columns[r],.90)/q(columns[l],.90)-1),2),
                       paired95=[round(q(qs,f),2)for f in (.025,.975)])
    return table
def main(home,work,artifact,control,candidate,out):
    assert __debug__ and not out.exists()
    versions=['1.0.42','1.0.42','1.0.43']
    roots=[artifact,control,candidate]
    def view(folder):return {p.relative_to(folder).as_posix():digest(p)for p in folder.rglob('*')if p.is_file()}
    assert view(artifact)==view(control)
    assert len(str(control))==len(str(candidate)) and control!=candidate
    assert [json.loads((x/'plugin.json').read_bytes())['version']for x in roots]==versions
    orders=list(itertools.permutations(range(3)))
    trials=[]
    for cycle in range(20):
        for order in orders:
            values=[None]*3
            for arm in order:values[arm]=sample(home,work,roots[arm],versions[arm])
            trials.append(dict(order=order,values=values))
        print(len(trials),flush=True)
    summary=estimates(trials)
    report=dict(driver=digest(__file__),client=digest(Path(__file__).with_name('session_client.py')),versions=versions,
        columns=['total','initialize','tools','firstHelp'],unit='ms',model=False,rows=trials,results=summary)
    with out.open('x',encoding='utf8')as f:json.dump(report,f,separators=(',',':'))
    print(summary)
if __name__=='__main__':main(*(Path(p).resolve()for p in sys.argv[1:]))
