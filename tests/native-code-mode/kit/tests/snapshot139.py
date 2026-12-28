"""Validate all 2032 former files without copying an old profile or shipping duplicate archives."""
from pathlib import Path, PurePosixPath
import hashlib, re, sys, subprocess, tempfile
ROOT=Path(__file__).resolve().parents[1]
INDEX='810de7cf734edc81c0d51985261c155edc81e1031beff5d0d2422180d58f3bfb'
OLD='native-9b86c1502bcd989c'
def engine(root):
    names=[p.name for p in (root/'plugins/native-code-mode/native-releases').iterdir()]
    require(len(names)==1 and re.fullmatch(r'native-[0-9a-f]{16}',names[0]),'Проверьте каталог Native')
    return names[0]
def require(test,message):
    if not test:raise ValueError(message)
def digest(data):return hashlib.sha256(data).hexdigest()
def key(sig):return 'evidence/prior-139-'+sig[:24]+'.txt'
def checked(p,root):
    require(p.is_relative_to(root)and p.resolve()==p and p.is_file() and not p.is_symlink(),str(p))
    return p.read_bytes()
def previous(root=ROOT):
    lines=checked(root/'evidence/manifest-139.txt',root)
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
    require(len(result)==2031 and 'SHA256SUMS.txt'.casefold()not in seen,'Состав 1.0.39')
    result['SHA256SUMS.txt']=INDEX
    return result
def resolve(name,h,root):
    if name=='SHA256SUMS.txt':return root/'evidence/manifest-139.txt'
    if name=='inventory.json':return root/'evidence/inventory-139.json'
    ref=root/key(h)
    return ref if ref.exists()else root/name.replace(OLD,engine(root))
def check(root=ROOT,*,materialize=None):
    """Check each byte against the pinned old manifest, never trust file names from a log."""
    needed={'manifest-139.txt'}
    for name,h in previous(root).items():
        src=resolve(name,h,root)
        data=checked(src,root)
        require(digest(data)==h,'Не удалось подтвердить 1.0.39 '+name)
        if src.name.startswith('prior-139-'):needed.add(src.name)
        if materialize:
            out=materialize/name
            require(out.resolve()==out and out.is_relative_to(materialize),name)
            out.parent.mkdir(parents=True,exist_ok=True)
            with out.open('xb')as stream:stream.write(data)
    require(needed-{'manifest-139.txt'}=={f.name for f in (root/'evidence').glob('prior-139-*.txt')},'Несогласованные копии истории')
    return needed
def history_indexes():
    # Follow only a digest in a previously authenticated checker. No untrusted
    # script or file outside the pinned kit is needed to reconstruct a release.
    index=previous()
    blobs={}
    for name,h in index.items():
        data=checked(resolve(name,h,ROOT),ROOT)
        require(digest(data)==h,name)
        blobs[h]=data
    for n in range(139,117,-1):
        require(all(h in blobs for h in index.values()),'Неполная история '+str(n))
        yield n,index,blobs
        if n==118:break
        marker=blobs[index['tests/snapshot'+str(n-1)+'.py']].decode('utf8')
        sig,=re.findall(r"""^INDEX\s*=\s*['"]([0-9a-f]{64})['"]""",marker,re.M)
        require(sig in index.values() and digest(blobs[sig])==sig,'Опись '+str(n-1))
        following={'SHA256SUMS.txt':sig}
        names={'sha256sums.txt'}
        keys=set(index.values())
        for line in blobs[sig].decode('utf8').splitlines():
            h,name=line.split('  ',1)
            p=PurePosixPath(name)
            require(h in keys and str(p)==name and not p.is_absolute()and name not in ('','.') and
                    '..'not in p.parts and not any(c in name for c in '\\:')and name.casefold()not in names,name)
            following[name]=h
            names.add(name.casefold())
        index=following
def historical():
    # Each original validator runs with its own checked files and a separate
    # process timeout. The former recursive strategy duplicated every directory
    # and charged descendants against the timeout of all their ancestors.
    with tempfile.TemporaryDirectory(prefix='native-history-') as base:
        root=Path(base).resolve(strict=True)
        old={}
        for n,index,blobs in history_indexes():
            require(root.resolve(strict=True)==root,'Временный каталог перемещён')
            # Only files created by this loop in a fresh private scratch tree.
            parents=set()
            for name,h in old.items():
                if h==index.get(name):continue
                p=root/name
                require(digest(checked(p,root))==h,name)
                p.unlink()
                parents.update(k for k in p.parents if k!=root and k.is_relative_to(root))
            for k in sorted(parents,key=lambda p:-len(p.parts)):
                require(k.resolve()==k and k.is_relative_to(root)and k!=root,str(k))
                if not any(k.iterdir()):k.rmdir()
            for name,h in index.items():
                if old.get(name)==h:continue
                p=root/name
                require(p.is_relative_to(root) and p.resolve()==p,name)
                p.parent.mkdir(parents=True,exist_ok=True)
                with p.open('xb')as stream:stream.write(blobs[h])
                require(digest(checked(p,root))==h,name)
            runner=root/'tests/check_release.py'
            require(digest(checked(runner,root))==index['tests/check_release.py'],str(n))
            cmd=[sys.executable,'-I','-B','-X','utf8',str(runner)]
            p=subprocess.run(cmd,cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                timeout=300,shell=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if p.returncode:raise RuntimeError((p.stderr or p.stdout).decode('utf8','replace')[-1600:])
            print('Проверена 1.0.'+str(n-100),len(index),'файлов',flush=True)
            old=index
if __name__=='__main__':historical()

