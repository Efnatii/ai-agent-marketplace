"""Causal two-future diagnostic. Both experiments have the very same past.

No modification of the baseline or of its independent expectations. The added
inhibiting edge is a hypothetical stimulus. Its requested instantaneous effect
must never silently become timing policy for the published design.
"""
from .common import ensure
from . import formula as F


def split(m,q):
    ensure(q.get('use','diagnostic')=='diagnostic','Будущая команда служит диагностике')
    t,dt=q['at_ms'],q['shift_ms']
    a,b=q['input'],q['second']
    ensure(t>0 and dt>0 and a!=b and b in m['inputs'],'Нужны два входа и положительный сдвиг')
    case=m['scenarios'][q['case']]
    stop=case.get('duration',max([x['t'] for x in case['steps']]+[x.get('until',x['t'])for x in case['expect']]))
    ensure(t+dt<=stop,'Второй фронт за пределом стендового опыта')
    # Do not cause a second update for the same timestamp, or replace a real event.
    events={e['t']:dict(e['set'])for e in case['steps']}
    for name in (a,b):
        ensure(m['inputs'][name]['kind']!='analog','Выберите дискретные команды')
        v=m['inputs'][name].get('default')
        for when,change in sorted(events.items()):
            if when<t and name in change:v=change[name]
        ensure(v is False,'Подтвердите снятую команду перед нажатием '+name)
    ensure(events.get(t,{}).get(a) is True,'Нужен исходный положительный фронт первой команды')
    ensure(not any((b in change and change[b] is not False) or (when==t+dt and b in change) or
        (a in change and change[a] is not True) for when,change in events.items() if t<=when<=t+dt),
        'Первая команда должна сохраняться, вторая должна оставаться свободной')
    events.setdefault(t+dt,{})[b]=True
    return dict(case,steps=[dict(t=k,set=change) for k,change in sorted(events.items())])


def observe(q,m,d):
    from .panel_sequence import simulate
    from .panel_wired import Compiled
    from .panel_casefile import level
    from .panel_loop import generated
    import z3
    t,dt=q['at_ms'],q['shift_ms']
    end=t+dt
    cmd=q['output']
    trial=split(m,q)
    if 'field'in trial:
        ensure(not {q['input'],q['second']}&generated(m),'Нельзя задавать состояние механической обратной связи')
    initial=next((x for x in d.get('scenarios',[]) if x['id']==q['case']),None)
    if not initial:return None,dict(missing=['execution'])
    ctrl={k:d[k] for k in ('receivers','contacts','actions')}
    if 'supply_map'in d:ctrl['_compiled']=Compiled(m,d)
    alternate=simulate(m,ctrl,trial)
    forced=level(d,cmd,q['case'],t)
    cancel=F.parse(q['unless']) if 'unless'in q else None
    def inspect(run):
        state=dict.fromkeys((*m['logic'],*m['inputs']),False)
        prefix=[];changes=[];exempt=False
        before=None
        for row in run['trace']:
            when=row['t']
            if when>end:break
            if when>=t and before is None:before=bool(state[cmd])
            state.update(row['delta'])
            if when<end and row['delta']:prefix.append((when,row['delta']))
            if when>=t:
                if cancel and F.ref(cancel,state):exempt=True
                if cmd in row['delta']:changes.append(dict(t=when,value=bool(state[cmd])))
        return prefix,dict(was=before,at_competitor=bool(state[cmd]),edges=changes,exempt=exempt)
    seq,nom=inspect(initial)
    second,other=inspect(alternate)
    same=seq==second
    actual=any(e['t']==t and e['value']for e in nom['edges'])
    spec=dict(case=q['case'],input=q['input'],second=q['second'],output=cmd,at_ms=t,shift_ms=dt,
        end_ms=end,forced=forced,base=nom,alternate=other,same_prefix=same,unless=q.get('unless'),
        min_exclusive_ms=q['min_exclusive_ms'],simulated='compiled' if '_compiled'in ctrl else 'logic',
        scope='Диагностическая гипотеза. Требовать включение в момент запроса, затем немедленный запрет при втором нажатии. До запроса выход выключен. Условие о будущем нажатии не добавляется в проект.')
    if not same or any(x['uncertain'] or not x.get('equivalents') for x in (initial,alternate)):
        return None,dict(spec,reason='Не установлена тождественность предыстории или исполнения')
    if not actual or forced is not True or nom['was'] or other['exempt']:
        return None,dict(spec,reason='Нет обязательного нового пуска или действует исключение')
    solver=z3.Solver()
    finish=z3.Real('first_pulse_end')
    solver.assert_and_track(finish>t+q['min_exclusive_ms'],'duration')
    solver.assert_and_track(finish<=end,'inhibit')
    outcome=solver.check()
    spec.update(fit=str(outcome),conflict=sorted(str(x)for x in solver.unsat_core())if outcome==z3.unsat else [],
        earliest_conflict=end,actual_inhibited=not other['at_competitor'])
    first_off=next((e['t']for e in other['edges'] if e['t']>t and not e['value']),None)
    spec['pulse_at_inhibit_ms']=first_off-t if first_off is not None else None
    if outcome==z3.unsat or other['at_competitor'] or (first_off is not None and first_off-t<=q['min_exclusive_ms']):
        return False,spec
    return (True if outcome==z3.sat else None),spec
