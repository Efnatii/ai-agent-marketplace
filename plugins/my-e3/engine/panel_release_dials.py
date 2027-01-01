"""Owner-selected, reproducible experiment with a downstream release.

A selection is a specific previously computed *set* of dial positions. No
circuit editing, approval, removal of load cases or changes to the test oracle.
"""
from copy import deepcopy
from .common import digest,ensure,string,now


def points(results):
    return [{k:r[k] for k in ('up','down','network','point_index')} |
            dict(delta_ms=r['point']['delta_ms'],background_a=r['background_a'])
            for r in results.get('loaded_grading',{}).get('rows',())
            if r['base'] and r['scope']=='within']


def canonical(x):
    return {k:int(v) if type(v) is float and v.is_integer() else v for k,v in x.items()}


def proposals(results):
    gear={d['id']:d for d in results['network']['devices']}
    offers=[]
    for option in results.get('pickup_search',{}).get('choices',()):
        key=option['leaf']
        for v in option['variants']:
            if v['screen'] or v['baseline'] or v['added']:continue
            schedule=v.get('schedule') or {}
            seconds=schedule.get('symmetric_s')
            if not seconds or key not in seconds or not schedule.get('symmetric'):continue
            if set(seconds)!=set(schedule['current_s']):continue
            changes=[]
            for idx,sec in sorted(seconds.items()):
                d=gear[idx]
                base=d['settings']
                ensure(schedule['current_s'][idx]==base['tr_s'],'Расхождение основания времени')
                nxt=canonical(dict(v['settings'] if idx==key else base,tr_s=sec))
                if nxt==base:continue
                changes.append(dict(id=idx,label=d['label'],duty=d['service'],card=d['resource'],
                                    article=d['candidate'],previous=base,next=nxt))
            if not changes:continue
            item=dict(leaf=key,changes=changes,prior=points(results),loads=v['loads'],
                      remaining=option['pending'],sample_reserve=v['sample_reserve'],approval=False)
            offers.append(dict(item,stamp=digest(item)))
    return offers


def index(it,field):
    seq=[t for m in it['modules']for t in m.get(field,[])]
    records={r['id']:r for r in seq}
    ensure(len(records)==len(seq),'Неуникальное имя '+field)
    return records


def setup(curve,settings):
    return curve+' '+', '.join(f'{k}={v}'for k,v in sorted(settings.items()))


def linked(it,changes,field='next'):
    duties=index(it,'duties')
    cards=index(it,'resources')
    for x in changes:
        d=duties[x['duty']]
        c=cards[x['card']]
        v=x[field]
        ensure(d['breaker_resource']==x['card'] and c['require']['duty']==d['id'] and
               d['tag']==x['label'] and d['breaker_model']==c['article']==x['article'] and
               d['trip']==v['trip_a'] and d['neutral']==v['neutral_a'] and
               d['breaker_setup']==setup(d['curve'],v) and c['limits']==v and
               c['category']=='breaker_setting','Расходятся паспорт и задание '+x['label'])
        yield d,c,v


def patch(old,option):
    ensure(option.get('approval') is False and
           option['stamp']==digest({k:v for k,v in option.items()if k!='stamp'}),
           'Изменился вариант уставок')
    item=deepcopy(old)
    changes=option['changes']
    ensure(len({q['card'] for q in changes})==len(changes)>0,'Повторение конфигурации')
    for (d,c,v),x in zip(linked(item,changes,'previous'),changes):
        ensure(not c.get('verified'),'Подтверждённое исполнение требует новой карточки')
        n=x['next']
        ensure(n.keys()==v.keys() and n['trip_a']==n['neutral_a'] and
               n['rated_amps']==v['rated_amps'] and n['tr_s']>0,
               'Проверьте тип и независимые уставки нейтрали')
        allowed={'tr_s'}
        if x['id']==option['leaf']:
            allowed|={'ii_a','isd_a','trip_a','neutral_a'}
            ensure(0<n['trip_a']<v['trip_a'] and
                   all(abs(n[k]*v['trip_a']-v[k]*n['trip_a'])<1e-6 for k in ('ii_a','isd_a')),
                   'Потерян коэффициент токовой защиты')
        ensure(all(n[k]==v[k] for k in v.keys()-allowed),'Другие параметры должны сохраниться')
        d.update(trip=n['trip_a'],neutral=n['neutral_a'],breaker_setup=setup(d['curve'],n))
        c['limits']=deepcopy(n)
        c['title']=f"{d['tag']} · {c['article']} · Ir {d['trip']} А · tr {n['tr_s']} с"
        c['source']=(f"Опыт {option['stamp'][:12]}. Исходный паспорт и прежние значения — в редакции основания. "
                     "Сохранены кратности Isd и Ii. Допуски, тепловую память и совместимость подтвердить по РЭ.")
    list(linked(item,changes))
    return item


def preserve(before,after,owner):
    old=before.get('dial_log',[])
    log=after.get('dial_log',[])
    ensure(log[:len(old)]==old,'Удалено основание проверки уставок')
    if len(log)>len(old):
        ensure(owner and len(log)==len(old)+1,'Параметры защит выбирает владелец')
        rec=log[-1]
        ensure(rec['parent_digest']==digest(before) and rec['approval'] is False and
               rec['result_digest']==digest({k:v for k,v in after.items() if k!='dial_log'}),
               'Изменились границы опыта уставок')
        intended=patch(before,rec['option'])
        from .panel_project import record_impact
        record_impact(before,intended,rec['parent'],rec['note'])
        ensure(dict(intended,dial_log=log)==after,'Изменения вне выбранной конфигурации')
    current={}
    for rec in log:
        for q in rec['option']['changes']:current[q['id']]=q
    list(linked(after,list(current.values())))


def select(name,parent,impact,build,stamp,owner,evidence,note,*,authority=None):
    from .panel_authority import OWNER
    from .panel_project import base,record_impact,write
    from .panel import compiled,engine_hash
    from .panel_rules import join
    ensure(authority is OWNER,'Нужно решение владельца вне MCP')
    for text in (owner,evidence,note):string(text,1000)
    old,tag,_=base(name,parent,note,impact)
    b=compiled(name,build_id=build)
    ensure(b['revision']==parent and b['engine']==engine_hash(),'Нужна актуальная сборка поиска уставок')
    options=[q for q in proposals(b['results']) if q['stamp']==stamp]
    ensure(len(options)==1,'Нет единственного рассчитанного варианта с таким отпечатком')
    q=options[0]
    trial=patch(old,q)
    change=record_impact(old,trial,parent,note)
    ensure(set(change['changed'])=={'duties.'+x['duty']for x in q['changes']}|
           {'resources.'+x['card']for x in q['changes']},'Состав изменённых элементов не совпал')
    receipt=dict(owner=owner,evidence=evidence,note=note,time=now(),approval=False,build=build,
                 parent=parent,parent_digest=digest(old),fingerprint=tag['fingerprint'],
                 engine=b['engine'],option=q,
                 result_digest=digest({k:v for k,v in trial.items()if k!='dial_log'}))
    trial.setdefault('dial_log',[]).append(receipt)
    join(trial)
    return write(name,parent,trial,note,authority=OWNER,dials=receipt,
                 approval=False,requires_build=True,manufacturing=False)


def recheck(it,totals,results):
    from .panel_pickup_search import loads
    from .panel_breaker import timing_label
    trial=it['dial_log'][-1]['option']
    gear={d['id']:d for d in results['network']['devices']}
    meta=results['sized_meta']
    checks=[]
    for x in trial['changes']:
        tag=x['label']
        dev=gear.get(x['id'],{})
        val=x['next']
        i=meta['refs'].index(tag) if meta['refs'].count(tag)==1 else None
        ok=(i is not None and dev.get('settings')==val and dev.get('candidate')==x['article']
            and dev.get('delay')==timing_label(val)
            and dev.get('trip')==meta['limits'][i]==val['trip_a']
            and dev.get('neutral')==meta['neutral'][i]==val['neutral_a'])
        checks.append(dict(x,emitted=ok))
    y=next(x for x in trial['changes'] if x['id']==trial['leaf'])
    families={q['family']for q in results['sized_summary']if q['base']}
    actual=loads(results['sized_electrical'],meta['refs'].index(y['label']),families,y['previous'],y['next'])
    same=actual==trial['loads']
    observed=points(results)
    prior=trial['prior']
    key=lambda r:(r['up'],r['down'],r['network'],r['point_index'])
    lookup={key(q):q for q in prior}
    for row in observed:
        prev=lookup.get(key(row),{})
        row.update(before_ms=prev.get('delta_ms'),same_load=prev.get('background_a')==row['background_a'])
    comparable=(len(observed)==len(prior)==len({key(q)for q in observed})>0 and
                all(q['same_load']for q in observed))
    valid=all(q['emitted']for q in checks)
    results['dial_check']=dict(stamp=trial['stamp'],settings=checks,loads=actual,
        points=observed,comparison=comparable,unchanged=same,emitted=valid,
        remaining=[k for k in trial['remaining'] if k!='authorization'],approval=False)
    totals['dial_check']=dict(changed=len(checks),emitted=valid,comparison=comparable,unchanged=same,
        added=sum(r['added']for r in actual),exceeded=sum(r['exceeded']for r in actual),
        nonpositive=sum((q['delta_ms']or 0)<=0 for q in observed),points=len(observed),approval=False)
    totals['release']['manufacturing']=False
    if not valid:
        totals['passed']=False
        totals['release'].update(model_tests_passed=False,decision='failed')
