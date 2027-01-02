"""Read-only bounds for the same compiled demand under other catalogues.

This is a counterfactual sizing estimate, never a build, catalogue admission,
choice of pins or replacement list. Do not edit the original constraints,
graph or policy. A promising family still needs trial authority and replay.
"""
from collections import Counter
from .common import ensure,digest
from .panel_rules import VOLTAGES
from .panel_portfolio import specification,optimize,rail_limit
from .panel_choices import reasons


def check_probe(probe):
    from .panel_contact_facts import DEFAULT_FAMILIES
    from .common import fields,string
    fields(probe,('family','source'))
    ensure(isinstance(probe['family'],str) and probe['family'] in DEFAULT_FAMILIES,
           'Укажите известное каталожное семейство')
    string(probe['source'],180)


def estimate_scope(item,probe):
    """Tie one non-transferable calculation to a recorded trial in this assembly."""
    check_probe(probe)
    active=set(item['settings'].get('relay_series',()))
    entries=[r for r in item.get('catalog_studies',()) if r.get('fingerprint')==probe['source']]
    ensure(len(entries)==1,'Нужна одна запись владельца о пробном подборе')
    entry=entries[0]
    ensure(entry.get('experiment_only') is True and entry.get('approval') is False
           and bool(item.get('regime_log')) and bool(entry.get('owner')) and bool(entry.get('evidence'))
           and bool(entry.get('requested')) and set(entry['requested'])<=active
           and probe['family'] not in active,'Проверьте основание опыта и действующий перечень серий')
    return dict(probe,approved=False,selectable=False)


def compare_only(item,probe):
    """A non-selectable calculation. No change to the admitted catalogue."""
    from copy import deepcopy
    from .panel_rules import join
    estimate_scope(item,probe)
    trial=deepcopy(item)
    rules=trial['settings'].get('synthesis',{})
    ensure(trial.get('regime_log') and rules.get('joint',{}).get('mount'),
           'Нужны опытная редакция с номинальным режимом и расчёт места')
    ensure(probe['family'] not in trial['settings']['relay_series'],'Серия уже доступна')
    ensure('probe_series' not in rules,'Один расчёт сравнивает одну серию')
    rules['probe_series']=dict(probe)
    join(trial)
    return trial


def evaluate(data,assignment,catalog,extra,policy,max_lag=None):
    rows=[]
    stock=dict(catalog)
    additions=set()
    articles={c['article'] for c in stock.values()}
    for c in extra:
        if c['article'] in articles:continue
        ensure(c['code'] not in stock,'Код уже занят в каталоге')
        stock[c['code']]=c
        additions.add(c['code'])
        articles.add(c['article'])
    offered=0
    refused=Counter()
    for g in data['switches']:
        considered=list(g['considered'])
        voltage=VOLTAGES[data['supply_map'][g['supply']]['domain']]
        demands=[data['logic'][name] for name in g['consumers'] if name in data['logic']]
        urgent=any(q.get('critical') or q.get('behavior','comb') not in ('comb','threshold') for q in demands)
        lag=policy.get('limits',{}).get('MAX_MAKE_MS')
        if lag is None and urgent and 'timing' in policy['passes']:lag=max_lag
        for key in sorted(additions):
            card=stock[key]
            denial=reasons(card,voltage,g['roles'],policy,lag)
            if not denial:offered+=1
            refused.update(denial)
            considered.append(dict(code=key,article=card['article'],denied=denial))
        rows.append(dict(g,considered=considered))
    pack=dict(data,switches=rows)
    task=rail_limit(assignment,pack)
    selected,result=optimize(task,stock,pack)
    feasible=result.get('optimal') is True
    ceiling=task['rail_budget']['control_mm']
    if not feasible and result.get('status') in ('infeasible','lower_bound'):
        selected,result=optimize(dict(assignment,goal='width'),stock,pack)
    size=result.get('pitch_mm')
    side=task['rail_budget']['breaker_mm']
    need=round(size-side,6) if size is not None else None
    choices=Counter(code for names in selected.values() for code in names if code in additions)
    return dict(added=sorted(additions),eligible=offered,exclusions=dict(refused),solution=result['status'],
        changed=result.get('changed'),included=dict(choices),within_bound=feasible,
        max_control_mm=ceiling,control_mm=need,allowance_mm=round(ceiling-need,6) if need is not None else None,
        coils=result.get('count'),power_va=result.get('power_va'),timing_exclusions=result.get('timing_exclusions'),
        load_conditions=result.get('contact_bounds'),side_mm=side,fingerprint=result.get('fingerprint'),
        objective=[x['goal'] for x in result['steps']],missing=result.get('missing',[]),
        rerun_required=True,placement=None,approved=False)


def screen(intent,data):
    from .panel_contact_facts import DEFAULT_FAMILIES,contact_catalog
    from .panel_hardware import inventory
    from .panel_rules import join
    from .panel import engine_hash
    policy=data['search_settings']['global_policy']
    options=policy.get('synthesis',{})
    result=data.get('joint_plan',{})
    ensure(result.get('validated') and result.get('mount') and options.get('joint',{}).get('mount')==result['mount'],
           'Для сравнения нужна совместная раскладка с измеренной длиной рядов')
    m=join(intent,draft=True)
    cap=specification(dict(intent,settings=policy),options,data)
    if 'timer_input_load' in options.get('technology',()):
        cap['timer_input_load']=True
    for key in ('timer_assignment','open_reserve'):
        if key in options.get('technology',()):cap[key]=True
    ensure(cap['plan'].get('rails_mm') and cap['plan'].get('rails_source'),'Не задан источник длин реек')
    cap['open_priority']=[dict(duty=v['duty'],permit=v['permit'],trip=v['trip']) for v in result.get('opening_order',())]
    ensure(set(options.get('open_priority',()))==set(v['duty'] for v in cap['open_priority']),
        'Проверьте назначение размыкающих контактов приводов')
    lag=m.get('measures',{}).get('SAFETY_PULSE',{}).get('values',{}).get('RELAY_LAG')
    catalog=inventory(policy,m)
    ensure(all(o['code'] in catalog and catalog[o['code']]['article']==o['article']
               for g in data['switches'] for o in g['considered']),'Состав основного каталога изменился')
    extra=sorted(set(DEFAULT_FAMILIES)-set(policy['relay_series']))
    plans=[dict(family='active',**evaluate(data,cap,catalog,[],policy,lag))]
    for family in extra:
        cards=list(contact_catalog([family]))
        if cards:plans.append(dict(family=family,**evaluate(data,cap,catalog,cards,policy,lag)))
    return dict(calculation_engine=engine_hash(),scope='estimate_same_banks_only',
        input_hash=digest([cap,data['switches'],catalog,lag,policy]),limits=cap['caps'],
        baseline=dict(count=result['actual_count'],control_mm=result['control_mm'],catalogue=policy['relay_series']),
        proposal=plans,series_unchanged=True,approval=False,replay=False,manufacturing_allowed=False)
