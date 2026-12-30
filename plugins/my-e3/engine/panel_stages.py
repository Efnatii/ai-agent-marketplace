"""Formal auxiliary conditions owned by a function, before electrical synthesis."""
from .common import ensure, fields
from .formula import names, parse
from .panel_rules import sig


def uses(rule):
    out=set()
    for name in ('expr','reset','admit'):
        if name in rule:
            out.update(names(parse(rule[name])))
    return out


def insert(module, target, known, mod, stages):
    pending=uses(mod) & set(stages)
    required=set()
    for label, spec in stages.items():
        sig(label)
        ensure(label not in known,'Имя промежуточного условия уже используется '+label)
        fields(spec,('title','expr'),('behavior','delay_ms','reset'))
        behavior=spec.get('behavior','comb')
        ensure(behavior in ('comb','ton','tof','qualify','hold'),'Задайте условие, удержание или проверку длительности')
        if behavior!='comb':
            ensure(target.get('supply') and target['domain']!='DRY','Для выдержки нужен определённый источник питания')
        if behavior in ('qualify','hold'):
            ensure(spec.get('reset'),'Для удержания требуется явная отмена')
        else:
            ensure('reset' not in spec,'Сброс допустим только при удержании или контроле длительности')
    # Keep only an explicit, fully reachable DAG. join rejects any cycle.
    while pending:
        label=pending.pop()
        required.add(label)
        pending.update((uses(stages[label]) & set(stages))-required)
    ensure(required==set(stages),'Неиспользуемые промежуточные условия '+', '.join(sorted(set(stages)-required)))
    for label,spec in stages.items():
        attrs={k:target[k]for k in ('domain','supply','critical')if k in target}
        module['logic'][label]=dict({'behavior':'comb'},**spec,**attrs,role='permit',refs=list(target['refs']))
        known.add(label)


def assess(item,base,spec,change):
    """Reject an observed regression in a new predicate before electrical allocation.

    Only sample instants which already passed, with explicit initial conditions,
    identical exogenous inputs and no simulated plant. Missing evidence never
    approves a trial. The full physical calculation remains mandatory otherwise.
    """
    from .panel_sequence import Runtime,val
    from .panel_events import prepare
    from .panel_rules import join
    model=join(item)
    affected={n.split('.',1)[1] for n in change['changed']+change['dependent'] if n.startswith('logic.')}
    touched=set(spec['logic'])
    aux={s for rule in spec['logic'].values() for s in rule.get('stages',{})}
    traced=aux|touched
    for label in list(traced):
        traced.update(uses(model['logic'][label]))
    previous={r['id']:r for r in base.get('scenarios',[])}
    ctrl={'contacts':(), 'receivers':()}
    stats=dict(checked=0,open=0,lost=0,examples=[],
        scope='Логика на ранее пройденных контрольных точках с заданными входами. Без подбора аппаратов и проверки исполнения.')
    unspecified={s for s,q in model['inputs'].items() if 'default' not in q}
    for case_id,case in sorted(model['scenarios'].items()):
        prior=previous.get(case_id)
        if not prior:continue
        probes={}
        for q in prior['checks']:
            if q['passed'] and set(q['state']) & affected:
                probes.setdefault(q['t'],[]).append(q)
        if not probes:continue
        if 'field' in case or prior.get('uncertain') or not prior.get('equivalents'):
            stats['open']+=1
            continue
        inputs,analog=prepare(model,case['steps'])
        if unspecified-inputs.get(0,{}).keys() or any(r['uncertain'] for r in analog):
            stats['open']+=1
            continue
        stats['checked']+=1
        clock=Runtime(model,ctrl,False)
        finish=max(probes)
        times={0,*probes,*(t for t in inputs if t<=finish)}
        events=[]
        witnessed=False
        while times:
            instant=min(times)
            times.remove(instant)
            update=clock.sample(instant,inputs.get(instant,{}))
            times.update(t for t in clock.wakes if instant<t<=finish)
            if instant:
                events.extend(dict(t=instant,name=k,value=update[k])for k in sorted(traced & update.keys()))
                events=events[-12:]
            for check in probes.get(instant,()):
                if val(check['expr'],clock.context):continue
                if not witnessed:
                    stats['lost']+=1
                    witnessed=True
                    if len(stats['examples'])<4:
                        stats['examples'].append(dict(case=case_id,t=instant,expr=check['expr'],
                           before=check['state'],after={s:clock.context[s] for s in check['state']},
                           events=list(events),refs=case['refs']))
                break
            if witnessed:break
    return stats
