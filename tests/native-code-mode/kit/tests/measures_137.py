"""Recompute paired results offline. First and repeat are clustered by connection.
No API, model generation, network request, hidden preparation time or external dependency."""
import sys, json, hashlib, statistics
from collections import Counter
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from measures_136 import describe,comparison
def series(records,arms,fields):
    x={k:[z for z in records if z['arm']==k]for k in arms}
    assert all([(r['connection'],r['phase'])for r in g]==[(i,j) for i in range(20)for j in ('first','repeat')]for g in x.values())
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
        assert f['ms']>=0 and f['stage'] in 'abcde' and 0<=f['slot']<20
        assert isinstance(f['type'],str) and f['type']
        delays[(f['stage'],f['slot'])]+=f['ms']
    total={a:[row['total']+(delays[a,row['connection']]if row['phase']=='first'else 0)
              for row in rows if row['arm']==a]for a in 'abcde'}
    return dict(count=100+len(kns.get('failedConnections',[])),lostMs=sum(delays.values()),
                times={k:describe(v) for k,v in total.items()},
                contrasts={k+'-c':comparison(v,total['c'],2) for k,v in total.items() if k!='c'})
def score(data):
    assert not data['inference'] and data['version']=='1.0.37'
    common='ms total ready requests tx rx toolText requestJsonTokens requestBytes'.split()
    kns=data['kns']['records']
    pages=data['pages']['records']
    assert len(kns)==200 and len(pages)==120
    for row in kns:
        assert row['lines']==208 and row['catalogBytes']==8399 and row['proof']==data['kns']['catalog']
        assert row['localTail']>=0 and row['done']==4
    assert all(row['pages']==11 and row['rows']==100 and row['last']and row['mcpBytes']==56761 for row in pages)
    assert all(r['requests']==(3 if r['arm']=='a'else 2)for r in kns)
    assert all(r['requests']==(12 if r['arm']=='a'else 2)for r in pages)
    for group,arms in ((kns,'abcde'),(pages,'abc')):
        for i in range(20):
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
            assert wrong==task[arm]['wrong']==0
            assert task[arm]['waits']==sum(r['waits'] for g in groups for r in g)
            assert task['equivalent']
    return True

def verify(root=ROOT):
    def read(k):return json.loads((root/'evidence'/(k+'-137.json')).read_bytes())
    b=read('benchmarks')
    assert b['inventory']==read('coverage')['inventory']==hashlib.sha256((root/'inventory.json').read_bytes()).hexdigest()
    assert b['method']==hashlib.sha256((root/'tests/measures_137.py').read_bytes()).hexdigest()
    assert score(b)==b['metrics']
    assert b['pages']['encoding']=='o200k_base'
    assert all(set(r)>=set(('arm','slot','ms'))and 0<=r['slot']<3 and r['ms']>0 for r in b['pages']['records'])
    assert all(v['stable'] and v['total']==62 and v['counts']==[41,11,10] for v in b['selection']['summary'].values())
    assert b['selection']['order']==['ab','ba']*10
    assert coverage(read('coverage'),read('operations')['operations']['declared'])
    return b['metrics']
if __name__=='__main__':
    if not __debug__:raise SystemExit('Запустите без -O')
    m=verify()
    for name in ('kns','pages'):
        print(name,'ms', {k:stats['ms']['median']for k,stats in m[name]['stats'].items()})
        print('B to C',m[name]['contrasts']['b-c'])
    print('Warm ms', {k:res['warm']['new']['median']for k,res in m['reuse'].items()})
