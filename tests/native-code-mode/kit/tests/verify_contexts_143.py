"""Recheck scope, negative controls, expected selections and actual computation outputs."""
from pathlib import Path
from collections import Counter
import hashlib,json,re,sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import selected_methods143 as methods
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(path.read_bytes())
def verify(root,tail=True):
    t=root/'tests';f=root/'evidence'
    pick=read(f/'contexts-143.json')
    new=sha(root/'inventory.json')
    assert pick['inventory']==new and pick['control']==sha(f/'inventory-142.json')
    assert pick['test']==sha(t/'task-context-143.mjs') and pick['inference'] is False
    assert set(pick['samples'])=={'development','additional'}
    seen=set()
    for name,prefix,types,prior in [
        ('development','selection',dict(source=21,ambiguous=25,method=36),42),
        ('additional','holdout',dict(source=11,ambiguous=11,method=12),19)]:
        sample=pick['samples'][name]
        path=t/(prefix+'-cases-143.json')
        mat=read(path)
        assert sha(path)==sample['queries'] and Counter(q[0]for q in mat)==types
        for q in mat:
            k=tuple(q[2:])
            assert k not in seen
            seen.add(k)
        for side,count in [('old',prior),('new',len(mat))]:
            rows=sample[side]
            assert len(rows)==len(mat) and sum(x['passed']for x in rows)==count
            for i,(row,query)in enumerate(zip(rows,mat)):
                kind,want=query[:2]
                assert row['id']==i and row['kind']==kind and row['expected']==want
                actual=row['single']
                assert actual==row['group']
                if kind=='ambiguous':
                    assert want=='abstain' and actual!='query' and not row.get('preflight')
                    success=True
                elif want.startswith('!'):
                    success=actual!=want[1:]
                else:
                    success=actual==want
                assert row['passed']==success,(name,side,i)
                if side=='new' and kind=='source'and want!='query':
                    assert row['language']==want and row['preflight']=={'op':'doctor','language':want}
    assert len(seen)==116
    data=read(f/'methods-143.json')
    assert data['inventory']==new and data['test']==sha(t/'selected_methods143.py') and not data['inference']
    assert data['cli']==read(f/'marketplace-field143.json')['cli']
    assert [c['id'] for c in data['rows']]==[q[0]for q in methods.samples]
    assert set(data['terminal'])=={'57','62'}
    for item in data['rows']:
        methods.check(item)
        rec=pick['samples']['development']['new'][item['id']]
        assert item['name']==rec['single'] and item['language']==rec['language']
        if item['ts']:
            raw=data['terminal'][str(item['id'])]
            assert re.sub(r'\x1b\[[0-9;]*m','',raw)==item['output']
    assert data['rounds'] and all(len(key)==64 and d['succeeded']and d['calls']>=1+len(d['batch']) for key,d in data['rounds'].items())
    assert {i for a in data['rounds'].values()for i in a['batch']}=={c['id']for c in data['rows']}
    if tail:
        import tail_143
        tail_143.verify(root)
    return True
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Нужен Python без оптимизации')
    verify(Path(__file__).resolve().parents[1])
    print('116 cases in two modes and two versions, 10 computations, 720 Python executions: OK')
