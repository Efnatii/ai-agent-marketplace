"""Finite lower bounds from independent obligations, separate from the chosen circuit.

A pair of histories with equal primary input levels and incompatible required bits
needs separation. A contact in a particular implementation is not a lower bound.
"""
from collections import defaultdict,Counter
from itertools import combinations

import networkx as nx
import numpy as np
from scipy.optimize import milp,LinearConstraint,Bounds
from scipy.sparse import coo_matrix

from .common import ensure,digest
from .panel_links import _values


def cover(cuts):
    """Smallest subset of *observed* Boolean state columns distinguishing every pair."""
    if not cuts or any(not c for c in cuts):return None
    fixed={next(iter(x))for x in cuts if len(x)==1}
    rest=[x for x in cuts if x.isdisjoint(fixed)]
    if not rest:return sorted(fixed)
    names=sorted(set().union(*rest))
    indexes={n:i for i,n in enumerate(names)}
    rr=[];cc=[]
    for i,row in enumerate(rest):
        for name in sorted(row):
            rr.append(i);cc.append(indexes[name])
    a=coo_matrix((np.ones(len(rr)),(rr,cc)),shape=(len(rest),len(names))).tocsc()
    r=milp(np.ones(len(names)),integrality=np.ones(len(names)),bounds=Bounds(0,1),
           constraints=LinearConstraint(a,1.,np.inf),options={'mip_rel_gap':0.,'node_limit':20000})
    if not r.success:return None
    chosen=fixed|{n for n,x in zip(names,r.x)if x>.5}
    ensure(all(not x.isdisjoint(chosen)for x in cuts),'Не покрыта обязательная пара историй')
    return sorted(chosen)


def incompatible(a,b):
    return sorted(k for k,v in a.items()if k in b and v!=b[k])


def bound(graph):
    """One explicit clique, not an assumption of an optimal coloring."""
    if not graph:return []
    chosen=[]
    order=sorted(graph,key=lambda n:(-graph.degree[n],n))
    for node in order:
        if all(graph.has_edge(node,q) for q in chosen):chosen.append(node)
    return chosen


def frontiers(model,cells):
    """Stop at a memory output. Its current input cannot replace a stored value."""
    incoming=defaultdict(set)
    for u,v in model.get('arcs',()):incoming[v].add(u)
    state=set(cells)
    sources={x:set() for x in model.get('inputs',{})}
    for k in model.get('order',()):
        rule=model.get('logic',{}).get(k,{})
        if k in state or rule.get('behavior','comb') not in ('comb','threshold'):
            sources[k]={k}
        else:
            sources[k]=set().union(*(sources.get(x,{x}) for x in incoming[k]))
    return sources


def analyse(model,data,*,budget=250000):
    expected=data['preflight'].get('history_points',[])
    traces={x['id']:x for x in data.get('scenarios',())}
    keys=sorted(model['inputs'])
    cells=sorted(r['signal']for r in data.get('memory_evidence',()))
    sources=frontiers(model,cells)
    recorded_cells=set(cells)
    conditioned=defaultdict(Counter)
    examples_by_target={}
    overall=defaultdict(set)
    profiles=defaultdict(list);skips=Counter()
    failed=[]
    for row in expected:
        run=traces.get(row['case'])
        if not run or run.get('uncertain') or not run.get('equivalents'):
            skips['uncertain']+=1;continue
        state=_values(run,row['t'])
        sig=bytes(bool(state.get(k))for k in keys)
        if digest(sig.hex())!=row['inputs']:
            skips['inputs_differ']+=1;continue
        diff=sorted(k for k,v in row['forced'].items()if bool(state.get(k))!=v)
        key=dict(case=row['case'],t=row['t'])
        if diff:
            failed.append(dict(key,outputs=diff));continue
        profiles[row['inputs']].append((key,row['forced'],frozenset(q for q in cells if state.get(q))))
    edges=Counter()
    witnesses={}
    examples=defaultdict(list)
    examined=0;total=0
    clique=None
    for stamp,group in sorted(profiles.items()):
        if len(group)<2:continue
        total+=len(group)*(len(group)-1)//2
        if examined>=budget:continue
        graph=nx.Graph()
        for i,j in combinations(range(len(group)),2):
            if examined>=budget:break
            examined+=1
            left,a,u=group[i];right,b,v=group[j]
            outputs=incompatible(a,b)
            if not outputs:continue
            graph.add_edge(i,j)
            cut=u^v
            edges[cut]+=1
            def example():
                return dict(first=dict(left,high=sorted(u)),second=dict(right,high=sorted(v)),inputs=stamp,
                            outputs=outputs,first_high=[name for name in outputs if a[name]],different=sorted(cut))
            if cut not in witnesses:witnesses[cut]=example()
            overall[cut].update(outputs)
            for name in outputs:
                # The first example of a cut is not representative of all its receivers.
                cone=sources.get(name,{name})
                if cone and cone<=recorded_cells and len(cone&cut)==1:
                    cell=next(iter(cone & cut))
                    if cell!=name:
                        conditioned[cell][name]+=1
                        prev=examples_by_target.get((cell,name))
                        if prev is None or len(cut)<len(prev['different']):
                            examples_by_target[cell,name]=dict(example(),target=name,frontier=sorted(cone),
                                    first_value=bool(a[name]),second_value=bool(b[name]),
                                    first_state=cell in u,second_state=cell in v)
                entry=examples[name]
                if not entry or len(cut)<len(entry[0]['different']):
                    entry[:]=[example()]
        subset=bound(graph)
        if not subset:continue
        if not clique or len(subset)>len(clique['points']):
            clique=dict(inputs=stamp,points=[dict(group[i][0],forced=group[i][1])for i in subset])
    cuts=sorted(edges,key=lambda x:(len(x),sorted(x)))
    chosen=cover(cuts)
    count=len(clique['points'])if clique else 0
    forced={next(iter(c))for c in cuts if len(c)==1}
    witness_rows=[dict(witnesses[c],id=i,occurrences=edges[c],all_outputs=sorted(overall[c])) for i,c in enumerate(cuts)]
    columns=[]
    for name in cells:
        role=('exclusive'if name in forced else 'chosen' if chosen and name in chosen
              else 'shared'if any(name in c for c in cuts) else 'unseen')
        columns.append(dict(signal=name,role=role,selected=None if chosen is None else name in chosen,
                    pairs=sum(edges[c]for c in cuts if name in c),
                    affected=[dict(examples_by_target[name,target],occurrences=occ)
                              for target,occ in sorted(conditioned[name].items())],
                    singleton_outputs=sorted(overall.get(frozenset([name]),set())),
                    first=next((i for i,c in enumerate(cuts) if name in c),None)))
    points=sum(len(v)for v in profiles.values())
    info=dict(points=points,requested=len(expected),excluded=dict(skips),different_outputs=len(failed),
              outside_history=data['preflight'].get('outside_history',{}),
              conditioned_cells=sum(bool(c['affected']) for c in columns),
              conditioned_pairs=sum(len(c['affected']) for c in columns),
              comparable=total,examined=examined,limited=examined<total,contrasts=sum(edges.values()),
              uncovered=edges.get(frozenset(),0),groups=len(cuts),discrete_cells=len(cells),
              required_labels=count,required_bits=max(0,count-1).bit_length(),
              fixed=sorted(forced),projection=chosen,minimum=len(chosen)if chosen is not None else None,
              complete=bool(points and not failed and not skips and examined==total and not edges.get(frozenset()) and
                            len(expected)==data['preflight'].get('points') and not data['preflight'].get('unknown')),
              scope='Сопоставлены только однозначно заданные двоичные выходы в проверенных точках с полными входами. '
                    'Минимум относится к различению этих пар столбцами текущего состояния. Для удаления прибора '
                    'требуется другая реализация и повторная проверка переходов, времени и отказов.')
    return dict(history_cost=info,history_columns=columns,history_groups=witness_rows,
                history_outputs=[dict(signal=k,**v[0])for k,v in sorted(examples.items())],
                history_clique=clique or {},history_failed=failed)


def witness(test,data):
    key=test['output']
    column=test['aspect']=='column'
    if column:
        rows=(r for r in data.get('history_groups',()) if key in r['different'])
    else:
        rows=(r for r in data.get('history_outputs',()) if r['signal']==key)
    pair=min(rows,key=lambda r:len(r['different']),default=None)
    found=bool(pair and pair['different'] and (not column or pair['different']==[key]))
    failed=[r for r in data.get('history_failed',[])if key in r['outputs']]
    return (False if failed else True if found else None),dict(output=key,aspect=test['aspect'],
        pair=pair,failed=failed[:6],exclusive=column and found,
        scope='Сравнение обязательных выходов при равных первичных входах. '
              'Положительный ответ для одной колонки относится только к этой кодировке состояния. '
              'Отсутствие пары не даёт основания удалять функцию.')
