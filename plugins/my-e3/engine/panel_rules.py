"""Intent type system. The compiler exclusively owns nets, ordered paths, contacts, pin assignments and results."""
from __future__ import annotations
from collections import Counter
import networkx as nx
from .common import ensure,fields,integer,number,string,symbol,rid,canonical,digest
from . import formula as F
VOLTAGES={'AC415':415,'AC240':240,'AC220IT':220,'AC12':12,'DC24':24,'DRY':0}
DUTIES={'entry','tie','feeder','spare','meter','residual','ups_in','ups_out','aux','isolated','cold','indicator','emergency','converter','test_light','watch','transform','alarm','release','pe','bus_meter','operator','thermal','premeasure','charger'}
ZONES={'A','B','U','IT','AUX','CONTROL','EPO','REPAIR','MEASURE_A','MEASURE_B','EXT','EARTH','RETURN','RELAY','COMM','IND','DRIVES','WATCH'}
ROLES={'contact','indicator','permit','command','trip','monitor','alarm','state','transfer','interlock','dry','data','limit'}
STYLES={'comb','ton','tof','latch','edge','hold','qualify','threshold','watchdog'}
KINDS={'physical','monitor','command','button','selector','state','feedback','external','supply','pulse','analog','derived','telemetry'}
PASSES=['direct','factor','absorb','share','isolate','reserve','select','faults','timing','prefix','eco']
def sig(x):return symbol(x)
def tokens(q,n=500):
    ensure(type(q)==list and len(q)<=n and len(q)==len(set(q)),'Некорректный перечень')
    return q
def policy(settings):
    base=dict(seed=0,passes=PASSES,budget=24,objectives=['verified','isolation','count','delay'],margin=0,limits={},catalog=[],assumptions=[])
    fields(settings,(),tuple(base))
    opt={**base,**settings}
    integer(opt['seed'],0);integer(opt['budget'],1,1000);number(opt['margin'],0,50)
    for x in tokens(opt['passes']):ensure(x in PASSES,'Проход '+x)
    for x in tokens(opt['objectives']):ensure(x in ('verified','isolation','count','delay','width','power','cost'),'Цель '+x)
    for x in tokens(opt['catalog']):string(x,80)
    for x in tokens(opt['assumptions']):string(x,1024)
    for k,v in opt['limits'].items():sig(k);number(v,0,10**9)
    return opt
def validate(m,reg):
    fields(m,('id','title','applies'),('inputs','logic','duties','properties','scenarios','modes','measures','resources','external','obligations'))
    sig(m['id']);string(m['title'],140)
    keys={r['id']for r in reg['records']+reg['criteria']}
    def refs(a):
        names=tokens(a,1000)
        ensure(names and not(set(names)-keys),'Пропущено основание реестра '+str(sorted(set(names)-keys))[:180])
    refs(m['applies'])
    def origin(x):
        refs(x['refs'])
        ensure(set(x['refs'])<=set(m['applies']),'Запись вне границ модуля')
    for section in ('inputs','logic'):
        data=m.get(section,{})
        ensure(type(data)==dict and len(data)<=1200,'Количество сигналов')
        for s,q in data.items():
            sig(s)
            if section=='inputs':
                fields(q,('title','kind','refs'),('source','unit','domain','default','state','sensing','group','threshold','tolerance'))
                ensure(q['kind']in KINDS,'Тип сигнала '+s)
                if 'default'in q:ensure(type(q['default'])is bool,'Ожидается логическое значение')
                if 'state'in q:ensure(q['state']in('verified','pending','hypothesis','model','required'),'Статус')
                for k in ('unit','source','sensing','group'):
                    if k in q:string(q[k],300)
                for k in ('threshold','tolerance'):
                    if k in q:number(q[k],-10000000,10000000)
            else:
                fields(q,('title','role','domain','expr','refs'),('behavior','evidence','delay_ms','release_ms','reset','lower','upper','strategy','critical','load_ma','intent','group','unit','target','required','supply'))
                ensure(q['role']in ROLES,'Неизвестная роль '+s)
                style=q.get('behavior','comb')
                ensure(style in STYLES,'Тип функции '+s)
                F.parse(q['expr'])
                for k in ('intent','reset','required'):
                    if k in q:F.parse(q[k])
                if style in ('latch','hold','edge','qualify','watchdog'):ensure('reset'in q,'Нет условия отмены '+s)
                if style in ('ton','tof','qualify','watchdog'):ensure('delay_ms'in q,'Нет выдержки '+s)
                for k in ('delay_ms','release_ms'):
                    if k in q:integer(q[k],0,10**7)
                for k in ('upper','lower','load_ma'):
                    if k in q:number(q[k],0,1e9)
                if 'critical' in q:ensure(type(q['critical'])==bool,'Критичность функции')
                for k in ('evidence','strategy','group','unit','required','target','supply'):
                    if k in q:string(q[k],500)
                if 'supply' in q:sig(q['supply'])
            if 'domain'in q:ensure(q['domain']in VOLTAGES,'Домен '+s)
            string(q['title'],180);origin(q)
    for d in m.get('duties',[]):
        fields(d,('id','title','class','domain','zone','phase','refs'),
            ('tag','poles','amps','trip','neutral','curve','rcd','rating','protection','reference','max_a','cos','factor','kw','va','speed','capacity','sizing','mode','load','demand','separate','fast','automatic','output','open','family','alarm','current_ratio','delay','earth','safety','cutoff','pickup','dropout','range','frequency','available','group','state','supply_v','conditional','role','auxiliary','service','demand_kind','kva','limits','selectivity','neutral_pct','voltage_ref','reserve','loss_w','efficiency','phases','reserve_ms'))
        sig(d['id']);origin(d);string(d['title'],200)
        ensure(d['class']in DUTIES and d['domain']in VOLTAGES and d['zone']in ZONES,'Служба или напряжение '+d['id'])
        ensure(d['phase'] in ('L1','L2','L3','3L','L','DC','PE','ALL','AUTO','X'),'Фаза '+d['id'])
        for k,v in d.items():
            if k in ('refs','title'):continue
            if type(v)in (float,int):number(v,0,10**9)
            elif type(v)==bool:continue
            else:string(v,400)
        if 'poles'in d:integer(d['poles'],1,4)
        if 'trip'in d and 'amps'in d:ensure(d['trip']<=d['amps'],'Уставка превышает номинал')
        if 'neutral'in d and 'amps'in d:ensure(d['neutral']<=d['amps'],'Уставка N')
        if 'tag'in d:rid(d['tag'])
        for k in ('cos','factor','efficiency'):
            if k in d:number(d[k],0.001,1)
    for x in m.get('properties',[]):
        fields(x,('id','title','refs','given','must'),('mode','within_ms','open'))
        sig(x['id']);string(x['title'],190);origin(x)
        F.parse(x['given']);F.parse(x['must'])
        if 'mode'in x:ensure(x['mode']in('instant','event','steady','transition'),'Режим')
        if 'within_ms'in x:integer(x['within_ms'],0,1000000)
        if 'open'in x:string(x['open'],450)
    for x in m.get('external',[]):
        fields(x,('id','title','refs','direction','owner','medium','purpose','confirmed'),('expression','remote','exclusion','line'))
        sig(x['id']);origin(x)
        ensure(x['direction'] in ('in','out','through','both','outside'),'Направление')
        ensure(type(x['confirmed'])is bool,'Статус стыка')
        for k,v in x.items():
            if k not in ('refs','confirmed'):string(v,360)
        if 'expression'in x:F.parse(x['expression'])
    for x in m.get('scenarios',[]):
        fields(x,('id','title','refs','steps','expect'),('duration','objective'))
        sig(x['id']);string(x['title'],200);origin(x)
        validate_sequence(x)
    for x in m.get('obligations',[]):
        fields(x,('id','title','refs','area','owner','check','needs'))
        sig(x['id']);origin(x)
        ensure(x['area']in('internal','interface','external','construction','document','retired','acceptance'),'Граница требования')
        for k in ('title','owner','needs'):string(x[k],520)
        for k in tokens(x['check'],30):sig(k)
        if x['area']=='internal':ensure(x['check'],'Внутренняя функция без критерия')
    for x in m.get('resources',[]):
        fields(x,('id','title','refs','category','require','source'),('limits','article','url','verified'))
        sig(x['id']);origin(x);string(x['title'],200);string(x['source'],400);string(x['category'],50)
        for k in ('article','url'):
            if k in x:string(x[k],520)
        if 'verified'in x:ensure(type(x['verified'])is bool,'Статус доказательства')
        for k in ('require','limits'):
            for f,v in x.get(k,{}).items():
                ensure(f in ('nominal','rated','mv','ac','poles','min_poles','rated_amps','coil_v','low_v','high_v','make_ms','open_ms','continuous','frequency','min_ms','VA','pull_va','release_ms','groups','kind','dc','width','capacity','efficiency','watts','ms','ampacity','range','model','phase','duty','current','contacts','tolerance'),'Ограничение оборудования '+f)
                if type(v)==str:string(v,170)
                elif type(v)!=bool:number(v,-1000000,10000000)
    for sec in ('modes','measures'):
        for x in m.get(sec,[]):
            fields(x,('id','title','refs','category','values'),('source','limits'))
            sig(x['id']);origin(x);string(x['title'],200);string(x['category'],60)
            if 'source'in x:string(x['source'],500)
            for k in ('values','limits'):
                for nm,z in x.get(k,{}).items():
                    sig(nm)
                    if type(z)==str:string(z,240)
                    elif type(z)!=bool:number(z,-10**10,10**10)
    ensure(any(m.get(k)for k in ('duties','logic','external','properties','modes','measures','scenarios','resources','obligations')),'Пустой модуль')
def validate_sequence(x):
    ensure(type(x['steps'])==list and 0<len(x['steps'])<=1500,'События')
    prev=-1
    for step in x['steps']:
        fields(step,('t','set'))
        integer(step['t'],0,10**7)
        ensure(step['t']>prev,'Соберите одновременные события в одно состояние')
        prev=step['t']
        ensure(type(step['set'])is dict,'Условия сценария')
        for k,v in step['set'].items():
            sig(k);ensure(type(v)is bool,'Событие должно быть дискретным')
    ensure(type(x['expect']) is list and 0<len(x['expect'])<=2000,'Ожидаемые результаты обязательны')
    for e in x.get('expect',[]):
        fields(e,('t','expr'),('until',))
        integer(e['t'],0,10**7);F.parse(e['expr'])
        if 'until'in e:integer(e['until'],e['t'],10**7)
    if 'duration'in x:integer(x['duration'],max([prev]+[e.get('until',e['t']) for e in x['expect']]),10**7)
    if 'objective'in x:string(x['objective'],400)
def join(it):
    reg=it['registry']
    d={k:{}for k in ('inputs','logic','duties','properties','scenarios','modes','measures','resources','external','obligations')}
    modules={};owners={}
    for m in it['modules']:
        validate(m,reg);code=m['id'];ensure(code not in modules,'Модуль продублирован '+code)
        modules[code]=dict(title=m['title'],applies=m['applies'],functions=sorted(m.get('logic',{})),duties=[j['id']for j in m.get('duties',[])])
        for kind,sink in d.items():
            for n,q in (m.get(kind,{}).items()if kind in ('inputs','logic')else ((j['id'],j) for j in m.get(kind,[]))):
                ensure(n not in sink or (kind=='inputs'and sink[n]==q),'Коллизия назначения '+n)
                sink[n]=q
                owners.setdefault(kind+'.'+n,[]).append(code)
    ensure(not set(d['logic']).intersection(d['inputs']),'Функция не может быть своим входом')
    names=set(d['inputs'])|set(d['logic']);g=nx.DiGraph()
    g.add_nodes_from(sorted(names))
    for label,q in d['logic'].items():
        uses=set()
        for k in ('expr','reset','intent','required'):
            if k in q:uses.update(F.names(F.parse(q[k])))
        if 'supply'in q:uses.add(q['supply'])
        ensure(uses<=names,'Необъявленный вход '+label+' '+str(sorted(uses-names)))
        for k in sorted(uses):g.add_edge(k,label)
    for k in ('properties','scenarios','external'):
        for label,q in d[k].items():
            used=set()
            for e in ([q['given'],q['must']] if k=='properties' else [u['expr'] for u in q.get('expect',[])] if k=='scenarios' else [q['expression']]if 'expression'in q else []):
                used.update(F.names(F.parse(e)))
            ensure(used<=names,'Необъявленные сигналы для '+label+' '+str(sorted(used-names)))
            if k=='scenarios':
                for u in q['steps']:ensure(set(u['set'])<=set(d['inputs']),'Сценарий не может изменять внутреннюю функцию '+label)
    aliases=[q['tag']for q in d['duties'].values()if 'tag'in q]
    ensure(len(aliases)==len(set(aliases)),'Повторное назначение одного аппарата')
    ensure(nx.is_directed_acyclic_graph(g),'Неявная обратная связь. Состояние задаётся только формальным правилом удержания и отмены')
    order=[s for s in nx.lexicographical_topological_sort(g)if s in d['logic']]
    return dict(**d,order=order,arcs=[list(x)for x in sorted(g.edges)],owners=owners,modules=modules,settings=it['settings'],sources={x['id']:x for x in reg['records']+reg['criteria']})
