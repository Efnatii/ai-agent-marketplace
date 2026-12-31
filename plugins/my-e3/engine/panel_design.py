"""Typed design inputs for an embedded project. Nothing in this module can name
a wire, a terminal, a compiled device, a check result or a review decision.
"""
from copy import deepcopy
from .common import ensure, fields, symbol, string


def revise(item, edits):
    fields(edits, (), ('supply', 'observe', 'indicator_phase', 'watch_supply', 'telemetry',
                       'drive', 'consumption', 'meter_phase', 'contacts', 'dry_status','feedback',
                       'observe_until_ms','protection','regulator','selector_range','local_residual',
                       'drive_time','contact_limit','contact_form','contact_rating','parallel_store','basis','feedback_supply','output_package'))
    mods = item['modules']
    inputs = {k:q for m in mods for k,q in m.get('inputs',{}).items()}
    logic = {k:q for m in mods for k,q in m.get('logic',{}).items()}
    duties = {q['id']:q for m in mods for q in m.get('duties',[])}
    ext = {q['id']:q for m in mods for q in m.get('external',[])}
    resources = {q['id']:q for m in mods for q in m.get('resources',[])}
    cases = {q['id']:q for m in mods for q in m.get('scenarios',[])}
    records = {r['id'] for group in ('records','criteria') for r in item['registry'][group]}
    for group, rows in edits.items():
        ensure(type(rows) is dict and 0 < len(rows) <= 1024, 'Ожидаются условия по функциям '+group)
        if group=='basis':
            # Explicit many-to-many links, never an automatic group credit.
            for kind,links in rows.items():
                ensure(kind in ('duties','inputs','logic','measures','external','modes') and
                       isinstance(links,dict) and links,'Укажите вид и объект модели')
                for key,refs in links.items():
                    symbol(key)
                    ensure(type(refs) is list and refs and all(type(s) is str for s in refs)
                           and len(set(refs))==len(refs) and set(refs)<=records,'Проверьте основания '+key)
                    hits=[]
                    for m in mods:
                        part=m.get(kind,[])
                        if isinstance(part,dict):part=[dict(q,id=k) for k,q in part.items()]
                        for q in part:
                            if q['id']==key:
                                hits.append((m,m[kind][key] if kind in ('inputs','logic') else q))
                    ensure(len(hits)==1,'Требуется однозначный владелец '+key)
                    owner,entry=hits[0]
                    ensure(not set(refs)&set(entry['refs']),'Основание уже указано для '+key)
                    owner['applies']=sorted(set(owner['applies'])|set(refs))
                    entry['refs']=sorted(set(entry['refs'])|set(refs))
            continue
        for name,spec in rows.items():
            symbol(name)
            if group=='output_package':
                from .panel_output import assign
                assign(mods,resources,duties.get(name),spec)
            elif group == 'feedback_supply':
                symbol(spec)
                q=inputs.get(name)
                ensure(q and q.get('kind')=='feedback' and q.get('contact_resource') and
                       q.get('domain')=='DRY' and inputs.get(spec,{}).get('kind')=='supply' and
                       inputs[spec].get('domain') in ('DC24','AC220IT','AC240'),
                       'Проверьте тип контакта и источник повторителей '+name)
                q['feedback_supply']=spec
            elif group == 'parallel_store':
                from .panel_reserve import parallel
                parallel(mods,resources.get(name),spec)
            elif group == 'observe_until_ms':
                # Appending time can expose a late pulse. No events, expectations
                # or existing observation instants can be replaced or truncated.
                q=cases.get(name)
                ensure(q and type(spec) is int,'Укажите существующее испытание и время в мс')
                end=max([q.get('duration',0)]+[s['t'] for s in q['steps']]+
                        [e.get('until',e['t']) for e in q['expect']])
                ensure(end<spec<=10**7,'Продлить наблюдение можно только за последнюю точку')
                q['duration']=spec
            elif group=='protection':
                from .panel_breaker import configure
                configure(duties.get(name),resources,spec)
            elif group=='local_residual':
                from .panel_breaker import selected
                symbol(spec)
                q=duties.get(name)
                ensure(q and not q.get('residual_resource'),'Нужна существующая ветвь без отдельного УДТ')
                q['residual_resource']=spec
                selected(q,resources)
            elif group=='regulator':
                from .panel_condition import regulator
                symbol(spec)
                q=duties.get(name)
                ensure(q and not q.get('regulator_resource'),'Проверьте цепь стабилизатора')
                q['regulator_resource']=spec
                card=regulator(q,resources)
                q['rating']=card['title']
            elif group=='selector_range':
                from .common import number
                fields(spec,('article','low_v','high_v','url','source'))
                q=resources.get(name)
                ensure(q and q['category']=='selector' and spec['article'] and q.get('article')==spec['article']
                       and not {'low_v','high_v'}&q['limits'].keys() and not q.get('verified'),
                       'Доступны только незаполненные границы выбранного переключателя')
                number(spec['low_v'],1,q['limits']['rated'])
                number(spec['high_v'],q['limits']['rated'],1e5)
                string(spec['url'],520)
                string(spec['source'],400)
                q.update(url=spec['url'],source=spec['source'])
                q['limits'].update(low_v=spec['low_v'],high_v=spec['high_v'])
            elif group=='drive_time':
                from .panel_drive_time import configure
                configure(resources.get(name),spec)
            elif group=='contact_form':
                from .panel_contact_facts import add_form
                add_form(mods,name,spec)
            elif group=='contact_rating':
                from .panel_contact_facts import add_rating
                add_rating(resources,name,spec)
            elif group=='contact_limit':
                # Catalogue-independent physical count. An NC protective loop
                # is TRUE while healthy. Model polarity is relative to TRUE.
                fields(spec,('counts','sense','source','policy'))
                counts=spec['counts']
                fields(counts,(),('nc','no','co'))
                ensure(counts and all(type(v)is int and 0<v<=128 for v in counts.values()),
                       'Положительное физическое количество групп')
                ensure(spec['sense'] in ('actuated','released'),'Укажите полярность входа')
                string(spec['source'],240)
                query=inputs.get(name)
                ensure(query and query['kind'] in ('external','button','selector','feedback')
                       and query.get('state')!='verified' and not query.get('contact_resource')
                       and not query.get('contact_capacity') and name not in item['settings'].get('controls',{}),
                       'Проверьте происхождение и прежнее ограничение контактов '+name)
                if query['kind']=='external':
                    ensure(any(e['direction']=='in' and e.get('expression')==name for e in ext.values()),
                           'Нет входного интерфейса '+name)
                flip={'nc':'no','no':'nc','co':'co'}
                capacity={(flip[k] if spec['sense']=='released' else k):v for k,v in counts.items()}
                for m in mods:
                    q=m.get('inputs',{}).get(name)
                    if not q:continue
                    evidence='Физические группы '+str(counts)+' · 1 при '+('отпускании' if spec['sense']=='released' else 'срабатывании')
                    q.update(contact_capacity=capacity,contact_policy=spec['policy'],
                             contact_form={k:spec[k]for k in ('counts','sense','source')},
                             source=' · '.join(x for x in (q.get('source'),evidence,spec['source']) if x))
            elif group == 'supply':
                q=logic.get(name)
                ensure(q and not q.get('supply') and q.get('role') in ('indicator','alarm','monitor'),
                       'Дополнить можно только отсутствующее питание индикации или контроля '+name)
                symbol(spec)
                ensure(inputs.get(spec,{}).get('kind')=='supply','Источник не задан '+name)
                q['supply']=spec
            elif group == 'dry_status':
                # The unpowered observation is the state of a contact. Keep its
                # former power domain on a dedicated indicator. No command,
                # permissive, powered memory, test or target may be removed.
                q=logic.get(name)
                fields(spec,('indicator','evidence'))
                symbol(spec['indicator'])
                string(spec['evidence'],320)
                led=logic.get(spec['indicator'],{})
                ensure(q and q.get('role')=='alarm' and not q.get('critical')
                       and q.get('behavior','comb')=='comb' and q.get('supply')
                       and not set(q)&{'target','strategy','intent','load_ma','pickup_ma','required'}
                       and led.get('role')=='indicator' and led.get('expr')==name
                       and led.get('behavior','comb')=='comb' and not led.get('target')
                       and led.get('supply')==q['supply'] and led['domain']==q['domain']
                       and set(q['refs']) <= set(led['refs']),
                       'Сначала задайте самостоятельную индикацию того же сигнала и питания '+name)
                from . import formula as F
                used=F.names(F.parse(q['expr']))
                ensure(used and all(inputs.get(n,{}).get('domain')=='DRY'
                                      and inputs[n].get('kind') in ('external','feedback','monitor','physical')
                                      for n in used),'Нужны исходные контактные сигналы '+name)
                q.pop('supply')
                q.update(domain='DRY',role='contact',evidence=spec['evidence'])
            elif group == 'consumption':
                q=logic.get(name)
                fields(spec,('load_ma','evidence'),('pickup_ma','pickup_ms'))
                ensure(q and 'load_ma' not in q and spec['load_ma']>0,'Уточните незаполненную нагрузку '+name)
                string(spec['evidence'],380)
                for k,v in spec.items():
                    if k!='evidence':q[k]=v
                q['evidence']=(q.get('evidence','')+' '+spec['evidence']).strip()
            elif group in ('observe','indicator_phase','meter_phase','contacts','feedback'):
                ensure(name in inputs and inputs[name].get('state')!='verified','Проверенный или отсутствующий вход '+name)
                for m in mods:
                    q=m.get('inputs',{}).get(name)
                    if not q:continue
                    if group=='feedback':
                        fields(spec,('duty','role'))
                        d=duties.get(spec['duty'],{})
                        ensure(d and set(q['refs']) & set(d['refs']) and q['kind']=='feedback'
                               and not q.get('sensing') and not q.get('observe'),
                               'Проверьте назначение и основание обратной связи '+name)
                        q.update(sensing=spec['duty'],observe=spec['role'])
                    elif group=='observe':
                        ensure('observe' not in q,'Роль датчика уже задана '+name)
                        q['observe']=spec
                    elif group=='indicator_phase':
                        ensure('indicator_phase' not in q and any(t['role']=='indicator' and t['expr']==name
                               and not t.get('supply') and t['domain']=='AC240' for t in logic.values()),
                               'Нет прямого указателя напряжения '+name)
                        q['indicator_phase']=spec
                    elif group=='meter_phase':
                        fields(spec,('measurement','phase'))
                        symbol(spec['measurement'])
                        d=duties.get(spec['measurement'],{})
                        ensure(q['kind']=='supply' and d.get('class')=='premeasure' and d.get('mode')=='line'
                               and q.get('source')==d.get('zone') and q.get('source','').startswith('MEASURE_'),
                               'Нужен канал собственного ввода '+name)
                        q['source']=spec['measurement']
                        q['meter_phase']=spec['phase']
                    else:
                        symbol(spec)
                        ensure('contact_resource' not in q and 'contact_capacity' not in q and
                               set(resources.get(spec,{}).get('refs',[])) & set(q['refs']),
                               'Проверьте основание и имеющееся ограничение групп '+name)
                        q['contact_resource']=spec
            elif group=='drive':
                q=duties.get(name)
                symbol(spec)
                ensure(q and not q.get('drive_resource') and resources.get(spec,{}).get('category')=='motor_drive'
                       and set(q['refs']) & set(resources[spec]['refs']),'Проверьте основания выбора привода '+name)
                q['drive_resource']=spec
            elif group=='watch_supply':
                q=duties.get(name)
                fields(spec,('service','reason','ref'))
                string(spec['reason'],380)
                ensure(q and q.get('class')=='watch' and q.get('domain')=='DC24' and
                       q.get('phase')=='DC' and spec['service'] in ('EPO','COMM','CONTROL','AUX') and
                       spec['ref'] in q['refs'] and any(x.get('output')==spec['service'] and
                       x['class'] in ('converter','emergency') for x in duties.values()),
                       'Назначение источника контроля требует основания и действующей службы 24 В')
                q.update(zone=spec['service'],reference=spec['reason'])
            elif group=='telemetry':
                # Preserve the original transit as a separate unobserved input.
                # Unconfirmed communication data can never become verified here.
                fields(spec,('via','basis','function','quality'))
                for key in ('via','quality'):symbol(spec[key])
                q=ext.get(name)
                route=ext.get(spec['via'])
                ensure(q and q['direction']=='through' and not q['confirmed'] and not q.get('read_basis')
                       and q.get('expression') in inputs,'Ожидается неподтверждённый одиночный транзит '+name)
                key=q['expression']
                sensor=inputs[key]
                ensure(route and route['direction'] in ('in','both') and not route['confirmed'] and
                       route.get('expression')==spec['quality'] and spec['quality'] in inputs and
                       inputs[spec['quality']]['kind']=='telemetry' and sensor['kind']=='external'
                       and sensor.get('state')=='pending' and spec['basis'] in records and
                       spec['function'] in route['refs'],'Укажите отдельный канал данных и основание '+name)
                ensure(sum(x.get('expression')==key for x in ext.values())==1,
                       'Нужно отдельно проверить другие роли '+key)
                separate='PASS_'+name
                symbol(separate)
                ensure(separate not in inputs and separate not in logic,'Сигнал уже объявлен '+separate)
                old=deepcopy(sensor)
                for m in mods:
                    if key in m.get('inputs',{}):
                        m['inputs'][separate]=deepcopy(old)
                        x=m['inputs'][key]
                        x.update(kind='telemetry',source=spec['via']+' · '+x['title'],
                                 refs=sorted(set(x['refs'])|{spec['basis'],spec['function']}))
                        m['applies']=sorted(set(m['applies'])|set(x['refs']))
                    if any(t['id']==spec['via'] for t in m.get('external',[])):
                        m['applies']=sorted(set(m['applies'])|{spec['basis']})
                q['expression']=separate
                route['receives']=sorted(set(route.get('receives',[]))|{key})
                route['refs']=sorted(set(route['refs'])|{spec['basis']})
                inputs[separate]=old
    # The caller re-runs the type checker and records the entire dependency
    # closure before any write. Existing stimuli, criteria and P0 are immutable.
    return item
