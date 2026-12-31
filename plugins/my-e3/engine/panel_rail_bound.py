"""Optimistic mounting bounds for an unchanged distribution of contact groups.

A lower bound can rule out a selection within one partition. It never certifies
that the parts can be mounted and it never forbids another decomposition.
"""
from collections import defaultdict
from functools import lru_cache

from .panel_choices import capacity,cover
from .panel_mount import units


@lru_cache(maxsize=256)
def one_axis(need,cards):
    # Few applications need more than a handful of groups. Dominate cards
    # only along this axis. Distinct axes can have different best cards.
    if not need:return 0
    pairs=[(count,pitch) for count,pitch in cards if count]
    if not pairs:return None
    if need>4096:
        # A continuous relaxation avoids excessive work on a large fanout.
        return min((need*w+c-1)//c for c,w in pairs)
    cost=[0]
    for i in range(1,need+1):
        cost.append(min(w+cost[max(0,i-c)] for c,w in pairs))
    return cost[-1]


def lower_bound(q,plans,stock,available_mm):
    """Minimum across each relaxed contact-capacity axis, in integer micrometres."""
    if not plans:return None
    sockets={r['article']:r for r in q.get('bases',())}
    unknown=set()
    missing=[]
    by_supply=defaultdict(list)
    for plan in plans:
        need=plan.get('required') or {}
        terms=cover(*(need.get(k,0)for k in ('no','nc','co')))
        group=[]
        if not terms[-1]:
            missing.append(plan['key'])
            continue
        for option in plan.get('considered',()):
            # A relay that cannot cover a whole set on its own can still help
            # in combination. Include timing-limited cards in this relaxation.
            if set(option.get('denied',()))-{'make_ms'}:continue
            key=option['code']
            card=stock.get(key)
            if not card:
                unknown.add(key)
                group=[]
                break
            base=sockets.get(card.get('article'))
            width=card.get('mm')
            if base and (not card.get('socket') or base['socket']==card['socket']):
                width=max(width or 0,base['pitch_mm'])
            if not width:
                # Missing sizes are unknown, never actual zero-width devices.
                # This relaxation cannot credit their contribution.
                unknown.add(key)
            group.append((capacity(card),units(width) if width else 0))
        values=[one_axis(n,tuple(sorted({(c[i],w) for c,w in group})))
                for i,n in enumerate(terms)]
        if not group or None in values:
            missing.append(plan['key'])
            continue
        by_supply[plan['supply']].append((max(values),terms[-1]))
    rows=[dict(supply=name,banks=len(v),groups=sum(n for _,n in v),
               lower_mm=sum(x for x,_ in v)/1000) for name,v in sorted(by_supply.items())]
    minimum=sum(x for vals in by_supply.values() for x,_ in vals)
    free=round(available_mm*1000)
    return dict(banks=len(plans),by_supply=rows,unknown_codes=sorted(unknown),
                uncovered=missing,lower_mm=minimum/1000,deficit_mm=max(0,minimum-free)/1000,
                ruled_out=minimum>free,physical_approval=False,
                scope='Та же разбивка контактных групп и тот же каталог. Без зазоров, ограничений тока и времени. '
                      'Участки без размеров не добавляют длину в оценку. Изменение логики требует пересчёта.')


def enrich(q,data,model,report):
    if not report.get('packing') or not data.get('switches'):return
    from .panel_hardware import inventory
    pack=report['packing']
    study=lower_bound(q,data['switches'],inventory(model['settings'],model),pack['available_mm'])
    if study:pack['fixed_banks']=study


def assessments(rows):
    for x in rows:
        p=x.get('packing')
        if not p:continue
        choice=p.get('fixed_banks') or {}
        yield dict(id=x['id'],placed=p.get('fit'),need_lower_mm=p.get('need_lower_mm'),
                   available_mm=p.get('available_mm'),shortage_lower_mm=p.get('shortage_lower_mm'),
                   unknown=len(x.get('unknown',())),fixed_lower_mm=choice.get('lower_mm'),
                   fixed_impossible=choice.get('ruled_out'),physical_approval=False)
