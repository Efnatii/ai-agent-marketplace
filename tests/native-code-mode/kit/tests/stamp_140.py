"""Regression for detached releases. Stamp a separate copy, never the installed plugin."""
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile,copytree
from hashlib import sha256
import json,subprocess,sys,os
def catalog(folder):
    return {q.relative_to(folder).as_posix():sha256(q.read_bytes()).hexdigest() for q in sorted(folder.rglob('*')) if q.is_file()}
def exercise(source):
    if not __debug__:raise RuntimeError("Run without -O")
    root=Path(source).resolve()
    part=Path('plugins/native-code-mode')
    before=catalog(root/part)
    assert before and not any('__pycache__' in key for key in before)
    dummy='5.7.19-rc.8'
    probe=json.loads((root/part/'plugin.json').read_bytes())['version']
    assert isinstance(probe,str) and probe not in ('1.0.29',dummy)
    with TemporaryDirectory(prefix='native-version-')as folder:
        kit=Path(folder).resolve()/'Native-Code-Mode'
        tools=kit/'tools'
        tools.mkdir(parents=True)
        plugin=kit/part
        copytree(root/part,plugin)
        for name in ['version.py','seal.py']:copyfile(root/'tools'/name,tools/name)
        def run(version,expected=True):
            p=subprocess.run([sys.executable,'-I','-B',tools/'version.py',version],cwd=kit,capture_output=True,timeout=28,
                             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if expected!=(p.returncode==0):raise AssertionError((version,p.returncode,p.stderr[-182:]))
        def check(v):
            engine,=(plugin/'native-releases').iterdir()
            assert engine.name=='native-'+sha256(json.dumps(catalog(engine),sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]
            assert all(json.loads((plugin/f).read_bytes())['version']==v for f in ('plugin.json','.codex-plugin/plugin.json'))
            assert all(engine.name in (plugin/f).read_text('utf8')for f in ('server.mjs','agent.mjs','prepare.py'))
            assert ("VERSION='"+v+"'")in(engine/'native_lab/__init__.py').read_text('utf8')
            dispatcher=(engine/'native-workbench.mjs').read_text('utf8')
            assert ("const VERSION='"+v+"';") in dispatcher
            assert dispatcher.count('version:VERSION') == 6
            assert 'active:{version:VERSION,engine:release}' in dispatcher
            assert 'const body={version:VERSION,release,connection,' in dispatcher
            assert "{version:VERSION,input:'Для проекта задайте project" in dispatcher
            assert "'Библиотека Code Mode '+VERSION"in dispatcher
            assert (plugin/'skills/native-execution/references/workbench.md').read_text('utf8').count(v)==2
            assert (plugin/'README.md').read_text('utf8').count('**Native '+v+' ')==1
            return engine
        original=check(probe)
        run(dummy)
        second=check(dummy)
        assert second!=original
        renamed=catalog(plugin)
        run(dummy)
        assert catalog(plugin)==renamed
        run(probe)
        assert check(probe)==original and catalog(plugin)==before
        for arg in ['../x','2.3.4-preview','']:
            run(arg,False)
            assert catalog(plugin)==before
        # A mismatched copy of the Python version must prevent the whole update before any file changes.
        metadata=original/'native_lab/__init__.py'
        metadata.write_bytes(metadata.read_bytes().replace(("VERSION='"+probe+"'").encode('ascii'),b"VERSION='1.0.29'"))
        stale=catalog(plugin)
        assert before!=stale
        run(dummy,False)
        assert catalog(plugin)==stale
    assert catalog(root/part)==before
    return dict(files=len(before),upgrade=True,idempotent=True,reverse=True,invalid=3,inconsistentRejected=True,originalUntouched=True)
if __name__=='__main__':
    print(json.dumps(exercise(Path(__file__).resolve().parents[1])))
