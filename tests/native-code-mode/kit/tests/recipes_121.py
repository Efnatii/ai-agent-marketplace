"""Versioning, dependency checking, partial failure and portability."""
import unittest,sys,tempfile,json,os,hashlib,contextlib
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
Q=Path(os.getenv('NATIVE_TEST_PLUGIN')or HERE.parent/'plugins/native-code-mode')
N,=(Q/'native-releases').iterdir()
sys.path.insert(0,str(N))
from native_lab import execute
from native_lab.recipes import key_of
def base(n='bill'):
    return dict(name=n,description='Посчитать сумму по ведомости',
        steps=[{'id':'query','op':'query','inputs':{'tables':{'t':{'$param':'items'}},'sql':'select sum(q*p) AS total from t'}},
               {'id':'total','op':'pick','inputs':{'value':{'$step':'query'},'path':[0,'total']}}],
        tests=[{'params':{'items':[{'q':2,'p':21}]},'expected':'42'}])
def child(h):
    return dict(name='quote',dependencies={'bill':h},steps=[{'id':'bill','op':'child','name':'bill','inputs':{'items':{'$param':'rows'}}}],
       tests=[{'params':{'rows':[{'q':1,'p':42}]},'expected':'42'}])
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.c='isolated'
    def do(self,op,**p):
        return execute(dict(op='recipe.'+op,root=self.tmp.name,chat=self.c,policy='p',session='worker'),p)
    def test_formula(self):
        a=self.do('save',**base())
        self.assertEqual(self.do('run',ref=a['object']['ref'],params={'items':[{'q':3,'p':18}]})['value'],'54')
        self.assertEqual(self.do('search',query='по ведомости')['count'],1)
        self.assertTrue(self.do('test',ref='bill')['ok'])
        b=base();b['tests'][0]['expected']='0'
        with self.assertRaises(ValueError):self.do('save',**b,if_version=1)
        self.assertEqual(self.do('plan',ref='bill')['ref']['version'],1)
        with self.assertRaises(ValueError):self.do('save',**base())
    def test_dependencies(self):
        a=self.do('save',**base());self.do('save',**child(a['hash']))
        self.assertEqual(self.do('impact',name='bill')['affected'],['quote'])
        b=base();b['steps'][0]['inputs']['sql']='select sum(q*p)+1 AS total from t';b['tests'][0]['expected']='43'
        self.do('save',**b,if_version=1)
        d=self.do('test',ref='bill',dependents=True)
        self.assertFalse(d['ok']);self.assertIn('error',d['tests'][1])
        self.assertTrue(self.do('test',ref='quote')['ok'])
        self.assertEqual(self.do('search',query='ведомости',history=True)['count'],2)
    def test_package(self):
        a=self.do('save',**base());self.do('save',**child(a['hash']))
        path=Path(self.tmp.name)/'macros.json';r=self.do('export',ref='quote',path=str(path))
        self.c='destination'
        self.assertEqual(self.do('search',query='')['count'],0)
        self.assertEqual(len(self.do('import',path=str(path),validate_only=True)['pending']),2)
        self.assertEqual(len(self.do('import',path=str(path),sha256=r['sha256'])['installed']),2)
        self.assertEqual(self.do('import',path=str(path))['installed'],[])
        self.assertTrue(self.do('test',ref='quote')['ok'])
        val=json.loads(path.read_bytes());val['root']='bill'
        with self.assertRaises(ValueError):self.do('import',package=val)
    def test_parameterize(self):
        a={'fields':[1,2,3],'s':{'f':'a'},'y':{'f':'b'}}
        b={'fields':[2,3,4],'s':{'f':'b'},'y':{'f':'c'}}
        d=self.do('parameters',before=a,after=b)
        self.assertEqual(len(d['locations']),5)
        self.do('save',name='fill',steps=[{'id':'fill','op':'template','inputs':d['template']}],tests=[{'params':d['before'],'expected':a}])
        self.assertEqual(self.do('run',ref='fill',params=d['after'])['value'],b)
    def test_resume_47(self):
        steps=[{'id':'n'+str(i),'op':'value','inputs':{'$step':'n'+str(i-1)}if i>1 else {'$param':'x'}}for i in range(1,51)]
        steps[46].update(op='require',inputs={'condition':{'$param':'ok'},'value':{'$step':'n46'}})
        a=self.do('save',name='long',steps=steps,tests=[{'params':{'x':42,'ok':True},'expected':42}])
        first=self.do('run',ref='long',run_id='e7',params={'x':42,'ok':False})
        self.assertEqual(first['failed'],'n47')
        nxt=self.do('resume',ref='long',run_id='e7',params={'x':42,'ok':True})
        self.assertEqual(nxt['value'],42);self.assertEqual(sum(t['reused']for t in nxt['trace']),46)
        final=self.do('resume',ref='long',run_id='e7',params={'x':41,'ok':True})
        self.assertFalse(any(t['reused']for t in final['trace']))
        self.assertEqual(final['value'],41)
    def test_guard(self):
        bad=base();bad['steps'][0]['op']='shell'
        with self.assertRaises(ValueError):self.do('save',**bad)
        bad=base();bad['steps'][0]['inputs']['sql']="SELECT * FROM read_csv('not-a-file.csv')"
        with self.assertRaises(Exception):self.do('save',**bad)
        with self.assertRaises(ValueError):self.do('save',**base(),libraries={'duckdb':'0.0.0'})
        self.assertEqual(self.do('search')['matches'],[])
    def test_bindings(self):
        a=self.do('save',name='bridge',steps=[{'id':'read','op':'binding','name':'catalog','inputs':{'$param':'tag'},'fixture':{'tag':'QF1'}}],tests=[{'params':{'tag':'QF1'},'expected':{'tag':'QF1'}}])
        self.assertEqual(a['bindings'],['catalog'])
        self.assertEqual(self.do('plan',ref='bridge')['steps'][0]['op'],'binding')
        with self.assertRaises(ValueError):self.do('run',ref='bridge',params={'tag':'QF1'})
    def test_checkpoint(self):
        def call(op,**kw):
            return execute(dict(op='checkpoint.'+op,root=self.tmp.name,chat=self.c,policy='p',session='x'),kw)
        s=call('put',id='doc#3',version='a',value=43)
        self.assertEqual(call('get',id='doc#3',version='a')['value'],43)
        self.assertFalse(call('get',id='doc#3',version='b')['hit'])
        with self.assertRaises(ValueError):call('put',id='doc#3',version='b',value=44,previous='bad')
        self.c='other'
        self.assertFalse(call('get',id='doc#3',version='a')['hit'])
if __name__=='__main__':unittest.main(verbosity=2)
