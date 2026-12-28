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
    b=read('benchmarks-140.json')
    s=read('selection-140.json')
    assert b['inventory']==s['inventory']==digest(root/'inventory.json')
    assert b['model'] is s['model'] is False and b['versions']==['1.0.39','1.0.40']
    assert b['engines']==['native-9b86c1502bcd989c','native-2f141dfb2db8c5d7'] and b['driver']==digest(root/'tests/paired_140.py')
    assert b['client']==digest(root/'tests/session_client.py')
    assert b['profile']=='workspace-read-v1' and b['units']==['ms','calls','request_bytes','response_bytes']
    assert b['pairs']==len(b['rows'])==40
    tasks={'open','common','projects','python','node','powershell','bun'}
    assert tasks==set(b['statistics'])
    for i,row in enumerate(b['rows']):
        assert row['order']==[i%2,1-i%2] and tasks==set(row['measurements'])
        for task,arms in row['measurements'].items():
            assert [a[1]for a in arms]==([2,1]if task=='projects'else [1,1])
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
    assert set(accepted)=={'common','projects'}
    assert len(s['rows'])==96 and all(digest(root/'tests'/f)==h for f,h in s['test'].items())
    expected={'workflows':(50,31),'languages':(26,23),'controls':(20,18)}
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
    return b['statistics']
if __name__=='__main__':
    for op,m in verify().items():
        print(op,'медианы, мс',*m['median'],'p90',*m['p90'],'изменение, %',m['improvement'],'парный интервал',m['paired95'])
    print('Пересчитано 7 серий по 40 пар и 96 задач в двух версиях.')
