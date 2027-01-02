"""Адаптер Task для согласованных срезов SQLite и restic на Windows."""
from contextlib import closing, contextmanager
from datetime import UTC, datetime
import hashlib
import importlib.util
import json
import msvcrt
import os
from pathlib import Path, PureWindowsPath
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile

TIME_SPEC = importlib.util.spec_from_file_location('atlas_time', Path(__file__).with_name('snapshot_time.py'))
timeline = importlib.util.module_from_spec(TIME_SPEC)
TIME_SPEC.loader.exec_module(timeline)
choose, when = timeline.choose, timeline.when

HOME, STORE, STATE, KEY, MIRROR = (
    Path(os.environ['ATLAS_' + k]).resolve()
    for k in ('RUNTIME', 'DESTINATION', 'WORK', 'BACKUP_KEY', 'BACKUP_MIRROR'))
REPOS = {'main': STORE / 'Снимки/Открытые', 'mirror': MIRROR}
LEVELS = ('background', 'normal', 'high', 'urgent')
CODE = 'Снимки/Код.git'


def utc():
    return datetime.now(UTC).isoformat(timespec='microseconds')


def check(condition, message):
    if not condition:
        raise ValueError(message)


def atomic(path, data):
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
    if path.is_file() and path.read_bytes() == raw:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.part', delete=False) as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def regular(root, name):
    path = root / name
    check(not Path(name).is_absolute() and not Path(name).drive and '..' not in Path(name).parts
          and ':' not in name and path.resolve() == path and path.is_relative_to(root),
          'Путь за пределами архива')
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
          'Требуется обычный файл')
    return path, info


def digest(path, algo='sha256'):
    with path.open('rb') as f:
        return hashlib.file_digest(f, algo).hexdigest()


def integrity(db):
    check(db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
          and db.execute('PRAGMA foreign_key_check').fetchone() is None, 'Нарушена целостность реестра')


def library_audit(db, root, tables, *, enroll, complete):
    """Старые издания получают исходную сумму один раз при переходе на новую схему."""
    if 'projections' not in tables:
        check(not complete, 'Нет описи публикаций')
        return 0
    library = root / 'Библиотека'
    signed = dict(db.execute('SELECT key,revision FROM projections'))
    for name, h in signed.items():
        path, _ = regular(library, name)
        check(digest(path, 'sha3_256').upper() == h, 'Нарушена публикация ' + name)
    # Текущая квитанция пересобирается из журнала между этапами. Для копии её сверяем отдельно.
    migration = 'library_seal' not in tables
    if complete or enroll and migration:
        extra = []
        for path in library.rglob('*'):
            info = path.lstat()
            check(not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                  'Ссылка в опубликованной библиотеке')
            if stat.S_ISDIR(info.st_mode):
                continue
            name = path.relative_to(library).as_posix()
            if name in signed or name == 'Тикеты.json' or path.name.startswith(('.', '~')) or path.suffix == '.part':
                continue
            if migration and enroll:
                extra.append((name, digest(regular(library, name)[0], 'sha3_256').upper()))
            else:
                # Совместимость со срезами, выпущенными до полной описи.
                check(migration, 'Обнаружена незарегистрированная публикация ' + name)
        if migration and enroll:
            with db:
                db.execute("CREATE TABLE library_seal(first_utc TEXT, imported INTEGER)")
                db.executemany("INSERT INTO projections VALUES(?,?)", extra)
                db.execute("INSERT INTO library_seal VALUES(?,?)", (utc(), len(extra)))
            signed.update(extra)
    return len(signed)



def audit(db, root, *, enroll=False, full=False, complete=False):
    """Уже сверенные неизменные файлы можно пропускать при очередном приёме."""
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    if 'receipts' not in tables:
        check(not complete, 'Нет реестра')
        return {}
    if enroll:
        db.execute("""CREATE TABLE IF NOT EXISTS source_seals(
            name TEXT PRIMARY KEY, digest TEXT NOT NULL, bytes INTEGER NOT NULL, stamp INTEGER NOT NULL
            ) WITHOUT ROWID""")
        tables.add('source_seals')
    known = {k: (h, b, s) for k, h, b, s in db.execute('SELECT * FROM source_seals')} if 'source_seals' in tables else {}
    expected = {k: h for k, (h, b, s) in known.items()}
    for name, h, size in db.execute('SELECT file,sha256,bytes FROM receipts'):
        key = 'Версии/' + name
        check(key not in expected or expected[key] == h, 'Расхождение с исходным реестром')
        expected[key] = h
    if 'tickets' in tables:
        for req, h, stamp, priority in db.execute('SELECT request,digest,stamp,priority FROM tickets'):
            expected[f'Тикеты/{stamp}__{LEVELS[priority]}__{req}__{h}.ticket'] = h
    files = root / 'Файлы'
    for location in [files, files / 'Закрыто']:
        if location.is_dir():
            for path in location.iterdir():
                if path.is_file() and not path.name.startswith(('.', '~')):
                    name = path.relative_to(files).as_posix()
                    if location != files:
                        check(re.fullmatch(r'[a-f0-9]{64}(?: (?:\(\d+\)|\d+))?\.age', path.name), 'Неизвестный закрытый файл')
                        expected[name] = path.name[:64]
                    else:
                        expected.setdefault(name, None)
    if 'sealed_payloads' in tables:
        for h, size in db.execute('SELECT digest,bytes FROM sealed_payloads'):
            name = f'Закрыто/{h}.age'
            check(expected.get(name) == h and regular(files, name)[1].st_size == size,
                  'Закрытое вложение не соответствует реестру')
    if complete:
        check(all('Версии/' + f.name in expected for f in (files / 'Версии').iterdir() if f.is_file()),
              'Обнаружена незарегистрированная версия')
        check(all('Тикеты/' + f.name in expected for f in (files / 'Тикеты').glob('*.ticket')),
              'Обнаружен незарегистрированный архив')
    changed, hashed = [], 0
    for name, h in expected.items():
        path, info = regular(files, name)
        attrs = info.st_size, info.st_mtime_ns
        if not full and known.get(name) == (h, *attrs):
            continue
        found = digest(path)
        hashed += 1
        check(h is None or h == found, 'Изменён оригинал ' + name)
        check(h is not None or enroll, 'Нет исходной суммы ' + name)
        check(attrs == (path.stat().st_size, path.stat().st_mtime_ns), 'Файл изменился при чтении')
        if known.get(name) != (found, *attrs):
            changed.append((name, found, *attrs))
    if enroll and changed:
        with db:
            db.executemany("""INSERT INTO source_seals VALUES(?,?,?,?)
                ON CONFLICT(name) DO UPDATE SET stamp=excluded.stamp
                WHERE excluded.digest=source_seals.digest AND excluded.bytes=source_seals.bytes""", changed)
    published = library_audit(db, root, tables, enroll=enroll, complete=complete)
    return dict(sources=len(expected), read=hashed, changed=len(changed), projections=published)


def restic(repo, *args, cwd=None):
    check((repo / 'config').is_file() and KEY.is_file(), 'Не настроен репозиторий или файл доступа')
    proc = subprocess.run([HOME / 'bin/restic.exe', '--no-cache', '-r', repo, '--password-file', KEY, *args],
                          cwd=cwd or STATE, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, check=True,
                          env={k: v for k, v in os.environ.items() if not k.upper().startswith('RESTIC_')})
    return proc.stdout.decode('utf-8')


def backup():
    check(len(set(REPOS.values())) == 2, 'Нужны два разных репозитория')
    for repo in REPOS.values():
        check((repo / 'config').is_file(), 'Не готова резервная копия')
    folder = STATE / 'Checkpoint'
    folder.mkdir(exist_ok=True)
    check(folder.resolve() == folder, 'Недопустимый путь среза')
    file = folder / 'ledger.db'
    with closing(sqlite3.connect((STATE / 'ledger.db').as_uri() + '?mode=rw', uri=True, timeout=15)) as db:
        integrity(db)
        summary = audit(db, STORE, enroll=True, complete=True, full=True)
        check(Path(db.execute('SELECT root FROM options').fetchone()[0]).resolve() == STORE, 'Иное хранилище')
        with tempfile.NamedTemporaryFile(dir=STATE, prefix='ledger-', suffix='.part', delete=False) as f:
            target = Path(f.name)
        try:
            with closing(sqlite3.connect(target)) as clone:
                db.backup(clone)
                integrity(clone)
            if not file.exists() or digest(file) != digest(target):
                os.replace(target, file)
        finally:
            target.unlink(missing_ok=True)
    config = Path(__file__).with_name('policy.json')
    atomic(folder / 'policy.json', json.loads(config.read_text('utf-8-sig')))
    folders = [f for f in ('work', 'graph', 'corpus') if (STATE / f).is_dir()]
    roots = ['Библиотека', 'Файлы']
    if (STORE / CODE / 'HEAD').is_file():
        roots.append(CODE)
    for base in [*(STORE / k for k in roots), folder, *(STATE / k for k in folders)]:
        check(base.resolve() == base and not KEY.is_relative_to(base)
              and not any(r.is_relative_to(base) for r in REPOS.values()), 'Недопустимое пересечение каталогов')
    check(not any(p.name not in ('ledger.db', 'manifest.json', 'policy.json') and not p.name.endswith('.part')
                  for p in folder.iterdir()), 'Посторонний файл в контрольной точке')
    delivery = STORE / 'Библиотека/Тикеты.json'
    manifest = dict(v=2, ledger=digest(file), policy=digest(folder / 'policy.json'),
                    delivery=digest(delivery) if delivery.is_file() else None,
                    sources=summary['sources'], projections=summary['projections'], folders=folders, roots=roots)
    atomic(folder / 'manifest.json', manifest)
    paths = roots + [str(folder)] + [str(STATE / k) for k in folders]
    report = dict(utc=utc(), manifest=manifest, copies={})
    for key, repo in REPOS.items():
        response = restic(repo, 'backup', '--json', '--skip-if-unchanged', '--tag', 'library',
                          '--tag', 'atlas-v2', '--group-by', 'paths,tags', '--exclude', '**/Checkpoint/*.part',
                          *paths, cwd=STORE)
        result = json.loads(response.strip().splitlines()[-1])
        check(result['message_type'] == 'summary', 'Нет подтверждения restic')
        sid = result.get('snapshot_id')
        if not sid:
            options = json.loads(restic(repo, 'snapshots', '--json', '--tag', 'atlas-v2'))
            expected = {str((STORE / k).resolve()) for k in paths}
            sid = choose([v for v in options if set(v['paths']) == expected], 'latest')['id']
        check(re.fullmatch('[0-9a-f]{64}', sid), 'Нет идентификатора среза')
        report['copies'][key] = dict(snapshot=sid, new=bool(result.get('snapshot_id')),
                                    files=result.get('total_files_processed'))
        atomic(STATE / 'backup.json', report)
    print(json.dumps(report, ensure_ascii=False))


def restore(source, prefix):
    check(source in REPOS, 'Недопустимая копия')
    repo = REPOS[source]
    rows = json.loads(restic(repo, 'snapshots', '--tag', 'atlas-v2', '--json'))
    item = choose(rows, prefix)
    sid = item['id']
    entries = [PureWindowsPath(path).parent for path in item['paths'] if PureWindowsPath(path).name == 'Checkpoint']
    check(len(entries) == 1 and re.fullmatch(r'[A-Za-z]:', entries[0].drive), 'Не найден путь реестра')
    location = '/' + entries[0].drive[0] + '/' + entries[0].relative_to(entries[0].anchor).as_posix()
    parent = STATE / 'Восстановлено'
    parent.mkdir(exist_ok=True)
    check(parent.resolve() == parent, 'Недопустимый каталог восстановления')
    dest = Path(tempfile.mkdtemp(prefix='узел-' + sid[:8] + '-', dir=parent))
    volume, state = dest / 'storage', dest / 'state'
    restic(repo, 'restore', sid + ':' + location, '--verify', '--target', state)
    folder = state / 'Checkpoint'
    manifest = json.loads((folder / 'manifest.json').read_text('utf-8'))
    check(manifest['v'] == 2 and digest(folder / 'ledger.db') == manifest['ledger']
          and digest(folder / 'policy.json') == manifest['policy'], 'Не подтверждён срез состояния')
    check(manifest['roots'] in (['Библиотека', 'Файлы'], ['Библиотека', 'Файлы', CODE]), 'Неизвестный состав')
    restic(repo, 'restore', sid, '--verify', '--target', volume,
           '--include', '/Библиотека', '--include', '/Файлы', '--include', '/Снимки', '--include', '/Код.git')
    if CODE in manifest['roots'] and (volume / 'Код.git').is_dir() and not (volume / CODE).exists():
        (volume / CODE).parent.mkdir(exist_ok=True)
        (volume / 'Код.git').rename(volume / CODE)
    check(all((volume / r).is_dir() for r in manifest['roots'])
          and all((state / r).is_dir() for r in manifest['folders']), 'Не все каталоги восстановлены')
    if manifest.get('delivery'):
        check(digest(regular(volume / 'Библиотека', 'Тикеты.json')[0]) == manifest['delivery'],
              'Расхождение с журналом доставки')
    with closing(sqlite3.connect((folder / 'ledger.db').as_uri() + '?mode=ro', uri=True)) as db:
        integrity(db)
        result = audit(db, volume, full=True, complete=True)
        check(all(result[k] == manifest[k] for k in ('sources', 'projections')), 'Состав не соответствует описи')
        # Отдельная рабочая копия. Исходная БД в Checkpoint сохраняет прежнюю привязку.
        with closing(sqlite3.connect(state / 'ledger.db')) as copy:
            db.backup(copy)
            with copy:
                copy.execute('UPDATE options SET root=?', (volume.as_posix(),))
            integrity(copy)
    proof = dict(utc=utc(), snapshot=sid, time=item['time'], source=source, verified=True, path=str(dest), **result)
    atomic(dest / 'result.json', proof)
    print(json.dumps(proof, ensure_ascii=False))


@contextmanager
def writer():
    if os.environ.get('ATLAS_CYCLE') == '1':
        yield
    else:
        with (STATE / 'scan.lock').open('a+b') as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            yield


def main(action, *args):
    if action == 'restore':
        return restore(*args)
    with writer():
        if action == 'backup':
            return backup()
        check(action in ('guard', 'check'), 'Неизвестный режим')
        with closing(sqlite3.connect((STATE / 'ledger.db').as_uri() + '?mode=rw', uri=True, timeout=15)) as db:
            if action == 'check':
                integrity(db)
            print(json.dumps(audit(db, STORE, enroll=action == 'guard',
                                   full=action == 'check', complete=action == 'check')))


if __name__ == '__main__':
    main(*sys.argv[1:])
