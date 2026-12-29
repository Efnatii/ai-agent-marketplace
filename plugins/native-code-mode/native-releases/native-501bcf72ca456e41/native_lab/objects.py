"""Object operations and opt-in process snapshots. No pickle, eval or implicit project sharing."""
import base64,json,os,sys,hashlib,uuid
import importlib.metadata as metadata
from pathlib import Path
from .store import *
def has_table_input(p):
    return isinstance(p,dict)and any(k in p for k in ('ref','save','space'))
def versions(modules=()):
    res={'python':platform.python_version(),'implementation':platform.python_implementation(),'platform':sys.platform}
    for m in modules:
        try:res[name(m)]=metadata.version(m)
        except metadata.PackageNotFoundError:res[m]=None
    return res
def pack(v):
    if isinstance(v,bytes):return ['b',base64.b64encode(v).decode()]
    if isinstance(v,(tuple,list)):return ['t' if type(v)is tuple else 'a',[pack(x)for x in v]]
    if isinstance(v,dict) and all(type(k)is str for k in v):return ['o',{k:pack(x)for k,x in v.items()}]
    if v is None or type(v)in (float,bool,int,str):text(v);return ['v',v]
    raise TypeError('Тип не поддерживает снимки.')
def unpack(obj):
    t,v=obj
    if t=='b':return base64.b64decode(v,validate=True)
    if t=='t':return tuple(unpack(x)for x in v)
    if t=='a':return [unpack(x)for x in v]
    if t=='o':return {k:unpack(x)for k,x in v.items()}
    if t=='v':return v
    raise ValueError('Неизвестный тип снимка.')
def snapshot(db,opts,ctx):
    values=opts.get('values',{})
    if not isinstance(values,dict):raise ValueError('Передайте словарь значений.')
    data,unsupported={},[]
    for k,v in values.items():
        try:data[name(k)]=pack(v)
        except (TypeError,ValueError,RecursionError):unsupported.append(str(k))
    code=opts.get('code_refs',[])
    if not isinstance(code,list) or any(not isinstance(item,dict)or set(item)-{'ref','version','hash'} or 'ref'not in item for item in code):
        raise ValueError('Передайте ссылки на версии исходников.')
    env=versions(opts.get('libraries',[]))
    saved=db.put(opts['name'],jsonbytes(data),'snapshot',opts.get('if_version',0),
        {'saved':list(data),'unsupported':unsupported,'environment':env,'code_refs':code})
    return {'object':saved,'saved':list(data),'unsupported':unsupported,'environment':env,'code_refs':code}
def recover(db,p):
    snap=db.get(p['ref'],require_version=True)
    if snap['kind']!='snapshot':raise ValueError('Нужен снимок состояния.')
    env=snap['meta']['environment']
    current=versions(set(env)-{'python','implementation','platform'})
    diff={k:{'saved':v,'current':current.get(k)} for k,v in env.items()if current.get(k)!=v}
    values=db.value(snap['ref'])
    chosen=p.get('keys',list(values))
    payload={k:unpack(values[k])for k in chosen}
    return {'values':payload,'restored':list(payload),'unrestored':snap['meta']['unsupported'],
        'environment_changes':diff,'code_refs':snap['meta']['code_refs'],'source':snap['ref']}
def object_op(op,p,db,ctx):
    if op=='object.put':
        if ('path'in p)==('value'in p):raise ValueError('Передайте path либо value.')
        if 'path'in p:
            f=path_of(p['path']);kind=p.get('format',f.suffix.lower()[1:] or 'bin')
            if kind not in EXTENSIONS:kind='bin'
            if kind in ('recipe','snapshot','manifest'):raise ValueError('Для этого типа нужна профильная операция.')
            data=f;metadata={'inputs':[{'path':str(f),'sha256':filehash(f)}]}
        else:
            v=p['value'];kind='bin' if isinstance(v,bytes)else ('txt' if p.get('format')=='txt'else'json')
            data=v if isinstance(v,bytes)else (v.encode('utf8') if kind=='txt' else jsonbytes(clean(v)))
            metadata={}
        return db.put(p['name'],data,kind,p.get('if_version',0),{**metadata,'note':str(p.get('note',''))[:300]})
    if op=='object.info':return db.get(p['ref'])
    if op=='object.page':return db.page(p['ref'],p.get('start',0),p.get('count',8192))
    if op=='object.read':return {'value':db.value(p['ref']),'source':db.ref(db.row(p['ref']))}
    if op=='object.list':return db.list(p.get('name'),p.get('kind'),p.get('limit',50),p.get('offset',0),not p.get('history'))
    if op=='object.trace':return db.trace(p['ref'],p.get('depth',40))
    if op in ('object.fork','object.restore'):
        return db.alias(p['ref'],p['name'],p.get('if_version',0),op.split('.')[1])
    if op=='snapshot.save':return snapshot(db,p,ctx)
    if op=='snapshot.load':return recover(db,p)
    raise ValueError('Неизвестная операция '+op)
def table_op(op,p,db,ctx):
    from . import tables as t
    src=p.get('source')
    if op=='query':
        tables,trace=t.sources(p.get('tables',{}),db)
        q=ctx.get('code')or p.get('sql')
        if 'parameters' in p and 'bind' in p:
            raise ValueError('Передайте один набор параметров SQL, bind или parameters.')
        values=p.get('bind',p.get('parameters',[]))
        if not isinstance(values,(list,dict)):raise ValueError('Параметры SQL задаются списком или словарём.')
        table,info=t.query(q,tables,values,bool(p.get('plan')))
        lineage={'sql':q,'arguments_sha256':digest(jsonbytes(clean(values)))}
        if db is None and p.get('retain',True)and(table.num_rows>p.get('limit',20)or p.get('start',0)):
            from . import vault
            with vault(ctx,p)as writer:return t.table_result(writer,table,trace,p,lineage=lineage,**info)
        return t.table_result(db,table,trace,p,lineage=lineage,**info)
    if op=='table.write':
        if not p.get('save'):raise ValueError('Укажите имя save.')
        table,note=t.load(src,db)
        return t.table_result(db,table,[note],p)
    if op=='table.page':
        ref=p['ref']
        start=integer(p.get('start',0),0,2**53-1);limit=integer(p.get('limit',50),1,10000)
        table,note=t.load({'ref':ref},db,window=(start,limit))
        if p.get('columns'):table=table.select(p['columns'])
        paged='total'in note
        return dict(t.display(table,start=start,limit=limit,total=note.get('total'),base=start if paged else 0),source=note)
    if op=='table.check':return t.validate(t.records(src,db),p)
    if op=='table.diff':
        audit=p.get('audit',False)
        if type(audit) is not bool:raise ValueError('audit принимает только true или false.')
        return t.compare(t.records(p['before'],db),t.records(p['after'],db),p['key'],audit=audit)
    if op=='calc.total':
        from .calc import total
        return total(db,p)
    if op in ('calc.update','calc.page'):
        from .calc import calculate,page
        return (calculate if op=='calc.update'else page)(db,p)
    raise ValueError('Неизвестная операция '+op)
