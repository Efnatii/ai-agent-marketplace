"""Intent type system. The compiler exclusively owns nets, ordered paths, contacts, pin assignments and results."""
from __future__ import annotations
from collections import Counter
import networkx as nx
from .common import ensure,fields,integer,number,string,symbol,rid,canonical,digest
from . import formula as F
VOLTAGES={'AC415':415,'AC240':240,'AC220IT':220,'AC12':12,'DC24':24,'DRY':0}
DUTIES={'controlled','entry','tie','feeder','spare','meter','residual','ups_in','ups_out','aux','isolated','cold','indicator','emergency','converter','test_light','watch','transform','alarm','release','pe','bus_meter','operator','thermal','premeasure','charger','dc_bank'}
ZONES={'A','B','U','IT','AUX','CONTROL','EPO','REPAIR','EXT','EARTH','RETURN','RELAY','COMM','IND','DRIVES','WATCH'}
ROLES={'contact','indicator','permit','command','trip','monitor','alarm','state','transfer','interlock','dry','data','limit'}
STYLES={'comb','ton','tof','latch','edge','hold','qualify','threshold','watchdog'}
KINDS={'physical','monitor','command','button','selector','state','feedback','external','supply','pulse','analog','derived','telemetry'}
PASSES=['direct','factor','absorb','share','isolate','reserve','select','faults','timing','prefix','eco']
def section(zone):
    # A and B remain valid names for the archived two-section profile.
    return (isinstance(zone,str) and
            ((len(zone)==1 and 'A'<=zone<='Z' and zone!='U') or
             (zone.startswith('SEC_') and len(zone)>4 and bool(symbol(zone)))))

def ahead(zone):
    return isinstance(zone,str) and zone.startswith('MEASURE_') and section(zone[8:])


def sig(x):return symbol(x)
def tokens(q,n=500):
    ensure(type(q)==list and len(q)<=n and len(q)==len(set(q)),'Некорректный перечень')
    return q
def policy(settings):
    base=dict(seed=0,passes=PASSES,budget=24,objectives=['verified','isolation','count','delay'],
              margin=0,limits={},catalog=[],assumptions=[],roles={},separate=[],focus=[],
              costs={},currency='',price_basis='',rail_ma={},timers={},controls={},relay_series=[])
    fields(settings,(),tuple(base)+('interventions','workers','balance_budget','fault_budget','synthesis'))
    opt={**base,**settings}
    integer(opt['seed'],0);integer(opt['budget'],1,1000);number(opt['margin'],0,50)
    if 'synthesis' in opt:
        from .panel_synthesis import validate
        validate(opt['synthesis'])
    if 'interventions'in opt:integer(opt['interventions'],0,1000)
    if 'workers'in opt:integer(opt['workers'],1,16)
    if 'balance_budget'in opt:integer(opt['balance_budget'],1,100000)
    if 'fault_budget'in opt:integer(opt['fault_budget'],1,4096)
    for x in tokens(opt['passes']):ensure(x in PASSES,'Проход '+x)
    for x in tokens(opt['objectives']):ensure(x in ('verified','isolation','count','delay','width','power','cost','groups'),'Цель '+x)
    from .panel_contact_facts import DEFAULT_FAMILIES
    for x in tokens(opt['relay_series']):ensure(x in DEFAULT_FAMILIES,'Неизвестный ряд реле '+x)
    for x in tokens(opt['catalog']):string(x,80)
    for x in tokens(opt['assumptions']):string(x,1024)
    from .panel_operators import validate as controls
    controls(opt['controls'])
    ensure(isinstance(opt['timers'],dict),'Для реле времени задайте перечни исполнений по сигналам')
    for signal,devices in opt['timers'].items():
        sig(signal)
        ensure(tokens(devices) and len(set(devices))==len(devices),'Нужен непустой перечень различных исполнений')
        for item in devices:sig(item)
    from .panel_outcome import LIMITS
    ensure(type(opt['limits']) is dict,'Ограничения задаются по именам величин')
    for k,v in opt['limits'].items():
        sig(k);number(v,0,10**9)
        ensure(k in LIMITS,'Неизвестное ограничение '+k+'. Поддержаны '+', '.join(sorted(LIMITS)))
        if k in ('PE_SWITCHES','MAX_BODIES'):integer(v,0,10**9)
    from .panel_choices import check_settings
    check_settings(opt)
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
    for family in ('inputs','logic'):
        data=m.get(family,{})
        ensure(type(data)==dict and len(data)<=1200,'Количество сигналов')
        for s,q in data.items():
            sig(s)
            if family=='inputs':
                fields(q,('title','kind','refs'),('source','unit','domain','default','state','sensing','observe','group','threshold','tolerance','contact_capacity','contact_resource','contact_policy','contact_form','direction','inclusive','on_invalid','hysteresis','lower','upper','calibration','indicator_phase','meter_phase','feedback_supply','device_function','instrument','selector','synchronism'))
                if 'synchronism' in q:
                    from .panel_synchronism import validate as validate_phase
                    validate_phase(q,s)
                if 'selector' in q:
                    from .panel_selectors import validate as validate_selector
                    validate_selector(q,s)
                if 'instrument' in q:
                    from .panel_insulation import validate as validate_instrument
                    validate_instrument(q,s)
                if 'device_function' in q:
                    from .panel_device_io import validate_signal
                    validate_signal(q,s)
                if 'feedback_supply' in q:
                    sig(q['feedback_supply'])
                    ensure(q['kind']=='feedback' and q.get('contact_resource') and
                           q.get('domain')=='DRY','Нужны отдельные сухие контакты обратной связи')
                from .panel_pickup import validate as validate_pickup
                validate_pickup(q,s)
                if 'contact_resource' in q:
                    sig(q['contact_resource'])
                    ensure('contact_capacity'not in q,'Количество групп уже задано карточкой '+s)
                if 'contact_resource'in q or 'contact_capacity'in q or 'contact_policy'in q:
                    ensure(q['kind']!='supply'and ('contact_capacity'in q or 'contact_resource'in q)
                           and q.get('contact_policy','auto')in ('auto','direct','closed_repeater','open_repeater'),
                           'Назначение физических групп '+s)
                ensure(q['kind']in KINDS,'Тип сигнала '+s)
                if 'default'in q:ensure(type(q['default'])is bool,'Ожидается логическое значение')
                if 'state'in q:ensure(q['state']in('verified','pending','hypothesis','model','required'),'Статус')
                for k in ('unit','source','sensing','group'):
                    if k in q:string(q[k],300)
                for k in ('threshold','tolerance'):
                    if k in q:number(q[k],0 if k=='tolerance' else -10000000,10000000)
                from .panel_events import sensor_definition
                sensor_definition(s,q)
                if 'contact_form' in q:
                    from .panel_contact_facts import validate as validate_form
                    validate_form(q['contact_form'],q)
                if 'contact_capacity' in q:
                    capacity=q['contact_capacity']
                    fields(capacity,(),('no','nc','co'))
                    ensure(capacity and q.get('source'),'Нужен источник сведений о физических группах '+s)
                    for count in capacity.values():
                        integer(count,0,10000)
            else:
                fields(q,('title','role','domain','expr','refs'),('behavior','evidence','delay_ms','release_ms','reset','strategy','critical','load_ma','pickup_ma','pickup_ms','intent','group','unit','target','required','admit','supply','pulse_ref'))
                ensure(q['role']in ROLES,'Неизвестная роль '+s)
                style=q.get('behavior','comb')
                ensure(style in STYLES,'Тип функции '+s)
                F.parse(q['expr'])
                if 'admit' in q:
                    ensure(style in ('hold','edge','latch'),'Условие приёма только для функций с фиксацией '+s)
                    string(q['admit'],500)
                for k in ('intent','reset','required','admit'):
                    if k in q:F.parse(q[k])
                if style in ('latch','hold','edge','qualify','watchdog'):ensure('reset'in q,'Нет условия отмены '+s)
                if style in ('ton','tof','qualify','watchdog'):ensure('delay_ms'in q,'Нет выдержки '+s)
                else:ensure('delay_ms' not in q,'Выдержка включения или отключения неприменима к '+s)
                ensure('release_ms' not in q or style in ('hold','edge','latch'),'Длительность импульса неприменима к '+s)
                for k in ('delay_ms','release_ms'):
                    if k in q:integer(q[k],1,10**7)
                if 'load_ma' in q:number(q['load_ma'],0,1e9)
                if 'pulse_ref'in q:
                    sig(q['pulse_ref'])
                    ensure(style=='hold' and 'release_ms'in q,'Нужен импульс с заданной длительностью '+s)
                if 'load_ma' in q:ensure(q.get('supply'),'Укажите питание нагрузки '+s)
                if 'pickup_ms'in q or 'pickup_ma'in q:
                    ensure({'load_ma','pickup_ma','pickup_ms'}<=q.keys(),'Укажите ток, пуск и его длительность '+s)
                    number(q['pickup_ma'],q['load_ma'],1e9)
                    integer(q['pickup_ms'],0,10**7)
                    ensure(q['pickup_ma']==q['load_ma']or q['pickup_ms']>0,'Нет длительности пуска '+s)
                if 'critical' in q:ensure(type(q['critical'])==bool,'Критичность функции')
                for k in ('evidence','strategy','group','unit','required','target','supply'):
                    if k in q:string(q[k],500)
                if 'supply' in q:sig(q['supply'])
            if 'domain'in q:ensure(q['domain']in VOLTAGES,'Домен '+s)
            string(q['title'],180);origin(q)
    for d in m.get('duties',[]):
        fields(d,('id','title','class','domain','zone','phase','refs'),
            ('tag','poles','amps','trip','neutral','curve','rcd','rating','protection','reference','max_a','cos','factor','kw','va','speed','capacity','sizing','mode','load','demand','separate','fast','automatic','output','open','family','alarm','current_ratio','delay','earth','safety','cutoff','pickup','dropout','range','frequency','available','group','state','supply_v','conditional','role','auxiliary','service','demand_kind','kva','limits','selectivity','neutral_pct','voltage_ref','reserve','loss_w','efficiency','phases','reserve_ms','continuity','drive_resource','allowed_phases','thd_i','breaker_model','breaker_setup',
             'breaker_resource','residual_resource','release_resource','regulator_resource','pair_resource','source_option',
             'sources','allowed_models','operation','category_load','max_make_ms','min_gap_ms'))
        sig(d['id']);origin(d);string(d['title'],200)
        if 'breaker_model'in d or 'breaker_setup'in d:
            for key in ('breaker_model','breaker_setup'):
                ensure(key in d,'Укажите исполнение и конфигурацию защитного аппарата')
                string(d[key],220)
        ensure(d['class']in DUTIES and d['domain']in VOLTAGES and (d['zone']in ZONES or section(d['zone']) or (ahead(d['zone']) and d['class']in ('release','premeasure'))),'Служба или напряжение '+d['id'])
        if d['class']=='controlled':
            from .panel_mechanisms import validate_duty as validate_actuator
            validate_actuator(d)
        else:
            ensure(not set(d)&{'sources','allowed_models','operation','category_load','max_make_ms','min_gap_ms'},
                   'Параметры управляемой нагрузки заданы вне её области')
        if d['class']=='entry':
            ensure(section(d['zone']),'Имя независимой секции или SEC_ и имя')
            if d['domain']=='DC24':
                ensure(d['phase']=='DC' and d['poles']==2 and d.get('curve')=='DC' and
                       not (d.get('current_ratio') or d.get('separate')),'Для ввода DC нужны два рабочих полюса и характеристика DC')
        ensure(d['phase'] in ('L1','L2','L3','3L','L','DC','PE','ALL','AUTO','X'),'Фаза '+d['id'])
        ensure(('continuity' in d)==(d['class']=='dc_bank'),'Для резервированной шины требуется continuity')
        if 'continuity'in d:
            from .panel_banks import validate_duty
            validate_duty(d)
        from .panel_acload import definition
        definition(d)
        for k,v in d.items():
            if k in ('refs','title','continuity','allowed_phases','sources','allowed_models'):continue
            if type(v)in (float,int):number(v,0,10**9)
            elif type(v)==bool:continue
            else:string(v,400)
        if 'poles'in d:integer(d['poles'],1,4)
        if 'trip'in d and 'amps'in d:ensure(d['trip']<=d['amps'],'Уставка превышает номинал')
        if 'neutral'in d and 'amps'in d:ensure(d['neutral']<=d['amps'],'Уставка N')
        if 'tag'in d:rid(d['tag'])
        if 'drive_resource'in d:
            sig(d['drive_resource'])
            ensure(d['class']in ('entry','tie','feeder','spare') and 'amps' in d,
                   'Ресурс привода применим к автоматическому выключателю')
        for k in ('cos','factor','efficiency'):
            if k in d:number(d[k],0.001,1)
    for x in m.get('properties',[]):
        fields(x,('id','title','refs','given','must'),('mode','within_ms','open','response','after_ms','hold_ms','unless','cases'))
        sig(x['id']);string(x['title'],190);origin(x)
        F.parse(x['given']);F.parse(x['must'])
        from .panel_events import validate_time
        validate_time(x)
        if 'open'in x:string(x['open'],450)
    for x in m.get('external',[]):
        fields(x,('id','title','refs','direction','owner','medium','purpose','confirmed'),('expression','remote','exclusion','line','read_basis','receives'))
        sig(x['id']);origin(x)
        ensure(x['direction'] in ('in','out','through','both','outside'),'Направление')
        ensure(type(x['confirmed'])is bool,'Статус стыка')
        if 'read_basis' in x:
            ensure(x['direction']=='through' and x.get('expression') and x['read_basis'] in x['refs'],
                   'Для чтения транзита укажите ссылку на основание местного канала')
        if 'receives' in x:
            data=tokens(x['receives'])
            ensure(x['direction'] in ('in','both') and x.get('expression') and data and
                   not x['confirmed'] and len(data)==len(set(data)),'Проверьте роль и состав сообщений')
            for signal in data:sig(signal)
        for k,v in x.items():
            if k not in ('refs','confirmed','receives'):string(v,360)
        if 'expression'in x:F.parse(x['expression'])
    for x in m.get('scenarios',[]):
        fields(x,('id','title','refs','steps','expect'),('duration','objective','field'))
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
        fields(x,('id','title','refs','category','require','source'),('limits','article','url','verified','behaviors','contact_sets','timing_interface','parallel','contact_ratings','motion_basis'))
        if 'motion_basis' in x:
            from .panel_drive_time import check_basis
            check_basis(x)
        if 'contact_ratings' in x:
            from .panel_contact_facts import duty
            ensure(x.get('article') and (x.get('contact_sets') or x['category']=='ac_contact'), 'Для пределов укажите контакт и артикул')
            seen=set()
            ensure(type(x['contact_ratings'])is list and 0<len(x['contact_ratings'])<=20,'Укажите пределы контактной группы')
            for rate in x['contact_ratings']:
                duty(rate)
                ensure(rate['article']==x['article'] and rate['domain'] not in seen,'Исполнение или повтор категории нагрузки')
                seen.add(rate['domain'])
        if 'parallel' in x:
            parallel=x['parallel']
            fields(parallel,('count','source','url','previous_a','charging_a'))
            ensure(x['category']=='buffer_bank' and x.get('article') and
                   type(parallel['count']) is int and 2<=parallel['count']<=8 and
                   abs(parallel['count']*x['limits']['current']-parallel['charging_a'])<1e-8 and
                   0<parallel['previous_a']<=parallel['charging_a'],'Ток или состав группы накопителей')
            string(parallel['url'],520)
            string(parallel['source'],360)
            ensure(parallel['url'].startswith('https://'),'Укажите источник параллельной работы')
        from .panel_timerports import validate as interface
        interface(x)
        if 'contact_sets'in x:
            from .panel_inputgroups import check_card
            check_card(x)
        if 'behaviors' in x:
            ensure(x['category']=='time_unit' and tokens(x['behaviors']) and
                   set(x['behaviors'])<=STYLES-{'threshold','comb'},'Укажите применимые функции реле времени')
        sig(x['id']);origin(x);string(x['title'],200);string(x['source'],400);string(x['category'],50)
        for k in ('article','url'):
            if k in x:string(x[k],520)
        if 'verified'in x:ensure(type(x['verified'])is bool,'Статус доказательства')
        if x['category']=='mechanism':
            from .panel_mechanisms import validate_card
            validate_card(x)
            continue
        if x['category'] in ('breaker_setting','residual_switch'):
            from .panel_breaker import validate
            validate(x)
            continue
        if 'mount' in x['require']:
            ensure(x['category']=='feedback' and x.get('contact_sets') and x.get('article') and x.get('url'),
                   'Нужна карточка принадлежности выключателя')
        if x['category']=='ac_conditioner':
            fields(x['require'],('duty','ac','model'))
            fields(x.get('limits',{}),('VA','watts','low_v','high_v','rated','tolerance','low_hz','high_hz'),
                   ('bypass_min','bypass_max'))
            for v in x['limits'].values():number(v,0,1e7)
            continue
        for k in ('require','limits'):
            for f,v in x.get(k,{}).items():
                if k=='require' and f=='mount':
                    string(v,30)
                    continue
                ensure(f in ('nominal','rated','mv','ac','poles','min_poles','rated_amps','coil_v','low_v','high_v','make_ms','open_ms','continuous','frequency','min_ms','VA','pull_va','release_ms','groups','kind','dc','width','capacity','efficiency','watts','ms','ampacity','range','model','phase','duty','current','contacts','tolerance','peak_a','peak_ms','input_v','loss_v','blocking'),'Ограничение оборудования '+f)
                if type(v)==str:string(v,170)
                elif type(v)!=bool:number(v,-1000000,10000000)
        if x['category']in ('dc_source','dc_block'):
            from .panel_banks import validate_card
            validate_card(x)
        elif x['category']=='motor_drive':
            from .panel_loop import drive_card
            drive_card(x)
        elif x['category']in ('ac_contact','time_unit'):
            cfg=x.get('limits',{})
            if x['category']=='time_unit':
                for param in ('ms','low_v','high_v','min_ms','capacity','open_ms','tolerance','range','release_ms'):
                    if param in cfg:number(cfg[param],1e-6 if param in ('ms','capacity') else 0,10**7)
                if 'low_v' in cfg and 'high_v' in cfg:
                    ensure(cfg['low_v']<=cfg['high_v'],'Перепутаны пределы питания '+x['id'])
            if 'peak_a'in cfg or 'peak_ms'in cfg:
                ensure('peak_a'in cfg and 'peak_ms'in cfg,'Параметры пуска '+x['id'])
                number(cfg['peak_a'],cfg.get('current',0),1e6)
                number(cfg['peak_ms'],0,10**7)
    for sec in ('modes','measures'):
        for x in m.get(sec,[]):
            fields(x,('id','title','refs','category','values'),('source','limits','band'))
            sig(x['id']);origin(x);string(x['title'],200);string(x['category'],60)
            if x['category']=='ac_case':
                from .panel_acload import case_mode
                ensure(sec=='modes','Укажите режим ac_case в modes')
                case_mode(x)
            from .panel_protection import validate as protective,MEASURES
            ensure(sec=='measures' or x['category']not in MEASURES,'Укажите характеристику в measures')
            protective(x)
            if 'source'in x:string(x['source'],500)
            if x['id']=='SAFETY_PULSE':
                for j in ('LIMIT','CHG','RELAY_LAG'):
                    if j in x['values']:number(x['values'][j],0,10**7)
            for k in ('values','limits'):
                for nm,z in x.get(k,{}).items():
                    if k!='values' or x['category']!='ac_case':sig(nm)
                    if type(z)==str:string(z,240)
                    elif type(z)!=bool:number(z,-10**10,10**10)
    ensure(any(m.get(k)for k in ('duties','logic','external','properties','modes','measures','scenarios','resources','obligations')),'Пустой модуль')
def validate_sequence(x):
    if 'field'in x:
        from .panel_loop import schema
        schema(x)
    ensure(type(x['steps'])==list and 0<len(x['steps'])<=1500,'События')
    prev=-1
    for step in x['steps']:
        fields(step,('t','set'))
        integer(step['t'],0,10**7)
        ensure(step['t']>prev,'Соберите одновременные события в одно состояние')
        prev=step['t']
        ensure(type(step['set'])is dict,'Условия сценария')
        for k,v in step['set'].items():
            from .panel_events import sample_shape
            sig(k);sample_shape(v)
    ensure(type(x['expect']) is list and 0<len(x['expect'])<=2000,'Ожидаемые результаты обязательны')
    for e in x.get('expect',[]):
        fields(e,('t','expr'),('until',))
        integer(e['t'],0,10**7);F.parse(e['expr'])
        if 'until'in e:integer(e['until'],e['t'],10**7)
    if 'duration'in x:integer(x['duration'],max([prev]+[e.get('until',e['t']) for e in x['expect']]),10**7)
    if 'objective'in x:string(x['objective'],400)
def join(it, *, draft=False):
    reg=it['registry']
    d={k:{}for k in ('inputs','logic','duties','properties','scenarios','modes','measures','resources','external','obligations')}
    modules={};owners={}
    for m in it['modules']:
        validate(m,reg);code=m['id'];ensure(code not in modules,'Модуль продублирован '+code)
        modules[code]=dict(title=m['title'],applies=m['applies'],functions=sorted(m.get('logic',{})),duties=[j['id']for j in m.get('duties',[])])
        for kind,sink in d.items():
            for n,q in (m.get(kind,{}).items()if kind in ('inputs','logic')else ((j['id'],j) for j in m.get(kind,[]))):
                ensure(n not in sink or (kind=='inputs'and sink[n]==q),'Коллизия назначения '+n)
                # Compile the optional pickup gate into the mandatory guard, never
                # into the edge detector or the release path. The source stays intact.
                if kind=='logic' and 'admit' in q:
                    gate=q['admit']
                    combined='('+q['required']+') & ('+gate+')' if q.get('required') else gate
                    F.parse(combined)
                    q=dict(q,required=combined)
                if kind=='resources' and q.get('verified'):
                    # Preserve a legacy self-description in the source only.
                    q=dict(q,verified=False,declared_verified=True)
                sink[n]=q
                owners.setdefault(kind+'.'+n,[]).append(code)
    ensure(not set(d['logic']).intersection(d['inputs']),'Функция не может быть своим входом')
    if not draft and 'share_ready' in it['settings'].get('synthesis',{}).get('technology',()):
        from .panel_prearmed import grouped as group_guards
        d['pooled_guards']=group_guards(d,modules,owners,it['settings'])
    if not draft and it['settings'].get('synthesis',{}).get('isolated_outputs') is True:
        from .panel_dry_ports import isolate
        prof=it['settings']['synthesis']
        permits=prof['service_load']['permits'] if prof.get('permit_pairs') else ()
        d['dry_port_plan']=isolate(d,modules,owners,permits=permits)
    if not draft and 'edge_seal' in it['settings'].get('synthesis',{}).get('technology',()):
        from .panel_edge_seal import prepare as prepare_poles
        d['edge_seals']=prepare_poles(d,modules,owners,it['settings'])
    if not draft and 'interval_arm' in it['settings'].get('synthesis',{}).get('technology',()):
        from .panel_interval_arm import prepare as qualify_interval
        d['interval_arms']=qualify_interval(d,modules,owners,it['settings'])
    if not draft and 'series_release' in it['settings'].get('synthesis',{}).get('technology',()):
        from .panel_series_release import prepare as energize
        d['series_release']=energize(d,modules,owners,it['settings'])
    if 'probe_series' in it['settings'].get('synthesis',{}):
        proposal=it['settings']['synthesis']['probe_series']
        from .panel_family_screen import estimate_scope
        d['catalogue_estimate']=estimate_scope(it,proposal)
    if not draft and 'signal_devices' in it['settings'].get('synthesis',{}):
        from .panel_annunciation import bind as bind_indicators
        bind_indicators(d,it['settings']['synthesis']['signal_devices'])
    names=set(d['inputs'])|set(d['logic']);g=nx.DiGraph();unresolved={}
    def declared(kind,label,used,allowed):
        unknown=sorted(used-allowed)
        if unknown:
            ensure(draft,'Необъявленные сигналы для '+label+' '+str(unknown))
            unresolved[kind+'.'+label]=unknown
    g.add_nodes_from(sorted(names))
    from .panel_protection import coverage
    coverage(d,declared)
    if any('instrument' in q for q in d['inputs'].values()):
        from .panel_insulation import bind as bind_instruments
        bind_instruments(d,declared)
    from .panel_output import configured
    configured(d)
    for k,x in d['duties'].items():
        if {'breaker_resource','residual_resource','release_resource'} & x.keys():
            from .panel_breaker import selected
            selected(x,d['resources'])
        if 'regulator_resource'in x:
            from .panel_condition import regulator
            regulator(x,d['resources'])
        if 'drive_resource'in x:
            declared('drive_resource',k,{x['drive_resource']},set(d['resources']))
    for k,q in d['inputs'].items():
        if 'observe' in q:declared('pickup',k,{q['sensing']},set(d['duties']))
        if 'contact_resource' in q:
            ref=q['contact_resource']
            declared('contacts',k,{ref},set(d['resources']))
            if ref in d['resources']:
                card=d['resources'][ref]
                ensure(card.get('contact_sets') and card['category']in (q['kind'],'contact_set','switch'),
                       'Несовместимая карточка контактных групп '+k)
    for label,q in d['logic'].items():
        uses=set()
        if 'pulse_ref'in q:
            ref=q['pulse_ref']
            declared('pulse',label,{ref},set(d['measures']))
            if ref in d['measures']:
                pulse=d['measures'][ref]['values']
                ensure('LIMIT'in pulse,'Не задан нижний предел длительности '+label)
                number(pulse['LIMIT'],0,10**7)
                if 'RELAY_LAG'in pulse:number(pulse['RELAY_LAG'],0,10**7)
        if q.get('behavior')=='threshold':
            signals=F.names(F.parse(q['expr']))
            ensure(len(signals)==1,'Укажите один измерительный вход порогового звена '+label)
            ref=next(iter(signals))
            declared('threshold',label,{ref},set(d['inputs']))
            if ref in d['inputs']:
                ensure(d['inputs'][ref]['kind']=='analog' and 'direction'in d['inputs'][ref],
                       'Задайте передаточную характеристику на аналоговом входе '+ref)
        for k in ('expr','reset','intent','required'):
            if k in q:uses.update(F.names(F.parse(q[k])))
        if 'supply'in q:
            supply=q['supply']
            declared('supply',label,{supply},set(d['inputs']))
            if supply in d['inputs']:
                origin=d['inputs'][supply]
                ensure(origin['kind']=='supply','Указано логическое условие вместо питания '+label)
                ensure(origin.get('domain','DC24')==q['domain'] and q['domain']!='DRY',
                       'Напряжение питания не соответствует исполнительному элементу '+label)
            uses.add(supply)
        target=q.get('target')
        if target:
            declared('target',label,{target},set(d['duties'])|set(d['external']))
            if target in d['external']:
                ensure(target not in d['duties'],'Неоднозначная граница '+target)
                ensure(d['external'][target]['direction'] in ('out','both'),
                       'Запрещено управлять входом, транзитом или чужой цепью '+label+' → '+target)
        declared('logic',label,uses,names)
        for k in sorted(uses):g.add_edge(k,label)
    if not draft and any(q['class']=='controlled' for q in d['duties'].values()):
        from .panel_mechanisms import bind
        d['mechanisms']=bind(d,policy(it['settings']))
    for k in ('properties','scenarios','external'):
        for label,q in d[k].items():
            used=set()
            for e in ([q['given'],q['must']] if k=='properties' else [u['expr'] for u in q.get('expect',[])] if k=='scenarios' else [q['expression']]if 'expression'in q else []):
                used.update(F.names(F.parse(e)))
            if k=='properties' and 'unless' in q:
                used.update(F.names(F.parse(q['unless'])))
            if k=='properties' and 'cases' in q:
                declared('cases',label,set(q['cases']),set(d['scenarios']))
            if k=='external' and 'receives' in q:
                members=set(q['receives'])
                ensure(not members&used,'Вход связи не должен совпадать с получаемым сообщением')
                for s in members|used:
                    if s in d['inputs']:
                        ensure(d['inputs'][s]['kind']=='telemetry','Укажите передаваемый статус '+s)
                declared('telemetry',label,members|used,set(d['inputs']))
                used.update(members)
            declared(k,label,used,names)
            if k=='external':
                if q['direction'] in ('in','through','outside'):
                    ensure(not used.intersection(d['logic']),'Собственная команда на внешнем входе или транзите '+label)
                if q['direction']=='outside':
                    ensure(not used,'Внешняя цепь не входит в функцию шкафа '+label)
            if k=='scenarios':
                if 'field'in q:
                    from .panel_loop import conditions
                    conditions(d,q,declared)
                writes=set().union(*(set(u['set']) for u in q['steps']))
                ensure(not writes.intersection(d['logic']),'Сценарий не может изменять внутреннюю функцию '+label)
                declared('steps',label,writes,set(d['inputs']))
    aliases=[q['tag']for q in d['duties'].values()if 'tag'in q]
    ensure(len(aliases)==len(set(aliases)),'Повторное назначение одного аппарата')
    ensure(nx.is_directed_acyclic_graph(g),'Неявная обратная связь. Состояние задаётся только формальным правилом удержания и отмены')
    order=[s for s in nx.lexicographical_topological_sort(g)if s in d['logic']]
    settings=policy(it['settings'])
    if any('synchronism' in q for q in d['inputs'].values()):
        from .panel_synchronism import sources as measurements
        for key,input_record in d['inputs'].items():
            if 'synchronism' in input_record:measurements(d,key,draft=draft)
    if any('selector' in q for q in d['inputs'].values()):
        from .panel_selectors import bind as selector_roles
        selector_roles(d,settings,draft=draft)
    if any('device_function' in q for q in d['inputs'].values()):
        from .panel_device_io import bind_roles
        bind_roles(d, settings, draft=draft)
    regions=it.get('regions',{})
    ensure(set(regions)<=set(d['logic']),'Неизвестная область оптимизации')
    for values in regions.values():
        fields(values,(),('passes','objectives','budget','seed'))
        policy({**settings,**values})
    if not draft:
        if ratings:=settings.get('synthesis',{}).get('service_ratings'):
            from .panel_service_budgets import validate as validate_ratings
            validate_ratings(ratings,d)
        if any(settings.get('synthesis',{}).get(k) for k in ('service_links','service_load','service_messages','service_readings','service_ratings')):
            ensure(it.get('regime_log') and it['regime_log'][-1].get('profile')=='nominal',
                   'Для связанного пуска и действия оператора выберите штатный режим')
        from .panel_acload import validate as check_ac
        check_ac(d)
        from .panel_motion import plan as check_responses
        check_responses(d)
        from .panel_operators import validate as controls
        controls(settings['controls'],d)
        for signal,allowed in settings['timers'].items():
            rule=d['logic'].get(signal,{})
            ensure(rule.get('behavior') in ('hold','edge','ton','tof','qualify','watchdog') and
                   ('release_ms'in rule or 'delay_ms'in rule or rule.get('behavior')=='edge'),
                   'Нужно действующее условие времени '+signal)
            for z in allowed:ensure(d['resources'].get(z,{}).get('category')=='time_unit','Неизвестное исполнение реле времени '+z)
        referenced=set(settings['focus']) | {n for a in settings['separate'] for n in a}
        ensure(referenced<=set(d['logic']),'Фокус и разделение применимы только к формальным функциям')
        ensure(set(settings['roles']) <= ROLES,'Неизвестная роль оборудования')
    if it.get('observer_log'):
        from .panel_observer import bind
        bind(d,it)
    if it.get('clock_log'):
        from .panel_clock_acceptance import bind as clocks
        clocks(d,it)
    return dict(**d,order=order,arcs=[list(x)for x in sorted(g.edges)],owners=owners,modules=modules,settings=settings,regions=regions,sources={x['id']:x for x in reg['records']+reg['criteria']},unresolved=unresolved)
