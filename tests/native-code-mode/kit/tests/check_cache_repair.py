"""Reproduce an incomplete cache, preserve valid files, refuse ambiguity. No real Codex profile."""
from pathlib import Path
import os, sys, shutil, json, argparse
sys.dont_write_bytecode = True
if not __debug__ or os.name != 'nt':
    raise SystemExit('Проверка требует Windows и Python без -O')
parser = argparse.ArgumentParser()
parser.add_argument('destination', type=Path, help='Новый каталог для отдельного теста')
parser.add_argument('--package', type=Path, default=Path(__file__).resolve().parents[1])
args = parser.parse_args()
pkg = args.package.resolve(strict=True)
sys.path.insert(0, str(pkg))
import install as n
assert Path(n.__file__).resolve() == pkg/'install.py'
test = args.destination.resolve()
assert not test.is_relative_to(pkg) and not test.exists()
old = '1.0.11'
manifest = n.digest(pkg/'inventory.json')
assert manifest == 'ca09531572f1ae2efe3b77a968ffb832deed0a9d72a337b2f79d2ff814f3cabd'
m = n.load(pkg/'inventory.json')
n.validate(pkg, m)
test.mkdir()
cfg = test/'config.toml'
cfg.write_bytes(b'# independent profile\n')
tmp = n.owner(test)/'sources'/manifest[:20]
target = test/'plugins/cache'/n.MARKET/n.NAME/old
before = {}
for rel in sorted(m, key=lambda key: (key != n.REL+'/server.mjs',key)):
    dst = tmp/rel
    dst.parent.mkdir(exist_ok=True, parents=True)
    shutil.copyfile(pkg/rel,dst)
    if rel.startswith(n.REL+'/') and len(before)<29:
        local = rel.removeprefix(n.REL+'/')
        (target/local).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(dst, target/local)
        before[local] = m[rel]
shutil.copyfile(pkg/'inventory.json',tmp/'inventory.json')
meta = dict(manifest=manifest, before=before)
def state():
    return {p.relative_to(target).as_posix():n.digest(p)for p in target.rglob('*') if p.is_file()}
assert state()==meta['before']
v=dict(version=old,entryHash=meta['before']['server.mjs'],sourceHash=meta['manifest'],installed=str(target))
tx=n.owner(test)/'transactions/100'
rec=dict(stage='registered',status=v,source=str(tmp))
checks=[]
def refused(label,f):
    snapshot=state()
    try:f()
    except (ValueError,OSError,RuntimeError):
        assert state()==snapshot
        checks.append(label)
    else:raise AssertionError(label)
repair=lambda:n.repair_cache(test,old)
refused('missing receipt',repair)
n.write_event(tx,rec)
refused('wrong version',lambda:n.repair_cache(test,'1.0.7'))
refused('relative file',lambda:n.repair_cache(test,'../1.0.11'))
a=target/'server.mjs'
data=a.read_bytes()
a.write_bytes(b'// different\n')
refused('unrelated changes',repair)
a.write_bytes(data)
refused('non-overwrite',lambda:n.restore_missing(test,a,tmp/n.REL/'server.mjs',v['entryHash']))
bad=target/'unregistered.txt'
bad.write_bytes(b'untouched')
refused('unrelated file',repair)
bad.rename(test/'unregistered-preserved.txt')
n.write_event(tx,dict(rec,status={**v,'sourceHash':'0'*64}))
refused('other source',repair)
n.write_event(tx,rec)
original=tmp/n.REL/'server.mjs'
data=original.read_bytes()
original.write_bytes(b'// different source\n')
refused('damaged source',repair)
original.write_bytes(data)
assert state()==meta['before']
out=repair()
assert out['stage']=='verified' and len(out['added'])==56 and out['preserved']==29
after=state()
assert len(after)==85 and all(after[k]==d for k,d in meta['before'].items())
checks+=['56 restored','29 preserved']
assert n.repair_cache(test,old)['added']==[] and state()==after
checks.append('idempotent')
assert cfg.read_bytes()==b'# independent profile\n' and not (n.owner(test)/'current.json').exists()
checks.append('config unchanged')
n.validate_cache(target,m)
report=dict(ok=True,tests=checks,inventory=meta['manifest'],before=len(meta['before']),after=len(after),installer=n.digest(pkg/'install.py'),test=n.digest(Path(__file__)))
(test/'summary.json').write_bytes(n.encode(report))
print(len(checks),'cases passed, cache',out['preserved'],'+',len(out['added']))
