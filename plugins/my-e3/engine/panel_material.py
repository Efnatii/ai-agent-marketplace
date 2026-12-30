"""Separate a document identity check from a keyed replay of an actual load table."""
import csv
from collections import Counter
import io
from math import isfinite
from .common import string,fields,number,ensure,digest
from .panel_source import _file,LIMIT

KEYS=('mode','family','area','profile','unit')


def reconcile(rows,raw,spec,limit=20):
    fields(spec,('keys','values','tolerance_a','unit'),('map_note','scope'))
    fields(spec['keys'],KEYS)
    values=spec['values']
    ensure(type(values) is list and values,'Задайте столбцы токов в порядке расчётной модели')
    names=[spec['keys'][k] for k in KEYS]+values
    for v in names:string(v,200)
    ensure(len(set(names))==len(names),'Повтор измерения в описании столбцов')
    ensure(spec['unit']=='A','Укажите токи в амперах')
    if 'map_note'in spec:string(spec['map_note'],600)
    tol=number(spec['tolerance_a'],0,1)
    def amp(v):
        ensure(type(v) in (str,int,float),'Отсутствует число')
        try:r=float(v)
        except (ValueError,TypeError) as err:raise ValueError('Нужно однозначное числовое значение в амперах')from err
        ensure(isfinite(r),'Ток должен быть конечным')
        return r
    def collect(records,fn):
        result={}
        for i,v in enumerate(records,1):
            key,measures=fn(v)
            ensure(all(type(k) is str and k.strip() for k in key[:-1]),'Не задан режим')
            ensure(key not in result,'Повтор ключа режима · '+str(key)[:170])
            ensure(len(measures)==len(values),'Разная размерность в строке '+str(i))
            result[key]=[amp(n)for n in measures]
        return result
    t=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''),delimiter='\t',strict=True)
    titles=t.fieldnames or []
    ensure(len(titles)==len(set(titles)) and set(names)<=set(titles),'Пропуск или повтор заголовка таблицы')
    def key(v):
        ensure(None not in v and None not in v.values(),'Разная ширина строк в источнике')
        a=[v[spec['keys'][k]] for k in KEYS]
        return (*a[:-1],amp(a[-1])),[v[k]for k in values]
    external=collect(t,key)
    computed=collect(rows,lambda v:((*[v[k]for k in KEYS[:-1]],amp(v['unit'])),v['peak']))
    same=sorted(external.keys()&computed.keys())
    omitted=sorted(external.keys()-computed.keys())
    new=sorted(computed.keys()-external.keys())
    maxima=[0.0]*len(values)
    top=[None]*len(values)
    bad=Counter()
    examples=[]
    for k in same:
        for i,(l,r) in enumerate(zip(external[k],computed[k],strict=True)):
            error=abs(r-l)
            if error>maxima[i]:maxima[i]=error;top[i]=k
            if error>tol:
                bad[values[i]]+=1
                if len(examples)<limit:examples.append(dict(mode=k,column=values[i],reference_a=l,model_a=r,delta_a=r-l))
    return dict(passed=bool(same) and not (bad or omitted or new),keys=KEYS,
                external=len(external),model=len(computed),common=len(same),comparisons=len(same)*len(values),
                changed=sum(bad.values()),errors=dict(bad),missing=len(omitted),added=len(new),
                uncomputed=omitted[:limit],additional=new[:limit],examples=examples,
                columns=[dict(label=k,peak_position=i,maximum_error_a=maxima[i],mode=top[i]) for i,k in enumerate(values)],
                tolerance_a=tol,mapping=spec.get('map_note'),accepted=False,test_key=digest(spec))


def inputs(assembly):
    """Report observable revisions, without inferring causality from a correlation."""
    facts={}
    for m in assembly['editor']['intent'].get('modules',[]):
        for kind in ('measures','modes','duties'):
            for r in m.get(kind,[]):
                prefix=(kind,r['id'])
                values=r.get('values',{}) if kind!='duties' else r
                for field,value in values.items():
                    if field in ('source','title','refs','note','reference','id'):continue
                    facts[(*prefix,field)]=value
    for d in assembly['results'].get('network',{}).get('devices',[]):
        if 'idle_w' in d:
            facts['devices',d['id'],'idle_w']=d['idle_w']
    return facts


def changed_settings(prior,b,limit):
    left,right=inputs(prior),inputs(b)
    missing=object()
    keys=[key for key in left.keys()|right.keys() if left.get(key,missing)!=right.get(key,missing)]
    def val(value):
        if type(value)in (dict,list):return {'digest':digest(value)}
        return value
    return dict(count=len(keys),changes=[
        dict(field=key,was=val(left.get(key)),now=val(right.get(key)),
             before=key in left,after=key in right)
        for key in sorted(keys)[:limit]],complete=len(keys)<=limit,causal_proof=False)


def compare(name,file,sha256,mapping,build_id=None,limit=20,base_build=None):
    from .panel_reader import header,select
    src=_file(file,sha256,('.tsv',),LIMIT)
    b=select(dict(name=name,build_id=build_id))
    reg=b['editor']['intent']['registry']
    pin=reg['source'].get('references',{}).get(file)
    ensure(not pin or pin==sha256,'Приложение не совпадает с закреплённой редакцией')
    scope=mapping.get('scope','electrical')
    ensure(scope in ('electrical','sized_electrical') and scope in b['results'],'Отсутствует указанное семейство нагрузок')
    size=min(limit,100)
    output=dict(**header(b),file=file,sha256=sha256,pinned_reference=bool(pin),stage=scope,source_matches=True,
                **reconcile(b['results'][scope],src,mapping,size))
    if base_build is not None:
        prior=select(dict(name=name,build_id=base_build))
        ensure(scope in prior['results'],'Отсутствует семейство нагрузок в прежней сборке')
        ref=reconcile(prior['results'][scope],src,mapping,size)
        output['baseline']=dict(**header(prior),**ref)
        output['settings']=changed_settings(prior,b,size)
    return output
