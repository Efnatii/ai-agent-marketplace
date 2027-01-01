"""Explain selected clauses without changing their result or the owner's scope."""
from collections import Counter, defaultdict
from .panel_service_ports import OUTSIDE

FIELDS = {
    'address':'адрес', 'on_break':'обрыв', 'on_stale':'потеря данных',
    'register':'регистр', 'value':'значение', 'normal':'уровень в норме',
    'origin':'отправитель', 'sink':'получатель', 'quality':'качество данных',
    'source':'источник значения', 'numeric_transmission':'передача числа',
    'conversion':'преобразование', 'watchdog_ms':'период контроля, мс',
    'mapping':'направление сигнала', 'unknown_interface':'граница',
    'multiple_profiles':'однозначный профиль', 'energized':'включение',
    'inrush':'пусковой ток', 'rating':'допустимая нагрузка',
    'supply':'источник питания', 'consumer_supply':'питание нагрузки'
}


def labels(values):
    return ', '.join(FIELDS.get(v,v) for v in sorted(set(values)))


def explain(test, ports):
    """An unobserved action, a deferred attribute and a proved error differ."""
    kind=test.get('kind')
    value=test.get('passed')
    result=test.get('result') or {}
    missing=result.get('missing') or []
    if isinstance(missing,str):missing=[missing]
    if test.get('retired'):return 'retired','Основание изменилось',[]
    if value is True:return 'matched','',[]
    state='different' if value is False else 'pending'
    reason=''
    deferred=[]
    if kind=='port_profile':
        fields=set(missing)
        for row in ports:
            fields.update(row['missing'])
            fields.update(row['outside'])
        deferred=sorted(fields & OUTSIDE)
        required=sorted(fields-OUTSIDE)
        # A projected profile is complete only with an actual rated observation
        # for every point. Nothing here confirms an external contact or its rating.
        complete=(ports and len(ports)==len(result.get('points',())) and
                  all(row.get('constant_normal') is True for row in ports))
        if state=='pending' and deferred and not required and complete:
            state,reason='deferred','Уровень в норме совпал'
        elif required:reason=labels(required)
        elif any(row.get('constant_normal') is False for row in ports):
            reason='Уровень менялся или отличается от заданного'
        elif deferred:reason='Нет полного наблюдения уровня в норме'
    elif kind=='mount_span':
        pack=result.get('packing') or {}
        if pack.get('fit') is False and (pack.get('shortage_lower_mm') or 0)>0:
            reason='На заданных рейках не хватает минимум '+str(pack['shortage_lower_mm']).replace('.',',')+' мм'
        elif result.get('unknown'):reason='Нет габарита · '+labels(result['unknown'])
        else:reason=pack.get('reason') or ''
    elif kind in ('input_terminals','feed_load'):
        rows=result.get('assignments',())
        if kind=='feed_load':
            issues={field for row in rows for field in (row.get('load') or {}).get('missing',())}
            reason=labels(issues)
        elif value is False:
            count=sum(not row.get('pins') or not all(row['pins']) for row in rows)
            if count:reason='Групп без номеров выводов · '+str(count)
        elif any((x.get('catalogue') or {}).get('site_checked') is False for x in rows):
            reason='Сверить маркировку контактных блоков на аппарате'
        if not reason and not rows:reason='Не найдена контактная группа'
    elif kind=='pickup':
        reason=' · '.join(label+' '+str(result[k]) for k,label in (
            ('missing_current','Без рабочего тока'),('missing_peak','без пускового тока'),
            ('unseen','без включения')) if result.get(k))
    elif kind=='function_trace':
        if result.get('pending'):
            reason='Связанных правок для сверки · '+str(len(result['pending']))
            if value is None:state='revision'
        elif missing==['energized'] and value is None:
            state,reason='unseen','На выбранном интервале не включался'
        elif missing:reason=labels(missing)
    elif kind=='boundary' and result.get('state')=='pending':
        reason='Нет подтверждения от смежной системы'
    if not reason:reason=result.get('message') or ('Расчёт расходится с условием' if value is False else 'Нужны исходные данные')
    return state,reason,deferred


def project(data):
    """Keep one row per test ID, even when a signal occurs on many ports."""
    ports=defaultdict(list)
    for row in data.get('service_ports',{}).get('rows',()):ports[row['test']].append(row)
    rows=[]
    for check in data.get('contract_results',()):
        state,reason,deferred=explain(check,ports.get(check['id'],()))
        row={k:check.get(k) for k in ('id','ref','title','kind','use','passed','retired')}
        rows.append(dict(row,disposition=state,reason=reason,deferred=deferred,outside_label=labels(deferred)))
    counts=Counter(r['disposition'] for r in rows)
    return dict(rows=rows,counts=dict(sorted(counts.items())),approval=False)
