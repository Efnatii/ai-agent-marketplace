"""Additive only. Move complete trees on one volume. Keep the prior directories for a verified rollback."""
from __future__ import annotations
from contextlib import ExitStack, contextmanager
from pathlib import Path
from uuid import uuid4
import hashlib
import json
import os
import re
import stat


def require(ok, reason):
    if not ok:
        raise ValueError(str(reason))


def physical(path: Path) -> Path:
    require(path.is_absolute() and path.resolve() == path and not path.is_symlink(), f"Нужен прямой путь {path}")
    if path.exists():
        require(not reparse(path.lstat()), f"Путь перенаправлен {path}")
    return path


def reparse(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def file_hash(p: Path) -> str:
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def fingerprint(p: Path):
    """Hash relative paths and bytes in deterministic order, with bounded I/O in flight."""
    from concurrent.futures import ThreadPoolExecutor
    from itertools import islice
    physical(p)
    h = hashlib.sha256()
    count = size = 0

    def walk(node, suffix, st):
        require(not reparse(st), f"Ссылка или точка подключения {node}")
        if stat.S_ISDIR(st.st_mode):
            if node.name != '__pycache__':
                yield node, b'D'+suffix.encode('utf-8')+b'\0', None
            with os.scandir(node) as scan:
                entries = sorted(scan, key=lambda e:e.name)
            for entry in entries:
                yield from walk(Path(entry.path), suffix+'/'+entry.name, entry.stat(follow_symlinks=False))
        else:
            require(stat.S_ISREG(st.st_mode), f"Необычный файл {node}")
            yield node, b'F'+suffix.encode('utf-8')+b'\0', st.st_size

    def one(row):
        node, prefix, length=row
        if length is None:
            return prefix, None
        # DirEntry.stat() returns nlink=0 on Windows. Check the actual handle.
        with node.open('rb') as f:
            st=os.fstat(f.fileno())
            require(st.st_nlink==1 and st.st_size==length and not reparse(st),
                    f"Число ссылок или размер файла изменены {node}")
            if node.name.endswith('.pyc') and node.parent.name=='__pycache__':
                return b'', None
            digest=hashlib.sha256(f.read()) if length<=524288 else hashlib.file_digest(f,'sha256')
            return prefix+digest.digest(),length

    rows=walk(p, '', p.lstat())
    with ThreadPoolExecutor(max_workers=8) as pool:
        while group:=list(islice(rows,512)):
            for part,length in pool.map(one,group):
                h.update(part)
                if length is not None:
                    count += 1
                    size += length
    return dict(files=count, bytes=size, sha256=h.hexdigest())


def atomic(record, payload):
    physical(record)
    pending = record.with_name('write-'+uuid4().hex+'.tmp')
    with pending.open('xb') as f:
        f.write(json.dumps(payload,ensure_ascii=False,sort_keys=True,indent=2).encode())
        f.flush()
        os.fsync(f.fileno())
    pending.replace(record)


# One immutable baseline. Private npm installations keep their original roots.
COMMON_JS = 'node/NativePacks/analysis-js'
_pattern = re.compile(
    r'(?:node|bun)/(?:node_modules|package(?:-lock)?\.json)'
    r'|node/NativePacks/analysis-js'
    r'|powershell/Modules/[A-Za-z0-9][A-Za-z0-9_.-]{0,96}'
    r'|python/NativePacks/(?:analysis|foundation|documents|engineering|semantic)-[0-9a-f]{16}'
    r'|python/Lib/site-packages/native-(?:analysis|foundation|documents|engineering|semantic)(?:-[0-9a-f]{16})?\.pth'
    r'|models/fastembed/models--Qdrant--paraphrase-multilingual-MiniLM-L12-v2-onnx-Q'
)


def paths(names):
    items = list(names)
    require(items and all(isinstance(name,str) and _pattern.fullmatch(name) and '..' not in name
                          and not name.endswith('.') and not any(Path(part).is_reserved() for part in name.split('/'))
                          for name in items), 'Путь вне списка компонентов Native')
    require(len({f.casefold() for f in items})==len(items), 'Повтор пути')
    return sorted(items, key=lambda s:(s.endswith('.pth'),s))


@contextmanager
def locks(root, names):
    """Respect the exact lock paths used by the live package manager."""
    selected = set(paths(names))
    top = {s.split('/')[0] for s in selected} - {'models'}
    if COMMON_JS in selected:
        top.add('bun')
    with ExitStack() as held:
        for name in ['']+sorted(top):
            folder = physical(root/name)
            require(folder.is_dir(), f"Среда не подготовлена {name}")
            lock = folder/('.install.lock' if name else '.native-packs.lock')
            f = lock.open('xb')
            held.callback(lock.unlink)
            held.enter_context(f)
            f.write(str(os.getpid()).encode('ascii'))
            f.flush()
        yield


def put(source, destination):
    physical(source)
    physical(destination)
    require(not destination.exists(), f"Место назначения занято {destination}")
    destination.parent.mkdir(exist_ok=True,parents=True)
    physical(destination.parent)
    # Windows RenameFile rejects an existing destination. No recursive copying or deletion.
    source.rename(destination)


def receipt_path(root, identifier):
    require(isinstance(identifier,str) and re.fullmatch('[a-f0-9]{32}',identifier),'Неверный номер установки')
    return physical(root/'analysis-records'/identifier/'receipt.json')


def validate_stage(stage, names):
    for rel in names:
        p = physical(stage/rel)
        if rel.endswith('.pth'):
            require(p.stat().st_size<=160 and p.is_file(), 'Некорректная ссылка Python')
            value=p.read_text('ascii')
            m=re.fullmatch(r'\.\./\.\./NativePacks/((analysis|documents|engineering|foundation|semantic)-[0-9a-f]{16})\n',value)
            require(m and 'python/NativePacks/'+m.group(1) in names and p.name in
                    ('native-'+m.group(2)+'.pth','native-'+m.group(1)+'.pth'), 'Ссылка Python указывает за пределы набора')
        if rel == COMMON_JS:
            require(not any(k != rel and k.split('/')[0] in ('node','bun') for k in names),
                    'Нельзя смешивать общие и отдельные пакеты npm в одной операции')
            require(physical(p/'node_modules').is_dir() and
                    {q.name for q in p.iterdir()} == {'package.json','package-lock.json','node_modules'},
                    'Неполный общий набор npm')
            for f in ('package.json','package-lock.json'):
                require(file_hash(physical(p/f)) == file_hash(Path(__file__).with_name(f+'.lock')),
                        'Не совпадает опись общего набора npm')
        if rel.endswith('node_modules'):
            require(all(rel.split('/')[0]+'/'+s in names for s in ('package.json','package-lock.json')), 'Нет описи Node')
        if rel.startswith('python/NativePacks/'):
            require(not (p/'sitecustomize.py').exists() and not (p/'usercustomize.py').exists(), 'Автозапуск в пакете Python')


def activate(root, stage, components, *, check=None, metadata=None):
    physical(root)
    physical(stage)
    require(root!=stage and root.stat().st_dev==stage.stat().st_dev,'Для подключения требуется отдельный каталог на том же томе')
    names=paths(components)
    validate_stage(stage,names)
    copies={rel:fingerprint(stage/rel) for rel in names}
    require(all(row['files'] for row in copies.values()),'Найден пустой компонент')
    identifier=uuid4().hex
    receipt=receipt_path(root,identifier)
    record=dict(schema=1,id=identifier,phase='preparing',parts=copies,empty=[],metadata=metadata or {})
    with locks(root,names):
        if COMMON_JS in names:
            # An install that won the race between plan and commit owns its files.
            for lang in ('node', 'bun'):
                private = physical(root/lang)
                storage = physical(private/'node_modules')
                require(not any((private/k).exists() for k in ('package.json','package-lock.json')) and
                        (not storage.exists() or (storage.is_dir() and not any(storage.iterdir()))),
                        'Во время подготовки изменился состав ' + lang)
        for rel in names:
            target = physical(root/rel)
            if target.exists():
                require(rel in ('node/node_modules','bun/node_modules') and target.is_dir() and not any(target.iterdir()),
                        f"Существующие данные сохранены. Путь занят {target}")
                record['empty'].append(rel)
        receipt.parent.mkdir(parents=True)
        atomic(receipt, record)
        made=[]
        held=[]
        try:
            for rel in names:
                if rel in record['empty']:
                    require(not any((root/rel).iterdir()),'В каталог добавлены файлы')
                    put(root/rel,receipt.parent/'before'/rel)
                    held.append(rel)
                put(stage/rel,root/rel)
                made.append(rel)
            record['phase']='checking'
            atomic(receipt,record)
            for rel in names:
                require(fingerprint(root/rel)==copies[rel],f"Компонент изменился в пути {rel}")
            if check:
                record['checks']=check()
            record.update(phase='active')
            atomic(receipt,record)
        except BaseException:
            for rel in reversed(made):
                put(root/rel,stage/rel)
            for rel in reversed(held):
                put(receipt.parent/'before'/rel,root/rel)
            record['phase']='reverted'
            atomic(receipt,record)
            raise
    return record


def inspect_record(root, identifier):
    file=receipt_path(physical(root),identifier)
    record=json.loads(file.read_bytes())
    require(record['id']==identifier and record['schema']==1,'Другая квитанция')
    names=paths(record['parts'])
    require(len(set(record['empty']))==len(record['empty']) and
            set(record['empty'])<=set(names)&{'node/node_modules','bun/node_modules'},'Неверный список исходных каталогов')
    return file, record, names


def verify(root, identifier, *, rollback=False):
    file, record, names=inspect_record(root,identifier)
    with locks(root,names):
        require(record['phase']=='active','Установка уже отключена или не была завершена')
        for rel in names:
            require(record['parts'][rel]==fingerprint(root/rel), f"Изменён после установки {rel}. Файлы сохранены.")
        if not rollback:
            return record
        for rel in record['empty']:
            prior=physical(file.parent/'before'/rel)
            require(prior.is_dir()and not any(prior.iterdir()),'Исходный каталог изменён')
        for rel in names:
            require(not physical(file.parent/'withdrawn'/rel).exists(),'Уже есть отложенная копия')
        moved=[]
        restored=[]
        try:
            record['phase']='withdrawing'
            atomic(file,record)
            for rel in reversed(names):
                put(root/rel,file.parent/'withdrawn'/rel)
                moved.append(rel)
            for rel in record['empty']:
                put(file.parent/'before'/rel,root/rel)
                restored.append(rel)
            record['phase']='withdrawn'
            atomic(file,record)
        except BaseException:
            for rel in reversed(restored):
                put(root/rel,file.parent/'before'/rel)
            for rel in reversed(moved):
                put(file.parent/'withdrawn'/rel,root/rel)
            record['phase']='active'
            atomic(file,record)
            raise
        return record
