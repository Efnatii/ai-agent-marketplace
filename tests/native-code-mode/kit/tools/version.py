"""Version staging sources. Refuse an installed or externally linked tree."""
from pathlib import Path
import sys, re,hashlib, json, os
base=Path(__file__).resolve().parents[1]
folder=base/'plugins/native-code-mode'
def check(f):
    if not f.is_relative_to(folder) or f.resolve()!=f or f.is_symlink() or getattr(f,'is_junction',lambda:False)():raise ValueError(f)
def stamp(version):
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-rc\.\d+)?',version):raise ValueError(version)
    if base.name!='Native-Code-Mode' or not (base/'tools/seal.py').exists():raise RuntimeError('Нужна рабочая копия исходников сборки')
    (src,)=list((folder/'native-releases').iterdir())
    check(src)
    if not re.fullmatch('native-[a-f0-9]{16}(-p[0-9]+)?',src.name):raise ValueError('Неизвестный каталог')
    values={}
    for f in src.rglob('*'):
        check(f)
        if f.is_file():values[f.relative_to(src).as_posix()]=hashlib.sha256(f.read_bytes()).hexdigest()
    new='native-'+hashlib.sha256(json.dumps(values,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]
    dest=src.with_name(new)
    check(dest)
    if dest!=src and dest.exists():raise ValueError('Уже есть версия '+new)
    old=json.loads((folder/'plugin.json').read_bytes())['version']
    edits={}
    for file in ('server.mjs','agent.mjs','prepare.py','plugin.json','.codex-plugin/plugin.json'):
        f=folder/file
        check(f)
        before=f.read_bytes()
        if f.suffix=='.json':
            # The public schema has its own version. Change only the plugin's
            # top-level property, even when both were originally 1.0.0.
            value=json.loads(before)
            if value.get('version')!=old:raise ValueError(file)
            rx=rb'("version"\s*:\s*)'+re.escape(json.dumps(old).encode())
            after,n=re.subn(rx,lambda m:m[1]+json.dumps(version).encode(),before)
            if n!=1 or json.loads(after)!=dict(value,version=version):raise ValueError(file)
        else:
            if before.count(src.name.encode())!=1:raise ValueError(file)
            after=before.replace(src.name.encode(),new.encode())
        edits[f]=before,after
    if src.name!=new:src.rename(dest)
    try:
        for f,(_,after) in edits.items():f.write_bytes(after)
    except BaseException:
        for f,(before,_)in edits.items():f.write_bytes(before)
        if src!=dest:dest.rename(src)
        raise
    print(version,new)
if __name__=='__main__':stamp(sys.argv[1])
