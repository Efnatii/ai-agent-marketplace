"""Choose complete front-panel devices. A contact count is not a mechanism.

This initial manufacturer profile covers flat, momentary, non-illuminated
ordinary buttons only. The same selection interface also accepts a list of
predeclared, typed project contact cards. Never create a missing pole, change a
button's action, or silently substitute an ordinary contact for a safety block.
"""
from collections import Counter, defaultdict
from itertools import combinations_with_replacement
from functools import lru_cache

from .common import ensure, fields, string
from .panel_inputgroups import allocate, slots_from, drive_boundary

MANUAL='https://cache.industry.siemens.com/dl/files/462/107542462/att_893544/v1/manual_SIRIUS_ACT_3SU1_en-US.pdf'
CATALOG='https://support.industry.siemens.com/cs/attachments/109772005/SIRIUS_IC10_chap13_English_2025_202502271416060305.pdf'
HEAD={'black':'3SU1000-0AB10-0AA0','green':'3SU1000-0AB40-0AA0','blue':'3SU1000-0AB50-0AA0'}
HOLDER='3SU1500-0AA10-0AA0'
BLOCKS={'B':('no',),'C':('nc',),'D':('no','no'),'E':('nc','nc'),'F':('no','nc')}
ARTICLE={n:'3SU1400-1AA10-1'+n+'A0'for n in BLOCKS}
SOURCE='Siemens A5E03457306020A/RS-AF/006 §7.1.2, §7.1.5.3 · IC 10 (2025) §13'
NOTES='Одно обычное нажатие. Пригодность контактов по нагрузке, монтаж, зазоры и маркировку проверить. Аварийный останов, фиксация, подсветка и поворотный привод исключены.'


def validate(rules,model=None):
    ensure(type(rules) is dict and len(rules)<=512,'Для органов управления нужен словарь по сигналам')
    for key,p in rules.items():
        string(key,128)
        fields(p,('family','refs'),('color','action','service','allow','bank','policy'))
        ensure(p['family']in ('3SU1','project'),'Неизвестная серия аппаратов')
        ensure(p.get('policy','direct') in ('direct','open_repeater','closed_repeater','auto'),'Укажите способ размножения сигнала')
        r=p['refs']
        ensure(type(r)is list and r and all(type(x)is str and x for x in r) and len(r)==len(set(r)),'Укажите уникальные основания выбора')
        if p['family']=='3SU1':
            ensure(p.get('service')=='ordinary' and p.get('action')=='pressed_high' and p.get('color')in HEAD and 'bank'not in p,
                   'Серия 3SU1 рассчитана только для обычной кнопки без подсветки и фиксации. Единица означает нажатие.')
            if 'allow'in p:
                a=p['allow']
                ensure(type(a)is list and a and all(type(x)is str and x in BLOCKS for x in a) and len(a)==len(set(a)),
                       'Разрешённые блоки 3SU1 задайте буквами B, C, D, E, F')
        else:
            bank=p.get('bank')
            ensure(not set(p)&{'action','service','allow','color'} and type(bank)is list and 0<len(bank)<=128 and
                   all(type(v)is str and v for v in bank)and len(bank)==len(set(bank)),'Выберите исполнения из ресурсов проекта')
        if model is None:continue
        q=model['inputs'].get(key)
        ensure(q and set(r)<=set(q['refs']),'Нет входа или основания у сигнала '+key)
        ensure('contact_resource' not in q,'На вход уже назначена обязательная карточка '+key)
        if 'contact_policy' in q:
            ensure(q['contact_policy']==p.get('policy',q['contact_policy']),'Нельзя отменить заданную политику контактов '+key)
        if p['family']=='3SU1':
            ensure(q['kind']=='button','Кнопочная головка недопустима для '+key)
        else:
            for name in bank:
                x=model['resources'].get(name)
                ensure(x and x.get('contact_sets') and x['category'] in (q['kind'],'contact_set') and set(r)&set(x['refs']),
                       'Карточка должна описывать совместимые группы на том же основании '+name)


def preserve(before,after):
    for key,old in before.items():
        cur=after.get(key)
        ensure(cur and all(cur.get(k)==v for k,v in old.items() if k not in ('allow','bank')),
               'Вариант не может изменять назначение аппарата '+key)
        for k in ('allow','bank'):
            if k in old:ensure(cur.get(k)and set(cur[k])<=set(old[k]),'Вариант расширяет перечень аппаратов '+key)


@lru_cache(maxsize=1)
def catalogue():
    from .atlas import pack
    source=pack('equipment')
    parts={}
    required={*HEAD.values(),HOLDER,*ARTICLE.values()}
    for v in source['cards']:
        if v['kind']!='OPERATOR' or v['article'] not in required:continue
        art=v['article']
        d=v['data']
        spec={x['property']:x['value']for x in d.get('parameters',[])}
        for field,entry in d.get('characteristics',{}).items():
            if field not in ('no','nc','slots'):continue
            ensure(field not in spec or spec[field]==entry[0],'Разные значения параметра '+field+' у '+art)
            spec[field]=entry[0]
        if art==HOLDER:ensure(spec.get('slots')==3,'Не совпало число мест держателя')
        for k,number in ARTICLE.items():
            if art==number:
                ensure(all(spec.get(name,0)==BLOCKS[k].count(name) for name in ('no','nc')),'Не совпал тип блока '+art)
                groups=d.get('ports',{}).get('contact_groups',[])
                if groups:
                    ensure(Counter(g['kind'].lower()for g in groups)==Counter(BLOCKS[k]),'Не совпала структура групп '+art)
        info=parts.setdefault(art,dict(article=art,title=v['title'],card=v['id'],cards=[],source=[]))
        info['cards'].append(v['id'])
        info['source']=sorted(set(info['source']+d.get('source',[])))
    ensure(set(parts)==required,'Неполная библиотека кнопочных элементов')
    return parts


@lru_cache(maxsize=64)
def combinations(available):
    # All possible occupancies up to permutation of identical holder positions.
    # A double block occupies a whole slot. Two single blocks may share one.
    singles=[k for k in available if len(BLOCKS[k])==1]
    slots=[(k,) for k in available]+list(combinations_with_replacement(singles,2))
    answer=[]
    for n in range(1,4):
        for plan in combinations_with_replacement(slots,n):
            kinds=Counter(k for pair in plan for code in pair for k in BLOCKS[code])
            answer.append((plan,dict(kinds)))
    return tuple(answer)


def layout(plan):
    terminals=[]
    parts=[]
    for place,stack in enumerate(plan,1):
        level=0
        for code in stack:
            item=dict(slot=place,block=code,article=ARTICLE[code],positions=[],contacts=list(BLOCKS[code]))
            for kind in BLOCKS[code]:
                no=place+3*level
                level+=1
                # For the mixed two-pole module the assignment of its two
                # contact markings to physical depths must be confirmed.
                known=code!='F'
                pins=[str(no)+'3',None,str(no)+'4'] if kind=='no' else [str(no)+'1',str(no)+'2',None]
                terminals.append(dict(kind=kind,number=no,slot=place,pins=pins if known else None,
                                      article=ARTICLE[code],assignment='calculated' if known else 'orientation_open'))
                item['positions'].append(no)
            parts.append(item)
    return terminals,parts


def ways(cfg):
    return combinations(tuple(sorted(cfg.get('allow',BLOCKS))))


def requirements_cap(spec,cfg,inp):
    explicit=inp.get('contact_capacity')
    fixed=explicit or (spec.get('available') if spec else None)
    policy=cfg.get('policy',(spec or {}).get('policy',inp.get('contact_policy','direct')))
    return ({k:n for k,n in fixed.items() if n} if fixed else None),policy


def choose(model,name,inp,items,origin,legacy):
    cfg=model['settings'].get('controls',{}).get(name)
    if not cfg:return legacy
    fixed,policy=requirements_cap(legacy,cfg,inp)
    target=drive_boundary(model,items) if inp['kind']=='button' else None
    demand=dict(Counter(x['kind']for x in items))
    declined=Counter()
    sample=[]
    common=dict(signal=name,actuator=target,policy=policy,inferred=False,refs=sorted(set(inp['refs']+(legacy or {}).get('refs',[]))))
    if legacy and legacy.get('actuator'):
        ensure(policy==legacy['policy'],'Сохраните отдельную группу отключения '+name)
    def candidates():
        if cfg['family']=='3SU1':
            data=catalogue()
            head=HEAD[cfg['color']]
            for plan,capacity in ways(cfg):
                if fixed is not None and capacity!=fixed:
                    declined['fixed_capacity']+=1
                    continue
                if policy=='direct' and any(n>capacity.get(k,0)for k,n in demand.items()):
                    declined['contact_type']+=1
                    continue
                slots,blocks=layout(plan)
                code='+'.join(''.join(s)for s in plan)
                parts=[head,HOLDER]+[t['article']for t in blocks]
                bom=[dict(**data[k],quantity=n) for k,n in Counter(parts).items()]
                yield dict(common,slots=slots,available=capacity,card='3SU1.'+code,verified=False,article=head,source=SOURCE,
                           kit=dict(code=code,blocks=blocks,bom=bom,slots=len(plan),parts=len(parts),links=[MANUAL,CATALOG],scope=NOTES))
        else:
            for key in cfg['bank']:
                card=model['resources'][key]
                slots=slots_from(card)
                cap=dict(Counter(q['kind']for q in slots))
                if fixed is not None and cap!=fixed:
                    declined['fixed_capacity']+=1
                    continue
                # Selection may use a type, but it cannot approve external data.
                yield dict(common,slots=slots,available=cap,article=card.get('article'),card=key,
                    source=card.get('source'),refs=sorted(set(common['refs']+card['refs'])),
                    verified=bool(card.get('verified')and inp.get('state')=='verified'),
                    kit=dict(code=key,blocks=[],bom=[dict(article=card.get('article'),title=card['title'],quantity=1,
                             card=key,source=[card['source']]if card.get('source')else[])],slots=1,parts=1,
                             links=[card['url']]if card.get('url')else[],scope='Карточка и назначение из ресурсов данного проекта.'))
    fits=[]
    for s in candidates():
        assigned,left,pickup=allocate(model,s,items,origin)
        if left and not pickup:
            declined['contact_type']+=1
            continue
        used=len(assigned)+int(bool(pickup))
        spare=len(s['slots'])-used
        # Cover all independent uses first. A new follower changes power,
        # failure modes and timing; prefer a direct solution when available.
        weight=(not s['verified'],bool(pickup),len(left),spare,
                sum(r['pins'] is None for r in s['slots']),s['kit']['parts'],s['kit']['slots'],s['kit']['code'])
        fits.append((weight,s))
    fits.sort(key=lambda t:t[0])
    for w,x in fits[:8]:
        sample.append(dict(choice=x['kit']['code'],available=x['available'],pickup=w[1],
                           remaining=w[2],unused=w[3],uncertain=w[4],parts=w[5],slots=w[6],verified=x['verified']))
    stats=dict(need=demand,pinned=fixed,considered=sum(declined.values())+len(fits),feasible=len(fits),
               rejected=dict(declined),best=sample,family=cfg['family'],settings=cfg)
    if not fits:
        return dict(common,slots=[],available={},article=None,card=None,verified=False,source=None,selection=stats,kit=None)
    return dict(fits[0][1],selection=stats)

def report(model,pack):
    """One assembly per owner. A shared contact must not duplicate the order."""
    policy=model['settings'].get('controls',{})
    mechanisms={q['signal']:q for q in pack.get('input_mechanisms',[])}
    demand={q['signal']:q for q in pack.get('input_demand',[])}
    selected=[]
    amounts=Counter()
    owners=defaultdict(set)
    checked=set()
    catalogue_rows={}
    for name,cfg in sorted(policy.items()):
        q=mechanisms.get(name,{})
        r=demand.get(name,{})
        kit=q.get('kit')
        ensure(not kit or r,'Отсутствует расчёт потребности для выбранного органа управления '+name)
        possible=bool(kit and r.get('fits') and not q.get('unassigned'))
        used=r.get('uses',[])
        assigned=sorted({t['group']for t in used if t.get('owner')==q.get('owner')})
        if possible:
            ensure(q['owner'] not in checked and len(assigned)==len(used),
                   'Двойной учёт группы в составе аппарата '+name)
            checked.add(q['owner'])
            for piece in kit['bom']:
                key=piece.get('article') or ('#'+piece['card'])
                amounts[key]+=piece['quantity']
                owners[key].add(name)
                catalogue_rows[key]=piece
        selected.append(dict(signal=name,family=cfg['family'],title=model['inputs'][name]['title'],owner=q.get('owner'),
                    demand=r.get('demand',{}),available=q.get('available'),slots=q.get('slots',[]),
                    physical_demand=r.get('physical_demand'),factory_capacity=q.get('factory_capacity',q.get('available')),
                    assigned=assigned,actual=used,matched=possible,selection=q.get('selection'),kit=kit,
                    **({'independent_pickups':q['independent_pickups']} if q.get('independent_pickups') else {}),
                    reason=None if possible else 'Нет потребителей входа' if not q else
                    'Не вычислена потребность входа' if not r else 'Не хватает разрешённых контактов',
                    refs=q.get('refs',cfg['refs']),terminals=bool(possible and all(t['assigned'] for t in used)),
                    verified=bool(possible and r.get('verified')),physical_approval=False))
    body=[dict(catalogue_rows[k],quantity=n,signals=sorted(owners[k]))for k,n in sorted(amounts.items())]
    return dict(operator_assemblies=selected,operator_parts=body,control_summary=dict(
        requested=len(policy),matched=len(checked),missing=sorted(x['signal'] for x in selected if not x['matched']),
        definite=sum(1 for x in selected if x['verified']),pieces=sum(amounts.values()),articles=len(body),
        reason='Только выбранные органы управления. Отдельные катушки и проверка нагрузки контактов в состав не входят.'))
