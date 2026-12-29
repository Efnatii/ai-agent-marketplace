"""Offline, no MATLAB or tool server needed. Exercise only the packaged entry-point selector."""
import ast,sys,re,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
def run():
    if not __debug__:raise RuntimeError('Нужен обычный Python без -O')
    root=Path(__file__).resolve().parents[1]
    p,=(root/'plugins/native-code-mode/native-releases').glob('native-*/native_lab/languages.py')
    tree=ast.parse(p.read_bytes())
    fun,=[f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name=='matlab_batch']
    ctx={}
    exec(compile(ast.Module(body=[fun],type_ignores=[]),str(p),'exec'),ctx)
    choose=ctx['matlab_batch']
    with tempfile.TemporaryDirectory(prefix='native_alias_')as tmp:
        tmp=Path(tmp).resolve()
        project=tmp/"мои O'Brien"
        project.mkdir()
        work=tmp/'work'
        work.mkdir()
        content="a=1;\r\ndisp('мощность');\r\n".encode('utf-8-sig')
        direct=project/'Load_2.m'
        direct.write_bytes(content)
        expected="run('"+str(direct).replace("'","''")+"')"
        for b in (None,content):
            env,rt={},{}
            assert choose(direct,b,work,env,rt)==expected and not rt and not list(work.iterdir())
            assert env==({} if b is None else {'NATIVE_SOURCE_PATH':str(direct)})
        shadow=direct.with_suffix('.p')
        shadow.write_bytes(b'should not execute')
        for name in [direct,project/'invalid\nparent'/'valid.m']:
            try:choose(name,content,work,{}, {})
            except ValueError:pass
            else:raise AssertionError('unsafe direct name accepted')
        assert len(list(work.iterdir()))==0 and direct.read_bytes()==content
        assert shadow.read_bytes()==b'should not execute'
        for name in ['нагрузка.m','2test.m','old run.m','end.m','can\'t.m','нагрузка.m']:
            env,rt={},{}
            f=project/name
            f.write_bytes(content)
            prior=set(work.iterdir())
            cmd=choose(f,content,work,env,rt)
            alias,=set(work.iterdir())-prior
            assert re.fullmatch('native_script_[0-9a-f]{24}',alias.stem) and alias.suffix=='.m'
            assert rt=={'sourceAlias':True}and env=={'NATIVE_SOURCE_PATH':str(f)}
            assert alias.read_bytes()==f.read_bytes()==content
            assert str(project).replace("'","''")in cmd and 'which('in cmd
            assert cmd.endswith(';'+alias.stem+';')and cmd.count(';'+alias.stem+';')==1
        assert len(list(work.glob('*.m')))==6 and not list(project.glob('native_script_*'))
        print('MATLAB. Verified 2 direct, 2 rejected, 6 aliased invocations and intact originals.')
if __name__=='__main__':run()
