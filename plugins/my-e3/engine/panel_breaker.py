"""Catalogue bindings and local residual-current devices for a power duty.

Settings are inputs. No inference of selectivity, fault withstand, terminal
layout or accepted equipment from a difference between two settings.
"""
from .common import ensure, fields, number, string, symbol


def validate(card):
    kind=card['category']
    if kind not in ('breaker_setting','residual_switch'):return
    ensure(card.get('article') and card.get('url') and card.get('source'),
           'Для исполнения нужны артикул, источник и его адрес')
    r=card['require']; v=card.get('limits',{})
    fields(r,('duty','kind','poles','ac'))
    symbol(r['duty'])
    ensure(type(r['poles']) is int and r['poles'] in (1,2,3,4) and r['ac'] is True,'Полюса или тип сети')
    string(r['kind'],30)
    if kind=='residual_switch':
        fields(v,('rated_amps',))
    else:
        fields(v,('rated_amps','trip_a'),('neutral_a','tr_s','isd_a','tsd_s','ii_a','tol_pct'))
        number(v['rated_amps'],.01,1e6)
        number(v['trip_a'],.01,v['rated_amps'])
        if 'neutral_a' in v:number(v['neutral_a'],.01,v['rated_amps'])
        if r['kind'] in ('B','C','D'):
            ensure(v['trip_a']==v['rated_amps'] and set(v)=={'trip_a','rated_amps'},'Фиксированная характеристика')
        if 'tr_s' in v or 'isd_a' in v or 'tsd_s' in v or 'ii_a' in v:
            ensure({'tr_s','isd_a','tsd_s','ii_a','tol_pct'}<=set(v),'Неполная настройка электронного расцепителя')
            number(v['tol_pct'],0,99)
            number(v['tr_s'],.001,1e6)
            number(v['tsd_s'],0,v['tr_s'])
            number(v['isd_a'],v['trip_a'],1e7)
            number(v['ii_a'],v['isd_a'],1e7)
    number(v['rated_amps'],.01,1e6)


def signature(card):
    return card['require']['kind']+' '+', '.join(k+'='+str(v) for k,v in sorted(card['limits'].items()))


def timing_label(settings):
    """Print only values used by the curve. The duty may carry a historic label."""
    if 'tr_s' not in settings:return None
    def f(n):
        return format(settings[n],'.12g').replace('.',',')
    return (f"tr {f('tr_s')} с · Isd {f('isd_a')} А · tsd {f('tsd_s')} с · Ii {f('ii_a')} А")


def match(d,card,residual):
    for v,kind in [(card,'breaker_setting'),(residual,'residual_switch')]:
        if kind=='residual_switch' and v is None:continue
        ensure(v and v['category']==kind,'Нужна карточка '+kind)
        validate(v)
        r=v['require']
        ensure(d['domain'].startswith('AC') and d['id']==r['duty'] and d['poles']==r['poles']
               and set(d['refs'])&set(v['refs']),'Другая цепь, полюса или основание')
    ensure(d.get('curve')==card['require']['kind'],'Не совпадает характеристика расцепителя')
    if residual is not None:
        ensure(d['class']=='feeder' and d.get('rcd','NONE')!='NONE'
               and d['rcd']==residual['require']['kind']
               and residual['limits']['rated_amps']>=card['limits']['trip_a'],
               'Проверьте назначение, тип и ток местного УДТ')


def configure(d,resources,spec):
    fields(spec,('prior_in','prior_ir','setting'),('residual','release'))
    ensure(d and d['class'] in ('entry','tie','feeder','ups_in','ups_out') and
           (d['amps'],d.get('trip',d['amps']))==(spec['prior_in'],spec['prior_ir']),
           'Сверьте исходные токи и службу выключателя')
    symbol(spec['setting'])
    card=resources.get(spec['setting'])
    if 'residual' in spec:
        symbol(spec['residual'])
        ensure(spec['residual'] in resources,'Нет карточки УДТ')
    residual=resources.get(spec.get('residual'))
    ensure(not d.get('residual_resource') or residual,'УДТ нельзя снять при смене автомата')
    if 'release'in spec:
        symbol(spec['release'])
        release=resources.get(spec['release'])
        ensure(d['class']=='ups_out' and d.get('cutoff') is True and d['domain']=='AC240'
               and d['phase']=='L' and d['poles'] in (2,4) and 'neutral'not in d and
               release and card and card['category']=='breaker_setting' and
               card['require']['poles']==2 and card['require']['kind'] in ('B','C','D'),
               'Для однофазного выхода нужны L и N и отдельный независимый расцепитель')
        d.update(poles=2,curve=card['require']['kind'],release_resource=spec['release'])
    elif d['class']=='ups_out' and d.get('cutoff'):
        ensure(d.get('release_resource'),'Нельзя оставить независимый расцепитель без проверки исполнения')
    match(d,card,residual)
    v=card['limits']
    if d['class'] in ('entry','tie','ups_out'):
        ensure((v['rated_amps'],v['trip_a'],v.get('neutral_a'))==
               (d['amps'],d.get('trip',d['amps']),d.get('neutral')),'Главные защиты фиксированы')
    ensure(v['trip_a']<=d.get('max_a',spec['prior_ir']) and v['trip_a']<=spec['prior_ir'],
           'Нельзя увеличивать уставку без пересмотра цепи')
    ensure(('neutral' in d)==('neutral_a' in v),'Сохраните роль нейтрального полюса')
    d.update(amps=v['rated_amps'],trip=v['trip_a'],breaker_model=card['article'],
             breaker_setup=signature(card),breaker_resource=card['id'])
    if 'neutral_a'in v:d['neutral']=v['neutral_a']
    if residual:d['residual_resource']=residual['id']
    if 'release_resource'in d:selected(d,resources)


def independent(d,residual):
    """Match a residual switch on an already protected AC branch.

    A breaker chosen later by the library has no residual rating of its own.
    Isolated supplies already have a fuse and a separate switching position.
    """
    ensure(residual and residual['category']=='residual_switch','Нет исполнения отдельного УДТ')
    validate(residual)
    r=residual['require']
    ensure(d['class'] in ('feeder','aux','cold','test_light','spare','isolated')
           and d['domain'].startswith('AC') and d['id']==r['duty']
           and d['poles']==r['poles'] and d['poles'] in (2,4)
           and d.get('rcd','NONE')!='NONE' and d['rcd']==r['kind']
           and d['amps']<=residual['limits']['rated_amps']
           and set(d['refs']) & set(residual['refs']),
           'УДТ не подходит по назначению, числу полюсов, типу, току или основанию')
    return residual


def selected(d,resources):
    card=resources.get(d.get('breaker_resource'))
    residual=resources.get(d.get('residual_resource'))
    if not card:
        ensure(not {'breaker_resource','release_resource'} & d.keys(),'Нет исполнения выключателя')
        if 'residual_resource' in d:
            return None,independent(d,residual)
        return None,None
    ensure(residual or 'residual_resource' not in d,'Нет отдельного УДТ')
    match(d,card,residual)
    if d.get('release_resource'):
        shunt=resources.get(d['release_resource'])
        ensure(shunt and shunt['category']=='shunt_option' and d['class']=='ups_out'
               and d.get('cutoff') and d['poles']==2 and shunt.get('article') and shunt.get('url') and
               shunt['require'].get('duty')==d['id'] and shunt['require'].get('model')==card['article'] and
               shunt['require'].get('ac') is True and set(d['refs']) & set(shunt['refs']),
               'Нет привязки расцепителя к конкретному автомату')
        receiver=resources.get(shunt['require'].get('kind'))
        ensure(receiver and receiver['category']=='shunt' and receiver['require'].get('ac') and
               set(receiver['refs']) & set(shunt['refs']),'Нужны роль независимого расцепителя и общее основание')
        v=shunt['limits']
        number(v.get('low_v'),1,1e5)
        number(v.get('high_v'),v['low_v'],1e5)
    v=card['limits']
    ensure((d.get('breaker_model'),d.get('breaker_setup'),d['amps'],d.get('trip'),d.get('neutral'))==
           (card['article'],signature(card),v['rated_amps'],v['trip_a'],v.get('neutral_a')),
           'Изменились карточка или уставки защиты '+d['id'])
    return card,residual


def gaps(a,z):
    # Separation of pickup ranges is necessary for a current-only argument.
    # The time settings refer to the specified current multiple, not a full
    # trip curve and not a comparison of a loaded bus with its downstream leg.
    up=a.get('settings',{});down=z.get('settings',{})
    if not all('tr_s' in t for t in (up,down)):return None
    out={}
    for key in ('trip_a','isd_a','ii_a'):
        lo=up[key]*(1-up['tol_pct']/100)
        hi=down[key]*(1+down['tol_pct']/100)
        out[key]=dict(up_min=round(lo,5),down_max=round(hi,5),gap=round(lo-hi,5))
    return dict(pickup=out,tr_s=[up['tr_s'],down['tr_s']],tsd_s=[up['tsd_s'],down['tsd_s']],
                same_ir=up['trip_a']==down['trip_a'],accepted=None,
                scope='Пороги и номинальные выдержки. Для селективности нужны кривые, условия пары и токи КЗ.')
