"""SQLite storage for an explicitly named local .my_antislop file.

One file, append-only history, receipts distinct from content. The hash chain
detects accidental damage, not forgery by a person who controls the database.
"""
from __future__ import annotations
import contextlib
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import uuid

VERSION=1
APP=0x41534C50
BLOCK=1024*1024
ZERO="0"*64
NAME=re.compile(r"[\w][\w .()+-]{0,95}\Z",re.UNICODE)
HASH=re.compile(r"[a-f0-9]{64}\Z")
SECRET=re.compile(r"""(?i)(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|(?<![a-z0-9])(?:sk-(?:proj-)?|gh[pousr]_|github_pat_)[\w-]{18,}|bearer [\w.\-]{18,}|(?:api[_-]?key|password|пароль|access[_-]?token)["']?\s*[=:]\s*["']?[^\s"']{6,})""")
SCHEMA=(
 "CREATE TABLE meta (id TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL)",
 "CREATE TABLE events (seq INTEGER PRIMARY KEY, token TEXT NOT NULL UNIQUE, request TEXT NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL, previous TEXT NOT NULL, hash TEXT UNIQUE NOT NULL)",
 "CREATE TABLE payloads (id TEXT PRIMARY KEY NOT NULL, size INTEGER NOT NULL CHECK(size>=0), parts INTEGER NOT NULL CHECK(parts>=0))",
 "CREATE TABLE blocks (id TEXT NOT NULL REFERENCES payloads(id), n INTEGER NOT NULL CHECK(n>=0), size INTEGER NOT NULL CHECK(size>0), sha TEXT NOT NULL, body BLOB NOT NULL, PRIMARY KEY(id,n)) WITHOUT ROWID",
)
def need(b,text):
    if not b:raise ValueError(text)

def encode(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)

def sha(x):
    return hashlib.sha256(x.encode("utf8") if isinstance(x,str) else x).hexdigest()

def checktext(s,description="текст",size=1600):
    need(type(s) is str and s.strip() and len(s)<=size and not re.search("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]",s),"Некорректное поле · "+description+".")
    need(not SECRET.search(s),"Не сохраняй секреты, ключи или данные авторизации в деле.")
    return s

def key(x):
    checktext(x,"ключ",96)
    need(NAME.fullmatch(x) and x==x.strip() and '..' not in x,"Используй короткое устойчивое имя объекта без пути к файлу.")
    return x

def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")

def regular(p,folder=False,unique=False):
    info=p.lstat()
    need(not (getattr(info,"st_file_attributes",0)&0x400) and not p.is_symlink(),"Ссылки и точки повторного анализа в пути запрещены.")
    need(stat.S_ISDIR(info.st_mode) if folder else stat.S_ISREG(info.st_mode),"Указан неподходящий тип файла.")
    if unique:need(info.st_nlink==1,"Архив должен быть самостоятельным файлом.")
    return info

def local_path(name):
    s=checktext(str(name),"путь к делу",2048)
    need(not s.startswith(("\\\\","//")) and not any(c in s for c in ('\n','\r','\t','\0')),"Нужен локальный путь к делу.")
    p=Path(s)
    need(p.is_absolute() and ".." not in p.parts and p.name.endswith(".my_antislop"),"Укажи абсолютный путь к файлу .my_antislop.")
    need(not any(':' in x or x.rstrip(' .')!=x for x in p.parts[1:]),"Недопустимый путь к архиву.")
    if os.name=="nt":
        import ctypes
        need(ctypes.windll.kernel32.GetDriveTypeW(str(p.anchor)) in (2,3,6),"Для дела нужна локальная папка.")
    for d in reversed(p.parents):regular(d,True)
    need(p.parent!=Path(p.anchor),"Создай дело в рабочей папке проекта.")
    if p.exists() or p.is_symlink():regular(p,unique=True)
    return p

def relative(base,name,*,new=False):
    checktext(name,"относительный путь",768)
    parts=name.replace("\\","/").split("/")
    for s in parts:
        need(s and s not in (".","..") and s.rstrip(" .")==s and not s.startswith((".","~")) and not re.search(r'[:*?<>"|\x00-\x1f]',s),"Допустимо только относительное имя обычного файла внутри папки дела.")
        need(not re.fullmatch(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?",s),"Системное имя файла недопустимо.")
    p=base.joinpath(*parts)
    need(not re.search(r"(?i)(?:\.(?:my_antislop|sqlite3?|db|pem|key|pfx|p12|kdbx|exe|dll|com|msi|bat|cmd|ps1|vbs|lnk|url|hta)|(?:auth|credentials|secrets?|tokens?|cookies|passwords?)(?:\.[^.]+)?)$",p.name),
         "Этот тип файла нельзя сохранять или восстанавливать через дело.")
    q=base
    for item in parts[:-1]:
        q=q/item
        regular(q,True)
    if new:
        need(not p.exists() and not p.is_symlink(),"Файл уже есть. Восстановление не перезаписывает рабочие данные.")
    else:regular(p,unique=True)
    need(p.resolve().is_relative_to(base.resolve()),"Путь выходит из папки дела.")
    return p

def signature(st):
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)

def file_chunks(p):
    before=regular(p)
    with p.open("rb") as f:
        need(signature(os.fstat(f.fileno()))==signature(before),"Источник поменялся до чтения.")
        while b:=f.read(BLOCK):yield b
        need(signature(os.fstat(f.fileno()))==signature(before)==signature(regular(p)),"Файл изменился во время чтения. Повтори сверку.")

def hash_chunks(chunks):
    h=hashlib.sha256();size=0
    for b in chunks:h.update(b);size+=len(b)
    return h.hexdigest(),size

def hash_file(p):return hash_chunks(file_chunks(p))[0]

def payload(db,h):
    row=db.execute("SELECT size,parts FROM payloads WHERE id=?",(h,)).fetchone()
    need(row is not None,"Вложение отсутствует в архиве.")
    size,count=row
    check=hashlib.sha256();n=length=0
    for part,sz,d,raw in db.execute("SELECT n,size,sha,body FROM blocks WHERE id=? ORDER BY n",(h,)):
        need(n==part and type(raw) is bytes and 0<len(raw)<=BLOCK and len(raw)==sz and sha(raw)==d,"Повреждена часть вложения.")
        n+=1;length+=sz;check.update(raw)
        yield raw
    need(count==n and size==length and check.hexdigest()==h,"Не совпало содержимое вложения.")

def ingest(db,generate,h,size):
    if db.execute("SELECT 1 FROM payloads WHERE id=?",(h,)).fetchone():
        need(hash_chunks(payload(db,h))==(h,size),"Нарушена целостность ранее сохранённого содержимого.")
        return False
    db.execute("INSERT INTO payloads VALUES(?,?,?)",(h,size,(size+BLOCK-1)//BLOCK))
    calc=hashlib.sha256();n=0;tail=b"";codec="utf-8"
    for pos,b in enumerate(generate()):
        need(0<len(b)<=BLOCK,"Нарушен формат блока данных.")
        # Reject obvious access credentials in plain text. This cannot prove a binary file is free of private data.
        scan=tail+b
        if pos==0:
            if b.startswith(b"\xff\xfe\x00\x00"):codec="utf-32-le"
            elif b.startswith(b"\x00\x00\xfe\xff"):codec="utf-32-be"
            elif b.startswith(b"\xff\xfe"):codec="utf-16-le"
            elif b.startswith(b"\xfe\xff"):codec="utf-16-be"
        if codec!="utf-8" or b"\x00" not in scan[:1024] or (len(scan)>40 and scan[:200].count(b"\0")>40):
            need(not SECRET.search(scan.decode(codec,'ignore').replace("\x00","")),"В исходнике обнаружены признаки данных доступа. Подготовь разрешённую копию.")
        tail=b[-512:]
        db.execute("INSERT INTO blocks VALUES(?,?,?,?,?)",(h,pos,len(b),sha(b),b))
        n+=len(b);calc.update(b)
    need(calc.hexdigest()==h and n==size,"При записи изменились исходные данные.")
    return True

def identity(db):
    a=db.execute("PRAGMA application_id").fetchone()[0]
    v=db.execute("PRAGMA user_version").fetchone()[0]
    need(a==APP and v==VERSION,"Архив не распознан или создан несовместимой версией.")
    objects=list(db.execute("SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL"))
    need(len(objects)==len(SCHEMA) and {x[0] for x in objects}==set(SCHEMA),"Неизвестная структура архива. Запись не выполнялась.")
    meta=dict(db.execute("SELECT id,value FROM meta"))
    need(set(meta)=={"case","created"} and re.fullmatch("[a-f0-9]{32}",meta["case"]),"Нарушены реквизиты дела.")
    return meta

def secure(db,write):
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA temp_store=MEMORY")
    db.execute("PRAGMA cell_size_check=ON")
    if hasattr(db,"setconfig") and hasattr(sqlite3,"SQLITE_DBCONFIG_DEFENSIVE"):
        db.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE,True)
    if hasattr(db,"setlimit"):
        db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED,0)
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,4*BLOCK)
        db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH,64*1024)
    if not write:db.execute("PRAGMA query_only=ON")

@contextlib.contextmanager
def connect(path,write=False,create=False):
    p=local_path(path);new=False;db=None
    if create:
        need(write,"Создание требует права записи.")
        p.open('xb').close()
        new=True
    else:
        regular(p,unique=True)
    try:
        # Do not enable WAL. Completed archives are portable as one file.
        for ext in ("-wal","-shm","-journal"):
            side=Path(str(p)+ext)
            if side.exists() or side.is_symlink():regular(side,unique=True)
        db=sqlite3.connect(p.as_uri()+("?mode=rw" if write else "?mode=ro"),uri=True,timeout=6,isolation_level=None)
        secure(db,write)
        if write:
            need(db.execute("PRAGMA journal_mode").fetchone()[0].lower()=="delete","Закрой сторонние редакторы. Дело требует обычного режима SQLite DELETE.")
            db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if create:
            db.execute("PRAGMA application_id="+str(APP))
            db.execute("PRAGMA user_version="+str(VERSION))
            for sql in SCHEMA:db.execute(sql)
            db.executemany("INSERT INTO meta VALUES(?,?)",[("case",uuid.uuid4().hex),("created",stamp())])
        identity(db)
        yield db
        db.commit()
    except BaseException:
        if db is not None:
            if db.in_transaction:db.rollback()
            db.close();db=None
        if new and p.exists() and p.stat().st_size==0:
            regular(p,unique=True);p.unlink()
        raise
    finally:
        if db is not None:db.close()

def chain(meta,fields):return sha(encode([meta,*fields]))

def history(db):
    meta=identity(db);prev=ZERO;length=0
    for i,row in enumerate(db.execute("SELECT seq,token,request,at,actor,kind,body,previous,hash FROM events ORDER BY seq"),1):
        seq,token,request,at,actor,kind,raw,parent,current=row
        need(i==seq and parent==prev and chain(meta,row[:-1])==current,"Нарушена хронология или контрольная сумма события № "+str(i)+".")
        body=json.loads(raw)
        need(type(body) is dict,"Повреждено событие в архиве.")
        prev=current;length=i
        yield dict(seq=seq,token=token,request=request,at=at,actor=actor,kind=kind,body=body,hash=current)
    need(length>0,"Архив не содержит начала истории.")

def insert(db,revision,previous,token,request,actor,kind,body):
    fields=(revision+1,token,request,stamp(),actor,kind,encode(body),previous)
    need(len(fields[6].encode('utf8'))<2*BLOCK,"Слишком большая запись. Раздели её на связанные части.")
    h=chain(identity(db),fields)
    db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)",(*fields,h))
    return dict(seq=fields[0],token=token,request=request,at=fields[3],actor=actor,kind=kind,body=body,hash=h)

def inspection(db):
    need(db.execute("PRAGMA quick_check").fetchall()==[("ok",)],"Проверка структуры SQLite не пройдена.")
    need(not db.execute("PRAGMA foreign_key_check").fetchone(),"Нарушены ссылки в архиве.")
    events=list(history(db))
    blobs={r[0] for r in db.execute("select id from payloads")}
    expected={e["body"]["sha"] for e in events if e["kind"] in {"capture","repair"}}
    for e in events:
        if e["kind"] not in ("capture","repair"):continue
        b=e["body"]
        need(db.execute("SELECT size FROM payloads WHERE id=?",(b["sha"],)).fetchone()==(b["size"],),"Размер вложения не совпал с поступлением.")
    need(blobs==expected,"Не совпал состав вложений и поступлений.")
    size=0
    for h in blobs:
        digest,sz=hash_chunks(payload(db,h));size+=sz
        need(digest==h,"Данные вложения не совпали.")
    return dict(events=len(events),last=events[-1]["hash"],objects=len(blobs),bytes=size,case=identity(db)["case"],ok=True)

def backup(path,name):
    p=local_path(path);target=local_path(name)
    need(not target.exists(),"Не перезаписываю существующий архив.")
    # Let SQLite capture a consistent snapshot. Do not blindly copy a live database file.
    with connect(p) as src:
        check=inspection(src)
        target.open('xb').close()
        try:
            with contextlib.closing(sqlite3.connect(target.as_uri()+"?mode=rw",uri=True)) as dest:
                secure(dest,True)
                src.backup(dest,pages=256,sleep=.02)
            with connect(target) as verify:
                need(inspection(verify)==check,"Копия не прошла проверку целостности и состава.")
        except BaseException:
            # Do not remove an unknown file, or a useful partial backup.
            raise
    return dict(**check,output=target.name,sha256=hash_file(target))

def restore(db,h,out):
    n=0
    with out.open("xb") as stream:
        for b in payload(db,h):
            stream.write(b);n+=len(b)
        stream.flush();os.fsync(stream.fileno())
    need(hash_file(out)==h,"Восстановленная копия не совпала с вложением.")
    return dict(output=out.name,bytes=n,sha256=h,ok=True)

if __name__=="__main__":
    import argparse,sys
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf8")
    cmd=argparse.ArgumentParser(description="Проверить целостность истории и всех вложений .my_antislop.")
    cmd.add_argument("archive")
    opts=cmd.parse_args()
    with connect(Path(opts.archive).absolute()) as db:
        a=inspection(db)
        print("Архив прочитан. Проверено событий —",a["events"],"· вложений —",a["objects"],"· байтов —",a["bytes"])
