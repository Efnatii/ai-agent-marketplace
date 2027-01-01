"""Stock stdio client without Codex-specific request metadata. Disposable read-only workspace."""
import sys
sys.dont_write_bytecode=True
import json, os, subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
from live61 import Host,accepted,raw_text,receipt,ROOT,env_for

def verify(bun):
    if not __debug__:
        raise RuntimeError('Запускайте без -O')
    assert Path(bun).resolve(strict=True).name.lower()=='bun.exe'
    with TemporaryDirectory(prefix='external61-') as tmp:
        parent=Path(tmp).resolve()
        home=parent/'private'
        work=parent/'project'
        work.mkdir()
        (work/'base.txt').write_text('42','utf-8')
        t=subprocess.run([sys.executable,'-I','-B',str(ROOT/'install.py'),'agent','--bun',bun,
                          '--profile',str(home),'--workspace',str(work)],
                         capture_output=True,env=env_for(home),shell=False,
                         creationflags=subprocess.CREATE_NO_WINDOW,timeout=150)
        if t.returncode:
            raise RuntimeError((t.stderr or t.stdout)[-520:].decode('utf-8','replace'))
        target=json.loads((home/'native-mcp.json').read_bytes())['mcpServers']['native_js']
        path=Path(target['args'][0]).resolve(strict=True)
        assert path.is_relative_to(home) and path.name=='agent.mjs' and Path(target['cwd']).samefile(work)
        assert Path(target['command']).samefile(json.loads((home/'packages/native/runtimes.json').read_bytes())['node'])
        assert not (home/'auth.json').exists()
        (home/'.release61-lab').write_text('synthetic-61','utf8')
        with Host(home,path.parent,external=True,work=work) as c:
            a=c.chat()
            x=c.call(a,op='profile')
            s=accepted(x)
            assert s['version']=='1.0.61' and 'pid' not in s['connection']['transport']
            sample=c.done(a,language='python',code='from pathlib import Path\nprint(int(Path("base.txt").read_text()) + 1)')
            accepted(sample)
            assert raw_text(sample).strip()=='43'
            spoof=c.send('tools/call',{'name':'js','arguments':{'op':'profile'},'_meta':{'threadId':'other'}})
            try:
                c.wait(spoof)
            except RuntimeError as denied:
                assert '-32603' in str(denied) and 'Внешний клиент не задаёт профиль' in str(denied)
            else:
                raise AssertionError('Чужой идентификатор не отклонён')
            assert 'pid' not in c.profile(a)
        assert (work/'base.txt').read_bytes()==b'42'
        receipt('external-61',dict(version=s['version'],stdio=True,read_result=43,foreign_metadata_refused=True,
                                   project_intact=True,external_model=False))
if __name__=='__main__': verify(sys.argv[1])
