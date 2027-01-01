"""Auxiliary power of integral interfaces, once per physical unit.

A traced position and a solved output establish a candidate load on the
modelled supply. They cannot establish terminal numbering, receipt, or the
current of an accessory for which the manufacturer only states its voltage.
"""
from math import isfinite
from .common import ensure
from .panel_rules import VOLTAGES
from .panel_technology import devices
from .panel_service_messages import sensor


def nominal_load(card):
    """The stated DC input watts apply once per device, even with multiple messages."""
    watts=card.get('power_w')
    ma=card.get('operating_ma')
    if watts is None:
        ensure(ma is None or (type(ma) in (float,int) and isfinite(ma) and ma>0),
               'Проверьте ток интерфейса')
        return ma,None
    volts=VOLTAGES.get(card['domain'])
    doc=card.get('power_basis') or {}
    ensure(ma is None and card['domain'].startswith('DC') and volts and volts>0
           and type(watts) in (int,float) and isfinite(watts) and watts>0
           and all(doc.get(k) for k in ('manual','sha256','table')),
           'Проверьте мощность входа DC, род тока и источник данных')
    return round(1000*watts/volts,6),dict(doc,watts=watts,volts=volts,measured=False)


def components(m,data,stock=None):
    if stock is None:stock=devices().get('communication_power',())
    assigned={}
    for key,message in sorted(data.get('protocol_outputs',{}).items()):
        if not message.get('formula_verified') or not message.get('program'):continue
        supply=message.get('supply')
        feed=data.get('supply_map',{}).get(supply,{})
        if not feed.get('found') or feed.get('source')!=message.get('source'):continue
        if len(set(feed.get('pair') or ()))!=2:continue
        signal=sensor(m,message['program'])
        if not signal:continue
        duty=m['inputs'][signal]['sensing']
        host=m.get('duties',{}).get(duty,{})
        matches=[]
        for dev in data.get('network',{}).get('devices',()):
            if dev.get('service')!=duty or not host.get('tag') or dev.get('label')!=host['tag']:continue
            for row in stock:
                if dev.get('kind')!=row['class'] or dev.get('candidate') not in row['articles']:continue
                if not any(p.get('bus')==row['protocol'] for p in message.get('ports',())):continue
                matches.append((dev,row))
        if len(matches)!=1:continue
        dev,card=matches[0]
        ensure(feed['domain']==card['domain'],'Напряжение интерфейса не соответствует питанию '+dev['label'])
        uid='INTERFACE.'+dev['id']
        if uid not in assigned:
            operating_ma,rating=nominal_load(card)
            assigned[uid]=dict(device=dev['id'],label=dev['label'],duty=duty,article=dev['candidate'],
                    protocol=card['protocol'],domain=card['domain'],operating_ma=operating_ma,rating=rating,
                    source=feed['source'],pair=feed['pair'],supply=supply,signals=[],manual=card['manual'],
                    sha256=card['sha256'],terminal_approval=False)
        plate=assigned[uid]
        ensure(plate['supply']==supply,'У одного интерфейса разные источники питания '+dev['label'])
        plate['signals'].append(key)
    for uid,plate in sorted(assigned.items()):
        yield dict(id=uid,kind='communication',owner=plate['device'],signal=plate['supply'],
                   supply=plate['supply'],invert=False,ma=plate['operating_ma'],pickup_ma=None,
                   pickup_ms=None,basis=(plate['rating'] or plate)['manual'],verified=False,plate=plate)
