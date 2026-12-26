"""Независимый пересчёт 20 пар долгих сеансов по исходным интервалам, времени и памяти."""
from pathlib import Path
import json, hashlib, math, random, statistics as st, sys
ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'evidence'
V={'old':'1.0.16','new':'1.0.17'}
ENGINE={'old':'native-b7876cdd970ff972','new':'native-2534e2d1d1263386'}
INV={'old':'8ae7bce1e0088382a5706946d15652b092250b4785639d421b9e741f6b9024ca','new':'8581acb3fa78b9ab1869d771c2f033662b508c2d836e6bd121dbeb7863f25e20'}
FOLDER='plugins/native-code-mode/'
PAIR_COUNT=20
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def evidence(name):return load(E/name)
def pct(series,p):return sorted(series)[math.ceil(len(series)*p)-1]
def line(lane,k):
    return f'{lane} {k} {k+1} {lane+k-4}\r\n'.encode('ascii')
def expected():
    sample=[(n,sha((bytes(range(256))*(n//256+1))[:n])) for n in (11999,12000,12000,12001,12001,65539,130115,100103)]
    raw=[['stderr' if i%2 else 'stdout',n,h]for i,(n,h)in enumerate(sample)]
    probes=[]
    for k in (0,1,15,512,1023,1024):
        for lane in range(4):
            item=line(lane,k)
            probes.append(['stdout',len(item),sha(item)])
    checks=[dict(stage=at,jobs=4,bytes=355758,pages=16,digests=raw)
        for at in ('live','after-1024','after-2048','after-3072','after-4096')]
    checks.append(dict(stage='final',jobs=28,bytes=356089,pages=40,digests=raw+probes))
    return checks
def canonical(obj):
    return json.dumps(obj,separators=(',',':'),ensure_ascii=False,sort_keys=True).encode()
def expected_digest():
    return sha(b''.join(line(l,k) for k in range(1025) for l in range(4)))
def extract(stats,side):
    """Проверить все конечные результаты, прежде чем сократить квитанцию для ZIP."""
    assert stats['ok'] and not stats['inference'] and stats['version']==V[side] and stats['engine']==ENGINE[side]
    assert stats['initial']==4 and stats['requests']==4224 and stats['unique']==len(stats['rows'])==4100
    assert stats['checks']==expected() and len(stats['samples'])==1025 and len(stats['memory'])==66
    request=reply=0
    digest=hashlib.sha256()
    for i,(lane,k,elapsed,n,r,h) in enumerate(stats['rows']):
        assert (lane,k)==(i%4,i//4) and elapsed>0 and n>0 and r>0
        data=line(lane,k)
        assert sha(data)==h
        digest.update(data)
        request+=n
        reply+=r
    summary={k:v for k,v in stats.items() if k not in ('rows','memory','samples','checks','warmMedianFirst','warmMedianLast')}
    summary.update(groupsUs=[round(x*1000)for x in stats['samples']],
        private=[x['private'] for x in stats['memory']],peakRSS=max(x['peakRss'] for x in stats['memory']),
        digest=digest.hexdigest(),checksum=sha(canonical(stats['checks'])),bytesIn=request,bytesOut=reply)
    return summary
def paired(a,b):
    assert len(a)==len(b)==PAIR_COUNT and all(math.isfinite(x)and x>0 for x in (*a,*b))
    gains=[100*(1-y/x)for x,y in zip(a,b,strict=True)]
    # One unit is the entire paired trial, never a single member of its 4,100 results.
    rng=random.Random(117)
    med=st.median
    draws=sorted(med(rng.choices(gains,k=PAIR_COUNT))for _ in range(50000))
    lo,hi=draws[1249],draws[48749]
    gain=100*(1-med(b)/med(a))
    p,q=pct(a,.9),pct(b,.9)
    return dict(n=len(a),medians=[round(med(a),3),round(med(b),3)],p90=[round(p,3),round(q,3)],
        ratioGain=round(gain,3),pairedGain=round(med(gains),3),ci95=[round(lo,3),round(hi,3)],
        wins=sum(x>0 for x in gains),threshold=bool(gain>=15 and med(gains)>=15 and lo>0 and q<=1.1*p))
def check(data=None):
    if not __debug__:raise RuntimeError('Проверка требует запуска Python без -O.')
    data=data if data is not None else evidence('samples-117.json')
    assert data['version']==V and data['inventory']==INV and data['clock']=='perf_counter_ns'
    assert data['failed']==[] and len(data['pairs'])==PAIR_COUNT
    bundle={'old':E/'inventory-116.json','new':E/'inventory-117.json'}
    manifests={}
    for k,p in bundle.items():
        assert sha(p.read_bytes())==INV[k]
        manifests[k]=load(p)
    scope='workspace-read-v1'
    target=expected_digest()
    control=sha(canonical(expected()))
    assert data['control']==expected()
    for k,h in data['scripts'].items():
        assert k in ('bench116/bench.py','bench116/mapped.py','bench116/streams.py','bench117/sample.py','bench117/series.py')
        assert h==sha((ROOT/'verification'/k).read_bytes())
    assert len(data['scripts'])==5
    vals={k:{}for k in V}
    for n,pair in enumerate(data['pairs'],1):
        assert n==pair['index'] and pair['order']==(['old','new'] if n%2 else ['new','old'])
        assert pair['new']['bytesIn']==pair['old']['bytesIn']
        for k in V:
            s=pair[k]
            assert s['version']==V[k] and s['engine']==ENGINE[k] and s['node']==data['node'] and not s['inference']
            assert s['code']==data['scripts']['bench117/sample.py'] and s['entry']==manifests[k][FOLDER+'server.mjs']
            assert s['ok'] and s['policy']==scope and s['prefix']==([]if k=='old'else['--max-semi-space-size=8'])
            assert s['digest']==target and s['checksum']==control and s['requests']==4224 and s['unique']==4100
            assert s['initial']==4 and s['bytesIn']>0 and s['bytesOut']>0 and len(s['original'])==64
            g=s['groupsUs']
            assert len(g)==1025 and all(type(t)is int and t>0 for t in g)
            assert len(s['private'])==66 and min(s['private'])>0 and s['peakRSS']>0
            assert s['elapsed']>=s['cold']+sum(g)/1000
            assert s['cold']>=s['init']+s['listing']>0
            measured=dict(elapsedMs=s['elapsed'],coldMs=s['cold'],firstMs=st.median(g[1:65])/1000,
                lastMs=st.median(g[-64:])/1000,allWarmMs=st.median(g[1:])/1000,
                warmP90Ms=pct(g[1:],.90)/1000,peakRssMiB=s['peakRSS']/2**20,
                sampledPrivateMiB=max(s['private'])/2**20)
            for key,t in measured.items():vals[k].setdefault(key,[]).append(t)
    m={k:paired(vals['old'][k],vals['new'][k])for k in vals['old']}
    return dict(measures=m,requests=2*PAIR_COUNT*4224,reruns=2*PAIR_COUNT*4096,
        calculations=2*PAIR_COUNT*4100,processes=2*PAIR_COUNT,pairs=PAIR_COUNT,controlBytes=355758,
        controlChecksPerProcess=6,dataset=target)
if __name__=='__main__':
    summary=check()
    assert summary==evidence('comparison-117.json')
    print('Длинные серии. Пары',summary['pairs'],'повторов',summary['reruns'])
    print('Показатель  Медианы  p90  Изменение медиан в %  Парный 95% интервал в %')
    for label,v in summary['measures'].items():
        print(label,v['medians'],v['p90'],v['ratioGain'],v['ci95'])
