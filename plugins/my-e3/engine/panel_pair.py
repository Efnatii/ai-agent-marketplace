"""Positive headroom against a documented limit for an exact breaker pair.

This comparison is conditional on the declared table row and the separate
prospective-current calculation. It is not a fault-current solver or a
certificate of selectivity. A missing application condition stays unknown.
"""
from decimal import Decimal
from .common import fields,ensure,string,number,integer

PAIR=('UP','DOWN','CONTEXT','U_V','HZ')
RATINGS=('MODEL','SETUP','POLES','IN_A','IR_A')
TABLE=PAIR+tuple(k+'_'+f for k in ('UP','DOWN')for f in RATINGS)+('LIMIT_A',)
FAULT=PAIR+('PROFILE','ROOT','MAX_A')
TYPES={'pair_limit':TABLE,'fault_level':FAULT}


def validate(record):
    v=record['values']
    fields(v,TYPES[record['category']])
    from .panel_rules import sig
    sig(v['UP']);sig(v['DOWN'])
    ensure(v['UP']!=v['DOWN'],'Укажите разные назначения аппаратов пары')
    for field,value in v.items():
        if field in ('UP','DOWN'):continue
        if field in ('CONTEXT','PROFILE','ROOT') or field.endswith(('_MODEL','_SETUP')):
            string(value,220)
        elif field.endswith('_POLES'):integer(value,1,4)
        else:number(value,1e-7,1e9)
    if record['category']=='pair_limit':
        for prefix in ('UP_','DOWN_'):
            ensure(v[prefix+'IR_A']<=v[prefix+'IN_A'],'Уставка превышает номинал аппарата в таблице')


def compare(row,path,table,fault,duties):
    refs=set(row['refs'])
    result=dict(first=row['first'],last=row['last'],profile=path['profile'],root=path['root'],
                passed=None,physical_approval=False,limit_a=None,maximum_a=None,margin_a=None,
                table=None,calculation=None)
    def finish(reason,ok=None):
        return dict(result,reason=reason,refs=sorted(refs),passed=ok)
    for field,record in [('table',table),('calculation',fault)]:
        if record:
            result[field]=dict(id=record['id'],source=record['source'],refs=record['refs'],values=record['values'])
            refs.update(record['refs'])
    if table:result['limit_a']=table['values']['LIMIT_A']
    if fault:result['maximum_a']=fault['values']['MAX_A']
    if not path.get('radial'):return finish('Не выделен один радиальный путь от одного источника')
    if not table:return finish('Нет паспортного предела для пары')
    if not fault:return finish('Нет независимого максимума тока КЗ для этого пути')
    if (table['source'].strip().casefold()==fault['source'].strip().casefold()
            or not set(table['refs'])-set(fault['refs']) or not set(fault['refs'])-set(table['refs'])):
        return finish('Для таблицы и расчёта нужны раздельные основания и источники')
    supplied,calculated=table['values'],fault['values']
    if any(supplied[k]!=calculated[k]for k in PAIR):
        return finish('Различаются пара, напряжение, частота или условия применения')
    from .panel_rules import VOLTAGES
    for key,name in [('UP',row['source']),('DOWN',row['receiver'])]:
        device=duties[name]
        actual=(device.get('breaker_model'),device.get('breaker_setup'),device.get('poles'),
                device.get('amps'),device.get('trip',device.get('amps')))
        differ=[f for f,v in zip(RATINGS,actual)if v!=supplied[key+'_'+f]]
        if differ:
            result['mismatch']=differ
            return finish('Проверить исполнение '+name+' · '+', '.join(differ))
        if 'frequency'in device and device['frequency']!=supplied['HZ']:
            return finish('Другая частота у аппарата '+name)
        if not device['domain'].startswith('AC'):
            return finish('Поддерживается только переменное напряжение')
    if supplied['U_V']!=VOLTAGES[duties[row['receiver']]['domain']]:
        return finish('Не совпало напряжение нижестоящей цепи')
    margin=Decimal(str(result['limit_a']))-Decimal(str(result['maximum_a']))
    result['margin_a']=float(margin)
    return finish('Есть запас по таблице' if margin>0 else 'Нет положительного запаса по таблице',margin>0)


def assess(m,rows):
    tables={};cases={};out=[];seen=set()
    for key,x in sorted(m['measures'].items()):
        kind=x['category']
        if kind not in TYPES:continue
        v=x['values']
        pair=(v['UP'],v['DOWN'])
        if kind=='pair_limit':
            ensure(pair not in tables,'Повтор таблицы для одной пары. Разнесите исполнения по вариантам.')
            tables[pair]=x
        else:
            a=(*pair,v['PROFILE'],v['ROOT'])
            ensure(a not in cases,'Два максимума тока КЗ для одного пути. Укажите верхнюю границу.')
            cases[a]=x
    if not (tables or cases):return out
    requested=set(tables)|{k[:2]for k in cases}
    for row in rows:
        pair=(row['source'],row['receiver'])
        if pair not in requested or (row['first'],row['last'])!=(pair[0]+'.CB',pair[1]+'.CB'):continue
        row['limits']=[]
        flags=[]
        for path in row['paths']:
            key=(*pair,path['profile'],path['root'])
            obs=compare(row,path,tables.get(pair),cases.get(key),m['duties'])
            row['limits'].append(len(out));out.append(obs);flags.append(obs['passed'])
            for record in ('table','calculation'):
                if obs[record]:seen.add(obs[record]['id'])
        row['table_ok']=False if False in flags else True if flags and all(flags) else None
    for rec in list(tables.values())+list(cases.values()):
        if rec['id']in seen:continue
        v=rec['values']
        out.append(dict(first=v['UP']+'.CB',last=v['DOWN']+'.CB',profile=v.get('PROFILE'),root=v.get('ROOT'),
                        passed=False,physical_approval=False,margin_a=None,refs=rec['refs'],
                        reason='Нет такого смежного пути · '+rec['id'],missing_path=True,
                        limit_a=v.get('LIMIT_A'),maximum_a=v.get('MAX_A'),table=None,calculation=None))
    return out
