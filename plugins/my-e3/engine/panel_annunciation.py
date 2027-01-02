"""Audible and visual loads on typed alarm functions.

A request chooses a role only. The compiler matches the final supply, its
return and the circuit proof. It never accepts an arbitrary current from a
trial. Unknown inrush and unresolved hardware remain visible.
"""
from .common import ensure,rid


def validate(spec):
    ensure(type(spec) is dict and 0<len(spec)<=512,'Задайте назначение устройств сигнализации')
    for signal,kind in spec.items():
        rid(signal)
        ensure(kind in ('sound','light'),'Укажите звук или свет')


def bind(model,spec):
    validate(spec)
    for signal in spec:
        node=model['logic'].get(signal,{})
        ensure(node.get('role')=='alarm' and node.get('supply') and node.get('refs'),
               'Нужна функция сигнализации с установленным питанием и основанием · '+signal)
        ensure(not node.get('target') and not {'load_ma','pickup_ma','pickup_ms'}&set(node),
               'Нагрузка уже задана · '+signal)
    model['signal_devices']=dict(spec)


def sound(data,parts,stock=None):
    from .panel_rules import VOLTAGES
    from .panel_technology import devices
    if stock is None:stock=devices().get('audible_devices',())
    hz=data.get('rated_power',{}).get('frequency_hz')
    actual={q['signal']:q for q in data.get('circuits',()) if q.get('role')=='alarm'
            and q.get('closed_supply') and q.get('proof')}
    result={}
    for uid,part in parts.items():
        if part.get('annunciation')!='sound' or part['kind']!='load':continue
        q=actual.get(part['signal'])
        rail=data['supply_map'].get(part['supply'],{})
        if (not q or part.get('ma') is not None or 'allowance_ma' in part or
                q['supply']!=part['supply'] or not rail.get('found') or
                [q['source'],q['back']]!=rail.get('pair')):continue
        dom=rail['domain']
        u=VOLTAGES.get(dom)
        if not u:continue
        matches=[x for x in stock if dom[:2] in x['mains'] and x['rated_v'][0]<=u<=x['rated_v'][1]
                 and (not dom.startswith('AC') or hz in x.get('ac_hz',()))]
        if not matches:continue
        result[uid]=dict(kind='sound',voltage=u,frequency=hz if dom.startswith('AC') else None,
            choices=[dict(article=x['article'],model=x['type'],upper_ma=x['upper_ma'],
                          basis=x['manual'],sha256=x['sha256'],cutout_mm=x['cutout_mm'],
                          modes=x['modes']) for x in matches],
            low_ma=None,holding_ma=max(x['upper_ma'] for x in matches),value_kind='upper_bound',
            pickup_ma=None,approved=False)
    return result
