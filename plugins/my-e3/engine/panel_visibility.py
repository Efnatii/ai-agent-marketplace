"""Does withdrawing local readings make demanded decisions indistinguishable?

Only fixed, independent expectations at the same time can distinguish a pair.
The model's outputs, coil states and contacts are never observations here.
"""
from collections import defaultdict
from itertools import combinations
import networkx as nx

from .common import digest
from .panel_events import prepare
from .panel_sequence import samples
from .panel_statecost import cover,incompatible


def profiles(rows):
    scope=defaultdict(set)
    available=set()
    for q in rows:
        if q['role'] in ('read','duplex') and q['confirmed']:
            available.update(q['inputs'])
        if q['role']=='tap' and set(q['flags']) & {'undeclared_read','read_channel_open','unconfirmed'}:
            for k in q['inputs']:scope[k].add(q['id'])
    return {s:sorted(scope[s]) for s in sorted(scope)if s not in available}


def compare(model,history,hidden,budget=250000):
    names=sorted(model['inputs'])
    points=defaultdict(list)
    for point in history:points[point['case']].append(point)
    groups=defaultdict(list)
    rejected=0
    for code,series in sorted(points.items()):
        case=model['scenarios'][code]
        if 'field' in case:
            rejected+=len(series)
            continue
        steps,_=prepare(model,case['steps'])
        now=samples(model)
        complete=sorted(steps)
        prefix=[]
        unseen=defaultdict(list)
        index=0
        for item in sorted(series,key=lambda v:v['t']):
            stop=item['t']
            while index<len(complete) and complete[index]<=stop:
                t=complete[index]
                for k,b in sorted(steps[t].items()):
                    if now[k]!=b:
                        if k in hidden:unseen[k].append((t,int(b)))
                        else:prefix.append((t,k,int(b)))
                    now[k]=b
                index+=1
            if digest(bytes(now[n] for n in names).hex())!=item['inputs']:
                rejected+=1
                continue
            key=stop,tuple(prefix)
            groups[key].append((code,item['forced'],{k:tuple(v)for k,v in unseen.items()}))
    comparisons=identical=pairs=0
    cuts={}
    unique={}
    facts=[]
    capped=False
    for (time,past),items in sorted(groups.items()):
        if capped:break
        code=digest(past)
        for a,b in combinations(items,2):
            if comparisons>=budget:capped=True;break
            comparisons+=1
            left,la,x=a
            right,lb,y=b
            signals=incompatible(la,lb)
            if not signals:continue
            changes=tuple(k for k in sorted(hidden) if x.get(k,())!=y.get(k,()))
            if not changes:
                identical+=1
                continue
            # Keep a representative per joint history and demanded vector.
            # The scenario labels are retained even for repeated situations.
            if tuple(la[k] for k in signals)>tuple(lb[k] for k in signals):
                left,right=right,left
                la,lb=lb,la
                x,y=y,x
            pairs+=1
            key=(time,code,digest([x,y,signals,[la[k]for k in signals],[lb[k]for k in signals]]))
            if key not in unique:
                trace={k:dict(a=x.get(k,()),b=y.get(k,()),initial=int(model['inputs'][k].get('default',False)))
                       for k in changes}
                levels=sorted({''.join(str(int(bits[k]))for k in signals)for _,bits,_ in items if set(signals)<=bits.keys()})
                pair=dict(inputs=list(changes),ports=sorted({i for k in changes for i in hidden[k]}),
                    case_a=left,case_b=right,t=time,observations=len(past),same_history=code,
                    demands={k:[int(la[k]),int(lb[k])]for k in signals},changes=trace,
                    levels=levels,levels_total=2**len(signals) if len(signals)<=24 else None,common_cases=len(items))
                if changes not in cuts:
                    cuts[changes]=dict(**pair,count=0,situations=[],times=[])
                row=cuts[changes]
                row['situations'].append(len(facts))
                if time not in row['times']:row['times'].append(time)
                unique[key]=len(facts)
                facts.append(dict(**pair,samples=[]))
            facts[unique[key]]['samples'].append([left,right])
            cuts[changes]['count']+=1
    return list(cuts.values()),facts,dict(points=len(history)-rejected,excluded=rejected,compared=comparisons,
                          incompatible=pairs,blocked=bool(pairs or identical),contradictions=identical,capped=capped,
                          distinct=len(facts),repeated=pairs-len(facts))


def assess(model,data):
    hidden=profiles(data.get('interface_roles',()))
    if not hidden:return {}
    cuts,facts,stats=compare(model,data.get('preflight',{}).get('history_points',()),hidden)
    rows=sorted(cuts,key=lambda r:(len(r['inputs']),r['inputs']))
    bound=cover([frozenset(x['inputs']) for x in rows]) if rows and not stats['capped'] and not stats['contradictions'] else None
    if rows and all(len(x['inputs'])==2 for x in rows):
        graph=nx.Graph(tuple(x['inputs']) for x in rows)
        if nx.is_bipartite(graph):
            colors=nx.bipartite.color(graph)
            stats['axes']=[sorted(k for k,t in colors.items()if t==i) for i in (1,0)]
    stats.update(hidden=hidden,sets=len(rows),minimum=len(bound)if bound else None,witness=bound,
        essential=[x['inputs'][0] for x in rows if len(x['inputs'])==1],
        scope='Скрыто чтение неподтверждённых транзитных входов. Остальные истории до одного '
              'момента совпадают, требуемые выходы различаются. Минимум относится к различению '
              'этой выборки исходными сигналами. Он не определяет число аппаратов и не разрешает отбор.')
    return dict(withdrawal=stats,withdrawal_pairs=rows,withdrawal_cases=facts)
