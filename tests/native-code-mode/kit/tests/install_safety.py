"""Installation invariants. None of the rejection tests launches a model or installs tools."""
from pathlib import Path
import sys, hashlib, json, os, argparse
from unittest.mock import patch
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import install

def run(tag):
    assert __debug__ and tag.isalnum()
    base=root/'work'/('installer-'+tag)
    base.mkdir(exist_ok=False,parents=True)
    evidence=root/'evidence'/('installer-'+tag+'.json')
    assert not evidence.exists()
    checks=[]
    def expect(name,call,exception=(ValueError,RuntimeError)):
        try:call()
        except exception as exc:checks.append([name,type(exc).__name__])
        else:raise AssertionError(name)
    src=base/'unpacked'
    rel=install.REL
    src.mkdir()
    contents={'.agents/plugins/marketplace.json':b'{}',rel+'/server.mjs':b'// entry\n',rel+'/agent.mjs':b'// stdio\n',rel+'/plugin.json':b'{"version":"1.0.0"}',rel+'/last.txt':b'last file'}
    for n,v in contents.items():
        dest=src/n
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(v)
    manifest={n:install.hash_bytes(v) for n,v in contents.items()}
    (src/'inventory.json').write_bytes(install.encode(manifest))
    with patch.object(install,'ROOT',src), patch.object(install.prepare,'prepare',side_effect=AssertionError('unexpected runtime preparation')):
        install.validate(src,manifest)
        checks.append(['pristine','ok'])
        for bad in ['../bad',rel+'/../bad',rel+'/name:alt',rel+'/hidden./q',rel+'/a\\b',rel+'/SERVER.MJS','C:/not-in-index','/plugins/other/server.mjs']:
            expect('invalid name '+bad,lambda:install.validate(src,{**manifest,bad:'0'*64}))
        outside=base/'untouched'
        (src/rel/'server.mjs').write_bytes(b'changed')
        expect('bad release preflight',lambda:install.install(None,outside))
        assert not outside.exists()
        (src/rel/'server.mjs').write_bytes(contents[rel+'/server.mjs'])
        target=install.owner(outside)/'sources'/install.digest(src/'inventory.json')[:20]
        modified=target/rel/'last.txt'
        modified.parent.mkdir(exist_ok=True,parents=True)
        modified.write_bytes(b'customized')
        expect('interrupted copy preserved',lambda:install.stage(outside))
        assert modified.read_bytes()==b'customized' and not (target/'.agents').exists()
        modified.write_bytes(contents[rel+'/last.txt'])
        assert install.stage(outside)==target and install.stage(outside)==target
        checks.append(['resumable identical copy','ok'])
        (src/rel/'extra.js').write_bytes(b'// unrelated')
        expect('untracked file',lambda:install.validate(src,manifest))
    existing=base/'protected.toml'
    existing.write_bytes(b'latest')
    expect('concurrent config preserved',lambda:install.atomic(existing,b'desired',b'old'))
    assert existing.read_bytes()==b'latest'
    for k,item in [('unknown command',{'command':'custom.exe'}),('disabled',{'command':'node','enabled':False})]:
        expect(k,lambda:install.assert_known(dict(mcp_servers=dict(native_js=item)),outside))
    home=base/'external'
    home.mkdir()
    (home/'native-agent-profile.json').write_text('{"policy":"workspace-read-v1"}','utf8')
    expect('external profile not repurposed',lambda:install.install(None,home))
    expect('workspace cannot contain profile',lambda:install.agent(argparse.Namespace(workspace=base),home))
    expect('workspace cannot equal profile',lambda:install.agent(argparse.Namespace(workspace=home),home))
    expect('unregistered environment',lambda:install.verify_requested(base/'unknown'))
    with patch.dict(os.environ,{'CODEX_HOME':''}),patch.object(sys,'argv',['install.py','doctor']),patch.object(install,'doctor',return_value={}) as doctor:
        install.main()
        assert doctor.call_args.args[1]==(Path.home()/'.codex').resolve()
        checks.append(['empty CODEX_HOME resolves to user profile','ok'])
    real=root/'work/Чистая установка/Профиль'
    if (install.owner(real)/'current.json').exists():
        init=install.load(install.owner(real)/'current.json')
        if init.get('sourceHash')!=install.digest(root/'inventory.json'):
            expect('different installed version rejected',lambda:install.verify_requested(real))
    evidence.write_text(json.dumps(dict(ok=True,checks=checks,index=install.digest(root/'inventory.json'),installer=install.digest(root/'install.py'),test=install.digest(Path(__file__))),indent=2,ensure_ascii=False),'utf8')
    print(len(checks),'проверок установки и сохранности данных')
if __name__=='__main__':run(sys.argv[1])
