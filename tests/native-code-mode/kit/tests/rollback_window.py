"""Exercise a busy and selective rollback in a dedicated, already verified serial test profile."""
from pathlib import Path
import sys,json,hashlib,tomllib,time,subprocess
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from upgrade_chain import verify_files,sha,load
kit,trial,bun,node=map(lambda s:Path(s).resolve(),sys.argv[1:])
assert __debug__ and trial.name.startswith('installer-triple-') and load(trial/'history.json')['ok']
p=trial/'codex'
assert not (p/'auth.json').exists() and p.resolve()==p
marker=p/'code-mode/native-plugin/current.json'
before=load(marker)
assert before['sourceHash']==sha(kit/'inventory.json') and before['version']=='1.0.11'
cfg=p/'config.toml'
assets=p/'plugins/cache/native-local/native-code-mode'
old=assets/'1.0.9'
cur=assets/'1.0.11'
assert cur==Path(before['installed'])
old_cfg=cfg.read_bytes()
old_mark=marker.read_bytes()
stamp=str(time.time_ns())
log=trial/('recovery-'+stamp)
log.mkdir()
(log/'original.toml').write_bytes(old_cfg)
info=dict(installer=sha(kit/'install.py'),old=sha(cfg),cases=[],complete=False)
def save(key):
    info['cases'].append(key)
    (log/'check.json').write_bytes((json.dumps(info,indent=2)+'\n').encode())
def run(op,logname,ok=True):
    extra=['--bun',str(bun),'--node',str(node)] if op=='install' else []
    cmd=[sys.executable,'-I','-B','-X','utf8',str(kit/'install.py'),op,'--profile',str(p),*extra]
    r=subprocess.run(cmd,cwd=trial,stdin=subprocess.DEVNULL,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=150)
    (log/(logname+'.log')).write_bytes(r.stdout+r.stderr)
    if (r.returncode==0)!=ok:
        raise AssertionError(f'{logname} {r.returncode} '+r.stderr.decode('utf8','replace')[-340:])
    return json.loads(r.stdout)if ok else r.stderr.decode('utf8','replace')
def catalog(version):
    m=load(marker)
    assert m['version']==version and m['active']
    count=verify_files(assets/version,load(p/'code-mode/native-plugin/sources'/m['sourceHash'][:20]/'inventory.json'))
    assert count=={'1.0.11':85,'1.0.10':83}[version]
    assert len([x for x in old.rglob('*')if x.is_file()])==77
def test():
    with (cur/'server.mjs').open('rb'),(old/'server.mjs').open('rb'):
        reason=run('rollback','locked',False)
        assert ('WinError' in reason or 'актив' in reason or 'занят'in reason or 'Отказано в доступе'in reason),reason[-220:]
    assert cfg.read_bytes()==old_cfg and old_mark==marker.read_bytes()
    catalog('1.0.11')
    save('busy target leaves all three caches, marker and profile unchanged')
    added=b'check_for_update_on_startup = false\n'
    assert 'check_for_update_on_startup' not in tomllib.loads(old_cfg.decode('utf-8-sig'))
    modified=added+old_cfg
    cfg.write_bytes(modified)
    assert cfg.read_bytes()==modified
    with (old/'server.mjs').open('rb'):
        r=run('rollback','selective')
        assert r['restored'] and r['selective']
        catalog('1.0.10')
        assert tomllib.loads(cfg.read_text('utf-8-sig'))['check_for_update_on_startup'] is False
        save('older client survives and an unrelated later setting is preserved')
        r=run('install','new')
        assert r['version']=='1.0.11'
        catalog('1.0.11')
        assert tomllib.loads(cfg.read_text('utf-8-sig'))['check_for_update_on_startup'] is False
        save('upgrade preserves the same unrelated setting')
        assert run('verify','verify')['version']=='1.0.11'
        save('active installation verified by actual CLI')
    info['complete']=True
    info['final']=sha(cfg)
    save('complete')
    print(log.name,'verified',len(info['cases'])-1)
test()
