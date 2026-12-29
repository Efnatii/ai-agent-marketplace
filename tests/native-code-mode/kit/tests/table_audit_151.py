"""Plain Python regression for identity checks. No external files or third-party imports."""
import sys,json,unittest,random,copy
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
engine,=(ROOT/'plugins/native-code-mode/native-releases').iterdir()
sys.path.insert(0,str(engine))
import native_lab as nl
from native_lab import tables
def run(a,b,key='id',**kw):
    return nl.execute({'op':'table.diff'},dict(before=a,after=b,key=key,**kw))
class Audit(unittest.TestCase):
    def test_default_and_opt_in(self):
        a,b=[{'id':0,'v':None},{'id':1,'v':False}],[{'id':0},{'id':1,'v':0}]
        old=run(a,b)
        self.assertEqual(set(old),{'added','removed','changed','unchanged'})
        self.assertEqual(old,run(a,b,audit=False))
        d=run(a,b,audit=True)
        self.assertTrue(d['ok'] and d['complete'])
        self.assertEqual(d['issues'],[])
        self.assertEqual({k:d[k] for k in old},old)
        self.assertEqual(d['key_audit']['totals']['changed'],2)
        self.assertEqual(d['changed'][0]['fields']['v']['missing'],'after')
        for bad in (1,0,None,'yes',[],{}):
            with self.assertRaisesRegex(ValueError,'audit'):
                run(a,b,audit=bad)
    def test_both_sides_without_unreliable_pairing(self):
        a=[{'x':'A','y':1},{'x':'A','y':1},{'x':'A','y':2},{'x':'A'},{'x':'A','y':1}]
        b=[{'x':'B','y':0},{'y':0,'x':' '},{'x':'B','y':0},{}]
        x=run(a,b,['x','y'],audit=True)
        self.assertFalse(x['ok'] or x['complete'])
        self.assertFalse({'added','changed','removed','unchanged'} & x.keys())
        self.assertEqual([(i['side'],i['rows'])for i in x['issues']],
            [('before',[1,2]),('before',[4]),('before',[1,5]),('after',[2]),('after',[1,3]),('after',[4])])
        self.assertEqual(x['issues'][-1]['columns'],['x','y'])
        self.assertEqual(x['key_audit']['before'],dict(rows=5,distinct=2,duplicate_rows=2,empty_rows=1))
        self.assertEqual(x['key_audit']['after'],dict(rows=4,distinct=1,duplicate_rows=1,empty_rows=2))
        self.assertEqual(nl.select_result(x,['changed']),x)
        with self.assertRaisesRegex(ValueError,'Повтор ключа'):run(a,b,['x','y'])
        with self.assertRaisesRegex(ValueError,'Пустой ключ'):run([],b,['x','y'])
        for key in ('',[],['id','id']):
            with self.assertRaises(ValueError):run([],[],key,audit=True)
    def test_each_source_once_and_no_rewrites(self):
        a,b=[{'id':'A','x':0}],[{'id':'B','x':9}]
        src={'a':a,'b':b};old=copy.deepcopy(src);seen=[]
        load=tables.load
        def get(s,db):
            seen.append(s)
            class Result:
                def to_pylist(self):return src[s]
            return Result(),None
        try:
            tables.load=get
            x=run('a','b',audit=True)
        finally:tables.load=load
        self.assertEqual(seen,['a','b'])
        self.assertEqual(old,src)
        self.assertEqual(x['key_audit']['totals'],dict(added=1,removed=1,changed=0,unchanged=0))
    def test_full_counts_preserved_in_preview(self):
        d=run([{'id':i,'a':0}for i in range(120)],[{'id':i,'a':1}for i in range(120)],audit=True)
        class Memory:
            def put(self,key,data,*a,**kw):
                self.data=json.loads(data)
                return {'ref':{'name':key,'version':1}}
        db=Memory()
        shown=json.loads(nl.bounded(d,dict(budget=740),{'op':'table.diff'},db))
        self.assertTrue(shown['filtered']and shown['original'])
        self.assertEqual(shown['key_audit']['totals']['changed'],120)
        self.assertLess(len(shown.get('changed',[])),120)
        self.assertEqual(db.data,d)
        self.assertIn('key_audit',nl.select_result(d,['changed']))
    def test_changed_added_empty_and_removed(self):
        rng=random.Random(151)
        for _ in range(72):
            l,r=[{i:rng.randrange(4) for i in rng.sample(range(48),rng.randrange(49))}for _ in range(2)]
            d=run(*[[dict(id=i,v=v)for i,v in m.items()]for m in (l,r)],audit=True)
            mutual=l.keys() & r.keys()
            change={i for i in mutual if l[i]!=r[i]}
            self.assertEqual({row['key'][0]for row in d['changed']},change)
            self.assertEqual({row['id']for row in d['added']},r.keys()-l.keys())
            self.assertEqual({row['id']for row in d['removed']},l.keys()-r.keys())
            self.assertEqual(d['key_audit']['totals'],dict(changed=len(change),added=len(r.keys()-l.keys()),
                           removed=len(l.keys()-r.keys()),unchanged=len(mutual-change)))
if __name__=='__main__':unittest.main(verbosity=2)
