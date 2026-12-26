"""Пересчитать парные измерения по исходным наблюдениям. Работа без сети и без установленного Native."""
from pathlib import Path
import hashlib
import json
import math
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
E = ROOT / 'evidence'
ENGINE = 'native-b7876cdd970ff972'
PREVIOUS = 'native-89877e007d2e5013'
NEW = '8ae7bce1e0088382a5706946d15652b092250b4785639d421b9e741f6b9024ca'
OLD = '9bdc12540d053710d20938225a5a935a5ee6656f71018e231ec12c2fdf83f6ab'
LANG = ('inline','ps','bun','node')
PLANS = [*LANG]+[mode+'-'+str(n) for mode in ('same','pinned','args','named') for n in (0,720)]
P = 'plugins/native-code-mode/native-releases/'
median = statistics.median

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def read(name):
    return json.loads((E/name).read_bytes())

def pct90(values):
    return sorted(values)[math.ceil(len(values)*.9)-1]
def numbers(a,b):
    delta = [(x-y)/x*100 for x,y in zip(a,b,strict=True)]
    generator=random.Random(20261225)
    dist=sorted(median(generator.choices(delta,k=len(delta)))for _ in range(10_000))
    gain=(1-median(b)/median(a))*100
    tail=(pct90(b)/pct90(a)-1)*100
    return dict(n=len(a),before=round(median(a),4),after=round(median(b),4),
        p90=[pct90(a),pct90(b)],ratioGain=round(gain,2),pairedGain=round(median(delta),2),
        p90Increase=round(tail,2),ci95=[round(dist[249],2),round(dist[9749],2)],
        wins=sum(d>0 for d in delta),meetsThreshold=(len(a)>=20 and gain>=15 and dist[249]>0 and tail<=10))
def answer(label,i):
    if label in LANG:return str(i%10)
    if label in ('cold','history'):return {'cold':'42','history':'found'}[label]
    mode,n=label.split('-')
    index=0 if mode in ('same','pinned') else i
    data=[(47*k+7*index)%113 for k in range(12)]
    # Independently compute the reference value instead of executing the submitted Python.
    result=sum(data)
    for k in range(int(n)):result+=(data[k%12]*(k%29))%97
    return str(result)
def part(receipt,labels,count,main):
    assert receipt['policy']=='workspace-read-v1' and receipt['complete'] and receipt['inference'] is False
    assert len(receipt['rows'])==2*count*len(labels)
    for name,digest in receipt['scripts'].items():
        assert Path(name).name==name and sha(ROOT/'verification/bench116'/name)==digest,name
    result={}
    offset=0
    for ix,label in enumerate(labels):
        bucket={'old':[],'new':[]}
        for i in range(1,count+1):
            first='new' if (i+ix)%2 else 'old'
            if not main:first='old' if i%2 else 'new'
            for side in [first,'new' if first=='old' else 'old']:
                row=receipt['rows'][offset]
                offset+=1
                assert (row['i'],row['label'],row['side'])==(i,label,side)
                assert row['value']==answer(label,i)
                assert all(math.isfinite(row[k]) and row[k]>0 for k in ['ms','request','response','visible'])
                assert row['visible']<=row['response']
                expected=1
                if side=='old':
                    if label=='history':expected=3
                    elif label.startswith('named-'):expected=2
                assert row['calls']==expected
                if label=='history':assert row['entries']==(56 if side=='old' else 1)
                if label=='cold':assert row['ms']>=row['ready']>0 and 0<row['first']<=row['ms']
                bucket[side].append(row)
        def pair(key):return [[q[key]for q in seq]for seq in bucket.values()]
        r=numbers(*pair('ms'))
        for k in ('calls','request','response','visible'):r[k]=list(map(median,pair(k)))
        assert r==receipt['stats'][label],(label,r)
        result[label]=r
    assert set(result)==set(receipt['stats'])
    return result

def check():
    if not __debug__:raise ValueError('Запустите без -O')
    assert sha(E/'inventory-116.json')==NEW and sha(E/'inventory-115.json')==OLD
    data=read('performance-116.json')
    assert data['inventory']==NEW and data['previous']==OLD
    a,b=data['warm'],data['coldLookup']
    assert (b['entries'],b['position'])==(56,52)
    assert a['bun']==b['bun']
    for key,eng,manifest in [('new',ENGINE,E/'inventory-116.json'),('old',PREVIOUS,E/'inventory-115.json')]:
        known=json.loads(manifest.read_bytes())
        rec=a['engines'][key]
        assert rec['name']==b['engines'][key]==eng and rec['server']['version'].endswith(eng)
        for k,digest in rec['source'].items():assert known[P+eng+'/'+k]==digest,k
        assert set(rec['source'])=={k.rsplit('/',1)[1]for k in known if k.startswith(P+eng+'/')
            and k[len(P+eng+'/'):].count('/')==0 and Path(k).suffix in ('.mjs','.py','.ps1')}
    res=part(a,PLANS,40,True)|part(b,['history','cold'],20,False)
    return dict(pairs=sum(x['n']for x in res.values()),threshold=[k for k,v in res.items()if v['meetsThreshold']],results=res)
if __name__=='__main__':
    proof=check()
    assert proof==read('comparison-116.json')
    print('Пар измерений',proof['pairs'])
    print('Сценарий  Медианы, мс  p90, мс  Выигрыш, %  Интервал пар, %  Порог')
    for variant,r in proof['results'].items():
        print(variant,r['before'],r['after'],r['p90'],r['ratioGain'],r['ci95'],'да' if r['meetsThreshold'] else 'нет')
