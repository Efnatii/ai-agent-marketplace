"""Screen an AC load at its actual supply, with the unconditioned stress retained."""
from .common import ensure, fields, number


def regulator(d,cards):
    r=cards.get(d['regulator_resource'])
    ensure(r and r['category']=='ac_conditioner' and r.get('url') and r.get('article')
           and d['class']=='aux' and d['domain']=='AC240' and d.get('output')=='DRIVES'
           and r['require'].get('duty')==d['id'] and r['require'].get('ac') is True
           and set(r['refs'])&set(d['refs']),'Проверьте службу, переменное напряжение и основание стабилизатора')
    target=cards.get(r['require'].get('model'))
    ensure(target and target['category']=='drive' and target.get('article'),'Укажите позицию привода в библиотеке')
    v=r['limits']
    fields(v,('VA','watts','low_v','high_v','rated','tolerance','low_hz','high_hz'),
           ('bypass_min','bypass_max'))
    for a,b in [('low_v','high_v'),('low_hz','high_hz'),('bypass_min','bypass_max')]:
        if a in v or b in v:
            number(v.get(a),1,1e5)
            number(v.get(b),v[a],1e5)
    number(v['rated'],1,1e5)
    number(v['tolerance'],0,0.5)
    number(v['VA'],1,1e7)
    number(v['watts'],0,v['VA'])
    return r


def bindings(m,b):
    from .panel_flow import propagate
    cards=m['resources']
    result={}
    equipment={a['id']:a for a in b['devices']}
    for k,d in m['duties'].items():
        if 'regulator_resource'in d:
            r=regulator(d,cards)
            stage=k+'.STAGE'
            ensure(equipment[stage].get('resource')==r['id'],'Модель не соответствует стабилизатору')
            target=r['require']['model']
            article=cards[target]['article']
            loads=[name for name,q in m['duties'].items() if q.get('drive_resource') and
                   cards[q['drive_resource']].get('article')==article]
            ensure(loads,'Нет привода указанного исполнения')
            for load in loads:
                commands=[q for q in m['logic'].values() if q.get('target')==load and
                          q.get('strategy') in ('open','close')]
                ensure(commands and all(m['inputs'].get(q.get('supply'),{}).get('source')=='DRIVES'
                       for q in commands),'Нет общей подтверждённой цепи привода '+load)
            paths={'normal':{}}
            for name,q in m['duties'].items():
                if q['class']=='cold' and q.get('output')=='DRIVES':
                    paths[name]={k+'_PATH':False,name+'_AUTHORIZE':True,name+'_PATH':True}
            for point,cmd in paths.items():
                before,_=propagate(b,cmd)
                lost,_=propagate(b,cmd,disabled=[stage])
                ensure(before['rails']['DRIVES'] and not lost['rails']['DRIVES'],
                       'Не проверено прохождение через стабилизатор '+point)
            result[target]=dict(stage=stage,card=r,paths=sorted(paths),loads=sorted(loads),
                                demand_va=1000*d['kw']/d['factor'])
        if 'release_resource'in d:
            r=cards[d['release_resource']]
            ensure(equipment[k+'.CB'].get('release_resource')==r['id'] and
                   any(a['kind']=='mechanical' and a['end']==k+'.CB' and a.get('resource')==r['id']
                       for a in b['actions']),'Расцепитель не связан с выбранным автоматом')
            result[r['require']['kind']]=dict(card=r,stage=k+'.SHUNT')
    return result


def assess(row,binding,frequency):
    if not binding:return
    r=binding['card']
    v=r['limits']
    raw=[row['lo'],row['hi']]
    row.update(direct_v=raw,reference_direct=row['passes_range'],apparatus=r['article'],
               through=binding['stage'],source_document=r['source'],url=r['url'])
    if r['category']=='shunt_option':
        row.update(catalog_min=v['low_v'],catalog_max=v['high_v'],
                   passes_range=v['low_v']<=raw[0] and raw[1]<=v['high_v'],
                   basis='На входе независимого расцепителя. Частота, ток включения и длительность проверяются отдельно.')
        return
    ok=v['low_v']<=raw[0] and raw[1]<=v['high_v'] and v['low_hz']<=frequency[0] and frequency[1]<=v['high_hz']
    low,high=[round(v['rated']*(1+sign*v['tolerance']),5)for sign in (-1,1)]
    minimum=row['catalog_min'];maximum=row['catalog_max']
    good=None if None in (minimum,maximum) else low>=minimum and high<=maximum
    row.update(lo=low,hi=high,input_hz=frequency,input_ok=ok,paths=binding['paths'],drives=binding['loads'],
        passes_range=False if not ok or binding['demand_va']>v['VA'] else good,
        va=v['VA'],demand_va=round(binding['demand_va'],3),idle_w=v['watts'],
        basis='Проверено окно напряжения в режиме стабилизации. Пуск, перегрузку, снижение мощности и аварийный обход проверить отдельно.')
    if 'bypass_min' in v:
        floor=max(raw[0],v['bypass_min']);ceiling=min(raw[1],v['bypass_max'])
        row['failure_bypass']=dict(conducts_v=[floor,ceiling] if floor<=ceiling else [],
             incompatible=floor<=ceiling and minimum is not None and maximum is not None and
                          (floor<minimum or ceiling>maximum),
             drops=raw[0]<floor or raw[1]>ceiling,
             requires_inhibit=True)
