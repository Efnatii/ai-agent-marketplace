"""SQLite container v2. Revisions and completed builds are append-only.

Writing a revision never mutates a parent, a stored proof or a stored circuit.
A hash detects inconsistent local edits. It is not an electronic signature.
"""
from __future__ import annotations
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from collections.abc import Mapping
import base64
import sqlite3
import zlib
import uuid

from . import APP_ID, FORMAT
from .common import canonical, digest, ensure, integer, loads, now, pathof, stem

SCHEMA = """
CREATE TABLE project (
    uid TEXT PRIMARY KEY, title TEXT NOT NULL, created TEXT NOT NULL,
    stamp TEXT NOT NULL
) STRICT;
CREATE TABLE revision (
    id INTEGER PRIMARY KEY,
    parent INTEGER REFERENCES revision(id),
    intent TEXT NOT NULL, note TEXT NOT NULL, at TEXT NOT NULL,
    fingerprint TEXT NOT NULL UNIQUE
) STRICT;
CREATE TABLE memo (
    key TEXT PRIMARY KEY, role TEXT NOT NULL,
    value TEXT NOT NULL, checksum TEXT NOT NULL
) STRICT;
CREATE TABLE build (
    id INTEGER PRIMARY KEY, rev INTEGER NOT NULL REFERENCES revision(id),
    engine TEXT NOT NULL, summary TEXT NOT NULL, at TEXT NOT NULL,
    identity TEXT NOT NULL
) STRICT;
CREATE TABLE dependency (
    build INTEGER NOT NULL REFERENCES build(id),
    stage TEXT NOT NULL, key TEXT NOT NULL REFERENCES memo(key),
    reused INTEGER NOT NULL, PRIMARY KEY(build,stage)
) STRICT;
CREATE TABLE binding (
    build INTEGER NOT NULL REFERENCES build(id),
    requirement TEXT NOT NULL, result TEXT NOT NULL,
    PRIMARY KEY(build,requirement)
) STRICT;
CREATE TABLE attempt (
    token TEXT PRIMARY KEY, revision INTEGER NOT NULL REFERENCES revision(id),
    started TEXT NOT NULL, finished TEXT, state TEXT NOT NULL,
    progress TEXT NOT NULL, build INTEGER REFERENCES build(id)
) STRICT;
"""

TABLES = frozenset(['project','revision','memo','build','dependency','binding','attempt'])
V1 = frozenset(['base','revision','memo','build','dependency','binding'])


def _open(file,write):
    db = sqlite3.connect(file.as_uri()+('?mode=rw' if write else '?mode=ro'),
                         uri=True, timeout=60 if write else 30, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA trusted_schema=OFF')
    db.execute('PRAGMA foreign_keys=ON')
    if not write:
        db.execute('PRAGMA query_only=ON')
    return db


def version(db):
    return db.execute('PRAGMA user_version').fetchone()[0]


def schema_check(db,write=False):
    ensure(db.execute('PRAGMA application_id').fetchone()[0]==APP_ID,'Это не файл .my_e3')
    v=version(db)
    ensure(v in (1,FORMAT),'Версия проекта не поддерживается')
    ensure(v==FORMAT or not write,'Формат 1 доступен для чтения. Импортируйте редакцию в новый проект.')
    objs=db.execute("SELECT type,name,sql FROM sqlite_schema WHERE type!='index'").fetchall()
    ensure(all(t=='table' and sql and 'VIRTUAL TABLE' not in sql.upper() for t,_,sql in objs)
           and {r['name'] for r in objs}==(V1 if v==1 else TABLES),'Структура файла изменена')
    if v==FORMAT:
        expect={st.strip() for st in SCHEMA.split(';') if st.strip()}
        ensure({r['sql'].strip() for r in objs}==expect,'Структура таблиц не совпадает с форматом MY E3')
    return v


_snapshot=ContextVar('my_e3_snapshot',default=None)


@contextmanager
def snapshot(name):
    """Reuse only while the same read transaction is pinned to one request.

    No open transaction or trust in a filename, clock or size survives the
    request. Writes and cold verification deliberately use fresh connections.
    """
    with opened(name) as conn:
        token=_snapshot.set(dict(path=pathof(name),db=conn,checked=False,rows={}))
        try:
            yield conn
        finally:
            _snapshot.reset(token)


def release_read(name):
    """The immutable bytes have been fetched. Do not retain a lock during export.

    A read past this point is an error. Reacquiring in the same request could
    silently combine two generations when a publisher commits a new build.
    """
    s=_snapshot.get()
    if s and s['path']==pathof(name) and not s.get('released'):
        s['db'].rollback()
        s['released']=True
        s['rows'].clear()


@contextmanager
def opened(name,write=False):
    file=pathof(name)
    current=_snapshot.get()
    if current and current['path']==file:
        ensure(not write,'Нельзя изменять проект внутри операции чтения')
        ensure(not current.get('released'),'Чтение проекта завершено. Откройте новую операцию.')
        yield current['db']
        return
    ensure(file.is_file(),'Проект не найден. Проверьте имя в списке проектов.')
    db=_open(file,write)
    try:
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        schema_check(db,write)
        yield db
        if write:
            db.commit()
    finally:
        db.close()


def integrity(db):
    scoped=_snapshot.get()
    pinned=scoped is not None and scoped['db'] is db
    if pinned and scoped['checked']:return
    ensure([r[0] for r in db.execute('PRAGMA integrity_check')]==['ok']
           and db.execute('PRAGMA foreign_key_check').fetchone() is None,
           'Не пройдена проверка SQLite и внешних ключей')
    if pinned:scoped['checked']=True


def meta(db):
    rows=db.execute('SELECT uid,title,created,stamp FROM project LIMIT 2').fetchall()
    ensure(len(rows)==1,'Требуется ровно один паспорт проекта')
    uid,title,at,h=rows[0]
    ensure(digest([uid,title,at])==h,'Изменён паспорт проекта')
    return dict(uid=uid,title=title,created=at)


def latest(db):
    return db.execute('SELECT max(id) FROM revision').fetchone()[0]


def revision(db,rev=None):
    uid=meta(db)['uid']
    if rev is None:
        rev=latest(db)
    integer(rev)
    scoped=_snapshot.get()
    cache=scoped['rows'] if scoped and scoped['db'] is db else None
    if cache is not None and rev in cache:return deepcopy(cache[rev])
    row=None
    cursor=rev
    chain=[]
    while cursor is not None:
        r=db.execute('SELECT * FROM revision WHERE id=?',(cursor,)).fetchone()
        ensure(r is not None,'Редакция не найдена')
        ensure(r['parent'] is None or 0<r['parent']<cursor,'Цикл истории проекта')
        ensure((r['id']==1)==(r['parent'] is None),'Нарушена цепочка редакций')
        chain.append(r)
        cursor=r['parent']
    prev=None
    for q in reversed(chain):
        check=digest([uid,q['id'],q['parent'],prev,q['intent'],q['note'],q['at']])
        ensure(q['fingerprint']==check,'Внешнее изменение редакции '+str(q['id']))
        prev=check
        row=dict(q)
    row['intent']=loads(row['intent'])
    if cache is not None:cache[rev]=deepcopy(row)
    return row


def append(db,parent,intent,note,*,branch=False):
    """Optimistic concurrency. An old parent must be chosen explicitly as a branch."""
    uid=meta(db)['uid']
    last=latest(db)
    ensure(branch or parent==last,'Редакция изменилась. Прочитайте её или явно создайте ответвление.')
    if parent is not None:
        prior=revision(db,parent)
        prev=prior['fingerprint']
        ensure(intent!=prior['intent'],'Входы не изменились. Используйте имеющуюся редакцию.')
    else:
        ensure(last is None,'У проекта уже есть основание')
        prev=None
    j=(last or 0)+1
    at=now()
    blob=canonical(intent)
    ensure(len(blob.encode('utf-8'))<=8_388_608,'Слишком большое задание для одной редакции')
    stamp=digest([uid,j,parent,prev,blob,note,at])
    db.execute('INSERT INTO revision VALUES(?,?,?,?,?,?)',(j,parent,blob,note,at,stamp))
    return dict(revision=j,parent=parent,fingerprint=stamp)


def create(name,intent,*,uid=None,note='Исходная редакция'):
    uid=uid or uuid.uuid4().hex
    p=pathof(name)
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('xb'):
        pass
    try:
        db=_open(p,True)
        try:
            db.executescript(f'BEGIN IMMEDIATE;\nPRAGMA application_id={APP_ID};\nPRAGMA user_version={FORMAT};\n'+SCHEMA)
            at=now()
            title=stem(name)
            db.execute('INSERT INTO project VALUES(?,?,?,?)',(uid,title,at,digest([uid,title,at])))
            created=append(db,None,intent,note)
            db.commit()
        finally:
            db.close()
        with opened(name) as db:
            integrity(db)
            ensure(revision(db,1)['fingerprint']==created['fingerprint'],'Ошибка чтения сохранённой редакции')
    except BaseException:
        if p.is_file() and not p.is_symlink() and p.stat().st_nlink==1:
            p.unlink()
        raise
    return dict(name=p.name,path=str(p),uid=uid,**created)


def cache_get(db,key,stage=None):
    q=db.execute('SELECT * FROM memo WHERE key=?',(key,)).fetchone()
    if q is None:
        return None
    ensure(stage is None or stage==q['role'],'Подмена этапа расчёта')
    ensure(q['checksum']==digest([key,q['role'],q['value']]),'Повреждён результат '+q['role'])
    return _decode(q['value'])


def _decode(raw):
    if raw.startswith('z:'):
        z=zlib.decompressobj()
        raw=z.decompress(base64.b64decode(raw[2:],validate=True),64*1024*1024)
        ensure(z.eof and not z.unused_data,'Некорректный или слишком большой расчётный пакет')
    return loads(raw)


def _encode(obj):
    raw=canonical(obj)
    if len(raw)>8192:
        raw='z:'+base64.b64encode(zlib.compress(raw.encode(),level=3)).decode('ascii')
    return raw


def cache_put(db,key,stage,obj):
    raw=_encode(obj)
    expected=digest([key,stage,raw])
    db.execute('INSERT OR IGNORE INTO memo VALUES(?,?,?,?)',(key,stage,raw,expected))
    ensure(db.execute('SELECT checksum FROM memo WHERE key=?',(key,)).fetchone()[0]==expected,
           'Ключ совпал при разных результатах этапа '+stage)
    ensure(canonical(cache_get(db,key,stage))==canonical(obj),'Ошибка чтения сохранённых данных')


def prepared_memo(key,stage,raw):
    """Finish compression, size checks and content validation before the write lock."""
    _decode(raw)
    return key,stage,raw,digest([key,stage,raw])


def save_memo(db,prepared):
    """A byte-identical record was already decoded outside the transaction."""
    key,stage,raw,stamp=prepared
    inserted=db.execute('INSERT OR IGNORE INTO memo VALUES(?,?,?,?)',prepared).rowcount
    saved=db.execute('SELECT role,value,checksum FROM memo WHERE key=?',(key,)).fetchone()
    ensure(saved and saved[0]==stage,'Подмена этапа расчёта '+stage)
    if saved[1]==raw:
        ensure(saved[2]==stamp,'Повреждён результат '+stage)
    else:
        # The same JSON can be compressed differently on other platforms.
        ensure(not inserted and canonical(cache_get(db,key,stage))==canonical(_decode(raw)),
               'Ключ совпал при разных результатах этапа '+stage)
    return not inserted


def _identity(rev_stamp,engine,summary,proof,deps):
    return digest([rev_stamp,engine,summary,proof,deps])


def store_build(db,rev,engine,summary,proof,deps):
    """deps maps a stage to [input key, reused]. Proof and dependencies are protected."""
    row=revision(db,rev)
    stamp=_identity(row['fingerprint'],engine,summary,proof,deps)
    i=db.execute('INSERT INTO build(rev,engine,summary,at,identity) VALUES(?,?,?,?,?)',
                 (rev,engine,canonical(summary),now(),stamp)).lastrowid
    db.executemany('INSERT INTO dependency VALUES(?,?,?,?)',
                   [(i,k,v[0],int(v[1]))for k,v in deps.items()])
    db.executemany('INSERT INTO binding VALUES(?,?,?)',[(i,k,canonical(v))for k,v in proof.items()])
    return i


class VerifiedResults(Mapping):
    """Verify the entire binding now and decode individual results on demand.

    Hold immutable strings from one local SQLite snapshot, not an open connection.
    Read queries stay independent of the size of the decoded event histories.
    """
    def __init__(self,db,deps):
        self.raw={}
        self.decoded={}
        for name,(key,_) in deps.items():
            record=db.execute('SELECT role,value,checksum FROM memo WHERE key=?',(key,)).fetchone()
            ensure(record is not None,'Отсутствуют результаты этапа '+name)
            ensure(record[0]==name,'Подмена этапа расчёта')
            ensure(record[2]==digest([key,name,record[1]]),'Повреждён результат '+name)
            self.raw[name]=record[1]

    def __iter__(self):return iter(self.raw)

    def __len__(self):return len(self.raw)

    def __getitem__(self,key):
        if key not in self.decoded:
            self.decoded[key]=_decode(self.raw[key])
        return self.decoded[key]


def build(db,build_id=None,rev=None,*,metadata_only=False,selective=False):
    if build_id is None:
        rev=integer(rev) if rev is not None else latest(db)
        row=db.execute('SELECT * FROM build WHERE rev=? ORDER BY id DESC LIMIT 1',(rev,)).fetchone()
    else:
        row=db.execute('SELECT * FROM build WHERE id=?',(integer(build_id),)).fetchone()
    ensure(row is not None,'Нет завершённой сборки. Для просмотра истории задайте build_id.')
    i=row['id']
    req={r[0]:loads(r[1]) for r in db.execute(
        'SELECT requirement,result FROM binding WHERE build=? ORDER BY requirement',(i,))}
    deps={r[0]:[r[1],bool(r[2])] for r in db.execute(
        'SELECT stage,key,reused FROM dependency WHERE build=? ORDER BY stage',(i,))}
    r=revision(db,row['rev'])
    summary=loads(row['summary'])
    expected=_identity(r['fingerprint'],row['engine'],summary,req,deps)
    ensure(expected==row['identity'],'Нарушены связи сборки и оснований')
    blobs={} if metadata_only else VerifiedResults(db,deps)
    if not selective:
        blobs=dict(blobs)
        ensure(all(v is not None for v in blobs.values()),'Отсутствуют результаты одного из этапов')
    return dict(build=i,revision=row['rev'],editor=r,identity=expected,engine=row['engine'],
                summary=summary,proof=req,deps=deps,results=blobs,at=row['at'])


def cold_status(db,build,revision):
    """Diagnostic only. A receipt cannot authenticate a calculation by itself."""
    if build is None:return None
    for s,linked,raw in db.execute(
            'SELECT state,build,progress FROM attempt WHERE revision=? AND (build IS NULL OR build=?) ORDER BY rowid DESC',
            (revision,build)):
        p=loads(raw)
        if p.get('operation')=='verify':
            if s=='complete' and linked==build and p.get('outcome',{}).get('replay') is True:return True
            continue
        if s=='complete' and linked==build:return True
        if p.get('saved_build')==build:return False
    return None


def start(db,rev,progress):
    revision(db,rev)
    token=uuid.uuid4().hex
    db.execute('INSERT INTO attempt VALUES(?,?,?,NULL,?,?,NULL)',
               (token,rev,now(),'running',canonical(progress)))
    return token


def update(db,token,progress,state='running',result=None):
    at=None if state=='running' else now()
    cur=db.execute("UPDATE attempt SET progress=?,state=?,finished=?,build=? WHERE token=? AND state='running'",
                   (canonical(progress),state,at,result,token))
    ensure(cur.rowcount==1,'Испытание уже завершено')


def status(db,token=None):
    if token is None:
        r=db.execute('SELECT * FROM attempt ORDER BY rowid DESC LIMIT 1').fetchone()
    else:
        r=db.execute('SELECT * FROM attempt WHERE token=?',(token,)).fetchone()
    ensure(r is not None,'Нет запуска с таким номером')
    return dict(dict(r),progress=loads(r['progress']))
