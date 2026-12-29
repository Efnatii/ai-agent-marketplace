"""Versioned local objects. All filesystem operations run inside the language sandbox."""
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import secrets
import sqlite3
import sys
import tempfile
import uuid

NAME = re.compile(r'^[\w][\w.-]{0,95}$')
def name(value):
    if not isinstance(value,str) or not NAME.fullmatch(value) or value.endswith('.'):
        raise ValueError('Некорректное имя объекта или области')
    return value

def integer(n,lo,hi,what='Число'):
    if type(n) is not int or not lo<=n<=hi:
        raise ValueError(f'{what} должно быть целым числом в диапазоне {lo}…{hi}')
    return n

def text(v):
    return json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False,sort_keys=True)
def jsonbytes(v):
    return text(v).encode('utf8')
def digest(b):
    return hashlib.sha256(b).hexdigest()
def filehash(path):
    with Path(path).open('rb') as src:
        return hashlib.file_digest(src,'sha256').hexdigest()
def clean(v):
    if type(v) in (type(None),bool,int,str):
        return v
    if type(v) is float:
        return v if math.isfinite(v) else {'$float':str(v)}
    if isinstance(v,(bytes,bytearray,memoryview)):
        return {'$bytes':base64.b64encode(v).decode('ascii')}
    if isinstance(v,(list,tuple)):return [clean(x)for x in v]
    if isinstance(v,dict):
        if any(type(k)is not str for k in v):raise TypeError('Допустимы только строковые ключи.')
        return {k:clean(x)for k,x in v.items()}
    if hasattr(v,'isoformat'):return v.isoformat()
    if type(v).__module__=='decimal':return str(v)
    if type(v).__module__=='uuid':return str(v)
    if hasattr(v,'item'):return clean(v.item())
    raise TypeError(f'Значение {type(v).__name__} нельзя сохранить без указания формата.')
def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')
def path_of(value,must=True):
    if not isinstance(value,(str,Path)) or not str(value).strip():raise ValueError('Требуется путь к файлу.')
    p=Path(value).expanduser().resolve(strict=must)
    if must and not p.is_file():raise ValueError('По этому пути нет обычного файла.')
    return p

def private_dir(root):
    root=Path(root).absolute()
    if root.resolve()!=root:raise ValueError('Путь хранилища перенаправлен.')
    root.mkdir(mode=0o700,exist_ok=True,parents=True)
    if root.resolve(strict=True)!=root or not root.is_dir():raise ValueError('Нет локального каталога данных.')
    return root
def plain(p):
    if p.resolve(strict=False)!=p.absolute() or p.is_symlink() or getattr(p,'is_junction',lambda:False)():
        raise ValueError('Файл хранилища перенаправлен.')
    return p

def _space(context,space):
    # Public labels alone never unlock shared objects. The access key must
    # be passed explicitly by both ends and does not appear in a receipt.
    if not isinstance(space,dict):raise ValueError('Нужен объект space.')
    level=space.get('scope','chat')
    if level not in ('call','session','chat','task','project','user'):raise ValueError('Нет такой области.')
    if level in ('task','project','user'):
        token=space.get('key')
        if not isinstance(token,str) or len(token)<24:raise ValueError('Обмен требует явно переданного ключа области из 24 или более символов.')
        identity=[name(space.get('id')),token]
        if level=='project':
            project=Path(space['project']).resolve(strict=True)
            if not project.is_dir() or project.parent==project:raise ValueError('Задайте каталог проекта.')
            identity.append(os.path.normcase(str(project)))
    else:
        identity=[context['chat']]
        if level=='session':identity.extend([context['session'],context['kernel']])
        if level=='call':identity.append(context['call'])
    return level,digest(jsonbytes([level,context['policy'],identity]))

def workspace(context,space):
    level,salt=_space(context,space)
    if level in ('session','call'):
        tmp=context['scratch']
        p=tmp if level=='session' else context['temp']
    else:
        p=context['root']
    return private_dir(Path(p)/level/salt[:32]),level

SCHEMA="""
CREATE TABLE IF NOT EXISTS objects (
 name TEXT NOT NULL, rev INTEGER NOT NULL, hash TEXT NOT NULL, kind TEXT NOT NULL,
 bytes INTEGER NOT NULL, created TEXT NOT NULL, parent TEXT, info TEXT NOT NULL,
 PRIMARY KEY(name,rev));
CREATE INDEX IF NOT EXISTS by_content ON objects(hash);
CREATE TABLE IF NOT EXISTS checkpoints(
 id TEXT PRIMARY KEY, version TEXT NOT NULL, value TEXT NOT NULL, saved TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs(
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, key TEXT NOT NULL, digest TEXT NOT NULL,
 result TEXT NOT NULL, created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS runs_by_name ON runs(kind,key);
"""
EXTENSIONS={'json','txt','bin','arrow','parquet','recipe','snapshot','manifest','trace','geojson','csv','html','xlsx','pdf','png','jpeg'}
class Vault:
    def __init__(self,ctx,space=None):
        self.ctx=ctx
        self.root,self.scope=workspace(ctx,{} if space is None else space)
        db=plain(self.root/'index.sqlite3')
        self.db=sqlite3.connect(db,timeout=12,isolation_level=None)
        self.db.row_factory=sqlite3.Row
        self.db.executescript(SCHEMA)
    def __enter__(self):return self
    def __exit__(self,*a):self.db.close()
    @contextmanager
    def transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:yield
        except BaseException:
            self.db.rollback()
            raise
        else:self.db.commit()
    def _head(self,n):
        return self.db.execute('SELECT max(rev) FROM objects WHERE name=?',(name(n),)).fetchone()[0] or 0
    def path(self,h,kind):
        if not re.fullmatch('[0-9a-f]{64}',h) or kind not in EXTENSIONS:raise ValueError('Повреждена запись.')
        return plain(self.root/(h+'.'+kind))
    @staticmethod
    def ref(r):
        return {'name':r['name'],'version':r['rev'],'hash':r['hash']}
    def describe(self,row,include_path=False):
        ref=self.ref(row)
        info=json.loads(row['info'])
        return {'ref':ref,'scope':self.scope,'kind':row['kind'],'bytes':row['bytes'],'at':row['created'],
            'parent':json.loads(row['parent']) if row['parent'] else None,'meta':info,
            **({'path':str(self.path(row['hash'],row['kind']))}if include_path else {})}
    def row(self,ref,require_version=False):
        if isinstance(ref,str):ref={'name':ref}
        if not isinstance(ref,dict):raise ValueError('Требуется ссылка ref.')
        n=name(ref.get('name'))
        if 'version' not in ref and require_version:raise ValueError('Нужна явная версия объекта.')
        rev=integer(ref['version'],1,2**53-1,'Версия') if 'version' in ref else self._head(n)
        r=self.db.execute('SELECT * FROM objects WHERE name=? AND rev=?',(n,rev)).fetchone()
        if not r:raise KeyError(f'Объект {n} v{rev} не найден в выбранной области.')
        if 'hash' in ref and ref['hash']!=r['hash']:raise ValueError('Неверная контрольная сумма ссылки.')
        return r
    def get(self,ref,verify=True,require_version=False):
        row=self.row(ref,require_version)
        path=self.path(row['hash'],row['kind'])
        if path.stat().st_size!=row['bytes'] or (verify and filehash(path)!=row['hash']):
            raise ValueError('Файл изменён. Возобновление по нему остановлено.')
        return self.describe(row,True)
    def list(self,n=None,kind=None,limit=50,offset=0,latest=True):
        where=[];params=[]
        if n:where.append('name=?');params.append(name(n))
        if kind:where.append('kind=?');params.append(kind)
        if latest:where.append('rev=(SELECT max(r.rev) FROM objects r WHERE r.name=o.name)')
        clause=' AND '.join(where) or '1'
        cursor=self.db.execute(f'SELECT * FROM objects o WHERE {clause} ORDER BY created DESC,rev DESC,name LIMIT ? OFFSET ?',
            [*params,integer(limit,1,500)+1,integer(offset,0,10**9)])
        rows=cursor.fetchall()
        return {'objects':[self.describe(r) for r in rows[:limit]],'next':offset+limit if len(rows)>limit else None}
    def put(self,n,data,kind='json',version=0,info=None,parent=None,*,update=False):
        name(n)
        if kind not in EXTENSIONS:raise ValueError('Неподдерживаемый формат объекта.')
        integer(version,0,2**53-1,'Исходная версия')
        details=text(clean(info or {}))
        if len(details.encode('utf8'))>131072:raise ValueError('Метаданные больше 128 КиБ. Сохраните отдельно.')
        if not isinstance(data,(bytes,bytearray,Path)):raise TypeError('Ожидаются байты или файл.')
        if isinstance(data,Path):
            src=path_of(data);size=src.stat().st_size;h=filehash(src)
        else:size=len(data);h=digest(data)
        dest=self.path(h,kind)
        with self.transaction():
            head=self._head(n)
            if not update and head!=version:raise ValueError(f'Конфликт версий {n}, ожидалась {version}, текущая {head}.')
            if head and parent is None:parent=self.ref(self.row({'name':n,'version':head}))
            if parent:parent=self.ref(self.row(parent,True))
            if dest.exists():
                if dest.stat().st_size!=size or filehash(dest)!=h:raise ValueError('Повреждён существующий объект.')
            else:
                import shutil
                if shutil.disk_usage(self.root).free<size+64*1024**2:raise OSError('Недостаточно места для безопасного сохранения результата.')
                fd,tmp=tempfile.mkstemp(prefix='.stage-',dir=self.root)
                try:
                    with os.fdopen(fd,'wb')as out:
                        if isinstance(data,Path):
                            with src.open('rb')as inp:shutil.copyfileobj(inp,out,1024**2)
                        else:out.write(data)
                        out.flush()
                        os.fsync(out.fileno())
                    if isinstance(data,Path) and filehash(tmp)!=h:raise ValueError('Источник изменился во время чтения.')
                    os.replace(tmp,dest)
                finally:
                    if os.path.exists(tmp):os.unlink(tmp)
            self.db.execute('INSERT INTO objects VALUES(?,?,?,?,?,?,?,?)',
                (n,head+1,h,kind,size,stamp(),text(parent)if parent else None,details))
        return self.describe(self.row({'name':n,'version':head+1}),True)
    def alias(self,ref,dest,expected=0,action='fork'):
        src=self.get(ref,require_version=True)
        if action=='restore' and dest!=src['ref']['name']:raise ValueError('Для новой ветки нужен fork.')
        return self.put(dest,Path(src['path']),src['kind'],expected,{**src['meta'],'action':action},src['ref'])
    def value(self,ref,limit=16*1024**2):
        obj=self.get(ref)
        if obj['bytes']>limit:raise ValueError('Для большого объекта используйте read, table.page или SQL.')
        path=Path(obj['path'])
        if obj['kind'] in ('json','geojson','manifest','trace','recipe','snapshot'):return json.loads(path.read_bytes())
        if obj['kind'] in ('txt','csv','html'):return path.read_text('utf-8-sig')
        return path.read_bytes()
    def page(self,ref,start=0,count=8192):
        r=self.row(ref,True);size=r['bytes']
        integer(start,0,size,'Смещение');integer(count,1,196608,'Размер')
        path=self.path(r['hash'],r['kind'])
        if path.stat().st_size!=size:raise ValueError('Объём не совпадает.')
        with path.open('rb')as f:
            f.seek(start);chunk=f.read(count)
        if len(chunk)!=min(size-start,count):raise IOError('Неполный фрагмент')
        return {'ref':self.ref(r),'total':size,'start':start,'bytes':len(chunk),'chunk_sha256':digest(chunk),
          'base64':base64.b64encode(chunk).decode(),'next':start+len(chunk) if start+len(chunk)<size else None}
    def checkpoint(self,k):
        out=self.db.execute('SELECT * FROM checkpoints WHERE id=?',(k,)).fetchone()
        if out is None:return None
        return out['version'],json.loads(out['value'])
    def save_point(self,k,version,value):
        if not isinstance(k,str) or not 1<=len(k)<=4096:raise ValueError('Неверный ключ результата.')
        self.db.execute('INSERT OR REPLACE INTO checkpoints VALUES (?,?,?,?)',(k,version,text(clean(value)),stamp()))
    def trace(self,ref,depth=40):
        integer(depth,1,128)
        todo=[(ref,0)];seen=set();records=[]
        while todo and len(records)<256:
            cur,d=todo.pop()
            r=self.row(cur);identity=(r['name'],r['rev'])
            if identity in seen:continue
            seen.add(identity);v=self.describe(r)
            records.append(dict(v,depth=d))
            if d<depth:
                if v['parent']:todo.append((v['parent'],d+1))
                for x in v['meta'].get('inputs',[]):
                    if isinstance(x,dict)and 'ref'in x:todo.append((x['ref'],d+1))
        return {'sources':records,'limited':bool(todo)or any(r['depth']==depth for r in records)}
