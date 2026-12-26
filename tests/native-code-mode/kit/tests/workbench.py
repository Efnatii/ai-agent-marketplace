"""Real local library tests for Native data. No model, credentials or user data."""
import unittest,sys,tempfile,json,os,hashlib,contextlib,concurrent.futures,base64
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
Q=Path(os.getenv('NATIVE_TEST_PLUGIN')or HERE.parent/'plugins/native-code-mode')
N,=(Q/'native-releases').iterdir()
sys.path.insert(0,str(N))
from native_lab import execute,vault,run
from native_lab.store import Vault,text,digest,clean
class Data(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.d=Path(self.tmp.name).resolve()
        self.ctx={'root':str(self.d/'store'),'session':'s','chat':'a','policy':'x','kernel':'k','call':'c'}
    def op(self,operation,**p):return execute(dict(self.ctx,op=operation),p)
    def test_01_scopes(self):
        a=self.op('object.put',name='v',value='A')
        self.ctx['session']='changed'
        self.assertEqual(self.op('object.read',ref=a['ref'])['value'],'A')
        self.ctx['chat']='b'
        with self.assertRaises(KeyError):self.op('object.read',ref=a['ref'])
        shared={'id':'share','scope':'task','key':'A'*30}
        record=self.op('object.put',name='d',value={'value':11},space=shared)
        self.ctx['chat']='c'
        self.assertEqual(self.op('object.read',ref=record['ref'],space=shared)['value']['value'],11)
        for bad in [dict(shared,key='B'*30),dict(shared,scope='user')]:
            with self.assertRaises(KeyError):self.op('object.read',ref=record['ref'],space=bad)
        self.ctx['policy']='read-only'
        with self.assertRaises(KeyError):self.op('object.read',ref=record['ref'],space=shared)
        for s in ['task','project','user']:
            with self.assertRaises(ValueError):self.op('object.list',space={'scope':s,'id':'share'})
    def test_02_version(self):
        first=self.op('object.put',name='A',value=123)
        self.op('object.put',name='A',value=456,if_version=1)
        second=self.op('object.fork',name='B',ref=first['ref'])
        self.assertEqual(second['ref']['version'],1)
        self.assertEqual(self.op('object.read',ref=second['ref'])['value'],123)
        rev=self.op('object.restore',name='A',ref=first['ref'],if_version=2)
        self.assertEqual(rev['ref']['version'],3)
        self.assertEqual(self.op('object.trace',ref=rev['ref'])['sources'][1]['ref']['hash'],first['ref']['hash'])
        with self.assertRaises(ValueError):self.op('object.put',name='A',value=123)
        with self.assertRaises(ValueError):self.op('object.put',name='../aaa',value=1)
        self.assertEqual(len(self.op('object.list',name='A',history=True)['objects']),3)
    def test_03_conflict(self):
        self.op('object.put',name='A',value=0)
        def change(n):
            try:return self.op('object.put',name='A',value=n,if_version=1)['ref']['version']
            except ValueError:return -1
        with concurrent.futures.ThreadPoolExecutor(4)as pool:results=list(pool.map(change,range(8)))
        self.assertEqual(results.count(2),1)
        self.assertEqual(results.count(-1),7)
    def test_04_paged_binary_and_integrity(self):
        data=bytes(range(256))*17001
        a=self.op('object.put',name='large',value=data)
        more=0;chunks=[]
        while more is not None:
            part=self.op('object.page',ref=a['ref'],start=more,count=125511)
            chunk=base64.b64decode(part['base64'],validate=True)
            self.assertEqual(part['chunk_sha256'],digest(chunk));chunks.append(chunk)
            more=part['next']
        self.assertEqual(b''.join(chunks),data)
        Path(a['path']).write_bytes(bytes(len(data)))
        with self.assertRaises(ValueError):self.op('object.info',ref=a['ref'])
    def test_05_snapshots(self):
        v={'times':(1,2.50,'Ё'),'raw':b'\xff','obj':object()}
        a=self.op('snapshot.save',name='py',values=v,libraries=['duckdb'],code_refs=[{'ref':'first','version':2}])
        b=self.op('snapshot.load',ref=a['object']['ref'])
        self.assertEqual(b['unrestored'],['obj'])
        self.assertEqual(b['values']['raw'],b'\xff');self.assertEqual(b['values']['times'],v['times'])
        self.assertEqual(b['environment_changes'],{})
    def test_06_tables(self):
        data=[{'id':i,'label':None if i==0 else 'Таблица '+str(i)}for i in range(66670)]
        data[65536]['delta']=9
        for fmt in ('arrow','parquet'):
            a=self.op('table.write',source=data,save=fmt,format=fmt)
            ref=a['object']['ref']
            self.assertTrue(Path(a['object']['path']).is_file())
            r=self.op('table.page',ref=ref,start=65535,limit=2)
            self.assertEqual(r['rows'][1]['delta'],9)
            r=self.op('table.page',ref=ref,start=len(data)-2,limit=2)
            self.assertIsNone(r['next']);self.assertEqual(r['rows'][-1],dict(data[-1],delta=None))
            r=self.op('query',sql='SELECT delta FROM t where id=?',tables={'t':{'ref':ref}},bind=[65536],plan=True)
            self.assertEqual(r['rows'],[{'delta':9}]);self.assertIn('plan',r)
    def test_07_input_formats(self):
        import openpyxl
        wb=openpyxl.Workbook();s=wb.active;s.title='КП';s.append(['id','qty']);s.append([1,8]);s.append([2,0])
        wb.save(self.d/'КП.xlsx');wb.close()
        (self.d/'bill.csv').write_text('id,price\n1,42\n2,123','utf8')
        (self.d/'check.json').write_text('[{"id":1,"qty":8},{"id":2,"qty":0}]','utf8')
        inputs={'prices':str(self.d/'bill.csv'),'foot':str(self.d/'check.json'),'bill':{'path':str(self.d/'КП.xlsx'),'sheet':'КП'}}
        x=self.op('query',sql='select sum(prices.price * bill.qty) as total from prices join bill using(id) join foot using(id) where bill.qty=foot.qty',tables=inputs)
        self.assertEqual(int(x['rows'][0]['total']),336);self.assertEqual(x['inputs'][-1]['sheet'],'КП')
        self.assertTrue(all(len(m['sha256'])==64 for m in x['inputs']))
    def test_source_caption_is_not_a_database_read(self):
        locked=self.d/'locked';locked.write_text('not a directory',encoding='utf8')
        self.ctx['root']=str(locked)
        meta={'version':3,'ref':'s-23','operation':'edit'}
        for kind in ('source','json'):
            self.assertEqual(self.op('view',kind=kind,data=meta)['data'],meta)
        with self.assertRaises((ValueError,OSError)):
            self.op('view',kind='source',data={'ref':'real-object'})
        self.assertEqual(locked.read_text('utf8'),'not a directory')
    def test_bound_parameter_alias(self):
        self.assertEqual(self.op('query',sql='SELECT ? AS qty',parameters=[42],plan=True)['rows'],[{'qty':42}])
        self.assertEqual(self.op('query',sql='SELECT $qty AS qty',bind={'qty':0})['rows'],[{'qty':0}])
        with self.assertRaises(ValueError):self.op('query',sql='SELECT 1',bind=[],parameters=[2])
        with self.assertRaises(ValueError):self.op('query',sql='SELECT 1',bind='1')
    def test_08_sql_permissions(self):
        for v in ['load httpfs','CREATE TABLE x(i integer)','SELECT 1; SELECT 2','COPY (SELECT 1) TO \'unused.csv\'','select * from read_csv_auto(\'hidden.txt\')']:
            with self.assertRaises(Exception):self.op('query',sql=v)
    def test_09_coverage(self):
        bad=self.op('table.check',source=[{'id':1,'qty':0,'unit':'м'},{'id':1,'qty':1,'unit':'шт'}],key='id',pages=[1,1,3],page_count=3,expected=3,units={'unit':'шт'},sums={'qty':4},required=['description'])
        self.assertEqual({v['kind']for v in bad['issues']},{'page','sum','unit','missing','duplicate','count'})
        ok=self.op('table.check',source=[{'id':1,'qty':0}],expected=1,required=['qty'],sums={'qty':0},key='id')
        self.assertTrue(ok['ok'])
        diff=self.op('table.diff',before=[{'n':2,'v':1},{'n':1,'v':0}],after=[{'n':1,'v':1},{'n':2,'v':1}],key='n')
        self.assertEqual(len(diff['changed']),1)
    def test_plain_and_incremental_match(self):
        rows=[{'id':k,'qty':i,'price':'0.125'}for i,k in enumerate(['0',0,*range(1,520)])]
        p=dict(key='id',formulas={'base':'qty*price','total':'base*1.2','full':'round(total, 2)'})
        ref=self.op('calc.total',source=rows,**p)
        self.assertFalse(ref['persisted']);self.assertFalse((self.d/'store').exists())
        point=self.op('calc.update',name='test',source=rows,**p)
        self.assertEqual(ref['totals'],point['totals'])
        with self.assertRaises(ValueError):
            self.op('calc.update',name='test',if_version=1,changes=[{'id':i,'qty':12}for i in range(514)]+[{'id':0,'qty':-1}],**p)
        with self.assertRaises(ValueError):self.op('calc.total',source=[rows[1]]*2,**p)
        with self.assertRaises(ValueError):self.op('calc.update',name='test',if_version=1,changes=[{'id':0,'qty':True}],**p)
        check=self.op('calc.update',name='test',if_version=1,changes=[],**p)
        self.assertEqual(ref['totals'],check['totals'])
        partial=self.op('calc.update',name='test',if_version=1,changes=[{'id':'0','qty':4}],remove=[0],**p)
        self.assertEqual(partial['totals'],self.op('calc.total',source=[dict(rows[0],qty=4)]+rows[2:],**p)['totals'])
        self.assertEqual(partial['count'],len(rows)-1)
    def test_10_incremental(self):
        rows=[{'n':i,'price':2,'qty':1}for i in range(100)]
        p=dict(name='batch',key='n',formulas={'total':'base * 1.2','base':'qty * price','fixed':'price*2'})
        a=self.op('calc.update',source=rows,**p)
        self.assertEqual(a['calculated_rows'],100)
        b=self.op('calc.update',if_version=1,changes=[{'n':0,'qty':2},{'n':1,'qty':0},{'n':2,'qty':2}],**p)
        self.assertEqual(b['calculated_rows'],3);self.assertEqual(b['calculated_cells'],6)
        self.assertEqual(b['totals']['base'],'202');self.assertEqual(float(b['totals']['total']),242.4)
        with self.assertRaises(Exception):
            self.op('calc.update',if_version=2,changes=[{'n':0,'qty':6},{'n':1,'qty':None}],**p)
        c=self.op('calc.update',if_version=2,changes=[],**p)
        self.assertEqual(c['totals'],b['totals']);self.assertEqual(c['version'],2)
        for expr in ['x.__class__','x[1]','exec(x)','base+1']:
            with self.assertRaises(ValueError):self.op('calc.update',source=rows,**{**p,'formulas':{'base':expr}})
    def test_11_envelope(self):
        from native_lab import bounded
        data={'text':'ё\x00\n'*8000,'issues':[{'reason':'пример'}],'ok':False}
        with Vault(self.ctx)as db:
            p=bounded(data,{'budget':768},{**self.ctx,'op':'test'},db)
            self.assertLessEqual(len(p.encode()),768);obj=json.loads(p)
            self.assertEqual(obj['issues'],data['issues']);self.assertEqual(db.value(obj['original']),data)
    def test_12_private_scope(self):
        project={'id':'sample','scope':'project','project':str(self.d),'key':'Q'*28}
        a=self.op('object.put',space=project,name='version',value=0)
        self.assertNotIn(project['key'],text(a))
        sub=self.d/'sub';sub.mkdir()
        with self.assertRaises(KeyError):self.op('object.info',space={**project,'project':str(sub)},ref=a['ref'])
        r=self.op('object.put',space={'scope':'call'},name='once',value='xyz')
        self.assertFalse(Path(r['path']).exists())
        s=self.op('object.put',space={'scope':'session'},name='note',value='x')
        self.assertEqual(self.op('object.read',space={'scope':'session'},ref=s['ref'])['value'],'x')
if __name__=='__main__':unittest.main(verbosity=2)
