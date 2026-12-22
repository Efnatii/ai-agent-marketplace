"""Check path refresh on a disposable installation, including rollback and custom paths."""
import sys,json,os,time,hashlib
from pathlib import Path
from unittest.mock import patch
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'plugins/native-code-mode'))
import prepare
def run(profile,label):
    assert __debug__ and label.isalnum()
    assert profile.resolve()==root/'work/Чистая установка/Профиль' and not (profile/'auth.json').exists()
    path=profile/'packages/native/runtimes.json'
    saved=path.read_bytes()
    cfg=json.loads(saved)
    sha=lambda data:hashlib.sha256(data).hexdigest()
    base=Path(os.environ['ProgramFiles'])/'WindowsApps'/'OpenAI.CodexPrimaryRuntime.v0-0-0-0_0.0.0.0_x64__3k8sg7r9htsxt'
    assert not base.exists()
    sub=Path('dependencies/native/powershell')
    stale=dict(cfg,psInstaller=str(base/sub/'pwsh.exe'),psResourceGet=str(base/sub/'Modules/Microsoft.PowerShell.PSResourceGet/Microsoft.PowerShell.PSResourceGet.psd1'))
    pending=json.dumps(stale,indent=2).encode()
    receipt=dict(before=sha(saved),original=sha(pending),checks=[],test=sha(Path(__file__).read_bytes()))
    checks=receipt['checks']
    assert prepare.registered_powershell(cfg) is None
    checks.append('valid pair unchanged')
    for k,v in [('psInstaller',str(profile/'custom/pwsh.exe')),('psResourceGet',str(profile/'custom/PSResourceGet.psd1')),
                ('schemaVersion',7),('psInstaller',str(base.parent/'different-publisher'/sub/'pwsh.exe'))]:
        assert prepare.registered_powershell(dict(stale,**{k:v})) is None
    checks.append('custom paths, schema, publisher unchanged')
    actual=prepare.registered_powershell(stale)
    assert actual and all(actual[k]==v for k,v in cfg.items() if k not in ('psInstaller','psResourceGet'))
    assert Path(actual['psInstaller']).is_file() and Path(actual['psResourceGet']).is_file()
    expected=sha((json.dumps(actual,indent=2,ensure_ascii=False)+'\n').encode('utf-8'))
    checks.append('registered runtime and Save-PSResource')
    def place(value):
        tmp=path.with_suffix('.'+str(time.time_ns())+'.fixture')
        with tmp.open('xb') as f:f.write(value)
        os.replace(tmp,path)
    try:
        assert path.read_bytes()==saved
        place(pending)
        _,result=prepare.existing_environment(path.parent)
        assert result=='pending' and path.read_bytes()==pending
        checks.append('read-only diagnosis')
        original=prepare.verify
        def fail_after(folder,manifest=None):
            if manifest is None: raise RuntimeError('test post-write failure')
            return original(folder,manifest)
        with patch.object(prepare,'verify',side_effect=fail_after):
            try: prepare.existing_environment(path.parent,repair=True)
            except RuntimeError as ex:assert 'test post-write failure' in str(ex)
            else:raise AssertionError('Rollback was not tested')
        assert path.read_bytes()==pending
        checks.append('restore after failure')
        _,where=prepare.existing_environment(path.parent,repair=True)
        assert Path(where).read_bytes()==pending and sha(path.read_bytes())==expected
        checks.append('backup and atomic change')
        assert prepare.existing_environment(path.parent,repair=True)[1] is None
        checks.append('idempotent')
    finally:
        body=path.read_bytes()
        if body!=saved:
            assert body==pending or sha(body)==expected
            place(saved)
    assert path.read_bytes()==saved
    receipt.update(restored=sha(path.read_bytes()),ok=True)
    with (root/'evidence'/('runtime-'+label+'.json')).open('x',encoding='utf8') as stream:json.dump(receipt,stream,indent=2)
    print(len(checks),'checks. Original environment restored.')
if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2])
