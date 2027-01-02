"""Coordinate release and motor requests without editing generated wiring.

A proposal strengthens only the permissive of the selected controlled duty.
The MILP screens catalogue times. The reconstructed arms, the powered trace
and the actual receiver still require separate checks.
"""
from copy import deepcopy
from collections import defaultdict
import math
import z3
from .common import ensure, digest
from . import formula as F, formal


def validate(duties):
    ensure(type(duties) is list and 1 <= len(duties) <= 32 and
           all(type(k) is str and k and len(k) <= 120 for k in duties)
           and len(set(duties)) == len(duties), 'Задайте разные приводы по их обозначениям в модели')


def links(m, duties):
    validate(duties)
    intent = m['logic']
    for duty in duties:
        resource = m['duties'].get(duty, {}).get('drive_resource')
        ensure(resource and m['resources'].get(resource, {}).get('category') == 'motor_drive',
               'Не назначен привод аппарата ' + duty)
        def single(role, strategy):
            ids = [n for n, q in intent.items() if q.get('target') == duty and
                   q.get('strategy') == strategy and q['role'] == role
                   and q.get('behavior', 'comb') == 'comb' and q.get('supply')]
            ensure(len(ids) == 1, 'Нужна однозначная функция ' + strategy + ' у ' + duty)
            return ids[0]
        trip = single('trip', 'open')
        hold = single('permit', 'undervoltage_hold')
        ensure(set(intent[trip]['refs']) & set(intent[hold]['refs']), 'Разные основания разрешения и отключения ' + duty)
        yield dict(duty=duty, trip=trip, permit=hold)


def proposal(old, duties, receipt=None, *, reserve=False):
    from .panel_project import revise_logic
    from .panel_rules import join
    m = join(old)
    item = deepcopy(old)
    options = item['settings']['synthesis']
    ensure(options.get('joint') and 'motor_contacts' in options.get('technology', ()),
           'Порядок коммутации требует совместного подбора и отдельных контактов привода')
    changes = {}
    for p in links(m, duties):
        y, x = p['permit'], p['trip']
        q = m['logic'][y]
        before = q['expr']
        after = '(' + before + ') & ~' + x
        names = sorted(F.names(F.parse(before)) | {x})
        bits = {n: z3.Bool(n) for n in names}
        prev, nxt = (formal.expr(F.parse(k), bits) for k in (before, after))
        solver = z3.Solver()
        solver.set(timeout=1000)
        # Under an active opening order, no return. Once removed, exactly
        # the previous permission. Do not simplify away independent stops.
        ensure(solver.check(z3.Or(z3.And(bits[x], nxt), z3.And(z3.Not(bits[x]), prev != nxt))) == z3.unsat
               and solver.check(nxt) == z3.sat, 'Изменился посторонний допуск или включение недостижимо ' + y)
        changes[y] = dict(expr=after, refs=q['refs'])
        if receipt is not None:
            receipt.append(dict(p, before=before, after=after, basis=digest([q, m['logic'][x]]),
                                refs=q['refs'], static='inhibit_and_restore', physical_approval=False))
    options['open_priority'] = sorted(duties)
    if reserve:
        from .panel_technology import validate as check_passes
        options['technology']=[*options['technology'],'open_reserve']
        check_passes(options['technology'])
    revise_logic(old, item, changes)
    return item


def arms(pack, orders):
    motors = {i['duty']: i for i in pack.get('motor_interfaces', ())}
    bodies = {b['id']: b for b in pack['bodies']}
    coils = {b['id']: b for b in pack['coils']}
    for p in orders:
        motor = motors.get(p['duty'], {})
        no = motor.get('contacts', {}).get('open', {})
        ensure(motor.get('commands', {}).get('open') == p['trip'] and no.get('kind') == 'no',
               'Не найден контакт отключения ' + p['trip'])
        contacts = [w for w in pack['wire_contacts'] if w['drive'] == p['trip'] and w['output'] == p['permit']
                    and w['kind'] == 'nc' and w.get('mechanical') == 'nc']
        ensure(contacts, 'Отсутствует размыкающая группа допуска ' + p['permit'])
        for contact in contacts:
            first, second = contact['owner'], no['owner']
            ensure(first != second and first in coils and second in coils, 'Требуются раздельные группы и изоляция цепей')
            ca, cb = coils[first], coils[second]
            ensure(all(ca.get(k) == cb.get(k) for k in ('start', 'back', 'driver', 'supply')) and
                   ca['driver'] == p['trip'] and not ca.get('invert') and not cb.get('invert'),
                   'Нужно общее событие включения двух групп ' + p['trip'])
            a, b = bodies[first], bodies[second]
            ensure(a.get('allocation_key') and b.get('allocation_key') and a['allocation_key'] != b['allocation_key'],
                   'Для раздельных напряжений нужны независимые блоки ' + p['duty'])
            yield p, a, b, contact, no


def margins(guard, motor):
    times = [row.get(k) for row in (guard, motor) for k in ('make','release')]
    if not all(type(x) in (int, float) and math.isfinite(x) and x > 0 for x in times):
        return None
    return motor['make'] - guard['make'], guard['release'] - motor['release']


def pair_margins(pack, orders, columns, stock):
    index = defaultdict(list)
    for i, col in enumerate(columns):
        index[col['bank']].append(i)
    options = {}
    for _, a, b, _, _ in arms(pack, orders):
        left, right = index[a['allocation_key']], index[b['allocation_key']]
        ensure(left and right, 'Не найден состав групп для сравнения времён')
        for i in left:
            for j in right:
                pair = margins(stock[columns[i]['code']], stock[columns[j]['code']])
                options[i,j]=min(pair) if pair else None
    return options


def conflicts(pack, orders, columns, stock):
    return sorted(pair for pair,value in pair_margins(pack,orders,columns,stock).items()
                  if value is None or value<=0)


def order_reserve(values,active,caps,row):
    """Maximise the *smallest* lead/return at the same primary objective.

    The ordinal gives an integral MILP without rounding decimal delays into
    milliseconds. A constraint binds only if both control arms are used.
    Every possible pair of a mixed bank is covered, not just one device.
    """
    from math import inf
    levels=sorted({v for v in values.values() if v is not None and v>0})
    if not levels:return
    rank={v:i+1 for i,v in enumerate(levels)}
    slot=len(caps)
    top=len(levels)
    caps.append(top)
    for (i,j),v in sorted(values.items()):
        if v not in rank:continue
        delta=top-rank[v]
        if delta:
            row([(slot,1),(active((i,)),delta),(active((j,)),delta)],-inf,top+delta)
    return slot,levels


def evaluate(pack, orders):
    rows = []
    for p, a, b, arm, no in arms(pack, orders):
        delta = margins(a, b)
        ensure(delta and min(delta) > 0, 'Нет положительного запаса в порядке коммутации ' + p['duty'])
        rows.append(dict(p, inhibit=arm['id'], open=no['arm'], inhibit_body=a['id'], open_body=b['id'],
                         inhibit_article=a['article'], open_article=b['article'], lead_ms=delta[0],
                         return_ms=delta[1], basis='catalogue_nominal', tolerance_proven=False,
                         receiver_proven=False, accepted=False))
    ensure(len(rows) >= len(orders), 'Проверены не все команды отключения')
    return rows
