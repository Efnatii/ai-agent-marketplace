"""Bounded combinational mapping. No tool accepts contact or wire assignments.

Screen symbolic alternatives cheaply, then submit physical finalists to the
ordinary panel compiler. Only a separate replay can retain a mapping.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
import z3

from . import formula as F, formal
from .common import digest, ensure, fields, integer
from .panel_control import body, parse, query

DEFAULT = dict(budget=1024, finalists=4, replay=2, max_fanout=2, goal='width',predicates=0,layout_budget=512,joint=None,technology=None,reach_budget=0)
RANKS = ('width', 'count', 'power', 'groups')
ROLES = {'permit', 'interlock', 'monitor', 'state', 'alarm', 'contact'}


def validate(opt):
    fields(opt, (), tuple(DEFAULT)+('service_links','isolated_outputs','service_load','service_messages','service_readings','service_ratings','permit_pairs','open_priority','signal_devices','probe_series'))
    if 'probe_series' in opt:
        from .panel_family_screen import check_probe
        check_probe(opt['probe_series'])
    if 'signal_devices' in opt:
        from .panel_annunciation import validate as check_signals
        check_signals(opt['signal_devices'])
    if 'open_priority' in opt:
        from .panel_open_order import validate as check_order
        check_order(opt['open_priority'])
        ensure(opt.get('joint') and 'motor_contacts' in opt.get('technology',()),
               'Нужен совместный подбор контактов привода')
    if 'permit_pairs' in opt:
        ensure(opt['permit_pairs'] is True and opt.get('isolated_outputs') is True and opt.get('service_load'),
               'Для сопоставления требуется отделение выходов и штатная нагрузка')
    if 'service_ratings' in opt:
        from .panel_service_budgets import validate as check_ratings
        check_ratings(opt['service_ratings'])
    if 'service_readings' in opt:
        from .panel_service_readings import validate as validate_readings
        validate_readings(opt['service_readings'])
    if 'service_messages' in opt:
        from .panel_service_messages import validate as validate_messages
        validate_messages(opt['service_messages'])
    if 'service_load' in opt:
        from .panel_service_load import validate as validate_load
        validate_load(opt['service_load'])
    if 'isolated_outputs' in opt:
        ensure(type(opt['isolated_outputs']) is bool,'Нужен признак отделения сухих контактов')
    if 'service_links' in opt:
        from .panel_service_motion import validate_links
        validate_links(opt['service_links'])
    for k, bound in (('budget', 16384), ('finalists', 16), ('replay', 8), ('max_fanout', 8)):
        if k in opt:
            integer(opt[k], 1, bound)
    if 'technology' in opt:
        from .panel_technology import validate as check_passes
        check_passes(opt['technology'])
        if 'open_reserve' in opt['technology']:
            ensure(opt.get('open_priority'),'Выберите приводы для расчёта запаса возврата')
        if 'timer_assignment' in opt['technology']:
            ensure('timer_input_load' in opt['technology'] and opt.get('joint'),
                   'Для назначения входов требуется совместный подбор с учётом тока таймеров')
        if 'rail_budget' in opt['technology']:
            ensure((opt.get('joint') or {}).get('mount'),'Выберите измеренные ряды шкафа')
        ensure(not {'distribution','side_indication','dual_reset','timer_poles','motor_contacts','changeover_reset','common_monitor','guard_trunk','series_release'}.intersection(opt['technology']) or bool(opt.get('joint')),
               'Назначение общих групп требует совместного подбора и проверки нагрузки')
    if 'joint' in opt:
        from .panel_portfolio import validate as check_joint
        check_joint(opt['joint'])
    if 'predicates' in opt:integer(opt['predicates'],0,12)
    if 'reach_budget' in opt:integer(opt['reach_budget'],0,384)
    if 'layout_budget' in opt:integer(opt['layout_budget'],1,4096)
    ensure(opt.get('goal', 'width') in RANKS, 'Цель синтеза · width, count, power или groups')


def plain(name, rule):
    return body(name, {k:v for k,v in rule.items() if k != 'supply'})


def expander(logic, hidden, *, include_supply=False):
    """Compile the selected cut. No final contacts are an input to this pass."""
    @lru_cache(None)
    def expand(node, stop=None):
        if isinstance(node, str):
            if node not in hidden or node == stop:
                return node
            return expand((body if include_supply else plain)(node, logic[node]), stop)
        return (node[0], *(expand(x, stop) for x in node[1:]))
    return expand


def choose_nodes(m, base, opt):
    logic = m['logic']
    excluded = set(m.get('signal_devices',{}))
    for item in m['external'].values():
        if item.get('expression'):
            excluded.update(F.names(parse(item['expression'])))
    locked = {n for group in m['settings'].get('separate', []) for n in group}
    mapped = {c['signal']:c for c in base['circuits']}
    users = defaultdict(set)
    for name,q in logic.items():
        for key in ('expr','required','reset','admit'):
            if key in q:
                for sig in F.names(parse(q[key])):
                    users[sig].add(name)
    directives = set(m['settings'].get('timers', {}))
    for row in m['duties'].values():
        for key in ('command','control','action','permit','open','close','trip','signal'):
            if isinstance(row.get(key), str):
                excluded.add(row[key])

    def reason(n, q, sinks):
        if n in locked or n in directives:
            return 'protected'
        if q.get('target') or n in excluded or q.get('role') not in ROLES or q.get('strategy'):
            return 'terminal'
        if q.get('critical') or q.get('group') or mapped.get(n, {}).get('group'):
            return 'independent'
        if q.get('behavior', 'comb') != 'comb' or any(k in q for k in
                ('admit','reset','pulse_ref','delay_ms','release_ms','load_ma','pickup_ma','pickup_ms')):
            return 'dynamic_or_load'
        rail = q.get('supply')
        if not rail or not base['supply_map'].get(rail, {}).get('found'):
            return 'supply_open'
        if not sinks or len(sinks) > opt['max_fanout'] or n not in mapped:
            return 'endpoint_or_fanout'
        for dest in sinks:
            user = logic[dest]
            if user.get('supply') != rail or user['domain'] != q['domain']:
                return 'other_source'
            if (user.get('behavior','comb') != 'comb' or dest in locked or
                    user.get('role') in ('trip','command','dry','transfer') or
                    dest not in mapped or mapped[dest].get('group')):
                return 'protected_consumer'
        return None

    allowed = {}
    rejected = defaultdict(list)
    for n,q in sorted(logic.items()):
        sinks = sorted(users.get(n, ()))
        why = reason(n, q, sinks)
        if why:
            rejected[why].append(n)
        else:
            allowed[n] = sinks
    return allowed, dict(rejected)


def terms(tree):
    if tree[0] in ('no', 'nc'):
        yield tree[1]
    else:
        for t in tree[1:]:
            yield from terms(t)


def prove(m, plan, users):
    """For every consumer, exercise loss of supply as an unconstrained input.

    Check elimination of each named predicate *under negation as well*. No
    assumption requires the rail to be up. The full-network check is separate.
    """
    hidden = set(plan)
    logic = m['logic']
    with_source = expander(logic, hidden, include_supply=True)
    without = expander(logic, hidden)
    rows = []
    for output in sorted({s for n in plan for s in users[n]} - hidden):
        q = logic[output]
        before = with_source(body(output, q))
        after = ('&', q['supply'], without(plain(output, q)))
        variables = sorted(F.names(before) | F.names(after))
        env = {k:z3.Bool(k) for k in variables}
        status, example = query(formal.expr(before, env) != formal.expr(after, env), env)
        rows.append(dict(output=output, rail=q['supply'], variables=variables,solver=status,
                         original=digest(before), lowered=digest(after),
                         passed=status=='unsat', counterexample=example))
    return rows


def subsets(names, budget, seed):
    """Small problems are enumerated. Large ones vary the principle before the seed."""
    if not names:
        return
    produced = 0
    order = sorted(names, key=lambda x:digest([seed,x]))
    n = len(order)
    for take in [n, *range(1,n)]:
        for combo in combinations(order, take):
            yield tuple(sorted(combo))
            produced += 1
            if produced >= budget:
                return


def frontier(m, base, opt, users):
    """Estimate incremental contact demand, with an explicit unpriced remainder.

    No estimate qualifies a design. The shortlist is re-lowered and physically
    assigned; reductions are measured again after contact and socket selection.
    """
    logic = m['logic']
    impact = {k:set(v) for k,v in users.items()}
    for n in reversed(m['order']):
        if n in users:
            for d in users[n]:
                impact[n].update(impact.get(d, set()))
    affected = set(impact) | set().union(*impact.values())
    ancestors = {n:{u for u in users if n in impact[u]} for n in affected}
    raw = {n:plain(n,logic[n]) for n in affected}
    # Avoid an exponential fanout if repeated symbols occur in a large expression.
    @lru_cache(maxsize=16384)
    def demand(signal, cut):
        def rec(tree, inv=False):
            if isinstance(tree, str):
                if tree in cut:
                    return rec(raw[tree], inv)
                return Counter({(tree,logic[signal]['supply']):1})
            values = Counter()
            for other in tree[1:]:
                values.update(rec(other, inv != (tree[0]=='!')))
                if values.total() > 1024:
                    raise OverflowError
            return values
        # The estimate counts every occurrence. Factorisation can reduce it.
        return rec(raw[signal])

    available = defaultdict(list)
    for q in base['bodies']:
        if q.get('coil'):
            w = q.get('mm')
            a = q.get('ma')
            volts = {'DC24':24,'AC240':240,'AC220IT':220}.get(q['domain'])
            key = (q['driver'],q['group'])
            available[key].append((q['assigned'],q.get('capacity'), w, None if a is None or volts is None else a*volts/1000))
    def estimate(delta):
        change = Counter()
        for key, amount in delta.items():
            if not amount:
                continue
            change['groups'] += amount
            parts = available.get(key, [])
            if not parts or any(not v[1] for v in parts):
                change['uncertain'] += abs(amount)
                continue
            occupied = sum(v[0] for v in parts)
            capacity = sum(v[1] for v in parts)
            if amount > 0:
                free = capacity - occupied
                index = max(range(len(parts)),key=lambda i:parts[i][1])
                used = max(0, (amount-free+parts[index][1]-1)//parts[index][1])
                delta_parts = [parts[index]]*used
                sign = 1
            else:
                required = max(0, occupied+amount)
                delta_parts = []
                for p in sorted(parts, key=lambda v:v[1]):
                    if capacity-p[1] < required:
                        break
                    delta_parts.append(p)
                    capacity -= p[1]
                sign = -1
            for _,_,width,power in delta_parts:
                change['count'] += sign
                if width is None or power is None:
                    change['uncertain'] += 1
                change['width'] += (width or 0)*sign
                change['power'] += (power or 0)*sign
        return {k:round(change[k],5) for k in (*RANKS,'uncertain')}

    key = opt['goal']
    trials = []
    for plan in subsets(list(users), opt['budget'], m['settings']['seed']):
        cut = frozenset(plan)
        delta = Counter()
        try:
            for n in sorted(set(plan).union(*(impact[q] for q in plan))):
                delta.subtract(demand(n, frozenset()))
                if n not in cut:
                    delta.update(demand(n, frozenset(ancestors[n]&cut)))
        except OverflowError:
            trials.append(dict(id='E'+str(len(trials)+1), inline=list(plan), state='expression_bound'))
            continue
        change = estimate(delta)
        trials.append(dict(id='E'+str(len(trials)+1),inline=list(plan),estimate=change,state='screened'))
    def rank(row):
        change = row['estimate']
        return (change[key], change['uncertain'], change['count'], change['groups'], len(row['inline']),row['id'])
    ranked = sorted((t for t in trials if 'estimate' in t),key=rank)
    # A full set and a cheap single reduction exercise different allocation choices.
    top = ranked[:opt['finalists']]
    if len(top)>1 and not any(len(r['inline'])==1 for r in top):
        single = next((r for r in ranked if len(r['inline'])==1), None)
        if single:
            top[-1] = single
    return trials,top
