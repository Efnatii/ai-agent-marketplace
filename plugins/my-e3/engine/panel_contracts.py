"""Atomic, read-only acceptance predicates anchored to literal source excerpts.

Predicates may observe a calculated plant, a state trace or an independent physical
experiment. They cannot assign a wire, select a winning variant or waive a check.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from .common import digest,ensure,fields,integer,string,rid
from . import formula as F
from .panel_project import base,write,rows,effective
from .panel_events import evaluate,validate_time

# The public contract carries an observation and its unit. No generic code,
# callable, SQL, file path, net object or pre-computed verdict is accepted.
from . import panel_grid_review as grid_review, panel_field_evidence as field_evidence
from . import panel_resilience as resilience, panel_ports as ports
SHAPES={
    **resilience.SHAPES,
    **ports.SHAPES,
    **grid_review.SHAPES,
    **field_evidence.SHAPES,
    'ownership':(('channels','stop','cases'),('tie','latency_ms','observe','decision')),
    'memory_cycle':(('output','cases'),('hold_ms',)),
    'contrast':(('case','changes','observations'),('same_inputs_at','pair')),
    'function_trace':(('output','origin','aspect'),('case','at_ms','input','receiver','origin_stamp')),
    'future_conflict':(('case','input','second','at_ms','shift_ms','output','min_exclusive_ms'),('unless',)),
    'no_passives':((),()),
    'transfer_order':(('service',),()),
    'transfer_sync':(('service',),()),
    'transfer_backup':(('service',),()),
    'parallel_time':(('service',),('maximum_ms',)),
    'tie_settings':(('service','rated_a','phase_a','neutral_a'),()),
    'phase':(('service','expected'),()),
    'ac_reserve':(('service','profiles'),('min_reserve_a',)),
    'open_feeder':(('service',),('allowed_poles',)),
    'inlet_breaker':(('service','amount'),()),
    'sections':(('amount',),()),
    'mount_span':((),('rails_mm','gap_mm','bases','occupied','hardware','rails_source','rail_labels')),
    'feed_load':(('signal',),()),
    'input_terminals':(('signal',),()),
    'common_source':(('drive','outputs','case','at_ms','at_check_ms','must','fault'),('until_ms','watch','responses')),
    'galvanic':(('service',),()),
    'pe_route':(('service',),()),
    'supply_range':(('resource','profiles'),()),
    'protection_pair':(('service','upstream','aspect'),('up_role','down_role')),
    'transformer_burden':(('service','channel','expected'),()),
    'feed_origin':(('service','expected'),()),
    'local_residual':(('exceptions',),()),
    'area':(('interface','direction'),('owner',)),
    'usage':(('interface','expected'),()),
    'supply_state':(('input','profile','expected'),()),
    'independent':(('input','second','profile'),()),
    'pickup':(('input',),()),
    'sensor':(('input','unit','samples'),()),
    'audit':(('method',),()),
    'relative_order':(('given','must','cases'),()),
    'window':(('mode','given','must','within_ms'),('after_ms','hold_ms','unless','response','cases')),
    'pulse':(('output','cases','min_exclusive_ms'),('max_ms','unless')),
    'timer_input':(('output','cases','aspect'),()),
    'history_pair':(('output','aspect'),()),
    'contacts':(('input','no','nc','co'),()),
    'observation':(('case','expr','at_ms'),('until_ms',)),
    'event_order':(('case','input','second','at_ms','shift_ms','must'),('until_ms',)),
    'pulse_order':(('case','input','second','at_ms','shift_ms','output','min_exclusive_ms'),('max_ms','unless')),
    'property':(('property',),()),
    'scenario':(('case',),()),
    'trace_equivalence':(('case',),()),
    'loss':(('case','drive','output','at_ms','at_check_ms','must'),('fault','until_ms')),
    'capacity':(('input',),()),
    'current':(('family','profiles','regime'),('grid','season')),
    'priority':(('cases','given','must'),()),
    'routes':(('paths',),()),
    'boundary':(('input',),()),
    'origin':(('resource',),()),
}
BASE=('id','ref','quote','kind','title')


def validate(q, records, current, model=None):
    ensure(isinstance(q,dict) and isinstance(q.get('kind'),str) and q['kind'] in SHAPES,'Неизвестный тип критерия')
    kind=q['kind']
    required,optional=SHAPES[kind]
    fields(q,BASE+required,optional+('basis','use'))
    ensure(q.get('use','diagnostic') in ('diagnostic','condition'),'Допустимы диагностический опыт и обязательное условие')
    rid(q['id'])
    string(q['title'],240)
    string(q['ref'],180)
    string(q['quote'],4000)
    ref=q['ref']
    ensure(ref in records,'Укажите существующий пункт реестра')
    overlay=current.get(ref,{})
    from .panel_trace import retired
    ensure(not retired(records[ref],overlay),'Пункт снят')
    if 'basis' in q:
        string(q['basis'],180)
    last=next(iter(overlay.get('amendments',[])[-1:]),None)
    ensure(q.get('basis')==last,'Критерий должен ссылаться на текущее изменение основания')
    texts=[overlay.get('text',records[ref]['text'])]+[x['text']for x in overlay.get('notes',[])]
    ensure(len(q['quote'].strip())>=4 and any(q['quote'] in s for s in texts),
           'Нужна точная выдержка из пункта '+ref)
    if kind in ports.SHAPES:return ports.validate(q,model)
    if kind in resilience.SHAPES:return resilience.validate(q,model)
    if kind in grid_review.SHAPES:return grid_review.validate(q,model)
    if kind in field_evidence.SHAPES:return field_evidence.validate(q,model)
    if kind=='function_trace':
        from .panel_casefile import validate as check_trace
        return check_trace(q,records,current,model)
    if kind in ('transfer_order','transfer_sync','transfer_backup','parallel_time','tie_settings'):
        from .profiles.transfer.transfer_chain import validate as validate_transfer
        return validate_transfer(q,model)
    if kind=='contrast':
        from .panel_differential import validate as validate_contrast
        return validate_contrast(q,model)
    if kind=='ownership':
        from .panel_arbitration import validate as validate_arbitration
        return validate_arbitration(q,model)
    if kind=='common_source':
        from .panel_common_source import validate as validate_group
        return validate_group(q,model)
    if kind=='memory_cycle':
        if model is not None:
            ensure(model['logic'].get(q['output'],{}).get('behavior') in ('hold','latch','tof','edge'),
                   'Нужна функция удержания')
        integer(q.get('hold_ms',1),1,10**7)
    if kind=='supply_state':ensure(q['expected']in ('on','off'),'Для supply_state укажите expected как строку on или off')
    if kind in ('feed_load','input_terminals'):
        string(q['signal'],16)
        if model is not None:
            ensure(q['signal'] in model['inputs'],'Входная группа не найдена')
        return
    if kind=='mount_span':
        from .panel_mount import validate as validate_mount
        validate_mount(q)
        return
    for k in (*required,*optional):
        if k not in q:
            continue
        v=q[k]
        if k=='min_reserve_a':
            from .common import number
            number(v,0,1000000)
        elif k=='allowed_poles':
            ensure(type(v)is list and 1<=len(v)<=4,'Укажите допустимые значения числа полюсов')
            for n in v:integer(n,1,4)
            ensure(len(set(v))==len(v),'Повтор числа полюсов')
        elif k=='amount':
            integer(v,1,4 if kind=='inlet_breaker'else 2)
        elif k=='channel':
            integer(v,1,1000)
        elif k in ('no','nc','co'):
            integer(v,0,10000)
        elif k=='samples':
            from .panel_observations import check_samples
            check_samples(v)
        elif k=='exceptions':
            ensure(type(v) is list and len(v)<=2000,'Требуется перечень исключений')
            for name in v:rid(name)
            ensure(len(v)==len(set(v)),'Повтор исключения')
        elif k in ('cases','profiles','paths'):
            ensure(type(v)is list and 0<len(v)<=2000,'Ожидается непустой список '+k)
            for x in v:string(x,200)
            ensure(len(set(v))==len(v),'Повтор в перечне '+k)
        elif k.endswith('_ms'):
            integer(v,0,10**7)
        else:
            string(v,1000)
    if kind=='phase':
        ensure(q['expected'] in ('L1','L2','L3','3L'),'Требуется исходная фаза')
    if kind=='transformer_burden':
        ensure(q['expected'] in ('L1','L2','L3'),'Требуется фаза ТТ')
    if kind=='protection_pair':
        ensure(q['aspect']in ('current','band','table','selectivity'),'Проверьте разность уставок, диапазоны, запас по таблице либо селективность')
        roles=(q.get('up_role','CB'),q.get('down_role','CB'))
        if q['aspect']=='table':ensure(roles==('CB','CB'),'Табличное сравнение доступно только для пары автоматов')
        ensure(all(k in ('CB','ACTUATION')for k in roles),'Укажите роль защиты CB или ACTUATION')
        ensure(q['upstream']!=q['service'] or roles[0]!=roles[1],'Укажите два разных аппарата защиты')
        if model:ensure(q['upstream']in model['duties'],'Нет вышестоящего назначения')
    if kind=='history_pair':
        ensure(q['aspect'] in ('output','column'),'Проверьте необходимость истории выхода или различимость по одной ячейке')
        if model and q['aspect']=='column':
            ensure(model['logic'].get(q['output'],{}).get('behavior','comb')not in ('comb','threshold'),
                   'Для проверки памяти укажите ячейку с состоянием')
    if kind=='timer_input':
        ensure(q['aspect']in ('high','low','power_reset','ready','maintained','rearm'),'Укажите предмет проверки входа таймера')
        if model is not None:
            signal=model['logic'].get(q['output'],{})
            ensure('release_ms'in signal or 'delay_ms'in signal or signal.get('behavior')=='edge','Укажите функцию с заданной выдержкой')
    if kind=='contacts':
        ensure(q['no']+q['nc']+q['co']>0,'Задайте состав собственных групп аппарата')
    if kind=='feed_origin':
        ensure(q['expected'] in ('A','B'),'Выберите нормальную секцию питания A или B')
        if model is not None:
            ensure(model['duties'].get(q['service'],{}).get('class') in ('feeder','ups_in'),
                   'Укажите отходящую линию или ввод внешнего источника')
    if kind=='audit':
        from .panel_checks import METHODS
        ensure(q['method'] in METHODS,'Укажите измеримый метод из '+', '.join(sorted(METHODS)))
    if kind=='area':
        ensure(q['direction'] in ('in','out','through','both','outside'),'Вид внешнего стыка')
    if kind=='usage':
        ensure(q['expected'] in ('send','read','passive','tap','outside','duplex'),'Роль на границе')
    if kind in ('supply_state','independent'):
        ensure(q['profile']in ('normal','only_A','only_B','dark','stored','battery','return_off','start_key','start_locked','backed'),
               'Неизвестный источник или режим расчёта')
        ensure(q['input']!=q.get('second'),'Выберите два разных источника')
        if model is not None:
            for field in ('input','second'):
                if field in q:ensure(model['inputs'].get(q[field],{}).get('kind')=='supply','Нужен вход питания')
    if kind=='current':
        ensure(q['regime'] in ('all','permitted','no_charge','regulated'),'Режим ограничения тока')
    if kind=='relative_order':
        ensure(q.get('use','diagnostic')=='diagnostic','Порядок без заданного срока служит диагностике')
        ensure(F.parse(q['given'])!=F.parse(q['must']),'Пуск и результат должны различаться')
    if kind=='window':
        ensure(q['mode'] in ('event','transition'),'Режим временного условия')
        validate_time(q)
    if kind in ('pulse','pulse_order'):
        if 'max_ms' in q:ensure(q['max_ms']>q['min_exclusive_ms'],'Невозможная длительность импульса')
        if model:
            ensure(model['logic'].get(q['output'],{}).get('behavior') in ('hold','edge','latch','comb','ton','tof'),
                   'Для опыта нужен наблюдаемый дискретный выход')
    if kind=='loss':
        ensure(q.get('fault','hold') in ('hold','active','inactive'),'Недопустимый вид отказа')
        ensure(q['at_check_ms']>=q['at_ms'] and (q.get('fault','hold')!='hold' or q['at_ms']>0),
               'Для отказа нужны предыстория и последующий контроль')
    if 'until_ms' in q:
        ensure(q['until_ms']>=q.get('at_check_ms',q['at_ms']),'Неверный интервал')
    used=set()
    for k in ('given','must','expr','unless'):
        if k in q:
            used.update(F.names(F.parse(q[k])))
    if model is not None:
        ensure(used<=set(model['logic'])|set(model['inputs']),'Критерий использует необъявленные сигналы')
        if kind=='ac_reserve':
            ensure(all(model['modes'].get(n,{}).get('category')=='ac_case'for n in q['profiles']),
                   'Для запаса по току укажите режимы ac_case')
        for k,section in (('case','scenarios'),('property','properties'),('input','inputs'),
                          ('resource','resources'),('service','duties'),('interface','external'),('output','logic')):
            if k in q:
                ensure(q[k]in model[section],'Нет объекта '+section+'.'+q[k])
        if 'drive'in q:
            ensure(q['drive'] in model['inputs'] or q['drive'] in model['logic'],'Нет управляющего условия')
        if 'cases' in q:
            ensure(set(q['cases'])<=set(model['scenarios']),'Есть неизвестные сценарии')
        if kind in ('event_order','pulse_order'):
            from .panel_order import prepare
            prepare(q,model)
        if kind=='future_conflict':
            from .panel_fork import split
            split(model,q)


def attach(name,parent,note,impact,contracts,objectives=None):
    old,_,_=base(name,parent,note,impact)
    ensure(old['kind']=='registry' or old.get('embedded'),'Критерии задают в автономном проекте')
    from .panel_rules import join
    model=join(old) if old['kind']=='assembly' else None
    item=deepcopy(old)
    tests=item.setdefault('contracts',[])
    used={q['id'] for q in tests}
    records=rows(item)
    overlay=effective(item)
    for q in contracts:
        validate(q,records,overlay,model)
        if q['kind']in ('ownership','grid_assignment') and 'decision' in q:
            ensure(any(v['id']==q['decision'] and v['target']==q['ref']for v in item.get('decisions',())),
                   'Указанное решение не относится к основанию критерия')
        if q['kind']=='function_trace':
            from .panel_casefile import validate as check_trace,stamp
            ensure('origin_stamp' not in q,'Отпечаток первичного основания назначает компилятор')
            check_trace(q,records,overlay,model,binding=True)
            q=dict(q,origin_stamp=stamp(q['origin'],records,overlay))
        ensure(q['id'] not in used,'Уже задан критерий '+q['id'])
        tests.append(q)
        used.add(q['id'])
    from .panel_records import pin_tests
    anchors=pin_tests(name,old,contracts,{} if objectives is None else objectives)
    item.setdefault('test_objectives',{}).update(anchors)
    return write(name,parent,item,note,added=len(contracts),total=len(tests),save_study=bool(item.get('study')),
                 prior_failures=sum(q['kind']=='prior_failure'for q in anchors.values()),
                 separate_risks=sum(q['kind']=='separate_risk'for q in anchors.values()))


def reading(case,expression,begin,end,condition=None):
    expr=F.parse(expression)
    when=F.parse(condition) if condition is not None else None
    names=F.names(expr)|F.names(when) if when is not None else F.names(expr)
    state={s:False for s in names}
    frames={e['t']:e['delta'] for e in case['trace']}
    tested=0
    for t in sorted({begin,end,*frames}):
        if t>end or t>case['duration']:
            break
        for s,v in frames.get(t,{}).items():
            if s in state:
                state[s]=bool(v)
        if t<begin or (when is not None and not F.ref(when,state)):
            continue
        tested+=1
        if not F.ref(expr,state):
            return False,dict(case=case['id'],t=t,state=dict(sorted(state.items())),observations=tested)
    complete=bool(tested and end<=case['duration'] and not case.get('uncertain'))
    return True if complete else None,dict(case=case['id'],begin=begin,end=end,observations=tested,complete=complete)


def current(q,data,*,failed_indices=None,working_only=False):
    bank=data.get('sized_electrical',data.get('electrical',[]))
    labels=set(q['profiles'])
    def permitted(x):
        return x['family']==q['family'] and x['profile'] in labels and (
            'grid' not in q or x['area']==q['grid']) and ('season' not in q or x['mode']==q['season'])
    set0=[r for r in bank if permitted(r) and not (working_only and r.get('spare',False))]
    kind=q['regime']
    if kind=='regulated':
        caps={(x['family'],x['grid'],x['load'],x['mode']):x['total'] for x in data.get('sized_limits',data.get('electric_limits',[]))}
        def fits(r):
            key=(r['family'],r['area'],r['profile'],r['mode'])
            return key in caps and r['allowed'] and 2*r['unit'] <= (caps[key] or 0)
    elif kind=='no_charge':
        def fits(r):return r['unit']==0
    elif kind=='permitted':
        def fits(r):return r['allowed']
    else:
        def fits(r):return True
    selected=[r for r in set0 if fits(r)]
    missing=sorted(labels-{x['profile'] for x in selected})
    failed=[x for x in selected if not x['passed']]
    if failed_indices is not None:
        # Preserve individual samples even if two rows have equal displayed values.
        rejected={id(x) for x in failed}
        failed_indices.extend(i for i,x in enumerate(bank) if id(x) in rejected)
    worst=min(selected,key=lambda x:x['delta'],default=None)
    groups=lambda seq:{(x['mode'],x['area'],x['profile']) for x in seq}
    removed=groups(set0)-groups(selected)
    result=False if failed else None if missing or removed or not selected else True
    return result,dict(all_rows=len(set0),used=len(selected),excluded=len(set0)-len(selected),
                       uncovered_profiles=missing,missing_modes=len(removed),failed=len(failed),
                       worst={k:worst[k] for k in ('profile','unit','mode','area','pole','line','delta')} if worst else None)


def measure(q,model,data):
    kind=q['kind']
    if kind in ports.SHAPES:return ports.measure(q,model,data)
    if kind in resilience.SHAPES:return resilience.measure(q,model,data)
    if kind in field_evidence.SHAPES:return field_evidence.measure(q,model,data)
    if kind in ('transfer_order','transfer_sync','transfer_backup','parallel_time','tie_settings'):
        from .profiles.transfer.transfer_chain import measure as transfer
        return transfer(q,model,data)
    if kind=='ownership':
        from .panel_arbitration import evaluate as ownership
        return ownership(q,data)
    if kind=='common_source':
        from .panel_common_source import observe
        return observe(q,model,data)
    if kind=='memory_cycle':
        from .panel_lifecycle import evaluate_cycle
        return evaluate_cycle(q,data)
    if kind in ('feed_load','input_terminals'):
        from .panel_contact_ledger import measure as feed
        return feed(q,data)
    if kind=='mount_span':
        from .panel_mount import read
        from .panel_rail_bound import enrich
        ok,report=read(q,data)
        enrich(q,data,model,report)
        return ok,report
    if kind in ('event_order','pulse_order'):
        from .panel_order import observe
        return observe(q,model,data)
    if kind=='sections':
        from .panel_isolation import count_sections
        return count_sections(q,data)
    if kind in ('open_feeder','pe_route','galvanic','inlet_breaker'):
        from .panel_isolation import observe
        return observe(q,data)
    if kind in ('protection_pair','supply_range','transformer_burden'):
        from .panel_protection import reading as protection_reading
        return protection_reading(q,data)
    if kind=='ac_reserve':
        from .panel_acload import current as ac_current
        return ac_current(q,data)
    if kind=='history_pair':
        from .panel_statecost import witness
        return witness(q,data)
    if kind=='timer_input':
        from .panel_timerports import criterion
        return criterion(q,data)
    if kind=='contacts':
        key=q['input']
        required={k:q[k]for k in ('no','nc','co')if q[k]}
        inp=next((x for x in data.get('input_demand',())if x['signal']==key),None)
        # The desired count alone is not evidence of installed groups.
        m=next((x for x in data.get('input_mechanisms',())if x['signal']==key),None)
        if not inp or not m or not m.get('slots') or m.get('inferred'):
            return None,dict(input=key,expected=required,reason='Нужна выбранная конфигурация входа')
        from collections import Counter
        present=Counter(g['kind']for g in m['slots'])
        known=all(g.get('pins')for g in m['slots'])
        good=(dict(present)==required and inp['fits']is True)
        return (good if not good or known else None),dict(input=key,actual=dict(present),expected=required,
               selected=m['card'],occupied=inp['groups'],terminals=known,verified=inp['verified'],physical_approval=False)
    if kind in ('feed_origin','local_residual'):
        from .panel_branch import feed,differential
        return (feed if kind=='feed_origin' else differential)(q,model,data)
    if kind=='no_passives':
        from .panel_functional import verify
        return verify(data)
    if kind=='usage':
        from .panel_boundary import criterion
        return criterion(q,data)
    if kind in ('supply_state','independent'):
        from .panel_supply import check
        return check(q,data)
    if kind=='pickup':
        row=next((r for r in data.get('load_envelope',[]) if r['supply']==q['input']),None)
        if row is None:return None,dict(missing=q['input'])
        return row['passed'],dict(source=row['supply'],peak=row['peak'],steady=row['steady'],
              missing_current=len(row['no_ma']),missing_peak=len(row['no_peak']),unseen=len(row['unseen']),first=row['first'])
    if kind=='sensor':
        from .panel_observations import probe
        return probe(model,q)
    if kind=='phase':
        # Require a phase on the compiled incoming arc. A label in the source is insufficient.
        service=q['service']
        starts=sorted({a['left'] for a in data['network']['arcs'] if a['service']==service
                       and a['left'].startswith(('BUS.','GRID.')) and a['left'].rsplit('.',1)[-1] in ('L1','L2','L3')})
        got=sorted({s.rsplit('.',1)[-1]for s in starts})
        expected=['L1','L2','L3'] if q['expected']=='3L' else [q['expected']]
        return (got==expected if got else None),dict(service=service,origins=starts,expected=expected,actual=got)
    if kind=='area':
        r=model['external'][q['interface']]
        matched=r['direction']==q['direction'] and r['owner']==q.get('owner',r['owner'])
        return matched,dict(direction=r['direction'],owner=r['owner'],confirmed=r['confirmed'])
    if kind=='relative_order':
        from .panel_events import relative_order
        return relative_order(q,data.get('scenarios',[]))
    if kind=='window':
        t=evaluate(dict(q,refs=[q['ref']]),data.get('scenarios',[]))
        return (t['passed'] if t['observed'] else None),{k:v for k,v in t.items() if k not in ('id','title','refs')}
    if kind=='pulse':
        from .panel_timefit import measure
        return measure(q,model,data)
    if kind=='trace_equivalence':
        from .panel_records import agreement
        return agreement(q,data)
    if kind=='observation':
        case=next((x for x in data.get('scenarios',[]) if x['id']==q['case']),None)
        if case is None:return None,dict(missing=q['case'])
        return reading(case,q['expr'],q['at_ms'],q.get('until_ms',q['at_ms']))
    if kind=='priority':
        selected=[c for c in data.get('scenarios',[]) if c['id'] in q['cases']]
        verdicts=[reading(c,q['must'],0,c['duration'],q['given']) for c in selected]
        bad=next((v for a,v in verdicts if a is False),None)
        absent=[v['case'] for a,v in verdicts if a is None]
        complete=(len(selected)==len(q['cases']) and not absent)
        return (False if bad else True if complete else None),dict(tested=len(verdicts)-len(absent),unseen=absent,first=bad)
    if kind in ('scenario','property'):
        section,ident=('scenarios',q['case']) if kind=='scenario' else ('properties',q['property'])
        row=next((r for r in data.get(section,[]) if r['id']==ident),None)
        if row is None:return None,dict(missing=ident)
        detailed={k:row[k] for k in ('id','title','feasible','broken','counterexample','errors') if k in row}
        return (row['passed'] if row.get('observed',True) and row.get('feasible','sat')=='sat' else None),detailed
    if kind=='loss':
        from .panel_faults import Failure
        from .panel_wired import Compiled
        from .panel_sequence import simulate
        owners=sorted({p['owner'] for p in data.get('group_usage',[]) if p['drive']==q['drive'] and q['output']in p['targets']})
        if not owners:
            return None,dict(missing='Нет наблюдаемой группы заданной функции')
        rows=[]
        for part in owners:
            case=model['scenarios'][q['case']]
            controller={k:data[k]for k in ('receivers','contacts','actions')}
            target=Failure(data,q['at_ms'],part,'device',q.get('fault','hold'))
            replay=simulate(model,dict(controller,_compiled=Compiled(model,data),
                                       _experiment=target,_probes=[q['at_ms']]),case)
            ok,e=reading(replay,q['must'],q['at_check_ms'],q.get('until_ms',q['at_check_ms']))
            rows.append(dict(owner=part,groups=len({p.get('pair')or p['id']for p in target.pins}),
                             passed=ok,observation=e))
        outcomes={r['passed'] for r in rows}
        return (False if False in outcomes else None if None in outcomes else True),dict(experiments=rows)
    if kind=='capacity':
        row=next((a for a in data.get('input_demand',[]) if a.get('signal')==q['input']),None)
        if not row:return None,dict(missing=q['input'])
        return (row['fits'] if row.get('verified') or row.get('fits')is False else None),row
    if kind=='current':
        return current(q,data)
    if kind=='routes':
        parts=defaultdict(list)
        for a in data.get('paths',[]):
            if a['id'] in q['paths']:parts[a['id']].append(a['passed'])
        found={key:all(values) for key,values in parts.items()}
        missing=sorted(set(q['paths'])-set(found))
        return (False if False in found.values() else None if missing else True),dict(results=found,unknown=missing,
                                                         branches={k:len(v)for k,v in parts.items()})
    if kind=='boundary':
        src=model['inputs'][q['input']]
        return (True if src.get('state')=='verified' and src.get('source') else None),dict(
            state=src.get('state'),source=src.get('source'))
    if kind=='origin':
        src=model['resources'][q['resource']]
        return (True if src.get('verified') and src.get('source') else None),dict(
            article=src.get('article'),source=src.get('source'),verified=src.get('verified',False))
    raise ValueError('Неисполняемое условие')


def affected_outputs(q,obs,model):
    """Associate an actual counterexample with an observed output, not a whole citation."""
    kind=q['kind']
    signals=set()
    if kind in ('observation','event_order','priority'):
        rule=F.parse(q.get('expr')or q['must'])
        samples=([x['reading']for x in obs.get('orders',[])if x.get('passed') is False]
                 if kind=='event_order'else [obs.get('first')or obs])
        for row in samples:
            state=row.get('state',{})
            if not F.names(rule)<=set(state) or F.ref(rule,state):continue
            for signal in F.names(rule):
                if F.ref(rule,{**state,signal:not state[signal]}):signals.add(signal)
    elif kind=='common_source':
        for branch in obs.get('experiments',()):
            if branch.get('lost'):signals.update(set(branch.get('changed',())) & F.names(F.parse(q['must'])))
    elif kind=='trace_equivalence':signals.update(obs.get('signals',()))
    elif kind=='charge_exchange':signals.update(obs.get('violations',()))
    elif kind=='ownership':signals.update(obs.get('failed_outputs',()))
    elif kind=='contrast':signals.update(obs.get('unexpected',()))
    elif kind in ('pulse','pulse_order','timer_input','history_pair','loss','future_conflict','function_trace','memory_cycle') and 'output'in q:
        signals.add(q['output'])
    return sorted(signals & model['logic'].keys())


def evaluate_all(it,model,data):
    records=rows(it)
    amend=effective(it)
    cache={}
    experiments={}
    out=[]
    for q in sorted(it.get('contracts',[]),key=lambda c:c['kind']=='function_trace'):
        # Several clauses can require the same observation. Run it once and
        # leave separate, individually revocable references to the result.
        experiment=digest({k:v for k,v in q.items()if k not in ('id','ref','quote','title','basis','use')})
        if model.get('operating_scope'):
            experiment=digest([experiment,'nominal',model['operating_scope']['selection']])
        reused=False
        target=amend.get(q['ref'],{})
        stale=q.get('basis')!=next(iter(target.get('amendments',[])[-1:]),None) or not target.get('active',True)
        if q['kind']=='function_trace':
            from .panel_casefile import stamp
            from .panel_trace import retired
            origin=q['origin']
            stale=stale or origin not in records or retired(records[origin],amend.get(origin,{})) or q.get('origin_stamp')!=stamp(origin,records,amend)
        if stale:
            status,obs=None,dict(message='Основание пересмотрено')
        else:
            validate(q,records,amend,model)
            if experiment in cache:
                status,obs=cache[experiment]
                reused=True
            elif q['kind']=='grid_assignment':
                status,obs=grid_review.resolve_assignment(q,it,data)
            elif q['kind']=='charge_exchange':
                status,obs=grid_review.exchange(q,model,data)
            elif q['kind']=='contrast':
                from .panel_differential import observe
                status,obs=observe(q,model,data,experiments)
            elif q['kind']in ('event_order','pulse_order'):
                from .panel_order import observe
                status,obs=observe(q,model,data,experiments)
            elif q['kind']=='function_trace':
                from .panel_casefile import observe
                status,obs=observe(q,it,model,data,out,amend)
            elif q['kind']=='future_conflict':
                from .panel_fork import observe
                status,obs=observe(q,model,data)
            elif q['kind']=='audit':
                from .panel_checks import check
                status,obs=check(q,it,model,data)
                obs=dict(method=q['method'],**obs)
            else:
                status,obs=measure(q,model,data)
            cache[experiment]=(status,obs)
        outputs=affected_outputs(q,obs,model) if status is False else []
        out.append(dict(id=q['id'],kind=q['kind'],title=q['title'],ref=q['ref'],quote=q['quote'],outputs=outputs,
                        experiment=experiment if not stale else None,reused=reused,
                        basis=q.get('basis'),retired=stale,passed=status,result=obs,use=q.get('use','diagnostic'),
                        accepted=False,source_digest=digest(records[q['ref']])))
    return out
