"""Observed changes to implementation, scoped to a single unchanged failure."""
from collections import Counter, defaultdict


def inventory(data):
    # Stable against regenerated drawing ids and incidental terminal numbering.
    members=defaultdict(Counter)
    for r in data.get('wire_contacts',()):
        members[r['output']]['contact',r.get('branch'),r.get('drive'),r.get('kind'),r.get('supply')]+=1
    for b in data.get('bodies',()):
        members[b['driver']]['device',b.get('candidate'),b.get('capacity'),b.get('domain'),b.get('group')]+=1
    for cell in data.get('cell_plan',()):
        members[cell['signal']]['storage',cell.get('kind'),cell.get('edge'),cell.get('supply')]+=1
        members[cell['signal']]['time',cell.get('ms')]+=1
    for r in data.get('circuits',()):
        members[r['signal']]['source',r.get('supply'),r.get('source')]+=1
    return members


def change(prior,active,hint,fields):
    """Report observable implementation differences, without claiming equivalent graphs."""
    influenced=set()
    if hint:
        for k in ('inspection','targets','direct','sources','shared'):
            influenced.update(hint.get(k,()))
    altered={k for k in set(prior)|set(active) if prior.get(k,{})!=active.get(k,{})}
    selected=influenced&altered
    roles=defaultdict(list)
    for name in sorted(selected):
        before=prior.get(name,Counter())
        after=active.get(name,Counter())
        for part in sorted({k[0]for k in (before-after)+(after-before)}):
            roles[part].append(name)
    return dict(observed=sorted(altered),causal_candidates=sorted(selected),affected=dict(roles),
        edits=fields,physical_approval=False)


def classify(hint,idx,row):
    target=idx.get('target')
    why=None
    evidence=row.get('mechanism') or {}
    roles=set(evidence.get('affected',{}))
    if not target:why='Не задан конкретный отказ'
    elif not hint:why='Цель не обнаружена в исходных испытаниях'
    elif row['state']!='computed':why=row.get('reason') or 'Нет второго расчёта'
    elif target in row.get('changed_test',()):why='Изменено испытание'
    elif target in row.get('unobserved',()):why='Нет наблюдения цели после замены'
    elif not roles:why='Нет различий в проверяемых аппаратах и контактах по этой причине'
    elif roles=={'time'}:why='Изменилась только выдержка'
    elif not row.get('wiring_changed'):why='Перекоммутация и замена исполнительных аппаратов не подтверждены'
    return dict(variant=row['id'],target=target,attempted=why is None,reason=why,
                recovered=target in row.get('recovered',()) if target and row['state']=='computed' else None,
                remaining=len(row.get('new',[])),observations=sorted(roles),
                can_review=bool(why is None and row.get('eligible')),physical_approval=False)


def collect(index):
    hint=index.get('guidance')
    trials=[]
    for row in index['choices']:
        row['principle']=classify(hint,index,row)
        trials.append(row['principle'])
    tried=[r['variant']for r in trials if r['attempted']]
    pending=[r['variant']for r in trials if r['attempted'] and not r['can_review']]
    return dict(target=index.get('target'),attempts=tried,blocked=pending,physical_approval=False,
        rule='P51',same_engine=True,summary='Сравнение состава контактов, исполнительных узлов и питания по причине отказа.',
        reason=None if tried else (hint or {}).get('action') or 'Требуется исходное расхождение и изменённый принцип.')
