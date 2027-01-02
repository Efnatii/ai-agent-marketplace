"""One guard for every way of appending to a functional project.

A digest identifies the inputs; it is not an engineer's signature.  The trust
boundary here is the tool API.  A user with OS write access controls the files.
"""
from __future__ import annotations

from .common import digest, ensure

PROFILE = 'mixed-panel/1'
OWNER = object()  # In-process only. Never a JSON parameter of a tool.
PROTECTED_LOGS = ('review_log', 'card_log', 'witness_log', 'measurements', 'baseline_log', 'catalog_studies', 'observer_log', 'applicability_log', 'reservation_log', 'clock_log', 'dial_log', 'regime_log')
FIXED = ('source', 'criteria', 'records')
SEARCH = ('budget', 'objectives', 'passes', 'seed', 'workers', 'focus',
          'balance_budget', 'fault_budget', 'interventions', 'synthesis')
LIMITS = ('catalog', 'relay_series', 'roles', 'timers', 'controls', 'separate',
          'margin', 'limits', 'rail_ma')
OBSERVERS = ('properties', 'obligations', 'scenarios')


def pin_policy(before, after):
    """The same bounds apply to a proposal, a trial, adoption and composition."""
    from .panel_outcome import LIMITS as directions
    from .panel_operators import preserve

    def restrict(x, y, what):
        ensure(not x or (y and set(y) <= set(x)), 'Расширение допуска требует решения владельца · '+what)

    ensure('permit_pairs' not in after.get('synthesis',{}),
           'Вариант с отдельными разрешениями доступен только в panel_explore')
    ensure('probe_series' not in after.get('synthesis',{}),
           'Сопоставление серии не меняет рабочий каталог')
    ensure('open_priority' not in after.get('synthesis',{}),
           'Сравнить порядок коммутации можно через panel_explore')
    for signal,role in before.get('synthesis',{}).get('signal_devices',{}).items():
        ensure(after.get('synthesis',{}).get('signal_devices',{}).get(signal)==role,
               'Сохраните нагрузку сигнализации · '+signal)
    for key in ('catalog', 'relay_series'):
        restrict(before.get(key), after.get(key), key)
    for key in ('roles', 'timers'):
        for name, items in before.get(key, {}).items():
            restrict(items, after.get(key, {}).get(name), key+'.'+name)
    preserve(before.get('controls', {}), after.get('controls', {}))
    for group in before.get('separate', []):
        ensure(any(set(group) <= set(other) for other in after.get('separate', [])),
               'Нельзя отменять обязательное разделение · '+', '.join(group))
    ensure(after.get('margin', 0) >= before.get('margin', 0), 'Нельзя уменьшить обязательный запас')
    for key, value in before.get('limits', {}).items():
        proposed = after.get('limits', {}).get(key)
        op = directions[key][-1]
        ensure(proposed is not None and (proposed == value or
               (op == 'max' and proposed < value) or (op == 'min' and proposed > value)),
               'Нельзя ослаблять ограничение '+key)
    for name, value in before.get('rail_ma', {}).items():
        current = after.get('rail_ma', {}).get(name)
        ensure(current is not None and current <= value, 'Нельзя увеличивать доступный ток '+name)


def modules(it):
    if it.get('kind') == 'module':
        return [it['module']]
    return it.get('modules', [])


def source(it):
    reg = it if it.get('kind') == 'registry' else it.get('registry', {})
    return {k: reg[k] for k in FIXED if k in reg}


def by_id(seq):
    items = {}
    for value in seq:
        ensure(type(value) is dict and value.get('id') and value['id'] not in items,
               'Нужны уникальные идентификаторы источников')
        items[value['id']] = value
    return items


def same(old, new, what):
    ensure(old == new, 'Нельзя переписать закреплённое основание · '+what)


def preserve_tests(then, now):
    for category in OBSERVERS:
        items = by_id(now.get(category, []))
        for row in then.get(category, []):
            curr = items.get(row['id'])
            title = category+'.'+row['id']
            if category == 'scenarios' and curr:
                # A longer observation is allowed. History and stimuli cannot be replaced.
                ensure(curr.get('duration', 0) >= row.get('duration', 0),
                       'Нельзя сократить наблюдение · '+title)
                curr = {k:v for k,v in curr.items() if k != 'duration'}
                row = {k:v for k,v in row.items() if k != 'duration'}
            same(row, curr, title)
    for key, old in then.get('logic', {}).items():
        nxt = now.get('logic', {}).get(key)
        ensure(nxt is not None, 'Утрачена функция '+key)
        for field in ('intent', 'required', 'critical', 'within_ms', 'pulse_ref'):
            same(old.get(field), nxt.get(field), key+'.'+field)
        ensure(set(old.get('refs', [])) <= set(nxt.get('refs', [])), 'Утрачена ссылка '+key)
    for key, q in then.get('inputs', {}).items():
        if q.get('state') == 'verified':
            current = now.get('inputs', {}).get(key, {})
            for prop, val in q.items():
                if prop != 'refs':
                    same(val, current.get(prop), key+'.'+prop)


def guard(before, after, *, authority=None):
    if before.get('profile') != PROFILE:
        return
    same(PROFILE, after.get('profile'), 'profile')
    same(source(before), source(after), 'P0')
    if before.get('reservation_log') or after.get('reservation_log'):
        from .panel_reservation import preserve
        preserve(before,after,authority is OWNER)
    if before.get('clock_log') or after.get('clock_log'):
        from .panel_clock_acceptance import preserve as preserve_clocks
        preserve_clocks(before,after,authority is OWNER)
    if before.get('dial_log') or after.get('dial_log'):
        from .panel_release_dials import preserve as preserve_dials
        preserve_dials(before,after,authority is OWNER)
    if before.get('regime_log') or after.get('regime_log'):
        from .panel_regime import preserve as preserve_scope
        preserve_scope(before,after,authority is OWNER)
    prior = before.get('contracts', [])
    layout=before.get('space_studies',[])
    studies=after.get('space_studies',[])
    same(layout,studies[:len(layout)],'space_studies')
    if len(studies)>len(layout):
        from .panel_space import valid
        same({**before,'space_studies':studies},after,'space_studies.scope')
        row=studies[-1]
        ensure(len(studies)==len(layout)+1 and row.get('approval') is False,'Допустим один опыт размещения')
        same(digest(before),row['basis'],'space_studies.parent')
        same(digest(row['study']),row['digest'],'space_studies.digest')
        valid(row['study'],prior)
    same(prior, after.get('contracts', [])[:len(prior)], 'contracts')
    for name, rec in before.get('test_objectives', {}).items():
        same(rec, after.get('test_objectives', {}).get(name), 'test_objectives.'+name)
    for key in PROTECTED_LOGS:
        old = before.get(key, [])
        new = after.get(key, [])
        same(old, new[:len(old)] if authority is OWNER else new, key)
    assessed=after.get('applicability_log',[])[len(before.get('applicability_log',[])):]
    if assessed:
        ensure(authority is OWNER and len(assessed)==1 and assessed[0]['approval'] is False,
               'Допускается одна запись о применимости')
        same(digest(before),assessed[0]['parent_digest'],'applicability_log.parent')
        same({**before,'applicability_log':after['applicability_log']},after,'applicability_log.scope')
    obs=after.get('observer_log',[])[len(before.get('observer_log',[])):]
    if obs:
        ensure(authority is OWNER and len(obs)==1,'Замена критерия требует решения владельца')
        same(digest(before),obs[0]['parent_digest'],'observer_log.parent')
        same({**before,'observer_log':after['observer_log']},after,'observer_log.scope')
    if authority is not OWNER:
        prev = before.get('decisions', [])
        cur = after.get('decisions', [])
        same(prev, cur[:len(prev)], 'decisions')
        ensure(all(q.get('state') == 'pending' and 'review' not in q for q in cur[len(prev):]),
               'Подтверждать решения вправе только владелец')
        pending = [q for q in before.get('reviews', []) if q.get('state') == 'pending']
        current = [q for q in after.get('reviews', []) if q.get('state') == 'pending']
        ensure(len({q['id'] for q in current})==len(current) and pending==current[:len(pending)],
               'Открытый пересмотр нельзя удалить или подменить')
    if 'settings' in before:
        old=before['settings']
        extra=after.get('catalog_studies',[])[len(before.get('catalog_studies',[])):]
        if extra:
            # One explicit owner action, narrowly scoped to extra catalogue families.
            ensure(authority is OWNER and len(extra)==1, 'Нужен отдельный допуск владельца')
            receipt=extra[0]
            same(digest(before),receipt.get('parent_digest'),'catalog_studies.parent')
            allowed=sorted(set(old.get('relay_series',[]))|set(receipt['requested']))
            proposed={**old,'relay_series':allowed}
            same({**before,'catalog_studies':after['catalog_studies'],'settings':proposed},after,'catalog_studies.scope')
            old=proposed
        pin_policy(old, after['settings'])
    if before.get('kind') == 'registry':
        return
    oldmods, newmods = by_id(modules(before)), by_id(modules(after))
    for name, mod in oldmods.items():
        ensure(name in newmods, 'Нельзя удалить модуль '+name)
        preserve_tests(mod, newmods[name])
    # Receipts pin individual fields. A new interpretation must use a new card.
    if before.get('card_log'):
        from .panel_ratings import properties
        cards = by_id(q for mod in newmods.values() for q in mod.get('resources', []))
        for rec in before['card_log']:
            if rec['outcome'] != 'observed':
                continue
            card = cards.get(rec['card'], {})
            same(rec['article'], card.get('article'), rec['card'])
            same(rec['value'], {k:v for k,v,_,_ in properties(card)}.get(rec['field']),
                 rec['card']+'.'+rec['field'])


def layers(it):
    """Independent signatures let a reader see which plane actually changed."""
    model = modules(it)
    settings = it.get('settings', {})
    yield 'sources', source(it)
    yield 'applicability',it.get('screening',{})
    if it.get('regime_log'):yield 'operating_scope',it['regime_log']
    yield 'sensors',{m['id']:m.get('inputs') for m in model if m.get('inputs')}
    yield 'execution_roles',{n:{k:q[k] for k in ('target','strategy','supply','domain','load_ma','pickup_ma','pickup_ms','group','role') if k in q}
                             for m in model for n,q in m.get('logic',{}).items() if q.get('target') or q.get('critical')}
    yield 'decisions', [q for q in it.get('decisions', []) if q['state'] == 'accepted']
    yield 'requirements', dict(
        conditions=[q for q in it.get('contracts', []) if q.get('use') == 'condition'],
        event_observations=it.get('observer_log',[]),
        **({'clock_observations':it['clock_log']} if it.get('clock_log') else {}),
        criteria={m['id']:{k:m[k] for k in OBSERVERS if m.get(k)} for m in model
                  if any(m.get(k) for k in OBSERVERS)},
        outputs={key:{k:q.get(k) for k in ('required','intent','critical','within_ms','pulse_ref') if k in q}
                 for m in model for key,q in m.get('logic', {}).items()
                 if any(k in q for k in ('required','intent','critical','within_ms','pulse_ref'))})
    yield 'equipment', {m['id']:{k:m[k] for k in ('resources','duties','external','measures','modes') if k in m}
                        for m in model if any(k in m for k in ('resources','duties','external','measures','modes'))}
    yield 'formal', {m['id']:{k:m[k] for k in ('logic','inputs') if k in m} for m in model
                     if m.get('logic') or m.get('inputs')}
    yield 'constraints', {key:settings[key] for key in (*LIMITS,'costs','currency','price_basis','assumptions') if key in settings}
    yield 'search', [it.get('study'), it.get('regions'), it.get('space_studies',[]), {k:settings[k] for k in SEARCH if k in settings}]
    yield 'additional_checks', [q for q in it.get('contracts', []) if q.get('use') != 'condition']
    yield 'reviews', {key:it.get(key, []) for key in (*PROTECTED_LOGS,'reviews','decisions')
                      if key not in ('clock_log','dial_log','regime_log') or it.get(key)}


def signatures(it):
    return {key:digest(value) for key,value in layers(it)}


def describe(name, revision=None, base_revision=None):
    from .panel import read
    h, tag = read(name, revision)
    item = h['intent']
    same(PROFILE, item.get('profile'), 'profile')
    compare = h['parent'] if base_revision is None else base_revision
    ensure(compare is None or compare <= tag['revision'], 'Нужна более ранняя редакция')
    prev = read(name, compare)[0] if compare is not None else None
    stamps = signatures(item)
    prior = signatures(prev['intent']) if prev else {}
    return dict(**tag, compared_to=compare, signatures=stamps,
                changed=[k for k in stamps if stamps[k] != prior.get(k)],
                pending=[q['id'] for kind in ('decisions','reviews') for q in item.get(kind, [])
                         if q.get('state') == 'pending'],
                owner_only=['decision','field_witness','physical_observation','confirmation','catalog_admission','applicability','reservation_supply','clock_window','release_dials'],
                generated_only=['connections','terminals','simulation','results','qualification'],
                authority=summary(item), baseline_is_approval=False, release=False)


FIXED_PLANES=('sources','applicability','decisions','requirements','constraints','execution_roles')
LIBRARY_PLANES=('equipment','sensors')


def basis(item,stamps=None):
    marks=stamps or signatures(item)
    return {k:marks[k] for k in FIXED_PLANES+LIBRARY_PLANES}


def summary(item):
    """Report exactly which assumptions are still experimental.
    The local baseline command anchors the calculation inputs. It cannot
    confer qualification on a product or attest to an equipment property.
    """
    marks=signatures(item)
    base=basis(item,marks)
    log=item.get('baseline_log',[])
    selected=log[-1] if log else {}
    altered=[k for k in base if base[k]!=selected.get('planes',{}).get(k)]
    waiting={k:len([r for r in item.get(k,[]) if r.get('state')=='pending'])
             for k in ('reviews','decisions')}
    changes=sorted(set(altered)&set(LIBRARY_PLANES))
    catalog=[r for m in modules(item) for r in m.get('resources',[])]
    statements=[q for m in modules(item) for q in m.get('external',[])]
    experiments=item.get('catalog_studies',[])
    layouts=[x['digest'] for x in item.get('space_studies',[])]
    supply=item.get('reservation_log',[])
    paired=item.get('clock_log',[])
    active=bool(experiments or layouts or supply or paired or item.get('dial_log') or item.get('regime_log'))
    return dict(mode='baseline' if log and not altered and not any(waiting.values()) and not active else 'experiment',
                series_studies=experiments, spatial_trials=layouts, experiment_only=active,
                reservation_studies=supply,clock_studies=paired,dial_studies=item.get('dial_log',[]),
                **({'regime':item['regime_log'][-1]} if item.get('regime_log') else {}),
                event_observations=item.get('observer_log',[]),
                frozen_from=selected.get('revision'), source_fingerprint=selected.get('fingerprint'),
                basis_digest=digest(base), frozen_digest=selected.get('basis_digest'),
                changed=altered, pending=waiting, hypotheses=item.get('settings',{}).get('assumptions',[]),
                library_changed=changes, resources=len(catalog),
                unconfirmed_resources=sum(not r.get('verified') for r in catalog),
                interfaces=len(statements),
                contracts=dict(conditions=sum(t.get('use')=='condition' for t in item.get('contracts',[])),
                               diagnostics=sum(t.get('use')!='condition' for t in item.get('contracts',[]))),
                planes=dict(baseline={k:marks[k] for k in FIXED_PLANES},
                            library={k:marks[k] for k in LIBRARY_PLANES},
                            intent=marks['formal'], experiment={k:marks[k] for k in ('search','additional_checks')},
                            generated='engine_only'),
                sealed=bool(log), approval=False, manufacture=False,
                scope='Задание расчёта. Наблюдения аппаратуры и разрешение изготовления оформляются отдельно.')


def freeze(name,parent,impact,proof,owner,evidence,note,*,authority=None):
    """Interactive local owner command only. Keep earlier pinned inputs addressable."""
    from copy import deepcopy
    from .common import string,now
    from .panel_project import base,write
    ensure(authority is OWNER,'Закрепляет владелец проекта')
    for s in (owner,evidence,note):string(s,1000)
    old,tag,_=base(name,parent,note,impact)
    ensure(old['kind']=='assembly','Для закрепления нужна полная формальная постановка')
    ensure(not old.get('study'),'Сначала выберите исходный вариант исследования')
    ensure(not old.get('catalog_studies'),'Опытная ветвь не допускается как рабочая основа')
    status=summary(old)
    ensure(proof==status['basis_digest'],'Перечитайте состав задания')
    ensure(not any(status['pending'].values()),'Сначала рассмотрите отдельные изменения и решения')
    ensure(status['mode']!='baseline','Текущая основа уже зарегистрирована')
    item=deepcopy(old)
    entry=dict(revision=parent,fingerprint=tag['fingerprint'],basis_digest=proof,planes=basis(old),
               owner=owner,reviewed=now(),evidence=evidence,note=note)
    item.setdefault('baseline_log',[]).append(entry)
    return write(name,parent,item,note,authority=OWNER,frozen=entry,approval=False)


def admit(name,parent,impact,proof,owner,evidence,note,requested,*,authority=None):
    """Append a catalogue-only trial to a laboratory project. No release path."""
    from copy import deepcopy
    from .common import string,now
    from .panel_project import base,write
    from .panel_rules import policy
    ensure(authority is OWNER,'Состав экспериментального каталога расширяет владелец')
    for s in (owner,evidence,note):string(s,1000)
    old,tag,_=base(name,parent,note,impact)
    ensure(old['kind']=='assembly' and not old.get('study'),'Нужно отдельное собранное изделие без текущего поиска')
    ensure(proof==tag['fingerprint'],'Перечитайте отпечаток опытной редакции')
    ensure(type(requested)is list and requested and all(type(x)is str for x in requested),'Назовите серии')
    prior=set(old['settings'].get('relay_series',[]))
    add=sorted(set(requested)-prior)
    ensure(add,'Выбранные серии уже учтены')
    item=deepcopy(old)
    item['settings']['relay_series']=sorted(prior|set(add))
    policy(item['settings'])
    entry=dict(from_revision=parent,fingerprint=proof,parent_digest=digest(old),requested=add,owner=owner,
               evidence=evidence,note=note,time=now(),experiment_only=True,approval=False)
    item.setdefault('catalog_studies',[]).append(entry)
    return write(name,parent,item,note,authority=OWNER,catalog_study=entry,approval=False)
