"""Checked local recipes. All executable steps are data transforms on caller-provided input.
Source attachments are inert. External tools are bound by the caller, never auto-approved by a package.
"""
import json,os,re,hashlib,uuid,datetime,zipfile,importlib.metadata,sys
from pathlib import Path
from .store import clean,digest,filehash,integer,jsonbytes,name,path_of,stamp,text
from . import VERSION
FORMAT='native.recipe.v1'
OPERATIONS={'pick','group','value','sum','require','validate','query','compare','child','merge','select','sort','engineering','template','binding'}
def key_of(v):return digest(jsonbytes(clean(v)))
def point_key(v):
    if not isinstance(v,str)or not v or len(v)>192:raise ValueError('Укажите идентификатор контрольной точки (1…192 символа).')
    return v
def point(db,p,write=False):
    k=point_key(p['id']);version=key_of(p['version'])
    if write:
        packed=text({'value':p['value'],'sha256':key_of(p['value'])})
        if len(packed.encode('utf8'))>4*1024**2:raise ValueError('Сохраните большой результат как объект и передайте ссылку.')
        with db.transaction():
            if 'previous'in p:
                rec=db.db.execute('SELECT version FROM checkpoints WHERE id=?',(k,)).fetchone()
                if (rec[0]if rec else None)!=p['previous']:raise ValueError('Контрольная точка перезаписана.')
            db.db.execute('INSERT OR REPLACE INTO checkpoints VALUES(?,?,?,?)',(k,version,packed,stamp()))
        return {'id':k,'version':version,'saved':True}
    rec=db.db.execute('SELECT * FROM checkpoints WHERE id=?',(k,)).fetchone()
    if not rec or rec['version']!=version:return {'hit':False,'reason':'changed'if rec else'missing'}
    data=json.loads(rec['value'])
    if data['sha256']!=key_of(data['value']):raise ValueError('Изменено содержимое контрольной точки.')
    return {'hit':True,'version':version,'value':data['value'],'saved':rec['saved']}
def get(obj,path):
    if isinstance(path,str):path=path.split('.')if path else[]
    if not isinstance(path,list):raise ValueError('Путь должен быть массивом или именем.')
    for key in path:
        if isinstance(obj,list):
            i=int(key)
            if i<0 or i>=len(obj):raise IndexError('Индекс отсутствует.')
            obj=obj[i]
        elif isinstance(obj,dict):obj=obj[key]
        else:raise ValueError('Нельзя спуститься в это поле.')
    return obj
def resolve(t,params,values):
    if isinstance(t,list):return [resolve(x,params,values)for x in t]
    if not isinstance(t,dict):return t
    if set(t)=={'$param'}:return get(params,t['$param'])
    if set(t)=={'$step'}:return get(values,t['$step'])
    if set(t)=={'$literal'}:return t['$literal']
    return {k:resolve(v,params,values)for k,v in t.items()}
def refs(t):
    if isinstance(t,list):
        for v in t:yield from refs(v)
    elif isinstance(t,dict):
        if set(t)=={'$literal'}:return
        if set(t)=={'$step'}:
            k=t['$step']
            yield k.split('.')[0]if isinstance(k,str)else k[0]
        else:
            for v in t.values():yield from refs(v)
def parameters(a,b):
    before={};after={};locations={}
    def walk(x,y,trail):
        if text(x)==text(y):return x
        if isinstance(x,dict)and isinstance(y,dict)and set(x)==set(y):
            return {k:walk(x[k],y[k],trail+[k])for k in x}
        if isinstance(x,list)and isinstance(y,list)and len(x)==len(y):
            return [walk(v,y[j],trail+[j])for j,v in enumerate(x)]
        n=re.sub(r'[^\w]','_',str(trail[-1]if trail else 'value'))
        key=n;counter=1
        while key in before:
            counter+=1;key=n+'_'+str(counter)
        before[key]=x;after[key]=y;locations[key]=trail
        return {'$param':key}
    d=walk(a,b,[])
    if resolve(d,before,{})!=a or resolve(d,after,{})!=b:raise ValueError('В данных есть служебные ключи шаблона.')
    return {'template':d,'locations':locations,'before':before,'after':after}
def normalize(p):
    d={'schema':FORMAT,'name':name(p['name']),'description':str(p.get('description',''))[:2048],
       'steps':p['steps'],'tests':p['tests'],'dependencies':p.get('dependencies',{}),
       'sources':p.get('sources',[]),'libraries':p.get('libraries',{}),'tags':p.get('tags',[])}
    if not isinstance(d['steps'],list)or not 1<=len(d['steps'])<=512:raise ValueError('Нужно 1…512 шагов.')
    if not isinstance(d['tests'],list)or not 1<=len(d['tests'])<=80:raise ValueError('Рецепту нужен проверочный пример с ожидаемым результатом.')
    if type(d['dependencies'])is not dict or any(not isinstance(h,str)or not re.fullmatch('[0-9a-f]{64}',h)for h in d['dependencies'].values()):raise ValueError('Для каждой зависимости укажите имя и хеш.')
    if type(d['libraries'])is not dict:raise ValueError('Задайте точные версии библиотек.')
    if not isinstance(d['sources'],list)or any(type(s)is not dict or not s.get('language') or not isinstance(s.get('source'),str)for s in d['sources']):raise ValueError('Нужны исходники и языки.')
    if not isinstance(d['tags'],list) or any(type(t)is not str for t in d['tags']):raise ValueError('Нужен список тегов.')
    done=set()
    for step in d['steps']:
        ident=name(step['id']);op=step['op']
        if ident in done or '.'in ident or op not in OPERATIONS:raise ValueError('Неизвестное действие или повтор имени '+ident)
        if any(k not in done for k in refs(step.get('inputs',{}))):raise ValueError('Шаг ссылается на неизвестный или более поздний результат.')
        if op=='child'and step.get('name')not in d['dependencies']:raise ValueError('Не указана версия дочернего рецепта.')
        if op=='binding'and not step.get('name'):raise ValueError('Для внешнего вызова нужно имя привязки.')
        done.add(ident)
    if len(jsonbytes(d))>4*1024**2:raise ValueError('Уменьшите проверочные данные. Предел рецепта 4 МиБ.')
    return d
def lookup(db,ref):
    r=db.row(ref)
    if r['kind']!='recipe':raise ValueError('Указатель ведёт не на рецепт.')
    meta=db.describe(r);recipe=normalize(db.value(meta['ref']))
    if meta['ref']['hash']!=key_of(recipe):raise ValueError('Версия рецепта повреждена.')
    return recipe,meta['ref']
def library_check(d):
    versions={'native':VERSION,'python':sys.version.split()[0]}
    for k,v in d['libraries'].items():
        k=name(k);actual=importlib.metadata.version(k)
        if v!=actual:raise ValueError('Требуется '+k+' '+str(v)+', установлено '+actual)
        versions[k]=actual
    return versions
def dependency(db,n,h,packages):
    if packages is not None and n in packages:
        found=packages[n]
        if key_of(found)!=h:raise ValueError('Не совпадает зависимость '+n)
        return found
    row=db.db.execute("SELECT rev FROM objects WHERE name=? AND hash=? AND kind='recipe' ORDER BY rev DESC LIMIT 1",(name(n),h)).fetchone()
    if not row:raise ValueError('Нет проверенной зависимости '+n)
    return lookup(db,{'name':n,'version':row[0],'hash':h})[0]
def gather(db,d,packages=None):
    found={};stack=set()
    def visit(x):
        k=x['name']
        if k in stack or len(stack)>30:raise ValueError('Цикл или слишком глубокая вложенность '+k)
        if k in found:
            if key_of(found[k])!=key_of(x):raise ValueError('Несогласованные версии '+k)
            return
        stack.add(k)
        for n,h in x['dependencies'].items():visit(dependency(db,n,h,packages))
        stack.remove(k);found[k]=x
    visit(d)
    return found
def rows(value):
    if type(value)is not list or any(type(x)is not dict for x in value):raise ValueError('Требуется список строк с именованными полями.')
    return value
def transform(step,inp,modules,tst=False):
    from . import tables
    from .tables import number as dec
    op=step['op']
    if op in ('value','template'):return inp
    if op=='pick':return get(inp['value'],inp['path'])
    if op=='require':
        if not inp['condition']:raise ValueError(inp.get('message','Условие не выполнено.'))
        return inp.get('value',True)
    if op=='select':return [{k:r[k]for k in inp['columns']}for r in rows(inp['rows'])]
    if op=='sort':return sorted(rows(inp['rows']),key=lambda r:r[inp['key']],reverse=bool(inp.get('reverse')))
    if op=='sum':return str(sum((dec(r[inp['field']])for r in rows(inp['rows'])),dec(0)))
    if op=='group':
        groups={}
        for r in rows(inp['rows']):groups.setdefault(str(r[inp['key']]),[]).append(r)
        return groups
    if op=='merge':
        out={}
        for row in rows(inp):
            if set(row)&set(out):raise ValueError('Совпадающие имена полей.')
            out.update(row)
        return out
    if op=='query':
        tableset={name(n):tables.from_rows(rows(t))for n,t in inp.get('tables',{}).items()}
        t,_=tables.query(inp['sql'],tableset,inp.get('bind',[]))
        return clean(t.to_pylist())
    if op=='compare':return tables.compare(rows(inp['before']),rows(inp['after']),inp['key'])
    if op=='validate':return tables.validate(rows(inp['rows']),inp)
    if op=='engineering':
        from .documents import engineering
        for key in ('source','evidence'):rows(inp.get(key,[]))
        if type(inp.get('requirements',[]))is not list:raise ValueError('Передайте список обозначений.')
        return engineering(inp,None)
    if op=='child':return evaluate(modules[step['name']],inp,modules,tst=tst)['value']
    if op=='binding':
        if not tst:raise ValueError('Запустите рецепт в Code Mode с явно указанными привязками.')
        if 'fixture'not in step:raise ValueError('Укажите имитируемый ответ в fixture.')
        return step['fixture']
    raise ValueError('Операция отсутствует.')
def evaluate(d,params,modules,db=None,run=None,resume=False,tst=False):
    import time
    from .objects import versions
    values={};trace=[];identity=key_of(d)
    vf=library_check(d)
    auto={'query':['duckdb','pyarrow'],'engineering':['pyarrow']}
    for x in modules.values():
        if x!=d:library_check(x)
        for step in x['steps']:vf.update(versions(auto.get(step['op'],())))
    for step in d['steps']:
        i=step['id'];start=time.perf_counter_ns()
        point_id='recipe/'+key_of([run,d['name'],i])
        try:
            inp=resolve(step.get('inputs',{}),params,values)
            version=key_of([vf,step,d['dependencies'],inp])
            opts={'id':point_id,'version':version}
            reuse=point(db,opts)if resume and step.get('reuse',True)else {}
            if reuse.get('hit'):v=reuse['value']
            else:
                v=clean(transform(step,inp,modules,tst))
                if db and run and step.get('reuse',True):
                    if len(jsonbytes(v))<3900000:point(db,{**opts,'value':v},True)
                    else:opts['large']=True
            values[i]=v
            trace.append({'id':i,'reused':reuse.get('hit',False),'large':opts.get('large',False),'ms':round((time.perf_counter_ns()-start)/1e6,3),'hash':key_of(v)})
        except Exception as exc:
            if tst or not run:raise
            return {'ok':False,'failed':i,'error':str(exc),'run_id':run,'trace':trace,'hash':identity}
    return {'ok':True,'value':v,'trace':trace,'hash':identity,'run_id':run}
def test_one(d,modules):
    count=0
    for num,case in enumerate(d['tests'],1):
        if 'expected'not in case:raise ValueError('Нет expected в тесте '+str(num))
        result=evaluate(d,case.get('params',{}),modules,tst=True)
        if key_of(get(result['value'],case.get('path',[])))!=key_of(case['expected']):
            raise ValueError('Проверочный пример '+str(num)+' не совпал в '+d['name'])
        count+=1
    return {'name':d['name'],'tests':count,'hash':key_of(d),'bindings':[s['name']for s in d['steps']if s['op']=='binding']}
def install(db,d,p):
    modules=gather(db,d)
    check=test_one(d,modules)
    saved=db.put(d['name'],jsonbytes(d),'recipe',p.get('if_version',0),
          {'description':d['description'],'dependencies':d['dependencies'],'tags':d['tags'],'tests':check['tests'],'sources':len(d['sources'])})
    return {**check,'object':saved,'impacted':impact(db,d['name'])['affected']}
def catalog(db,history=False):
    start=0
    while start is not None:
        part=db.list(kind='recipe',limit=100,offset=start,latest=not history)
        yield from part['objects']
        start=part['next']
def impact(db,n):
    graph={e['ref']['name']:e['meta'].get('dependencies',{})for e in catalog(db)}
    levels={name(n):0};affected=[]
    while True:
        layer=[k for k in graph if k not in levels and set(graph[k])&set(levels)]
        if not layer:break
        for k in layer:levels[k]=min(levels[t] for t in graph[k] if t in levels)+1
        affected.extend(layer)
    return {'affected':affected,'levels':levels,'edges':[{'from':k,'to':v,'hash':h}for k in levels for v,h in graph.get(k,{}).items()]}
def retest(db,d,parents):
    result=[test_one(d,gather(db,d))]
    overrides={d['name']:d}
    if parents:
        for n in impact(db,d['name'])['affected']:
            spec=lookup(db,n)[0];mods=gather(db,spec)
            mods.update(overrides)
            try:check=test_one(spec,mods)
            except Exception as e:check={'name':n,'error':str(e)}
            result.append(check);overrides[n]=spec
    return {'ok':not any('error'in check for check in result),'tests':result}
def portable(db,d):
    pkg={'format':FORMAT,'root':d['name'],'recipes':gather(db,d)}
    return {**pkg,'sha256':key_of(pkg)}
def ingest(db,p):
    if 'path'in p:
        f=path_of(p['path'])
        if f.stat().st_size>16*1024**2:raise ValueError('Пакет превышает 16 МиБ.')
        package=json.loads(f.read_bytes())
    else:package=dict(p['package'])
    actual=package.pop('sha256')
    if not actual==key_of(package) or package.get('format')!=FORMAT:raise ValueError('Контрольная сумма пакета не совпадает.')
    if p.get('sha256',actual)!=actual:raise ValueError('Пакет не прошёл внешнюю проверку.')
    recipes={name(k):normalize(v)for k,v in package['recipes'].items()}
    if not 1<=len(recipes)<=100 or any(k!=v['name']for k,v in recipes.items()):raise ValueError('Имена пакета не согласованы.')
    root=recipes[package['root']];bundle=gather(db,root,recipes)
    if set(bundle)!=set(recipes):raise ValueError('Неявные зависимости пакета.')
    checks=[test_one(d,bundle)for d in bundle.values()]
    dest=name(p.get('name',root['name']))
    if dest!=root['name']:
        if dest in bundle:raise ValueError('Конфликт имён при импорте.')
        root['name']=dest
    todo=[]
    for d in bundle.values():
        if db._head(d['name']):
            saved=db.row(d['name'])
            if saved['hash']==key_of(d) and saved['kind']=='recipe':continue
            raise ValueError('Имя уже занято другой версией '+d['name'])
        todo.append(d)
    if p.get('validate_only'):return {'checks':checks,'verified':actual,'pending':[d['name']for d in todo]}
    ids=[]
    for d in todo:ids.append(install(db,d,{})['object']['ref'])
    return {'checks':checks,'verified':actual,'installed':ids,'root':dest}
def recipe_op(op,p,db,ctx):
    if op in ('checkpoint.get','checkpoint.put'):
        if str(p.get('id','')).startswith('recipe/'):raise ValueError('Это пространство принадлежит проверенным рецептам.')
        return point(db,p,op=='checkpoint.put')
    if op=='recipe.parameters':return parameters(p['before'],p['after'])
    if op=='recipe.save':return install(db,normalize(p),p)
    if op=='recipe.import':return ingest(db,p)
    if op=='recipe.search':
        words=p.get('query','').casefold().split()
        results=[]
        for r in catalog(db,p.get('history',False)):
            if all(w in (r['ref']['name']+' '+text(r['meta'])).casefold()for w in words):results.append(r)
        return {'matches':results[:integer(p.get('limit',30),1,500)],'count':len(results)}
    if op=='recipe.impact':return impact(db,name(p['name']))
    d,ref=lookup(db,p['ref'])
    if op=='recipe.plan':return {'steps':d['steps'],'ref':ref,'tests':len(d['tests']),'dependencies':d['dependencies']}
    if op=='recipe.test':return retest(db,d,p.get('dependents',False))
    if op=='recipe.export':
        pack=portable(db,d)
        if 'path'in p:
            f=Path(p['path'])
            if not f.is_absolute()or f.suffix.lower()!='.json':raise ValueError('Абсолютный путь нового файла JSON.')
            with f.open('xb')as out:out.write(jsonbytes(pack))
            return {'path':str(f),'sha256':pack['sha256'],'file_sha256':filehash(f),'count':len(pack['recipes'])}
        return pack
    if op in ('recipe.run','recipe.resume'):
        run=name(p['run_id'])if 'run_id'in p else None
        if op=='recipe.resume'and not run:raise ValueError('Передайте run_id исходного расчёта.')
        params=dict(p.get('params',{}))
        for k,v in p.get('tables',{}).items():
            from .tables import records
            if k in params:raise ValueError('Совпали имена параметра и таблицы.')
            params[name(k)]=clean(records(v,db))
        return evaluate(d,params,gather(db,d),db,run,op.endswith('resume'))
    raise ValueError('Неизвестная операция рецептов.')
