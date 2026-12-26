"""Offline paired check. No credentials, live sessions, models or installed runtimes are needed."""
from pathlib import Path
from statistics import median
from math import ceil, comb, isfinite
from hashlib import sha256
import json, sys

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'evidence'
B=ROOT/'verification/bench118'
INV={'old':'8581acb3fa78b9ab1869d771c2f033662b508c2d836e6bd121dbeb7863f25e20',
     'new':'f7113988e526261c42458858f26b13c8d518a6245483fafea46c7b1be29993e7'}
ENG={'old':'native-2534e2d1d1263386','new':'native-0f09a30e681bd83c'}
def sha(f):return sha256(f.read_bytes()).hexdigest()
def load(f):return json.loads(f.read_bytes())
def encode(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode('utf8')
def q(x):return round(float(x),4)
def p90(x):return sorted(x)[ceil(len(x)*.90)-1]
def interval(data):
    # Narrowest symmetric order-statistic interval with coverage >= .95 under the sign test.
    n=len(data)
    k=max(i for i in range(n//2) if 2*sum(comb(n,j)for j in range(i))/2**n<=.05)
    a=sorted(data)
    return [a[k],a[-1-k]]
def compare(records,fn):
    old,new=([fn(r[k])for r in records]for k in INV)
    assert len(records) in (10,20)and all(isfinite(x)and x>0 for x in old+new)
    savings=[100*(a-b)/a for a,b in zip(old,new)]
    med=[median(old),median(new)]
    gain=100*(med[0]-med[1])/med[0]
    lo,hi=interval(savings)
    tail=[p90(old),p90(new)]
    p=100*(tail[1]/tail[0]-1)
    ok=gain>=15 and median(savings)>=15 and lo>0 and p<=10
    return dict(n=len(records),med=list(map(q,med)),p90=list(map(q,tail)),gain=q(gain),paired=q(median(savings)),
                ci=[q(lo),q(hi)],tailChange=q(p),passes=ok,wins=sum(x>0 for x in savings))
def expected():
    # Rebuild the answer without running either release or importing the measured program.
    v=[(9917*i+73)%34033-17000 for i in range(4096)]
    binary=sha256((bytes(range(256))*513)[:131073]).hexdigest()
    n=len(encode(dict(t='a',v=[dict(t='i',v=str(x)) for x in v])))
    def price(i):
        items=[(47*k+7*i)%113 for k in range(12)]
        cost=sum(items)
        for step in range(510+25*(i%3)):cost+=items[step%12]*(step%29)%97
        return str(cost)
    answers={'short':'42','register':['v','a',n],
             'subset':[sum(v[i:i+32])for i in [177,902,2510,3093]],
             'binary':binary,'binary_rerun':[binary]*3,'alternate':[price(i)for i in range(3,12)]}
    for lang in ['node','python','powershell','bun']:
        answers['full_'+lang]=str(sum(v))
        answers['repeat_'+lang]=[str(sum(v))]*4
    return (sha256(encode(v)).hexdigest(),binary,{k:sha256(encode(x)).hexdigest()for k,x in answers.items()})
def check(data,count):
    assert __debug__ and data['ok'] and data['inventory']==INV and data['engines']==ENG
    assert data['model'] is data['provider'] is None and data['transport']=='stdio'
    assert data['source']==sha(B/'comparison.py')
    rows=data['rows']
    assert len(rows)==data['n']==count
    vector,binary,digests=expected()
    assert vector==data['vector'] and binary==data['binary']
    for i,row in enumerate(rows):
        assert row['i']==i and row['warm']==bool(i%2) and row['order']==(list(INV)if i%4 in(0,3)else list(INV)[::-1])
        for k in INV:
            r=row[k]
            assert 'failure' not in r and r['total']==2048 and r['schema']>0 and r['startup']>0
            m=r['measurements']
            assert set(m)==set(digests) and len(m)==14
            for name,v in m.items():
                assert v['digest']==digests[name],(i,k,name)
                assert all(isfinite(v[j])and v[j]>0 for j in ['request','response','ms','rpc_ms','calls'])
                calls={'binary':7 if k=='old' else 3,'binary_rerun':3,'alternate':9,'subset':4}
                assert v['calls']==calls.get(name,4 if name.startswith('repeat_')else 1)
    return rows
def history(doc,inv):
    assert doc['ok'] and doc['mode']=='sourceTransaction' and len(doc['rows'])==40 and doc['steps']==40
    wide=doc['shape']=='large'
    owners=8 if wide else 45
    assert doc['shape'] in ('large','compact') and len(doc['seed']['scopes'])==owners and doc['seed']['n']==2048
    for k in INV:
        name='plugins/native-code-mode/native-releases/'+ENG[k]+'/native-retained-output.mjs'
        assert doc['engines'][k]['module']==inv[k][name]
    parts={}
    for scope in (0,owners):
        items=[x for x in doc['rows']if x['scope']==scope]
        assert len(items)==20
        for i,x in enumerate(items):
            assert x['i']==i and x['order']==(list(INV)[::-1]if i%2 else list(INV))
            assert x['old']['info']==x['new']['info']
            info=x['old']['info']
            assert info['n']==sum(info['scopes'])==2048 and max(info['scopes'])<=256 and 0<info['bytes']<=24*1024**2
            for k in INV:
                assert len(x[k]['times'])==40 and all(t>0 for t in x[k]['times'])
                assert sum(x[k]['times'])<=x[k]['elapsed']+.01
        parts['newOwner' if scope else 'existing']=compare(items,lambda d:d['elapsed'])
    return parts
def report():
    assert __debug__
    inv={'old':E/'inventory-117.json','new':ROOT/'inventory.json'}
    assert {k:sha(f) for k,f in inv.items()}==INV
    inv={k:load(f)for k,f in inv.items()}
    run=load(E/'paired-118.json')
    pilot=load(E/'pilot-118.json')
    check(pilot,2)
    for k in ['source','fixture','vector','binary','node','platform','python','bun']:assert pilot[k]==run[k],k
    rows=check(run,20)
    assert run['fixture']==load(E/'seed-118.json')['sha256']
    def total(c):return sum(v['ms'] for v in c['measurements'].values())
    def wire(c):return sum(v['request']+v['response'] for v in c['measurements'].values())
    def calls(c):return sum(v['calls']for v in c['measurements'].values())
    parts={}
    for warm in [False,True]:
        group=[r for r in rows if r['warm']==warm]
        assert sum(r['order'][0]=='old' for r in group)==5
        parts['warm'if warm else'cold']={k:compare(group,fn) for k,fn in
             [('measured',total),('short',lambda c:c['measurements']['short']['ms']),('startup',lambda c:c['startup'])]}
    ops={name:compare(rows,lambda c:c['measurements'][name]['ms']) for name in rows[0]['old']['measurements']}
    binary=compare(rows,lambda c:sum(c['measurements']['binary'][s]for s in ['request','response']))
    return dict(parts=parts,ops=ops,wire=compare(rows,wire),calls=compare(rows,calls),binaryWire=binary,
                startup=compare(rows,lambda c:c['startup']),schema=compare(rows,lambda c:c['schema']),
                compact=history(load(E/'history-118.json'),inv),wide=history(load(E/'history-wide-118.json'),inv))
if __name__=='__main__':
    z=report()
    assert z==load(E/'performance-118.json')
    if '--json' in sys.argv:print(json.dumps(z,indent=2,ensure_ascii=False))
    else:
        print('Сверены 20 пар по 14 операциям, отдельно 2 пилотные пары и 80 пар записи истории.')
        for key in ('cold','warm'):
            v=z['parts'][key]['measured']
            print(key,'мс',v['med'],'p90',v['p90'],'парное изменение, %',v['paired'],'интервал',v['ci'])
        print('Вызовы',z['calls']['med'],'байты',z['wire']['med'])
        print('Только локальный stdio. Установка, прогрев, подготовка трёх программ, интерфейс и генерация модели не входят в сумму.')
