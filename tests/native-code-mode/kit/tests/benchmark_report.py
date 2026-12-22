"""Independent validation, including failures and balanced cold + warm blocks."""
from pathlib import Path
import math,statistics as st,sys,hashlib,json,random,re,collections
BASE=Path(__file__).resolve().parents[1]
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def pct(v,p):return sorted(v)[math.ceil(len(v)*p)-1]
def median(v):return round(st.median(v),3)
def stats(rows):
    vals=[r['ms'] for r in rows]
    return dict(n=len(vals),ms=median(vals),p90=pct(vals,.9),cold=median(vals[::2]),warm=median(vals[1::2]),
        requests=median([x['requests']for x in rows]),routedBytes=median([x['toolArgsBytes']for x in rows]),
        resultBytes=median([x['outputBytes']for x in rows]),
        firstTool=median([min(t['started']for t in x['calls'])for x in rows]),
        lastToEnd=median([x['ms']-max(t['completed']for t in x['calls'])for x in rows]),
        overlap=sum(x['overlapMinusGaps']>0 for x in rows),dependMs=median([x['gap']for x in rows])if all(x.get('gap')is not None for x in rows)else None)
def pair(a,b):
    assert len(a)==len(b)==20
    dif=[(x['ms']-y['ms'])/x['ms'] for x,y in zip(a,b,strict=True)]
    p90=pct([x['ms']for x in b],.9)/pct([x['ms']for x in a],.9)
    rng=random.Random(4373)
    # Whole process blocks keep a warm measurement with the cold one it follows.
    idx=range(10)
    sims=[st.median([dif[k]for j in rng.choices(idx,k=10)for k in(2*j,2*j+1)])for _ in range(50000)]
    lo,hi=[pct(sims,p)for p in(.025,.975)]
    med=st.median(dif)
    return dict(pairs=len(a),win=sum(x>0 for x in dif),gain=med,interval=[lo,hi],p90Ratio=p90,
        speed=med>=.15 and lo>0 and p90<=1.10,
        coldMedianGain=st.median(dif[::2]),warmMedianGain=st.median(dif[1::2]))
def measure(label):
    assert __debug__ and re.fullmatch(r'[-\w]+',label)
    name=BASE/'evidence'/('bench-'+label+'.json')
    j=json.loads(name.read_bytes())
    assert j['complete'] and j['inference']==False and j['provider']=='loopback'
    assert j['pinned']['blocks']==10 and len(j['cases'])==60
    assert j['pinned']['script']==sha(BASE/'tests/benchmark.py') and j['pinned']['transport']==sha(BASE/'tests/local_host.py')
    assert len({c['tid']for c in j['cases'] if 'tid' in c})==len([q for q in j['cases']if 'tid' in q])
    out=dict(inference=False,source=sha(name),engine=j['engine'],version=j['version'],failures=[],sizes='bytes in local JSON arguments plus returned result, no protocol headers',measure='whole turn, process setup separately',bootstrap='50000 x 10 paired process blocks',matrix={})
    expected=j['pinned']['data']
    for case in ('short','bundle'):
        matrix={route:[]for route in('direct','parallel','cell')}
        setups={route:[]for route in matrix}
        for block in range(10):
            tests=[row for row in j['cases']if row['block']==block and row['case']==case]
            assert len(tests)==3 and sorted(r['route']for r in tests)==sorted(matrix)
            assert [r['place']for r in tests]==[0,1,2]
            spec=None
            for row in tests:
                route=row['route']
                if len(row['results'])!=2 or row.get('failure'):
                    out['failures'].append(dict(block=block,case=case,route=route,received=len(row['results'])))
                    continue
                setups[route].append(row['setupMs'])
                for state,r in zip(('cold','warm'),row['results'],strict=True):
                    assert r['ok'] and r['state']==state and 0<r['ms']<130000
                    inputs=sorted(t['input']for t in r['calls'])
                    if spec is None:spec=inputs
                    assert spec==inputs and len(spec)==(1 if case=='short' else 5)
                    assert all(0<=t['started']<=t['completed']<=r['ms']+.001 for t in r['calls'])
                    if case=='bundle':
                        assert r['answer']==expected['expected'] and r['sums']==expected['sums']
                        assert r['gap']>=0 and r['requests']==dict(direct=6,parallel=3,cell=2)[route]
                        assert sorted(t['language']for t in r['calls']if not t['child'])==['bun','node','powershell','python']
                    else:assert r['sums']==expected['sums'][:1] and r['requests']==2 and r['answer']is None
                    matrix[route].append(r)
        if all(len(x)==20 for x in matrix.values()):
            out['matrix'][case]={'routes':{k:dict(**stats(rows),setupMs=median(setups[k]))for k,rows in matrix.items()},
              'vsDirect':pair(matrix['direct'],matrix['cell']),'vsParallel':pair(matrix['parallel'],matrix['cell'])}
    out['complete']=not out['failures'] and len(out['matrix'])==2
    dest=name.with_name('summary-'+name.name)
    s=json.dumps(out,ensure_ascii=False,indent=2)
    if dest.exists():assert dest.read_text('utf8')==s
    else:dest.write_text(s,'utf8')
    print(label,'complete',out['complete'],'failures',len(out['failures']))
    for case,rec in out['matrix'].items():
        print(case,[(n,v['ms'],v['p90'],v['requests'],v['overlap'])for n,v in rec['routes'].items()])
        for name in ['vsDirect','vsParallel']:
            s=rec[name]
            print(name,[round(x*100,2)for x in [s['gain'],*s['interval'],s['p90Ratio']-1]],s['speed'])
    if not out['complete']:raise SystemExit(2)
if __name__=='__main__':measure(sys.argv[1])
