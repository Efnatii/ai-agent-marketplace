"""Portable panel projects, immutable origins and explicitly reviewed changes.

This module accepts requirements, functional modules and policy only. The only
effective approvals come from the separate local owner command, never from MCP.
"""
from __future__ import annotations

from copy import deepcopy
from collections import defaultdict, deque

from . import storage as st
from .common import digest, ensure, fields, integer, string, now
from . import formula as F


def base(name, parent, note, impact, *, allow_missing=False):
    from .panel import read, state
    _, tag, old, drift, expected = state(name, parent)
    ensure(tag == read(name)[1] and expected == impact,
           'Перечитайте актуальное влияние. Файл, редакция или зависимости изменились.')
    ensure(not drift or allow_missing, 'Изменились внешние источники. Проверьте закреплённые версии.')
    string(note, 1400)
    return old, tag, drift


def write(name, parent, item, note, *, save_study=False, **report):
    if not save_study:item.pop('study',None)
    with st.opened(name, True) as db:
        head = st.append(db, parent, item, note)
    with st.opened(name) as db:
        check = st.revision(db, head['revision'])
    ensure(head['fingerprint'] == check['fingerprint'] and check['intent'] == item,
           'Расхождение при открытии новой редакции')
    return dict(name=name, **head, kind=item['kind'], **report)


def registry(item):
    return item if item['kind'] == 'registry' else item['registry']


def rows(item):
    r = registry(item)
    return {x['id']: x for x in r['records'] + r['criteria']}


def effective(item):
    """Keep the P0 ID stable. An accepted amendment overlays only its named item."""
    data = {}
    original=rows(item)
    for d in item.get('decisions', []):
        start=original[d['target']]
        slot = data.setdefault(d['target'], dict(active=start.get('mode','').strip().casefold() not in
            ('withdrawn','retired','cancelled','снято','отменено'),amendments=[], proposals=[]))
        if d['state'] == 'pending':
            slot['proposals'].append(d['id'])
        if d['state'] != 'accepted':
            continue
        slot['amendments'].append(d['id'])
        if d['action'] == 'replace':
            slot.update(active=True, text=d['text'], basis=d['id'])
        if d['action'] in ('clarify','restrict'):
            # Scope and citation stay explicit. A clarification cannot erase P0.
            slot.setdefault('notes',[]).append({k:d[k]for k in ('id','action','scope','text')})
            slot['basis']=d['id']
        if d['action'] == 'cancel':
            slot.update(active=False, basis=d['id'])
    return data


def compose(name, parent, note, impact, modules, settings=None, draft=False):
    """Append formal modules to the same P0. Drafts may have forward references."""
    from .panel import PROFILE
    from .panel_rules import policy, validate, join
    old, tag, _ = base(name, parent, note, impact)
    ensure(old['kind'] == 'registry' or old.get('embedded'),
           'Для связанного проекта сначала закрепите встроенный состав через panel_pack.')
    if old['kind'] == 'registry':
        original = {k: v for k, v in old.items() if k not in ('decisions', 'reviews', 'review_log','contracts')}
        item = dict(profile=PROFILE, kind='assembly', register=None, parents=[],
                    embedded=True, frozen=dict(registry=tag, modules=[]),
                    registry=original, modules=[], settings=policy({}))
        for key in ('decisions', 'reviews', 'review_log','contracts'):
            if key in old:
                item[key] = old[key]
    else:
        item = deepcopy(old)
    names = {m['id'] for m in item['modules']}
    for m in modules:
        validate(m, item['registry'])
        ensure(m['id'] not in names, 'Модуль уже добавлен. Формулу меняют через panel_propose.')
        names.add(m['id'])
        item['modules'].append(m)
    ensure(0 < len(names) <= 512, 'Ожидается от 1 до 512 модулей')
    item['kind'] = 'draft' if draft else 'assembly'
    if settings is not None:
        from .panel_search import configure
        configure(item,settings)
    ensure(item!=old,'Состав и настройки уже сохранены')
    # Even draft modules cannot contain duplicate definitions or a local cycle.
    joined = join(item, draft=draft)
    if old['kind'] == 'assembly':
        record_impact(old, item, parent, note)
    return write(name, parent, item, note, modules=sorted(names),
                 pending=joined['unresolved'], single_file=True)


def pack(name, parent, note, impact, fingerprint):
    """Detach a complete, explicitly named existing snapshot. Never fetch substitutes."""
    from .panel_rules import join
    old, tag, drift = base(name, parent, note, impact, allow_missing=True)
    ensure(old['kind'] == 'assembly' and not old.get('embedded'),
           'Требуется исходная сборка со связанными родителями')
    ensure(tag['fingerprint'] == fingerprint, 'Укажите точную редакцию для автономной работы.')
    ensure(not any(x['status'] != 'unavailable' for x in drift),
           'У источников есть другие редакции. Сначала согласуйте ссылки на родителей.')
    ensure(len(old['parents']) == len(old['modules']) and old.get('register'),
           'В собранной редакции нет полного снимка')
    item = deepcopy(old)
    item.update(embedded=True, parents=[], register=None,
                frozen=dict(source=tag, registry=old['register'], modules=old['parents'],
                            missing=[d['project'] for d in drift]))
    join(item)
    return write(name, parent, item, note, modules=len(item['modules']),
                 single_file=True, detached=len(old['parents'])+1,
                 verified_against_files=len(old['parents'])+1-len(drift),
                 unavailable=[d['project'] for d in drift])


def decide(name, parent, note, impact, changes):
    old, _, _ = base(name, parent, note, impact)
    ensure(old['kind'] == 'registry' or old.get('embedded'), 'Решения ведутся в реестре единого проекта')
    item = deepcopy(old)
    records = rows(old)
    book = item.setdefault('decisions', [])
    used = set(records) | {a['id'] for a in book}
    for d in changes:
        fields(d, ('id', 'target', 'level', 'action', 'text', 'reason', 'source',
                   'edition', 'locator', 'scope'))
        for k, v in d.items():
            if k != 'level':
                string(v, 12000 if k == 'text' else 180 if k in ('target','id') else 1200)
        ensure(d['id'] not in used, 'ID уже существует')
        ensure(d['target'] in records, 'Укажите конкретный элемент P0')
        integer(d['level'], 1, 2)
        ensure(d['action'] in ('replace', 'cancel', 'clarify', 'restrict'), 'Недопустимый вид решения')
        if d['level'] == 2:
            ensure(d['action'] in ('clarify', 'restrict'), 'P2 не вправе отменять или заменять P0')
        ensure(d['scope'] == 'whole' or d['action'] in ('clarify', 'restrict'),
               'Заменять или отменять можно только целый атомарный пункт. Для части укажите уточнение.')
        book.append(dict(d, state='pending', original=digest(records[d['target']]),
                         proposed_on=parent, basis=digest(effective(old).get(d['target'], {}).get('amendments', []))))
        used.add(d['id'])
    return write(name, parent, item, note, pending=[d['id'] for d in changes])


def formal_index(it):
    index = {}
    linked = defaultdict(set)
    sources = defaultdict(set)
    for m in it.get('modules', []):
        for kind in ('inputs', 'logic', 'properties', 'duties', 'modes', 'measures', 'resources',
                     'external', 'obligations', 'scenarios'):
            items = m.get(kind, {})
            for key, q in items.items() if isinstance(items, dict) else ((u['id'],u) for u in items):
                target = kind + '.' + key
                index[target] = digest(q)
                for r in q['refs']:
                    sources[r].add(target)
                signals = set()
                for k in ('expr', 'intent', 'reset', 'required', 'given', 'must', 'expression', 'unless'):
                    if k in q and kind in ('logic', 'properties', 'external'):
                        signals.update(F.names(F.parse(q[k])))
                if kind == 'logic' and 'supply' in q:
                    signals.add(q['supply'])
                if kind=='logic' and q.get('pulse_ref'):
                    linked['measures.'+q['pulse_ref']].add(target)
                if kind=='inputs' and q.get('contact_resource'):
                    linked['resources.'+q['contact_resource']].add(target)
                if kind=='inputs':
                    if q.get('feedback_supply'):signals.add(q['feedback_supply'])
                    for origin in ('sensing','source'):
                        if q.get(origin):linked['duties.'+q[origin]].add(target)
                if kind=='external':
                    signals.update(q.get('receives',[]))
                    for incoming in q.get('receives',[]):
                        linked[target].add('inputs.'+incoming)
                if kind=='duties':
                    for key in ('breaker_resource','residual_resource','release_resource','regulator_resource','pair_resource','source_option'):
                        if q.get(key):linked['resources.'+q[key]].add(target)
                    if q.get('pair_resource') or q.get('source_option'):
                        linked[target].update(('measures.BUFFER','measures.STORE_DESIGN'))
                    if q.get('drive_resource'):linked['resources.'+q['drive_resource']].add(target)
                    if q.get('service'):linked['duties.'+q['service']].add(target)
                if kind=='resources' and q['category']=='switch_response':
                    linked[target].add('duties.'+q['require']['duty'])
                if kind=='measures'and q['category']in ('time_band','grading_case','ct_loop','pair_limit','fault_level'):
                    for role in ('SERVICE','UP','DOWN','DEVICE'):
                        if role in q['values']:
                            duty='duties.'+q['values'][role]
                            linked[duty].add(target)
                            if role=='DEVICE':linked[target].add(duty)
                if kind=='logic' and q.get('target'):
                    for family in ('duties','external'):
                        linked[target].add(family+'.'+q['target'])
                if kind == 'scenarios':
                    for field in q.get('field',[]):
                        for f in ('live','jammed','welded','trip','start_open','open_manual','close_manual'):
                            for duty in field.get(f,[]):linked['duties.'+duty].add(target)
                        for f in ('stuck_on','stuck_off'):
                            signals.update(field.get(f,[]))
                        for mod in it['modules']:
                            for dep in mod.get('duties',[]):linked['duties.'+dep['id']].add(target)
                            signals.update(mod.get('logic',{}))
                    for c in q['expect']:
                        signals.update(F.names(F.parse(c['expr'])))
                    for s in q['steps']:
                        signals.update(s['set'])
                for n in signals:
                    linked['inputs.' + n].add(target)
                    linked['logic.' + n].add(target)
    # A change of equipment also affects the functions that rely on it.
    # Distinguish it from an edit to a source signal or a Boolean formula.
    for section,group in [('controls','inputs'),('timers','logic')]:
        for key,spec in it.get('settings',{}).get(section,{}).items():
            node='settings.'+section+'.'+key
            index[node]=digest(spec)
            linked[node].add(group+'.'+key)
            if section=='controls':
                for r in spec['refs']:sources[r].add(node)
                for source in spec.get('bank',[]):linked['resources.'+source].add(node)
    for contract in it.get('contracts',[]):
        node='contracts.'+contract['id']
        index[node]=digest(contract)
        sources[contract['ref']].add(node)
        if contract['kind']=='function_trace':
            sources[contract['origin']].add(node)
            if 'receiver' in contract:linked['logic.'+contract['receiver']].add(node)
        for key,kind in [('case','scenarios'),('property','properties'),('input','inputs'),('second','inputs'),
                         ('drive','inputs'),('drive','logic'),('upstream','duties'),
                         ('output','logic'),('interface','external'),('service','duties'),('resource','resources')]:
            if key in contract:linked[kind+'.'+contract[key]].add(node)
        for case in contract.get('cases',[]):linked['scenarios.'+case].add(node)
        routing={'local_residual':('entry','tie','feeder'),'feed_origin':('entry','tie','ups_in'),
            'sections':('entry','tie'),'inlet_breaker':('entry','tie'),'galvanic':('entry','tie'),
            'open_feeder':('entry','tie'),'protection_pair':('entry','tie'),'pe_route':('entry',)}
        if contract['kind'] in routing:
            classes=routing[contract['kind']]
            if contract['kind']=='open_feeder' and any(q.get('zone')=='U' and q['id']==contract['service']
                 for mod in it.get('modules',[])for q in mod.get('duties',[])):
                classes+=('ups_in','ups_out')
            for m in it.get('modules',[]):
                for q in m.get('duties',[]):
                    if q['class'] in classes:linked['duties.'+q['id']].add(node)
        if contract['kind']=='ac_reserve':
            for profile in contract['profiles']:linked['modes.'+profile].add(node)
        if contract['kind'] in ('protection_pair','transformer_burden'):
            for m in it.get('modules',[]):
                for q in m.get('measures',[]):
                    x=q.get('values',{})
                    if q['category'] in ('grading_case','time_band','ct_loop','pair_limit','fault_level') and any(
                        x.get(key) in {contract['service'],contract.get('upstream','')} for key in ('SERVICE','UP','DOWN','DEVICE')):
                        linked['measures.'+q['id']].add(node)
        for text in ('expr','given','must','unless'):
            if text not in contract:continue
            for signal in F.names(F.parse(contract[text])):
                for family in ('inputs','logic'):linked[family+'.'+signal].add(node)
    return index, linked, sources


def affected(before, after, targets=()):
    old, first, left = formal_index(before)
    new, second, right = formal_index(after)
    modified = {k for k in set(old) | set(new) if old.get(k) != new.get(k)}
    seed = set(modified)
    regs=set(before.get('regions',{}))|set(after.get('regions',{}))
    zone=sorted(n for n in regs if before.get('regions',{}).get(n)!=after.get('regions',{}).get(n))
    seed.update('logic.'+n for n in zone)
    for r in targets:
        seed |= left[r] | right[r]
    queue = deque(sorted(seed))
    found = set(queue)
    while queue:
        x = queue.popleft()
        for y in first[x] | second[x]:
            if y not in found:
                found.add(y)
                queue.append(y)
    # A power service/resource can change the total demand of other branches.
    global_power = any(x.startswith(('duties.', 'resources.', 'modes.', 'measures.')) for x in found)
    from .panel_rules import policy
    old_policy,new_policy=(policy(x.get('settings',{})) for x in (before,after))
    settings = [k for k in sorted(set(old_policy)|set(new_policy)) if old_policy.get(k)!=new_policy.get(k)]
    refs = {r for r in set(left) | set(right) if found & (left[r] | right[r])}
    return dict(changed=sorted(modified), dependent=sorted((found-modified)&(set(old)|set(new)|{k for k in found if k.startswith('contracts.')})),
                requirements=sorted(refs | set(targets)), policy=settings, region=zone,
                recheck_power=global_power or bool(found) or bool(settings))


def record_impact(old, item, parent, note, targets=()):
    diff = affected(old, item, targets)
    # Changes are never silently "confirmed" by identical names or by fresh tests.
    # A review records an engineer's decision. A new compilation is still mandatory.
    still = [x for x in old.get('reviews', []) if x.get('state') == 'pending']
    if (diff['dependent'] or targets or diff['policy']) and old['kind'] != 'registry':
        key = digest([parent, note, diff])[:20]
        still.append(dict(id=key, state='pending', parent=parent, reason=note, **diff))
    if still:
        item['reviews'] = still
    return diff


def revise_logic(old, item, logic, sensors=None):
    from .panel_rules import join
    current = {k: v for m in item['modules'] for k, v in m.get('logic', {}).items()}
    known=set(current)|{x for m in item['modules'] for x in m.get('inputs',{})}
    owners={k:m for m in item['modules'] for k in m.get('logic',{})}
    for key, mod in logic.items():
        fields(mod, ('expr','refs'), ('reset','delay_ms','release_ms','stages'))
        ensure(key in current, 'Функция не найдена '+key)
        target = current[key]
        ensure(isinstance(mod['refs'], list) and set(mod['refs']) == set(target['refs']),
               'Менять привязку P0 в правке формулы нельзя')
        # A new internal predicate can change the principle, e.g. wait for
        # stable permission before a request. Only formal inputs are editable.
        # It cannot impose a test, introduce an actuator or change a supply.
        stages=mod.get('stages',{})
        ensure(type(stages)is dict and len(stages)<=16,'Нужны именованные промежуточные условия, до 16 за правку')
        if stages:
            from .panel_stages import insert
            insert(owners[key],target,known,mod,stages)
        # Intent, required, timing bounds and independent checks are never writable here.
        target.update({k:v for k,v in mod.items() if k!='stages'})
    if sensors:
        for key,cfg in sensors.items():
            fields(cfg,('refs',),('threshold','direction','inclusive','on_invalid','hysteresis','tolerance','lower','upper'))
            matches=[b['inputs'][key]for b in item['modules']if key in b.get('inputs',{})]
            ensure(matches and all(a['kind']=='analog' and a.get('unit') for a in matches),'Нужен измерительный вход с единицей '+key)
            for target in matches:
                ensure(isinstance(cfg['refs'],list)and set(cfg['refs'])==set(target['refs']),'Изменение источника входа запрещено')
                ensure(target.get('state')!='verified','Подтверждённую характеристику меняют через пересмотр основания')
                target.update(cfg)
                ensure('direction'in target,'Не определено направление порога '+key)
    return join(item, draft=old['kind']=='draft')


def owner_review(name, parent, impact, record, action, note, owner, evidence):
    """Local operator entry point. Not a tool in the agent interface."""
    for x in (owner, evidence, record):
        string(x, 1000)
    old, _, _ = base(name, parent, note, impact)
    item = deepcopy(old)
    decisions = {d['id']:d for d in item.get('decisions', [])}
    queue = {d['id']:d for d in item.get('reviews', [])}
    ensure(not set(decisions).intersection(queue), 'Неоднозначный объект проверки')
    entry = dict(reviewer=owner, evidence=evidence, note=note, time=now())
    if record in decisions:
        q = decisions[record]
        ensure(q['state']=='pending' and action in ('accept','reject'), 'Решение уже вынесено или неверная операция')
        if action == 'accept':
            ensure(q['original'] == digest(rows(item)[q['target']]), 'Изменено основание P0')
            chain = effective(item).get(q['target'], {}).get('amendments', [])
            ensure(q['basis'] == digest(chain), 'После предложения изменено основание. Требуется новое предложение.')
        q.update(state='accepted' if action=='accept' else 'rejected', review=entry)
        if action == 'accept':
            record_impact(old, item, parent, note, (q['target'],))
    else:
        ensure(record in queue and action=='confirm', 'Нет такого запроса подтверждения')
        item['reviews'] = [d for d in queue.values() if d['id'] != record]
        item.setdefault('review_log', []).append(dict(queue[record], state='confirmed', review=entry))
    return write(name, parent, item, note, reviewed=record, action=action)
