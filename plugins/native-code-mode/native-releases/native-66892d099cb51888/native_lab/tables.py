"""Bounded SQL and columnar data. Inputs are registered explicitly, DuckDB never opens arbitrary files."""
from collections import Counter
from decimal import Decimal, InvalidOperation
import io, json, os, re, sys, time
from pathlib import Path
from .store import clean,jsonbytes,digest,filehash,integer,text,name,path_of

def arrow():
    import pyarrow as pa
    return pa

def encode_table(table,fmt='arrow'):
    pa=arrow()
    out=pa.BufferOutputStream()
    if fmt=='arrow':
        with pa.ipc.new_file(out,table.schema)as f:f.write_table(table,max_chunksize=65536)
    elif fmt=='parquet':
        import pyarrow.parquet as pq
        pq.write_table(table,out,compression='snappy',use_dictionary=True,row_group_size=65536)
    else:raise ValueError('Формат таблицы — arrow или parquet.')
    return out.getvalue().to_pybytes()

def from_rows(rows):
    pa=arrow()
    if not isinstance(rows,list) or any(not isinstance(r,dict)for r in rows):
        raise ValueError('Ожидаются строки с именованными полями.')
    keys=list(dict.fromkeys(k for row in rows for k in row))
    if rows and not keys:raise ValueError('Нет столбцов таблицы.')
    if any(not isinstance(k,str)or not k.strip()for k in keys):raise ValueError('Пустые имена полей.')
    # PyArrow.from_pylist can silently drop fields absent from the first row.
    return pa.table({k:[r.get(k) for r in rows] for k in keys})

def read_excel(path,opts):
    import openpyxl
    wb=openpyxl.load_workbook(path,data_only=opts.get('data_only',True),read_only=True,keep_links=False)
    try:
        ws=wb[opts['sheet']] if 'sheet'in opts else wb.active
        num=integer(opts.get('header',1),1,1048576)
        rows=ws.iter_rows(min_row=num,values_only=True)
        first=next(rows,())
        keys=[str(c).strip() if c is not None else '' for c in first]
        if not keys or '' in keys or len(set(keys))!=len(keys):
            raise ValueError('Заголовки листа должны быть заполнены и уникальны.')
        cols=[[]for k in keys]
        for r in rows:
            if len(r)>len(keys):raise ValueError('Столбец за пределами заголовка.')
            for i,col in enumerate(cols):col.append(r[i]if i<len(r)else None)
        pa=arrow();data={}
        for k,c in zip(keys,cols):
            try:data[k]=pa.array(c)
            except (pa.ArrowInvalid,pa.ArrowTypeError):
                if not opts.get('as_text'):raise ValueError('Смешанные типы в столбце '+k+'. Укажите as_text для преобразования.')
                data[k]=pa.array([None if v is None else str(v)for v in c])
        return pa.table(data),{'sheet':ws.title,'header':num,'columns':keys}
    finally:wb.close()

def load(source,db=None,cache=None,window=None):
    pa=arrow()
    if isinstance(source,list):source={'rows':source}
    if isinstance(source,str):source={'path':source}
    if not isinstance(source,dict)or sum(x in source for x in ('rows','path','ref'))!=1:
        raise ValueError('Нужен один rows, path или ref.')
    if 'rows'in source:
        rows=source['rows']
        return from_rows(rows),{'type':'rows','sha256':digest(jsonbytes(clean(rows))),'rows':len(rows)}
    if 'ref'in source:
        if db is None:raise ValueError('Нет области данных')
        item=db.get(source['ref'],require_version=True);path=Path(item['path'])
        kind=item['kind'];h=item['ref']['hash']
        note={'ref':item['ref'],'sha256':h,'type':kind}
    else:
        path=path_of(source['path']);kind=path.suffix.lower()[1:]
        before=path.stat()
        key=(path,before.st_size,before.st_mtime_ns,text({k:v for k,v in source.items()if k!='path'}),window)
        if cache is not None and key in cache:return cache[key]
        h=filehash(path)
        note={'path':str(path),'sha256':h,'type':kind}
    if kind in ('xlsx','xlsm'):
        table,details=read_excel(path,source);note.update(details)
    elif kind=='parquet':
        import pyarrow.parquet as pq
        f=pq.ParquetFile(path)
        if window is None:table=f.read()
        else:
            start,limit=window
            group_offset=0;ids=[];base=0
            for i in range(f.num_row_groups):
                end=group_offset+f.metadata.row_group(i).num_rows
                if end>start and group_offset<start+limit:
                    if not ids:base=group_offset
                    ids.append(i)
                group_offset=end
            table=f.read_row_groups(ids).slice(max(0,start-base),limit);note['total']=f.metadata.num_rows
    elif kind in ('arrow','ipc','feather'):
        with pa.memory_map(str(path),'r')as m:
            f=pa.ipc.open_file(m);table=f.read_all()
    elif kind in ('tsv','csv'):
        import pyarrow.csv as csv
        table=csv.read_csv(path,read_options=csv.ReadOptions(encoding=source.get('encoding','utf8')),
          parse_options=csv.ParseOptions(delimiter=source.get('separator','\t' if kind=='tsv'else ',')))
    elif kind in ('json','jsonl','ndjson'):
        if kind=='json':
            data=json.loads(path.read_text('utf-8-sig'))
            for step in source.get('select',[]):data=data[step]
            table=from_rows(data)
        else:
            import pyarrow.json as paj
            table=paj.read_json(path)
    else:raise ValueError('Неизвестный формат таблицы '+kind)
    if 'path' in source:
        after=path.stat()
        if before.st_size!=after.st_size or before.st_mtime_ns!=after.st_mtime_ns:raise ValueError('Файл изменился во время чтения.')
        if cache is not None:cache[key]=(table,note)
    note['rows']=note.get('total',table.num_rows)
    return table,note

def sources(spec,db):
    tables={};origins=[];cache={}
    if not isinstance(spec,dict):raise ValueError('Нужен словарь таблиц.')
    for n,src in spec.items():
        if not re.fullmatch(r'[a-zA-Z_][a-zA-Z_0-9]{0,62}',n)or n.lower()in {k.lower()for k in tables}:
            raise ValueError('Укажите уникальное простое имя SQL-таблицы.')
        tables[n],meta=load(src,db,cache)
        origins.append(dict(meta,table=n))
    return tables,origins

def query(code,tables,parameters=None,plan=False):
    import duckdb
    if not isinstance(code,str) or not code.strip():raise ValueError('Требуется непустой SQL-запрос.')
    conf={'threads':min(4,os.cpu_count()or 1),'memory_limit':'512MB','enable_external_access':'false',
        'allow_unsigned_extensions':'false','autoinstall_known_extensions':'false','autoload_known_extensions':'false',
        'allow_community_extensions':'false','allow_persistent_secrets':'false','temp_directory':''}
    c=duckdb.connect(':memory:',config=conf)
    try:
        c.execute("SET python_enable_replacements=false")
        for key,table in tables.items():c.register(key,table)
        queries=c.extract_statements(code)
        if len(queries)!=1 or queries[0].type.name!='SELECT':
            raise ValueError('Можно выполнить только один запрос SELECT или WITH.')
        args=parameters or []
        info={}
        if plan:info['plan']='\n'.join(str(row[-1]) for row in c.execute('EXPLAIN '+code,args).fetchall())
        relation=c.sql(code,params=args)
        if relation is None:raise ValueError('Нет таблицы результата.')
        out=relation.to_arrow_table()
        if len(set(out.column_names))!=len(out.column_names):
            raise ValueError('Задайте разные псевдонимы повторяющимся полям.')
        return out,info
    finally:c.close()

def display(table,*,start=0,limit=20,total=None,base=0):
    total=table.num_rows if total is None else total
    integer(start,0,total,'Начало');integer(limit,1,10000,'Число строк')
    part=table.slice(start-base,limit)
    if part.num_rows!=min(limit,total-start):raise ValueError('Выбрана неполная страница.')
    return dict(columns=[{'name':f.name,'type':str(f.type)}for f in table.schema],
        rows=clean(part.to_pylist()),count=part.num_rows,total=total,start=start,next=start+part.num_rows if start+part.num_rows<total else None)

def table_result(db,t,origin,opts,**extra):
    limit=opts.get('limit',20)
    info={'inputs':origin,'rows':t.num_rows,'columns':t.column_names,**extra.pop('lineage',{})}
    if opts.get('save'):
        output=db.put(opts['save'],encode_table(t,opts.get('format','arrow')),opts.get('format','arrow'),
                      opts.get('if_version',0),info)
        extra['object']=output
    result=display(t,start=opts.get('start',0),limit=limit)
    if (result['next'] is not None or result['start']>0)and 'object'not in extra and opts.get('retain',True) and db:
        extra['object']=db.put('result-'+os.urandom(8).hex(),encode_table(t),'arrow',0,info)
    return {**result,'inputs':origin,**extra}

def records(src,db):
    return load(src,db)[0].to_pylist()
def unique(rows,key):
    keys=[key]if isinstance(key,str)else key
    if not keys:raise ValueError('Нужно поле key.')
    out={}
    for row in rows:
        k=tuple(row.get(a)for a in keys)
        if any(x is None or x=='' for x in k):raise ValueError('Пустой ключ записи')
        if k in out:raise ValueError('Повтор ключа '+str(k))
        out[k]=row
    return out
def compare(old,new,key):
    before=unique(old,key);after=unique(new,key)
    added=[v for k,v in after.items() if k not in before]
    removed=[v for k,v in before.items() if k not in after]
    changed=[]
    for k,prev in before.items():
        if k not in after:continue
        nxt=after[k]
        fields={f:{'before':prev.get(f),'after':nxt.get(f),**({'missing':'before' if f not in prev else 'after'} if f not in prev or f not in nxt else {})}
                for f in sorted(set(prev)|set(nxt)) if f not in prev or f not in nxt or type(prev[f])!=type(nxt[f]) or prev[f]!=nxt[f]}
        if fields:changed.append({'key':list(k),'fields':fields})
    return clean({'added':added,'removed':removed,'changed':changed,'unchanged':len(after)-len(changed)-len(added)})
def validate(rows,opts):
    issues=[]
    def issue(code,**data):issues.append({'kind':code,**data})
    keys=opts.get('key',[])
    if isinstance(keys,str):keys=[keys]
    seen={}
    for i,row in enumerate(rows):
        if keys:
            k=tuple(row.get(n)for n in keys)
            if k in seen:issue('duplicate',key=list(k),rows=[seen[k],i+1])
            seen[k]=i+1
        for col in set(opts.get('required',[]))|set(keys):
            if row.get(col) is None or str(row[col]).strip()=='':issue('missing',field=col,row=i+1)
        for col,allowed in opts.get('units',{}).items():
            if row.get(col)not in ([allowed] if isinstance(allowed,str)else allowed):
                issue('unit',row=i+1,field=col,value=row.get(col),expected=allowed)
    if 'expected'in opts and len(rows)!=opts['expected']:issue('count',actual=len(rows),expected=opts['expected'])
    if 'pages'in opts:
        pages=opts['pages'];num=integer(opts.get('page_count',len(pages)),0,100000)
        counts=Counter(pages)
        for n in range(1,num+1):
            if counts[n]!=1:issue('page',number=n,occurrences=counts[n])
        for n in set(pages)-set(range(1,num+1)):issue('unexpected_page',number=n)
    numeric={}
    for col,expected in opts.get('sums',{}).items():
        try:
            total=sum((Decimal(str(r[col]))for r in rows),Decimal(0))
            if not total.is_finite() or total!=Decimal(str(expected)):issue('sum',field=col,actual=str(total),expected=expected)
            numeric[col]=str(total)
        except (KeyError,InvalidOperation):issue('non_numeric',field=col)
    return {'ok':not issues,'count':len(rows),'issues':clean(issues),'sums':numeric}
