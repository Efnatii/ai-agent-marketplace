"""Bind a power-loss experiment to a scoped owner decision.

This local action accepts only an already compiled hypothesis. It cannot
declare tests passed or edit implementation data. Its interruption probes
continue to run against the newly selected contacts of each future build.
"""
from .common import digest,ensure,string,now

CLAUSES=('supply','domain','admit','required','reset','role','behavior','target','release_ms')


def signature(item,signals):
    table={n:q for m in item['modules']for n,q in m.get('logic',{}).items()}
    ensure(set(signals)<=table.keys(),'Исчезло условие резервирования команды')
    return digest([(n,{k:table[n][k]for k in CLAUSES if k in table[n]})for n in sorted(signals)])


def preserve(before,after,owner):
    old=before.get('reservation_log',[])
    rows=after.get('reservation_log',[])
    if not old and not rows:return
    ensure(isinstance(rows,list) and rows[:len(old)]==old,'Изменилась история питания памяти')
    seen=set()
    if rows!=old:
        ensure(owner and len(rows)==len(old)+1,'Питание удержания меняет владелец')
        receipt=rows[-1]
        ensure(receipt['parent_digest']==digest(before) and receipt['approval'] is False,
               'Опыт не соответствует исходной редакции')
        ensure(receipt['result_digest']==digest({k:v for k,v in after.items() if k!='reservation_log'}),
               'Опыт содержит посторонние изменения')
    for receipt in rows:
        names=receipt['signals']
        ensure(not seen.intersection(names),'Пересекающиеся решения о питании')
        seen.update(names)
        ensure(receipt['clauses']==signature(after,names),
               'Изменено питание, разрешение или сброс зарезервированной команды')


def validate_trial(plan,row):
    test=row.get('retention_test') or {}
    ensure(row.get('state')=='computed' and test.get('valid') is True and not row.get('lost')
           and not row.get('new') and not row.get('unobserved') and not row.get('changed_test')
           and set(row['blocked_by'])<={'supply_review','criteria'},'У варианта есть новые потери или нет проверки')
    ensure(plan['recovered'] and set(plan['recovered'])<=set(test['retained']),'Нет восстановления команды')
    ensure(plan['cases'] and all(x['matches'] is True for x in plan['cases']),
           'Есть расхождения в опытах удержания')
    expected={(x['id'],x['signal'],x['cancel'],tuple(x['times']))for x in plan['interrupt']}
    observed={(x['id'],x['signal'],x['cancel'],tuple(x['times']))for x in test['tests']
              if x.get('passed') is True and x.get('aligned') is True and x['observed']==[1,0,0,0,0]}
    cross={(n,key) for n in plan['signals']for key in plan['independent_stops']}
    ensure(cross and expected==observed and len(expected)==len(test['tests']) and
           cross=={(n,key)for _,n,key,_ in expected},'Для каждой команды нужен опыт с каждой кнопкой останова')
    return test


def select(name,parent,impact,build,variant,stamp,owner,evidence,note,*,authority=None):
    """Select a studied functional change for a fresh build. Never release it."""
    from .panel_authority import OWNER
    from .panel_project import base,record_impact,write
    from .panel_campaign import prepare,project,stamp as identify
    from .panel import compiled,engine_hash
    ensure(authority is OWNER,'Решение владельца принимается отдельно от MCP')
    for text in (owner,evidence,note):string(text,1000)
    old,tag,_=base(name,parent,note,impact)
    b=compiled(name,build_id=build)
    ensure(b['engine']==engine_hash() and b['revision']==parent,'Нужна актуальная сборка вариантов')
    spec=next((x for x in old.get('study',{}).get('options',[]) if x['id']==variant),{})
    ensure('retention' in spec,'Нужен вариант удержания')
    chosen=project(b,variant)
    row=chosen['trial']
    ensure(stamp==row['stamp'],'Не совпадает отпечаток варианта')
    source=b['results']
    plan=next((q for q in source['retention_study']if q['hypothesis']==spec['retention']),None)
    ensure(plan is not None,'Вариант не относится к этой сборке')
    test=validate_trial(plan,row)
    draft=prepare(old,spec,source)
    ensure(identify(draft)==stamp,'Отпечаток формальной модели изменился')
    change=record_impact(old,draft,parent,note)
    ensure(set(change['changed'])=={'logic.'+k for k in plan['signals']} and
           all(set(v)<={'admit','domain','reset','supply'} for v in change['field_changes'].values()),
           'Опыт затрагивает дополнительные функции')
    entry=dict(owner=owner,evidence=evidence,note=note,time=now(),approval=False,build=build,
               parent=parent,parent_digest=digest(old),fingerprint=tag['fingerprint'],variant=variant,
               hypothesis=spec['retention'],variant_identity=chosen['identity'],stamp=stamp,
               trial=digest(test),original=plan['original'],supply=plan['supply'],signals=plan['signals'],
               clauses=signature(draft,plan['signals']),interrupt=plan['interrupt'],recovered=plan['recovered'],
               result_digest=digest({k:v for k,v in draft.items()if k!='reservation_log'}))
    draft.setdefault('reservation_log',[]).append(entry)
    return write(name,parent,draft,note,authority=OWNER,reservation=entry,approval=False,
                 requires_build=True,manufacturing=False)


def recheck(it,totals,results):
    from .panel_retention import physical_check
    from .panel_rules import join
    model=join(it)
    runs=[]
    for receipt in it['reservation_log']:
        valid=receipt['clauses']==signature(it,receipt['signals'])
        test=physical_check(model,results,receipt,it['contracts'])
        runs.append(dict(basis=receipt['variant_identity'],signals=receipt['signals'],
                         pickup=receipt['original'],hold=receipt['supply'],clauses_match=valid,
                         passed=valid and test['valid'],evidence=test))
    results['reservation_probes']=runs
    totals['reservation_probes']=dict(valid=all(q['passed']for q in runs),
          checks=sum(len(q['evidence']['tests'])for q in runs),approval=False)
    if not totals['reservation_probes']['valid']:
        totals['passed']=False
        if 'release'in totals:totals['release'].update(model_tests_passed=False,decision='failed')
    if 'release'in totals:totals['release']['manufacturing']=False
