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
    current=folder/'plugin.json'
    check(current)
    old=json.loads(current.read_bytes())['version']
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-rc\.\d+)?',old):raise ValueError('Invalid source version')
    # Keep the release fixed for the lifetime of the connected server, even
    # if the next version is installed while an older session is still in use.
    edits={}
    for f,markers in (
        (src/'native-workbench.mjs',("const VERSION='{v}';",)),
        (src/'native_lab/__init__.py',("VERSION='{v}'",)),
        (folder/'README.md',("**Native {v} ",)),
        (folder/'skills/native-execution/references/workbench.md',("представления Native {v}\n",'m.version !== "{v}"')),
    ):
        check(f)
        before=f.read_bytes()
        after=before
        for pattern in markers:
            needle=pattern.format(v=old).encode()
            if after.count(needle)!=1:raise ValueError('Missing or stale version in '+f.name)
            after=after.replace(needle,pattern.format(v=version).encode())
        if f.name=='workbench.md':
            digest=src/'flow.sha256'
            check(digest)
            key=digest.read_bytes().strip()
            if not re.fullmatch(rb'[a-f0-9]{64}',key):raise ValueError('Invalid flow.sha256')
            # The installer example refuses a mismatching factory. Pin it in the
            # same reversible transaction as the version, even for a same-version rebuild.
            after,n=re.subn(rb'const expectedHash = "[a-f0-9]{64}"',b'const expectedHash = "'+key+b'"',after)
            if n!=1:raise ValueError('Missing or duplicate Code Mode hash')
        edits[f]=before,after
    values={}
    for f in src.rglob('*'):
        check(f)
        if f.is_file():
            data=edits[f][1] if f in edits else f.read_bytes()
            values[f.relative_to(src).as_posix()]=hashlib.sha256(data).hexdigest()
    new='native-'+hashlib.sha256(json.dumps(values,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]
    dest=src.with_name(new)
    check(dest)
    if dest!=src and dest.exists():raise ValueError('Уже есть версия '+new)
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
    written=[]
    try:
        for f,(before,after) in edits.items():
            if after!=before:
                written.append((f,before))
                f.write_bytes(after)
        if src!=dest:src.rename(dest)
    except BaseException:
        for f,before in reversed(written):f.write_bytes(before)
        raise
    print(version,new)
if __name__=='__main__':stamp(sys.argv[1])
