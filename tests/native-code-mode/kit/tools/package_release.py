"""Build a relocatable distribution from an allow-list. Only the publisher uses local work files."""
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
import argparse,hashlib,io,json,os,re,sys,stat,tomllib,zipfile
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(1,str(ROOT/'tests'))
import install
def require(test,why):
    if not test:raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def payload(root=ROOT):
    rel=install.REL
    catalog=install.load(root/'inventory.json')
    install.validate(root,catalog)
    from check_159 import verify, TRACKED, RECEIPTS
    from snapshot158 import previous
    verify(root)  # Validates history once, including the previous manifest.
    # Only files already shipped and individually pinned additions. Never scan work or profile.
    paths={n for n in previous(root) if not n.startswith('plugins/') and n!='SHA256SUMS.txt'}
    paths.update(catalog)
    paths.update(TRACKED)
    paths.update('evidence/'+n for n in RECEIPTS)
    paths.add('evidence/release-159.json')
    require('docs/acceptance.md' in paths,'Нет таблицы приёмки')
    files={}
    for name in sorted(paths):
        path=root/name
        install.prepare.assert_no_redirect(root,path)
        require(path.is_file() and path.resolve().is_relative_to(root),name)
        blob=path.read_bytes()
        require(blob and len(blob)<12_000_000,'Размер файла вне ожидаемых границ '+name)
        require(not any(a.lower() in {'work','node_modules','__pycache__','.git','profile','auth.json','sessions','secrets','cookies','config.toml','.env'}for a in PurePosixPath(name).parts),name)
        require(blob[:4]!=bytes.fromhex('504b0304'),'Вложенный архив '+name)
        if path.suffix not in {'.exe','.dll','.pyd'}:
            txt=blob.decode('utf-8-sig')
            require(not re.search(r'(?im)(?:[A-Z]:[\\/]+Users[\\/]+Efnatii|(?:sk-or-v1-|sk-proj-)[a-zA-Z0-9_\-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY|^Authorization:\s*Bearer\s+[A-Za-z0-9]{15,})',txt),name)
            if path.suffix=='.py':compile(txt,name,'exec')
            if path.suffix=='.json':json.loads(txt)
        files[name]=blob
    for name,b in files.items():
        if not (name.startswith('docs/') and name.endswith('.md') or name=='README.md'):continue
        for match in re.findall(r'\]\(([^)]+)\)',b.decode('utf-8')):
            dest=match.strip('<>').split('#',1)[0]
            if not dest or dest.startswith(('https://','http://')):continue
            link=(root/name).parent/dest
            require(link.resolve().is_relative_to(root) and link.resolve().relative_to(root).as_posix() in files,f'Не найден адрес из {name} → {dest}')
    require(len({s.casefold() for s in paths})==len(paths),'Конфликт имён на Windows')
    return files
def archive(files):
    table={name:digest(b)for name,b in sorted(files.items())}
    files={**files,'SHA256SUMS.txt':''.join(f'{v}  {k}\n'for k,v in table.items()).encode()}
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9,allowZip64=False)as arc:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo(name,date_time=(2026,12,28,0,0,0))
            info.create_system=3
            info.external_attr=(stat.S_IFREG|0o644)<<16
            arc.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    raw=out.getvalue()
    with zipfile.ZipFile(io.BytesIO(raw))as arc:
        require(len(files)==len(arc.namelist())and set(files)==set(arc.namelist())and not arc.testzip(),'CRC ZIP')
        for k,b in files.items():
            n=PurePosixPath(k)
            require(n.as_posix()==k and not n.is_absolute() and '..' not in n.parts and not any(q in k for q in '\\:') and arc.read(k)==b,k)
    return raw,files
def put(path,data):
    if path.exists():
        require(path.read_bytes()==data,'Объект уже существует и отличается. Выберите новый идентификатор '+path.name)
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(data)
def emit(tag):
    root=ROOT
    require(re.fullmatch('[a-z0-9-]{1,28}',tag),'Метка проверки')
    version=install.load(install.PLUGIN/'plugin.json')['version']
    require(re.fullmatch(r'[\d.]+(?:-[a-zA-Z\d.]+)?',version),'Номер версии')
    name='Native-Code-Mode-'+version
    raw,files=archive(payload(root))
    sha=digest(raw)
    folder=root/'work'/('zip-'+tag)
    folder.mkdir(exist_ok=True,parents=True)
    archive_path=folder/(name+'.zip')
    put(archive_path,raw)
    dest=folder/'Проверка ZIP'
    for k,data in files.items():
        path=dest/k
        install.prepare.assert_no_redirect(folder,path)
        put(path,data)
    require(not any(q.relative_to(dest).as_posix() not in files for q in dest.rglob('*') if q.is_file()),'Неожиданный файл в распаковке')
    install.validate(dest,install.load(dest/'inventory.json'))
    require(archive(payload(dest))[0]==archive_path.read_bytes(),'Сборка из архива расходится с оригиналом')
    report=dict(name=archive_path.name,bytes=len(raw),sha256=sha,inventory=install.digest(dest/'inventory.json'),
        version=version,files=len(files),unpacked=sum(map(len,files.values())),rebuild=True,crc=True,plugin=len(install.load(dest/'inventory.json')))
    put(root/'evidence'/('zip-'+tag+'.json'),install.encode(report))
    return report,archive_path
def publish(tag):
    report,file=emit(tag)
    dest=ROOT/'artifacts'/file.name
    require(install.load(ROOT/'evidence'/('zip-'+tag+'.json'))==report,'Нужна новая квитанция')
    put(dest,file.read_bytes())
    put(dest.with_suffix('.zip.sha256'),(report['sha256']+'  '+dest.name+'\n').encode())
    require(install.digest(dest)==report['sha256'],'Не совпадает SHA получателя')
    return report
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['build','publish'])
    parser.add_argument('tag')
    args=parser.parse_args()
    print(json.dumps(emit(args.tag)[0] if args.action=='build' else publish(args.tag),ensure_ascii=False))
