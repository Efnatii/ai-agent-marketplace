"""Однократная обработка очереди Task. Обмен с клиентом только через файлы."""
import ctypes
import hashlib
import json
import msvcrt
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

CONFIG = Path(__file__).resolve().parent
HOME, VAULT, INBOX, WORK = (Path(os.environ['ATLAS_' + name]).resolve()
                            for name in ('RUNTIME', 'DESTINATION', 'SPOOL', 'WORK'))
FILES = VAULT / 'Файлы'
ARCHIVES = FILES / 'Тикеты'
ORIGINALS = FILES / 'Версии'
POLICY = json.loads((CONFIG / 'policy.json').read_text('utf-8-sig'))
CFG = dict(maxBytes=268435456, maxFiles=128, interruptModels=True, allowUrgent=True,
           maxWorkers=3, reserveMiB=3072, workerMiB=1024)
CFG.update({k: v for k, v in POLICY.get('tickets', {}).items() if k in CFG})
LEVEL = ('background', 'normal', 'high', 'urgent')
NAME = re.compile(r'(background|normal|high|urgent)__([a-f0-9]{32})\.ticket')
TAG = re.compile(r'(данные|проект|набор|образец|правило|метка|связь|ветка|навык|источник)__'
                 r'([A-Za-zА-Яа-яЁё0-9-]{1,24})__([A-Za-zА-Яа-яЁё0-9-]{1,36})__'
                 r'([A-Za-zА-Яа-яЁё0-9+-]{1,36})\.([a-zа-яё0-9]{1,16})')
STAMP = '%Y%m%dT%H%M%S%fZ'
MAX_MANIFEST = 262144
CHUNK = 1024 * 1024


def now():
    return datetime.now(UTC).isoformat(timespec='microseconds').replace('+00:00', 'Z')


def step(name, n=0, priority=1, request=''):
    env = dict(os.environ, ATLAS_CYCLE='1', ATLAS_PRIORITY=str(priority), ATLAS_REQUEST=request or '',
               ATLAS_RECEIPT=str(n), ATLAS_STATE=WORK.as_posix(), ATLAS_STORE=VAULT.as_posix(),
               ATLAS_QUEUE=INBOX.as_posix())
    # Подпроцесс модели использует stdout для её ответа.
    return subprocess.run([HOME / 'bin/task.exe', '--taskfile', CONFIG / 'Taskfile.yml',
                           '_phase', 'STEP=' + name, 'N=' + str(int(n))], env=env, cwd=WORK,
                          stdin=subprocess.DEVNULL, stdout=sys.stderr, check=True)


def journal(db, req, event, n=None, detail=None):
    db.execute('INSERT INTO ticket_events(request,event,at,receipt,detail) VALUES(?,?,?,?,?)',
               (req, event, now(), n, detail))


def mark(db, req, stage, n=None, detail=None):
    with db:
        if req:
            db.execute('UPDATE tickets SET stage=?,updated=? WHERE request=?', (stage, now(), req))
        journal(db, req, stage, n, detail)


def capacity():
    # MEMORYSTATUSEX. Оставляем память основной работе и ядра для распознавания.
    class Memory(ctypes.Structure):
        _fields_ = [('length', ctypes.c_uint32), ('load', ctypes.c_uint32),
                    ('physical', ctypes.c_uint64), ('available', ctypes.c_uint64), ('remaining', ctypes.c_uint64 * 5)]

    memory = Memory()
    memory.length = ctypes.sizeof(memory)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        return 1
    budget = (memory.available // CHUNK - CFG['reserveMiB']) // CFG['workerMiB']
    return max(1, min(CFG['maxWorkers'], (os.cpu_count() or 1) // 2, budget))


def publication():
    try:
        data = json.loads((WORK / 'status.json').read_text('utf-8-sig'))
    except (OSError, ValueError):
        return None
    keys = ('items', 'indexed', 'pending', 'review', 'damaged', 'ai_error', 'ai_sections',
            'office_pending', 'preview_pending', 'vector_pending', 'vector_links', 'objects', 'edges')
    if isinstance(data, dict) and isinstance(data.get('utc'), str):
        result = dict(utc=data['utc'], **{k: data[k] for k in keys if type(data.get(k)) is int})
        if isinstance(data.get('catalog'), str) and re.fullmatch(r'[a-f0-9]{64}', data['catalog']):
            result['catalog'] = data['catalog']
        return result


def publish(db):
    step('publish')
    # Отдельная отметка для открытых результатов, только после фиксации каталога.
    with db:
        db.execute("""INSERT INTO ticket_events(request,event,at)
                      SELECT t.request,'published',? FROM tickets t
                      WHERE t.stage IN ('done','review') AND t.kind<>'sealed'
                      AND NOT EXISTS(SELECT 1 FROM ticket_events x WHERE x.request=t.request AND x.event='published')""", (now(),))
    report(db)



def report(db):
    # Только квитанции. Тексты, внутренние пути и содержимое входящих здесь отсутствуют.
    out = VAULT / 'Библиотека/Тикеты.json'
    items = {r['request']: dict(id=r['request'], stamp=r['stamp'], priority=LEVEL[r['priority']],
                                stage=r['stage'], updated=r['updated'], sealed=r['kind']=='sealed', history=[])
             for r in db.execute('SELECT * FROM tickets ORDER BY rowid')}
    for req, at, reason in db.execute("SELECT request,at,detail FROM ticket_events WHERE event='invalid' AND request IS NOT NULL ORDER BY id"):
        items.setdefault(req, dict(id=req, stage='invalid', updated=at, reason=reason, history=[]))
    for req, event, at in db.execute('SELECT request,event,at FROM ticket_events WHERE request IS NOT NULL ORDER BY id'):
        if req in items:
            items[req]['history'].append(dict(event=event, at=at))
    # Ошибки без распознаваемого номера тоже попадают в журнал. Пароли и имена не передаются.
    rejects = [dict(at=at, reason=detail) for at, detail in db.execute(
        "SELECT at,detail FROM ticket_events WHERE request IS NULL AND event='invalid' ORDER BY id")]
    raw = json.dumps(dict(v=1, enabled=True, sealed=True, batch=POLICY.get('changes', {}).get('batch', True) is True,
                          **CFG, workers=capacity(), publication=publication(),
                          items=list(items.values()), rejected=rejects),
                     ensure_ascii=False, separators=(',', ':')).encode()
    if out.is_file() and out.read_bytes() == raw:
        return
    with tempfile.NamedTemporaryFile(dir=out.parent, delete=False, suffix='.part') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(f.name, out)
    finally:
        Path(f.name).unlink(missing_ok=True)


class Invalid(Exception):
    pass


def check(condition, reason='format'):
    if not condition:
        raise Invalid(reason)


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), 'duplicate-key')
    return result


def digest(file):
    with file.open('rb') as raw:
        return hashlib.file_digest(raw, 'sha256').hexdigest()


def copy_part(src, dst, size):
    hasher = hashlib.sha256()
    with dst.open('xb') as out:
        while data := src.read(min(size + 1, CHUNK)):
            size -= len(data)
            check(size >= 0, 'size')
            hasher.update(data)
            out.write(data)
        check(size == 0, 'size')
        out.flush()
        os.fsync(out.fileno())
    return hasher.hexdigest()


def verify(archive, req, priority, tmp):
    # Имена из ZIP никогда не становятся путями назначения.
    check(archive.stat().st_size <= CFG['maxBytes'] + 2 * CHUNK, 'size')
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        check(2 <= len(infos) <= CFG['maxFiles'] + 1, 'count')
        names = {f.filename for f in infos}
        check(len(names) == len(infos) and 'ticket.json' in names, 'directory')
        for f in infos:
            check(f.filename == f.orig_filename and f.flag_bits & 1 == 0 and
                  f.compress_type in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED) and
                  stat.S_IFMT(f.external_attr >> 16) in (0, stat.S_IFREG) and
                  not f.is_dir() and not f.external_attr & 0x10, 'entry')
        check(z.getinfo('ticket.json').file_size <= MAX_MANIFEST, 'manifest')
        doc = json.loads(z.read('ticket.json').decode('utf-8-sig'), object_pairs_hook=unique)
        check(isinstance(doc, dict) and doc.get('v') == 1 and doc.get('id') == req and
              doc.get('priority') == LEVEL[priority] and doc.get('kind') in ('intake', 'change', 'batch', 'sealed'), 'header')
        items = doc.get('entries')
        if doc['kind'] == 'sealed':
            # Не разрешаем добавлять открытые имена, подписи или метки в закрытую заявку.
            check(names == {'ticket.json', 'sealed.age'} and len(infos) == 2 and
                  isinstance(items, list) and len(items) == 1 and isinstance(items[0], dict) and
                  set(doc) == {'v', 'id', 'kind', 'priority', 'created', 'entries'} and
                  isinstance(doc['created'], str) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z', doc['created']),
                  'sealed')
            entry = items[0]
            size = z.getinfo('sealed.age').file_size
            check(set(entry) == {'path', 'sha256', 'bytes'} and entry['path'] == 'sealed.age', 'sealed')
            check(type(entry['bytes']) is int and 100 < size == entry['bytes'] <= CFG['maxBytes'], 'size')
            dest = tmp / '0'
            with z.open('sealed.age') as src:
                check(copy_part(src, dest, size) == entry['sha256'], 'digest')
            with dest.open('rb') as src:
                check(src.readline(64) == b'age-encryption.org/v1\n' and src.read(3) == b'-> ', 'sealed')
            # Ключа получателя на сервере нет. Проверены только контейнер и целостность переданных байтов.
            return doc
        change = doc['kind'] == 'change'
        group = doc['kind'] == 'batch'
        children, objects = set(), set()
        check(not group or POLICY.get('changes', {}).get('batch', True) is True, 'batch-disabled')
        check(isinstance(items, list) and len(items) + 1 == len(names) and (change or group or len(items) == 1), 'count')
        names.remove('ticket.json')
        total, labels, assets = 0, set(), set()
        for i, item in enumerate(items):
            check(isinstance(item, dict))
            body = group or change and i == len(items) - 1
            path = f'change-{i+1:04d}.atlas' if group else 'change.atlas' if body else f'file-{i+1:04d}.dat'
            check(item.get('path') == path and path in names, 'path')
            names.remove(path)
            label = item.get('label')
            m = TAG.fullmatch(label) if isinstance(label, str) else None
            check(m and label.casefold() not in labels, 'label')
            labels.add(label.casefold())
            kind, scope, key, tag, ext = m.groups()
            check(ext not in ('age', 'part', 'tmp', 'crdownload', 'ticket') and
                  body == (kind == 'ветка' and ext == 'atlas'), 'extension')
            size = z.getinfo(path).file_size
            total += size
            check(total <= CFG['maxBytes'] and type(item.get('bytes')) is int and size == item['bytes'], 'size')
            dest = tmp / str(i)
            with z.open(path) as src:
                sha = copy_part(src, dest, size)
            check(sha == item.get('sha256'), 'digest')
            if body:
                check((group or tag == req) and size <= min(POLICY.get('changes', {}).get('maxBytes', 16777216), POLICY['maxExtractionBytes']), 'change')
                data = json.loads(dest.read_text('utf-8-sig'), object_pairs_hook=unique)
                check(isinstance(data, dict) and data.get('id') == tag and data.get('scope') == scope and
                      data.get('object') == key and data.get('v') == 1 and
                      data.get('op') in ('add', 'edit', 'delete') and isinstance(data.get('assets'), list), 'change')
                if group:
                    check(re.fullmatch('[a-f0-9]{32}', tag) and tag not in children and tag != req and
                          key.casefold() not in objects and scope == items[0]['label'].split('__')[1] and
                          data['op'] == 'edit' and data.get('batch') == req and isinstance(data.get('base'), str),
                          'batch')
                    children.add(tag)
                    objects.add(key.casefold())
                check(isinstance(data.get('title'), str) and 0 < len(data['title'].strip()) <= 160 and
                      not any(c in data['title'] for c in '\n\r\0') and isinstance(data.get('markdown'), str)
                      and '\0' not in data['markdown'] and isinstance(data.get('tags', []), list)
                      and isinstance(data.get('links', []), list), 'change')
                check(data['op'] == 'delete' or data['markdown'].strip(), 'change')
                check(all(isinstance(x, str) and re.fullmatch('[a-f0-9]{64}', x) for x in data['assets']), 'assets')
                declared = set(data['assets'])
                check(assets.issubset(declared) and (data['op'] == 'edit' or assets == declared)
                      and (data['op'] != 'delete' or not assets)
                      and (group or all(t['label'].split('__')[1] == scope for t in items[:-1])), 'assets')
            elif change:
                check(kind == 'данные' and tag == req and key == 'файл-' + sha[:18] and sha not in assets, 'assets')
                assets.add(sha)
        check(not names, 'directory')
    return doc


def install(source, dest, sha):
    if dest.parent.resolve() != dest.parent or dest.resolve() != dest:
        raise OSError('Путь установки выходит за пределы хранилища')
    if dest.exists():
        if not dest.is_file() or dest.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or digest(dest) != sha:
            raise OSError('Несовпадение контрольной суммы сохранённой версии')
    else:
        source.rename(dest)
    dest.chmod(stat.S_IREAD)


def register(db, archive, sha, req, priority, stamp, tmp, doc):
    sealed = doc['kind'] == 'sealed'
    names = [] if sealed else [stamp + '__' + item['sha256'] + '__' + item['label'] for item in doc['entries']]
    saved = ARCHIVES / f'{stamp}__{LEVEL[priority]}__{req}__{sha}.ticket'
    if not db.execute('SELECT 1 FROM tickets WHERE request=?', (req,)).fetchone():
        install(archive, saved, sha)
        with db:
            db.execute("INSERT INTO tickets VALUES(?,?,?,?,?,'staging',?)",
                       (req, sha, stamp, priority, doc['kind'], now()))
            db.executemany('INSERT INTO ticket_files VALUES(?,?,?)', [(name, req, i) for i, name in enumerate(names)])
            journal(db, req, 'verified')
    if sealed:
        content = doc['entries'][0]
        directory = FILES / 'Закрыто'
        directory.mkdir(exist_ok=True)
        install(tmp / '0', directory / (content['sha256'] + '.age'), content['sha256'])
        with db:
            db.execute('INSERT OR IGNORE INTO sealed_payloads VALUES(?,?,?)',
                       (req, content['sha256'], content['bytes']))
        mark(db, req, 'done')
        return
    for i, name in enumerate(names):
        install(tmp / str(i), ORIGINALS / name, doc['entries'][i]['sha256'])
    mark(db, req, 'queued')


def recover(db):
    # После сбоя продолжаем только по ранее проверенному архиву с той же суммой.
    known = dict(db.execute('SELECT request,stage FROM tickets'))
    for saved in sorted(ARCHIVES.glob('*.ticket')):
        m = re.fullmatch(r'([0-9]{8}T[0-9]{12}Z)__(background|normal|high|urgent)__([a-f0-9]{32})__([a-f0-9]{64})\.ticket', saved.name)
        if not m:
            continue
        stamp, level, req, sha = m.groups()
        if known.get(req, 'staging') != 'staging':
            continue
        priority = LEVEL.index(level)
        check(digest(saved) == sha, 'archive')
        with tempfile.TemporaryDirectory(dir=ARCHIVES) as folder:
            tmp = Path(folder)
            doc = verify(saved, req, priority, tmp)
            register(db, saved, sha, req, priority, stamp, tmp, doc)


def consume(db, original):
    # Захват по имени на том же томе. Неполные .part не входят в выборку.
    name = original.name.removeprefix('.claimed-')
    m = NAME.fullmatch(name)
    req, priority = (m[2], LEVEL.index(m[1])) if m else (None, 1)
    file = INBOX / ('.claimed-' + name) if m else original
    if file != original:
        original.rename(file)
    if file.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or not file.is_file():
        raise OSError('Ссылка в очереди')
    if file.stat().st_size > CFG['maxBytes'] + 2 * CHUNK:
        # Исключаем лишнюю копию на томе архива. Оригинал остаётся для разбора на томе очереди.
        rejected = INBOX / 'На проверку'
        rejected.mkdir(exist_ok=True)
        if rejected.resolve() != rejected or rejected.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError('Проверьте папку для отклонённых файлов')
        sha = digest(file)
        with db:
            db.execute('INSERT OR IGNORE INTO ticket_errors VALUES(?,?,?,?)', (sha, req, now(), 'size'))
            journal(db, req, 'invalid', detail='size')
        name = sha + '__' + datetime.now(UTC).strftime(STAMP) + '.oversize'
        file.rename(rejected / name)
        return False
    accepted = False
    with tempfile.TemporaryDirectory(dir=ARCHIVES) as folder:
        tmp = Path(folder)
        archive = tmp / 'source'
        with file.open('rb') as src:
            sha = copy_part(src, archive, os.fstat(src.fileno()).st_size)
        try:
            check(m is not None, 'filename')
            existing = db.execute('SELECT digest FROM tickets WHERE request=?', (req,)).fetchone()
            if existing:
                check(sha == existing[0], 'collision')
                with db:
                    journal(db, req, 'duplicate')
            else:
                check(priority != 3 or CFG['allowUrgent'], 'urgent-disabled')
                doc = verify(archive, req, priority, tmp)
                check(not db.execute('SELECT 1 FROM changes WHERE request=?', (req,)).fetchone(), 'collision')
                clock = datetime.now(UTC)
                last = db.execute('SELECT max(stamp) FROM tickets').fetchone()[0]
                if last and last >= clock.strftime(STAMP):
                    clock = datetime.strptime(last, STAMP) + timedelta(microseconds=1)
                register(db, archive, sha, req, priority, clock.strftime(STAMP), tmp, doc)
                accepted = True
        except (Invalid, zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, UnicodeError,
                ValueError, RecursionError, NotImplementedError, zlib.error) as exc:
            reason = str(exc) if isinstance(exc, Invalid) else 'archive'
            install(archive, FILES / 'На проверку' / (sha + '.ticket'), sha)
            with db:
                db.execute('INSERT OR IGNORE INTO ticket_errors VALUES(?,?,?,?)', (sha, req, now(), reason))
                journal(db, req, 'collision' if reason == 'collision' else 'invalid', detail=reason)
        if digest(file) != sha:
            raise OSError('Файл изменился при приёме')
        file.unlink()
    return accepted


def pending(urgent_only=False):
    rows = []
    candidates = (f for pattern in ('urgent__*.ticket', '.claimed-urgent__*.ticket')
                  for f in INBOX.glob(pattern)) if urgent_only else INBOX.glob('*.ticket')
    for f in candidates:
        try:
            info = f.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            continue
        name = f.name.removeprefix('.claimed-')
        m = NAME.fullmatch(name)
        priority = LEVEL.index(m[1]) if m else 1
        if not urgent_only or priority == 3:
            # Сначала заканчиваем предыдущий захват с тем же ID. Свежая
            # копия с более старым mtime не должна затереть .claimed-.
            rows.append((-priority, f.name == name, info.st_mtime_ns, f))
    return [row[-1] for row in sorted(rows)]


def collect(db, urgent_only=False):
    changed = dirty = False
    for f in pending(urgent_only):
        dirty = True
        changed |= consume(db, f)
        if not urgent_only and not f.name.removeprefix('.claimed-').startswith('urgent__') and pending(True):
            break
    if changed:
        step('register')
    if dirty:
        report(db)
    return changed


def finish(db):
    for row in db.execute("""SELECT t.request, count(*) total, count(r.id) found,
         sum(r.status='queued') waiting, sum(r.status IN ('review','damaged')) review
         FROM tickets t JOIN ticket_files f ON t.request=f.request LEFT JOIN receipts r ON r.file=f.file
         WHERE t.stage NOT IN ('done','review','staging') GROUP BY t.request""").fetchall():
        if row['found'] == row['total'] and not row['waiting']:
            mark(db, row['request'], 'review' if row['review'] else 'done')


def batch(db, failed, urgent_only):
    jobs = db.execute("""SELECT q.*,r.route,r.family,r.item FROM ticket_queue q JOIN receipts r ON q.id=r.id
                         WHERE q.priority>=? ORDER BY q.priority DESC,q.received,q.seq,q.id""",
                      (3 if urgent_only else 0,))
    chosen, keys, limit = [], set(), capacity()
    for job in jobs:
        if (job['request'] or job['id']) in failed:
            continue
        key = job['family'], job['item']
        separate = (job['priority'] == 3 or job['kind'] == 'ветка' or
                    job['route'] not in ('text', 'office', 'pdf', 'other'))
        if chosen and (separate or key in keys or job['priority'] != chosen[0]['priority']):
            break
        chosen.append(job)
        keys.add(key)
        if separate or len(chosen) >= limit:
            break
    jobs.close()
    return chosen


def process(db, tasks, failed):
    # Только проверка формата, извлечение и разбиение идут параллельно, каждое в своей work/N.
    # Решения о версиях, вывод модели и запись публикации идут в определённом порядке.
    parallel = len(tasks) > 1
    for job in tasks:
        mark(db, job['request'], 'running', job['id'], str(len(tasks)))
    if any(job['request'] for job in tasks):
        report(db)
    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        if parallel:
            futures = [pool.submit(step, 'prepare', j['id'], j['priority'], j['request']) for j in tasks]
        for i, job in enumerate(tasks):
            n, req, priority = job['id'], job['request'], job['priority']
            try:
                if parallel:
                    while not futures[i].done():
                        wait([futures[i]], timeout=0.35)
                        if pending(True):
                            pump(db, True)
                    futures[i].result()
                    with db:
                        journal(db, req, 'prepared', n)
                    if pending(True):
                        pump(db, True)
                    if req in failed:
                        continue
                group = req and db.execute("SELECT 1 FROM tickets WHERE request=? AND kind='batch'", (req,)).fetchone()
                if group:
                    step('branch', n, priority, req)
                else:
                    step('complete' if parallel else 'receive', n, priority, req)
                if db.execute('SELECT status FROM receipts WHERE id=?', (n,)).fetchone()[0] == 'queued':
                    raise RuntimeError('Задание не завершено')
            except (subprocess.CalledProcessError, RuntimeError):
                mark(db, req, 'retry', n)
                failed.add(req or n)
            finish(db)
            if req:
                report(db)



def pump(db, urgent_only=False):
    # Строгий приоритет, затем порядок регистрации и порядок файлов в одной заявке.
    urgent = False
    failed = set()
    while True:
        if collect(db, urgent_only) and not urgent_only and pending(True):
            continue
        tasks = batch(db, failed, urgent_only)
        job = tasks[0] if tasks else None
        if urgent and (not job or job['priority'] != 3):
            # Срочное решение публикуется до возобновления обычного расчёта.
            step('corpus')
            publish(db)
            urgent = False
            continue
        if not job:
            return
        urgent |= job['priority'] == 3
        process(db, tasks, failed)


def infer(db, variant, args):
    binary = {'vision': 'llama-mtmd-cli.exe', 'text': 'llama-completion.exe'}[variant]
    enabled = os.getenv('ATLAS_CYCLE') == '1' and CFG['interruptModels'] and CFG['allowUrgent']
    priority = int(os.getenv('ATLAS_PRIORITY', '1'))
    req = os.getenv('ATLAS_REQUEST') or None
    n = int(os.getenv('ATLAS_RECEIPT', '0'))
    while True:
        # В частичном ответе модели может не быть закрывающей скобки JSON.
        # До успешного завершения текущего фрагмента он не попадает в result-N.txt.
        with tempfile.TemporaryFile() as f:
            child = subprocess.Popen([HOME / 'bin/llama' / binary, *args], stdout=f, stdin=subprocess.DEVNULL)
            try:
                while child.poll() is None:
                    try:
                        child.wait(timeout=0.35)
                    except subprocess.TimeoutExpired:
                        if enabled and priority < 3 and collect(db, True):
                            # Только наш незавершённый процесс llama. Записи и резервирование не прерываются.
                            if child.poll() is None:
                                child.terminate()
                                child.wait()
                                mark(db, req, 'paused', n)
                                report(db)
                                try:
                                    pump(db, True)
                                finally:
                                    mark(db, req, 'resumed', n)
                                    report(db)
                                break
                else:
                    if child.returncode == 0:
                        f.seek(0)
                        shutil.copyfileobj(f, sys.stdout.buffer)
                    return child.returncode
            finally:
                if child.poll() is None:
                    child.terminate()
                    child.wait()


def verify_inventory():
    ledger = WORK / 'ledger.db'
    with closing(sqlite3.connect(ledger.as_uri() + '?mode=ro', uri=True, timeout=15)) as db:
        if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)] or db.execute('PRAGMA foreign_key_check').fetchone():
            raise RuntimeError('Нарушена целостность реестра')
        expected = {}
        if db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='tickets'").fetchone():
            for req, sha, stamp, level in db.execute('SELECT request,digest,stamp,priority FROM tickets'):
                expected[f'{stamp}__{LEVEL[level]}__{req}__{sha}.ticket'] = sha
        if db.execute("SELECT 1 FROM sqlite_schema WHERE name='sealed_payloads'").fetchone():
            for sha, size in db.execute('SELECT digest,bytes FROM sealed_payloads'):
                item = FILES / 'Закрыто' / (sha + '.age')
                if (item.resolve() != item or not item.is_file() or item.stat().st_size != size or digest(item) != sha):
                    raise RuntimeError('Нарушена целостность закрытого пакета')
        files = {p.name: p for p in ARCHIVES.glob('*.ticket')}
        extra = files.keys() - expected.keys()
        missing = expected.keys() - files.keys()
        broken = []
        for name in sorted(files.keys() & expected.keys()):
            f = files[name]
            info = f.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or digest(f) != expected[name]):
                broken.append(name)
        for label, names in [('нет в реестре', extra), ('отсутствует', missing), ('повреждён', broken)]:
            for name in sorted(names):
                print(label, name)
        if extra or missing or broken:
            raise RuntimeError('Требуется сверка архивов .ticket')
        print('OK SQLite, .ticket SHA-256:', len(expected))



def execute(db, action):
    step('prime')
    db.executescript((CONFIG / 'tickets.sql').read_text('utf-8-sig'))
    if action == 'profile':
        report(db)
        return
    ARCHIVES.mkdir(exist_ok=True)
    step('guard')
    recover(db)
    step('register')
    finish(db)
    pump(db, True)
    if any(p.is_file() and not p.is_symlink() and p.suffix.lower() not in ('.ticket', '.tmp', '.part', '.crdownload')
           and not p.name.startswith(('.', '~')) for p in INBOX.iterdir()):
        step('organize')
        step('register')
    pump(db)
    step('retry-ai')
    # Срочный приём при выводе страниц может пополнить очередь редакций.
    # Завершаем недостающие индексы до создания резервных копий.
    while True:
        latest = db.execute('SELECT max(id) FROM receipts').fetchone()[0]
        for phase in ('graph', 'editions', 'office-proof', 'versions', 'publish'):
            if pending(True):
                pump(db, True)
            if phase == 'publish':
                publish(db)
            else:
                step(phase)
        if db.execute('SELECT max(id) FROM receipts').fetchone()[0] == latest:
            break
    step('guard')
    for phase in ('snapshots', 'refresh', 'health'):
        if pending(True):
            pump(db, True)
        step(phase)
    if db.execute("SELECT 1 FROM receipts WHERE status='queued' LIMIT 1").fetchone():
        raise RuntimeError('Есть незавершённые разборы. Сохранены для повторной попытки.')


def main(action, *args):
    if not (type(CFG['maxBytes']) is int and 0 < CFG['maxBytes'] <= 2**40
            and type(CFG['maxFiles']) is int and 0 < CFG['maxFiles'] <= 512
            and type(CFG['maxWorkers']) is int and 1 <= CFG['maxWorkers'] <= 8
            and type(CFG['reserveMiB']) is int and CFG['reserveMiB'] >= 0
            and type(CFG['workerMiB']) is int and CFG['workerMiB'] >= 256
            and type(CFG['allowUrgent']) is bool and type(CFG['interruptModels']) is bool):
        raise ValueError('Недопустимые настройки tickets')
    if action == 'doctor':
        print('OK .ticket v1, ZIP, SQLite', sqlite3.sqlite_version)
        return 0
    if action == 'verify':
        verify_inventory()
        return 0
    if action not in ('profile', 'scan', 'model', 'checkpoint') or not all(x.is_dir() for x in (WORK, INBOX, ORIGINALS)):
        raise ValueError('Проверьте хранилище и очередь')
    if action == 'checkpoint':
        if os.getenv('ATLAS_CYCLE') == '1' and pending(True):
            with closing(connect()) as db:
                with db:
                    journal(db, None, 'checkpoint')
                pump(db, True)
        return 0
    if action == 'model':
        with closing(connect()) as db:
            return infer(db, args[0], args[1:])
    with (WORK / 'scan.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            sys.exit('Atlas scan already active for this ledger')
        with closing(connect()) as db:
            execute(db, action)
    return 0


def connect():
    db = sqlite3.connect(WORK / 'ledger.db', timeout=15)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
