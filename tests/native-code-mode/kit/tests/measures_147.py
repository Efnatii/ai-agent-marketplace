"""Recompute all comparisons without executing a tool or contacting a provider."""
from pathlib import Path
import statistics,random,math,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1]
CASES=('compatibility','esm','warm')
def percentile(values,q):
    values=sorted(values)
    pos=(len(values)-1)*q;i=math.floor(pos)
    if i==len(values)-1:return values[i]
    return values[i]*(1-pos+i)+values[i+1]*(pos-i)
def summarize(rows):
    assert len(rows)==120 and {(r['index'],r['case'])for r in rows}=={(i,key)for i in range(40) for key in CASES}
    summary={}
    for name in CASES:
        series=sorted((r for r in rows if r['case']==name),key=lambda r:r['index'])
        left=[];right=[]
        for i,r in enumerate(series):
            assert r['order']==('AB' if (i+CASES.index(name))%2==0 else 'BA')
            for side,collector in [('A',left),('B',right)]:
                obs=r[side]
                assert obs['answer']==(221+13*i)and obs['ok']and obs['error']==int(name=='compatibility' and side=='A')
                assert obs['count']==1+obs['error'] and obs['ms']>0 and math.isfinite(obs['ms'])and obs['ms']<60000
                assert obs['count']==len(obs['sources']) and all(len(s)==64 for s in obs['sources'])
                collector.append(obs['ms'])
            assert r['A']['sources'][0]==r['B']['sources'][0]
        medians=[statistics.median(n)for n in (left,right)]
        p90=[percentile(n,0.90)for n in (left,right)]
        rng=random.Random(8379)
        estimates=[]
        for _ in range(3500):
            js=[rng.randrange(40)for _ in range(40)]
            estimates.append(100*(1-statistics.median([right[i]for i in js])/statistics.median([left[i]for i in js])))
        summary[name]=dict(median=[round(k,3)for k in medians],p90=[round(k,3)for k in p90],
            paired95=[round(percentile(estimates,q),2)for q in (.025,.975)],improvement=round(100*(1-medians[1]/medians[0]),2),
            p90Change=round(100*(p90[1]/p90[0]-1),2),calls=[sum(r[k]['count']for r in series)for k in ('A','B')])
    return summary
def verify(file=ROOT/'evidence/node-pairs-147.json'):
    assert __debug__
    b=json.loads(file.read_bytes())
    assert b['statistics']==summarize(b['rows'])and b['model']is False and b['versions']==['1.0.46','1.0.47']
    return b['statistics']
if __name__=='__main__':
    print(json.dumps(verify(),ensure_ascii=False))
