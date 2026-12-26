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
    paths=set(catalog)
    paths.update(['README.md','inventory.json','install.py','examples/native_client.py','evidence/dependencies.json','evidence/origin-83.json'])
    paths.update('evidence/'+s+'.json'for s in ('widget-build','installer-final','upgrade-final','desktop-benchmarks',
       'agent-flow-final','sdk-js-final','roles-final','guide-first','e2e-summary','machine-observations',
       'pages-30','decisive-source','motion-27','opening-39-40-41','history-37','gallery-open','gallery-check-open','pressure-final',
       'preview-matrix-final','bench-transport-final','summary-bench-transport-final'))
    paths.update(('evidence/architecture-final.tap','evidence/contract-final.tap'))
    paths.update(('examples/pages-in-code-mode.js','evidence/architecture-101.tap','evidence/contract-101.tap'))
    paths.update('evidence/'+s+'.json'for s in ('inventory-100','dependencies-101','machine-101','typing-101',
       'agent-flow-v101','sdk-js-v101','guide-v101','upgrade-v101','cancel-contrast-original','cancel-contrast-repaired',
       'free-selection-v101','bench-transport-101','summary-bench-transport-101','cli-summary-C1',
       'server-compare-summary-S1','summary-desktop-R1','summary-desktop-R2',
       'pressure-v102','pressure-v102b','pages-summary-P2','ui-102','summary-desktop-R3','example-pages-v101',
       'startup-compare20','startup-managedone','startup-failure4'))
    paths.update(('evidence/architecture-102.tap','evidence/contract-102.tap'))
    paths.update('evidence/'+s+'.json' for s in (
        'release-107','inventory-102','runtime-v107','installer-hold107','upgrade-hold107',
        'live-upgrade-v107','guide-v107','roles-v107','pressure-v107','sdk-js-v107',
        'client-python-v107','decisive-v107','example-pages-v107a','bench-transport107',
        'summary-bench-transport107','preview-v107','history-107','pages-107','stability-106',
        'stability-107','machine-107','marketplace-local107','working-107','ui-107'))
    paths.update(('evidence/architecture-v107a.tap','evidence/contract-v107a.tap'))
    paths.add('evidence/release-108.json')
    current={'inventory-107.json','architecture-v108.tap','contract-v108.tap','stability-108.json','marketplace-local108.json','live-views-108.json',
        'history-images-107.json','history-images-108.json','cancellation-107.json','external-module-107.json',
        'desktop-images-108.json','history-108.json','pages-108.json','ui-108.json'}
    require(set(install.load(root/'evidence/release-108.json')['receipts'])==current,'Неполная проверка поставки')
    paths.update('evidence/'+k for k in current)
    from check_109 import RECEIPTS
    paths.add('evidence/release-109.json')
    require(set(install.load(root/'evidence/release-109.json')['receipts'])==RECEIPTS,'Неполная проверка 1.0.9')
    paths.update('evidence/'+k for k in RECEIPTS)
    from check_110 import RECEIPTS as CURRENT
    paths.add('evidence/release-110.json')
    require(set(install.load(root/'evidence/release-110.json')['receipts'])==CURRENT,'Неполная проверка 1.0.10')
    paths.update('evidence/'+k for k in CURRENT)
    from check_111 import RECEIPTS as EDITS
    paths.add('evidence/release-111.json')
    require(set(install.load(root/'evidence/release-111.json')['receipts'])==EDITS,'Неполная проверка 1.0.11')
    paths.update('evidence/'+k for k in EDITS)
    from check_112 import RECEIPTS as ROUNDS
    paths.add('evidence/release-112.json')
    require(set(install.load(root/'evidence/release-112.json')['receipts'])==ROUNDS,'Неполная проверка 1.0.12')
    paths.update('evidence/'+k for k in ROUNDS)
    from check_113 import RECEIPTS as CONTINUATIONS
    paths.update(('evidence/inventory-112.json','evidence/release-113.json'))
    require(set(install.load(root/'evidence/release-113.json')['receipts'])==CONTINUATIONS,'Неполная проверка 1.0.13')
    paths.update('evidence/'+k for k in CONTINUATIONS)
    from check_114 import RECEIPTS as PREV_114
    paths.update(('evidence/installer-114.py.txt','evidence/inventory-114.json','evidence/release-114.json','verification/compare_114.py'))
    require(set(install.load(root/'evidence/release-114.json')['receipts'])==PREV_114,'Неполная проверка 1.0.14')
    paths.update('evidence/'+('widget-build-114.json' if k=='widget-build.json' else k) for k in PREV_114)
    paths.update('evidence/before-115-'+fn+'.txt' for fn in ('guide_check.py','client.mjs','native_client.py','pipeline.mjs'))
    from check_115 import RECEIPTS as CURRENT_115, verify as verify_115
    if root.resolve()==ROOT.resolve():
        verify_115()
    else:
        receipt=install.load(ROOT/'evidence/release-115.json')
        require(install.load(root/'evidence/release-115.json')==receipt,'Другая опись проверок')
        require(set(receipt['receipts'])==CURRENT_115 and all(install.digest(root/'evidence'/k)==v for k,v in receipt['receipts'].items()),'Результаты не совпали')
    paths.update(('evidence/release-115.json','verification/compare_115.py'))
    paths.update('evidence/'+k for k in CURRENT_115)
    from check_116 import RECEIPTS as CURRENT_116, TRACKED, verify as verify_116
    if root==ROOT:
        verify_116()
    else:
        require(install.load(root/'evidence/release-116.json')==install.load(ROOT/'evidence/release-116.json'),'Несовпадение описи 1.0.16')
    paths.update(('evidence/release-116.json','verification/compare_116.py'))
    paths.update('evidence/'+k for k in CURRENT_116)
    paths.update(TRACKED)
    from check_117 import RECEIPTS as CURRENT_117, TRACKED as FILES_117, verify as verify_117
    if root==ROOT:
        verify_117()
    else:
        require(install.load(root/'evidence/release-117.json')==install.load(ROOT/'evidence/release-117.json'),'Несовпадение описи 1.0.17')
    paths.add('evidence/release-117.json')
    paths.update('evidence/'+k for k in CURRENT_117)
    paths.update(FILES_117)
    from check_118 import RECEIPTS as CURRENT_118, TRACKED as FILES_118, verify as verify_118
    if root==ROOT:
        verify_118()
    else:
        require(install.load(root/'evidence/release-118.json')==install.load(ROOT/'evidence/release-118.json'),'Несовпадение описи 1.0.18')
    paths.add('evidence/release-118.json')
    paths.update('evidence/'+k for k in CURRENT_118)
    paths.update(FILES_118)
    paths.update(('docs/source-viewer.html','evidence/installer-107-111.py.txt',
                  'evidence/installer-111-r2.json','evidence/installer-111-r2.py.txt',
                  'evidence/inventory-111.json','installation-1.0.11.json',
                  'verification/compare_live.py','verification/compare_release_111.py',
                  'verification/check_api7.mjs','verification/resolve_api7.mjs',
                  'evidence/live-pairs-110.json','evidence/live-pairs-111.json',
                  'evidence/summary-live-pairs-111.json','evidence/sdk-direct-111.json'))
    if 'marketplace-remote107.json' in install.load(root/'evidence/release-107.json')['receipts']:
        paths.add('evidence/marketplace-remote107.json')
    paths.update('evidence/'+s+'.json'for s in ('inventory-101','migration-verified','summary-desktop-R4',
       'bench-transport-102','summary-bench-transport-102','agent-flow-v102','sdk-js-v102',
       'upgrade-v102','guide-v102','machine-102','roles-v102','decisive-v102','example-pages-v102',
       'cancel-contrast-updated','cancel-contrast-observed','dependencies-102','pages-190'))
    paths.update('examples/javascript/'+f for f in ('client.mjs','pipeline.mjs','read-stream.mjs','package.json','package-lock.json'))
    paths.update('tools/'+s for s in ('build-widget.mjs','minify-widget.mjs','compile-resolver.py','resolve-codex.rs',
        'version.py','seal.py','package_release.py','gallery.py','report-view.html'))
    for d,valid in [('docs',{'.md'}),('tests',{'.py','.mjs','.txt','.ps1','.cs'}),('tests/tape',{'.py','.js','.ps1'})]:
        for f in (root/d).iterdir():
            if f.suffix not in valid or f.name in ['restore_history.py']:continue
            paths.add(f.relative_to(root).as_posix())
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
            info=zipfile.ZipInfo(name,date_time=(2026,12,23,0,0,0))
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
