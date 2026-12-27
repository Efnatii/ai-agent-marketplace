"""Validate all 1104 former files without copying an old profile or shipping duplicate archives."""
from pathlib import Path, PurePosixPath
import hashlib, re, sys, subprocess, tempfile
ROOT=Path(__file__).resolve().parents[1]
INDEX='9a21ce9457136a2a37e2e1db5d9f4e4f01f245f1db2cab925f2493d667046c92'
OLD='native-66892d099cb51888'
def engine(root):
    names=[p.name for p in (root/'plugins/native-code-mode/native-releases').iterdir()]
    require(len(names)==1 and re.fullmatch(r'native-[0-9a-f]{16}',names[0]),'Проверьте каталог Native')
    return names[0]
def require(test,message):
    if not test:raise ValueError(message)
def digest(data):return hashlib.sha256(data).hexdigest()
def key(sig):return 'evidence/prior-122-'+sig[:24]+'.txt'
def checked(p,root):
    require(p.is_relative_to(root)and p.resolve()==p and p.is_file() and not p.is_symlink(),str(p))
    return p.read_bytes()
def previous(root=ROOT):
    lines=checked(root/'evidence/manifest-122.txt',root)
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
    require(len(result)==1103 and 'SHA256SUMS.txt'.casefold()not in seen,'Состав 1.0.22')
    result['SHA256SUMS.txt']=INDEX
    return result
def resolve(name,h,root):
    if name=='SHA256SUMS.txt':return root/'evidence/manifest-122.txt'
    if name=='inventory.json':return root/'evidence/inventory-122.json'
    ref=root/key(h)
    return ref if ref.exists()else root/name.replace(OLD,engine(root))
def check(root=ROOT,*,materialize=None):
    """Check each byte against the pinned old manifest, never trust file names from a log."""
    needed={'manifest-122.txt'}
    for name,h in previous(root).items():
        src=resolve(name,h,root)
        data=checked(src,root)
        require(digest(data)==h,'Не удалось подтвердить 1.0.22 '+name)
        if src.name.startswith('prior-122-'):needed.add(src.name)
        if materialize:
            out=materialize/name
            require(out.resolve()==out and out.is_relative_to(materialize),name)
            out.parent.mkdir(parents=True,exist_ok=True)
            with out.open('xb')as stream:stream.write(data)
    require(needed-{'manifest-122.txt'}=={f.name for f in (root/'evidence').glob('prior-122-*.txt')},'Несогласованные копии истории')
    return needed
def historical():
    # Only the verified scripts in the prior manifest. No inherited Python paths.
    with tempfile.TemporaryDirectory(prefix='native-122-') as name:
        root=Path(name).resolve()
        check(materialize=root)
        cmd=[sys.executable,'-I','-B','-X','utf8',str(root/'tests/check_release.py'),'--history']
        p=subprocess.run(cmd,cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                         timeout=300,shell=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if p.returncode:raise RuntimeError((p.stderr or p.stdout).decode('utf8','replace')[-1600:])
        print('Проверены исходные тесты полного комплекта 1.0.22.')
if __name__=='__main__':historical()
