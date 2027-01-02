"""Stop repeated searches without suppressing independent engineering corrections."""
from .common import ensure
from . import storage as st
from .panel_retries import PASSIVE, different_options

NUMERIC={'seed','budget','focus',*PASSIVE}


def assess(change,settings,hints,stops,target=None):
    """Report a causal hypothesis before reserving a worker or writing a revision."""
    settings=set(settings)
    touched=set(change.get('changed',()))
    sources={x for x in touched if not x.startswith('settings.')}
    region=set(change.get('region',()))
    result=dict(target=target,changed=sorted(sources),policy=sorted(settings),
                region=sorted(region),blocked=False,reason='engineering',related=[],repeated=[])

    def stop(code,message):
        return dict(result,blocked=True,reason=code,message=message)

    def relevant(h):
        cone=set(h.get('direct',()))|set(h.get('shared',()))
        nodes=set(h.get('nodes',()))|{'logic.'+k for k in cone}|{'inputs.'+k for k in h.get('sources',())}
        return nodes,cone
    if target and target not in hints:
        return stop('missing_target','В этой сборке такой отказ не воспроизведён. Сверьте progress.retries.')
    chosen={target:hints[target]} if target else hints
    for name,row in chosen.items():
        nodes,cone=relevant(row)
        if sources&nodes or region&cone or (not sources and not region):
            result['related'].append(name)
    result['related'].sort()
    result['repeated']=sorted(set(result['related'])&set(stops))
    if target:
        h=hints[target]
        nodes,cone=relevant(h)
        result['inspect']=h.get('inspection',h.get('targets',[]))
        result['next_action']=h.get('action')
        fit=h.get('time_fit') or {}
        if h.get('assigned_outside') and not any(k.startswith(('duties.','resources.','measures.','modes.')) for k in sources):
            return stop('external_scope',h['action'])
        if h.get('fixed_banks') and not sources and settings<=NUMERIC:
            return stop('fixed_banks',h['action'])
        if sources:
            hit=sorted(sources&nodes)
            # Power, layout and load conditions are distinct from control paths.
            # They can affect all active contracts through the common plant.
            plant=[k for k in sources if k.startswith(('duties.','resources.','measures.','modes.'))]
            if not hit and not plant and nodes:
                return stop('unrelated_change','Для выбранного отказа не изменилось ни одно определяющее условие.')
            result['cause_inputs']=hit or sorted(plant)
            if h.get('category') in ('basis','boundary') and not (hit or plant):
                return stop('fixed_inputs',h['action'])
        elif region and cone and not region&cone and not change.get('policy'):
            return stop('unrelated_zone','В выбранном узле нет пути к указанному отказу.')
        elif (fit.get('including_spread')=='unsat' or fit.get('sampled_fit')=='unsat') and settings<=NUMERIC:
            return stop('interval',h['action'])
        elif not settings-set(PASSIVE):
            return stop('execution_only','Параметры исполнения не меняют условие отказа.')
        elif h.get('policy_can_affect') is False:
            return stop('unchanged_logic' if h.get('category')=='logic' else 'fixed_inputs',h['action'])
    if not sources and settings<=NUMERIC and result['repeated'] and settings-set(PASSIVE):
        return stop('two_failures','Два одинаковых отказа без продвижения. Измените причину либо задайте другую проверяемую цель.')
    if not sources:result['reason']='policy'
    return result


def check(name,parent,old,new,change,target=None):
    if target is not None:ensure(isinstance(target,str) and 0<len(target)<=256,'Дайте цель из progress.retries')
    controls=different_options(old,new,change['region'])
    from .panel_trial_guard import history,gate,goal
    if target or controls:
        tracked=history(name,old)
        verdict=gate(tracked,new,target,search=bool(controls))
        if verdict.get('blocked'):return verdict
        if goal(target):
            if not tracked:return dict(blocked=True,reason='initial',message='Сначала измерьте исходную модель.')
            return dict(verdict,reason='objective',policy=controls)
    # An authored change of formula is not a request to repeat a seed.
    if not target and (not controls or set(controls)-NUMERIC or not (set(controls)-set(PASSIVE)) or
                       any(not x.startswith('settings.') for x in change['changed'])):
        return assess(change,controls,{},set())
    from .panel import engine_hash
    from .panel_compare import stalled
    with st.opened(name) as db:
        row=db.execute('SELECT id FROM build WHERE rev=? AND engine=? ORDER BY id DESC LIMIT 1',
                       (parent,engine_hash())).fetchone()
        if not row:
            return dict(target=target,blocked=bool(target),reason='initial',
                        message='Нет исходной сборки этой редакции на текущем движке. Требуется контрольный расчёт.')
        b=st.build(db,build_id=row['id'],selective=True)
    hints={q['target']:q for q in b['results'].get('retry_options',[])}
    stops={q['id'] for q in stalled(name,b)['stops']} if hints and set(controls)<=NUMERIC else set()
    return dict(assess(change,controls,hints,stops,target),base=b['build'])
