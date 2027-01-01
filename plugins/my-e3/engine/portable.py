"""Create a standalone read/write project snapshot with pristine build bindings.

No alteration of source, generated rows or identity. Unreferenced acceleration
cache entries are not part of a build. The source remains the only active
project. Local export never triggers a network or marketplace operation.
"""
from contextlib import closing
from hashlib import sha256
import uuid

from . import storage as st
from .common import home,pathof,ensure,digest,loads


def audit(db):
    """Check each historical record once. Avoid walking the chain quadratically."""
    st.schema_check(db,True)
    st.integrity(db)
    uid=st.meta(db)['uid']
    stamps={}
    for r in db.execute('SELECT * FROM revision ORDER BY id'):
        k=r['id'];parent=r['parent']
        ensure((k==1 and parent is None)or(parent in stamps and parent<k),'Потеряно основание редакции')
        sig=digest([uid,k,parent,stamps.get(parent),r['intent'],r['note'],r['at']])
        ensure(sig==r['fingerprint'],'Изменена редакция '+str(k))
        stamps[k]=sig
    ensure(stamps,'Нет исходной редакции')
    builds={}
    for r in db.execute('SELECT * FROM build ORDER BY id'):
        k=r['id']
        proof={q[0]:loads(q[1]) for q in db.execute(
            'SELECT requirement,result FROM binding WHERE build=? ORDER BY requirement',(k,))}
        deps={q[0]:[q[1],bool(q[2])] for q in db.execute(
            'SELECT stage,key,reused FROM dependency WHERE build=? ORDER BY stage',(k,))}
        sig=st._identity(stamps[r['rev']],r['engine'],loads(r['summary']),proof,deps)
        ensure(r['identity']==sig,'Изменены результаты сборки '+str(k))
        builds[k]=sig
    ensure(db.execute('SELECT 1 FROM dependency d JOIN memo m ON d.key=m.key '
                      'WHERE m.role<>d.stage LIMIT 1').fetchone() is None,'Изменился вид расчёта')
    for q in db.execute('SELECT * FROM memo'):
        ensure(q['checksum']==digest([q['key'],q['role'],q['value']]),'Изменён результат '+q['role'])
    return dict(uid=uid,revision=max(stamps),fingerprint=stamps[max(stamps)],
                chain=digest(list(stamps.items())),builds=len(builds),
                history=digest(list(builds.items())),stages=db.execute('SELECT count(*) FROM memo').fetchone()[0])


def duplicate(src,dst):
    """Use an already pinned read-only source. Do not copy executable SQL."""
    st.schema_check(src,True)
    ensure(not src.execute("SELECT 1 FROM attempt WHERE state IN ('queued','running') AND revision=? LIMIT 1",
                           (st.latest(src),)).fetchone(),'Дождитесь завершения расчёта текущей редакции.')
    total=src.execute('SELECT count(*) FROM memo').fetchone()[0]
    dst.executescript(f'BEGIN IMMEDIATE;\nPRAGMA application_id={st.APP_ID};\nPRAGMA user_version={st.FORMAT};\n'+st.SCHEMA)
    for table in ['project','revision','memo','build','binding','dependency','attempt']:
        query='SELECT * FROM '+table
        if table=='memo':query+=' WHERE key IN (SELECT DISTINCT key FROM dependency)'
        elif table=='attempt':query+=' ORDER BY rowid'
        rows=src.execute(query)
        dest=dst.execute('SELECT * FROM '+table+' LIMIT 0')
        ensure([c[0] for c in rows.description]==[c[0]for c in dest.description],
               'Структура таблицы не соответствует формату проекта')
        dst.executemany('INSERT INTO '+table+' VALUES('+','.join('?'for _ in rows.description)+')',rows)
    # An older unfinished job cannot run inside a new file. Preserve its token,
    # timestamps and original progress. It never becomes a completion receipt.
    dst.execute("UPDATE attempt SET state='detached' WHERE state IN ('queued','running')")
    dst.commit()
    return total


def export(name,revision,build_id):
    src=pathof(name)
    parent=home()/'Snapshots'
    ensure(not parent.is_symlink() and not parent.is_junction() and parent.resolve().parent==home(),
           'Снимки должны оставаться в папке проектов')
    parent.mkdir(exist_ok=True)
    folder=parent/uuid.uuid4().hex[:16]
    folder.mkdir()
    out=folder/src.name
    created=False
    try:
        with st.opened(name)as conn:
            ensure(revision==st.latest(conn),'Выберите текущую редакцию снимка')
            current=st.build(conn,build_id=build_id,metadata_only=True)
            ensure(current['revision']==revision,'Сборка другой редакции')
            fp=current['editor']['fingerprint']
            original=src.stat().st_size
            with out.open('xb'):created=True
            with closing(st._open(out,True)) as copy:
                before=duplicate(conn,copy)
        with closing(st._open(out,False)) as check:
            check.execute('BEGIN')
            meta=audit(check)
            detached=check.execute("SELECT count(*) FROM attempt WHERE state='detached'").fetchone()[0]
            copy=st.build(check,build_id=build_id,metadata_only=True)
            ensure(meta['fingerprint']==fp and copy['identity']==current['identity'],
                   'При открытии снимка расходятся сборка или основание')
        h=sha256()
        with out.open('rb')as f:
            for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
        intent=copy['editor']['intent']
        return dict(**meta,detached_jobs=detached,path=str(out),sha256=h.hexdigest(),original_bytes=original,bytes=out.stat().st_size,
                    cache_omitted=before-meta['stages'],build=build_id,identity=copy['identity'],
                    external_sources=bool(intent.get('parents') or intent.get('register')),
                    attachments_copied=False,manufacturing=False)
    except BaseException:
        if created and out.is_file() and not out.is_symlink() and out.stat().st_nlink==1:
            out.unlink()
        if folder.exists() and not any(folder.iterdir()):folder.rmdir()
        raise
