"""Independent verification of timings, paired intervals and exact result checks from the shipped samples.
Run python -I -B tests/measures_136.py to calculate metrics without using the network or any package."""
from collections import Counter
import hashlib,json,math,random,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def describe(a):
    assert a and all(type(x)in (int,float) and math.isfinite(x) and x>=0 for x in a)
    return dict(n=len(a),median=round(statistics.median(a),4),p90=round(sorted(a)[math.ceil(.9*len(a))-1],4),min=round(min(a),4),max=round(max(a),4))
def comparison(a,b,group=1):
    """Resample matched independent connections, keeping first and repeat together."""
    assert len(a)==len(b) and len(a)%group==0 and min(a)>0 and min(b)>0
    n=len(a)//group
    def delta(x,y):return 100*(1-statistics.median(y)/statistics.median(x))
    rng=random.Random(136)
    boot=[]
    for _ in range(10000):
        ids=rng.choices(range(n),k=n)
        ii=[j*group+h for j in ids for h in range(group)]
        boot.append(delta([a[i]for i in ii],[b[i]for i in ii]))
    boot.sort()
    d=delta(a,b)
    ci=[round(boot[i],2)for i in (249,9749)]
    x=describe(a)
    y=describe(b)
    return dict(old=x,new=y,gain=round(d,2),ci=ci,wins=sum(r>s for r,s in zip(a,b)),
        connections=n,gate=len(a)>=20 and d>=15 and ci[0]>0 and y['p90']<=x['p90']*1.1)
def series(records,arms,fields):
    x={k:[z for z in records if z['arm']==k]for k in arms}
    assert all([(r['connection'],r['phase'])for r in g]==[(i,j) for i in range(10)for j in ('first','repeat')]for g in x.values())
    assert len(set(r['response']for r in records))==1
    assert all(abs(r['total']-r['ms']-(r['ready']if r['phase']=='first'else 0))<=.002 for r in records)
    assert all(r['toolText']==r['tx']+r['rx']and r['requestJsonTokens']>0 for r in records)
    stats={k:{f:describe([row[f]for row in rows])for f in fields}for k,rows in x.items()}
    phases={k:{p:describe([row['ms']for row in rows if row['phase']==p])for p in ('first','repeat')}for k,rows in x.items()}
    def compare(k,l,f='ms'):
        return comparison([r[f]for r in x[k]],[r[f]for r in x[l]],2)
    contrasts={k+'-c':compare(k,'c')for k in arms if k!='c'}
    contrasts['a-b']=compare('a','b')
    if 'd'in arms:contrasts['e-d']=compare('e','d')
    firstEnd={k:describe([row['total']for row in rows if row['phase']=='first'])for k,rows in x.items()}
    endToEnd={k:compare(*k.split('-'),f='total')for k in contrasts}
    perPhase={}
    for p,field in [('first','total'),('repeat','ms')]:
        paired={k:[r[field]for r in group if r['phase']==p]for k,group in x.items()}
        perPhase[p]={key:comparison(*(paired[k] for k in key.split('-')))for key in contrasts}
    return dict(stats=stats,phases=phases,contrasts=contrasts,firstEnd=firstEnd,includingStartup=endToEnd,perPhase=perPhase)
def attempts(kns):
    rows=kns['records']
    delays=Counter()
    for f in kns.get('failedConnections',[]):
        assert f['ms']>=0 and f['stage'] in 'abcde' and 0<=f['slot']<10
        assert isinstance(f['type'],str) and f['type']
        delays[(f['stage'],f['slot'])]+=f['ms']
    total={a:[row['total']+(delays[a,row['connection']]if row['phase']=='first'else 0)
              for row in rows if row['arm']==a]for a in 'abcde'}
    return dict(count=50+len(kns.get('failedConnections',[])),lostMs=sum(delays.values()),
                times={k:describe(v) for k,v in total.items()},
                contrasts={k+'-c':comparison(v,total['c'],2) for k,v in total.items() if k!='c'})
def score(data):
    assert not data['inference'] and data['version']=='1.0.36'
    common='ms total ready requests tx rx toolText requestJsonTokens requestBytes'.split()
    kns=data['kns']['records']
    pages=data['pages']['records']
    assert len(kns)==100 and len(pages)==60
    for row in kns:
        assert row['lines']==208 and row['catalogBytes']==8399 and row['proof']==data['kns']['catalog']
        assert row['localTail']>=0 and row['done']==4
    assert all(row['pages']==11 and row['rows']==100 and row['last']and row['mcpBytes']==56761 for row in pages)
    assert all(r['requests']==(3 if r['arm']=='a'else 2)for r in kns)
    assert all(r['requests']==(12 if r['arm']=='a'else 2)for r in pages)
    for group,arms in ((kns,'abcde'),(pages,'abc')):
        for i in range(10):
            for phase in ('first','repeat'):
                rows=[r for r in group if r['connection']==i and r['phase']==phase]
                assert sorted(r['slot']for r in rows)==list(range(len(arms)))
                assert sorted(r['arm']for r in rows)==list(arms)
        assert all(r['requestBytes']>=r['requestJsonTokens'] and r['toolText']>0 for r in group)
    calculated={'kns':series(kns,'abcde',common+['localMs','sdkMs','catalogMs','readMs','afterCatalog','localTail']),
                'pages':series(pages,'abc',common+['mcpBytes','schema'])}
    calculated['kns']['includingFailures']=attempts(data['kns'])
    for lang,items in data['reuse'].items():
        assert [(r['connection'],r['phase']) for r in items]==[(i,k)for i in range(20)for k in ('cold','warm')]
        assert len(items)==40 and all(x['equal'] and x['counter'] and (x['pid'] or lang=='node') for x in items)
        tests={}
        for p in ('cold','warm','both'):
            v=[r for r in items if p=='both' or r['phase']==p]
            assert Counter(r['order']for r in v)=={'AB':len(v)//2,'BA':len(v)//2}
            tests[p]=comparison([r['a']for r in v],[r['b']for r in v],2 if p=='both' else 1)
        calculated.setdefault('reuse',{})[lang]=tests
    assert set(calculated['reuse'])=={'python','powershell','node','bun'}
    return calculated
def coverage(data,names):
    assert len(names)==46 and not data['inference'] and set(data['methods'])==set(names)
    assert data['plan']==[r['order'] for r in data['samples']]==['ab','ba']*10
    for arm in 'ab':
        assert sum(s[arm]['calls']for s in data['samples'])==data['counts'][arm]
        for sample in data['samples']:
            a=sample[arm]
            assert len(a['rows'])==54 and a['calls']==sum(1+r['waits']for r in a['rows'])
            assert all(r['ms']>=0 for r in a['rows'])
        for name,task in data['methods'].items():
            groups=[[r for r in sample[arm]['rows']if r['method']==name]for sample in data['samples']]
            assert task[arm]['ms']==describe([statistics.median(r['ms']for r in rows)for rows in groups])
            wrong=sum(1 for g in groups for r in g if not r['correct'])
            assert wrong==task[arm]['wrong']==(20 if name=='engineering.check' and arm=='a' else 0)
            assert task['equivalent']==(name!='engineering.check')
    return True
def verify(root=ROOT):
    def read(k):return json.loads((root/'evidence'/(k+'-136.json')).read_bytes())
    b=read('benchmarks')
    assert b['method']==hashlib.sha256((root/'tests/measures_136.py').read_bytes()).hexdigest()
    assert score(b)==b['metrics']
    assert b['kns']['failedConnections']==[dict(type='RuntimeError',ms=13078,stage='c',slot=8),dict(type='RuntimeError',ms=18094,stage='e',slot=8)]
    assert b['metrics']['kns']['includingFailures']['lostMs']==31172
    assert not b['pages']['failedConnections'] and not b['pilot']['kns']['failedConnections']
    coverage(read('coverage'),read('operations')['operations']['declared'])
    return b['metrics']
if __name__=='__main__':
    if not __debug__:raise SystemExit('Запустите без -O')
    m=verify()
    for name in ('kns','pages'):
        print(name,'ms', {k:stats['ms']['median']for k,stats in m[name]['stats'].items()})
    print('Warm ms', {k:res['warm']['new']['median']for k,res in m['reuse'].items()})
