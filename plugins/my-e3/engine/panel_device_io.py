"""One signal per factory indication. A semantic role never confers a rating.

Article numbers, the host mechanism and the available contacts are obtained
from the chosen equipment. The experiment may only declare what a monitored
input means. A candidate with too few physical contacts cannot be emitted.
"""
from .common import digest,ensure
from .panel_technology import devices


def validate_signal(q,key):
    ensure(q.get('kind')=='feedback' and q.get('domain')=='DRY' and q.get('sensing'),
           'Требуется сухой сигнал конкретного устройства '+key)
    ensure(q.get('state') in ('pending','hypothesis','model') and not
           any(k in q for k in ('contact_resource','contact_capacity','contact_policy','observe',
                                'feedback_supply','contact_form','group')),
           'Назначенная контактная группа и независимое наблюдение сохраняются '+key)
    ensure(isinstance(q['device_function'],str) and
           any(r['function']==q['device_function'] for r in devices()['status_outputs']),
           'Неизвестная функция аппарата '+key)


def declare(item,key,cfg):
    ensure(set(cfg)=={'refs','device_function'},'Задайте функцию и её основания. Исполнение подбирает компилятор.')
    targets=[b['inputs'][key] for b in item['modules'] if key in b.get('inputs',{})]
    ensure(targets,'Неизвестный вход '+key)
    for q in targets:
        ensure(type(cfg['refs'])is list and set(cfg['refs'])==set(q['refs']) and q['refs'],
               'Состав оснований сигнала изменён '+key)
        validate_signal(dict(q,device_function=cfg['device_function']),key)
    for q in targets:q['device_function']=cfg['device_function']


def bind_roles(m,settings,*,draft=False):
    slots={}
    seen=set()
    for name,q in sorted(m['inputs'].items()):
        if 'device_function' not in q:continue
        validate_signal(q,name)
        host=q['sensing']
        role=q['device_function']
        if draft and host not in m['duties']:continue
        ensure(host in m['duties'],'Не найден аппарат для сигнала '+name)
        duty=m['duties'][host]
        matches=[]
        for row in devices()['status_outputs']:
            if row['function']!=role:continue
            ref=duty.get(row['resource_key'])
            part=m['resources'].get(ref)
            if not part or part['category']!=row['category'] or part.get('article')!=row['article']:continue
            if not set(part['refs']).intersection(q['refs']):continue
            matches.append((ref,row))
        if not matches and draft:continue
        ensure(len(matches)==1,'Нет однозначной штатной группы заданного назначения '+name)
        ref,group=matches[0]
        ensure(group['kind']=='no' and len(set(group['pins']))==2,'Неподдерживаемая группа '+name)
        for pin in group['pins']:
            seat=(host,ref,pin)
            ensure(seat not in seen,'Один физический вывод назначен дважды '+host+' '+pin)
            seen.add(seat)
        slots[name]=(host,ref,group,q['refs'])
    if slots and not draft:
        ensure('distribution' in settings.get('synthesis',{}).get('technology',()),
               'Для штатных сигналов требуется проверка распределения по цепям')
    return slots


def allocate(probe,slots,plan):
    # First solve the isolated problem for each status contact. Then check
    # their combined effect, including the other installed accessory kits.
    evidence=[]
    merged=dict(plan)
    for n,(host,ref,part,refs) in sorted(slots.items()):
        proposal=probe.candidate(n)
        winner=proposal.get('independent')
        ensure(winner and winner['pickups']==1,
               'Штатная группа одна. Единую точку съёма во всех переходных состояниях найти не удалось для '+n)
        ensure(n not in merged,'Для сигнала уже выбран другой комплект '+n)
        rail=winner['origins'][0]
        group={rail:dict(kind=part['kind'],pins=part['pins'],article=part['article'],side=part.get('mount','internal'))}
        merged[n]=dict(groups=group,routing=winner['loads'],role=part['function'],
                      family=part['article'],source=part['source'],parent=host,refs=refs,
                      resource=ref,confirmed=False)
        evidence.append(dict(signal=n,host=host,article=part['article'],group=part['pins'],
                      purpose=part['meaning'],source=part['source'],manual=part['manual_sha256'],
                      pickup=rail,transfer=winner['loads'],consumers=proposal['recipients'],
                      rating=part.get('rating'),verified=False,scope='Проверена логика при выпадении питания. '
                      'Нагрузка контакта, изоляция, времена и монтаж открыты.'))
    changes={(n,old):new for n,bank in merged.items() for old,new in bank['routing'].items()}
    keys={key for n,s in changes for key in probe.paths[n][s]}
    status=probe.prove(changes,keys)
    ensure(status['level']=='independent','Совместная передача сигналов меняет поведение или не доказана')
    proof=digest([(k,probe.c.conditions[k],probe.c.legs[k]) for k in sorted(keys)])
    for item in evidence:item.update(joint=len(keys),proof=proof)
    return merged,evidence


def describe_routes(pack):
    # A built-in contact does not imply a combination of optional add-ons.
    return {key:pack[key] for key in ('distribution','factory_outputs','accessory_options','selector_units') if key in pack}
