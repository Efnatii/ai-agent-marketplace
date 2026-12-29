"""Independent recheck of source, data and paired totals. No models, external files or network."""
from pathlib import Path
from collections import defaultdict
from statistics import median
from math import ceil,isfinite
from random import Random
from itertools import permutations,combinations
import hashlib,json,csv,io,sys
sys.dont_write_bytecode=True
def sig(data):return hashlib.sha256(data).hexdigest()
def read(p):return json.loads(p.read_bytes())
def q(s,f):return sorted(s)[ceil(f*len(s))-1]
def material():
    codes=['K-'+str(11003+17*i)for i in range(391)]
    old={k:(3+i*19)%404 for i,k in enumerate(codes)}
    new=old.copy()
    for i,qty in [(0,54),(103,911),(368,0)]:new[codes[i]]=qty
    del new[codes[307]]
    new['K-68204']=507
    check=list(old.items())
    check.insert(7,(codes[223],472))
    check.append((codes[4],651))
    return check,list(old.items()),list(new.items())[::-1]

def oracle():
    a,b,c=material()
    hashes={}
    for title,rows in zip(['check.csv','v10.csv','v11.csv'],[a,b,c]):
        s=io.StringIO(newline='')
        w=csv.writer(s,lineterminator='\n')
        w.writerow(['Код','Количество'])
        w.writerows(rows)
        hashes[title]=sig(s.getvalue().encode())
    grouped=defaultdict(list)
    for x,n in a:grouped[x].append(n)
    old,new=dict(b),dict(c)
    assert len(old)==len(b)==len(c)==len(new)==391 and len(a)==393
    return hashes,dict(duplicates={k:v for k,v in grouped.items()if len(v)>1},
        changes={k:[old[k],new[k]]for k in old.keys()&new.keys() if old[k]!=new[k]},
        added={k:new[k]for k in new.keys()-old.keys()},removed={k:old[k]for k in old.keys()-new.keys()})
def verify(root):
    if not __debug__:raise RuntimeError('Запустите без -O')
    t=root/'tests'
    ev=root/'evidence'
    data=read(ev/'csv-143.json')
    languages=read(ev/'languages-143.json')
    choices=read(ev/'language-paths-143.json')
    inv=sig((root/'inventory.json').read_bytes())
    assert data['inventory']==languages['inventory']==choices['inventory']==inv
    assert choices['test']==sig((t/'language-paths-142.mjs').read_bytes()) and choices['previous']==sig((ev/'inventory-142.json').read_bytes())
    a,b=choices['runs']
    assert len(a)==len(b)==len(set(i['query'] for i in b))==63 and sum(x['expected'] is not None for x in b)==27
    assert all(i['query']==k['query'] and i['expected']==k['expected']for i,k in zip(a,b))
    for cases in [a,b]:
        assert all(row['ok']==(row['expected']==row['actual']==row['batch']) for row in cases)
    assert [sum(row['ok']for row in cases)for cases in (a,b)]==[63,63]
    assert choices['inference'] is False and languages['modelInference']is False
    samples=read(t/'examples-142.json')
    assert languages['source']==sig((t/'additional_142.py').read_bytes())and languages['examples']==sig((t/'examples-142.json').read_bytes())
    assert set(languages['executed'])==set(samples)==set('c cpp csharp rust r julia octave matlab lua wasm sql'.split())
    assert languages['version']=='1.0.43' and languages['host']==read(ev/'marketplace-field143.json')['cli']
    for k,row in languages['executed'].items():
        assert row['exit']==0 and row['language']==k and row['output']==samples[k]['expected'] and row['calls']>=2
        assert row['program'] and row['route']==('query' if k=='sql' else k) and row['hostMs']>0
    d=data['mark']
    assert d['version']=='1.0.43' and d['inventory']==inv and d['app']==languages['host'] and not d['modelInference']
    assert d['js']==sig((t/'table-node-142.mjs').read_bytes()) and d['operations']==sig((t/'table-native-143.mjs').read_bytes())
    assert (d['data'],d['oracle'])==oracle()
    arms=['direct','code','native','tables']
    rows=data['rows']
    assert len(rows)==24 and set(permutations(arms))==set(tuple(row['order'])for row in rows)
    order=list(permutations(arms))
    Random(47142).shuffle(order)
    assert order==[tuple(row['order'])for row in rows]
    report=data['statistics']
    assert len({stat['requestSha'] for row in rows for stat in row['stats'].values()})==96
    for key in arms:
        obs=[row['stats'][key]for row in rows]
        x=[r['ms'] for r in obs]
        assert all(r['calls']==(2 if key=='tables'else 1) and r['argBytes']>0 and r['outBytes']>0 and len(r['resultSha'])==64 and isfinite(r['ms'])and r['ms']>0 for r in obs)
        assert report[key]==dict(median=round(median(x),3),p90=q(x,.9),**{k:median(v[k]for v in obs)for k in ['calls','argBytes','outBytes']})
    assert len(data['comparisons'])==6
    for (x,y),stamp in zip(combinations(arms,2),data['comparisons']):
        def gain(index):
            a,b=[median(rows[i]['stats'][arm]['ms']for i in index)for arm in (x,y)]
            return round(100*(a-b)/a,2)
        gen=Random(142)
        samples=[gain(gen.choices(range(24),k=24))for _ in range(4000)]
        assert stamp==dict(base=x,target=y,improvement=gain(range(24)),ci95=[q(samples,.025),q(samples,.975)],p90Change=round(100*(report[y]['p90']/report[x]['p90']-1),2))
    print('Проверены 63 подсказки, 11 программ и 24 порядка исполнения на трёх таблицах.')
if __name__=='__main__':verify(Path(__file__).resolve().parents[1])
