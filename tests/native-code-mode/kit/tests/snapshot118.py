"""Validate all 740 former files without copying an old profile or shipping duplicate archives."""
from pathlib import Path, PurePosixPath
import hashlib, re, sys, subprocess, tempfile
ROOT=Path(__file__).resolve().parents[1]
INDEX='c3a7ca5bb1982bcd57e50a0ba65b276aac5dbdf5f353a11906a5ac218f8673a9'
OLD='native-0f09a30e681bd83c'
CURRENT='native-e2183f1191b2d713'
def require(test,message):
    if not test:raise ValueError(message)
def digest(data):return hashlib.sha256(data).hexdigest()
def key(sig):return 'evidence/prior-118-'+sig[:24]+'.txt'
def checked(p,root):
    require(p.is_relative_to(root)and p.resolve()==p and p.is_file() and not p.is_symlink(),str(p))
    return p.read_bytes()
def previous(root=ROOT):
    lines=checked(root/key(INDEX),root)
    require(digest(lines)==INDEX,'Изменена таблица прошлого выпуска')
    result={}
    seen=set()
    for line in lines.decode().splitlines():
        checksum,name=line.split('  ',1)
        p=PurePosixPath(name)
        require(re.fullmatch('[a-f0-9]{64}',checksum)and str(p)==name and not p.is_absolute()and
                '..'not in p.parts and not any(t in name for t in '\\:')and name.casefold()not in seen,name)
        seen.add(name.casefold())
        result[name]=checksum
    require(len(result)==739 and 'SHA256SUMS.txt'.casefold()not in seen,'Состав 1.0.18')
    result['SHA256SUMS.txt']=INDEX
    return result
def resolve(name,h,root):
    if name=='inventory.json':return root/'evidence/inventory-118.json'
    ref=root/key(h)
    return ref if ref.exists()else root/name.replace(OLD,CURRENT)
def check(root=ROOT,*,materialize=None):
    """Check each byte against the pinned old manifest, never trust file names from a log."""
    needed=set()
    for name,h in previous(root).items():
        src=resolve(name,h,root)
        data=checked(src,root)
        require(digest(data)==h,'Не удалось подтвердить 1.0.18 '+name)
        if src.name.startswith('prior-118-'):needed.add(src.name)
        if materialize:
            out=materialize/name
            require(out.resolve()==out and out.is_relative_to(materialize),name)
            out.parent.mkdir(parents=True,exist_ok=True)
            with out.open('xb')as stream:stream.write(data)
    require(needed=={f.name for f in (root/'evidence').glob('prior-118-*.txt')},'Несогласованные копии истории')
    return needed
def historical():
    # Only the verified scripts in the prior manifest. No inherited Python paths.
    with tempfile.TemporaryDirectory(prefix='native-118-') as name:
        root=Path(name).resolve()
        check(materialize=root)
        cmd=[sys.executable,'-I','-B','-X','utf8',str(root/'tests/check_release.py')]
        p=subprocess.run(cmd,cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                         timeout=190,shell=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if p.returncode:raise RuntimeError((p.stderr or p.stdout).decode('utf8','replace')[-1600:])
        print('Проверены исходные тесты полного комплекта 1.0.18.')
if __name__=='__main__':historical()
