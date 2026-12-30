"""Verify the integrity and internal consistency of the shipped proof. No install or remote calls."""
from pathlib import Path,PurePosixPath
import json,re,sys,hashlib,collections
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
def sha(f):
    with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def get(name):return json.loads((root/'evidence'/(name+'.json')).read_bytes())
def run():
    if not __debug__:raise SystemExit('Запустите без -O')
    checks=(root/'SHA256SUMS.txt').read_text('utf8').splitlines()
    listed=set()
    for line in checks:
        digest,part=line.split('  ',1)
        name=PurePosixPath(part)
        assert not name.is_absolute() and '..' not in name.parts and '\\' not in part and ':' not in part and name.as_posix()==part
        assert part.casefold()not in listed and (root/part).resolve().is_relative_to(root)
        assert sha(root/part)==digest,part
        listed.add(part.casefold())
    inventory=sha(root/'inventory.json')
    content=json.loads((root/'inventory.json').read_bytes())
    assert all(sha(root/name)==val and name.casefold()in listed for name,val in content.items())
    print('Целостность поставки подтверждена. В описи',len(listed),'позиций. В плагине',sum(k.startswith('plugins/') for k in content),'файлов.')
    sys.path.insert(0,str(root/'tests'))
    from check_156 import verify
    verify(root)
    from snapshot155 import historical
    if '--history' in sys.argv:
        historical()
    print('Native 1.0.56. Проверены установка, отчёты, отступы в диагностике и сравнении версий, цепочки действий, команды и связь с прошлым выпуском. Для повторного прогона прежних выпусков добавьте --history.')
if __name__=='__main__':run()
