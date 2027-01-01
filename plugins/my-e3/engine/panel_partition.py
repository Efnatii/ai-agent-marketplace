"""Partially factor equal series or parallel contact subexpressions.

The pass uses idempotence, absorption and positive distributivity only.
Open and closed contacts of one driver are distinct literals. A common
contact may not move to a different circuit, voltage domain or reset leg.
Every proposed tree still goes through the independent symbolic miter,
hardware allocator and conductive proof before a closed-loop replay.
"""
from collections import defaultdict
from functools import lru_cache

from . import formula as F


@lru_cache(32768)
def cost(tree):
    if tree[0] in ('no','nc'):return (1,1)
    sizes=[cost(x) for x in tree[1:]]
    return sum(k for k,_ in sizes),(sum if tree[0]=='&' else max)(v for _,v in sizes)


def partition(tree,budget=96,fast=False):
    """Branch on shared factors within a subset, stopping at a fixed state count.

    Each move decreases the contact count. Scoring is deterministic and is
    independent of the order of the input set and of worker scheduling.
    """
    initial=F.simplify(tree)
    visited={}
    full=True
    def score(node):
        k,v=cost(node)
        return (v,k) if fast else (k,v)
    def visit(node):
        nonlocal full
        if node[0] not in ('&','|'):return node
        if node in visited:return visited[node]
        if len(visited)>=budget:
            full=False
            return node
        visited[node]=node
        op=node[0]
        dual='|' if op=='&' else '&'
        best=node
        simple=F.simplify(F.flatten(op,[visit(c) for c in node[1:]],True))
        if score(simple)<score(best):best=simple
        if simple[0]!=op or len(simple)<=3:
            visited[node]=best
            return best
        parts=[frozenset(c[1:] if c[0]==dual else [c]) for c in simple[1:]]
        support=defaultdict(set)
        for i,col in enumerate(parts):
            for entry in col:support[entry].add(i)
        splits=[]
        for chosen in sorted({tuple(sorted(v)) for v in support.values() if 1<len(v)<len(parts)}):
            common=frozenset.intersection(*(parts[i] for i in chosen))
            if not common or any(parts[i]==common for i in chosen):continue
            improvement=(len(chosen)-1)*sum(cost(x)[0]for x in common)
            splits.append((-improvement,chosen,common))
        for _,chosen,common in sorted(splits):
            tail=F.flatten(op,[F.flatten(dual,parts[i]-common,True)for i in chosen],True)
            head=F.flatten(dual,[*common,tail],True)
            candidate=F.simplify(F.flatten(op,[head]+[x for i,x in enumerate(simple[1:]) if i not in chosen],True))
            if cost(candidate)[0]>=cost(node)[0]:continue
            nxt=visit(candidate)
            if score(nxt)<score(best):best=nxt
        visited[node]=best
        return best
    result=visit(initial)
    return result,dict(visited=len(visited),budget=budget,explored_all_splits=full,
                       removed=cost(tree)[0]-cost(result)[0])
