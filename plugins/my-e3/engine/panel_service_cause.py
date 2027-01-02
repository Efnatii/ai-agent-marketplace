"""One-factor challenges for short operator pulses in archived ideal trials.

Never shift accepted checks or stimuli. Exercise an independent transient
copy with the same contact bank. A change in its last state can locate a
cause but cannot alter the score of the original case.
"""
from math import floor,ceil
from .common import digest,ensure
from .panel_windows import _edges
from .panel_pole_replay import timings,trial


def substitute(spec,button,start,end):
    rows=[e for e in spec['steps'] if button in e['set']]
    if ('field' in spec or len(rows)!=2 or any(set(e['set'])!={button} for e in rows)
        or [bool(e['set'][button]) for e in rows]!=[True,False]
        or not 0<start<end<spec['duration']):return
    other=[e for e in spec['steps'] if button not in e['set']]
    if set((start,end))&{e['t'] for e in other}:return
    copy=sorted([*other,dict(rows[0],t=start),dict(rows[1],t=end)],key=lambda e:e['t'])
    return dict(spec,steps=copy)


def last(trace,names):
    state=dict.fromkeys(names,False)
    for step in trace:
        state.update({k:bool(v) for k,v in step['delta'].items() if k in names})
    return state


def compare(reference,trace,names):
    expected=last(reference,names)
    result=last(trace,names)
    return sorted(k for k,v in expected.items() if result[k]!=v)


def isolate(m,d,original,case,seal,stock,names):
    if case.get('field') or not seal.get('proof',{}).get('inductive'):return
    signal,button,guard=seal['signal'],seal['before']['expr'],seal['before'].get('required')
    if not guard or guard not in m['logic'] or m['inputs'].get(button,{}).get('kind')!='button':return
    expected=_edges(original,{signal,button,guard})
    observed=_edges(case,{signal,button,guard})
    if len(observed[button])!=1 or observed[signal] or expected[button]!=observed[button]:return
    a,b=expected[button][0]
    if b is None or not a or not b>a or not any(t==a for t,_ in expected[signal]):return
    spec=m['scenarios'][case['id']]
    if not substitute(spec,button,a,b):return
    owners={q['owner'] for q in d['wire_contacts'] if q['output']==signal and q['drive']==guard
            and q.get('mechanical',q['kind'])=='no'}
    catch={q['owner'] for q in d['wire_contacts'] if q['output']==signal and q['drive']==signal
           and q.get('mechanical',q['kind'])=='no'}
    if not owners or not catch or not (owners|catch)<=stock.keys():return
    if any(stock[k]['invert'] for k in owners|catch):return
    if not observed[guard] or observed[guard][0][0]<=b:return
    moves=case['armatures']['events']
    pickup={k:next((e['t'] for e in moves if e['owner']==k and e['excited']),None) for k in owners}
    if None in pickup.values():return
    made=max(pickup.values())
    if made<=b or any(not e['excited'] and e['owner'] in owners and e['t']<=made for e in moves):return
    first=floor(made)+1
    stable=ceil(max(stock[k]['make'] for k in catch))+1
    length=b-a
    before=compare(original['trace'],case['trace'],names)
    recipe=[('later',first,first+length)]
    if length<stable:recipe.append(('sustained',first,first+stable))
    tests=[]
    for label,start,end in recipe:
        task=substitute(spec,button,start,end)
        if not task:continue
        run=trial(dict(m,scenarios={case['id']:task}),d,case['id'],stock)
        after=compare(original['trace'],run['trace'],names)
        became=[e for e in run['armatures']['events'] if e['owner'] in catch and e['excited']]
        changes=[e['t'] for e in spec['steps'] if button not in e['set'] and start<e['t']<=end]
        tests.append(dict(id=label,press=[start,end],crossing=changes,edge=_edges(run,{signal})[signal],
            pickups=became,held_before_release={q['owner'] for q in became if start<q['t']<end}==catch,
            differences=after,resolved=sorted(set(before)-set(after)),new=sorted(set(after)-set(before)),
            trace_hash=digest(run['trace']),stimulus_hash=digest(task),approval=False))
    return dict(period=case['id'],signal=signal,button=button,guard=guard,source_hash=digest(spec),
        original_press=[a,b],logic_at=observed[guard][0][0],closed=pickup,self_hold=sorted(catch),
        original_differences=before,trials=tests,approval=False,diagnostic_only=True)


def analyse(m,d):
    if not d.get('edge_seals') or not d.get('service_motion'):return
    originals={q['id']:q for q in d['scenarios']}
    stock=timings(d,downstream=True)
    names={q['signal'] for q in d['service_trace']['functions'] if not q.get('generated')}
    ensure(names<=set(d['frame_signals']),'Отсутствуют уровни для сверки причин')
    rows=[]
    for case in d['service_motion']['cases']:
        if case['field']:continue
        source=case['id']
        ensure(case['source_hash']==digest(m['scenarios'][source]),'Поменялись входы диагностического запуска')
        for seal in d['edge_seals']:
            found=isolate(m,d,originals[source],case,seal,stock,names)
            if found:rows.append(found)
    return dict(summary=dict(early=len(rows),runs=sum(len(r['trials']) for r in rows),
                changes_to_source=0,approval=False),rows=rows,scope='separate_input_only',receipt=digest(rows))


def diagnostic(b):
    from .panel_rules import join
    from .panel_regime import project
    from .panel_acload import resolved
    from .panel import engine_hash
    it=b['editor']['intent']
    data=b['results']
    m=resolved(project(it,join(it)),data.get('ac_plan'))
    ensure(digest(m['logic'])==digest(data['logic']),'Состав функций изменился. Нужен повтор исходной сборки.')
    result=analyse(m,data)
    ensure(result,'Для анализа нужна ветвь с подхватом и журналом движений')
    from .panel_service_aperture import analyse as paths
    return dict(result,calculation_engine=engine_hash(),origin=b['identity'],apertures=paths(data))
