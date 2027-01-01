"""Remove a hold only on an isolated study branch. Never edit a stored network."""
from collections import Counter, defaultdict

import networkx as nx

from .common import ensure, fields
from .formula import parse
from .panel_sequence import Runtime, val


def substitute(item, definitions):
    """Replace storage with a formal function of observable values.

    Keep P0, pickup permissives, supply and reset dominance. Recomputing a
    timer, an actuator or a safety memory is outside this experiment.
    """
    ensure(type(definitions) is dict and 0 < len(definitions) <= 8,
           'Укажите от одной до восьми функций для опыта без удержания')
    forms={s:q for m in item['modules'] for s,q in m.get('logic',{}).items()}
    for key,entry in definitions.items():
        fields(entry,('expr','refs'))
        ensure(key in forms,'Нет функции '+key)
        current=forms[key]
        ensure(current['role']=='state' and current.get('critical') is False and
               current.get('behavior') in ('hold','latch') and current.get('reset') and
               not {'intent','target','admit','pulse_ref','delay_ms','release_ms','strategy'}.intersection(current),
               'Для опыта нужна явно некритичная память без привода, времени и дополнительных условий приёма '+key)
        ensure(isinstance(entry['refs'],list) and entry['refs']==current['refs'],
               'Сохраните исходные основания '+key)
        ensure(all(key not in plan.get('timers',{}) for plan in [item['settings'],*item.get('regions',{}).values()]),
               'У функции уже закреплён таймер '+key)
        parse(entry['expr'])
        guarded='('+entry['expr']+') & ~('+current['reset']+')'
        parse(guarded)
        current.pop('reset')
        current.update(behavior='comb',expr=guarded)


def _replay(base, model, observed, changed, downstream, controls):
    """Compare two formal traces at the union of events, wakes and observation times."""
    from .panel_events import prepare
    case=base['scenarios'][observed['id']]
    if 'field' in case:return 'closed_loop',None
    if not observed.get('equivalents'):return 'non_equivalent',None
    scheduled,analog=prepare(base,case['steps'])
    if observed.get('uncertain') or any(r['uncertain'] for r in analog):return 'uncertain',None
    unspecified={k for k,q in base['inputs'].items() if 'default' not in q}
    if unspecified-scheduled.get(0,{}).keys():return 'undefined',None
    clocks=[Runtime(m,c,False) for m,c in zip((base,model),controls)]
    finish=observed['duration']
    wanted=defaultdict(list)
    for check in observed['checks']:
        if check['passed']:wanted[check['t']].append(check['expr'])
    continuous=[r for r in case['expect'] if 'until' in r]
    times={0,finish,*scheduled,*wanted,*(x['t'] for x in observed['trace'])}
    trace={row['t']:row['delta'] for row in observed['trace']}
    counts=Counter()
    refs={s:base['logic'][s] for s in changed}
    differences={}
    recent=[]
    lost=None
    while times:
        instant=min(times)
        times.remove(instant)
        stimulus=scheduled.get(instant,{})
        x,y=(clock.sample(instant,stimulus) for clock in clocks)
        if x!=trace.get(instant,{}):return 'replay_differs',None
        for clock in clocks:
            times.update(t for t in clock.wakes if instant<t<=finish)
        prior,trial=(clock.context for clock in clocks)
        counts['instants']+=1
        if instant:
            for k in sorted(x.keys()|y.keys()):
                if k in stimulus or k in changed|downstream:
                    recent.append(dict(t=instant,name=k,value=int(trial[k]),base=int(prior[k])))
            recent=recent[-12:]
        for k,r in refs.items():
            if k in x:counts['prior_edges']+=1
            if k in y:counts['candidate_edges']+=1
            if val(r['reset'],prior) and (k in x or k in y):
                counts['cancel_edges']+=1
            if r.get('supply') in x and not prior[r['supply']]:counts['supply_loss']+=1
        for group,keys in (('state',changed),('receiver',downstream)):
            differing=sorted(k for k in keys if prior[k]!=trial[k])
            if not differing:continue
            counts[group+'_differences']+=len(differing)
            if group not in differences:
                differences[group]=dict(case=case['id'],t=instant,role=group,signals=differing,
                   before={s:int(prior[s]) for s in differing},after={s:int(trial[s]) for s in differing},
                   refs=case['refs'],events=list(recent))
        formulas=set(wanted[instant])
        formulas.update(w['expr'] for w in continuous if w['t']<=instant<=w['until'] and val(w['expr'],prior))
        if not lost:
            for expr in sorted(formulas):
                if val(expr,trial):continue
                from .formula import names
                keys=sorted(names(parse(expr)))
                lost=dict(case=case['id'],t=instant,expr=expr,before={k:prior[k] for k in keys},
                          after={k:trial[k] for k in keys},events=list(recent),refs=case['refs'])
                break
    return None,dict(counts=counts,lost=lost,differences=differences)


def assess(original,item,raw,definitions):
    from .panel_rules import join
    from .panel_regime import project
    base,model=(project(x,join(x)) for x in (original,item))
    changed=set(definitions)
    graph=nx.DiGraph()
    graph.add_nodes_from(base['logic'])
    graph.add_edges_from(base['arcs']+model['arcs'])
    downstream=set().union(*(nx.descendants(graph,k) for k in changed))-changed
    controls=[dict(contacts=(),receivers=()) for _ in range(2)]
    missing=Counter()
    totals=Counter()
    scopes={'state':[],'receiver':[]}
    examples=[]
    witnesses=[]
    passed=0
    for rec in raw['scenarios']:
        reason,out=_replay(base,model,rec,changed,downstream,controls)
        if reason:
            missing[reason]+=1
            continue
        passed+=1
        totals.update(out['counts'])
        for group,point in out['differences'].items():
            scopes[group].append(rec['id'])
            if len(scopes[group])<=4:witnesses.append(point)
        if out['lost']:examples.append(out['lost'])
    mem=dict(replaced=sorted(changed),dependents=sorted(downstream),events=dict(totals),
             divergent=scopes,witnesses=witnesses,exclusions=dict(missing),complete=False,
             physical_saving=None,diagnostic=True)
    return dict(checked=passed,open=sum(missing.values()),lost=len(examples),examples=examples[:4],
        memory=mem,scope='Сравнение событий и отмен до назначения аппаратуры. Для замкнутого контура и отказов требуется полная сборка.')


def finish(row):
    """A state count or a finite campaign cannot prove general equivalence."""
    row['eligible']=False
    row['blocked_by'].append('diagnostic_memory')
    mem=row['screen']['memory']
    mem['full_trial']=dict(new=row['new'],recovered=row['recovered'],lost=row['lost'],
        unobserved=row['unobserved'],changed_test=row['changed_test'],wiring_changed=row['wiring_changed'],
        physical_delta=row['physical_delta'])
