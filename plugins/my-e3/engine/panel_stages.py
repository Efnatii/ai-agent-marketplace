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


def insert(module, target, known, mod, stages, original=None, prior=None):
    pending=uses(mod) & set(stages)
    required=set()
    attrs={k:target[k]for k in ('domain','supply','critical')if k in target}
    by_label={}
    for label, spec in stages.items():
        sig(label)
        ensure(label not in known,'Имя промежуточного условия уже используется '+label)
        fields(spec,('title','expr'),('behavior','delay_ms','reset','timing_like'))
        behavior=spec.get('behavior','comb')
        ensure(behavior in ('comb','ton','tof','qualify','hold'),'Задайте условие, удержание или проверку длительности')
        inherited=by_label[label]=dict(attrs)
        if 'timing_like' in spec:
            # At a passive merge, a second timer may reuse the declared
            # domain of one *existing* branch. No source, contact, timer
            # mode or interlock of the original circuit is writable here.
            key=spec['timing_like']
            ensure(isinstance(key,str) and original and prior and key in prior
                   and key in module.get('logic',{}) and key in uses(original)
                   and key in uses(mod) and original.get('domain')=='DRY'
                   and not original.get('supply') and behavior in ('ton','tof'),
                   'Требуется исходная ветвь времени этого пассивного узла')
            peer=prior[key]
            ensure(peer.get('behavior')==behavior and peer.get('supply') and peer['domain']!='DRY'
                   and set(peer['refs']).issubset(original['refs']),
                   'Недопустимый источник или назначение выдержки')
            inherited.update(domain=peer['domain'],supply=peer['supply'],
                critical=bool(peer.get('critical') or target.get('critical')))
        if behavior!='comb':
            ensure(inherited.get('supply') and inherited['domain']!='DRY','Для выдержки нужен определённый источник питания')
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
        rule={k:v for k,v in spec.items() if k!='timing_like'}
        module['logic'][label]=dict({'behavior':'comb'},**rule,**by_label[label],role='permit',refs=list(target['refs']))
        known.add(label)


def insert_buffer(item,key,cfg):
    """Emit two formal signal conditions. The compiler allocates the real contacts.

    The first drives exactly one consumer. The second fans out. Neither
    condition changes the observation, feedback mapping, tests, or power source.
    """
    import re
    fields(cfg,('refs','input_buffer'))
    stages=cfg['input_buffer']
    fields(stages,('single','fanout'))
    one,many=stages['single'],stages['fanout']
    sig(one);sig(many)
    modules=item['modules']
    sources=[m for m in modules if key in m.get('inputs',{})]
    ensure(len(sources)==1,'Укажите единственного владельца источника '+key)
    owner=sources[0]
    q=owner['inputs'][key]
    ensure(q.get('kind')=='feedback' and q.get('contact_resource') and q.get('feedback_supply'),
           'Нужны контакт обратной связи и объявленное питание')
    ensure(type(cfg['refs'])is list and sorted(cfg['refs'])==sorted(q['refs']),'Нельзя менять основание входа')
    supply=q['feedback_supply']
    feeds=[m['inputs'][supply]for m in modules if supply in m.get('inputs',{})]
    ensure(feeds and all(r['kind']=='supply' and r.get('domain')==feeds[0].get('domain') for r in feeds),
           'Неоднозначное питание повторителя')
    known={n for m in modules for kind in ('logic','inputs') for n in m.get(kind,{})}
    ensure(one!=many and not ({one,many}&known),'Требуются два новых имени условий')
    touched=[]
    token=re.compile(r'\b'+re.escape(key)+r'\b')
    for m in modules:
        for name,rule in m.get('logic',{}).items():
            if key not in uses(rule):continue
            for field in ('expr','admit','reset'):
                if field in rule:
                    changed=token.sub(many,rule[field])
                    parse(changed)
                    rule[field]=changed
            touched.append(name)
    ensure(len(touched)>1,'Вход не разветвляется в формулах. Дополнительная ступень не обоснована')
    for name,value,role in [(one,key,'Развязка входа'),(many,one,'Повтор состояния')]:
        owner.setdefault('logic',{})[name]=dict(expr=value,behavior='comb',domain=feeds[0]['domain'],
            role='monitor',supply=supply,critical=True,refs=list(q['refs']),title=role+' '+key)
    return touched


def assess(item,base,spec,change):
    """Reject an observed regression in a new predicate before electrical allocation.

    Only sample instants which already passed, with explicit initial conditions,
    identical exogenous inputs and no simulated plant. Missing evidence never
    approves a trial. The full physical calculation remains mandatory otherwise.
    """
    from .panel_sequence import Runtime,val
    from .panel_events import prepare
    from .panel_rules import join
    from .panel_regime import project
    model=project(item,join(item))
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
