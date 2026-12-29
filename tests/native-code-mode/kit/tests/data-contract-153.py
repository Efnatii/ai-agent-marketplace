"""Per-case, isolated observations of real dispatches; no notebooks, profiles or user inputs."""
import os,sys,json,unittest,hashlib,time,importlib,collections,re
from pathlib import Path
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
here=root/'tests'
plugin=root/'plugins/native-code-mode'
os.environ['NATIVE_TEST_PLUGIN']=str(plugin)
engine,=(plugin/'native-releases').iterdir()
sys.path[:0]=[str(here),str(engine)]
import native_lab
from native_lab import execute
files=['workbench','documents_121','recipes_121','table_audit_151']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
units={f.name:sha(f)for f in (engine/'native_lab').glob('*.py')}
assert __debug__ and Path(native_lab.__file__).resolve().parent==engine.resolve()/'native_lab'
events=[]
def observe(ctx,p,*a,**kw):
    event=[ctx['op'],False]
    events.append(event)
    result=execute(ctx,p,*a,**kw)
    event[1]=True
    return result
suite=unittest.TestSuite()
for file in files:
    mod=importlib.import_module(file)
    assert Path(mod.__file__).resolve()==here/(file+'.py')
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(mod))
for file in files:
    m=sys.modules[file]
    if getattr(m,'execute',None)is execute:m.execute=observe
native_lab.execute=observe
out=[]
class Record(unittest.TestResult):
    def startTest(self,test):
        self.start=time.perf_counter_ns()
        events.clear()
        super().startTest(test)
    def stopTest(self,test):
        failures=[why for t,why in self.errors+self.failures if t==test]
        skipped=[why for t,why in self.skipped if t==test]
        outcome='blocked' if skipped else 'fail' if failures else 'pass'
        out.append(dict(id=test.id(),status=outcome,ms=round((time.perf_counter_ns()-self.start)/1e6,2),
           ran=dict(collections.Counter(k for k,ok in events if ok)),
           raised=dict(collections.Counter(k for k,ok in events if not ok))))
        super().stopTest(test)
r=Record()
suite.run(r)
d=dict(component=units,tests={x:sha(here/(x+'.py')) for x in files},results=out)
if len(sys.argv)>1:
    with Path(sys.argv[1]).open('x',encoding='utf8')as f:json.dump(d,f,ensure_ascii=False,indent=2)
print(json.dumps(dict(cases=len(out),ok=sum(x['status']=='pass'for x in out),ops=sorted(set().union(*(x['ran'] for x in out))),
    failed=[x['id']for x in out if x['status']!='pass']),ensure_ascii=False))
for t,msg in r.errors+r.failures:print(t.id(),msg[-280:],file=sys.stderr)
assert len(out)==r.testsRun and r.wasSuccessful()and not r.skipped and len(out)>=30
