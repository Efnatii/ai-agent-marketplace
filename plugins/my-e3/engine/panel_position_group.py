"""Alternative position accessory, selected from a bounded catalogue.

The master drawing, observations and original sensor supply stay immutable.
A second sensing loop may energize a dedicated bank on the actuator supply.
The calculation does not certify separation of the contacts in the accessory.
"""
from copy import deepcopy

from .common import ensure
from . import formula as F

SOURCE='https://files.keaz.ru/f/59131/katalog-optimat-t.pdf#page=26'
CARD='https://keaz.ru/catalog/product/357155'
FACTS=('КЭАЗ OptiMat T, с. 365–367, 437. AUX-L-3CS в левом верхнем месте. '
       'Сверить изоляцию цепей между группами, минимальный ток и задержку.')
# A kit lists the two original throws in factory order followed by a spare.
# It replaces the previous kit in its own seat. A single right-hand AUX-CS
# would be incompatible with an ETE release.
KITS=(
    dict(models=('356362','356363'),mount='L_CS',was='357153',article='357155',
         poles=(('F11','F12','F14'),('F21','F22','F24'),('F31','F32','F34')),
         source=SOURCE,url=CARD,roles=('closed','open'),extra='closed',
         current_ac15_a=3,voltage_ac=250,verified=False),
)


def group(pole):
    return dict(zip(('common','nc','no'),pole))


def select(m,duty):
    device=m['duties'].get(duty,{})
    ensure(device.get('drive_resource'),'Для сравнения требуется электропривод')
    choices=[p for p in KITS if device.get('breaker_model') in p['models']]
    ensure(len(choices)==1,'Не найден подтверждённый тип совместимой принадлежности')
    sku=choices[0]
    picked={}
    for name,signal in m['inputs'].items():
        k=signal.get('contact_resource')
        r=m['resources'].get(k,{})
        q=r.get('require',{})
        if q.get('duty')!=duty or q.get('mount')!=sku['mount']:continue
        role=q.get('kind')
        ensure(role in sku['roles'] and role not in picked and q.get('model')==device['breaker_model']
               and signal.get('sensing')==duty and signal.get('observe')==role
               and signal['kind']=='feedback' and signal['domain']=='DRY'
               and r.get('article')==sku['was'] and r.get('category')=='feedback'
               and r.get('verified') is False and signal.get('state')!='verified'
               and signal.get('contact_policy','auto')=='auto'
               and not any(k in signal for k in ('contact_rating','contact_capacity','contact_form'))
               and r.get('contact_sets')==[group(sku['poles'][sku['roles'].index(role)])]
               and q.get('groups')==1 and r.get('limits')=={'groups':1},
               'Конфликт или закреплённая принадлежность · '+name)
        ensure(sum(v.get('contact_resource')==k for v in m['inputs'].values())==1,
               'Одна карточка относится к нескольким контактным группам')
        picked[role]=(name,k)
    ensure(set(picked)==set(sku['roles']),'Нужны обе исходные группы положения')
    sensor=picked[sku['extra']][0]
    origin=m['inputs'][sensor].get('feedback_supply')
    outputs=[(k,q) for k,q in m['logic'].items() if q.get('target')==duty
        and q.get('role')=='trip' and q.get('strategy')=='open'
        and q.get('behavior','comb')=='comb' and sensor in F.names(F.parse(q['expr']))]
    ensure(len(outputs)==1,'Не найдено однозначного использования положения в команде открытия')
    dest,op=outputs[0]
    rail=op['supply']
    ensure(origin and origin!=rail and all(m['inputs'].get(r,{}).get('kind')=='supply'
           and m['inputs'][r].get('domain') in ('AC220IT','AC240') for r in (origin,rail)),
           'Нет двух разных питающих цепей нужного класса')
    return sku,picked,origin,rail,dest


def proposal(old,duties):
    from .panel_rules import join
    from .panel_open_order import validate
    validate(duties)
    m=join(old)
    item=deepcopy(old)
    ensure(item.get('regime_log') and not item.get('sealed'),'Только опытный штатный расчёт')
    cards={q['id']:q for mod in item['modules'] for q in mod.get('resources',())}
    for duty in sorted(duties):
        kit,owners,_,_,_=select(m,duty)
        for role,(_,key) in owners.items():
            card=cards[key]
            ensure(not any(p.get('card')==key and p.get('outcome')=='observed' for p in old.get('card_log',())),
                   'Исполнение имеет подтверждённые поля')
            card.update(article=kit['article'],source=FACTS,url=kit['source'],
                        title=card['title'].replace('AUX-L-2CS','AUX-L-3CS'))
            if role==kit['extra']:
                card['contact_sets'].append(group(kit['poles'][-1]))
                card['limits']['groups']=card['require']['groups']=len(card['contact_sets'])
    join(item)
    return item


def channels(m,lines,spec,origin,uses):
    """Group by the input's real drive supply. Sharing the old coil is forbidden."""
    key=spec['signal']
    card=m.get('resources',{}).get(spec.get('card'),{})
    req=card.get('require',{})
    kit=next((p for p in KITS if spec.get('article')==p['article'] and
           req.get('kind')==p['extra'] and req.get('mount')==p['mount'] and
           req.get('model') in p['models']),None)
    if not kit or len(spec.get('slots',()))!=2 or card.get('source')!=FACTS:return
    first,last=spec['slots']
    ensure([first['pins'],last['pins']]==[list(kit['poles'][0]),list(kit['poles'][-1])]
           and spec['policy']=='auto' and not spec['verified'],'Проверьте общие выводы групп')
    rules=[(x,m['logic'][x['load']])for x in uses if x['load'] in m['logic']]
    targets={v['supply']for x,v in rules if v.get('target')==req['duty'] and v.get('strategy')=='open'
        and v.get('role')=='trip' and x['supply']==v.get('supply') and x['kind']=='no'}
    ensure(len(targets)==1,'Нет отдельной ветви контроля положения у привода')
    rail=next(iter(targets))
    ensure(origin!=rail and any(x['supply']!=rail for x in uses)
           and all(lines.get(r,{}).get('found') and len(set(lines[r].get('pair',())))==2 and
                lines[r].get('domain') in ('AC220IT','AC240') and not lines[r].get('measurement')
                for r in (origin,rail))
           and set(lines[origin]['pair']).isdisjoint(lines[rail]['pair']),
           'Для групп положения нужны независимые питающие пары')
    loads=sorted({x['load'] for x in uses if x['supply']==rail})
    extra=dict(**last,gate='no',loads=loads,former_supply=origin,critical=True,
               source=kit['source'],article=kit['article'],catalogue=kit['url'],
               confirm=['separation','actuation_time','burden'],approved=False)
    return [],uses,dict(**first,gate='no'),{rail:extra}
