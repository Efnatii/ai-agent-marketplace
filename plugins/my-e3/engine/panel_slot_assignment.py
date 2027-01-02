"""Assign low-current duties to individual poles, preserving each moving arm.

A device count is feasible only if every subset of duties has at least as
many distinct slots in its neighbourhood. Group identical neighbourhoods,
then take unions. The assignment is recomputed on the actual chosen devices.
Only catalogue reference points are used here. This cannot approve isolation,
endurance, a contactor load or the operating envelope of a timer input.
"""
from collections import Counter
from .common import ensure


def loads(data):
    seen={}
    for q in data['timer_wiring']['rows']:
        for key in q['branches']:
            ensure(key not in seen,'Один контакт отнесён к разным входам таймеров')
            seen[key]=(q['approx_v'],q['approx_ma'])
    return seen


def groups(requests,profiles,items):
    """Return compatible device/pole pairs for each physical common."""
    from .panel_technology import devices
    from .panel_timer_isolation import signal_contact
    refs={sku:d for d in devices().get('signal_contact_data',()) for sku in d['articles']}
    usable={}
    def ok(pair,code):
        if (pair,code) not in usable:
            card=dict(approx_v=pair[0],approx_ma=pair[1])
            mark=signal_contact({},card,dict(owner=code),items[code],refs)['status']
            usable[pair,code]=mark in ('nominal','reference')
        return usable[pair,code]
    types={(name,k):'co' if nc and no else 'nc' if nc else 'no'
           for name,entry in items.items() for k,(com,nc,no) in enumerate(entry['groups'],1)
           if com and (nc or no)}
    result=[]
    for duty in requests:
        tests={profiles[point] for point in duty['points'] if point in profiles}
        allowed=frozenset(key for key,kind in types.items() if kind in ('co',duty['kind'])
                          and all(ok(pair,key[0]) for pair in tests))
        result.append(allowed)
    return result


def bounds(group,profiles,columns,stock):
    required=group['requests']
    ensure(len(required)==group['number'] and Counter(x['kind'] for x in required)==group['required'],
           'Запросы на переключающие группы расходятся с ведомостью')
    if not any(p in profiles for x in required for p in x['points']):return ()
    keys=[x['code'] for x in columns]
    contacts=Counter(groups(required,profiles,{k:stock[k] for k in keys}))
    neighbourhoods={frozenset()}
    for slots in contacts:
        neighbourhoods.update(v|slots for v in tuple(neighbourhoods))
        ensure(len(neighbourhoods)<=512,'Разделите группу с разными классами нагрузок')
    table={}
    for subset in neighbourhoods:
        quantity=sum(count for reach,count in contacts.items() if reach<=subset)
        if not quantity:continue
        options=Counter(k for k,i in subset)
        row=tuple(options[k] for k in keys)
        table[row]=max(table.get(row,0),quantity)
    return tuple(sorted(table.items()))


def bind(requests,profiles,codes,stock,slots):
    """Allocate a distinct compatible pole to each request using min-cost matching."""
    from scipy.optimize import linear_sum_assignment
    import numpy as np
    candidates=groups(requests,profiles,{name:stock[name] for name in codes})
    ensure(len(requests)<=len(slots) and all(candidates),'Нет контактов нужной нагрузки')
    cost=np.full((len(requests),len(slots)),np.inf)
    weight=len(slots)*len(requests)+1
    for i,neighbours in enumerate(candidates):
        for k,(j,n,kind,_) in enumerate(slots):
            if (codes[j],n) in neighbours:
                cost[i,k]=(kind!=requests[i]['kind'])*weight+k
    try:
        ix,chosen=linear_sum_assignment(cost)
    except ValueError:
        ensure(False,'Потребители претендуют на одну контактную группу')
    assigned=[slots[k] for k in chosen]
    ensure(list(ix)==list(range(len(requests))) and len(set(chosen))==len(requests)
           and {j for j,_,_,_ in assigned}==set(range(len(codes))),
           'Нет однозначного назначения для всех аппаратов')
    return assigned
