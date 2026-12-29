"""P0 requirements, P1 amendments, P2 constraints and P3 logic.

A P1 record can supersede a single active record. Split a multi-clause
requirement into atomic records before changing just one of its conditions.
"""
from __future__ import annotations
from copy import deepcopy

import networkx as nx
from . import formula,library,timer,equipment,device_checks
from .common import (allowed,digest,ensure,fields,integer,number,pick,rid,
                     sequence,string,symbol,unique)

KINDS = ('inputs','selector','function','supply','guard','mutex','analog','pulse',
         'equipment','settle','hardware','review','citation','separation')
GOALS = ('width','housings','coil_ma','price','warnings','contacts')
ORIGIN=('id','text','source','address','edition')
DEFAULT_SETTINGS = {
    'seed':27,'objectives':['housings','width','coil_ma'],'passes':list(library.DEFAULT_PASSES),
    'catalog':['P1','P2','P4'],'families':{},'products':{},'separate':[],
    'width_mm':500,'max_per_signal':4,'budget':16,'workers':2,
    'explore':['priority','width','separate'],'bands':{},'timer':{},
    'focus':[],'rounds':1,'transition_limit':8192,
}


def interval(v,low=0,high=1000000):
    ensure(type(v) is list and len(v)==2,'Ожидается пара значений')
    integer(v[0],low,high)
    integer(v[1],v[0],high)


def signals(names,n=16):
    for v in unique(names,n):
        symbol(v)


def check_rule(c):
    ensure(type(c) is dict,'Нужно задать проверяемое условие')
    k=pick(c.get('kind'),KINDS)
    def shape(*required):
        fields(c,('kind',*required))
    if k=='function':
        fields(c,('kind','output','expr','load_ma','role'),('receiver',))
        pick(c.get('receiver','resistive'),equipment.LOADS)
        symbol(c['output'])
        formula.parse(string(c['expr'],400))
        number(c['load_ma'],1,50)
        pick(c['role'],library.ROLES)
    elif k in ('inputs','selector'):
        fields(c,('kind','signals'),('operators',) if k=='inputs' else ())
        signals(c['signals'],8)
        if k=='inputs':
            equipment.check_inputs(c)
        if k=='selector':
            ensure(len(c['signals'])>=2,'Переключателю нужны как минимум два положения')
    elif k=='supply':
        fields(c,('kind','mv','limit_ma','min_mv','feed_mohm','contact_mohm','width_mm'),('r_minus_pct',))
        integer(c.get('r_minus_pct',0),0,50)
        ensure(integer(c['mv'],24000,24000)==24000,'Поддерживается только модель 24 В DC')
        integer(c['min_mv'],1000,24000)
        integer(c['limit_ma'],1,20000)
        integer(c['feed_mohm'],1,100000)
        integer(c['contact_mohm'],1,10000)
        number(c['width_mm'],.1,10000)
    elif k=='guard':
        shape('output','input','fault')
        symbol(c['output'])
        symbol(c['input'])
        pick(c['fault'],('contact','mechanism'))
    elif k=='separation':
        shape('outputs','skew_us','tolerance_us','minimum_us')
        signals(c['outputs'])
        integer(c['skew_us'],0,1000000)
        integer(c['tolerance_us'],0,1000000)
        integer(c['minimum_us'],1,1000000)
    elif k=='mutex':
        shape('outputs')
        signals(c['outputs'])
        ensure(len(c['outputs'])>=2,'Для блокировки нужны разные выходы')
    elif k=='analog':
        shape('signal','units','off_at','on_at','noise','tolerance','low','high')
        symbol(c['signal'])
        string(c['units'],18)
        for key in ('noise','tolerance','off_at','on_at'):
            integer(c[key],0,1000000)
        ensure(c['off_at']<c['on_at'],'Нет области гистерезиса')
        interval(c['low'])
        interval(c['high'])
        ensure((c['low'][1]-c['low'][0]+1)*(c['high'][1]-c['high'][0]+1)<=4096,
               'Более 4096 пар порогов')
    elif k=='pulse':
        shape('output','limits')
        symbol(c['output'])
        fields(c['limits'],timer.DEFAULT)
        timer.check_time(c['limits'])
    elif k=='settle':
        shape('output','max_ms')
        symbol(c['output'])
        integer(c['max_ms'],1,1000000)
    elif k=='equipment':
        device_checks.validate(c)
    elif k=='hardware':
        shape('signal','families','separate')
        symbol(c['signal'])
        allowed(c['families'],library.FAMILIES)
        ensure(type(c['separate']) is bool,'separate имеет тип boolean')
    elif k=='review':
        shape('outputs')
        signals(c['outputs'])
    elif k=='citation':
        shape('outputs','rules')
        signals(c['outputs'])
        for key in unique(c['rules'],32):
            rid(key)
    return k


def record(r,change=False):
    if not change:
        fields(r,(*ORIGIN,'check'))
    else:
        fields(r,(*ORIGIN,'level','action','target','reason','state'),('check','review'))
        integer(r['level'],1,2)
        string(r['reason'],1500)
        pick(r['state'],('pending','accepted','rejected'))
        if r['state']!='pending':
            string(r.get('review'),1500)
        else:
            ensure('review' not in r,'У предложения ещё нет решения')
        a=pick(r['action'],('add','replace','cancel','clarify'))
        if a=='add':
            ensure(r['target'] is None,'Для дополнения без замещения укажите target=null')
        else:
            rid(r['target'])
        ensure(('check'in r)==(a in ('add','replace')),
               'Новая проверка требуется только для добавления или замены')
        if r['level']==2:
            ensure(a in ('add','clarify'),'Проектное решение не вправе отменять требования')
            if a=='add':
                ensure(r['check'].get('kind') in ('equipment','hardware','settle','mutex','guard','review','separation'),
                       'Решение P2 может только вводить дополнительные ограничения')
    rid(r['id'])
    for k,n in zip(ORIGIN[1:],(3500,350,240,100)):
        string(r[k],n)
    if 'check' in r:
        check_rule(r['check'])


def logic_entry(out,item):
    symbol(out)
    fields(item,('expr','refs','title'))
    formula.parse(string(item['expr'],400))
    string(item['title'],80)
    for i in unique(item['refs'],100):
        rid(i)


def collect(intent):
    """Collapse pinned ancestors. Identical records in a diamond occur once."""
    rows={'requirements':{},'changes':{},'logic':{},'cards':{}}
    kit=intent.get('bundle',{})
    base=kit.get('cards',library.DEFAULTS)
    for parent in [{'snapshot':dict(cards=base)},*intent['parents'],{'snapshot':intent['local']}]:
        s=parent['snapshot']
        for group,key in [('requirements','id'),('changes','id'),('cards','code')]:
            for entry in s.get(group,[]):
                old=rows[group].setdefault(entry[key],entry)
                ensure(old==entry,'Разные варианты одного ID '+str(entry[key]))
        for name,body in s.get('logic',{}).items():
            if 'uid' in parent:
                old=rows['logic'].setdefault(name,body)
                ensure(old==body,'Несогласованные родители для '+name)
            else:
                rows['logic'][name]=body
    return {k:list(v.values()) if k!='logic' else v for k,v in rows.items()}


def resolve(source):
    active={}
    history={}
    pending=[]
    affected={}
    for row in sequence(source['requirements'],2000,True):
        record(row)
        ensure(row['id'] not in history,'Повтор исходного ID')
        active[row['id']]=row
        history[row['id']]=row
    for row in sequence(source['changes'],2000,True):
        record(row,True)
        key=row['id']
        ensure(key not in history,'Повтор ID решения '+key)
        history[key]=row
        target=row['target']
        if row['state']=='rejected':
            continue
        if target is not None:
            ensure(target in history and target!=key, 'Не найдено предыдущее основание '+target)
        if row['state']=='pending':
            pending.append(key)
            continue
        if target is not None:
            ensure(target in active,'Уже отменено или заменено основание '+target)
            if row['level']==1:
                ensure(active[target].get('level')!=2,'Изменение P1 должно ссылаться на исходное требование или P1')
            affected[key]=target
        if row['action'] in ('replace','cancel'):
            if row['action']=='replace':
                old=active[target]['check']
                replacement=row['check']
                ensure(old['kind']==replacement['kind'],'Разные виды условия требуют явной отмены и добавления')
                for attr in ('signal','output','input'):
                    ensure(old.get(attr)==replacement.get(attr),'Смену адресата оформите отменой и добавлением')
            del active[target]
        if 'check' in row:
            active[key]=row
    return active,history,pending,affected


def options(raw,lib):
    fields(raw,(),DEFAULT_SETTINGS)
    z=deepcopy(DEFAULT_SETTINGS)
    z.update(deepcopy(raw))
    integer(z['seed'],0,2**31-1)
    integer(z['budget'],1,96)
    integer(z['transition_limit'],1,131072)
    integer(z['workers'],1,6)
    integer(z['rounds'],1,4)
    integer(z['max_per_signal'],1,12)
    number(z['width_mm'],.1,10000)
    allowed(z['objectives'],GOALS)
    allowed(z['passes'],library.PASSES)
    allowed(z['catalog'],lib.keys())
    allowed(z['explore'],('priority','separate','width','coil_ma','housings','price'))
    for key in ('separate','focus'):
        for q in unique(z[key],32,True):
            symbol(q)
    for name,choices in (('families',library.FAMILIES),('products',lib.keys())):
        ensure(type(z[name]) is dict,'Ожидается карта ограничений по сигналам')
        for key,ls in z[name].items():
            symbol(key)
            allowed(ls,choices)
    ensure(type(z['bands']) is dict and type(z['timer']) is dict,'Укажите настройки по сигналам')
    for key,v in z['bands'].items():
        symbol(key)
        fields(v,('low','high'))
        interval(v['low'])
        interval(v['high'])
    for key,t in z['timer'].items():
        symbol(key)
        fields(t,('ms','policies','priority','objective'))
        interval(t['ms'])
        allowed(t['policies'],timer.POLICY)
        sequence(t['priority'],2)
        ensure(all(type(x)is int and x in (0,1) for x in t['priority']) and
               len(t['priority'])==len(set(t['priority'])),'Укажите приоритет таймера и STOP')
        pick(t['objective'],('margin','fastest'))
    return z


def by_key(items,k):
    out={}
    for row in items:
        key=row[k]
        ensure(key not in out,'Два действующих условия одного вида для '+str(key))
        out[key]=row
    return out


def rows_of(active,kind):
    return [dict(r['check'],ref=i) for i,r in active.items()if r['check']['kind']==kind]


def topo(exprs,inputs):
    g=nx.DiGraph()
    g.add_nodes_from(sorted(inputs|set(exprs)))
    for out,e in sorted(exprs.items()):
        for a in sorted(formula.names(formula.parse(e))):
            ensure(a in g,'Незаданный сигнал '+a)
            g.add_edge(a,out)
    if not nx.is_directed_acyclic_graph(g):
        raise ValueError('Цикл команд без состояния '+' → '.join(a for a,b in nx.find_cycle(g)))
    return g,[q for q in nx.lexicographical_topological_sort(g) if q in exprs]


def references(rule,names):
    if rule['kind'] in ('function','guard','settle','pulse'):
        # Fault evidence belongs to the protected receiver and its consumers.
        # Other users of the same coil are rechecked in the resource stage.
        return {rule['output']}
    if rule['kind']=='equipment' and rule['role']=='dc_source':
        return set(names)
    if rule['kind']=='supply':
        return set(names)
    if rule.get('outputs'):
        return set(rule['outputs'])
    if rule.get('signals'):
        return set(rule['signals'])
    return {v for k,v in rule.items() if k in ('output','input','signal')}


def prepare(intent):
    """Collect structural blockers without inventing a checked result."""
    source=collect(intent)
    active,history,pending,replaced=resolve(source)
    kit=intent.get('bundle',{})
    lib=library.index(source['cards'])
    opt=options({**kit.get('settings',{}),**intent['local']['settings']},lib)
    functions=by_key(rows_of(active,'function'),'output')
    ensure(len(functions)<=16,'В этой версии не более 16 выходов')
    decl=rows_of(active,'inputs')
    inputs=set()
    for row in decl:
        inputs.update(row['signals'])
    ensure(len(inputs)<=8,'В полной таблице не более восьми независимых входов')
    ensure(not inputs.intersection(functions),'Один сигнал не может быть одновременно входом и выходом')
    supplies=rows_of(active,'supply')
    ensure(len(supplies)<=1,'Есть конфликт параметров общей шины')
    direct=source['logic']
    problems=[]
    def issue(code,obj,text):
        problems.append({'reason':code,'area':obj,'text':text})
    if not functions:
        issue('empty','P0','Не заданы функции. Можно подключить проект как библиотеку.')
    if not supplies:
        issue('missing_supply','P0','Нет исходных параметров питания')
    names=inputs|set(functions)
    for n,v in direct.items():
        logic_entry(n,v)
        if n not in functions:
            issue('obsolete_output',n,'Для реализации отсутствует действующее требование')
    actual={}
    for out,row in functions.items():
        if out not in direct:
            issue('no_logic',out,'Нет формального выражения P3')
            actual[out]=row['expr']
            continue
        v=direct[out]
        if row['ref'] not in v['refs']:
            issue('missing_ref',out,'Требуется действующая ссылка '+row['ref'])
        for ref in v['refs']:
            if ref not in active:
                issue('obsolete_ref',out,'Не действует основание '+ref)
        actual[out]=v['expr']
    reference={k:v['expr'] for k,v in functions.items()}
    for table in (actual,reference):
        for out,e in table.items():
            unknown=formula.names(formula.parse(e))-names
            if unknown:
                issue('unknown',out,'Не определены входы '+', '.join(sorted(unknown)))
                table[out]=out if not inputs else next(iter(sorted(inputs)))
    g,order=topo(actual,inputs)
    rg,expected_order=topo(reference,inputs)
    deps=nx.compose(g,rg)
    selectors=rows_of(active,'selector')
    used=set()
    for item in selectors:
        ensure(not used.intersection(item['signals']),'Пересекающиеся группы переключателя')
        used.update(item['signals'])
    bands=by_key(rows_of(active,'analog'),'signal')
    equipment.bindings(decl,selectors,bands)
    pulses=by_key(rows_of(active,'pulse'),'output')
    guards=rows_of(active,'guard')
    separation=rows_of(active,'separation')
    ensure(len({(r['skew_us'],r['tolerance_us'])for r in separation})<=4,'Не более четырёх заданных режимов разброса')
    restrictions=rows_of(active,'hardware')
    ensure(not used.intersection(bands),'Аналоговый вход не может быть положением переключателя')
    ensure(len(guards)<=32,'Много ограничений по отказам')
    for k,r in active.items():
        c=r['check']
        declared=references(c,names)
        unknown=declared-names
        if unknown:
            issue('unbound',k,'Не определены '+', '.join(sorted(unknown)))
        if c['kind'] in ('analog','selector'):
            ensure(declared<=inputs,'Порог или переключатель привязывается ко входам')
        if 'output' in c:
            ensure(c['output'] in functions,'Нет выхода для '+k)
        if c.get('outputs'):
            ensure(set(c['outputs'])<=set(functions),'Отсутствует выход для '+k)
        if c['kind']=='citation':
            for linked in c['rules']:
                if linked not in active or active[linked]['check']['kind']=='citation':
                    issue('broken_citation',k,'Уточните связь с действующим критерием '+linked)
        if c['kind']=='equipment' and c['role']=='drive_window' and c['output'] not in pulses:
            issue('no_pulse',k,'Привяжите привод к проверяемому импульсу '+c['output'])
        if c['kind']=='guard':
            ensure(c['input'] in inputs,'Защищаемый сигнал должен быть внешним входом')
            if c['input'] not in nx.ancestors(rg,c['output']):
                issue('no_path',k,'Нет причинной связи защищаемого входа с выходом')
    if pending:
        issue('pending','P1','Нужен ответ по '+', '.join(pending))
    for area in ('families','products','separate'):
        ensure(set(opt[area])<=names,'Неизвестный сигнал настроек '+area)
    ensure(set(opt['focus'])<=set(functions),'Уточните выбранные зоны оптимизации')
    ensure(set(opt['bands'])<=set(bands),'Пороги для неизвестного канала')
    ensure(set(opt['timer'])<=set(pulses),'Задержки для неизвестного таймера')
    for name,patch in opt['bands'].items():
        for k,v in patch.items():
            ensure(bands[name][k][0]<=v[0]<=v[1]<=bands[name][k][1],'Расширение границы порога вне исходных требований')
    for name,patch in opt['timer'].items():
        region=pulses[name]['limits']['setting_ms']
        ensure(region[0]<=patch['ms'][0]<=patch['ms'][1]<=region[1],'Уставка вне диапазона исходных требований')
    for sig in inputs:
        if not g.out_degree(sig) and not rg.out_degree(sig):
            issue('unused',sig,'Нет получателей входа')
    binds={}
    for key,row in active.items():
        reach=references(row['check'],names)&names
        affected=set(reach)
        for n in reach:
            affected.update(nx.descendants(deps,n))
        binds[key]=sorted(affected&set(functions))
    approvals={}
    for out in functions:
        ids={k for k,r in active.items()if out in binds[k]}
        ids.update(direct.get(out,{}).get('refs',[]))
        for k,r in history.items():
            if r.get('state')=='accepted' and r.get('action')=='clarify' and r.get('target') in ids:
                ids.add(k)
        depends=({out}|nx.ancestors(deps,out))&set(direct)
        linked={n:[direct[n]['expr'],direct[n]['refs']] for n in sorted(depends)}
        approvals[out]=digest([sorted((k,history.get(k))for k in ids),linked])
        if direct.get(out) and intent['reviews'].get(out)!=approvals[out]:
            issue('confirm',out,'Изменилось основание. Обновите логику или подтвердите её применимость.')
    return dict(source=source,active=active,history=history,pending=pending,replaced=replaced,
                recipes=kit.get('recipes',library.RECIPES),frozen_catalog=bool(kit),
                inputs=sorted(inputs),functions=functions,logic=direct,order=order,expected_order=expected_order,
                supply=supplies[0]if supplies else None,selectors=selectors,bands=bands,guards=guards,pulses=pulses,
                guards_by_output={out:[g for g in guards if g['output']==out] for out in order},
                settle=rows_of(active,'settle'),mutex=rows_of(active,'mutex'),hardware=restrictions,separation=separation,
                options=opt,lib=lib,issues=problems,bindings=binds,review_keys=approvals,
                edges=sorted([list(x)for x in deps.edges]),predecessors={n:sorted(g.predecessors(n)) for n in order},
                successors={n:sorted(nx.descendants(deps,n)) for n in names})
