"""Compare selected indication branches with independent static circuit probes.

A lamp is a light source, not a free Boolean. The fourth (diagnostic)
output of an exclusive selector is not silently populated with a lamp.
All ratings in this pass describe options, not the installed board.
"""
from collections import Counter, defaultdict
from itertools import product
import networkx as nx

from .common import digest
from .panel_rules import VOLTAGES
from .panel_control import parse,body
from . import formal
import z3
from . import formula as F
from .panel_technology import devices


def illuminate(paths,points,coils,flags,rail,stuck=None):
    # The switches are bilateral. Respect the physical rest orientation of
    # a normally closed auxiliary even when the observed input is inverted.
    if not flags[rail]:return [],[]
    g=nx.Graph()
    wrong=set()
    for p in points:
        c=coils.get(p['owner'])
        if c and c['driver']!=p['drive']:wrong.add(p['id'])
        inverted=c['invert'] if c else p.get('released_input',False)
        moving=flags[p['drive']]!=inverted
        if c:moving=moving and flags[c['supply']]
        on=moving==(p.get('mechanical',p['kind'])=='no')
        if stuck and isinstance(stuck[0],tuple) and (p['owner'],p.get('group_no'))==stuck[0]:
            on=stuck[1]==(p.get('mechanical',p['kind'])=='no')
        elif stuck and p['id']==stuck[0]:on=stuck[1]
        if on:g.add_edge(p['left'],p['right'])
    start=paths[0]['source']
    energized=nx.node_connected_component(g,start) if start in g else {start}
    return sorted(q['signal']for q in paths if q['request']in energized),sorted(wrong)


def probe(model,data,group,paths,parts,coils):
    rail=paths[0]['supply']
    line=data['supply_map'].get(rail)
    ids=paths[0]['points']
    pending=dict(group=group,rail=rail,eligible=False,approval=False)
    if not line or not line['found'] or len(line.get('pair',()))!=2:
        return dict(pending,reason='inlet')
    if not ids or any(i not in parts for i in ids) or any(
            p['points']!=ids or p['supply']!=rail or [p['source'],p['back']]!=line['pair']for p in paths):
        return dict(pending,reason='group_route')
    points=[parts[i]for i in ids]
    if any(p['supply']!=rail for p in points):return dict(pending,reason='mixed')
    names=sorted(r['signal']for r in paths)
    lights=[n for n in names if model['logic'][n]['role']=='indicator']
    auxiliary=[n for n in names if n not in lights]
    trees={n:parse(model['logic'][n]['expr'])for n in names}
    inputs=sorted(set().union(*(F.names(v) for v in trees.values())))
    if (len(inputs)>5 or not set(inputs)<=model['inputs'].keys() or rail in inputs or
            any(p['drive']not in inputs or (p['owner']in coils and coils[p['owner']]['supply']!=rail)
                for p in points)):return dict(pending,reason='nonlocal')
    tests=[]
    faults=Counter()
    examples={}
    fault_trials=0
    pole_effects=Counter()
    mechanical_examples={}
    pairs={(p['owner'],p['group_no'])for p in points if p.get('group_no') is not None}
    tests_for_poles=0
    roles={a:model['inputs'][a].get('observe') for a in inputs}
    for seq in product((False,True),repeat=len(inputs)+1):
        bits=dict(zip(inputs+[rail],seq))
        expected=[n for n in names if bits[rail] and F.ref(trees[n],bits)]
        active,wrong=illuminate(paths,points,coils,bits,rail)
        consistent={roles[k] for k in inputs if bits[k]}
        conflict='closed' in consistent and bool({'open','tripped','full_gap'}&consistent)
        tests.append(dict(flags=bits,intent=expected,actual=active,
                          requested=[n for n in expected if n in lights],
                          signals=[n for n in active if n in lights],
                          conflict=conflict,bad_owners=wrong,match=active==expected and not wrong))
        if not bits[rail] or conflict:continue
        for owner,no in sorted(pairs):
            for value in (False,True):
                altered,_=illuminate(paths,points,coils,bits,rail,((owner,no),value))
                tests_for_poles+=1
                if altered==active:continue
                shown=[n for n in altered if n in lights]
                effect=('overlap' if len(shown)>1 else 'false_light' if set(shown)-set(expected)
                        else 'lost_light' if (set(expected)&set(lights))-set(shown) else 'diagnosis')
                pole_effects[effect]+=1
                if effect not in mechanical_examples:
                    mechanical_examples[effect]=dict(owner=owner,group=no,actuated=value,
                        flags=bits,original=active,actual=altered,
                        poles=[dict(id=p['id'],pins=p.get('pins'),kind=p.get('mechanical',p['kind']))
                               for p in points if (p['owner'],p.get('group_no'))==(owner,no)])
        for p in points:
            for value in (False,True):
                altered,_=illuminate(paths,points,coils,bits,rail,(p['id'],value))
                fault_trials+=1
                if altered==active:continue
                shown=[n for n in altered if n in lights]
                outcome=('overlap' if len(shown)>1 else 'false_light' if set(shown)-set(expected)
                         else 'lost_light' if (set(expected)&set(lights))-set(shown) else 'diagnosis')
                faults[outcome]+=1
                if outcome not in examples:
                    examples[outcome]=dict(owner=p['owner'],pins=p.get('pins'),point=p['id'],stuck=value,
                              flags=bits,original=active,actual=altered)
    unbound=[n for n in auxiliary if not any(a==n for a,_ in model['arcs'])
             and not model['logic'][n].get('target') and 'load_ma'not in model['logic'][n]]
    return dict(group=group,rail=rail,inputs=roles,outputs=names,indicators=lights,other=auxiliary,
                missing_receiver=unbound,eligible=True,sketch=digest([paths,points]),approval=False,
                tests=tests,total=len(tests),matched=sum(t['match']for t in tests),
                maximum=max(len(t['signals'])for t in tests),fault_trials=fault_trials,
                fault_effects=dict(faults),witnesses=examples,mechanical_trials=tests_for_poles,
                mechanical_effects=dict(pole_effects),mechanical_examples=mechanical_examples,
                scope='Раздельно проверены стабильные сочетания, обрыв или шунт ветви и заедание целой контактной группы. Потеря питания гасит весь узел. Переходы и монтаж проверяются отдельно.')


def upper(model,names):
    """Safe static bound. Stateful predecessors are unconstrained inputs.
    Do not assume the two outputs of a device describe a healthy position.
    A timeout or contradiction must not yield a more favourable estimate.
    """
    total=len(names)
    if total<2:return dict(ceiling=total,checked=[],reason='single')
    xs={}
    s=z3.Solver()
    s.set(rlimit=250000,random_seed=0)
    todo=list(names)
    checked=[]
    while todo:
        k=todo.pop()
        if k in xs:continue
        xs[k]=z3.Bool('pilot_'+k)
        q=model['logic'].get(k)
        if q and q.get('behavior','comb')=='comb':
            t=body(k,q)
            checked.append((k,t))
            todo.extend(F.names(t))
    for k,t in checked:s.add(xs[k]==formal.expr(t,xs))
    if s.check()!=z3.sat:return dict(ceiling=total,checked=[],reason='unresolved')
    lower,high=0,total
    queries=[]
    while lower<high:
        pivot=(lower+high+1)//2
        result=s.check(z3.PbGe([(xs[n],1)for n in names],pivot))
        queries.append(dict(minimum=pivot,result=str(result)))
        if result==z3.unknown:return dict(ceiling=total,checked=queries,reason='unresolved')
        if result==z3.sat:lower=pivot
        else:high=pivot-1
    return dict(ceiling=high,checked=queries,reason='static',source=digest(sorted(checked)))


def study(m,data,stock=None):
    clusters=defaultdict(list)
    tails=defaultdict(list)
    loads={v['signal']:v for v in data.get('power_components',()) if v['kind']=='load'}
    for q in data.get('circuits',()):
        name=q['signal']
        if q.get('group') and q.get('kind')=='indicator':
            clusters[q['group']].append(q)
        if (q.get('role')=='indicator' and name in loads and
            loads[name].get('ma')is None and loads[name]['supply']==q['supply']):
            tails[q['supply']].append(name)
    if not clusters and not tails:return {}
    parts={p['id']:p for p in data.get('wire_contacts',())}
    coils={p['id']:p for p in data.get('coils',())}
    groups=[probe(m,data,tag,paths,parts,coils) for tag,paths in sorted(clusters.items())]
    high={}
    ready=defaultdict(int)
    lookup={n:r for r,names in tails.items()for n in names}
    for c in data.get('scenarios',()):
        active=defaultdict(set)
        for frame in c.get('trace',()):
            for n,value in frame['delta'].items():
                if n not in lookup:continue
                on=active[lookup[n]]
                if value:on.add(n)
                else:on.discard(n)
                ready[lookup[n]]+=1
            for k,a in active.items():
                if len(a)>high.get(k,{}).get('count',-1):
                    high[k]=dict(count=len(a),case=c['id'],t=frame['t'],signals=sorted(a))
    options=devices().get('pilot_lights',[])if stock is None else stock
    choices=[]
    for rail,signals in sorted(tails.items()):
        line=data['supply_map'].get(rail,{})
        dom=line.get('domain','')
        v=VOLTAGES.get(dom)
        if not line.get('found') or not v:continue
        picked=[p for p in options if dom[:2] in p['mains'] and p['rated_v'][0]<=v<=p['rated_v'][1]]
        credited=[]
        cap=len(signals)
        for g in groups:
            if (not g['eligible'] or g['rail']!=rail or g['matched']!=g['total'] or
                not set(g['indicators'])<=set(signals) or set(g['indicators'])&set(credited)):continue
            cap-=len(g['indicators'])-g['maximum']
            credited.extend(g['indicators'])
        ungrouped=sorted(set(signals)-set(credited))
        proof=upper(m,ungrouped)
        cap-=len(ungrouped)-proof['ceiling']
        seen=high.get(rail)
        base=dict(supply=rail,domain=dom,nominal_v=v,count=len(signals),signals=sorted(signals),
                  seen=seen,transitions=ready[rail],stable_bound=cap,
                  remaining=ungrouped,proof=proof,
                  consistent=(seen['count']<=cap if seen else None),selected=False,
                  scope='Выбор по номинальному напряжению. Рабочий ток в миллиамперах. Верхняя оценка числа ламп использует перебор контактов и ограничения формул в установившемся режиме. Пуск и работа контактов не подтверждены.')
        if not picked:
            choices.append(dict(base,options=[]))
            continue
        offers=[]
        for p in picked:
            lo,hi=p['ma']
            opts=dict(article=p['article'],model=p['type'],color=p['color'],
                      rating=p['rated_v'],current=p['ma'],frequency=p.get('ac_hz') if dom.startswith('AC')else None,
                      headroom_v=v-p['rated_v'][0],manual=p['manual'],sha256=p['sha256'],
                      lamp_ma=[lo*seen['count'],hi*seen['count']]if seen else None,
                      stable_ma=cap*hi,all_on_ma=len(signals)*hi)
            offers.append(opts)
        choices.append(dict(base,options=offers))
    return dict(pilot_branches=groups,pilot_options=choices)
