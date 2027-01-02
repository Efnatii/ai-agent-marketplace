"""An interval instrument with one start input cannot observe two triggers.

Give the instrument a real release contact. Its gate contains a normally
open pole of the added latch R. R picks up on a powered release and drops
on denial during a press. The stable-state invariant allows a retained
press or a powered release, never an idle self-start. The proof does not
assert timing for a moving armature or a bouncing button.
"""
import z3
from . import formal,formula as F
from .common import digest,ensure
from .panel_control import body,query


def proof(before,arm,after,key,permission=None):
    """Prove equivalence of start edges and resets by induction over levels."""
    names=F.names(body('source',before))
    env={k:z3.Bool(k) for k in sorted(names)}
    armed,last,high=z3.FreshBool(),z3.FreshBool(),z3.FreshBool()
    def inv(r,release,active):
        return z3.And(r==z3.Or(release,active),z3.Not(z3.And(release,active)))
    initial=z3.simplify(inv(False,False,False))
    ensure(z3.is_true(initial),'Ошибочное начальное состояние контакта взвода')
    powered=env[before['supply']]
    request=formal.expr(F.parse(before['expr']),env)
    cancel=formal.expr(F.parse(before['reset']),env)
    pulse=z3.And(last,formal.expr(body('source',before),env))
    for name,rule in (permission or {}).items():
        ensure(rule.get('behavior')=='comb' and rule.get('supply')==before['supply']
               and rule.get('domain')==before['domain'] and name not in env and name!=key,
               'Цепь допуска должна работать от своего источника')
        env[name]=formal.expr(body(name,rule),env)
    retained=z3.And(env[arm['supply']],armed,z3.Not(formal.expr(F.parse(arm['reset']),env)))
    relay=z3.Or(retained,formal.expr(body(key,arm),env))
    controlled={**env,key:relay}
    start=formal.expr(body('instrument',after),controlled)
    reset=formal.expr(F.parse(after['reset']),controlled)
    release=z3.And(powered,z3.Not(request))
    # Include both reset release with a held key and an instrument which
    # starts on restoration of power. Neither may create an extra edge.
    good=z3.And(inv(relay,release,start),pulse==z3.And(start,z3.Not(high)),
                reset==cancel,z3.Not(z3.And(start,reset)),
                z3.Not(z3.And(start,z3.Not(powered))))
    bad=z3.And(inv(armed,last,high),z3.Not(good))
    status,witness=query(bad,dict(env,_armed=armed,_released=last,_high=high))
    same=all(before.get(k)==after.get(k) for k in
             ('supply','domain','expr','reset','release_ms','target','strategy','behavior','admit','refs'))
    return dict(inductive=status=='unsat' and same,solver=status,counterexample=witness,
                initial=False,parameters_unchanged=same,signals=sorted(names),
                physical_approval=False)


def prepare(data,modules,owners,settings):
    """Transform only real timed, resettable commands. Preserve target & width."""
    logic=data['logic']
    changes=[]
    separate={n for group in settings.get('separate',()) for n in group}
    factor='interval_permit' in settings.get('synthesis',{}).get('technology',())
    for name,source in sorted(list(logic.items())):
        if (name in separate or source.get('behavior')!='hold' or not source.get('release_ms')
            or not source.get('supply') or not source.get('reset') or 'intent' in source
            or source.get('group') or source.get('domain')=='DRY'):continue
        request=source['expr']
        reset='('+source['reset']+')'
        admit=source.get('required')
        if admit:reset+=' | ~('+admit+')'
        key='RTA_'+digest([source,name])[:12].upper()
        ensure(key not in logic and key not in data['inputs'],'Повтор имени пусковой группы')
        # A powered permissive can serve the holding path and the isolated
        # timer input through different poles. Keep the full independent
        # reset circuit and its priority. Do not combine different outputs.
        term={}
        if factor and admit:
            expr='('+admit+') & ~('+source['reset']+')'
            try:signals=F.names(F.parse(expr))
            except ValueError:signals=set()
            if len(signals)>=5 and not signals.intersection(separate):
                admit='RTP_'+key[4:]
                ensure(admit not in logic and admit not in data['inputs'],'Повтор имени допуска')
                term[admit]=dict(role='permit',supply=source['supply'],domain=source['domain'],
                    title='Допуск таймера · '+source['title'][:65],expr=expr,behavior='comb',
                    critical=bool(source.get('critical')),refs=list(source['refs']))
                reset='~'+admit
        arm=dict(role='state',supply=source['supply'],domain=source['domain'],behavior='latch',
                 expr='~('+request+')',reset='('+request+') & ('+reset+')',
                 critical=bool(source.get('critical')),refs=list(source['refs']),
                 title='Взвод таймера · '+source['title'][:65])
        modified=dict(source,required=('('+admit+') & ' if admit else '')+key)
        try:
            body(key,arm)
            body(name,modified)
        except ValueError:continue
        passed=proof(source,arm,modified,key,term)
        ensure(passed['inductive'],'Изменена последовательность срабатывания '+name)
        owner=owners['logic.'+name][0]
        for label,spec in {**term,key:arm}.items():
            logic[label]=spec
            owners['logic.'+label]=[owner]
            modules[owner]['functions']=sorted([*modules[owner]['functions'],label])
        logic[name]=modified
        changes.append(dict(signal=name,ready=key,before=source,after=modified,
                           release=arm,permission=term,proof=passed,scope='stable_transitions',approval=False))
    return changes
