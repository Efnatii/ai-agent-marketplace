"""Deterministic tabular calculations. Expressions are interpreted, never executed as Python."""
import ast
import hashlib
import operator
import re
import json
from decimal import Decimal,localcontext
from .store import text,digest,jsonbytes,name,integer,stamp,clean
from .tables import records,number
_encode=json.JSONEncoder(ensure_ascii=False,separators=(',',':'),allow_nan=False,sort_keys=True).encode
OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,ast.Mod:operator.mod}
def rounded(x,n=Decimal(0)):
    if n!=n.to_integral_value():raise ValueError('Точность округления должна быть целой.')
    return round(x,integer(int(n),0,12))
FUNCTIONS={'abs':abs,'max':max,'min':min,'round':rounded}
def decimal(v):
    if isinstance(v,bool):raise ValueError('В формуле требуется число.')
    v=number(v)
    if not v.is_finite()or abs(v.adjusted())>128:raise ValueError('Недопустимый диапазон.')
    return v
def expression(source):
    if not isinstance(source,str) or not 1<=len(source)<=2048:raise ValueError('Нужна короткая формула.')
    tree=ast.parse(source,mode='eval')
    refs=set()
    if sum(1 for _ in ast.walk(tree))>192:raise ValueError('Формула слишком сложная.')
    def build(node):
        if isinstance(node,ast.Name):refs.add(node.id);return lambda env:decimal(env[node.id])
        if isinstance(node,ast.Constant) and type(node.value)in(int,float):
            value=decimal(ast.get_source_segment(source,node)or node.value);return lambda env:value
        if isinstance(node,ast.BinOp)and type(node.op)in OPS:
            left,right,fn=build(node.left),build(node.right),OPS[type(node.op)]
            return lambda env:decimal(fn(left(env),right(env)))
        if isinstance(node,ast.UnaryOp) and type(node.op) in (ast.USub,ast.UAdd):
            val,sign=build(node.operand),-1 if isinstance(node.op,ast.USub)else 1
            return lambda env:sign*val(env)
        if isinstance(node,ast.Call)and isinstance(node.func,ast.Name)and node.func.id in FUNCTIONS and not node.keywords:
            args=[build(a)for a in node.args];fn=FUNCTIONS[node.func.id]
            return lambda env:decimal(fn(*(f(env)for f in args)))
        raise ValueError('Допустимы поля, арифметика, abs, min, max, round.')
    fn=build(tree.body)
    return fn,refs
def formulas(values):
    if not isinstance(values,dict)or not 1<=len(values)<=64:raise ValueError('Передайте от 1 до 64 формул.')
    compiled={k:expression(expr)for k,expr in values.items() if k.isidentifier()}
    if len(compiled)!=len(values):raise ValueError('Результату формулы нужно имя.')
    order=[];visiting=set()
    def visit(n):
        if n in visiting:raise ValueError('Цикл формул '+n)
        if n in order:return
        visiting.add(n)
        for dep in sorted(compiled[n][1]):
            if dep in values:visit(dep)
        visiting.remove(n);order.append(n)
    for n in values:visit(n)
    return [(n,*compiled[n])for n in order]
def prepare(opts):
    key=name(opts['key'])
    plan=opts['formulas'];nodes=formulas(plan)
    if key in plan:raise ValueError('Ключ нельзя вычислять.')
    sums=opts.get('sums',list(plan))
    if not isinstance(sums,list)or not all(type(n)is str for n in sums) or len(sums)!=len(set(sums))or not set(sums)<=set(plan):
        raise ValueError('Укажите разные названия формул итогов.')
    return key,plan,nodes,sums
def inputs(src,db):
    # Preserve exact integral and decimal input instead of round-tripping Python rows through Arrow.
    if type(src)is list:return src
    if isinstance(src,dict)and set(src)=={'rows'}and isinstance(src['rows'],list):return src['rows']
    return records(src,db)
def keyid(v):
    if type(v)not in (int,str)or not str(v).strip():raise ValueError('Нужен непустой целый либо текстовый ключ каждой строки.')
    return str(v)if type(v)is int else _encode(v)
def total(db,opts):
    if any(k in opts for k in ('changes','remove','if_version','save')):raise ValueError('Для изменений используйте calc.update.')
    key,plan,nodes,sums=prepare(opts)
    totals={k:Decimal(0)for k in sums};seen=set()
    with localcontext()as ctx:
        ctx.prec=38
        for rec in inputs(opts['source'],db):
            if type(rec)is not dict or plan.keys()&rec.keys():raise ValueError('Нужны строки без вычисляемых полей.')
            k=keyid(rec.get(key))
            if k in seen:raise ValueError('Повтор идентификатора '+k)
            seen.add(k);env=rec.copy()
            for label,fn,_ in nodes:
                try:v=env[label]=fn(env)
                except Exception as e:raise ValueError('Строка '+k+', формула '+label+' · '+str(e))from e
                if label in totals:totals[label]+=v
    return {'count':len(seen),'totals':{k:str(v)for k,v in totals.items()},'persisted':False}
def calculate(db,opts):
    ident=name(opts['name']);key,plan,nodes,sums=prepare(opts)
    signature=digest(jsonbytes(['arithmetic-v1',key,plan,sums]))
    patch='changes'in opts
    if patch==('source'in opts):raise ValueError('Передайте source или changes.')
    rows=opts['changes']if patch else inputs(opts['source'],db)
    if not isinstance(rows,list):raise ValueError('Нужен список изменений.')
    point=db.checkpoint('calc:'+ident)
    cutoff=integer(opts.get('limit',100),1,10000)
    db.db.execute('CREATE TABLE IF NOT EXISTS calc_rows (task TEXT NOT NULL, id TEXT NOT NULL, row TEXT NOT NULL, val TEXT NOT NULL, PRIMARY KEY(task,id))')
    with db.transaction(),localcontext()as ctx:
        ctx.prec=38
        if point!=db.checkpoint('calc:'+ident):raise ValueError('За время подготовки версия изменилась.')
        prev=point[1]if point else {'version':0,'count':0}
        old=prev['version'];compatible=bool(point and point[0]==signature)
        if patch and not compatible:raise ValueError('После изменения формул нужно передать весь источник.')
        if integer(opts.get('if_version',0),0,2**53-1)!=old:raise ValueError(f'Расчёт {ident} изменился. Нужна версия {old}.')
        totals={k:Decimal(prev['totals'][k]) if compatible else Decimal(0) for k in sums}
        count=prev['count']if compatible else 0
        if not compatible:db.db.execute('DELETE FROM calc_rows WHERE task=?',(ident,))
        before={} if patch else {r[0]:(r[1],r[2]) for r in db.db.execute('SELECT id,row,val FROM calc_rows WHERE task=?',(ident,))}
        touched=set();delta=[];calc_count=0;cell_count=0;changed=0
        def record(key_value,before,after):
            nonlocal changed
            changed+=1
            if len(delta)<cutoff:delta.append({'key':key_value,'before':before,'after':after})
        def take(i):
            if i in touched:raise ValueError('Повтор идентификатора '+i)
            touched.add(i)
            if not patch:return before.pop(i,None)
            return db.db.execute('SELECT row,val FROM calc_rows WHERE task=? AND id=?',(ident,i)).fetchone()
        inserts=[]
        def flush():
            if inserts:
                db.db.executemany('INSERT OR REPLACE INTO calc_rows VALUES(?,?,?,?)',inserts)
                inserts.clear()
        for rec in rows:
            if not isinstance(rec,dict) or rec.keys()&plan.keys():raise ValueError('Формулы не должны перекрывать входные поля.')
            k=keyid(rec.get(key));known=take(k)
            r=rec if all(type(a)is str and type(b)in(int,str,bool,type(None))for a,b in rec.items())else clean(rec)
            if known and patch:r={**json.loads(known[0]),**r}
            raw=_encode(r)
            if known and known[0]==raw:continue
            previous=json.loads(known[1]) if known else {}
            old_input=json.loads(known[0])if known else {}
            modified={x for x in r.keys()|old_input.keys() if x not in r or x not in old_input or type(r[x])!=type(old_input[x]) or r[x]!=old_input[x]}if known else set()
            vals=dict(previous);computed=False;env={**r,**vals}
            for label,fn,deps in nodes:
                if known and not deps.intersection(modified):continue
                try:
                    env[label]=answer=fn(env)
                    v=str(answer)
                except Exception as error:raise ValueError('Строка '+k+', формула '+label+' · '+str(error))from error
                cell_count+=1;computed=True
                if vals.get(label)!=v:
                    modified.add(label)
                    if label in totals:totals[label]+=answer-Decimal(vals[label])if label in vals else answer
                    vals[label]=v
            calc_count+=int(computed)
            if not known:count+=1
            record(r[key],previous if known else None,vals)
            inserts.append((ident,k,raw,_encode(vals)))
            if len(inserts)>=512:flush()
        flush()
        if patch:
            deletions=[]
            for value in opts.get('remove',[]):
                k=keyid(value);v=take(k)
                if not v:raise KeyError('Не найдена удаляемая строка '+k)
                deletions.append((k,v))
        else:deletions=before.items()
        for k,v in deletions:
            previous=json.loads(v[1])
            for label in totals:totals[label]-=Decimal(previous[label])
            db.db.execute('DELETE FROM calc_rows WHERE task=? AND id=?',(ident,k))
            count-=1;record(json.loads(k),previous,None)
        rev=old+int(not compatible or bool(changed))
        summary={'version':rev,'count':count,'totals':{k:str(v) for k,v in totals.items()},'key':key,'formulas':plan,'sums':sums}
        if rev!=old:db.save_point('calc:'+ident,signature,summary)
        return dict(summary,changes=delta,changed=changed,calculated_rows=calc_count,
                    calculated_cells=cell_count,reused_rows=count-calc_count,
                    delta_truncated=changed>cutoff)
def page(db,opts):
    ident=name(opts['name']);point=db.checkpoint('calc:'+ident)
    if not point:raise KeyError('Нет расчёта '+ident)
    m=point[1];rev=integer(opts['version'],1,2**53-1)
    if rev!=m['version']:raise ValueError('Расчёт изменился.')
    start=integer(opts.get('start',0),0,m['count']);n=integer(opts.get('limit',50),1,5000)
    records=[{**json.loads(r[0]),**json.loads(r[1])}for r in db.db.execute(
        'SELECT row,val FROM calc_rows WHERE task=? ORDER BY id LIMIT ? OFFSET ?',(ident,n,start))]
    if db.checkpoint('calc:'+ident)!=point:raise ValueError('Во время чтения изменился расчёт.')
    return {'rows':records,'version':rev,'total':m['count'],'next':start+n if start+n<m['count']else None}
