"""Read only: independently recompute paired timings and routing scores from the shipped observations."""
from pathlib import Path
from statistics import median
from collections import Counter
from random import Random
from math import isfinite,ceil
import sys,hashlib,json
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def quant(xs,f):return sorted(xs)[ceil(f*len(xs))-1]
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Нужен обычный Python без -O')
    def read(f):return json.loads((root/'evidence'/f).read_bytes())
    b=read('benchmarks-143.json')
    s=read('selection-143.json')
    assert b['inventory']==s['inventory']==digest(root/'inventory.json')
    assert b['model'] is s['model'] is False and b['versions']==['1.0.42','1.0.43']
    assert b['engines']==['native-cd254097f30f6abd','native-5abbea1abdb2b5d9'] and b['driver']==digest(root/'tests/paired_143.py')
    assert b['client']==digest(root/'tests/session_client.py')
    assert b['profile']=='workspace-read-v1' and b['units']==['ms','calls','request_bytes','response_bytes']
    assert b['pairs']==len(b['rows'])==40
    tasks={'open','common','projects','python','node','powershell','bun','duplicates','diff'}
    assert tasks==set(b['statistics'])
    for i,row in enumerate(b['rows']):
        assert row['order']==[i%2,1-i%2] and tasks==set(row['measurements'])
        for task,arms in row['measurements'].items():
            assert [a[1]for a in arms]==[1,1]
            assert all(len(a)==4 and 0<a[0] and isfinite(a[0]) and all(type(v)==int and v>=0 for v in a[1:])for a in arms)
    accepted=[]
    for name,reported in b['statistics'].items():
        pairs=[a['measurements'][name]for a in b['rows']]
        def vals(i,col=0):return [item[i][col]for item in pairs]
        x,y=vals(0),vals(1)
        def gain(idx):
            left,right=[median(v[i]for i in idx)for v in (x,y)]
            return round(100*(left-right)/left,2)
        rng=Random(4039)
        resamples=[gain(rng.choices(range(40),k=40))for _ in range(3500)]
        lo,hi=[quant(resamples,f)for f in (.025,.975)]
        p90=[quant(v,.9) for v in (x,y)]
        delta=gain(range(40))
        assert reported==dict(median=[round(median(v),3)for v in (x,y)],p90=p90,improvement=delta,
             paired95=[lo,hi],calls=[vals(i,1)[0]for i in range(2)],
             requestBytes=[int(median(vals(i,2)))for i in range(2)],
             responseBytes=[int(median(vals(i,3)))for i in range(2)]),name
        if delta>=15 and lo>0 and p90[1]<=1.1*p90[0]:accepted.append(name)
    assert sorted(accepted)==read('csv-143.json')['acceptedBenchmarks']
    assert len(s['rows'])==96 and all(digest(root/'tests'/f)==h for f,h in s['test'].items())
    expected={'workflows':(50,50),'languages':(26,26),'controls':(20,20)}
    by=Counter()
    for row in s['rows']:
        rule=row['expected']
        opts=rule.lstrip('!').split()
        assert row['query'] and len(row['choices'])==2
        ok=[(v in opts)!=rule.startswith('!')for v in row['choices']]
        assert ok==row['correct']
        for i,x in enumerate(ok):by[row['group'],i]+=x
    for i in range(2):
        check={name:{'pass':by[name,i],'total':sum(x['group']==name for x in s['rows'])} for name in expected}
        assert s['groups'][i]==check
        assert all(check[k]['total']==v[0] and check[k]['pass']==v[1-i] for k,v in expected.items())
    extra=read('focus-143.json')
    assert extra['inventory']==b['inventory'] and extra['test']==digest(root/'tests/focus-141.mjs')
    assert extra['model'] is False and extra['previous']==s['previous']
    first,last=extra['runs']
    assert len(first)==len(last)==30
    assert len(set(v['query']for v in last))==29
    assert not set(v['query']for v in last)&set(v['query']for v in s['rows'])
    expected=[('2.0.1','node'),('7.0.3','bun'),('2.0.1','node'),('7.0.3','node'),('2.0.1','node'),('7.0.3','bun')]
    for m,rows in enumerate((first,last)):
        i=0
        for r,f in zip(rows,first):
            rule=f['expected']
            assert r['query']==f['query']and r['expected']==rule
            ok=r.get('actual')==r.get('batch') and ((r.get('actual')==rule.lstrip('!'))!=rule.startswith('!'))
            if rule=='panel-series-x40':
                ok=ok and (r.get('version'),r.get('language'))==expected[i]
                i+=1
            assert r['ok']==ok,(m,r)
        assert i==6 and sum(r['ok']for r in rows)==[30,30][m]
    c=read('cold-143.json')
    assert c['driver']==digest(root/'tests/cold_143.py') and c['client']==b['client']
    assert c['versions']==['1.0.42','1.0.42','1.0.43'] and not c['model'] and c['unit']=='ms'
    assert c['columns']==['total','initialize','tools','firstHelp']
    assert c['inventory']==b['inventory'] and len(c['rows'])==120
    orders=Counter(tuple(r['order'])for r in c['rows'])
    assert len(orders)==6 and all(n==20 and sorted(order)==[0,1,2]for order,n in orders.items())
    assert all(len(row['values'])==3 and all(len(a)==4 and min(a)>0 and abs(a[0]-sum(a[1:]))<0.001 for a in row['values']) for row in c['rows'])
    rep=c['results']
    for step,k in enumerate(c['columns']):
        values=[[r['values'][col][step]for r in c['rows']]for col in range(3)]
        assert rep[k]==dict(median=[round(median(v),3)for v in values],p90=[quant(v,.9)for v in values])
        if step:continue
        for key,left,right in [('originalComparison',0,2),('control',0,1),('sourceComparison',1,2)]:
            def delta(selection):
                l,r=[quant([values[arm][i]for i in selection],.9)for arm in [left,right]]
                return 100*(r/l-1)
            rand=Random(1413)
            test=[delta(rand.choices(range(120),k=120))for _ in range(3500)]
            assert rep[key]==dict(p90Change=round(delta(range(120)),2),paired95=[round(quant(test,q),2)for q in (.025,.975)])
    print('Серии, прошедшие критерий ускорения',len(accepted),'из',len(tasks))
    return b['statistics']
if __name__=='__main__':
    for op,m in verify().items():
        print(op,'медианы, мс',*m['median'],'p90',*m['p90'],'изменение, %',m['improvement'],'парный интервал',m['paired95'])
    print('Пересчитано 9 серий по 40 пар, 120 троек холодного старта и 126 случаев выбора в двух версиях.')
