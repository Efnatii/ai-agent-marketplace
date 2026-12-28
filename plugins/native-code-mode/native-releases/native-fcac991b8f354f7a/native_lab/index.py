"""Incremental, transactionally replaced local evidence index. Scope is the current data vault."""
import json, sqlite3, os, re
from pathlib import Path
from .documents import MODEL,SUFFIXES,source_link,extract,classify,flat
from .store import clean,digest,text,jsonbytes,filehash,integer,name,stamp
SCHEMA="""
CREATE TABLE IF NOT EXISTS project_sets(name TEXT PRIMARY KEY,root TEXT NOT NULL,generation INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS project_files(idx TEXT, path TEXT, hash TEXT NOT NULL, options TEXT NOT NULL, detail TEXT NOT NULL,
 PRIMARY KEY(idx,path));
CREATE TABLE IF NOT EXISTS project_blocks(id INTEGER PRIMARY KEY AUTOINCREMENT,idx TEXT,path TEXT,ordinal INTEGER,detail TEXT, UNIQUE(idx,path,ordinal));
CREATE VIRTUAL TABLE IF NOT EXISTS project_words USING fts5(body,tokenize='unicode61 remove_diacritics 0');
CREATE TABLE IF NOT EXISTS project_tags(idx TEXT,tag TEXT,path TEXT,PRIMARY KEY(idx,tag,path));
CREATE INDEX IF NOT EXISTS project_tags_by_file ON project_tags(idx,path);
CREATE TABLE IF NOT EXISTS affected(idx TEXT,generation INTEGER,tag TEXT,path TEXT,PRIMARY KEY(idx,generation,tag,path));
"""
def permitted(root,relative):
    entry=(root/relative).resolve(strict=True)
    if not entry.is_relative_to(root) or entry.suffix.lower() not in SUFFIXES or not entry.is_file():
        raise ValueError('Источник вне заданного проекта или неизвестный тип файла.')
    return entry
def enumerate_files(p,root):
    paths=p.get('paths')
    if paths is None:
        paths=[]
        def fail(err):raise err
        for d,sub,files in os.walk(root,onerror=fail,followlinks=False):
            sub[:]=[s for s in sub if s not in ('.git','.native-data','node_modules','.venv','__pycache__')and not (Path(d)/s).is_symlink()and not getattr(Path(d)/s,'is_junction',lambda:False)()]
            paths.extend(str(Path(d)/f)for f in files if Path(f).suffix.lower()in SUFFIXES and not f.startswith('~$'))
    if not isinstance(paths,list)or any(not isinstance(k,str) for k in paths):raise ValueError('Передайте массив путей.')
    return sorted({permitted(root,k).relative_to(root).as_posix()for k in paths})
def indexed_tags(d):
    features=d['engineering']
    return features['tags']+features.get('grouped_tags',[])
def update(db,p,idx,existing):
    project=Path(p['project']).expanduser().resolve(strict=True)
    if project==project.parent or project==Path.home() or not project.is_dir():raise ValueError('Выберите конкретный подкаталог проекта.')
    if existing and Path(existing['root'])!=project:raise ValueError('Этот индекс принадлежит другой папке.')
    if 'pages' in p:raise ValueError('Индексируйте документ целиком. Для выбранных страниц используйте document.read.')
    names=enumerate_files(p,project)
    gen=existing['generation']if existing else 0
    old={row['path']:row for row in db.execute('SELECT * FROM project_files WHERE idx=?',(idx,))}
    options=text({'model':MODEL,**{k:p[k]for k in ['tables','encoding','delimiter','ocr']if k in p}})
    missing=set(old)-set(names) if ('paths'not in p or p.get('replace')is True)else set()
    pending={};unchanged=0
    for key in names:
        f=project/key
        if key in old and options==old[key]['options'] and filehash(f)==old[key]['hash']:
            unchanged+=1;continue
        pending[key]=extract(f,p)
    altered=set(pending)|missing;tags=set()
    for key in altered:
        if key in old:tags.update(indexed_tags(json.loads(old[key]['detail'])))
        if key in pending:tags.update(indexed_tags(pending[key]))
    if altered or not existing:
        db.execute('BEGIN IMMEDIATE')
        try:
            check=db.execute('SELECT generation FROM project_sets WHERE name=?',(idx,)).fetchone()
            if (check[0]if check else 0)!=gen:raise ValueError('Состав проекта обновился в другом сеансе. Перечитайте его перед записью.')
            gen+=1
            db.execute('INSERT OR REPLACE INTO project_sets VALUES(?,?,?)',(idx,str(project),gen))
            for key in sorted(altered):
                db.execute('DELETE FROM project_words WHERE rowid IN (SELECT id FROM project_blocks WHERE idx=? AND path=?)',(idx,key))
                for table in ('project_blocks','project_tags','project_files'):
                    db.execute('DELETE FROM '+table+' WHERE idx=? AND path=?',(idx,key))
                keys=set(indexed_tags(json.loads(old[key]['detail'])))if key in old else set()
                if key in pending:
                    d=pending[key]
                    if filehash(permitted(project,key))!=d['hash']:raise ValueError('Файл изменился перед фиксацией.')
                    notes={k:v for k,v in d.items()if k!='records'}
                    db.execute('INSERT INTO project_files VALUES(?,?,?,?,?)',(idx,key,d['hash'],options,text(clean(notes))))
                    for b in d['records']:
                        i=db.execute('INSERT INTO project_blocks(idx,path,ordinal,detail) VALUES(?,?,?,?)',(idx,key,b['ordinal'],text(clean(b)))).lastrowid
                        db.execute('INSERT INTO project_words(rowid,body) VALUES(?,?)',(i,b['text']))
                    db.executemany('INSERT INTO project_tags VALUES(?,?,?)',[(idx,t,key)for t in indexed_tags(d)])
                    keys.update(indexed_tags(d))
                db.executemany('INSERT INTO affected VALUES(?,?,?,?)',[(idx,gen,t,key)for t in keys])
            db.commit()
        except BaseException:
            db.rollback();raise
    return {'name':idx,'generation':gen,'examined':len(names),'updated':sorted(pending),'removed':sorted(missing),
            'unchanged':unchanged,'changed_tags':sorted(tags),'issues':[{**issue,'path':f}for f,d in pending.items()for issue in d['issues']]}
def impact(db,p,idx,generation):
    keys=p.get('paths');tags=p.get('tags')
    if keys is not None and (not isinstance(keys,list) or not all(type(s)is str for s in keys)):raise ValueError('Укажите список путей относительно корня проекта.')
    if tags is not None and (not isinstance(tags,list)or not all(type(s)is str for s in tags)):raise ValueError('Укажите массив обозначений.')
    changed=collections_map()
    for t,f in db.execute('SELECT tag,path FROM affected WHERE idx=? AND generation=?',(idx,integer(p.get('generation',generation),1,generation))):
        if keys is None or f in keys:changed[t].add(f)
    if keys:
        for k in keys:
            for row in db.execute('SELECT tag FROM project_tags WHERE idx=? AND path=?',(idx,k)):changed[row[0]].add(k)
    search={s.strip().upper()for s in tags}if tags is not None else set(changed)
    result={};absent=[]
    for t in sorted(search):
        found=False
        for f,detail in db.execute('SELECT f.path,f.detail FROM project_tags t JOIN project_files f USING(idx,path) WHERE t.idx=? AND t.tag=?',(idx,t)):
            found=True
            rec=result.setdefault(f,{'path':f,'tags':[],'roles':json.loads(detail)['engineering']['roles'],'changed':False})
            rec['tags'].append(t);rec['changed']|=f in changed[t]
        if not found:absent.append(t)
    return {'affected':[result[f]for f in sorted(result)],'missing':absent,'tags':sorted(search),'type':'review_required'}
def collections_map():
    from collections import defaultdict
    return defaultdict(set)
def index_op(op,p,vault):
    db=vault.db;db.executescript(SCHEMA)
    idx=name(p['name']);row=db.execute('SELECT * FROM project_sets WHERE name=?',(idx,)).fetchone()
    if op=='index.update':return update(db,p,idx,row)
    if not row:raise KeyError('Индекс отсутствует в выбранной области.')
    if op=='index.impact':return impact(db,p,idx,row['generation'])
    root=Path(row['root'])
    if op=='index.source':
        rec=db.execute('SELECT b.path,b.detail,f.hash FROM project_blocks b JOIN project_files f USING(idx,path) WHERE b.idx=? AND b.id=?',(idx,integer(p['id'],1,2**53-1))).fetchone()
        if not rec:raise KeyError('Указатель устарел. Повторите поиск в этом индексе.')
        path=permitted(root,rec['path'])
        if filehash(path)!=rec['hash']:raise ValueError('Документ изменился. Обновите индекс перед открытием.')
        data=json.loads(rec['detail']);loc=data['loc']
        if 'cell'in p:
            if p['cell']not in data.get('cells',[]):raise ValueError('Ячейка не относится к строке.')
            loc={**loc,'cell':p['cell']}
        return {'record':data,'hash':rec['hash'],'path':str(path),'loc':loc,'url':source_link(path,loc),'generation':row['generation']}
    if op!='index.search':raise ValueError('Неизвестная операция индекса.')
    q=p['query'].strip()
    if not q or not re.search(r'\w',q):raise ValueError('Пустой поисковый запрос.')
    limit=integer(p.get('limit',20),1,200);start=integer(p.get('start',0),0,10**9)
    hits=db.execute("""SELECT b.id,b.path,b.detail,f.hash,snippet(project_words,0,'','','…',22) snippet
       FROM project_words JOIN project_blocks b ON b.id=project_words.rowid JOIN project_files f USING(idx,path)
       WHERE project_words MATCH ? AND b.idx=? ORDER BY rank,b.id LIMIT ? OFFSET ?""",
       ('"'+q.replace('"','""')+'"',idx,limit+1,start)).fetchall()
    matches=[]
    for hit in hits[:limit]:
        b=json.loads(hit['detail']);loc=b['loc']
        matches.append({'path':hit['path'],'hash':hit['hash'],'id':hit['id'],'loc':loc,'text':hit['snippet'],'url':source_link(root/hit['path'],loc)})
    return {'generation':row['generation'],'matches':matches,'next':start+limit if len(hits)>limit else None}
