"""Trace from each individual basis to a test and an explicit residual. Evidence is not acceptance."""
from __future__ import annotations
from collections import defaultdict, Counter
from itertools import product
from math import ceil
import re
import networkx as nx
from ...common import digest,ensure
from ...panel_power import live_network,linked
from ...panel_flow import propagate
from ...panel_control import parse
from ... import formula as F
def rc_check(m,b):
    # Check residual-current routing without presuming catalogue trip thresholds or immunity.
    rows=[];risks=[]
    for k,d in sorted(m['duties'].items()):
        v=d.get('rcd','NONE')
        if v=='NONE':continue
        parsed=re.fullmatch(r'([AB])(\d+)',v)
        ensure(parsed,'Отсутствует заданный класс дифференциальной защиты')
        op=[x for x in b['actions']if x['kind']=='monitor'and x['service']==k and x['start'].endswith('.DIFF')]
        target=op[0]['end'] if len(op)==1 else None
        edges=[e for e in b['arcs']if e['device']==target]
        gate=edges[0]['gate']if edges else None
        active=live_network(b,{gate:True})
        cut=live_network(b,{gate:False})
        all_poles=all(linked(active,e['left'],e['right'])and not linked(cut,e['left'],e['right'])for e in edges)
        refs=int(parsed[2])
        for frac in [0,.49,.5,.75,1,1.1,2.0]:
            ma=round(frac*refs,4)
            # Numerical threshold experiment, deliberately no real tripping time:
            # below 1.0 rated, the chosen ideal comparator is not an installation guarantee.
            summands=[2.5e3,-2.5e3+ma]if len(edges)<=2 else [900.,1100.,1200.,-3200.+ma]
            got=round(abs(sum(summands)),4)>=refs
            valid=got==(frac>=1)and all_poles and len(edges)==d['poles'] and isinstance(gate,str)
            rows.append(dict(service=k,tag=d['tag'],kind=parsed[1],limit=refs,ma=ma,toggle=got,poles=len(edges),
                            receiver=target,member=gate,returns=all_poles,passed=bool(valid)))
    return rows

def release_check(m,net):
    # Reconstruct the function of each feed from real poles and keep dual-source interfaces separated.
    d=m['duties'];entry={a['zone']:k for k,a in d.items()if a['class']=='entry'}
    pairs=[]
    for kind in ('release','premeasure'):
        for k,r in sorted(d.items()):
            if r['class']!=kind:continue
            zone=r['zone']
            if zone=='IT':continue
            src=zone[-1];other='A'if src=='B'else'B'
            for me,them,cb,ok in product((False,True),repeat=4):
                enabled=[z for z,v in ((src,me),(other,them)) if v]
                st={entry[src]+'_CB':cb,k+'_OK':ok}
                live,g=propagate(net,st,enabled,'off',False)
                actual=bool(live['ports'][k])
                pairs.append(dict(id=k,source=src,own=me,adjacent=them,closed=cb,guard=ok,present=actual,passed=actual==(me and ok)))
    return pairs

def structural(m,pack):
    b=pack['network']
    items=sorted(m['logic'])
    reports=pack['frames'];keys=pack['frame_signals']
    states=[bytes.fromhex(t['flags'])for t in reports]
    match=defaultdict(set);toggled=defaultdict(set);direct=defaultdict(set);conditions=defaultdict(set)
    events=defaultdict(set);witness={};actions=defaultdict(list)
    for x in pack['actions']:actions[x['sender']].append(x['receiver'])
    for n,s in m['scenarios'].items():
        for q in [*s['expect'],*s.get('_observation',{}).get('chain',())]:
            for signal in F.names(parse(q['expr'])):direct[signal].add(n)
    for n,s in m['properties'].items():
        for a in ('must',):
            for sig in F.names(parse(s[a])):conditions[sig].add(n)
    for q in pack['scenarios']:
        for k in q['switched']:toggled[k].add(q['id'])
    for idx,k in enumerate(keys):
        sample={}
        for i,s in enumerate(states):
            val=int(s[idx])
            if val not in sample:
                obs=reports[i]
                sample[val]=dict(frame=obs['seq'],scenario=obs['scenario'],t=obs['t'])
            if len(sample)==2:break
        witness[k]={'off':sample.get(0),'on':sample.get(1)}
    control={t['signal']:t for t in pack['circuits']}
    slots=defaultdict(list)
    for p in pack['local']:slots[p['name']].append(p)
    wire=defaultdict(list)
    for p in pack['wire_proof']:wire[p['name']].append(p)
    trace=nx.DiGraph()
    trace.add_nodes_from(sorted(keys));trace.add_edges_from(m['arcs'])
    mapping=[];coverage=[]
    for k in items:
        q=m['logic'][k];spot=control.get(k)
        keys_in=sorted(trace.predecessors(k));keys_out=sorted(trace.successors(k));related=sorted(nx.descendants(trace,k)|{k})
        terms=[n for n in related if n in control]
        ext=[e['id']for e in m['external'].values()if e.get('expression')==k]
        routes=[nx.shortest_path(trace,k,t)for t in terms if not any(j in control for j in nx.shortest_path(trace,k,t)[1:-1])]
        local=bool(slots[k])and all(q0['passed']for q0 in slots[k])
        graph=bool(routes)and all(control[z[-1]]['proof']and control[z[-1]]['closed_supply']for z in routes)
        rows=sum(it['rows']for it in slots[k])
        flags=witness[k]
        tested=bool(flags['on']and flags['off'])
        obligations=sorted({h for t in related for h in direct[t]})
        mappings=sorted({h for t in related for h in conditions[t]})
        bench=sorted({o for t in terms for o in actions[t]})
        mapping.append(dict(signal=k,title=q['title'],module=m['owners']['logic.'+k][0],role=q['role'],behavior=q.get('behavior','comb'),refs=q['refs'],
          expr=q['expr'],pre=keys_in,successors=keys_out,through=routes,direct=sorted(direct[k]),conditions=sorted(conditions[k]),toggled=sorted(toggled[k]),
          consumers=bench,external=ext,rows=rows,local=local,wire=graph,on_off=tested,witness=flags,
          downstream_tests=obligations,downstream_properties=mappings,ready=bool(local and tested and graph),separate=bool(direct[k]or conditions[k])))
    for k,s in sorted(m['inputs'].items()):
        flags=witness[k];children=sorted(trace.successors(k))
        outside=[t['id']for t in m['external'].values()if t.get('expression')==k]
        coverage.append(dict(signal=k,title=s['title'],kind=s['kind'],domain=s['domain'],state=s.get('state',''),witness=flags,
            uses=children,external=outside,refs=s['refs'],exercised=bool(flags['on']and flags['off']),applied=bool(children or outside)))
    join=pack['joins']
    return dict(function_map=mapping,input_map=coverage,
        coverage=dict(total=len(mapping),formal=sum(y['ready']for y in mapping),separate=sum(y['separate']for y in mapping),
          controlled=sum(y['on_off']for y in mapping),reached=sum(y['wire']for y in mapping),interfaces=len(join),
          seen=sum(y['both']for y in join),input_exercised=sum(y['exercised']for y in coverage),inputs=len(coverage),
          unused_inputs=[y['signal']for y in coverage if not y['applied']],source_scope=len(m['sources'])))

def conductor_status(wiring):
    """Missing assignments leave observations open. Do not invent a backfeed."""
    open_feeds=wiring.get('unpowered',[])
    open_coils=wiring.get('unresolved',[])
    gaps=len(open_feeds)+len(open_coils)
    wrong=sum(wiring.get('error_counts',{}).values()) or len(wiring.get('errors',()))
    mixed=sum(wiring.get('mixed',{}).values())
    failed=bool(wrong or mixed or not wiring.get('paths_consistent',wiring.get('passed')))
    pending=bool(gaps or not wiring.get('tests'))
    return dict(assessment='failed' if failed else 'pending' if pending else 'procedure',
        wrong=wrong,unknown=gaps,mixed=mixed,partial_outputs=open_feeds,partial_coils=open_coils,
        passed=False if failed else None if pending else True,
        risk='Для части цепей не определено питание или исполнение катушки.' if gaps else '',
        text='Сравнения ветвей, цепи катушек и совмещение источников проверены отдельно.')

def diagnostics(m,g):
    results={}
    b=g['network'];d=m['duties'];dev=b['devices']
    required_switches={q['id']:q['tag'] for q in d.values() if q.get('tag','').startswith('QF')}
    fitted_switches={q['service']:q['label'] for q in dev if q['kind']=='breaker' and q['role']=='CB'}
    assessed_switches={q['id'] for q in g['protections']}
    switches_ok=bool(required_switches) and all(fitted_switches.get(k)==v and k in assessed_switches for k,v in required_switches.items())
    signals=m['inputs'];logic=m['logic'];em=m['external'];frames=g['frames']
    benches=g['bench'];scen=g['scenarios']
    def bench(*keys):return [q for q in benches if q['kind']in keys]
    def cases(reg):return [s for s in scen if re.search(reg,s['id'])]
    def keep(key,title,place,tests,comment='',extra=True,risk=''):
        numerical=type(tests) is int
        if numerical:size=tests;errors=0;pending=0
        else:
            values=[z['passed'] if isinstance(z,dict) else z for z in tests]
            size=len(values);errors=sum(t is not None and not t for t in values);pending=values.count(None)
        ok=bool(size and errors==0 and not pending and extra)
        assessment=('failed' if errors or not extra else 'pending' if pending or not size else
                    'procedure' if numerical else 'met')
        results[key]=dict(id=key,label=title,stage=place,checked=size,wrong=errors,unknown=pending,
                          passed=None if assessment=='pending' else ok,text=comment,risk=risk,assessment=assessment)
    keep('CLAIMS','Формальные ограничения без пустых предпосылок','properties',g['properties'])
    keep('LOCAL','Проводимость местных условий','local',g['local'],str(sum(x['rows']for x in g['local']))+' наборов · '+
         str(sum(x.get('method')=='symbolic_conduction' for x in g['local']))+' символьных проверок')
    keep('CHECKPOINTS','Проверка действий на временных интервалах','states',g['states'])
    keep('PATHS','Путь от источника до потребителя','paths',g['paths'])
    keep('PE_PATH','Проверка непрерывности PE и отделения от N','earth',g['earth'],extra=not g['pe_issues'],risk='Сопротивление и фактические точки проверить при монтаже.')
    keep('RETURNS','Единый граф управления и возвраты катушек','global_contacts',g['global_contacts']['tests'])
    results['RETURNS'].update(conductor_status(g['global_contacts']))
    keep('START_RIG','Первый пуск, отсутствие сети и исчезновение обоих вводов','bench',bench('cold','start','off','auto','blackout','blackout_stop','blackout_cap','blackout_ups'))
    keep('START_BLOCK','Пуск от II без повторного подхвата','sources',g['sources'],extra=all(t['passed']for t in cases('KEY|PICKUP|TIMEOUT')))
    keep('MEMORY','Установка, подтверждение, отмена и повторный взвод','induction',g['induction']+cases('CANCEL|ACK_|KEY|PICKUP|REARM|BP_TO_|CONFLICT'),risk='Тип каждого прибора памяти и фактическая задержка не подтверждены.')
    keep('FRESH_START','Восстановление питания и механизма не повторяет команду','scenarios',cases('OFF_M|RES_REARM|OLD_|PICKUP|TIMEOUT|STOP|KEY|NO_AUTO|INT_'))
    keep('EPO_PATH','Два контактора и автомат во всех путях выдачи','cuts',g['cuts'],risk='При отказе всех трёх органов физического разрыва напряжение сохраняется.')
    keep('EPO_RIG','Исполнение останова с инерцией аппаратов','bench',bench('epo','blackout_stop'),risk='Проверка обнаруживает тройной отказ. Отсутствует гарантия снятия напряжения при таком отказе.')
    keep('POSITION','Несогласованные положения и контроль после действия','bench',bench('neutral','feedback','measure_open','measure_back')+cases('CB_TELEM|REPO_CONF|ALARM'),risk='Разрыв всех полюсов и исправность измерения требуют реальных подтверждений.')
    keep('TIE_GUARD','Четыре рабочих полюса секции и быстрого разрыва','sections',g['sections'])
    keep('ATS_COMMAND','Потеря, ввод резерва и приоритет останова','bench',bench('transfer','fire','stop','drive_loss')+cases('INT_|HAND_|SECT_MAN|CONFLICT'))
    keep('RETURN_DYN','Возврат с синхронизмом и резерв разрыва','bench',bench('transfer','sync','sync_path','fast_stuck','cb_stuck','both_stuck','lost_watch'),risk='Время механики при заданных сочетаниях. Предельное время параллели согласовать с источниками.')
    # The reference checker for split pulses is independent of the measured
    # command. No time on a different actuator may satisfy this condition.
    rule=next((p for p in g.get('cell_plan',[]) if p['signal']=='M3_CLOSE' and p.get('pulse_ref')),None)
    dur=[bool(x['pulse']) and all(t['ms']>rule['strict_min_ms'] for t in x['pulse'])
         for x in bench('transfer')] if rule else []
    keep('DRIVE_TIME','Непрерывный импульс секционного привода в опыте перевода','bench',dur or [None],
         risk='Команда возврата проверяется отдельно. Длительность на клеммах под нагрузкой не измерена.')
    keep('DUAL_IN','Свой ввод и только контроль перед его автоматом','before_entry',g['before_entry'])
    keep('SENSING','Цепи U, f и синхронизма, контроль измерительной ветви','before_entry',g['before_entry']+bench('sync_path','measure_open'),
        risk='Чувствительность, погрешность и обрыв после защиты не доказаны. Бюджет ТТ рассчитан для принятой нагрузки.')
    keep('PROTECTION','Состав аппаратов и разрыв каждого фидера','feeders',g['feeders']+g['protections'],extra=switches_ok,risk='Подтверждена коммутация в модели. Селективность и каталожное исполнение отдельно.')
    grading=g.get('adjacent_protections',g['grading'])
    keep('COORD','Сопоставление уставок смежных аппаратов','adjacent_protections',[q['long_time_reserve'] for q in grading],
       'Сравнение уставок',risk='Для всех пар необходимы кривые и предельные токи КЗ. Совпадение уставок требует отдельного обоснования.')
    exclusions=['IN1','IN2','BUSLINK','SPZ_BACKUP','IO_BACKUP','SPZ_MAIN','IO_MAIN']
    keep('DIFF_SCOPE','Местные УДТ без общего отключения','residual_test',g['residual_test'],
       extra=all(z in d and d[z].get('rcd','NONE')=='NONE'for z in exclusions) and all(d.get(z,{}).get('rcd')=='B30'for z in ('SOCKET_I','SOCKET_II')),
       risk='Испытан идеальный порог нулевой последовательности. Исполнение и время отключения аппаратов не проверены.')
    keep('INSULATION','Контроль IT и вторичной цепи 12 В','insulated',g['insulated']+cases('ACK_LOW|ALARM_FAIL|ALARM_RETURN'),risk='Проверяются два независимых участка. Уставки и чувствительность требуют паспортов.')
    keep('SUPPLY_RANGE','Напряжение на входах аппаратов','voltage_limits',[z['passes_range'] for z in g['voltage_limits']],
         risk='Нужны проверка аварийного обхода, потери питания и устойчивости при искажениях.')
    keep('BACKUP_ENERGY','Повторный подбор EPO по фактическим нагрузкам','backup_traces',
         [(v['lost']!=v['sufficient'])for v in g['backup_traces']],extra=g['battery_selection']['passed'],risk='Требуется испытать доступную энергию в конце срока службы и пуск после полного разряда.')
    keep('AGM_ENERGY','Выход внешнего ИБП и автономия по току одного канала','battery',1,extra=g['battery']['fits'],risk='Внешние блоки АКБ, реальная кривая, температура и время восстановления заряда открыты.')
    keep('CHARGE','Два разрешения, ограничение по фазам, отказ связи','sized_dispatch',g['sized_dispatch_permit']+g['sized_dispatch'],
         risk='Нуль команды не устраняет потребление остальных цепей. Нужны фактический канал задания и подтверждение его приёма.')
    keep('PHASE_SEARCH','Сопоставление альтернатив на одинаковых режимах','sized_alternatives',len(g['sized_alternatives']),
        'Диагностика без переноса фаз',extra=g['sized_phase_meta']['candidates']==3**len(g['sized_phase_meta']['roles']),
        risk='Выбор по пяти испытаниям не доказывает соответствие всего изделия.')
    base={r['family'] for r in g['sized_summary'] if r['base']}
    keep('LOAD_BANK','Рабочие режимы при ограничении задания по источнику','sized_electrical',
        [r for r in g['sized_electrical'] if r['family'] in base and r['allowed'] and not r.get('spare',False)],
        'Сравнение с неизменными уставками',risk='Есть режимы выше допустимого тока. Непрерывная работа в них не подтверждена.')
    from ...panel_functional import verify as functional_scope
    state,scope=functional_scope(g)
    keep('NO_TERMINALS','Граница электрического графа без монтажных посредников','network',
         [state],risk='Неизвестный тип остаётся на разборе. Размыкатели и датчики сохранены.')
    results['NO_TERMINALS']['examined']=scope
    keep('NO_EXTRAS','Граница управления климатом и внешним ИБП','external',
         [q['kind'] not in ('plc','external_control','ups_internal') and q['service']in d for q in dev],extra=not any(q['receiver']in('DIRECT_HVAC','AIR_DENY','DIRECT_FIRE')for q in g['actions']))
    keep('CLIMATE_BOUND','Защита и условия подключения климата','sized_peaks',
        [t['limit']==d['CLIMATE'].get('trip',d['CLIMATE']['amps'])for t in g['sized_peaks']if t['branch']==d['CLIMATE']['tag']],
        extra=em['DIRECT_HVAC']['direction']=='outside'and em['AIR_DENY']['direction']=='outside',risk='ГЧ и чувствительность к предельным токам показаны раздельно. Паспортные токи наружных и внутренних блоков нужны.')
    keep('FIRE_SCOPE','Независимые функции СПС, газа и диагностики','properties',
       [k in signals for k in ('BF_COMMON','BF_FAULT','BF_FIRE','BF_GAS','BF_LINE')]+bench('fire'),
       extra=em['DIRECT_HVAC']['direction']=='outside'and all(s in logic for s in ('SAO_HOLD','CF_TRIP','SPS_TROUBLE')),risk='Наличие всех отдельных контактов и подтверждение фактического останова привода не гарантированы.')
    keep('CHANNEL_BREAK','Отказ связи, достоверность и независимые подтверждения','scenarios',cases('CHG_|CB_TELEM|REPO_CONF|ALARM'),risk='Не подтверждены сигнал исправности линии и внешний протокол.')
    keep('COM_PORTS','Функции и направления обмена','external',
       [any(t.startswith('MEASURE_') and q.get('purpose') and q['direction']=='both' for t,q in em.items())]+[t in em and bool(em[t].get('purpose'))for t in ('OUT_RUNA','OUT_RUNB','OUT_RUNC','U1_485','HVAC485','U1_TCP')],
       risk='Контакт, регистр и кабель подтверждаются независимо. Транзит не является местной командой.')
    keep('UPS_PATH','Обычный и обходной рабочие пути','paths',g['cuts']+cases('CHECK_|BP_TO_|BP_UNDER_|ZERO_MAN'),risk='Использование полюсов выходного аппарата и механическую блокировку требуется подтвердить.')
    def feeder(*wanted):return [q for q in g['feeders']if q['service']in wanted]
    keep('ESSENTIAL','Питание ответственных потребителей и связи','feeders',feeder('PROCESS','WELL','IO_BACKUP','IO_MAIN','ACCESS'),
       extra=len(feeder('PROCESS','WELL','IO_BACKUP','IO_MAIN','ACCESS'))==5)
    keep('SPZ','Основной и резервный фидеры пожарной защиты','feeders',feeder('SPZ_BACKUP','SPZ_MAIN'),
        extra={q['source']for q in feeder('SPZ_BACKUP','SPZ_MAIN')}=={'A','B'},risk='Внешний АВР и селективность его выходов не доказаны.')
    keep('LIGHTING','Рабочий свет и ремонтное освещение 12 В','feeders',feeder('LIGHT','REPAIR'),extra=len(feeder('LIGHT','REPAIR'))==2)
    results['COORD']['open_pairs']=[dict(source=r['upstream'],receiver=r['downstream'])for r in grading if not r.get('accepted')]
    if results['COORD']['open_pairs'] and results['COORD']['passed']:
        results['COORD']['assessment']='ordering_only'
    return results

def trace(m,pack):
    obj=m['obligations'];probe=diagnostics(m,pack);anchors=defaultdict(lambda:defaultdict(list))
    for s in ('logic','duties','inputs','external','properties','scenarios','modes','measures','resources','obligations'):
        for n,e in m[s].items():
            for ref in e['refs']:anchors[ref][s].append(n)
    tests={z['id']:z['passed']for z in pack['properties']+pack['scenarios']}
    pieces={r['signal']:r for r in pack['function_map']}
    checklist={};classes=Counter();match=Counter()
    for k,v in m['sources'].items():
        addr={kind:sorted(items)for kind,items in anchors[k].items()};jobs=[obj[o]for o in addr.get('obligations',[])]
        wants=sorted({j for t in jobs for j in t['check']})
        ensure(set(wants)<=probe.keys(),'Проверка без процедуры '+str(set(wants)-probe.keys()))
        direct=[y for field in ('scenarios','properties')for y in addr.get(field,[])]
        called=[probe[x]['passed']for x in wants]+[tests[i]for i in direct]
        ids=addr.get('logic',[])
        for n in ids:called.append(pieces[n]['ready'])
        if addr.get('duties'):
            ss=set(addr['duties'])
            called.extend(q['passed']for q in pack['feeders']if q['service']in ss)
            called.extend(q['passed']for q in pack['paths']if q['id'].split('.')[0]in ss)
        # Direct evidence and cross-document limitations can coexist on the same row.
        residual=list(dict.fromkeys([q['needs']for q in jobs]+[probe[t]['risk']for t in wants if probe[t]['risk']]))
        residual+=[m['external'][i]['purpose'] for i in addr.get('external',[]) if not m['external'][i]['confirmed']]
        if not residual and any(t in addr for t in ('resources','modes','measures')):
            residual.append('Числовые границы заданы в модели. Фактические характеристики источника и аппаратов требуют отдельного подтверждения.')
        if not addr:state='без привязки'
        elif False in called:state='расхождение проверки'
        elif None in called:state='не хватает данных'
        elif called:state='модель с условием'if residual else'модель'
        elif any(q['area']=='retired'for q in jobs):state='исключено'
        elif jobs:state='граница'
        else:state='основание'
        group='реестр'if 'row'in v else'задача'
        level='предметно'if set(addr)-{'obligations'}else 'по группе'if jobs else'пропуск'
        checklist[k]=dict(section=group,origin=v.get('row'),links=addr,check=wants,scope=level,stage=state,owner=sorted({q['owner']for q in jobs}),
              tested=any(x is not None for x in called),observations=sum(x is not None for x in called),
              test_ok=False if False in called else True if called and all(called) else None,remaining=list(dict.fromkeys(residual)),
              accepted=False)
        classes[group+' · '+state]+=1;match[group+' · '+level]+=1
    raw=pack['coverage']
    raw.update(references=dict(classes),link_types=dict(match),procedures=len(probe),unmatched=[k for k,v in checklist.items()if not v['links']],
       raised=[k for k,q in probe.items()if not q['passed']],unresolved=[k for k,q in probe.items()if q['risk']])
    return checklist,dict(audit_steps=list(probe.values()),obligations=list(obj.values()))
def perform(m,g):
    g.update(structural(m,g),residual_test=rc_check(m,g['network']),before_entry=release_check(m,g['network']))
    proof,data=trace(m,g);g.update(data)
    return proof
