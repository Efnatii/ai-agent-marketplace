"""Compare simultaneous demands to the declared continuous DC output.

An agent may supply an exact numeric reading of a nameplate string. The
unmodified service, physical secondary pair, monitor and power converter
must agree before use. A margin never approves the product or its startup.
"""
from .common import ensure, fields, integer, rid, string, symbol
from .panel_rules import VOLTAGES


def validate(rows,model=None):
    ensure(type(rows)is list and 0<len(rows)<=128,'Укажите выходы преобразователей')
    seen=set()
    claimed=set()
    for spec in rows:
        fields(spec,('duty','supply','limit_ma'),('converter_tag','tag_reference'))
        ensure(('converter_tag' in spec)==('tag_reference' in spec),
               'Укажите обозначение преобразователя и источник вместе')
        if 'converter_tag' in spec:
            tag=rid(spec['converter_tag'])
            string(spec['tag_reference'],320)
            ensure(tag.casefold() not in claimed,'Повтор обозначения преобразователя')
            claimed.add(tag.casefold())
        unit=symbol(spec['duty'])
        supply=symbol(spec['supply'])
        count=integer(spec['limit_ma'],1,10**7)
        ensure(unit not in seen,'У одного источника два номинала')
        seen.add(unit)
        if model is None:continue
        service=model['duties'].get(unit,{})
        if 'converter_tag' in spec:
            ensure(service.get('reference')==spec['tag_reference'] and spec['tag_reference'].strip(),
                   'Источник обозначения должен совпасть с основанием преобразователя')
            reserved={str(d[k]).casefold() for d in model['duties'].values() for k in ('id','tag') if d.get(k)}
            ensure(tag.casefold() not in reserved,'Обозначение уже принадлежит другому элементу')
        monitor=model['inputs'].get(supply,{})
        domain=monitor.get('domain','')
        volts=VOLTAGES.get(domain)
        ensure(service.get('class')=='converter' and monitor.get('kind')=='supply'
               and monitor.get('source') and service.get('output')==monitor['source']
               and domain.startswith('DC') and volts,'Указана другая вторичная цепь')
        # Match the entire known label. Do not take the largest number
        # from a range or substitute a primary current for a secondary.
        current=f'{count//1000}.{count%1000:03d}'.rstrip('0').rstrip('.')
        labels={f'{volts:g} {u} DC{sep} {a} {suffix}' for u,suffix in (('В','А'),('V','A'))
                for sep in ('',',') for a in (current,current.replace('.',','))}
        ensure(service.get('rating') in labels,'Проверьте точную запись тока в карточке '+unit)


def calculate(model,data,profiles):
    limits=model.get('settings',{}).get('synthesis',{}).get('service_ratings')
    if not limits:return
    validate(limits,model)
    net=data['network']
    feeds=data['supply_map']
    receipts=[]
    for cfg in limits:
        unit=cfg['duty']
        supply=cfg['supply']
        ma=cfg['limit_ma']
        duty=model['duties'][unit]
        channel=model['inputs'][supply]
        rail=feeds.get(supply,{})
        pair=rail.get('pair') or []
        domain=channel['domain']
        ensure(len(pair)==len(set(pair))==2 and rail.get('found') and rail.get('source')==duty['output']
               and rail.get('domain')==domain,'Не установлена пара проводников '+supply)
        # A second representation of one pair must not earn another allowance.
        ensure(not any(k!=supply and (r.get('source')==rail['source'] or
               set(r.get('pair')or ())==set(pair)) for k,r in feeds.items()),
               'Нужен общий баланс нескольких цепей одного источника')
        ports=[p for p in net['ports'] if p.get('kind')=='secondary' and p.get('service')==unit
               and p.get('domain')==domain and p.get('conductors')==pair]
        paths=[p for p in net['actions'] if p.get('kind')=='conversion' and p.get('output')==pair]
        ensure(len(ports)==len(paths)==1 and paths[0].get('service')==unit and
               paths[0]['end']==ports[0]['address'],'Проверьте выход преобразователя '+unit)
        devices=[q for q in net['devices'] if q.get('id')==paths[0]['start'] and q.get('kind')=='acdc'
               and q.get('service')==unit and q.get('output')==paths[0]['end']]
        ensure(len(devices)==1 and devices[0].get('rating')==duty['rating'] and
               devices[0].get('output_a',ma/1000)*1000==ma,'Различаются номиналы в карточке и схеме')
        # The duty tag is used by the primary inrush limiter in this recipe.
        # Bind the reported name to the actual converter feeding this DC pair.
        primary=[p for p in net['devices'] if p.get('service')==unit and p.get('kind')=='limiter']
        ensure(len(primary)<=1,'Для преобразователя найдено несколько ограничителей')
        limiter=primary[0] if primary else {}
        if 'converter_tag' in cfg:
            used={str(q[k]).casefold() for q in net['devices'] if q['id']!=devices[0]['id']
                  for k in ('id','label') if q.get(k)}
            ensure(cfg['converter_tag'].casefold() not in used,'Позиция занята другим аппаратом')
        designation=cfg.get('converter_tag',devices[0]['id'])
        cases=[]
        for i,seq in enumerate(profiles):
            if not seq['field']:continue
            for feed in seq['feeds']:
                if feed['supply']!=supply:continue
                live=[x for x in feed['records'] if x['live']]
                if not live:continue
                high=max(live,key=lambda x:x['subtotal_ma'])
                again=feed.get('estimate') or {}
                ensure(again.get('subtotal_ma')==high['subtotal_ma'] and feed['pair']==pair,
                       'Не совпадают расчёты одной шины')
                cases.append(dict(index=i,case=seq['key'],title=seq['title'],at=high['t'],
                    fixed_ma=high['known_ma'],reserve_ma=high['allowance_ma'],candidate_ma=high['candidate_ma'],
                    total_ma=high['subtotal_ma'],remaining_ma=round(ma-high['subtotal_ma'],6),
                    missing_at_peak=high['without_operating'],unknown=feed['missing'],
                    assumed=feed['candidate_loads'],interrupted=feed['interrupted']))
        point=max(cases,key=lambda x:x['total_ma'],default=None)
        volts=VOLTAGES[domain]
        receipts.append(dict(**cfg,device=devices[0]['id'],pair=pair,source=duty['output'],
             tag=designation,limiter_tag=limiter.get('label'),limiter_device=limiter.get('id'),
             rating=duty['rating'],volts=volts,limit_w=round(volts*ma/1000,6),
             title=duty['title'],refs=duty['refs'],basis=duty.get('reference'),profile=cases,
             max_observed=point,negative=bool(point and point['remaining_ma']<0),
             nominal_only=True,pickup_proved=False,approval=False))
    return dict(rows=receipts,summary=dict(count=len(receipts),observed=sum(bool(r['profile']) for r in receipts),
         negative=sum(r['negative'] for r in receipts),
         unknown=sum(any(x['unknown']for x in r['profile']) for r in receipts),
         scope='simultaneous_running_load_only',approval=False))
