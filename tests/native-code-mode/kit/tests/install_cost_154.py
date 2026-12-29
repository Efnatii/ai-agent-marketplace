"""Pair the installer read/pin/read path on the same old copies. No CLI or writes to a profile."""
import sys,json,time,hashlib,importlib.util,os
from pathlib import Path
from unittest.mock import patch
from collections import Counter
sys.dont_write_bytecode=True
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def load(root,name,pin):
    assert digest(root/'inventory.json')==pin
    sys.modules.pop('prepare',None)
    spec=importlib.util.spec_from_file_location(name,root/'install.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.ROOT==root and Path(module.prepare.__file__).parent==root/module.REL
    return module
def measure(a,profile,entry):
    folder,source,manifest=entry
    reads=Counter()
    actual=a.digest
    def checked(path):
        if path.is_relative_to(folder):reads[path]+=1
        return actual(path)
    # Select one real, already verified historical copy. Do not simulate I/O.
    with patch.object(a,'registered_caches',return_value=iter([entry])),patch.object(a,'digest',checked):
        started=time.perf_counter_ns()
        with a.protect_other_releases(profile):pinned=time.perf_counter_ns()
        end=time.perf_counter_ns()
    assert len(reads)==sum(k.startswith(a.REL+'/')for k in manifest)
    return dict(ms=round((end-started)/1e6,3),before_ms=round((pinned-started)/1e6,3),files=len(reads),
                digests=sum(reads.values()),counts=sorted(set(reads.values())))
def main():
    if not __debug__ or os.name!='nt':raise RuntimeError('Windows with assertions required')
    old,profile,out=[Path(s).resolve()for s in sys.argv[1:]]
    base=Path(__file__).resolve().parents[1]
    assert not out.exists() and not out.is_relative_to(profile)
    assert profile.name=='profile-staging' and profile.parent.name=='native-1018-20261226' and not (profile/'auth.json').exists()
    modules=[load(f,'install_'+str(i),h)for i,(f,h)in enumerate([(old,'edd6f3e3ac1b4429eb6144cf6648078b7d464a31a9e967ef2f35f675b114bf8e'),(base,'ca23384226ecbb8d1ffbada3c76d08fdb78cf1d925d8c31534a99340a3e41ede')])]
    before=digest(profile/'config.toml')
    assert not (modules[1].owner(profile)/'install.lock').exists()
    labels={'1.0.'+str(i) for i in range(50,54)}
    entries=[{f.name:(f,s,m) for f,s,m in module.registered_caches(profile,only=labels)} for module in modules]
    assert entries[0]==entries[1] and set(entries[0])==labels
    rows=[]
    for i,v in enumerate(sorted(labels)):
        order=[i%2,1-i%2]; pair=[None,None]
        for which in order:pair[which]=measure(modules[which],profile,entries[which][v])
        assert pair[0]['files']==pair[1]['files'] and pair[0]['counts']==[3]and pair[1]['counts']==[2]
        rows.append(dict(copy=v,source=digest(entries[0][v][1]/'inventory.json'),order=order,before=pair[0],after=pair[1]))
        print(v,[p['ms'] for p in pair],pair[0]['files'],flush=True)
    assert before==digest(profile/'config.toml')
    with out.open('x',encoding='utf8')as f:json.dump(dict(installer=[digest(m.ROOT/'install.py')for m in modules],
        test=digest(Path(__file__)),scope='protect_other_releases, single copy',unchanged=True,rows=rows),f,indent=2)
if __name__=='__main__':main()
