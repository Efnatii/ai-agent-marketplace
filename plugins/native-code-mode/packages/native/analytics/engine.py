"""Install an optional pinned Windows engine into this Native profile without modifying PATH."""
import argparse,hashlib,json,os,shutil,stat,tempfile,zipfile
from pathlib import Path,PurePosixPath
SPECS={
    'octave':('octave-11.3.0','mingw64/bin/octave-cli.exe','b0e1bc72a87abe4e2a0cf7e76b7727d8fde5c99ec049c1576f095280c3e48e5a'),
    'julia':('julia-1.10.10','bin/julia.exe','035c084d69046722a0b2ceda31e00065f7512380ffd0f03b33ef4429eec92a7c'),
}
def check(b,reason):
    if not b:raise ValueError(str(reason))
def digest(f):
    with f.open('rb')as s:return hashlib.file_digest(s,'sha256').hexdigest()
def plain(p):
    check(p.absolute()==p.resolve()and not p.is_symlink()and not getattr(p,'is_junction',lambda:False)(),p)
    return p
def measure(root):
    out={}
    for base,dirs,files in os.walk(root):
        for name in dirs+files:
            path=Path(base)/name
            st=path.lstat()
            check(not stat.S_ISLNK(st.st_mode)and not(getattr(st,'st_file_attributes',0)&0x400),name)
            if stat.S_ISREG(st.st_mode):
                rel=path.relative_to(root).as_posix()
                if rel!='.native-install.json':out[rel]=digest(path)
    return out
def verify(folder,spec):
    pkg,entry,sha=spec
    plain(folder)
    rec=json.loads(plain(folder/'.native-install.json').read_bytes())
    check(rec.get('archive')==sha and rec['name']==pkg and entry in rec['files'],'Установлен другой выпуск.')
    manifest=measure(folder)
    check(manifest==rec['files'],'Состав среды изменён. Проверьте каталог.')
    return {'engine':pkg,'archive_sha256':sha,'files':len(manifest),'executable':str(plain(folder/entry)),
            'manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()}
def install(root,engine,archive=None,verify_only=False):
    root=plain(Path(root).absolute());pkg,entry,sha=spec=SPECS[engine]
    base=plain(root/'toolchains'/'portable');folder=plain(base/pkg)
    check((root/'runtimes.json').is_file(),'Сначала установите основные среды Native.')
    if verify_only or folder.exists():return verify(folder,spec)
    check(archive,'Для первой установки передайте --archive с официальным ZIP.')
    source=Path(archive)
    check(sha==digest(source),'Контрольная сумма архива не совпадает с закреплённой.')
    base.mkdir(exist_ok=True,parents=True);plain(base)
    with zipfile.ZipFile(source)as z:
        total=sum(t.file_size for t in z.infolist())
        check(shutil.disk_usage(base).free>total+2*2**30,'Для установки недостаточно свободного места.')
        exe=[n for n in z.namelist()if n==entry or n.endswith('/'+entry)]
        check(len(exe)==1,'Проверьте структуру архива.')
        prefix=exe[0][:-len(entry)]
        stage=plain(Path(tempfile.mkdtemp(prefix=engine+'-',dir=base)))
        try:
            files={}
            for item in z.infolist():
                check(not stat.S_ISLNK(item.external_attr>>16),item.filename)
                if item.is_dir():continue
                name=item.filename
                check(name.startswith(prefix)and not set('\\:').intersection(name),name)
                rel=PurePosixPath(name[len(prefix):])
                check(not rel.is_absolute()and '..' not in rel.parts and rel.parts and rel.as_posix()!='.native-install.json',name)
                target=stage/rel
                target.parent.mkdir(exist_ok=True,parents=True)
                if not len(files)%128:check(shutil.disk_usage(base).free>2*2**30,'Мало свободного места.')
                h=hashlib.sha256()
                with z.open(item)as f,target.open('xb')as t:
                    for chunk in iter(lambda:f.read(1048576),b''):t.write(chunk);h.update(chunk)
                files[rel.as_posix()]=h.hexdigest()
            check(entry in files,'Исполняемый файл отсутствует.')
            (stage/'.native-install.json').write_text(json.dumps({'archive':sha,'name':pkg,'files':files},sort_keys=True),'utf-8')
            summary=verify(stage,spec)
            check(not folder.exists(),'Версия уже установлена.')
            stage.rename(folder)
            summary['executable']=str(folder/entry)
            return summary
        finally:
            if stage.exists()and plain(stage).parent==plain(base)and stage.name.startswith(engine+'-'):shutil.rmtree(stage)
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('engine',choices=tuple(SPECS))
    a.add_argument('--root',type=Path,default=Path(os.environ.get('CODEX_HOME',Path.home()/'.codex'))/'packages/native')
    a.add_argument('--archive',type=Path);a.add_argument('--verify',action='store_true')
    p=a.parse_args();print(json.dumps(install(p.root,p.engine,p.archive,p.verify),ensure_ascii=False))
