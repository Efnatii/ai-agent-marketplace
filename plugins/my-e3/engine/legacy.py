"""Inspect v1 projects read-only, migrate the chosen intent, never its verdict."""
from __future__ import annotations

from . import examples,formula,projects,storage as st
from .common import digest,ensure,integer,loads,pathof,stem


def read_v1(db,rev=None):
    ensure(st.version(db)==1,'Ожидается проект MY E3 0.1')
    st.integrity(db)
    base=db.execute('SELECT * FROM base WHERE id=1').fetchone()
    ensure(base is not None,'Нет исходного контракта 0.1')
    spec=loads(base['spec'])
    ensure(digest(spec)==base['checksum'],'Повреждён исходный контракт 0.1')
    revisions={}
    for row in db.execute('SELECT * FROM revision ORDER BY id'):
        item=loads(row['intent'])
        ensure((row['parent'] is None and row['id']==1)or row['parent'] in revisions,
               'Изменена цепь редакций 0.1')
        ensure(digest([digest(spec),row['parent'],item])==row['checksum'],'Изменена редакция 0.1')
        revisions[row['id']]=item
    ensure(revisions,'Пустой проект')
    chosen=max(revisions) if rev is None else integer(rev)
    ensure(chosen in revisions,'Нет такой редакции 0.1')
    history=[]
    for build in db.execute('SELECT * FROM build ORDER BY id'):
        summary=loads(build['summary'])
        i,b=build['rev'],build['id']
        deps={r['role']:r['key']for r in db.execute(
            'SELECT role,key FROM dependency WHERE build=? ORDER BY role',(b,))}
        ensure(i in revisions and set(deps)=={'logic','timing','analog','system'},'Неполная история 0.1')
        for role,key in deps.items():
            row=db.execute('SELECT * FROM memo WHERE id=?',(key,)).fetchone()
            ensure(row is not None and row['role']==role and
                   digest([key,role,loads(row['body'])])==row['checksum'],'Ошибка этапа 0.1 '+role)
        identity=digest([build['engine'],i,digest(spec),digest(revisions[i]),summary,deps])
        ensure(identity==build['checksum'],'Повреждена сборка 0.1')
        links={(q['id'],k,summary['gates'][k])for q in spec['requirements'] for k in q['bind']}
        ensure(links=={tuple(r) for r in db.execute(
            'SELECT req,rule,status FROM binding WHERE build=?',(b,))},'Неверная привязка 0.1')
        history.append(dict(build=b,revision=i,identity=identity,state=summary['state'],
                            devices=summary['relay_count'],contacts=summary['contacts'],width=summary['width_mm']))
    return dict(format=1,read_only=True,revision=chosen,revisions=len(revisions),
                spec=spec,intent=revisions[chosen],builds=history,archived=True,manufacturing=False)


def inspect_old(db,rev=None):
    return read_v1(db,rev)


def migrate(name,destination,revision=None):
    with st.opened(name) as db:
        old=read_v1(db,revision)
    contract=old['spec']
    options=old['intent']['options']
    inputs=sorted(formula.names(formula.parse(contract['logic'])))
    out=next(k for k in ['Y','OUT','RESULT','Y_OLD','SIGNAL','OUTPUT','GRANT','Q','Q1'] if k not in inputs)
    reqs=[]
    def add(key,text,kind,**rule):
        reqs.append(dict(id='V2.'+key,text=text,source='Перенос контракта MY E3 0.1',
                         address=key,edition=str(old['revision']),check=dict(kind=kind,**rule)))
    add('INPUT','Независимые сигналы из формулы 0.1','inputs',signals=inputs)
    add('LOGIC','Проверить эквивалентность исходному условию '+contract['logic'],'function',
        output=out,expr=contract['logic'],role='control',load_ma=contract['load_ma'])
    add('TIME','Ограничения выдержки и приоритет STOP из 0.1. Отсчёт начинается с команды выхода.',
        'pulse',output=out,limits=contract['time'])
    if contract.get('analog'):
        add('ANALOG','Сохранённый гистерезис и разброс 0.1','analog',**contract['analog'])
    guard=contract.get('weld_guard')
    if guard:
        split=bool(contract.get('separate_guard'))
        add('GUARD','Проверка отключения при залипании '+guard,'guard',input=guard,output=out,
            fault='mechanism' if split else 'contact')
    rail=examples.rail()
    add('DC','Новые учебные условия DC. В 0.1 отсутствовало независимое подтверждение сопротивлений и общего тока. '
        'До расчёта подтвердите применимость условий. '+rail['text'],'supply',
        **{k:v for k,v in rail['check'].items() if k!='kind'})
    binding={'logic':'LOGIC','packing':'DC','weld':'GUARD','analog':'ANALOG'}
    binding.update({a:'TIME' for a in ('continuous','position','stop','deadline','modes','response')})
    for raw in contract['requirements']:
        origin={k:raw[k]for k in ('id','text','address','source')}
        origin['edition']=raw['revision']
        if any(b not in binding for b in raw['bind']):
            spec=dict(kind='review',outputs=[out])
        else:
            spec=dict(kind='citation',outputs=[out],rules=sorted({'V2.'+binding[k] for k in raw['bind']}))
        reqs.append(dict(**origin,check=spec))
    for key,proposal in enumerate(old['intent'].get('proposals',[]),1):
        reqs.append(dict(id='V2.PROPOSAL.'+str(key),text=proposal['text'],address=proposal['address'],
                         source=proposal['source'],edition=proposal['revision'],check=dict(kind='review',outputs=[out])))
    opts=dict(seed=options['seed'],catalog=options['catalog'],width_mm=options['width_mm'],
              max_per_signal=options['max_per_input'],timer={out:options['timer']},
              separate=[guard] if guard and options.get('separate_guard') else [],
              objectives=['width','housings'] if options['objective']=='width' else ['housings','width'],
              passes=['direct']+[k for k in options['passes']if k in ('factor','expand')]
                     +(['guard','duplicate']if 'redundant' in options['passes'] else []))
    logic={out:dict(title='Перенесённый выход',expr=old['intent']['logic'],refs=[r['id']for r in reqs])}
    return projects.new(destination,dict(requirements=reqs,logic=logic,settings=opts),
        source=dict(name=stem(name),old=old,needs_review=True,hash=digest(old)))
